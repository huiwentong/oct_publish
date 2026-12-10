# -*- coding: utf-8 -*-
import traceback, os
import subprocess
import importlib
from oct.pipeline.task_context import TaskContext
from publish_core.database.entity import get_step_short_name
from publish_components.utils.sg_helper import get_asset_kind, MAYA_SCENE_TAG, UE_SCENE_TAG

def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """提交deadline任务: Turntable"""

    try:
        task_id = process_data.get("task_id")
        tc = TaskContext(task_id) or TaskContext.from_env()
        formated_mov_dic = process_data.get('formated_mov_dic')

        def submit_to_deadline_turntable():
            proj_name = tc.project_name.lower()
            asset_name = tc.entity_name
            dept = get_step_short_name(tc.step)
            if dept == "mod" and not formated_mov_dic:
                version_info = process_data.get("sg_version", {})
                version_id = version_info.get("id")
                try:
                    api_module = importlib.import_module("oct_maya.tools.utils.oct_asset_turntable.core.api")
                    tt_api = api_module.TurntableAPI()
                    ma_utils = importlib.import_module("maya.utils")
                except Exception:
                    ma_utils = None
                    tt_api = None

                if ma_utils and tt_api:
                    info = ma_utils.executeInMainThreadWithResult(
                            lambda :tt_api.render_all_cameras(step=dept, data=None, version_id=version_id,
                                                              asset_name=asset_name, template_key="TT_3points",
                                                              remove_template=True))
                    result = info.get("message")
                    logger.info(result)

            else:
                task = tc.task_name
                env_dict = os.environ
                env_dict['REZ_CONFIG_FILE'] = r'\\192.168.15.15\pipeline\config\rezconfig.py'
                cmd = ["rez-env",
                       "oct_turntable_to_deadline",
                       "--",
                       "tt_to_deadline",
                       str(proj_name),
                       str(asset_name),
                       str(dept),
                       str(task)
                       ]
                subprocess.run(cmd, check=True, env=env_dict, creationflags=subprocess.CREATE_NO_WINDOW)
                logger.debug('run submitTurntableToDeadline args: {} {} {} {}'.format(proj_name, asset_name, dept, task))

        # Maya场景 / UE场景资产不做 turntable
        is_scene_asset = get_asset_kind(task_id) in (MAYA_SCENE_TAG, UE_SCENE_TAG)

        if not is_scene_asset and tc.entity.sg_asset_type.lower() in ["chr", "ch", "prop", "prp"]:
            submit_to_deadline_turntable()

    except Exception:
        return traceback.format_exc()
