# -*- coding: utf-8 -*-
import logging
import os
import shutil
import sys
import traceback

from oct.pipeline import path_acs
from oct.pipeline.path_acs import old_get_path
from oct.pipeline.task_context import TaskContext
from publish_core.database.entity import get_user
from publish_components.components.gen.process import copy_preview_to_v_dir
from publish_components.components.gen.process import sym_link_no_num_version


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """发布并注册 camera 任务版本"""
    def get_camera_task_id(sg, project, entity, user):
        """复用同项目、同资产的 LDV camera 任务，返回任务 ID。"""
        step = sg.find_one('Step', [
            ['entity_type', 'is', 'Asset'], ['code', 'is', 'LDV'],
        ], ['id'])
        if not step:
            raise RuntimeError('找不到 Asset 的 LDV Step，无法创建 camera 任务')
        step_link = {'type': 'Step', 'id': step['id']}
        task = sg.find_one('Task', [
            ['project', 'is', project], ['entity', 'is', entity],
            ['content', 'is', 'camera'], ['step', 'is', step_link],
        ], ['id'])
        if task:
            sg.update('Task', task['id'], {'task_assignees': [user]})
        else:
            task = sg.create('Task', {
                'project': project, 'entity': entity, 'content': 'camera',
                'step': step_link, 'task_assignees': [user],
            })
        return task['id']

    abc_paths = process_data.get('template_abc_paths') or []
    version_dir = None
    try:
        if abc_paths:
            # 模型流程已生成合并预览，直接复用，避免相机发布再次拼接。
            source_preview = process_data['v_dir_preview']
            task_id = process_data.get('task_id')
            tc = TaskContext(task_id) if task_id else TaskContext.from_env()
            sg = tc.task.sg_client()
            user = process_data.get('user') or get_user().tiny_raw()
            project = {'type': tc.project.type, 'id': tc.project.id}
            entity = {'type': tc.entity.type, 'id': tc.entity.id}
            camera_task_id = get_camera_task_id(sg, project, entity, user)
            process_data['camera_task_id'] = camera_task_id
            camera_tc = TaskContext(camera_task_id)
            camera_tc.refresh()
            version_name = camera_tc.task.next_version()
            version_key = version_name.rsplit('.', 1)[0]
            publish_type = process_data.get('publish_type', 'Dailies')
            mount_point = 'submit' if publish_type.lower() == 'submit' else 'publish'
            publish_root = old_get_path(
                mount_point=mount_point, show_name=tc.project_name.upper(),
                entity_type='Task', id=camera_task_id, create=True,
            )
            path_acs.unlock_path(publish_root)
            target_dir = publish_root + '/' + version_name
            version_dir = target_dir
            preview_path = version_dir + '/preview/' + version_name + '.mov'
            abc_dir = version_dir + '/alembic'
            for directory in (version_dir + '/preview', abc_dir):
                path_acs.make_dirs(directory)
                path_acs.unlock_path(directory, True)
            path_acs.unlock_path(version_dir)

            camera_data = {
                'task_id': camera_task_id, 'publish_type': publish_type,
                'publish_root': publish_root, 'version_name': version_name,
                'version_dir': version_dir,
                'version_dir_no_num': publish_root + '/' + version_key,
                'v_dir_preview': preview_path, 'v_dir_abc': abc_dir,
                'preview_paths': [source_preview],
            }
            error = copy_preview_to_v_dir.main(submit_data, camera_data, parent_widget, logger)
            if error:
                raise RuntimeError(error)
            for source in abc_paths:
                shutil.copy2(source, os.path.join(abc_dir, os.path.basename(source)))
            if process_data.get('camera_pivots_path'):
                shutil.copy2(process_data['camera_pivots_path'], os.path.join(abc_dir, 'camera_pivots.json'))

            error = sym_link_no_num_version.main(submit_data, camera_data, parent_widget, logger)
            if error:
                raise RuntimeError(error)
            local_path = (version_dir.replace('/', '\\') + '\\'
                          if sys.platform.startswith('win') else version_dir + '/')
            description = '\n'.join(filter(None, [
                process_data.get('comment'),
                '从 model 版本 {} 发布 camera'.format(process_data['version_name']),
            ]))
            version = sg.create('Version', {
                'project': project, 'entity': entity,
                'sg_task': {'type': 'Task', 'id': camera_task_id},
                'code': version_name, 'description': description,
                'user': user, 'created_by': user, 'sg_version_type': publish_type,
                'sg_path_to_v_folder': version_dir, 'sg_path_to_movie': preview_path,
                'sg_version_folder': {
                    'local_path': local_path, 'name': version_name,
                    'content_type': None, 'link_type': 'local',
                },
            })
            camera_data['sg_version'] = {'type': 'Version', 'id': version['id']}
            process_data['camera_publish_data'] = camera_data
            process_data['camera_sg_version'] = camera_data['sg_version']
            sg.upload('Version', version['id'], preview_path, 'sg_uploaded_movie')
            logger.info('camera 发布完成：{} (Task {})'.format(version_name, camera_task_id))
        else:
            logger.info('本次没有导出模板 ABC，跳过 camera 发布')
    except Exception:
        return traceback.format_exc()
    finally:
        # 包括注册或上传失败的情况，已写入的版本目录也必须恢复只读。
        if version_dir and os.path.isdir(version_dir):
            try:
                path_acs.lock_path(version_dir, True)
            except Exception:
                return traceback.format_exc()
