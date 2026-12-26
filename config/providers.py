#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主源互斥、开关判定与规范化。"""
from __future__ import annotations

from typing import Dict, List, Any, Optional, Tuple

from config.constants import (
    AUX_SOURCES_MASTER_KEY,
    CAPQHT_MASTER_KEY,
    CAPQHT_SHORT_TO_PARSE_FLAG,
    DATA_PROVIDER_CAPQHT,
    DATA_PROVIDER_EQSC,
    DATA_PROVIDER_JIAN,
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDERS,
    EQSC_PARSE_FLAGS,
    EQSC_WS_URL,
    JIAN_MASTER_KEY,
    JIAN_SHORT_TO_PARSE_FLAG,
    P2PQUAKE_WSS_URL,
    PANCAKES_WS_ALL_URL,
    WHEWS_MASTER_KEY,
    WOLFX_ALL_EEW_URL,
    WOLFX_MASTER_KEY,
    capqht_parse_flag_for_internal,
    is_whews_all_url,
    jian_parse_flag_for_internal,
)


def _runtime_config():
    from config.app_config import Config as _Config
    return _Config()

def whews_cea_app_configured(ws_config: Any = None) -> bool:
    """是否已具备 CEA App 凭证（内置或配置；公开版始终注入内置）。"""
    try:
        from utils.whews_cea_builtin import apply_builtin_whews_cea_credentials

        cfg = ws_config
        if cfg is None:
            cfg = _runtime_config().ws_config
        apply_builtin_whews_cea_credentials(cfg)
        app_id = (getattr(cfg, "whews_cea_app_id", "") or "").strip()
        app_secret = (getattr(cfg, "whews_cea_app_secret", "") or "").strip()
        return bool(app_id and app_secret)
    except Exception:
        return False

def normalize_data_provider(value: Any) -> str:
    """规范化数据源提供者取值；无效/空值默认 Jian Project。"""
    v = str(value or "").strip().lower()
    if v in ("jianproject", "jian_project", "sismotide"):
        return DATA_PROVIDER_JIAN
    if v in ("capqht", "capquake", "cap-quake", "cap_quake"):
        return DATA_PROVIDER_CAPQHT
    if v in ("eqsc", "equake", "equake.top"):
        return DATA_PROVIDER_EQSC
    if v in DATA_PROVIDERS:
        return v
    return DATA_PROVIDER_JIAN

def is_whews_all_enabled(enabled_sources: Dict[str, Any]) -> bool:
    """Whews /ws/all 是否启用（兼容旧版以完整 URL 为键的配置）。"""
    if not isinstance(enabled_sources, dict):
        return False
    if enabled_sources.get(WHEWS_MASTER_KEY, False):
        return True
    for key, val in enabled_sources.items():
        if val and isinstance(key, str) and is_whews_all_url(key):
            return True
    return False

WEATHER_SOURCE_FLAGS: Dict[str, str] = {
    "jian": "jian_parse_weather",
    "whews": "whews_parse_weatheralarm",
}

def enforce_weather_source_mutex(message_config: Any, prefer: str = "") -> str:
    """确保最多一个气象预警源开启；多项为真时优先保留 prefer（通常为当前主源）。"""
    enabled = [
        key
        for key, flag in WEATHER_SOURCE_FLAGS.items()
        if bool(getattr(message_config, flag, False))
    ]
    if len(enabled) <= 1:
        return enabled[0] if enabled else ""
    prefer_key = str(prefer or "").strip().lower()
    keep = prefer_key if prefer_key in enabled else enabled[0]
    for key in enabled:
        if key == keep:
            continue
        flag = WEATHER_SOURCE_FLAGS[key]
        if hasattr(message_config, flag):
            setattr(message_config, flag, False)
    return keep

def sync_weather_source_to_provider(
    message_config: Any,
    provider: Any,
    *,
    weather_wanted: Any = None,
) -> str:
    """
    主数据源切换时迁移气象预警勾选：
    若用户希望启用气象（当前已勾选，或 CAPQHT 期间保留的意向），
    则改开当前主源气象并关闭另一侧；否则保持关闭。
    返回当前启用的气象源键（jian / whews / ''）。
    CAPQHT / EQSC 无中央台气象源：切到它们时关闭两侧勾选，但保留意向以便切回主源后恢复。
    """
    provider = normalize_data_provider(provider)
    jian_flag = WEATHER_SOURCE_FLAGS["jian"]
    whews_flag = WEATHER_SOURCE_FLAGS["whews"]
    any_on = bool(getattr(message_config, jian_flag, False)) or bool(
        getattr(message_config, whews_flag, False)
    )
    if any_on:
        setattr(message_config, "_weather_wanted", True)
    if weather_wanted is not None:
        setattr(message_config, "_weather_wanted", bool(weather_wanted))
    wanted = bool(getattr(message_config, "_weather_wanted", False)) or any_on

    if provider in (DATA_PROVIDER_CAPQHT, DATA_PROVIDER_EQSC):
        if hasattr(message_config, jian_flag):
            setattr(message_config, jian_flag, False)
        if hasattr(message_config, whews_flag):
            setattr(message_config, whews_flag, False)
        return ""
    if not wanted:
        setattr(message_config, "_weather_wanted", False)
        return ""
    setattr(message_config, "_weather_wanted", True)
    if provider == DATA_PROVIDER_WHEWS:
        if hasattr(message_config, whews_flag):
            setattr(message_config, whews_flag, True)
        if hasattr(message_config, jian_flag):
            setattr(message_config, jian_flag, False)
        return "whews"
    if hasattr(message_config, jian_flag):
        setattr(message_config, jian_flag, True)
    if hasattr(message_config, whews_flag):
        setattr(message_config, whews_flag, False)
    return "jian"

MAIN_JMA_REPORT_PARSE_FLAGS: Tuple[str, ...] = (
    "jian_parse_jma",   # Jian Project /jma → jma_eq
    "whews_parse_jma",  # Whews /ws/jma → jma_eq
    "capqht_parse_jma_report",  # CAPQHT jma_report → jma_eq
    "eqsc_parse_jma_report",  # EQSC jma_report → jma_eq
)

P2P_JMA_REPORT_PARSE_FLAG = "p2pquake_parse_551"

def main_jma_report_enabled(message_config: Any) -> bool:
    """主数据源是否启用了 JMA 地震情报解析。"""
    return any(
        bool(getattr(message_config, flag, False))
        for flag in MAIN_JMA_REPORT_PARSE_FLAGS
    )

def p2p_jma_report_enabled(message_config: Any) -> bool:
    """P2PQuake 是否启用了 551 地震情报解析。"""
    return bool(getattr(message_config, P2P_JMA_REPORT_PARSE_FLAG, False))

def enforce_jma_report_mutex(
    message_config: Any,
    *,
    prefer: str = "main",
) -> str:
    """
    P2PQuake 551 与主源 JMA 情报互斥。
    冲突时 prefer='main' 保留主源并关闭 P2P 551；prefer='p2p' 则相反。
    返回当前保留侧：'main' / 'p2p' / ''。
    """
    p2p_on = p2p_jma_report_enabled(message_config)
    main_on = main_jma_report_enabled(message_config)
    if not p2p_on and not main_on:
        return ""
    if p2p_on and not main_on:
        return "p2p"
    if main_on and not p2p_on:
        return "main"
    # 双边皆开：按 prefer 收敛
    keep = "p2p" if prefer == "p2p" else "main"
    if keep == "main":
        if hasattr(message_config, P2P_JMA_REPORT_PARSE_FLAG):
            setattr(message_config, P2P_JMA_REPORT_PARSE_FLAG, False)
    else:
        for flag in MAIN_JMA_REPORT_PARSE_FLAGS:
            if hasattr(message_config, flag):
                setattr(message_config, flag, False)
    return keep

def active_weather_source(message_config: Any) -> str:
    """返回当前启用的气象预警源键（jian / whews），无则空串。"""
    for key, flag in WEATHER_SOURCE_FLAGS.items():
        if bool(getattr(message_config, flag, False)):
            return key
    return ""

def weather_provider_for_parsed(parsed_data: Dict[str, Any]) -> Optional[str]:
    """根据解析结果判断气象预警归属（用于互斥门控）。"""
    if not isinstance(parsed_data, dict):
        return None
    msg_type = str(parsed_data.get("type") or "").strip().lower()
    st = str(parsed_data.get("source_type") or "").strip().lower()
    if st == "weatheralarm" or msg_type == "weather":
        if parsed_data.get("jian"):
            return "jian"
        if parsed_data.get("whews"):
            return "whews"
        # 未知气象归属时不放行
        return None
    return None

def _normalize_source_url(url: str) -> str:
    """规范化数据源 URL 比较键（去空白、去尾斜杠）。"""
    return (url or "").strip().rstrip("/")

def is_custom_data_source_url(url: str, config: Optional["Config"] = None) -> bool:
    """判断 URL 是否为当前配置的自定义数据源。"""
    cfg = config or _runtime_config()
    custom = _normalize_source_url(getattr(cfg, "custom_data_source_url", "") or "")
    return bool(custom and _normalize_source_url(url) == custom)

def is_ws_url_enabled(config: "Config", url: str) -> bool:
    """WebSocket 是否应处理业务消息（自定义源看 custom_data_source_url）。"""
    if is_custom_data_source_url(url, config):
        return bool(_normalize_source_url(config.custom_data_source_url or ""))
    # 兼容尾斜杠差异
    if config.enabled_sources.get(url, None) is not None:
        return bool(config.enabled_sources.get(url))
    norm = _normalize_source_url(url)
    for key, val in config.enabled_sources.items():
        if _normalize_source_url(key) == norm:
            return bool(val)
    return True

def wolfx_master_enabled(enabled_sources: Dict[str, Any]) -> bool:
    """Wolfx 总开关（全局辅助源）。"""
    if not isinstance(enabled_sources, dict):
        return False
    return bool(
        enabled_sources.get(WOLFX_MASTER_KEY, False)
        or enabled_sources.get(WOLFX_ALL_EEW_URL, False)
    )

def pancakes_master_enabled(enabled_sources: Dict[str, Any]) -> bool:
    """PancakesAPI 总开关是否开启（依赖辅助总开关）。"""
    if not aux_sources_enabled(enabled_sources):
        return False
    return bool(enabled_sources.get(PANCAKES_WS_ALL_URL, False))

def aux_sources_enabled(enabled_sources: Dict[str, Any]) -> bool:
    """辅助数据源总开关（Wolfx / P2PQuake / PancakesAPI）；缺省视为开启以兼容旧配置。"""
    if not isinstance(enabled_sources, dict):
        return True
    if AUX_SOURCES_MASTER_KEY not in enabled_sources:
        return True
    return bool(enabled_sources.get(AUX_SOURCES_MASTER_KEY, True))

def _any_jian_parse_flag_enabled(config: "Config") -> bool:
    """任一 Jian 子源解析开关启用。"""
    mc = config.message_config
    for flag in JIAN_SHORT_TO_PARSE_FLAG.values():
        if bool(getattr(mc, flag, True)):
            return True
    return False

def jian_internal_enabled(config: "Config", internal: str) -> bool:
    """判断 Jian 子源是否启用（须为主提供者且总开关打开）。"""
    if config.get_active_data_provider() != DATA_PROVIDER_JIAN:
        return False
    if not config.enabled_sources.get(JIAN_MASTER_KEY, False):
        return False
    flag = jian_parse_flag_for_internal(internal)
    if flag:
        return bool(getattr(config.message_config, flag, True))
    return False

def any_jian_source_enabled(config: "Config") -> bool:
    """Jian Project 主源是否应建连（主提供者 + 总开关 + 至少一项子源）。"""
    if config.get_active_data_provider() != DATA_PROVIDER_JIAN:
        return False
    if not config.enabled_sources.get(JIAN_MASTER_KEY, False):
        return False
    return _any_jian_parse_flag_enabled(config)

def _any_capqht_parse_flag_enabled(config: "Config") -> bool:
    mc = config.message_config
    for flag in CAPQHT_SHORT_TO_PARSE_FLAG.values():
        if bool(getattr(mc, flag, True)):
            return True
    return False

def capqht_internal_enabled(config: "Config", internal: str) -> bool:
    if config.get_active_data_provider() != DATA_PROVIDER_CAPQHT:
        return False
    if not config.enabled_sources.get(CAPQHT_MASTER_KEY, False):
        return False
    flag = capqht_parse_flag_for_internal(internal)
    if flag:
        return bool(getattr(config.message_config, flag, True))
    return False

def any_capqht_source_enabled(config: "Config") -> bool:
    if config.get_active_data_provider() != DATA_PROVIDER_CAPQHT:
        return False
    if not config.enabled_sources.get(CAPQHT_MASTER_KEY, False):
        return False
    return _any_capqht_parse_flag_enabled(config)

def _any_eqsc_parse_flag_enabled(config: "Config") -> bool:
    mc = config.message_config
    for flag in EQSC_PARSE_FLAGS:
        if bool(getattr(mc, flag, True)):
            return True
    return False

def any_eqsc_source_enabled(config: "Config") -> bool:
    """EQSC 主源是否应建连（主提供者 + 总开关 + 至少一项子源）。"""
    if config.get_active_data_provider() != DATA_PROVIDER_EQSC:
        return False
    if not config.enabled_sources.get(EQSC_WS_URL, False):
        return False
    return _any_eqsc_parse_flag_enabled(config)

def p2pquake_master_enabled(enabled_sources: Dict[str, Any]) -> bool:
    """
    P2PQuake 总开关：与设置页「P2PQuake（HTTP + WebSocket）」一致。
    以 WSS 项为唯一真值；配置加载时会将两条 HTTP 项同步为与此相同。
    """
    if not isinstance(enabled_sources, dict):
        return False
    return bool(enabled_sources.get(P2PQUAKE_WSS_URL, False))

