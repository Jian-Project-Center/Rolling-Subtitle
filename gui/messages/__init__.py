#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""消息队列/缓冲包。"""
from __future__ import annotations

from gui.messages.item import MessageItem, _normalize_warning_text
from gui.messages.queue import MessageQueue
from gui.messages.buffer import MessageBuffer
from gui.messages.priority import (
    SOURCE_PRIORITY,
    SOURCE_FIXED_ORDER,
    SOURCE_FIXED_ORDER_INDEX,
    get_source_priority,
    get_fusion_rank,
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
