# -*- coding: utf-8 -*-
import traceback

import pymel.core as pm
import maya.utils as utils

from publish_components.utils.sg_helper import (
    get_asset_kind, MAYA_SCENE_TAG, UE_SCENE_TAG)


def main(submit_data:dict, process_data:dict, parent_widget=None, logger=None):
    """
    检查层级 - 通用规范, 需要制作材质渲染的物体放在 |Root_grp|Geo_grp|high 组内
    """

    try:
        # Maya 场景 / UE 场景类资产的模型不按 body 等类型组划分，放在 high 下面就算合格
        is_scene_asset = get_asset_kind(process_data.get('task_id')) in (
            MAYA_SCENE_TAG, UE_SCENE_TAG)

        def check():
            if not pm.objExists('|Root_grp'):
                return u"找不到最高层级的组 |Root_grp"

            if not pm.objExists('|Root_grp|Geo_grp'):
                return u"找不到保存面的组 |Root_grp|Geo_grp"

            n_geo = pm.PyNode('|Root_grp|Geo_grp')
            l_children = pm.listRelatives(n_geo, c=True) or []
            if len(l_children) == 0:
                return u"|Root_grp|Geo_grp 组下为空"

            if len(l_children) > 2:
                return u"|Root_grp|Geo_grp 组下只能有high和low"

            if not pm.objExists('|Root_grp|Geo_grp|high'):
                return u"Geo_grp 组下没有 high 组"

            if not is_scene_asset and not pm.objExists('|Root_grp|Geo_grp|low'):
                return u"Geo_grp 组下没有 low 组"

            h_children = pm.listRelatives('|Root_grp|Geo_grp|high', c=True) or []
            if not h_children:
                return u"|Root_grp|Geo_grp|high 组下为空"

            if not is_scene_asset:
                if not pm.objExists('|Root_grp|Geo_grp|high|body'):
                    return u"high 组下没有body组"

                for child in h_children:
                    if pm.listRelatives(child, s=1):
                        return u'high下面应该是各个类型组，不能直接放模型'

            trans_list = pm.listRelatives('|Root_grp|Geo_grp|high', ad=1, type='transform') or []
            error_hierarchy_node_list = []
            gpu_loaded = pm.pluginInfo('gpuCache', q=1, loaded=True)
            for trans in trans_list:
                if pm.listRelatives(trans, c=1, type='transform'):
                    if pm.listRelatives(trans, c=1, type='mesh'):
                        error_hierarchy_node_list.append(trans.name())
                    if gpu_loaded and pm.listRelatives(trans, c=1, type='gpuCache'):
                        error_hierarchy_node_list.append(trans.name())

            if error_hierarchy_node_list:
                return u"存在既有shape子节点又有transform子节点的层级:\n {} \n".format(
                    '; '.join(error_hierarchy_node_list))

            # 检查 | 根节点下是否存在空 transform 组
            root_nodes = pm.ls(assemblies=True) or []
            empty_groups = [
                n for n in root_nodes
                if n.nodeType() == 'transform' and not pm.listRelatives(n, c=True)
            ]
            if empty_groups:
                unhidden = []
                for g in empty_groups:
                    if g.hasAttr('hiddenInOutliner') and g.getAttr('hiddenInOutliner'):
                        g.setAttr('hiddenInOutliner', False)
                        unhidden.append(g.nodeName())
                # 刷新所有已打开的大纲面板，使 hiddenInOutliner 的改动立即生效
                for panel in pm.getPanel(typ="outlinerPanel"):
                    editor = pm.outlinerPanel(panel, query=True, outlinerEditor=True)
                    pm.outlinerEditor(editor, edit=True, refresh=True)
                pm.select(empty_groups, r=True)
                msg = u"| 根节点下存在空 transform 组，已选中：\n{}".format(
                    '\n'.join(g.nodeName() for g in empty_groups))
                if unhidden:
                    msg += u"\n以下空组 HiddenInOutliner 为 True，已改为 False：\n{}".format(
                        '\n'.join(unhidden))
                return msg

            return None

        error_msg = utils.executeInMainThreadWithResult(check)
        if error_msg:
            return error_msg

        process_data.update({
                'root': pm.PyNode('|Root_grp'),
                'geo': pm.PyNode('|Root_grp|Geo_grp'),
                'high': pm.PyNode('|Root_grp|Geo_grp|high'),
            })
        # 场景类资产可以没有 low，仅存在这个组才写这个键，给None的话后面取会报错
        if pm.objExists('|Root_grp|Geo_grp|low'):
            process_data['low'] = pm.PyNode('|Root_grp|Geo_grp|low')

    except:
        return traceback.format_exc()


