# -*- coding: utf-8 -*-
import os
import sys
import time
import traceback
import subprocess
from publish_components.utils import images
from oct.pipeline.task_context import TaskContext
from publish_core.database.entity import get_user, SGEntity


def create_art_version(sg, project_dict, entity_dict, sg_task_dict, version_name, process_data,
                       comment, user, publish_mode, version_dir, v_dir_preview, local_path):
    print("project_dict: {}".format(project_dict))
    print("entity_dict: {}".format(entity_dict))
    print("sg_task_dict: {}".format(sg_task_dict))
    print("version_name: {}".format(version_name))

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

    v_info = sg.create('Version', d_version)
    return v_info


def get_mk2edit_art_version_data(sg, tc, process_data: dict):
    mk2edit_project =  {"type": "Project", "id": 142, }
    task_id = process_data.get("task_id")
    entity = sg.find_one(tc.entity.type, [
        ["project", "name_is", "mk2edit"],
        ["code", "is", tc.entity.code]])
    content = sg.find_one("Task", [["id", "is", task_id]], ["content"])["content"]
    step = {"type": "Step", "id": tc.step.id}

    task = sg.find_one("Task", [
        ["project", "name_is", "mk2edit"],
        ["entity", "is", entity],
        ["content", "is", content],
        ["step", "is", step],
    ])
    if not task:
        task_data = {
            "project": mk2edit_project,
            "content": content,
            "entity": entity,
            "step": step,
        }
        task = sg.create("Task", task_data)
        print("CREATE TASK - {}".format(str(task_data)))

    return mk2edit_project, entity, task


def upload_art_preview(sg, tc, v_info, v_dir_preview, logger):
    if os.path.exists(v_dir_preview):
        convert_output = None
        if v_dir_preview.endswith(".mov") and tc.entity_type == "Shot":
            convert_output = os.getenv("temp") + "/" + os.path.basename(v_dir_preview)
            convert_command = ("rez-env ffmpeg -- ffmpeg -i {}  "
                               "-y -strict experimental -vcodec libx264 -vf \"pad=ceil(iw/2)*2:ceil(ih/2)*2\" "
                               "-pix_fmt yuv420p -g 30 -vprofile high -bf 0 -crf 23 {}"
                               "").format(v_dir_preview, convert_output)
            logger.info("create sg mov cmd: {}".format(convert_command))
            sp = subprocess.Popen(convert_command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  universal_newlines=True)
            stdout, stderr = sp.communicate()
            print(stderr)

        if convert_output and os.path.exists(convert_output):
            sg.upload('Version', v_info['id'], convert_output, "sg_uploaded_movie")
        else:
            sg.upload('Version', v_info['id'], v_dir_preview, "sg_uploaded_movie")
    else:
        logger.info('no preview file: {}'.format(v_dir_preview))


def create_art_playlist(sg, tc, v_info, project_dict):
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


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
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
        sg = tc.task.sg_client()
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
        if tc.project.id == 129:
            # 如果是 [MK2] 的版本，需要发布到 [MK2EDIT] 中
            logger.info("是 [MK2] 的版本，需要发布到 [MK2EDIT]")
            art_version_data = get_mk2edit_art_version_data(sg, tc, process_data)
            if art_version_data is None:
                return u"未找到 {} - {} - {}".format(
                    tc.entity.type, tc.entity.code, tc.step.code)
            project_dict, entity_dict, sg_task_dict = art_version_data
            v_info = create_art_version(sg, project_dict, entity_dict, sg_task_dict, version_name, process_data,
                                        comment, user, publish_mode, version_dir, v_dir_preview, local_path)
            process_data['sg_version'] = {'type': 'Version', 'id': v_info['id']}
            upload_art_preview(sg, tc, v_info, v_dir_preview, logger)

            # 必须是 [MK2] 的 [Publish] 的版本，才会发布到 [MK2] 中
            if publish_mode and publish_mode.lower() == "publish":
                logger.info(u"是 [MK2] 的 [Publish] 的版本，需要同时再发布到 [MK2] 中")
                project_dict = {"id": tc.project.id, "type": tc.project.type}
                entity_dict = {"id": tc.entity.id, "type": tc.entity.type}
                sg_task_dict = {"id": task_id, "type": tc.task.type}
                v_info = create_art_version(sg, project_dict, entity_dict, sg_task_dict, version_name, process_data,
                                            comment, user, publish_mode, version_dir, v_dir_preview, local_path)
                process_data['sg_version'] = {'type': 'Version', 'id': v_info['id']}
                upload_art_preview(sg, tc, v_info, v_dir_preview, logger)

        # 如果不是 [MK2] 任务，则正常发布
        else:
            logger.info(u"不是 [MK2] 任务，正常发布")
            project_dict = {"id": tc.project.id, "type": tc.project.type}
            entity_dict = {"id": tc.entity.id, "type": tc.entity.type}
            sg_task_dict = {"id": task_id, "type": tc.task.type}
            v_info = create_art_version(sg, project_dict, entity_dict, sg_task_dict, version_name, process_data,
                                        comment, user, publish_mode, version_dir, v_dir_preview, local_path)
            process_data['sg_version'] = {'type': 'Version', 'id': v_info['id']}
            upload_art_preview(sg, tc, v_info, v_dir_preview, logger)

        create_art_playlist(sg, tc, v_info, project_dict)

    except:
        return traceback.format_exc()
