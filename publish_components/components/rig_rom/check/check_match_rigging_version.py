# -*- coding: utf-8 -*-
import traceback
import os
import re
from oct.pipeline.path_acs import old_get_path
from oct.pipeline.task_context import TaskContext
from publish_core.database.entity import FastSg
import pymel.core as pm
import maya.cmds as cmds
import maya.utils as utils

xxx = ['DoesNotExist', 'Meta', '_ShotgunModel__cached_data_to_instances', '_ShotgunModel__changed_fields', '__class__',
       '__delattr__', '__dict__', '__dir__', '__doc__', '__eq__', '__format__', '__ge__', '__getattr__',
       '__getattribute__', '__getitem__', '__gt__', '__hash__', '__init__', '__init_subclass__', '__le__', '__lt__',
       '__module__', '__ne__', '__new__', '__reduce__', '__reduce_ex__', '__repr__', '__setattr__', '__setitem__',
       '__sizeof__', '__str__', '__subclasshook__', '__weakref__', '_data', '_default_fields', '_default_order',
       '_sg_api_key', '_sg_client', '_sibling_tasks', 'check_sg_client', 'component_preset_tags', 'content', 'create',
       'delete', 'entity_type', 'filter', 'from_dict', 'get', 'get_component', 'get_or_create_component', 'get_path',
       'get_sg_script_name_by_key', 'is_dirty', 'latest_published_version', 'latest_submit_version',
       'latest_version_by_types', 'link_component', 'my_tasks', 'next_component_version', 'next_version', 'save',
       'sg_client', 'sibling_tasks', 'step', 'to_dict', 'upload', 'use_script', 'versions']


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查文件引用
    """
    try:
        print(process_data['v_dir_ma_file'])
        def process():
            task_id = process_data["task_id"]
            tc = TaskContext(task_id) or TaskContext.from_env()
            entity_name = tc.entity_name

            proj_name = tc.project_name
            filters = [
                ['project', 'name_is', proj_name],
                ['entity', 'name_is', entity_name],
                ['content', 'is', 'rigging'],
            ]
            fields = ['code']
            sg = FastSg().client
            rigging_id = sg.find_one('Task', filters=filters, fields=fields)['id']
            rigging_tc = TaskContext(rigging_id)
            latest_v = rigging_tc.task.latest_published_version.code.split('.')[-1]
            rigging_latest_version = '{}.rig.rigging.{}'.format(entity_name, latest_v)
            rigging_latest_ma = os.path.join(
                rigging_tc.get_publish_dir(), rigging_latest_version, entity_name + '.ma').replace('\\', '/')
            rigging_publish_ma = os.path.join(
                rigging_tc.get_publish_dir(), entity_name + '.rig.rigging', entity_name + '.ma').replace('\\', '/')
            if not os.path.isfile(rigging_latest_ma):
                return "未找到最新的绑定文件: {}".format(rigging_latest_ma)

            refs = cmds.file(q=1, r=1) or []
            if len(refs) != 1:
                return "引用文件数量不对"

            ref = refs[0]
            if ref.lower() != rigging_publish_ma.lower():
                return "引用文件不对，应该是 {}".format(rigging_publish_ma)

            process_data['trace_data'] = {
                'riggingVersion': rigging_latest_version.split('.')[-1],
                'riggingPath': rigging_latest_ma,
            }

        error_msg = utils.executeInMainThreadWithResult(process)
        if error_msg:
            return error_msg

    except:
        return traceback.format_exc()
