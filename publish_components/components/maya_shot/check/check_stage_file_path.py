# -*- coding: utf-8 -*-
import os
import traceback

import maya.utils as utils

from oct_maya.tools.lay.ani_file_cleanup import core as cleanup
from oct_maya.tools.lay.usd_lay_manager_new.core import is_old_asb_architecture
from oct_maya.tools.lay.usd_lay_manager_new.constant import ASB_ROOT_PATH
from publish_components.utils.maya_utils import shot_usd

# 注意：CLI 后台发布只把 import 和 main() 函数体拼进脚本，main 里不能用本文件的顶层函数/常量


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查 Stage 引用的 usda 路径：必须在工作文件同目录 maya_usd 下、与 Maya 文件同名，且文件存在
    """
    # Stage 的 filePath 可能是相对路径也可能是绝对路径，统一解析后和工作文件同名的 usda 比较。
    try:
        maya_file = (submit_data.get('ma_file') or '').replace('\\', '/')
        if not maya_file:
            return u"无法获取当前 Maya 工程文件名"
        work_dir = os.path.dirname(maya_file)

        def check():
            # 只看 asb 下的 Stage：镜头只认 asb，自建 Stage 由 check_stage_maya_usd_owner 管
            proxies = shot_usd.list_proxy_usd_paths(ASB_ROOT_PATH)
            if not proxies:
                # asb 下没有 mayaUsdProxyShape 节点
                logger.warning(u"{0} 下没有 Stage 节点，跳过 usda 路径检查".format(ASB_ROOT_PATH))
                return ""
            if is_old_asb_architecture():
                return u"请先将 USD Stage 转换为新架构"

            errors = []
            for proxy_shape, usd_path in proxies:
                err = shot_usd.validate_usd_path(usd_path, maya_file)
                if err:
                    errors.append(u"{0}:\n  {1}".format(proxy_shape, err))
                    continue
                abs_usd_path = shot_usd.resolve_usd_abs_path(usd_path, work_dir)
                if not os.path.isfile(abs_usd_path):
                    errors.append(u"{0}:\n  USD 文件不存在: {1}".format(proxy_shape, abs_usd_path))

            if errors:
                return u"USD 引用路径检查未通过，请点击 Fix 或用 Layout USD 管理器修正:\n{0}".format('\n'.join(errors))
            return ""

        result = utils.executeInMainThreadWithResult(check)
        if result:
            return result
    except:
        return traceback.format_exc()


def fix(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """按 ani_file_cleanup「USD场景」页的规则分情况修复：Bk/An 重新填入 layout 场景，Lay 复制 usda 到规范路径或升版本号"""
    # 只修 ani_file_cleanup「USD场景」页里和本检查相关的两项，架构/结构交给 check_stage_arch_is_new / check_stage_sublayer
    fix_labels = (u'usda 路径', u'版本号')
    try:
        def repair():
            if is_old_asb_architecture():
                return u"请先将 USD Stage 转换为新架构"
            # 路径修好之后才检查得出版本号，所以每轮只修第一项失败的再重查；同一动作重复出现说明修不好，停下
            done_actions = []
            for _ in range(len(fix_labels) + 1):
                rows = [row for row in cleanup.check_usd_scene()
                        if row['label'] in fix_labels and row['ok'] is False]
                if not rows:
                    return ""
                row = rows[0]
                if not row['fix'] or row['fix'] in done_actions:
                    return u"{0}无法自动修复: {1}\n当前: {2}\n应为: {3}".format(
                        row['label'], row['note'], row['current'], row['expected'])
                # 记下修复前后每个 Stage 的 filePath，方便日后溯源
                before = dict(shot_usd.list_proxy_usd_paths(ASB_ROOT_PATH))
                try:
                    result = cleanup.fix_usd_scene(row['fix'])
                except RuntimeError as e:
                    # 例如 layout 还没发布本镜头的 asb_all，只能提示
                    return u"{0}无法自动修复: {1}".format(row['label'], e)
                after = dict(shot_usd.list_proxy_usd_paths(ASB_ROOT_PATH))
                done_actions.append(row['fix'])
                changes = [u"{0}: {1} -> {2}".format(shape, before.get(shape, u'无'), after.get(shape, u'无'))
                           for shape in sorted(set(before) | set(after)) if before.get(shape) != after.get(shape)]
                logger.info(u"AUTO FIX [{0} / {1}] 原因: {2}\n{3}\n{4}".format(
                    row['label'], row['fix'], row['note'], '\n'.join(changes) or u'filePath 未变化', result))
            return u"自动修复未完成，请用 ani_file_cleanup 的「USD场景」页检查"

        result = utils.executeInMainThreadWithResult(repair)
        if result:
            return result
        # ani_file_cleanup 的判断比本检查宽（如忽略 .usd/.usda 扩展名、只看 asbShape 一个节点），
        # 修完再按本检查的规则复查一次，保证 Fix 和检查的通过条件一致
        remaining = main(submit_data, process_data, parent_widget, logger)
        if remaining:
            return u"自动修复后仍未通过发布检查，请用 Layout USD 管理器手动修正:\n{0}".format(remaining)
        return ""
    except:
        return traceback.format_exc()
