#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows SAPI / pyttsx3 引擎。"""
from __future__ import annotations

import sys
import threading
from typing import Any, Tuple

from utils.logger import get_logger

logger = get_logger()
_thread_local = threading.local()


def _get_engine():
    """获取当前线程的 pyttsx3 引擎实例（线程本地缓存）。"""
    if not hasattr(_thread_local, "engine"):
        import pyttsx3

        if sys.platform == "win32":
            engine = pyttsx3.init("sapi5")
        else:
            engine = pyttsx3.init()
        _thread_local.engine = engine
    return _thread_local.engine

def _apply_engine_settings(alert_config: Any) -> None:
    """将语速、音量、语音角色等设置应用到 TTS 引擎。"""
    engine = _get_engine()
    try:
        rate = int(getattr(alert_config, "tts_rate", 150) or 150)
    except (TypeError, ValueError):
        rate = 150
    rate = max(80, min(300, rate))
    try:
        engine.setProperty("rate", rate)
    except Exception:
        pass

    try:
        volume_pct = int(getattr(alert_config, "sound_volume", 100) or 100)
    except (TypeError, ValueError):
        volume_pct = 100
    volume_pct = max(0, min(100, volume_pct))
    try:
        engine.setProperty("volume", volume_pct / 100.0)
    except Exception:
        pass

    voice_id = (getattr(alert_config, "tts_voice", "") or "").strip()
    if voice_id:
        try:
            engine.setProperty("voice", voice_id)
        except Exception:
            pass

def list_tts_voices() -> Tuple[str, ...]:
    """列举系统可用 TTS 语音 ID。"""
    try:
        engine = _get_engine()
        voices = engine.getProperty("voices") or []
        return tuple(getattr(v, "id", "") or "" for v in voices if getattr(v, "id", ""))
    except Exception as e:
        logger.debug(f"列举 TTS 语音失败: {e}")
        return ()

def has_chinese_tts_voice() -> bool:
    """检测系统是否安装了中文 TTS 语音包。"""
    try:
        engine = _get_engine()
        for voice in engine.getProperty("voices") or []:
            name = f"{getattr(voice, 'name', '')} {getattr(voice, 'id', '')}".lower()
            if "chinese" in name or "zh-" in name or "huihui" in name or "kangkang" in name:
                return True
    except Exception:
        pass
    return False

def _speak_blocking(text: str, alert_config: Any, repeat: int = 1) -> None:
    """在当前线程阻塞式朗读文本（仅 Windows SAPI）。"""
    script = (text or "").strip()
    if not script:
        return
    if sys.platform != "win32":
        logger.debug("TTS 当前仅支持 Windows SAPI")
        return
    repeat = max(1, min(10, int(repeat or 1)))
    try:
        _apply_engine_settings(alert_config)
        engine = _get_engine()
        for _ in range(repeat):
            engine.say(script)
            engine.runAndWait()
    except Exception as e:
        logger.debug(f"TTS 播报失败: {e}")

def _feedback_mode(alert_config: Any) -> str:
    """告警反馈仅 TTS（预设 WAV 已移除）。"""
    return "tts"

