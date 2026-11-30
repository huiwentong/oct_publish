# -*- coding: utf-8 -*-
import json
import os
import traceback
import pymel.core as pm
from oct.pipeline.path_acs import unlock_path, lock_path


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    "导出 trace_data 文件"
    try:
        trace_data = {}
        n_root = process_data.get("root", '|Root_grp')
        if not pm.objExists(n_root):
            return u"找不到最高层级的组 |Root_grp"

        n_root = pm.PyNode(n_root)
        extra_attrs = pm.listAttr(n_root, userDefined=True)
        for attr in extra_attrs:
            trace_data[attr] = n_root.getAttr(attr).replace("\\", "/")

        version_dir = process_data['version_dir']
        unlock_path(version_dir)
        process_data_path = os.path.join(version_dir, 'trace_data.json')
        with open(process_data_path, 'w', encoding='utf-8') as f:
            json.dump(trace_data, f, indent=4)
        lock_path(version_dir, True)

    except Exception:
        return traceback.format_exc()
