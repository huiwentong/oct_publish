# -*- coding: utf-8 -*-
import logging
import os
import subprocess
import sys
import tempfile
import time
import traceback

from oct.pipeline.task_context import TaskContext
from publish_components.utils import images
from publish_core.database.entity import get_user, SGEntity


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """为原任务创建发布版本；低绑标签额外为 rigging_low 创建版本，上传预览并关联 Daily。"""

    def upload_preview():
        """镜头 MOV 转码后上传，其他预览直接上传。"""
        if preview_exists:
            if preview_path.endswith('.mov') and tc.entity_type == 'Shot':
                # 独立临时目录避免输入输出同名或并行发布互相覆盖。
                with tempfile.TemporaryDirectory(prefix='publish_preview_') as temp_dir:
                    output_path = os.path.join(temp_dir, os.path.basename(preview_path))
                    command = [
                        'rez-env', 'ffmpeg', '--', 'ffmpeg', '-i', preview_path,
                        '-y', '-strict', 'experimental', '-vcodec', 'libx264',
                        '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2',
                        '-pix_fmt', 'yuv420p', '-g', '30', '-vprofile', 'high',
                        '-bf', '0', '-crf', '23', output_path,
                    ]
                    logger.info('create sg mov cmd: {}'.format(subprocess.list2cmdline(command)))
                    result = subprocess.run(
                        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        universal_newlines=True,
                    )
                    if result.returncode:
                        raise RuntimeError('预览转码失败：\n{}'.format(result.stdout))
                    for version_link in version_links:
                        sg.upload('Version', version_link['id'], output_path, 'sg_uploaded_movie')
            else:
                for version_link in version_links:
                    sg.upload('Version', version_link['id'], preview_path, 'sg_uploaded_movie')
        else:
            logger.info('no preview file: {}'.format(preview_path))

    def add_to_daily():
        """复用或创建当日播放列表，只关联原任务版本。"""
        date = time.strftime('%Y%m%d', time.gmtime())
        code = '{}_Dailies_{}'.format(tc.project_name.upper(), date)
        filters = [['project', 'is', project_link], ['code', 'is', code]]
        playlist = sg.find_one('Playlist', filters, ['id'])
        if not playlist:
            playlist = sg.create('Playlist', {'project': project_link, 'code': code})
        sg.create('PlaylistVersionConnection', {
            'playlist': {'type': 'Playlist', 'id': playlist['id']},
            'version': process_data['sg_version'],
        })

    try:
        # 1. 准备数据：优先使用提交人，避免农场服务账号成为负责人。
        user = process_data.get('user') or get_user().tiny_raw()
        task_id = process_data.get('task_id')
        tc = TaskContext(task_id) if task_id else TaskContext.from_env()
        sg = tc.task.sg_client()
        project_link = {'type': tc.project.type, 'id': tc.project.id}
        entity_link = {'type': tc.entity.type, 'id': tc.entity.id}
        task_link = {'type': tc.task.type, 'id': tc.task.id}
        publish_tag_id = process_data.get('publish_tag_id')
        publish_mode = process_data.get('publish_type')
        version_dir = process_data.get('version_dir')
        version_name = process_data.get('version_name')
        preview_path = process_data.get('v_dir_preview')
        preview_exists = bool(preview_path and os.path.exists(preview_path))
        comment = process_data.get('comment') or ''
        auto_description = process_data.get('auto_description', {})
        if auto_description:
            details = '\n'.join('{}: {}'.format(key, value) for key, value in auto_description.items())
            comment += '\n({})'.format(details)

        local_path = (version_dir.replace('/', '\\') + '\\'
                      if sys.platform.startswith('win') else version_dir + '/')
        version_data = {
            'project': project_link,
            'entity': entity_link,
            'code': version_name,
            'description': comment,
            'user': user,
            'sg_version_type': publish_mode,
            'tag_list': [SGEntity('Tag', publish_tag_id).name],
            'created_by': user,
            'sg_path_to_v_folder': version_dir,
            'sg_path_to_movie': preview_path,
            'sg_version_folder': {
                'local_path': local_path,
                'name': version_name,
                'content_type': None,
                'link_type': 'local',
            },
        }
        if preview_exists:
            _, _, duration = images.get_info_by_ffprobe(preview_path)
            if duration:
                version_data['frame_count'] = duration
                process_data['preview_duration'] = duration
        if publish_mode in ('Publish', 'Submit'):
            version_data['sg_path_to_geometry'] = (
                process_data.get('v_dir_ma_file') or process_data.get('v_dir_katana')
            )

        # 2. 保留原任务；低绑任务限定当前项目和实体，负责人设为当前提交人。
        task_links = [task_link]
        if publish_tag_id == 1131:
            original_task = sg.find_one('Task', [
                ['id', 'is', task_link['id']],
            ], ['task_assignees'])
            assignees = original_task['task_assignees'] or []
            if not any(
                assignee['type'] == user['type'] and assignee['id'] == user['id']
                for assignee in assignees
            ):
                sg.update('Task', task_link['id'], {
                    'task_assignees': [user],
                }, multi_entity_update_modes={'task_assignees': 'add'})

            rigging_low_task = sg.find_one('Task', [
                ['project', 'is', project_link],
                ['entity', 'is', entity_link],
                ['content', 'is', 'rigging_low'],
            ], ['id'])
            if rigging_low_task:
                sg.update('Task', rigging_low_task['id'], {'task_assignees': [user]})
            else:
                rigging_low_task = sg.create('Task', {
                    'project': project_link,
                    'entity': entity_link,
                    'content': 'rigging_low',
                    'step': {'type': 'Step', 'id': tc.step.id},
                    'task_assignees': [user],
                })
            rigging_low_task_link = {'type': 'Task', 'id': rigging_low_task['id']}
            if rigging_low_task_link != task_link:
                task_links.append(rigging_low_task_link)

        # 3. 分别创建版本；下游仍使用原任务版本，低绑版本单独记录。
        version_links = []
        for target_task in task_links:
            target_version_data = dict(version_data, sg_task=target_task)
            if publish_tag_id == 1131:
                # 每个任务独立生成名称，避免低绑命名污染原任务或下一次循环。
                name_parts = version_name.rsplit('.', 2)
                name_parts[-2] = 'rigging_low' if target_task == rigging_low_task_link else tc.task_name
                target_version_data['code'] = '.'.join(name_parts)
            version = sg.create('Version', target_version_data)
            version_link = {'type': 'Version', 'id': version['id']}
            version_links.append(version_link)
            if target_task == task_link:
                process_data['sg_version'] = version_link
            if publish_tag_id == 1131 and target_task == rigging_low_task_link:
                process_data['rigging_low_sg_version'] = version_link

        # 4. 上传预览，再关联当日 Daily。
        upload_preview()
        add_to_daily()
    except Exception:
        return traceback.format_exc()
