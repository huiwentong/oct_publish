# -*- coding: utf-8 -*-
import traceback
import importlib
import pymel.core as pm
import maya.mel as mel
import maya.utils as utils
from publish_components.utils.maya_utils import dialogs

def main(submit_data:dict, process_data:dict, parent_widget=None, logger=None):
    """
    检查 body_Geo 模型是不是对称的
    """
    try:
        def check():
            pm.select(clear=True)
            body_geo = '|Root_grp|Geo_grp|high|body|body_Geo'
            if not pm.objExists(body_geo):
                return []
            if not pm.pluginInfo("symmetry", query=True, loaded=True):
                pm.loadPlugin("symmetry.py", quiet=True)
            sym = importlib.import_module("symmetry")
            return sym.check_symmetry(body_geo)

        bad_vertices = utils.executeInMainThreadWithResult(check)
        if bad_vertices:
            msg = "body_Geo存在非对称点，选中了这些点！\n请自行判断是否影响下游并修复。如果这些穿插是允许存在的，请跳过该模块。"
            utils.executeInMainThreadWithResult(lambda: pm.select(bad_vertices, r=True))
            if parent_widget:
                result = dialogs.message_dialog("提示", msg, ["跳过检查", "停止提交"], parent=parent_widget)
                if result == "停止提交":
                    return msg
                else:
                    logger.warning("用户跳过了 '检查 body_Geo 模型是不是对称的' 检查项, 版本号:{v}"
                                   "\n{m}".format(v=process_data.get('version_num'), m=msg))
            else:
                return msg

    except:
        return traceback.format_exc()


#保留修复功能，repair_symmetry 可以设置保留，正侧还是负侧， 默认保留负侧，修复正侧
# def fix(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
#
#     try:
#         def repair():
#             body_geo = '|Root_grp|Geo_grp|high|body|body_Geo'
#             if not pm.pluginInfo("symmetry", query=True, loaded=True):
#                 pm.loadPlugin("symmetry.py", quiet=True)
#             if pm.objExists(body_geo):
#                 sym = importlib.import_module("symmetry")
#                 sym.repair_symmetry(body_geo)
#
#         utils.executeInMainThreadWithResult(repair)
#     except:
#         return traceback.format_exc()