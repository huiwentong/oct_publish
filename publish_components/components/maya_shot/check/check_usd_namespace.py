# -*- coding: utf-8 -*-
import re
import traceback

import maya.cmds as cmds
import maya.utils as utils

from oct_maya.tools.lay.ani_file_cleanup import core as cleanup


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查 usd 流程的 namespace：AR_ 组名、引用 namespace、Geo_grp.usd_path 三者要一致
    """
    # 层级为 |World|asset|<type>|AR_<ns>|<ns>:Root_grp，AR_ 组名去掉 AR_ 要等于子节点 namespace，
    # <ns>:Geo_grp.usd_path 的末段也要等于 namespace；引用的 namespace 要以资产名开头。
    try:
        def check():
            if not cmds.objExists('|World'):
                return u"当前文件没有 World 组"
            l_errs = []
            if cmds.objExists('|World|asset'):
                for grp in cmds.listRelatives('|World|asset', c=True) or []:
                    if grp == 'asb':
                        continue
                    for ar_grp in cmds.listRelatives(grp, c=True) or []:
                        ar_ns = ar_grp.replace('AR_', '')
                        childs = cmds.listRelatives(ar_grp, c=True)
                        if not childs:
                            l_errs.append(u'{0} 空组请删除'.format(ar_grp))
                            continue
                        child_ns = childs[0].split(':')[0]
                        if ar_ns != child_ns and ar_grp not in l_errs:
                            l_errs.append(ar_grp)
                        usd_attr = child_ns + ':Geo_grp.usd_path'
                        if not cmds.objExists(usd_attr):
                            l_errs.append(u'{0} 缺少 {1}'.format(ar_grp, usd_attr))
                            continue
                        usd_path = cmds.getAttr(usd_attr)
                        if usd_path.split('/')[-1] != child_ns and ar_grp not in l_errs:
                            l_errs.append(ar_grp)

            for ref in cmds.file(q=True, r=True) or []:
                rfn = cmds.file(ref, q=True, rfn=True)
                if cmds.file(rfn=rfn, q=True, deferReference=True):
                    continue
                ns = cmds.file(ref, q=True, ns=True)
                asset_name = ref.split('/')[-1].split('.')[0]
                if not re.match(r'{0}\d*$'.format(re.escape(asset_name)), ns):
                    ar_node = cmds.listRelatives(ns + ':Root_grp', p=True)[0]
                    if ar_node not in l_errs:
                        l_errs.append(ar_node)

            if l_errs:
                return u"当前文件中存在错误 namespace 的情况，请点击 Fix 或用资产管理器纠错：\n" + '\n'.join(l_errs)
            return ""

        result = utils.executeInMainThreadWithResult(check)
        if result:
            return result
    except:
        return traceback.format_exc()


def fix(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """删除空的 AR_ 组；其余按 ani_file_cleanup「引用资产」页的规则修复（namespace、refNode、AR_ 组名、层级、usd 属性）"""
    try:
        def repair():
            if not cmds.objExists('|World|asset'):
                return u"当前文件没有 |World|asset 组，无法修复"

            l_errs = []
            for grp in cmds.listRelatives('|World|asset', c=True) or []:
                if grp == 'asb':
                    continue
                for ar_grp in cmds.listRelatives(grp, c=True) or []:
                    if not cmds.listRelatives(ar_grp, c=True):
                        logger.info(u'AUTO FIX: 删除空组 {0}'.format(ar_grp))
                        try:
                            cmds.lockNode(ar_grp, lock=False)
                            cmds.delete(ar_grp)
                        except Exception:
                            l_errs.append(u'{0}: 空组删除失败'.format(ar_grp))

            # 只处理已加载的标准资产 reference：非标准路径/嵌套引用/未加载的本检查不管，交给 ani_file_cleanup 手动处理
            rows = [row for row in cleanup.collect_references()
                    if row['asset_type'] and row['errors'] and not row.get('unnest')
                    and cmds.referenceQuery(row['ref_node'], isLoaded=True)]
            l_errs += [u'{0}: {1}'.format(row['namespace'] or row['ref_node'], row['note'])
                       for row in rows if not row['fixable']]
            # 修复结果里不含 usd 属性原值，先把修复前的问题（含当前值）记下来，方便日后溯源
            for row in rows:
                if row['fixable']:
                    logger.info(u'AUTO FIX 修复前 {0} ({1}): {2}'.format(
                        row['namespace'], row['path'], u'; '.join(row['errors'].values())))
            done, failed = cleanup.fix_references([row['ref_node'] for row in rows if row['fixable']])
            for msg in done:
                logger.info(u'AUTO FIX: {0}'.format(msg))
            l_errs += failed

            if l_errs:
                return u"以下资产无法自动修复，请用 layout动画文件整理工具 的「引用资产」页检查一下：\n" + '\n'.join(l_errs)
            return ""

        return utils.executeInMainThreadWithResult(repair)
    except:
        return traceback.format_exc()
