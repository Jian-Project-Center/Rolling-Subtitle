#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TTS 反馈触发与播报主流程。"""
from __future__ import annotations

import threading
from typing import Any, Dict, Optional

from utils.audio_alert import classify_eew_audio_tier
from utils.logger import get_logger
from utils.tts_alert.engine import _feedback_mode, _speak_blocking
from utils.tts_alert.policy import (
    _WARNING_TTS_MAX_AGE_SECONDS,
    _register_tts_seen,
    _should_speak_event,
    _should_speak_report,
    _should_speak_warning,
    _should_suppress_tts,
    _tts_repeat_for_tier,
    _tts_tier_enabled,
)
from utils.tts_alert.scripts import (
    build_report_tts_script,
    build_warning_tts_script,
    sanitize_display_text,
)

logger = get_logger()
_play_lock = threading.Lock()


def _run_tts_feedback(
    config: Any,
    message_type: str,
    parsed_data: Optional[Dict[str, Any]],
    *,
    tier: Optional[str] = None,
    display_text: Optional[str] = None,
    test_script: Optional[str] = None,
    test_repeat: int = 1,
) -> None:
    """TTS 播报主逻辑：按消息类型生成脚本并阻塞朗读。"""
    ac = getattr(config, "alert_config", None)
    if ac is None:
        return
    if _feedback_mode(ac) != "tts" and test_script is None:
        return

    pd = parsed_data or {}
    mt = (message_type or "warning").strip().lower()

    if test_script is not None:
        with _play_lock:
            _speak_blocking(test_script, ac, test_repeat)
        return

    if mt == "weather":
        if not bool(getattr(ac, "weather_tts_enabled", True)):
            return
        if _should_suppress_tts(pd, mt):
            _register_tts_seen(pd, mt, config)
            logger.debug("启动同步或策略跳过气象 TTS")
            return
        script = sanitize_display_text(display_text or "", config)
        if not script:
            return
        if pd and not _should_speak_event(pd, ac, "weather"):
            return
        repeat = _tts_repeat_for_tier("weather", ac)
        with _play_lock:
            _speak_blocking(script, ac, repeat)
        return

    if mt == "report":
        if pd.get("is_tsunami"):
            if not bool(getattr(ac, "tsunami_tts_enabled", True)):
                return
            if _should_suppress_tts(pd, mt):
                _register_tts_seen(pd, mt, config)
                logger.debug("启动同步跳过海啸 TTS")
                return
            script = sanitize_display_text(display_text or "", config)
            if not script:
                return
            if pd and not _should_speak_event(pd, ac, "tsunami"):
                return
            repeat = _tts_repeat_for_tier("tsunami", ac)
            with _play_lock:
                _speak_blocking(script, ac, repeat)
            return

        if not bool(getattr(ac, "report_tts_enabled", True)):
            return
        msg_cfg = getattr(config, "message_config", None)
        # 与 geo_utils.passes_magnitude_filter 一致：仅地震速报受阈值约束
        if (
            msg_cfg is not None
            and not pd.get("is_tsunami")
            and not pd.get("is_typhoon")
            and not pd.get("jian_typhoon")
        ):
            try:
                min_mag = float(getattr(msg_cfg, "min_report_magnitude", 0) or 0)
            except (TypeError, ValueError):
                min_mag = 0.0
            if min_mag > 0:
                try:
                    mag = float(pd.get("magnitude") or 0)
                except (TypeError, ValueError):
                    mag = 0.0
                if mag < min_mag:
                    return
        if _should_suppress_tts(pd, mt):
            _register_tts_seen(pd, mt, config)
            logger.debug(
                "启动同步或过期速报，跳过 TTS: source=%s, shock_time=%s",
                pd.get("source_type"),
                pd.get("shock_time"),
            )
            return
        if pd and not _should_speak_report(pd):
            return
        script = build_report_tts_script(pd, config)
        repeat = _tts_repeat_for_tier("report", ac)
        with _play_lock:
            _speak_blocking(script, ac, repeat)
        return

    if mt != "warning":
        return

    tier_key = (tier or "").strip().lower() or classify_eew_audio_tier(pd, ac)
    if not tier_key or not _tts_tier_enabled(tier_key, ac):
        return
    if _should_suppress_tts(pd, mt):
        _register_tts_seen(pd, mt, config, tier=tier_key)
        logger.debug(
            "预警发震时间已超过 %s 秒或启动同步，跳过 TTS: source=%s, shock_time=%s",
            _WARNING_TTS_MAX_AGE_SECONDS,
            pd.get("source_type"),
            pd.get("shock_time"),
        )
        return
    script = build_warning_tts_script(pd, config)
    repeat = _tts_repeat_for_tier(tier_key, ac)
    with _play_lock:
        if pd and not pd.get("_simulate") and not _should_speak_warning(
            pd,
            tier_key,
            policy=getattr(ac, "warning_feedback_policy", "first_received"),
        ):
            return
        _speak_blocking(script, ac, repeat)

def trigger_alert_feedback(
    config: Any,
    message_type: str = "warning",
    parsed_data: Optional[Dict[str, Any]] = None,
    display_text: Optional[str] = None,
) -> None:
    """TTS 模式下在后台线程朗读预警/速报/气象/海啸。"""
    ac = getattr(config, "alert_config", None)
    if ac is None or _feedback_mode(ac) != "tts":
        return
    if message_type not in ("warning", "report", "weather"):
        return

    def _run() -> None:
        try:
            _run_tts_feedback(
                config, message_type, parsed_data, display_text=display_text
            )
        except Exception as e:
            logger.debug(f"TTS 播报失败: {e}")

    threading.Thread(target=_run, daemon=True, name="TtsAlert").start()

