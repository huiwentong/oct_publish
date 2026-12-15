import traceback
import pymel.core as pm
import maya.cmds as cmds
import maya.utils as utils


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    Visibility 的 displayType 通道是否连接模型的显示属性，如果没有将会自动链接
    """
    try:
        def process():
            source_attr = "Visibility.displayType"
            dest_attr = "Geo_grp.overrideDisplayType"
            dest_enabled_attr = "Geo_grp.overrideEnabled"

            if all([
                cmds.objExists(source_attr),
                cmds.objExists(dest_attr),
                cmds.objExists(dest_enabled_attr)
            ]):
                # 1. 解除节点级别的锁定
                cmds.lockNode("Visibility", lock=False)
                cmds.lockNode("Geo_grp", lock=False)

                # 2. 防御性编程：解除属性级别的锁定（防止属性被单独 Lock）
                if cmds.getAttr(dest_attr, lock=True):
                    cmds.setAttr(dest_attr, lock=False)
                if cmds.getAttr(dest_enabled_attr, lock=True):
                    cmds.setAttr(dest_enabled_attr, lock=False)

                # 3. 设置 overrideEnabled (这个属性通常没有被连接，可以直接 set)
                pm.setAttr(dest_enabled_attr, 1)

                # 4. 核心修复：检查 overrideDisplayType 是否已有其他连接
                connections = cmds.listConnections(dest_attr, source=True, destination=False, plugs=True) or []

                if source_attr in connections:
                    # 已经是我们想要的连接，无需操作
                    logger.info(f"连接已存在: {source_attr} -> {dest_attr}")
                else:
                    # 如果没有连接，或者有其他的旧连接，直接使用 force=True 强行覆盖/连接
                    # force=True 会自动断开旧连接并连上新的，且不会报错
                    cmds.connectAttr(source_attr, dest_attr, force=True)

                    if connections:
                        logger.info(f"发现旧连接 {connections}，已强制覆盖为: {source_attr} -> {dest_attr}")
                    else:
                        logger.info(f"无历史连接，已新建连接: {source_attr} -> {dest_attr}")

            else:
                logger.warning(
                    "属性不存在： Visibility.displayType, Geo_grp.overrideDisplayType, 或 Geo_grp.overrideEnabled")

        result = utils.executeInMainThreadWithResult(process)
        if result:
            return result

    except:
        return traceback.format_exc()