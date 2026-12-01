# -*- coding: utf-8 -*-
import os
import shutil
import traceback
from publish_core.database.entity import SGEntity
from oct.pipeline.path_acs import old_get_path, unlock_path, make_dirs
from oct.pipeline.task_context import TaskContext
from oct.pipeline.path_acs import unlock_path, lock_path


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    上传文件
    """

    try:
        main_rom_file = submit_data.get("main_rom_file", "")
        other_rom_files = submit_data.get("other_rom_files", [])
        version_dir = process_data.get("version_dir")
        submit_type = process_data.get("submit_type")
        print("submit_type: {}".format(submit_type))

        v_main_dir = version_dir + '/' + 'main'
        v_other_dir = version_dir + '/' + 'other'
        unlock_path(version_dir)
        make_dirs(v_main_dir)
        make_dirs(v_other_dir)

        shutil.copy2(main_rom_file, os.path.join(v_main_dir, os.path.basename(main_rom_file)))
        print(main_rom_file + "->" + v_main_dir)

        for f in other_rom_files:
            shutil.copy2(f, v_other_dir + '/' + os.path.basename(f))
            print(f + "->" + v_other_dir)

        lock_path(version_dir, True)






    except:
        return traceback.format_exc()
