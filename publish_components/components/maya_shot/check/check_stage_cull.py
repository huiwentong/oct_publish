# -*- coding: utf-8 -*-
import traceback

import maya.utils as utils

from oct_maya.tools.lay.usd_lay_manager_new.core import has_asb_camera_cull, restore_asb_camera_cull
from publish_components.utils.maya_utils import asb_build


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查 ASB stage 是否还挂着相机裁剪层, 发布前必须还原
    """
    # 相机裁剪 (USD Lay Manager 辅助功能集) 把视野外的 prim 写成 active=False, 以 sublayer 挂在 root layer 上。
    # 发布只拷贝 root usda, 带着裁剪层发布会让下游缺物体 (或引用到不存在的裁剪层文件)。
    try:
        def check():
            asb_build.init_usd()
            if has_asb_camera_cull():
                return u"ASB stage 挂着相机裁剪层, 请点击 Fix 或在 USD Lay Manager 辅助功能集里点 \"还原相机裁剪\""
            return ""

        result = utils.executeInMainThreadWithResult(check)
        if result:
            return result
    except:
        return traceback.format_exc()


def fix(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """撤销相机裁剪"""
    try:
        def repair():
            asb_build.init_usd()
            restore_asb_camera_cull()
            logger.info(u"AUTO FIX: 已还原 ASB 相机裁剪")
            return ""

        return utils.executeInMainThreadWithResult(repair)
    except:
        return traceback.format_exc()
