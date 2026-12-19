#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TTS 去重 / 是否播报策略。"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional

from utils.audio_alert import classify_eew_audio_tier
from utils.warning_feedback_dedup import (
    event_key,
    is_startup_sync_message,
    register_warning_feedback_seen,
    should_play_warning_feedback,
)

_tts_state_lock = threading.Lock()
_tts_last_by_event: Dict[str, Dict[str, Any]] = {}
_tts_spoken_reports: list[Dict[str, Any]] = []
_SPOKEN_REPORTS_MAX = 300
_TTS_LAST_BY_EVENT_MAX = 500
_REPORT_TTS_MAX_AGE_SECONDS = 600
_WARNING_TTS_MAX_AGE_SECONDS = 300

_TTS_REPEAT_SMART = "smart"
_TTS_REPEAT_FIRST_ONLY = "first_only"
_TTS_REPEAT_ALWAYS = "always"


def _prune_tts_last_by_event() -> None:
    """按记录时间淘汰最旧项，将 _tts_last_by_event 压回上限。"""
    overflow = len(_tts_last_by_event) - _TTS_LAST_BY_EVENT_MAX
    if overflow <= 0:
        return
    items = sorted(
        _tts_last_by_event.items(),
        key=lambda kv: float((kv[1] or {}).get("time") or 0.0),
    )
    for key, _ in items[:overflow]:
        _tts_last_by_event.pop(key, None)

def _tts_tier_enabled(tier: str, alert_config: Any) -> bool:
    """检查指定档位（felt/critical）的 TTS 是否已启用。"""
    tier = (tier or "").strip().lower()
    if tier == "felt":
        return bool(getattr(alert_config, "felt_tts_enabled", False))
    if tier == "critical":
        return bool(getattr(alert_config, "critical_tts_enabled", False))
    return False

def _tts_repeat_for_tier(tier: str, alert_config: Any) -> int:
    """读取指定消息类型的 TTS 重复次数（1–10）。"""
    tier = (tier or "").strip().lower()
    if tier == "felt":
        repeat = getattr(alert_config, "felt_tts_repeat", 1)
    elif tier == "critical":
        repeat = getattr(alert_config, "critical_tts_repeat", 1)
    elif tier == "report":
        repeat = getattr(alert_config, "report_tts_repeat", 1)
    elif tier == "weather":
        repeat = getattr(alert_config, "weather_tts_repeat", 1)
    elif tier == "tsunami":
        repeat = getattr(alert_config, "tsunami_tts_repeat", 1)
    else:
        return 1
    try:
        n = int(repeat)
    except (TypeError, ValueError):
        n = 1
    return max(1, min(10, n))

def _event_key(parsed_data: Dict[str, Any]) -> str:
    """生成 TTS 去重用事件键（与预警音去重一致）。"""
    return event_key(parsed_data)

def _warning_updates_value(data: Dict[str, Any]) -> Optional[int]:
    """提取预警报数值；SA 源无报数字段时视为第 1 报。"""
    updates = data.get("updates")
    if updates is not None:
        try:
            updates = int(updates)
            if updates <= 0:
                updates = None
        except (TypeError, ValueError):
            updates = None
    source_type = (data.get("source_type") or "").strip()
    if updates is None and source_type == "sa":
        updates = 1
    if not updates or updates <= 0:
        return None
    return updates

def _tts_state_record(
    parsed_data: Dict[str, Any],
    mag: float,
    tier: str,
    now: float,
) -> Dict[str, Any]:
    """构建 TTS 去重状态快照。"""
    return {
        "time": now,
        "mag": mag,
        "tier": tier,
        "updates": _warning_updates_value(parsed_data),
        "final": bool(parsed_data.get("final", False)),
    }

def _should_speak_warning(
    parsed_data: Dict[str, Any],
    tier: str,
    *,
    policy: Optional[str] = None,
) -> bool:
    """预警：是否朗读（与告警音共用去重策略）。"""
    return should_play_warning_feedback(parsed_data, tier, policy=policy)

def _cenc_info_type_key(data: Dict[str, Any]) -> str:
    """CENC 测定类型键（来自 infoTypeName / info_type）。"""
    if (data.get("source_type") or "").strip() != "cenc":
        return ""
    info_type = _strip_brackets(
        str(data.get("info_type") or data.get("infoTypeName") or "")
    )
    if "正式测定" in info_type:
        return "official"
    if "自动测定" in info_type:
        return "auto"
    return info_type or "unknown"

def _is_cenc_same_report(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """CENC：同一 eventId + 同一 infoTypeName 视为同一速报；自动/正式测定分别朗读。"""
    if (a.get("source_type") or "").strip() != "cenc":
        return False
    if (b.get("source_type") or "").strip() != "cenc":
        return False

    type_a = _cenc_info_type_key(a)
    type_b = _cenc_info_type_key(b)
    if type_a != type_b:
        return False

    event_id_a = str(a.get("event_id") or a.get("id") or "").strip()
    event_id_b = str(b.get("event_id") or b.get("id") or "").strip()
    if event_id_a and event_id_b and event_id_a == event_id_b:
        return True

    shock_a = str(a.get("shock_time") or "").strip()
    shock_b = str(b.get("shock_time") or "").strip()
    return bool(shock_a and shock_b and shock_a == shock_b)

def _is_same_report_event(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """判断两条速报是否同一事件（CENC 自动/正式测定视为不同事件）。"""
    if _is_cenc_same_report(a, b):
        return True

    source_a = (a.get("source_type") or "").strip()
    source_b = (b.get("source_type") or "").strip()

    event_id_a = str(a.get("event_id") or a.get("id") or "").strip()
    event_id_b = str(b.get("event_id") or b.get("id") or "").strip()
    if event_id_a and event_id_b and event_id_a == event_id_b:
        if source_a == "cenc" and source_b == "cenc":
            if _cenc_info_type_key(a) != _cenc_info_type_key(b):
                return False
        return True

    shock_a = str(a.get("shock_time") or "").strip()
    shock_b = str(b.get("shock_time") or "").strip()
    if source_a and source_a == source_b and shock_a and shock_a == shock_b:
        if source_a == "cenc" and _cenc_info_type_key(a) != _cenc_info_type_key(b):
            return False
        place_a = _sanitize_place_name(str(a.get("place_name") or ""))
        place_b = _sanitize_place_name(str(b.get("place_name") or ""))
        if place_a and place_b and (place_a == place_b or place_a in place_b or place_b in place_a):
            return True

    if source_a == "cenc" and source_b == "cenc":
        if _cenc_info_type_key(a) != _cenc_info_type_key(b):
            return False

    try:
        from utils.event_dedup import find_duplicate_index

        idx = find_duplicate_index(a, [{"parsed_data": b, "received_at_ts": 0}])
        if idx is not None:
            return True
    except Exception:
        pass
    return False

def _find_spoken_report_index(parsed_data: Dict[str, Any]) -> Optional[int]:
    """在已朗读速报列表中查找与当前数据同一事件的索引。"""
    for idx in range(len(_tts_spoken_reports) - 1, -1, -1):
        if _is_same_report_event(parsed_data, _tts_spoken_reports[idx]):
            return idx
    return None

def _report_shock_age_seconds(parsed_data: Dict[str, Any]) -> Optional[float]:
    """发震至今秒数；无发震时间或无法解析时返回 None。"""
    shock_time_str = str((parsed_data or {}).get("shock_time") or "").strip()
    if not shock_time_str:
        return None
    try:
        from utils import timezone_utils

        shock_time = timezone_utils.parse_display_time(shock_time_str)
        if shock_time is None:
            return None
        return (timezone_utils.now_in_display_tz() - shock_time).total_seconds()
    except Exception:
        return None

def _is_report_too_old_for_tts(parsed_data: Dict[str, Any]) -> bool:
    """速报发震时间是否已超过允许朗读的最大年龄。"""
    age = _report_shock_age_seconds(parsed_data)
    if age is None:
        return False
    return age > _REPORT_TTS_MAX_AGE_SECONDS

def _is_warning_too_old_for_tts(parsed_data: Dict[str, Any]) -> bool:
    """预警发震时间是否已超过允许朗读的最大年龄。"""
    age = _report_shock_age_seconds(parsed_data)
    if age is None:
        return False
    return age > _WARNING_TTS_MAX_AGE_SECONDS

def _should_suppress_tts(parsed_data: Dict[str, Any], message_type: str) -> bool:
    """启动批量同步或过期消息：仅展示字幕，不朗读。"""
    pd = parsed_data or {}
    if is_startup_sync_message(pd):
        return True
    mt = (message_type or "").strip().lower()
    if mt == "warning":
        return _is_warning_too_old_for_tts(pd)
    if mt == "report" and not pd.get("is_tsunami"):
        return _is_report_too_old_for_tts(pd)
    return False

def _register_tts_seen(
    parsed_data: Dict[str, Any],
    message_type: str,
    config: Any,
    *,
    tier: Optional[str] = None,
) -> None:
    """启动同步等场景：跳过朗读但仍写入去重状态，避免后续 update 重复播报。"""
    pd = dict(parsed_data or {})
    mt = (message_type or "").strip().lower()
    if not pd or not mt:
        return

    ac = getattr(config, "alert_config", None)

    if mt == "report" and not pd.get("is_tsunami"):
        with _tts_state_lock:
            if _find_spoken_report_index(pd) is None:
                _tts_spoken_reports.append(dict(pd))
                if len(_tts_spoken_reports) > _SPOKEN_REPORTS_MAX:
                    del _tts_spoken_reports[:-_SPOKEN_REPORTS_MAX]
        return

    tier_key = (tier or "").strip().lower()
    if mt == "warning":
        if not tier_key and ac is not None:
            tier_key = classify_eew_audio_tier(pd, ac) or "felt"
        if not tier_key:
            tier_key = "felt"
        register_warning_feedback_seen(
            pd,
            tier_key,
            policy=getattr(ac, "warning_feedback_policy", "first_received"),
        )
        return
    elif mt == "weather":
        tier_key = "weather"
    elif mt == "report" and pd.get("is_tsunami"):
        tier_key = "tsunami"
    else:
        return

    try:
        mag = float(pd.get("magnitude") or 0.0)
    except (TypeError, ValueError):
        mag = 0.0

    key = _event_key(pd)
    with _tts_state_lock:
        _tts_last_by_event[key] = _tts_state_record(pd, mag, tier_key, time.time())
        _prune_tts_last_by_event()

def _should_speak_report(parsed_data: Dict[str, Any]) -> bool:
    """速报：收到即朗读；同一事件仅朗读一次（CENC 自动/正式测定分别计数）。"""
    with _tts_state_lock:
        if _find_spoken_report_index(parsed_data) is not None:
            return False
        _tts_spoken_reports.append(dict(parsed_data))
        if len(_tts_spoken_reports) > _SPOKEN_REPORTS_MAX:
            del _tts_spoken_reports[:-_SPOKEN_REPORTS_MAX]
        return True

def _should_speak_event(
    parsed_data: Dict[str, Any],
    alert_config: Any,
    tier: str,
) -> bool:
    """气象/海啸等非预警类消息的重复策略（保留最短间隔设置）。"""
    policy = str(getattr(alert_config, "tts_repeat_policy", _TTS_REPEAT_SMART) or _TTS_REPEAT_SMART)
    try:
        cooldown = max(0, int(getattr(alert_config, "tts_cooldown_seconds", 60) or 60))
    except (TypeError, ValueError):
        cooldown = 60

    key = _event_key(parsed_data)
    try:
        mag = float(parsed_data.get("magnitude") or 0.0)
    except (TypeError, ValueError):
        mag = 0.0

    now = time.time()
    with _tts_state_lock:
        prev = _tts_last_by_event.get(key)
        record = _tts_state_record(parsed_data, mag, tier, now)

        if prev is None:
            _tts_last_by_event[key] = record
            _prune_tts_last_by_event()
            return True

        if policy == _TTS_REPEAT_FIRST_ONLY:
            return False

        if policy == _TTS_REPEAT_ALWAYS:
            if now - float(prev.get("time") or 0) < max(10, cooldown):
                return False
            _tts_last_by_event[key] = record
            _prune_tts_last_by_event()
            return True

        elapsed = now - float(prev.get("time") or 0)
        prev_tier = str(prev.get("tier") or "")
        prev_mag = float(prev.get("mag") or 0.0)
        tier_changed = prev_tier and prev_tier != tier
        mag_changed = abs(prev_mag - mag) >= 0.5

        if tier_changed or mag_changed:
            _tts_last_by_event[key] = record
            _prune_tts_last_by_event()
            return True
        if elapsed >= cooldown:
            _tts_last_by_event[key] = record
            _prune_tts_last_by_event()
            return True
        return False

