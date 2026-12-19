#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""滚动字幕字体族解析。"""
from __future__ import annotations

from PyQt5.QtGui import QFont, QFontDatabase

from utils.logger import get_logger

logger = get_logger()

FONT_FAMILY_ALIASES = {
    "楷体": "KaiTi",
    "黑体": "SimHei",
    "仿宋": "FangSong",
    "微软雅黑": "Microsoft YaHei",
}


def resolve_font_family(family_name: str, point_size: int) -> str:
    """
    解析字体族名：先尝试别名映射，再尝试前缀/子串变体；仅当请求为宋体/SimSun 且仍无法匹配时才回退到宋体。
    返回最终应使用的 family 字符串。
    """
    if not family_name or not family_name.strip():
        return "SimSun"
    family_name = family_name.strip()
    test_font = QFont(family_name, point_size)
    if test_font.exactMatch():
        return family_name
    if family_name in FONT_FAMILY_ALIASES:
        alias = FONT_FAMILY_ALIASES[family_name]
        test_font.setFamily(alias)
        if test_font.exactMatch():
            logger.debug(f"字体解析: 请求「{family_name}」通过别名「{alias}」匹配")
            return alias
    db = QFontDatabase()
    for f in db.families():
        if f == family_name:
            continue
        if f.startswith(family_name) or family_name.startswith(f):
            test_font.setFamily(f)
            if test_font.exactMatch():
                logger.debug(f"字体解析: 请求「{family_name}」通过变体「{f}」匹配")
                return f
    if family_name in ("宋体", "SimSun"):
        logger.warning("字体解析: 请求宋体/SimSun 无法 exactMatch，已回退到宋体")
        return "宋体"
    return family_name

