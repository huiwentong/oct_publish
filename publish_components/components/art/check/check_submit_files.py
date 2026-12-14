#!/usr/bin/env python
# -*- coding:utf-8 -*-
import os
import traceback


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
检查上传的文件是否存在
    """
    try:
        error_list = []
        main_art_file = submit_data.get("main_art_file", "")
        other_art_files = [f for f in submit_data.get("other_art_files", []) if f]
        if not os.path.exists(str(main_art_file)):
            error_list.append(main_art_file)

        for f in other_art_files:
            if not os.path.exists(str(f)):
                error_list.append(f)

        if error_list:
            return u"文件不存在: {}".format(', '.join(error_list))

    except:
        return traceback.format_exc()
