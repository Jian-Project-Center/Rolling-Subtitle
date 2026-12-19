#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""滚动字幕几何/辅助单测（无窗口绘制）。"""
from __future__ import annotations

from gui.scrolling.fonts import FONT_FAMILY_ALIASES
from gui.scrolling.paint_background import _quantize_dim, _bg_keys_compatible


def test_quantize_dim_rounds():
    assert _quantize_dim(1) == 8
    assert _quantize_dim(8) == 8
    assert _quantize_dim(9) == 8
    assert _quantize_dim(12) == 16
    assert _quantize_dim(15) == 16
    assert _quantize_dim(16) == 16


def test_bg_keys_compatible_same():
    a = ("/x.png", 800, 100, 4)
    assert _bg_keys_compatible(a, a) is True
    assert _bg_keys_compatible(a, ("/x.png", 800, 100, 4)) is True
    assert _bg_keys_compatible(a, ("/x.png", 820, 100, 4)) is False
    assert _bg_keys_compatible(None, a) is False


def test_font_alias_table():
    assert FONT_FAMILY_ALIASES["楷体"] == "KaiTi"
    assert FONT_FAMILY_ALIASES["微软雅黑"] == "Microsoft YaHei"


def test_scrolling_exports():
    from gui.scrolling_text import ScrollingText, ScrollingTextCPU

    assert ScrollingText is not None
    assert ScrollingTextCPU is not None
