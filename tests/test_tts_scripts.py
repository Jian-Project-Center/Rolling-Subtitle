#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TTS 文案生成单测。"""
from __future__ import annotations

from utils.tts_alert import build_report_tts_script, build_warning_tts_script, sanitize_display_text


def test_build_warning_tts_script_basic():
    text = build_warning_tts_script(
        {
            "source_type": "cea",
            "place_name": "四川测试",
            "magnitude": 5.2,
            "updates": 1,
        }
    )
    assert "中国地震预警网" in text
    assert "第1报" in text
    assert "四川测试" in text
    assert "5.2级" in text


def test_build_report_tts_script_with_depth():
    text = build_report_tts_script(
        {
            "source_type": "cenc",
            "organization": "中国地震台网中心正式测定",
            "place_name": "测试地点",
            "magnitude": 5.0,
            "depth": 10,
            "shock_time": "2026-01-01 12:00:00",
        }
    )
    assert "测试地点" in text
    assert "5.0级" in text
    assert "震源深度10公里" in text


def test_sanitize_display_text_strips_brackets():
    assert sanitize_display_text("【气象预警】暴雨") == "气象预警，暴雨"
