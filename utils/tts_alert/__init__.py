#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""预警/速报 TTS 语音播报（Windows SAPI / pyttsx3，离线）。"""
from __future__ import annotations

from utils.tts_alert.engine import has_chinese_tts_voice, list_tts_voices
from utils.tts_alert.feedback import trigger_alert_feedback
from utils.tts_alert.scripts import (
    build_report_tts_script,
    build_tts_script,
    build_warning_tts_script,
    sanitize_display_text,
)
from utils.tts_alert.testing import (
    test_tts_alert,
    test_tts_from_latest,
    test_tts_report,
    test_tts_tsunami,
    test_tts_weather,
)

__all__ = [
    "build_report_tts_script",
    "build_tts_script",
    "build_warning_tts_script",
    "has_chinese_tts_voice",
    "list_tts_voices",
    "sanitize_display_text",
    "test_tts_alert",
    "test_tts_from_latest",
    "test_tts_report",
    "test_tts_tsunami",
    "test_tts_weather",
    "trigger_alert_feedback",
]
