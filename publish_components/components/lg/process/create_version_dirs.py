from __future__ import annotations

import traceback
from oct.pipeline.path import get_path
from oct.pipeline import path_acs
from publish_components.utils.lgt_cmp_publish.files import DEFAULT_FILE_SYSTEM
from publish_components.utils.lgt_cmp_publish.lgt_processes import (
    create_version_dirs,
    publish_context,
)


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """创建新的 LGT 版本目录及其预览目录；已存在时拒绝覆盖。"""
    try:
        context = publish_context(process_data)
        publish_root = context["publish_root"]
        if DEFAULT_FILE_SYSTEM.dir_exists(publish_root):
            path_acs.unlock_path(publish_root)
        else:
            get_path(
                'publish',
                show_name=context['project_name'].upper(),
                entity_type='Task',
                id=context['task']['id'],
                create=True,
            )

        preview_dir = create_version_dirs(
            process_data, DEFAULT_FILE_SYSTEM, make_dirs=path_acs.make_dirs
        )
        path_acs.unlock_path(preview_dir, True)
        return ""
    except Exception:
        return traceback.format_exc()
