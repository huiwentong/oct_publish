# coding=utf-8

from oct.pipeline.shotgun.models import Asset, Task
from publish_core.database.entity import FastSg


def check_is_internal_rig(task_id):
    sg = FastSg().client
    artist_list = []
    task_e = sg.find('Task', [['id', 'is', task_id]], ['task_assignees'])
    if task_e:
        for e in task_e[0]['task_assignees']:
            if e['type'] == 'Group':
                grp_e = sg.find_one('Group', [['id', 'is', e['id']]], ['name', 'sg_login'])
                artist_list.append(grp_e['sg_login'])
            else:
                person_e = sg.find_one('HumanUser', [['id', 'is', e['id']]], ['name', 'login'])
                artist_list.append(person_e['login'])

    print(artist_list)
    if 'kekedou' in artist_list:
        return False
    else:
        return True

# SG 上标记资产类别的 Tag id，资产没有这两个标签就是默认资产
MAYA_SCENE_TAG_ID = 1139
UE_SCENE_TAG_ID = 1140

MAYA_SCENE_TAG = 'maya_scene'
UE_SCENE_TAG = 'ue_scene'
DEFAULT_ASSET_TAG = 'default'

# get_asset_kind 的返回值反查 Tag id，给需要把标签写回 SG 的组件用
SCENE_TAG_IDS = {
    MAYA_SCENE_TAG: MAYA_SCENE_TAG_ID,
    UE_SCENE_TAG: UE_SCENE_TAG_ID,
}


def _own_scene_tag_ids(asset):
    """取资产自己身上的场景标签 id，返回 MAYA_SCENE_TAG_ID / UE_SCENE_TAG_ID 的子集。"""
    # tags 是 multi_entity，懒加载时一般转成 Tag 实例，转换失败会留下原始 dict，两种都兼容
    tag_ids = {tag['id'] if isinstance(tag, dict) else getattr(tag, 'id', None)
               for tag in asset.tags or []}
    return tag_ids & {MAYA_SCENE_TAG_ID, UE_SCENE_TAG_ID}


def _parent_asb_scene_tag_ids(asset):
    """沿父级 ASB 逐级往上找，返回最近一层有标签的 ASB 的场景标签 id，都没有时为空集合。

    例如 prp -> 中间 asb（无标签）-> 顶层 asb（有标签）取顶层的。
    只经过 ASB，ENV 等其他类型的父级不算。
    """
    level = [asset]
    seen = set()  # SG 上父子关系可能互相关联成环，查过的不再查
    while level:
        seen.update(entity.id for entity in level)
        parent_ids = {parent['id'] for entity in level for parent in entity.parents or []} - seen
        if not parent_ids:
            break
        level = Asset.filter(ids=list(parent_ids), filters=[['sg_asset_type', 'is', 'ASB']],
                             fields=['tags', 'parents'])
        tag_ids = set().union(*[_own_scene_tag_ids(parent) for parent in level])
        if tag_ids:
            return tag_ids
    return set()


def get_asset_kind(task_id):
    """按场景标签判断任务所属资产是哪一类。

    资产自己有标签就用自己的。没标签时：PROP 跟最近一层有标签的父级 ASB 走，
    找不到就是默认资产；ASB 当 UE 场景；其他类型都是默认资产。
    每次都实时查 SG，不做缓存：Maya 进程里模块常驻，缓存住的话重开发布器也刷不掉旧标签。

    Args:
        task_id: 任务 id，check / process 里从 process_data['task_id'] 取。

    Returns:
        str: MAYA_SCENE_TAG（传统 Maya 场景）、UE_SCENE_TAG（UE 场景，
            ASB 资产没打标签时也归这类）、DEFAULT_ASSET_TAG（普通单体资产，
            任务挂在镜头等非资产实体下时同样返回它）。
    """
    entity = Task.get(id=int(task_id)).entity
    if getattr(entity, 'entity_type', None) != 'Asset':
        return DEFAULT_ASSET_TAG

    tag_ids = _own_scene_tag_ids(entity)
    if not tag_ids and entity.sg_asset_type == 'PROP':
        tag_ids = _parent_asb_scene_tag_ids(entity)

    # 同一层多个父级标签不一致时两个 id 都在，按 Maya 场景处理：检查更严，不会漏查
    if MAYA_SCENE_TAG_ID in tag_ids:
        return MAYA_SCENE_TAG
    if UE_SCENE_TAG_ID in tag_ids:
        return UE_SCENE_TAG
    # ASB 是组装出来的场景，不该按单体资产的规范检查。没打标签时默认当 UE 场景，
    # 这样共用组件只判断 UE_SCENE_TAG 就够了：mod 环节找不到标签的 PROP 仍是 DEFAULT_ASSET_TAG 照常全查
    # asb_split 环节的无标签 ASB 自动走轻量流程
    if entity.sg_asset_type == 'ASB':
        return UE_SCENE_TAG
    return DEFAULT_ASSET_TAG
