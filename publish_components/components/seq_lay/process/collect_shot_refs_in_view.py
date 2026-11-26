# -*- coding: utf-8 -*-
import traceback

import maya.cmds as cmds
import maya.utils as utils

from oct_maya.utils.maya_utils.get_references_in_view import get_visible_references_from_camera


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    在本地算出各镜头相机能看到的 reference，写进 linked_task_info，Deadline 拆镜头时只加载这些资产
    """
    # 农场机没有 Nemo 许可证和 GPU，Nemo 绑定在农场上不求值、看不到 mesh，可见性只能在本地算。
    # 规则和 lay_seq_output_shot_2024 原来在农场上的剔除一致：镜头相机 nearClipPlane 设 0.1，
    # 帧范围用镜头节点在场次时间线上的 start_f / end_f；未加载的 reference 算不可见。
    # 结果经 write_shot_job_info 写进 seq_lay_shots.json，必须排在它之前。
    # Nemo 的变形默认只在 GPU 上，Maya 里的 mesh 停在原点的初始姿势，必须临时打开 .write 才会写回；
    # 没有动画的 Nemo 资产换帧时不会重算，打开 write 后还要 dgdirty 一次，否则 mesh 仍在原点。
    try:
        def collect():
            nemo = cmds.ls(type='Nemo') if 'Nemo' in cmds.allNodeTypes() else []
            writes = {n: cmds.getAttr(n + '.write') for n in nemo}
            try:
                for n in nemo:
                    cmds.setAttr(n + '.write', True)
                if nemo:
                    cmds.dgdirty(nemo)
                result = {}
                for shot, info in process_data['linked_task_info'].items():
                    cam = shot + '_cam'
                    near = cmds.getAttr(cam + '.nearClipPlane')
                    cmds.setAttr(cam + '.nearClipPlane', 0.1)
                    try:
                        result[shot] = sorted(get_visible_references_from_camera(
                            cam, frame_range=(info['start_f'], info['end_f'])))
                    finally:
                        # 只为算可见性临时改，恢复原值
                        cmds.setAttr(cam + '.nearClipPlane', near)
                return result
            finally:
                for n, w in writes.items():
                    cmds.setAttr(n + '.write', w)

        for shot, refs in utils.executeInMainThreadWithResult(collect).items():
            process_data['linked_task_info'][shot]['refs_in_view'] = refs
            logger.info(u'{0} 镜头内资产 {1} 个: {2}'.format(shot, len(refs), ' '.join(refs)))
    except:
        return traceback.format_exc()
