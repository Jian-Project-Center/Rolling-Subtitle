#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页 TTS 试听样例。"""
from __future__ import annotations

import threading
from typing import Any, Dict, Optional

from utils.audio_alert import classify_eew_audio_tier
from utils.logger import get_logger
from utils.tts_alert.feedback import _run_tts_feedback
from utils.tts_alert.policy import _tts_repeat_for_tier
from utils.tts_alert.scripts import (
    build_report_tts_script,
    build_warning_tts_script,
    sanitize_display_text,
)

logger = get_logger()


def _tts_test_sample_entry(kind: str) -> Optional[Dict[str, Any]]:
    """内置 TTS 测试样例。"""
    target = (kind or "").strip().lower()
    if target == "warning":
        return {
            "message_type": "warning",
            "scroll_text": "【中国地震预警网】第1报，测试地点发生5.2级地震，震源深度10公里。",
            "parsed_data": {
                "type": "warning",
                "source_type": "cea",
                "organization": "中国地震预警网",
                "place_name": "测试地点",
                "magnitude": 5.2,
                "depth": 10,
                "updates": 1,
                "shock_time": "2026-01-01 12:00:00",
            },
        }
    if target == "report":
        return {
            "message_type": "report",
            "scroll_text": "【中国地震台网中心正式测定】2026-01-01 12:00:00，测试地点发生5.0级地震，震源深度10公里。",
            "parsed_data": {
                "type": "report",
                "source_type": "cenc",
                "organization": "中国地震台网中心正式测定",
                "place_name": "测试地点",
                "magnitude": 5.0,
                "depth": 10,
                "shock_time": "2026-01-01 12:00:00",
            },
        }
    if target == "weather":
        text = "【气象预警】测试市发布暴雨黄色预警信号。"
        return {
            "message_type": "weather",
            "scroll_text": text,
            "message_text": text,
            "parsed_data": {
                "type": "weather",
                "source_type": "weatheralarm",
                "organization": "气象预警",
                "place_name": "测试市",
            },
        }
    if target == "tsunami":
        text = "【自然资源部海啸预警中心】测试海域发生地震，发布海啸警报。"
        return {
            "message_type": "report",
            "scroll_text": text,
            "message_text": text,
            "parsed_data": {
                "type": "report",
                "source_type": "tsunami",
                "organization": "自然资源部海啸预警中心",
                "place_name": "测试海域",
                "is_tsunami": True,
            },
        }
    return None

def _resolve_tts_display_text(
    entry: Dict[str, Any],
    config: Any,
    *,
    message_type: str = "",
) -> str:
    """优先从 parsed_data 还原完整滚动字幕，其次使用 scroll_text / message_text。"""
    pd = entry.get("parsed_data") or {}
    mt = (message_type or entry.get("message_type") or "").strip().lower()
    if isinstance(pd, dict) and pd:
        fmt_type = mt or str(pd.get("type") or "").strip().lower()
        if pd.get("is_tsunami"):
            fmt_type = "report"
        if fmt_type in ("weather", "report", "warning"):
            try:
                from utils.message_processor import MessageProcessor

                formatted = MessageProcessor().format_message(
                    {**pd, "type": fmt_type or pd.get("type")},
                    ignore_warning_expiry=True,
                )
                if formatted and str(formatted).strip():
                    return str(formatted).strip()
            except Exception:
                pass
    return str(entry.get("scroll_text") or entry.get("message_text") or "").strip()

def _start_tts_test_from_entry(
    config: Any,
    entry: Dict[str, Any],
    kind: str,
) -> bool:
    """根据样例条目启动测试朗读；脚本与正式播报一致。"""
    ac = getattr(config, "alert_config", None)
    pd = dict(entry.get("parsed_data") or {}) if isinstance(entry.get("parsed_data"), dict) else {}
    target = (kind or "").strip().lower()
    display = ""

    if target == "warning":
        script = build_warning_tts_script(pd, config)
        tier = classify_eew_audio_tier(pd, ac) if ac is not None else "felt"
        tier = tier or "felt"
        repeat = _tts_repeat_for_tier(tier, ac) if ac is not None else 1
        message_type = "warning"
    elif target == "report":
        script = build_report_tts_script(pd, config)
        repeat = _tts_repeat_for_tier("report", ac) if ac is not None else 1
        message_type = "report"
    elif target == "weather":
        display = _resolve_tts_display_text(entry, config, message_type="weather")
        script = sanitize_display_text(display, config)
        repeat = _tts_repeat_for_tier("weather", ac) if ac is not None else 1
        message_type = "weather"
    elif target == "tsunami":
        display = _resolve_tts_display_text(entry, config, message_type="report")
        script = sanitize_display_text(display, config)
        repeat = _tts_repeat_for_tier("tsunami", ac) if ac is not None else 1
        message_type = "report"
        pd["is_tsunami"] = True
    else:
        return False

    if not (script or "").strip():
        return False

    def _run() -> None:
        try:
            _run_tts_feedback(
                config,
                message_type,
                pd,
                display_text=display if target in ("weather", "tsunami") else None,
                test_script=script,
                test_repeat=repeat,
            )
        except Exception as e:
            logger.debug(f"TTS 测试失败 ({target}): {e}")

    threading.Thread(
        target=_run, daemon=True, name=f"TtsTest-{target}"
    ).start()
    return True

def test_tts_from_latest(config: Any, kind: str) -> bool:
    """设置页测试：用内置样例朗读预警/速报/气象/海啸。"""
    entry = _tts_test_sample_entry(kind)
    if entry is None:
        return False
    return _start_tts_test_from_entry(config, entry, kind)

def test_tts_alert(config: Any, tier: str = "felt") -> bool:
    """设置页测试：朗读预警样例。"""
    _ = tier
    return test_tts_from_latest(config, "warning")

def test_tts_report(config: Any) -> bool:
    """设置页测试：朗读速报样例。"""
    return test_tts_from_latest(config, "report")

def test_tts_weather(config: Any) -> bool:
    """设置页测试：朗读气象样例。"""
    return test_tts_from_latest(config, "weather")

def test_tts_tsunami(config: Any) -> bool:
    """设置页测试：朗读海啸样例。"""
    return test_tts_from_latest(config, "tsunami")

