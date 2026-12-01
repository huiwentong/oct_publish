# -*- coding: utf-8 -*-
import os
import shutil
import traceback
from publish_core.database.entity import SGEntity
import maya.cmds as cmds
import maya.utils as utils
from oct.pipeline.path_acs import old_get_path, unlock_path, make_dirs
from oct.pipeline.task_context import TaskContext
from oct.pipeline.path_acs import unlock_path, lock_path


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    上传文件
    """

    try:
        def save_ma():
            cmds.file(rename=v_dir_ma_file)
            cmds.file(save=1, f=1, type="mayaAscii")

        version_dir = process_data.get("version_dir")
        unlock_path(version_dir)
        v_dir_ma_file = process_data['v_dir_ma_file']

        error_msg = utils.executeInMainThreadWithResult(save_ma)
        if error_msg:
            return error_msg

    except:
        return traceback.format_exc()
