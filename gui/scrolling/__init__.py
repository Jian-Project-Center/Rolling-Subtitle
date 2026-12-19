#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""滚动字幕绘制/滚动子模块（勿在此顶层再导入 scrolling_text，以免与 fonts 等循环依赖）。"""

__all__ = ["ScrollingText", "ScrollingTextCPU"]


def __getattr__(name: str):
    if name in __all__:
        from gui.scrolling_text import ScrollingText, ScrollingTextCPU

        return {"ScrollingText": ScrollingText, "ScrollingTextCPU": ScrollingTextCPU}[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
