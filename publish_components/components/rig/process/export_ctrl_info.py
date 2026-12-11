#!/usr/bin/env python  
# -*- coding:utf-8 -*-
import os
import traceback
import json
import maya.cmds as cmds
import maya.utils as utils
from nemo.filter import scene_collect


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
整理rig文件
    """
    try:
        def check_unreadable_attributes_like_nemo_scene_collect(root_group="Root_grp"):
            """
            由于 nemo.filter.scene_collect 会报错，这里做一个预先检查，
            和 nemo.filter.scene_collect 的过滤方法一样，尝试能不能读取到，
            如果有问题就报错
            """
            if not cmds.objExists(root_group):
                return u"{} 组不存在".format(root_group)
            all_children = cmds.listRelatives(
                root_group,
                allDescendents=True,
                path=True
            ) or []
            checked = set()
            problems = []
            for node in all_children:
                if cmds.nodeType(node) != "nurbsCurve":
                    continue
                parents = cmds.listRelatives(node, parent=True, path=True)
                if not parents:
                    continue
                ctrl = parents[0]
                if ctrl in checked:
                    continue
                checked.add(ctrl)
                _attributes = (cmds.listAttr(ctrl, k=True) or []) + \
                              (cmds.listAttr(ctrl, cb=True) or [])
                for attr in _attributes:
                    plug = "{}.{}".format(ctrl, attr)
                    try:
                        cmds.getAttr(plug)
                    except Exception as e:
                        raise RuntimeError(
                            "发现不能被读取的属性，已中断检查：{}，错误信息：{}".format(plug, str(e))
                        )
            return True

        def getRigInfo():
            check_unreadable_attributes_like_nemo_scene_collect("Root_grp")
            allTrans = cmds.listRelatives("Rig_grp", ad=1, c=1, ni=1, type="transform", path=1)

            keyables = scene_collect.get_controllers("*")
            if "L_ArmSettings_ctrl" in keyables:
                process_data["is_timeline"] = True

            extras = set()
            for k in scene_collect.get_controllers("*"):
                extras.add(scene_collect.get_extra(k))

            rigInfo = {
                "keyable": {},
                "extra": {},
                "fixed": {}
            }
            for t in allTrans:
                if cmds.nodeType(t) not in ["transform", "joint"]:
                    continue
                defaultValues = {}
                for attr in scene_collect.list_channel_box(t):
                    if attr in ['translateX', 'translateY', 'translateZ', 'rotateX', 'rotateY', 'rotateZ', 'scaleX',
                                'scaleY',
                                'scaleZ']:
                        if cmds.listConnections(t + "." + attr[:-1], d=0, s=1):
                            continue
                    if cmds.listConnections(t + "." + attr, d=0, s=1):
                        continue
                    defaultValues[attr] = cmds.getAttr(t + "." + attr)
                if t in keyables:
                    rigInfo["keyable"][t] = defaultValues
                elif t in extras:
                    rigInfo["extra"][t] = defaultValues
                else:
                    rigInfo["fixed"][t] = defaultValues

            return rigInfo

        def export_ctrl_info(out_path):
            with open(out_path, 'w') as f:
                json.dump(getRigInfo(), f, ensure_ascii=True, indent=4)

        def process():
            version_dir = process_data.get('version_dir', '')
            out_path = os.path.join(version_dir, 'controller_data.json').replace('\\', '/')
            export_ctrl_info(out_path)

            return None

        result = utils.executeInMainThreadWithResult(process)
        if result:
            return result

    except:
        return traceback.format_exc()
