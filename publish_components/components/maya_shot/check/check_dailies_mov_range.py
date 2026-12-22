# -*- coding: utf-8 -*-
import traceback

from oct.pipeline.task_context import TaskContext
from publish_components.utils.images import get_frame_range_tags_by_ffprobe, get_info_by_ffprobe
from publish_components.utils.maya_utils import dialogs


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查 Dailies 预览的入出帧与 SG 上镜头 cut in / cut out 一致
    """
    # 按预览算出 Dailies 的镜头入出帧，写进 process_data['dailies_frame_range'] 给 update_sg_version 写回 SG，
    # 并提前告诉用户 SG 会不会被改。规则：mov 元数据 start_frame / end_frame 优先，没有就 101 起 + 帧数。
    # 不一致时 GUI 弹窗让用户确认，“跳过检查”即以预览为准；CLI 不弹窗，只记 warning 放行。
    # Dailies 可以在 Maya 外提交（独立 GUI / CLI 的 cmd 模式），这里不能导入 maya.*；
    # Publish 也会跑 Dailies 检查组，Publish 的帧范围由 check_mov_range / check_file_frame_range 负责。
    try:
        if process_data.get('publish_type') == 'Dailies':
            # 和 copy_preview_to_v_dir 一致：第一个是 mov 就用它，否则图片按“一张一帧”合成 mov
            preview_paths = [str(p) for p in process_data.get('preview_paths') or []]
            tag_range = None
            if preview_paths and preview_paths[0].lower().endswith('.mov'):
                tag_range = get_frame_range_tags_by_ffprobe(preview_paths[0])
                frame_count = int(get_info_by_ffprobe(preview_paths[0])[2] or 0)
            else:
                frame_count = len(preview_paths)

            if tag_range:
                start_f, end_f = tag_range
                source = u'mov 元数据'
                if frame_count and end_f - start_f + 1 != frame_count:
                    logger.warning(u"mov 元数据范围 {0}-{1} 共 {2} 帧，与 mov 实际帧数 {3} 不一致，仍按元数据".format(
                        start_f, end_f, end_f - start_f + 1, frame_count))
            else:
                start_f, end_f = 101, 101 + frame_count - 1
                source = u'按帧数计算（默认 101 起，共 {0} 帧）'.format(frame_count)

            # 给 update_sg_version 写回 SG 用；既没元数据也数不出帧数时为 None，不更新
            process_data['dailies_frame_range'] = (
                {'range': [start_f, end_f], 'source': source} if tag_range or frame_count else None)

            tc = TaskContext(process_data['task_id'])
            # TaskContext 进程内缓存，不刷新的话 SG 改了 cut in / out 重跑检查也拿不到
            tc.refresh()
            sg_range = (tc.entity.sg_ani_cut_in, tc.entity.sg_ani_cut_out)
            if process_data['dailies_frame_range']:
                logger.info(u"预览入出帧 {0}-{1}（来源：{2}），SG 镜头入出帧 {3}-{4}".format(
                    start_f, end_f, source, sg_range[0], sg_range[1]))

            if process_data['dailies_frame_range'] and sg_range != (start_f, end_f):
                msg = u"预览入出帧 {0}-{1}（来源：{2}）与 shotgun 的镜头入出帧 {3}-{4} 不一致".format(
                    start_f, end_f, source, sg_range[0], sg_range[1])
                if not parent_widget:
                    logger.warning(msg + u"，提交后会把 SG 镜头入出帧更新为 {0}-{1}".format(start_f, end_f))
                else:
                    msg += u"\n如确认以预览为准，点“跳过检查”，提交后会把 SG 镜头入出帧更新为 {0}-{1}。".format(
                        start_f, end_f)
                    if dialogs.message_dialog("提示", msg, ["跳过检查", "停止提交"], parent=parent_widget) != "跳过检查":
                        return msg
                    logger.warning(u"用户确认跳过：镜头 {0} 入出帧将由 {1}-{2} 改为 {3}-{4}（来源：{5}）".format(
                        tc.entity_name, sg_range[0], sg_range[1], start_f, end_f, source))
    except:
        return traceback.format_exc()
