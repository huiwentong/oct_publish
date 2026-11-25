# -*- coding: utf-8 -*-
import traceback

import maya.cmds as cmds
import maya.utils as utils


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查 cam 组的 transform 不能有数值
    """
    # cam 组的位移 / 旋转 / 缩放必须保持默认值，相机动画只能做在相机自身上，否则下游缓存和渲染对不上。
    try:
        def check():
            if not cmds.objExists('|cam'):
                return u"没有 |cam 组"
            if len(cmds.ls('cam')) > 1:
                return u"cam 有重名"
            for attr in ['tx', 'ty', 'tz', 'rx', 'ry', 'rz']:
                if round(cmds.getAttr('|cam.{0}'.format(attr)), 6) != 0:
                    return u"|cam 组的 transform 有数值，请点击 Fix 归零"
            return ""

        result = utils.executeInMainThreadWithResult(check)
        if result:
            return result
    except:
        return traceback.format_exc()


def fix(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """把 cam 组的动画烘焙到组下相机上，再把组的位移 / 旋转归零并锁定"""
    try:
        def repair():
            if not cmds.objExists('|cam'):
                return u"没有 |cam 组，无法修复"
            attrs = ['tx', 'ty', 'tz', 'rx', 'ry', 'rz']
            start = cmds.playbackOptions(q=True, min=True)
            end = cmds.playbackOptions(q=True, max=True)
            cams = [cmds.listRelatives(shape, parent=True, fullPath=True)[0]
                    for shape in cmds.ls('|cam', dag=True, type='camera', long=True)]

            # 先用 locator 记下相机逐帧的世界空间位置
            locs = []
            for cam in cams:
                loc = cmds.spaceLocator()[0]
                locs.append(loc)
                cmds.parentConstraint(cam, loc)
            if locs:
                cmds.bakeResults(locs, t=(start, end), at=attrs, simulation=True)
                cmds.delete(cmds.listRelatives(locs, type='parentConstraint'))

            # 清掉组上的动画再归零，只 setAttr 的话 K 过帧的属性一换帧就被改回去
            for attr in attrs:
                plug = '|cam.{0}'.format(attr)
                cmds.setAttr(plug, lock=False)
                cmds.cutKey(plug, clear=True)
                cmds.setAttr(plug, 0)
                cmds.setAttr(plug, lock=True)

            # 反向约束回相机并烘焙，相机的世界空间运动保持不变
            if cams:
                for cam in cams:
                    for attr in attrs:
                        cmds.setAttr('{0}.{1}'.format(cam, attr), lock=False)
                for cam, loc in zip(cams, locs):
                    cmds.parentConstraint(loc, cam)
                cmds.bakeResults(cams, t=(start, end), at=attrs, simulation=True)
                cmds.delete(cmds.listRelatives(cams, type='parentConstraint'), locs)
                cmds.filterCurve(cmds.listConnections(cams, type='animCurve') or [])

            logger.info(u"AUTO FIX: |cam 组动画已烘焙到相机，组 transform 已归零并锁定")
            return ""

        def run():
            # 烘焙期间暂停视口刷新，逐帧求值时不重绘画面，速度快很多
            cmds.refresh(suspend=True)
            try:
                return repair()
            finally:
                cmds.refresh(suspend=False)

        return utils.executeInMainThreadWithResult(run)
    except:
        return traceback.format_exc()
