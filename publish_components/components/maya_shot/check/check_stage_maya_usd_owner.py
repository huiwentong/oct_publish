# -*- coding: utf-8 -*-
import traceback

import maya.utils as utils

from oct_maya.tools.lay.usd_lay_manager_new.constant import ASB_ROOT_PATH
from publish_components.utils.maya_utils import shot_usd


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    检查引用 maya_usd 目录的 Stage 只能是 |World|asset|asb 下的 ASB stage
    """
    # copy_usd_file_to_v_dir 只拷 ASB stage，但 edit_ma_file 按文本把 ma 里所有 maya_usd 路径
    # 都改写成 <版本 ma 名>.usda，用户自建 stage 引用 maya_usd 会被错误指向 ASB 的 usda。
    try:
        def check():
            errors = []
            for proxy_shape, usd_path in shot_usd.list_proxy_usd_paths():
                if 'maya_usd' in usd_path and not proxy_shape.startswith(ASB_ROOT_PATH + '|'):
                    errors.append(u"{0}: {1}".format(proxy_shape, usd_path))
            if errors:
                return (u"只有 {0} 下的 Stage 可以引用 maya_usd 目录里的 usda，"
                        u"以下自建 Stage 请改用其它目录的文件或删除:\n{1}".format(ASB_ROOT_PATH, '\n'.join(errors)))
            return ""

        result = utils.executeInMainThreadWithResult(check)
        if result:
            return result
    except:
        return traceback.format_exc()
