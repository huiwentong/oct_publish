# -*- coding: utf-8 -*-
import traceback, os
import json
import importlib
from oct.pipeline import path_acs
from maya.api import OpenMaya as om

def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """导出模板相机和调色板 abc"""
    # 只记录本次成功导出的文件，重试或没有 Maya 时不能复用旧文件。
    process_data['template_abc_paths'] = []
    process_data.pop('camera_pivots_path', None)
    try:
        try:
            pm = importlib.import_module("pymel.core")
            utils = importlib.import_module("maya.utils")
        except:
            pm = None
            utils = None
        def process():
            root = '|turntable_3points'
            if not pm.objExists(root):
                return
            shared = pm.objExists(root + '|rotate|cameras') and not pm.objExists(root + '|whole|wholeCam')
            template_nodes_map = {}
            pivot_nodes = {}
            for view, stem in (('Whole', 'whole'), ('Upper', 'uper'), ('Closeup', 'closeup')):
                pivot_nodes[view] = root + ('|rotate' if shared else '|' + view.lower())
                group = pivot_nodes[view] + ('|cameras' if shared else '') + f'|{stem}Cam|'
                camera = group + view
                if view == 'Upper' and not pm.objExists(camera) and pm.objExists(group + 'Uper'):
                    camera = group + 'Uper'
                template_nodes_map[camera] = f'cam{view}.abc'
                template_nodes_map[group + 'color_p_' + stem] = f'colorpanels{view}.abc'
            missing = [node for node in template_nodes_map if not pm.objExists(node)]
            if missing:
                raise RuntimeError("mod 转台模板缺少节点：" + ", ".join(missing))

            pivots = {}
            original_time = pm.currentTime(query=True)
            try:
                pm.currentTime(1)
                for view, pivot_node in pivot_nodes.items():
                    selection = om.MSelectionList()
                    selection.add(pivot_node)
                    point = om.MFnTransform(selection.getDagPath(0)).rotatePivot(om.MSpace.kWorld)
                    pivots[view] = {'pivot': [point.x, point.y, point.z]}
            finally:
                pm.currentTime(original_time)
            pm.loadPlugin('AbcExport', quiet=True)
            v_dir_abc = process_data['v_dir_abc']
            if not os.path.exists(v_dir_abc):
                path_acs.make_dirs(v_dir_abc)

            for node_full, abc_name in template_nodes_map.items():
                node = pm.PyNode(node_full)
                if node.getShape() and node.getShape().type() == "camera":
                    node.setAttr("overscan", 1.0)

                abc_path = v_dir_abc + '/' + abc_name
                pm.AbcExport(
                    j='-frameRange 1 50 -uvWrite -writeColorSets -worldSpace -dataFormat ogawa -root "{}" -file "{}"'.format(node_full, abc_path.replace("\\", "/"))
                )
                if not os.path.isfile(abc_path) or not os.path.getsize(abc_path):
                    raise RuntimeError("模板 ABC 输出失败：{}".format(abc_path))
                process_data['template_abc_paths'].append(abc_path)

            pivot_path = os.path.join(v_dir_abc, 'camera_pivots.json')
            with open(pivot_path, 'w', encoding='utf-8') as stream:
                json.dump({'schema_version': 1, 'space': 'world', 'unit': 'cm', 'cameras': pivots},
                          stream, indent=2, allow_nan=False)
            process_data['camera_pivots_path'] = pivot_path

        if pm:
            utils.executeInMainThreadWithResult(process)


    except Exception:
        return traceback.format_exc()
