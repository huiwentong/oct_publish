# -*- coding: utf-8 -*-
import traceback
import os
import re
from oct.pipeline.path_acs import old_get_path
from oct.pipeline.task_context import TaskContext
import pymel.core as pm

xxx = ['TASK_ENV', '_TaskContext__exists', '_TaskContext__get_dir', '_TaskContext__get_key',
       '_TaskContext__resolve_task', '__class__', '__delattr__', '__dict__', '__dir__', '__doc__', '__eq__',
       '__format__', '__ge__', '__getattribute__', '__gt__', '__hash__', '__init__', '__init_subclass__', '__le__',
       '__lt__', '__module__', '__ne__', '__new__', '__reduce__', '__reduce_ex__', '__repr__', '__setattr__',
       '__sizeof__', '__str__', '__subclasshook__', '__weakref__', '_cached_task_contexts', '_raw_task', '_task',
       'entity', 'entity_id', 'entity_name', 'entity_type', 'from_env', 'from_path', 'from_version', 'get_output_dir',
       'get_preset', 'get_publish_dir', 'get_work_dir', 'project', 'project_id', 'project_name', 'refresh', 'step',
       'step_name', 'task', 'task_id', 'task_name', 'to_env', 'write_to_file']


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查文件和 rigging 的最大版本是否匹配
    """
    try:
        task_id = process_data["task_id"]
        tc = TaskContext(task_id) or TaskContext.from_env()
        entity_name = tc.entity_name

        rigging_tc = TaskContext("189602")
        rigging_latest_version = rigging_tc.task.latest_published_version.code
        rigging_latest_ma = os.path.join(
            rigging_tc.get_publish_dir(), rigging_latest_version,  entity_name+ '.ma').replace('\\', '/')
        if not os.path.isfile(rigging_latest_ma):
            return "未找到最新的绑定文件: {}".format(rigging_latest_ma)

        n_root = process_data.get('root', '|Root_grp')
        pm.lockNode(n_root, lock=False)
        l_attrs = pm.listAttr(n_root)
        rigging = 'rigging'
        if not rigging + 'Version' in l_attrs:
            pm.addAttr(n_root, shortName=rigging + 'v', longName=rigging + 'Version', dt="string")
        if not rigging + 'Path' in l_attrs:
            pm.addAttr(n_root, shortName=rigging + 'p', longName=rigging + 'Path', dt="string")

        pm.setAttr(n_root + "." + rigging + "Version", rigging_latest_version.split('.')[-1], type="string")
        pm.setAttr(n_root + "." + rigging + "Path", rigging_latest_ma, type="string")

    except:
        return traceback.format_exc()
