# -*- coding: utf-8 -*-
import traceback
from pathlib import Path

import maya.api.OpenMaya as om
import maya.cmds as cmds
import maya.utils as utils
from alembic import Abc, AbcGeom
from oct.pipeline.task_context import TaskContext
from publish_components.utils import maya_utils


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """检查角色眼球、眼壳的顶点数量、拓扑和顶点编号是否与模板一致。"""
    def mesh_topology(node):
        shape = cmds.listRelatives(
            node, shapes=True, noIntermediate=True, type="mesh", fullPath=True
        )[0]
        selection = om.MSelectionList()
        selection.add(shape)
        mesh = om.MFnMesh(selection.getDagPath(0))
        counts, indices = mesh.getVertices()
        return mesh.numVertices, tuple(counts), tuple(indices)

    def abc_topology(obj):
        mesh = AbcGeom.IPolyMesh(obj, Abc.WrapExistingFlag.kWrapExisting)
        sample = mesh.getSchema().getValue(Abc.ISampleSelector(0))
        counts = tuple(sample.getFaceCounts())
        indices = tuple(sample.getFaceIndices())
        # 与 Maya 的 AbcImport 保持一致：反转每个面的顶点顺序。
        maya_indices = []
        offset = 0
        for count in counts:
            maya_indices.extend(reversed(indices[offset:offset + count]))
            offset += count
        return len(sample.getPositions()), counts, tuple(maya_indices)

    def check():
        nodes = (
            "|Root_grp|Geo_grp|high|body|eye_L|eyeball_L_Geo",
            "|Root_grp|Geo_grp|high|body|eye_L|eyeshell_L_Geo",
            "|Root_grp|Geo_grp|high|body|eye_R|eyeball_R_Geo",
            "|Root_grp|Geo_grp|high|body|eye_R|eyeshell_R_Geo",
        )
        errors = {}
        if all(cmds.objExists(node) for node in nodes):
            template = Path(maya_utils.__file__).resolve().parent / "template" / "check_eyes.abc"
            if logger:
                logger.info("眼球模板文件：{}".format(template.as_posix()))
            archive = Abc.IArchive(template.as_posix())
            top = archive.getTop()
            for node in nodes:
                name = node.rsplit("|", 1)[-1]
                expected = abc_topology(top.getChild(name).getChild(name + "Shape"))
                actual = mesh_topology(node)
                reasons = []
                if actual[0] != expected[0]:
                    reasons.append("顶点数量不一致（当前 {}，模板 {}）".format(actual[0], expected[0]))
                if actual[1:] != expected[1:]:
                    reasons.append("拓扑或顶点编号不一致（当前 {} 个面，模板 {} 个面）".format(
                        len(actual[1]), len(expected[1])))
                if reasons:
                    errors[node] = "；".join(reasons)
        return errors

    try:
        task_id = process_data.get("task_id")
        tc = TaskContext(task_id) if task_id else TaskContext.from_env()
        if tc and tc.entity.sg_asset_type == "CH":
            errors = utils.executeInMainThreadWithResult(check)
            if errors:
                return "以下眼球或眼壳的顶点数量、拓扑或顶点编号与模板不一致：\n{}".format(
                    "\n".join("{}: {}".format(node, reason) for node, reason in errors.items()))
    except Exception:
        return traceback.format_exc()
