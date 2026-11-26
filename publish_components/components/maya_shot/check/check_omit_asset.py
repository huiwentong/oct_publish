# -*- coding: utf-8 -*-
import traceback

import maya.utils as utils

from oct.pipeline.shotgun.models import Asset
from oct.pipeline.task_context import TaskContext
from oct_maya.utils.maya_utils import pipe
from publish_components.utils.maya_utils import dialogs


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查有没有已经 omt/hld 的资产还在场景中调用
    """
    # 场景里引用了 SG 上状态为 omt/hld 的资产时报错，需要 unload 或换成正确的资产。
    try:
        tc = TaskContext(process_data['task_id'])
        project = {'type': 'Project', 'id': tc.project_id}

        def collect_assets():
            comp_info = pipe.ShotDataGenerator().generate_comp_info()
            d_asset_nodes = {}
            for comp, info in comp_info.items():
                d_asset_nodes.setdefault(info['asset_name'], []).append(info['component_node'])
            return d_asset_nodes

        d_asset_nodes = utils.executeInMainThreadWithResult(collect_assets)

        # 一次查完，避免每个资产都打一次 SG
        # 成功时不能 return —— CLI 模式下所有组件的 main() 会被平铺进同一个函数
        sg_assets = {}
        if d_asset_nodes:
            for asset in Asset.filter(filters=[['project', 'is', project],
                                               ['code', 'in', list(d_asset_nodes.keys())]],
                                      fields=['code', 'sg_status_list']):
                sg_assets[asset.code] = asset.sg_status_list

        l_omit_assets = []
        for a_name, l_a_nodes in d_asset_nodes.items():
            status = sg_assets.get(a_name)
            if status is None or status in ('omt', 'hld'):
                l_omit_assets.append('{0}: {1}'.format(a_name, ' '.join(l_a_nodes)))

        if l_omit_assets:
            msg = u"发现 omt/hld 或者无法在 shotgun 上追踪的资产:\n" + '\n'.join(l_omit_assets)
            # 新资产的绑定还没更新 timeline 时只能先用旧资产，GUI 下允许确认后跳过；CLI 没有弹窗，直接报错
            if parent_widget:
                result = dialogs.message_dialog("提示", msg + u"\n\n确认这些资产可以使用的话，请跳过该检查。",
                                                ["跳过检查", "停止提交"], parent=parent_widget)
                if result != "跳过检查":
                    return msg
                logger.warning(u"用户确认跳过旧资产检查，" + msg)
            else:
                return msg
    except:
        return traceback.format_exc()
