# -*- coding: utf-8 -*-
import os
import re
import traceback
from collections import defaultdict
from oct.pipeline.task_context import TaskContext
from publish_components.utils.maya_utils import dialogs
from publish_core.database.entity import get_step_short_name
from publish_components.utils.preview_files import MOV_ORDER, arrange_mov_files


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查提交预览文件的路径和命名
    """
    _MOV_PATTERN = re.compile(
        r'(sunnyday|cloudy|3point)(Whole|Upper|Closeup)(?:\.(.+))?$', re.IGNORECASE)

    def _variant_files(files):
        variants = defaultdict(list)
        for path in files:
            match = _MOV_PATTERN.search(os.path.splitext(os.path.basename(path))[0])
            variants[match.group(3) or ''].append(path)
        return variants

    def _check_mod_variant_groups(files):
        """模型预览：不要求三种灯光，每个变体在已有灯光下需三个相机视角。"""
        groups = defaultdict(list)
        for path in files:
            stem = os.path.splitext(os.path.basename(path))[0]
            match = _MOV_PATTERN.search(stem)
            lighting, camera, variant = match.groups()
            groups[(stem[:match.start()].casefold(), variant or '', lighting.lower())].append(camera.lower())
        for (prefix, variant, lighting), cameras in groups.items():
            if sorted(cameras) != ['closeup', 'upper', 'whole']:
                return ('模型变体预览每种灯光需要 Whole、Upper、Closeup 各一个。'
                        '\n文件前缀: {}\n变体: {}\n灯光: {}\n当前相机: {}').format(
                    prefix, variant or '无', lighting, ', '.join(cameras))
        return None

    def _choose_variant_order(variants, parent_widget):
        return dialogs.variant_order_dialog(
            list(variants), counts={name: len(paths) for name, paths in variants.items()},
            parent=parent_widget)

    def _check_regular_camera_groups(files):
        """同一文件名前缀、变体、相机必须有且仅有三种灯光各一个。"""
        pattern = re.compile(
            r'(sunnyday|cloudy|3point)(Whole|Upper|Closeup)(?:\.(.+))?$', re.IGNORECASE)
        groups = defaultdict(list)
        for path in files:
            stem = os.path.splitext(os.path.basename(path))[0]
            match = pattern.search(stem)
            prefix = stem[:match.start()]
            lighting, camera, variant = match.groups()
            groups[(prefix.casefold(), variant or '', camera.lower())].append(lighting.lower())

        for (prefix, variant, camera), lights in groups.items():
            if sorted(lights) != ['3point', 'cloudy', 'sunnyday']:
                return (
                    'LookDev 预览视频每组 3 个视频的相机名必须一致，且 sunnyday、cloudy、3point 各一个。'
                    '\n文件前缀: {}\n变体: {}\n相机: {}\n当前灯光: {}'
                ).format(prefix, variant or '无', camera, ', '.join(lights))
        return None
    try:
        input_preview_files = process_data.get("preview_paths", [])
        if not input_preview_files:
            return u"还没有选择文件。"

        preview_files = []
        pur_files = []
        for value in input_preview_files:
            path = str(value)
            if not os.path.isfile(path):
                return u"找不到这个文件:\n  " + path
            if path.lower().endswith('.pur'):
                pur_files.append(path)
            else:
                preview_files.append(path)

        if not preview_files:
            return u"没有给出图片或者 mov 文件，无法生成版本预览"

        mov_files = [path for path in preview_files if path.lower().endswith('.mov')]
        if mov_files and len(mov_files) != len(preview_files):
            return u"预览文件如果是 mov 视频，则不可以上传其他格式文件"

        ordered_mov_files, formated_mov_dic = arrange_mov_files(mov_files)
        preview_type = 'mov' if mov_files else 'images'
        is_regular = any(token.lower() in os.path.basename(path).lower()
                         for path in mov_files for token in MOV_ORDER)

        task_id = process_data['task_id']
        tc = TaskContext(task_id) or TaskContext.from_env()
        step_name = get_step_short_name(tc.step)

        if is_regular and len(mov_files) == 1:
            # 单个 LookDev 视频只需包含规律标记，不要求凑齐相机灯光三件套。
            ordered_mov_files = mov_files[:]
            preview_type = 'regular_mov'

        elif is_regular:
            if len(mov_files) % 3:
                return 'LookDev 预览视频总数必须是 3 的倍数，当前为 {} 个'.format(len(mov_files))
            if len(ordered_mov_files) != len(mov_files):
                valid_paths = set(ordered_mov_files)
                invalid_paths = [path for path in mov_files if path not in valid_paths]
                return ('LookDev 预览视频命名不符合要求，必须包含指定的灯光和视角名称，'
                        '可使用 .变体名.mov 后缀:\n  ' + '\n  '.join(invalid_paths))
            names = [os.path.basename(path).casefold() for path in mov_files]
            if len(set(names)) != len(names):
                return u"LookDev 预览视频存在同名文件，无法保存到 origin 文件夹"
            variants = _variant_files(ordered_mov_files)
            is_mod = step_name == 'mod'
            is_mod_variants = is_mod and len(variants) > 1
            # mod 的分组依据是同一灯光下的三个相机，单、多变体使用相同规则。
            camera_error = (_check_mod_variant_groups(mov_files) if is_mod
                            else _check_regular_camera_groups(mov_files))
            if camera_error:
                return camera_error
            if is_mod_variants:
                variant_order = _choose_variant_order(variants, parent_widget)
                if variant_order is None:
                    return u"已取消预览变体排序，停止提交"
                if len(variant_order) != len(variants) or set(variant_order) != set(variants):
                    return u"预览变体排序结果不完整，请重新确认"
                ordered_mov_files = [path for name in variant_order for path in variants[name]]
                process_data['preview_variant_order'] = variant_order
            preview_type = 'regular_mov'

        process_data.update({
            "preview_paths": preview_files,
            "pur_files": pur_files,
            "formated_mov_dic": formated_mov_dic,
            "preview_type": preview_type,
            "ordered_preview_paths": ordered_mov_files if is_regular else preview_files[:],
        })
        if logger:
            logger.info("formated_mov_dic: {}".format(formated_mov_dic))
            logger.info("l_preview_files: {}".format(preview_files))
            logger.info("l_pur_files: {}".format(pur_files))
    except ValueError as error:
        return str(error)
    except Exception:
        return traceback.format_exc()
