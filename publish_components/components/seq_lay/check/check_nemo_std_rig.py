# -*- coding: utf-8 -*-
import os
import re
import traceback

import maya.cmds as cmds
import maya.utils as utils


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查 Nemo 绑定都有对应的标准绑定文件
    """
    # 场次允许用 Nemo 绑定发布，切回标准绑定由 Deadline 拆镜头 / 导 fbx 时做（替换规则和这里一致）。
    # 本地只确认标准绑定文件存在，免得到农场上才失败。
    try:
        def check():
            not_found = []
            for ref in cmds.file(q=True, r=True) or []:
                rfn = cmds.file(ref, q=True, rfn=True)
                if 'rigging_nemo' in ref and not cmds.file(rfn=rfn, q=True, deferReference=True):
                    ref = re.sub(r"\{\d+\}$", "", ref)
                    maya_rig = ref.replace('rigging_nemo_low', 'rigging').replace('rigging_nemo', 'rigging')
                    if not os.path.isfile(maya_rig):
                        not_found.append('{0}: {1}'.format(rfn, maya_rig))
            return not_found

        not_found = utils.executeInMainThreadWithResult(check)
        if not_found:
            return u"以下 Nemo 绑定找不到对应的标准绑定文件，Deadline 上无法替换:\n" + '\n'.join(not_found)
    except:
        return traceback.format_exc()
