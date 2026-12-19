#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字幕 formatters 关键路径单测。"""
from __future__ import annotations

from utils.message_processor import MessageProcessor


def test_format_warning_basic():
    p = MessageProcessor()
    msg = p.format_message(
        {
            "type": "warning",
            "organization": "中国地震预警网",
            "place_name": "测试地",
            "magnitude": 5.0,
            "shock_time": "2099-06-01 12:00:00",
            "depth": 10,
            "updates": 1,
            "source_type": "cenc",
            "cancel": False,
        }
    )
    assert msg is not None
    assert "中国地震预警网" in msg
    assert "5.0级" in msg
    assert "测试地" in msg


def test_format_warning_cancel_skips():
    p = MessageProcessor()
    msg = p.format_message(
        {
            "type": "warning",
            "organization": "x",
            "place_name": "y",
            "magnitude": 5.0,
            "shock_time": "2099-06-01 12:00:00",
            "source_type": "cenc",
            "cancel": True,
        }
    )
    assert msg is None


def test_format_report_cenc():
    p = MessageProcessor()
    msg = p.format_message(
        {
            "type": "report",
            "organization": "中国地震台网中心",
            "place_name": "四川",
            "magnitude": 4.5,
            "shock_time": "2026-01-01 12:00:00",
            "depth": 10,
            "source_type": "cenc",
        }
    )
    assert msg is not None
    assert "四川" in msg
    assert "4.5级" in msg


def test_format_weather_title():
    p = MessageProcessor()
    msg = p.format_message(
        {
            "type": "weather",
            "title": "暴雨黄色预警",
            "place_name": "某市",
            "source_type": "weather",
        }
    )
    assert msg is not None
    assert "暴雨黄色预警" in msg


def test_csis_roman_helper():
    from utils.formatters.cenc import _csis_roman_intensity

    assert _csis_roman_intensity(6.4) == "VI"
    assert _csis_roman_intensity(6.6) == "VII"


def test_warning_color_from_config():
    p = MessageProcessor()
    color = p.get_message_color("warning")
    assert color.startswith("#")
