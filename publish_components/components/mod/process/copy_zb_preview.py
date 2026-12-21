import os
import shutil
import traceback

from oct.pipeline.path_acs import unlock_path


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """复制 ZB 预览图到当前版本的 zb_preview 目录"""
    try:
        source = submit_data.get("zb_preview")
        if source and source != "None":
            preview_dir = os.path.join(process_data["version_dir"], "zb_preview")
            os.makedirs(preview_dir, exist_ok=True)
            target = os.path.join(preview_dir, os.path.basename(source))
            if os.path.exists(target):
                unlock_path(target)
            shutil.copy2(source, target)
            if logger:
                logger.info(f"ZB preview: {target}")
    except Exception:
        return traceback.format_exc()
