# -*- coding: utf-8 -*-
import os,re
import traceback
import pymel.core as pm
import maya.utils as utils

def main(submit_data:dict, process_data:dict, parent_widget=None, logger=None):
    """
    检查 贴图文件路径 不应该有中文，空格，特殊字符
    """
    try:
        def check():
            name_pattern = re.compile(r'^[A-Za-z0-9_.-]+$')
            folder_pattern = re.compile(r'^[A-Za-z0-9_.:\\/-]+$')
            errs = ''
            # 分开查：mtoa 没加载时 aiImage 是未知类型，合在一个列表里查会连 file 一起返回空
            for n_f in pm.ls(type='file') + pm.ls(type='aiImage'):
                try:
                    tex_path = n_f.fileTextureName.get()
                except:
                    tex_path = n_f.filename.get()
                tex_name = os.path.basename(tex_path)
                check_name = tex_name.upper().replace('.<UDIM>', '').replace('_<UDIM>', '')
                tex_dir = os.path.dirname(tex_path)
                if not bool(name_pattern.fullmatch(check_name)) or not bool(folder_pattern.fullmatch(tex_dir)):
                    errs += '{}: {}\n'.format(n_f.name(), tex_path)
            return errs

        err_msg = utils.executeInMainThreadWithResult(check)
        if err_msg:
            msg = u"贴图文件名应该由数字字母下划线组成，不应该有中文，空格，特殊字符：\n" + err_msg
            return msg
    except:
        return traceback.format_exc()


