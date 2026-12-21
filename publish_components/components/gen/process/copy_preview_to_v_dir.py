# -*- coding: utf-8 -*-
import os
import shutil
import traceback
from publish_components.utils import create_shot_mov
from publish_core.database.entity import SGEntity
from oct.pipeline.path_acs import old_get_path, lock_path, unlock_path, make_dirs

def main(submit_data:dict, process_data:dict, parent_widget=None, logger=None):
    """
    向版本文件夹 拷贝/创建 版本预览mov文件
    """

    preview_relock = False   # 本组件解锁了已有的 preview 目录，出错时要锁回去
    try:
        v_dir_preview = process_data.get("v_dir_preview")
        l_preview_files = process_data.get("preview_paths", [])
        task = SGEntity('Task', process_data['task_id'])
        entity = task.entity
        # 目标已存在（如之前发布失败留下、已被 lock_v_dir 锁住的同号目录）时，
        # create_v_dir 只解锁了版本目录本身，这里递归解锁 preview 再覆盖，做法同 mod/copy_preview_to_v_dir
        if os.path.exists(v_dir_preview):
            unlock_path(os.path.dirname(v_dir_preview), True)
            preview_relock = True
            logger.warning(u'版本目录已有预览文件，将覆盖：' + v_dir_preview)
        if len(l_preview_files) and l_preview_files[0].lower().endswith('.mov'):
            src = l_preview_files[0]
            dst = v_dir_preview
            shutil.copyfile(src, dst)
        else:
            l_img_files = l_preview_files[:]
            if entity.type == "Shot" and \
                task.step.code in ['Ef', 'Lgt', 'Cm'] and \
                    entity.sg_cut_duration:
                duration = entity.sg_cut_duration
            else:
                duration = len(l_img_files)

            if l_img_files:
                is_deadline_job = process_data.get("is_deadline_job")
                if is_deadline_job:
                    create_shot_mov.create(l_img_files, v_dir_preview, duration, use='ffmpeg')
                else:
                    create_shot_mov.create(l_img_files, v_dir_preview, duration)

            logger.info('v_dir_preview: ' + v_dir_preview)
            if not os.path.isfile(v_dir_preview):
                return u"输出预览文件失败: " + v_dir_preview
    except:
        error = traceback.format_exc()
        # 出错时后面的 lock_v_dir 不会执行，把刚解锁的 preview 锁回去，不留可写的旧文件；
        # 只锁 preview：锁整个版本目录会让同号重提时其它组件写子目录失败
        if preview_relock:
            try:
                lock_path(os.path.dirname(v_dir_preview), True)
            except Exception:
                logger.warning(u'预览目录重新加锁失败：' + traceback.format_exc())
        return error


