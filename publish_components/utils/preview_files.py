# -*- coding: utf-8 -*-
"""预览视频的命名解析和排序，不依赖任务或资产类别。"""
import os
import re
from collections import defaultdict

MOV_ORDER = (
    'sunnydayWhole', 'cloudyWhole', '3pointWhole',
    'sunnydayUpper', 'cloudyUpper', '3pointUpper',
    'sunnydayCloseup', 'cloudyCloseup', '3pointCloseup',
)
_PATTERN = re.compile(
    r'(?P<lighting>sunnyday|cloudy|3point)(?P<view>Whole|Upper|Closeup)'
    r'(?:\.(?P<variant>.+))?$', re.IGNORECASE)
_LEGACY_PATTERN = re.compile(r'_(Whole|Uper|Closeup)$', re.IGNORECASE)
_VIEW_KEYS = {'whole': 'whole', 'upper': 'uper', 'uper': 'uper', 'closeup': 'closeup'}


def _empty_group():
    return {'whole': '', 'uper': '', 'closeup': ''}


def arrange_mov_files(files):
    """返回规律视频顺序和兼容旧字段结构的分组。

    变体按名称排序，每个变体内按 MOV_ORDER 排序；相同排序键保留输入顺序。
    只解析和排序匹配项，不校验数量、命名或完整性；校验由 check 模块负责。
    """
    groups = defaultdict(_empty_group)
    matched = []
    for path in files:
        stem, ext = os.path.splitext(os.path.basename(path))
        if ext.lower() != '.mov':
            continue
        match = _PATTERN.search(stem)
        if match:
            lighting = match.group('lighting').lower()
            view = match.group('view').lower()
            variant = match.group('variant') or ''
            group_name = stem[:match.start()] + lighting
            if variant:
                group_name += '.' + variant
            groups[group_name][_VIEW_KEYS[view]] = path
            token = lighting + match.group('view')
            rank = next(i for i, name in enumerate(MOV_ORDER) if name.lower() == token.lower())
            matched.append((variant, rank, path))
        else:
            # 保留旧 _Whole / _Uper / _Closeup 字典，不再强制三件套。
            legacy = _LEGACY_PATTERN.search(stem)
            if legacy:
                groups[stem[:legacy.start()]][_VIEW_KEYS[legacy.group(1).lower()]] = path

    matched.sort(key=lambda item: (item[0].casefold(), item[0], item[1]))
    return [item[2] for item in matched], groups
