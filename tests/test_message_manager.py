#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""消息队列/缓冲/同源判定单测。"""
from __future__ import annotations

from gui.message_manager import (
    MessageItem,
    MessageBuffer,
    MessageQueue,
    get_source_priority,
    get_fusion_rank,
    _normalize_warning_text,
)


def test_source_priority_warning_zero():
    assert get_source_priority("cea") == 0
    assert get_source_priority("jma") == 0
    assert get_source_priority("unknown_xyz") == get_source_priority("default")


def test_fusion_rank_orders_eqsc_after_cea():
    assert get_fusion_rank("cea") < get_fusion_rank("eqsc_cea")


def test_normalize_warning_text_strips_report_no():
    a = _normalize_warning_text("第3报，某地发生5.0级地震")
    b = _normalize_warning_text("最终报，某地发生5.0级地震")
    assert a == b
    assert "报" not in a or "某地" in a


def test_same_event_by_event_id():
    a = MessageItem(text="x", color="#fff", timestamp=1.0, source="cenc", event_id="E1")
    b = MessageItem(text="y", color="#fff", timestamp=2.0, source="cenc", event_id="E1")
    assert a.is_same_event(b) is True


def test_buffer_replace_or_add_same_event():
    buf = MessageBuffer(max_size=10, use_priority=True)
    a = MessageItem(text="旧", color="#fff", timestamp=1.0, source="cenc", event_id="E1")
    b = MessageItem(text="新", color="#fff", timestamp=2.0, source="cenc", event_id="E1")
    buf.add(a)
    replaced = buf.replace_or_add(b)
    assert replaced is True
    assert buf.size() == 1
    cur = buf.get_current()
    assert cur is not None and cur.text == "新"


def test_queue_put_get():
    q = MessageQueue(maxsize=5)
    item = MessageItem(text="q", color="#0f0", timestamp=1.0, source="usgs", event_id="U")
    assert q.put(item) is True
    got = q.get(block=False)
    assert got is not None and got.event_id == "U"
