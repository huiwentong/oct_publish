# -*- coding: utf-8 -*-
import os
import shutil
import traceback

from publish_components.utils import create_shot_mov
from publish_components.utils.preview_mov import concat_mov
from publish_core.database.entity import SGEntity
from oct.pipeline.path_acs import unlock_path

def main(submit_data:dict, process_data:dict, parent_widget=None, logger=None):
    """
    向版本文件夹 拷贝/创建 版本预览mov文件
    """

    try:
        v_dir_preview = process_data["v_dir_preview"]
        preview_files = process_data["ordered_preview_paths"]
        preview_type = process_data["preview_type"]

        preview_dir = os.path.dirname(os.path.abspath(v_dir_preview))
        if not os.path.exists(v_dir_preview):
            os.makedirs(preview_dir, exist_ok=True)
        else:
            unlock_path(preview_dir, True)
        if preview_type in ('mov', 'regular_mov'):
            if preview_type == 'regular_mov':
                origin_dir = os.path.join(preview_dir, 'origin')
                os.makedirs(origin_dir, exist_ok=True)

                for path in preview_files:
                    target = os.path.join(origin_dir, os.path.basename(path))
                    if os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.abspath(target)):
                        shutil.copy2(path, target)
            if logger:
                logger.info("ordered_files: {}".format(preview_files))
            concat_mov(preview_files, v_dir_preview)
        else:
            # 图片保留原有持续帧数和镜头时长规则。
            task = SGEntity('Task', process_data['task_id'])
            entity = task.entity
            if (entity.type == "Shot" and task.step.code in ['Ef', 'Lgt', 'Cm']
                    and entity.sg_cut_duration):
                duration = entity.sg_cut_duration
            else:
                duration = len(preview_files)
            kwargs = {'use': 'ffmpeg'} if process_data.get("is_deadline_job") else {}
            create_shot_mov.create(preview_files, v_dir_preview, duration, **kwargs)

        if logger:
            logger.info('v_dir_preview: ' + v_dir_preview)
    except Exception:
        return traceback.format_exc()
