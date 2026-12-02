#!/usr/bin/env python
# -*- coding:utf-8 -*-
import traceback
from publish_core.database.entity import FastSg


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    时间线 tag：Version 记录本版本是否是时间线，Task 跟随最新版本（是就加上，不是就去掉）
    is_timeline 由 export_ctrl_info 写入
    """
    # CLI 后台发布只拼接 main() 函数体，常量必须写在 main 里
    timeline_tag_id = 1142
    try:
        sg = FastSg().client
        data = {'tags': [{'type': 'Tag', 'id': timeline_tag_id}]}
        if process_data.get("is_timeline"):
            # add 模式：保留已有的 tag
            sg.update('Version', process_data['sg_version']['id'], data, multi_entity_update_modes={'tags': 'add'})
            sg.update('Task', process_data.get("task_id"), data, multi_entity_update_modes={'tags': 'add'})
        else:
            sg.update('Task', process_data.get("task_id"), data, multi_entity_update_modes={'tags': 'remove'})
    except:
        return traceback.format_exc()
