# -*- coding: utf-8 -*-
import os
import traceback

from oct.pipeline.path_acs import old_get_path
from oct.pipeline.task_context import TaskContext
from publish_components.utils.qt_dialogs import message_dialog


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """检查 lookdev 相机是否提交"""
    def has_camera(version_dir):
        return all(os.path.isfile(os.path.join(version_dir, 'alembic', name)) for name in (
            'camCloseup.abc', 'camUpper.abc', 'camWhole.abc',
            'colorpanelsCloseup.abc', 'colorpanelsUpper.abc', 'colorpanelsWhole.abc',
        ))

    try:
        task_id = process_data.get('task_id')
        tc = TaskContext(task_id) if task_id else TaskContext.from_env()
        asset_root = old_get_path(
            mount_point='publish', show_name=tc.project_name.upper(),
            entity_type='Asset', id=tc.entity.id,
        )
        mod_dir = os.path.join(asset_root, 'mod', tc.entity.code + '.mod.model')
        camera_dir = os.path.join(asset_root, 'ldv', tc.entity.code + '.ldv.camera')
        if not has_camera(mod_dir):
            sg = tc.task.sg_client()
            camera_task = sg.find_one('Task', [
                ['project', 'is', {'type': 'Project', 'id': tc.project.id}],
                ['entity', 'is', {'type': 'Asset', 'id': tc.entity.id}],
                ['content', 'is', 'camera'], ['step.Step.code', 'is', 'LDV'],
            ], ['id'])
            camera_exists = False
            if camera_task:
                camera_root = old_get_path(
                    mount_point='publish', show_name=tc.project_name.upper(),
                    entity_type='Task', id=camera_task['id'],
                )
                camera_dir = os.path.join(camera_root, tc.entity.code + '.ldv.camera')
                camera_exists = has_camera(camera_dir)
            if not camera_exists:
                msg = '当前资产 {} 尚未提交完整相机!!!'.format(tc.entity.code)
                if parent_widget:
                    result = message_dialog(
                        '提示', msg, ['跳过检查', '停止提交'], parent=parent_widget)
                    if result == '停止提交':
                        return msg
                    if logger:
                        logger.warning('用户跳过了相机提交检查，版本号:{}'.format(
                            process_data.get('version_num')))
                else:
                    return msg

    except Exception:
        return traceback.format_exc()
