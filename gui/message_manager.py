#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""消息管理模块（兼容入口，实现见 gui.messages）。"""
from __future__ import annotations

from gui.messages import (  # noqa: F401
    MessageItem,
    MessageQueue,
    MessageBuffer,
    SOURCE_PRIORITY,
    SOURCE_FIXED_ORDER,
    SOURCE_FIXED_ORDER_INDEX,
    get_source_priority,
    get_fusion_rank,
    _normalize_warning_text,
)

__all__ = [
    "MessageItem",
    "MessageQueue",
    "MessageBuffer",
    "SOURCE_PRIORITY",
    "SOURCE_FIXED_ORDER",
    "SOURCE_FIXED_ORDER_INDEX",
    "get_source_priority",
    "get_fusion_rank",
    "_normalize_warning_text",
]
