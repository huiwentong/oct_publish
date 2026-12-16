# -*- coding: utf-8 -*-
import json
import os
import traceback
import pymel.core as pm
import maya.utils as utils
from oct.pipeline.path_acs import unlock_path


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    "导出 trace_data 文件"
    try:
        def process():
            trace_data = process_data.get('trace_data') or {}
            default_root = '|Root_grp'
            n_root = process_data.get("root", default_root)
            if isinstance(n_root, pm.nt.DagNode):
                try:
                    n_root = n_root.longName()
                except (RuntimeError, pm.MayaNodeError):
                    n_root = default_root
                    if logger:
                        logger.warning(f"根节点引用已失效，尝试使用 {default_root}")

            if pm.objExists(n_root):
                n_root = pm.PyNode(n_root)
                extra_attrs = pm.listAttr(n_root, userDefined=True)
                for attr in extra_attrs:
                    trace_data[attr] = n_root.getAttr(attr).replace("\\", "/")
            elif logger:
                logger.warning(u"找不到最高层级的组 {}".format(n_root))

            version_dir = process_data['version_dir']
            unlock_path(version_dir)
            process_data_path = os.path.join(version_dir, 'trace_data.json')
            with open(process_data_path, 'w', encoding='utf-8') as f:
                json.dump(trace_data, f, indent=4)

        utils.executeInMainThreadWithResult(process)

    except Exception:
        return traceback.format_exc()
