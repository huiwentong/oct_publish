#!/usr/bin/env python
# -*- coding:utf-8 -*-
import traceback
import maya.cmds as mc
import maya.utils as utils


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
检查绑定文件里的插件遗留节点（如 xgen 的 xgmPreview -r）
    """
    # 绑定文件里不该出现的插件遗留，按节点类型 / 表达式内容的前缀匹配；以后有新的插件残留往这里加
    # CLI 后台发布只拼接 main() 函数体，常量必须写在 main 里
    leftover_prefixes = (
        'xgm',  # xgen，如 xgmPalette、表达式里的 xgmPreview -r
    )
    try:
        def process():
            process_data['plugin_leftover_list'] = []
            # 只取已加载插件里的类型；插件没加载时这些节点会变成 unknown，由 unknown_nodes 检查
            leftover_types = [t for t in mc.allNodeTypes() if t.startswith(leftover_prefixes)]
            nodes = mc.ls(type=leftover_types) if leftover_types else []
            for exp in mc.ls(type='expression') or []:
                text = mc.getAttr(exp + '.expression') or ''
                if any(p in text for p in leftover_prefixes):
                    nodes.append(exp)

            process_data['plugin_leftover_list'] = nodes
            if nodes:
                mc.select(nodes)
                return u'绑定文件里有插件遗留节点: {}'.format(', '.join(nodes))
            return None

        result = utils.executeInMainThreadWithResult(process)
        if result:
            return result

    except:
        return traceback.format_exc()


def fix(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    try:
        def process():
            nodes = [n for n in process_data.get('plugin_leftover_list', []) if mc.objExists(n)]
            if nodes:
                logger.info(u"AUTO FIX: 删除插件遗留节点: {}".format(', '.join(nodes)))
                mc.lockNode(nodes, lock=False)
                mc.delete(nodes)

        return utils.executeInMainThreadWithResult(process)
    except:
        return traceback.format_exc()
