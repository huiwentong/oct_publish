# -*- coding: utf-8 -*-
import os
import sys
import time
import traceback
import subprocess
from publish_components.utils import images
from oct.pipeline.task_context import TaskContext
from publish_core.database.entity import get_user, SGEntity

def main(submit_data:dict, process_data:dict, parent_widget=None, logger=None):
    """
    在 Shotgun 上创建版本，添加当日Daily
    """

    try:
        # 优先用 process_data 里的提交人（PublishCli.user 注入，全项目只有这一个写入方）。
        # 农场端的 Deadline 任务靠这个键把版本归属到真正的提交人身上，
        # 否则 get_user() 走 getpass.getuser() 会取到农场机器的服务账号。
        # GUI / CLI 下两者是同一个人，行为不变。
        user = process_data.get("user") or get_user().tiny_raw()
        task_id = process_data.get("task_id")
        tc = TaskContext(task_id) or TaskContext.from_env()
        version_dir = process_data.get("version_dir")
        version_name = process_data.get("version_name")
        v_dir_preview = process_data.get("v_dir_preview")
        publish_mode = process_data.get("publish_type")
        comment = process_data.get("comment")
        auto_description = process_data.get("auto_description", {})
        if auto_description:
            texts = []
            for desp, content in auto_description.items():
                texts.append('{}: {}'.format(desp, content))
            comment += "\n({})".format("\n".join(texts))

        if sys.platform.startswith('win'):
            local_path = version_dir.replace('/', '\\') + '\\'
        else:
            local_path = version_dir + '/'

        ############################################# Create SG Version ################################################
        entity_dict = {"id": tc.entity.id, "type": tc.entity.type}
        sg_task_dict = {"id": task_id, "type": tc.task.type}
        project_dict = {"id": tc.project.id, "type": tc.project.type}
        tag_entity = SGEntity('Tag', process_data.get("publish_tag_id"))
        tag_list = [tag_entity.name]
        d_version = {
            'project': project_dict,
            'entity': entity_dict,
            'sg_task': sg_task_dict,
            'code': version_name,
            'description': comment,
            'user': user,
            'sg_version_type': publish_mode,
            'tag_list': tag_list,
            'created_by': user,
            'sg_path_to_v_folder': version_dir,
            'sg_path_to_movie': v_dir_preview,
            'sg_version_folder': {
                'local_path': local_path,
                'name': version_name,
                'content_type': None,
                'link_type': 'local'
            }
        }
        res_x, res_y, duration = images.get_info_by_ffprobe(v_dir_preview)

        if duration:
            d_version['frame_count'] = duration
            process_data["preview_duration"] = duration

        if publish_mode in ["Publish", "Submit"]:
            d_version['sg_path_to_geometry'] = process_data.get("v_dir_ma_file") or process_data.get("v_dir_katana")

        sg = tc.task.sg_client()
        # 建版本之后的步骤（转码、上传、播放列表）失败重跑时，复用上次已建的版本，避免 SG 上出现同名重复版本。
        # 同一窗口返回表单重新提交会残留旧的 sg_version，所以要核对版本名和任务。
        v_info = None
        if process_data.get('sg_version'):
            v_info = sg.find_one('Version', [['id', 'is', process_data['sg_version']['id']],
                                             ['code', 'is', version_name],
                                             ['sg_task', 'is', sg_task_dict]])
        if v_info:
            logger.info("reuse sg version: {} {}".format(version_name, v_info['id']))
        else:
            v_info = sg.create('Version', d_version)
        # 下游关联组件使用本次创建的确切 ID，禁止用 latest 反查。
        process_data['sg_version'] = {'type': 'Version', 'id': v_info['id']}

        ############################################# Uploaded Version Movie ###########################################
        if os.path.exists(v_dir_preview):
            convert_output = None
            if v_dir_preview.endswith(".mov") and tc.entity_type == "Shot":
                convert_output = os.getenv("temp") + "/" + os.path.basename(v_dir_preview)
                convert_command = ("rez-env ffmpeg -- ffmpeg -i {}  "
                                   "-y -strict experimental -vcodec libx264 -vf \"pad=ceil(iw/2)*2:ceil(ih/2)*2\" "
                                   "-pix_fmt yuv420p -g 30 -vprofile high -bf 0 -crf 23 {}"
                                   "").format(v_dir_preview, convert_output)
                logger.info("create sg mov cmd: {}".format(convert_command))
                # 必须指定 stdin，否则会继承 Maya 的标准输入句柄，句柄失效时报 WinError 6
                sp = subprocess.Popen(convert_command, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      universal_newlines=True)
                stdout, stderr = sp.communicate()
                print(stderr)

            if convert_output and os.path.exists(convert_output):
                sg.upload('Version', v_info['id'], convert_output, "sg_uploaded_movie")
            else:
                sg.upload('Version', v_info['id'], v_dir_preview, "sg_uploaded_movie")
        else:
            logger.info('no preview file: {}'.format(v_dir_preview))

        ############################################# Connection Playlist###############################################

        cur_time = time.gmtime()
        time_str = time.strftime("%Y%m%d", cur_time)
        code_name = '_'.join([tc.project_name.upper(), 'Dailies', time_str])

        filters = [['project', 'is', project_dict], ['code', 'is', code_name]]
        if not sg.find_one('Playlist', filters):
            data = {}
            data['project'] = project_dict
            data['code'] = code_name
            sg.create('Playlist', data)

        playlist = sg.find_one('Playlist', filters, ['id'])

        conn_data = {'playlist': {'type': 'Playlist', 'id': playlist['id']},
                     'version': {'type': 'Version', 'id': v_info['id']}}

        sg.create('PlaylistVersionConnection', conn_data)

    except:
        return traceback.format_exc()


