#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配置迁移与缺项补全（由 Config 委托调用）。"""
from __future__ import annotations

from typing import Any, Dict

from utils.logger import get_logger

from config.app_meta import *  # noqa: F403
from config.constants import *  # noqa: F403
from config.providers import *  # noqa: F403

logger = get_logger()

def _migrate_whews_host_primary_swap(cfg, saved_schema: int) -> bool:
    """一次性将旧默认主站 api.2v8.cn 迁到 api.beecld.com，并补齐服务器选择模式。"""
    try:
        schema = int(saved_schema or 0)
    except (TypeError, ValueError):
        schema = 0
    cfg.whews_host_schema = max(schema, WHEWS_HOST_SCHEMA)
    if schema >= WHEWS_HOST_SCHEMA and str(
        getattr(cfg.ws_config, "whews_endpoint_mode", "") or ""
    ).strip():
        # 已迁完且已有模式：仅规范配置键
        cfg.ws_config.whews_host = WHEWS_HOST_PRIMARY
        cfg.ws_config.whews_endpoint_mode = normalize_whews_endpoint_mode(
            getattr(cfg.ws_config, "whews_endpoint_mode", WHEWS_ENDPOINT_MODE_AUTO)
        )
        return False

    changed = False
    old_h = _WHEWS_LEGACY_PRIMARY_HOST
    new_h = WHEWS_HOST_PRIMARY
    cur = normalize_whews_host(getattr(cfg.ws_config, "whews_host", WHEWS_HOST_PRIMARY))

    # 旧「仅主机」→ 服务器选择
    mode_raw = str(getattr(cfg.ws_config, "whews_endpoint_mode", "") or "").strip()
    if not mode_raw:
        if cur == WHEWS_HOST_BACKUP:
            cfg.ws_config.whews_endpoint_mode = WHEWS_ENDPOINT_MODE_BACKUP
        else:
            cfg.ws_config.whews_endpoint_mode = WHEWS_ENDPOINT_MODE_AUTO
        changed = True
    else:
        cfg.ws_config.whews_endpoint_mode = normalize_whews_endpoint_mode(mode_raw)

    if cur == old_h:
        changed = True
    # ENABLED_SOURCES 里的旧主站 URL 键改写到新主服务器
    rewritten = {}
    for key, enabled in list(cfg.enabled_sources.items()):
        if not isinstance(key, str):
            rewritten[key] = enabled
            continue
        low = key.lower()
        if old_h in low:
            idx = low.find(old_h)
            new_key = key[:idx] + new_h + key[idx + len(old_h) :]
            rewritten[new_key] = bool(enabled)
            if new_key != key:
                changed = True
            continue
        if WHEWS_HOST_BACKUP in low and "ws/" in low:
            # 备服务器 URL 统一改成主服务器键（模式单独控制）
            idx = low.find(WHEWS_HOST_BACKUP)
            new_key = key[:idx] + new_h + key[idx + len(WHEWS_HOST_BACKUP) :]
            rewritten[new_key] = bool(enabled)
            if new_key != key:
                changed = True
            continue
        rewritten[key] = enabled
    if rewritten != cfg.enabled_sources:
        cfg.enabled_sources = rewritten
        changed = True

    cfg.ws_config.whews_host = WHEWS_HOST_PRIMARY
    cfg.whews_host_schema = WHEWS_HOST_SCHEMA
    if changed:
        logger.info(
            f"Whews 主备已对调：默认主机 {old_h} → {new_h}；"
            f"服务器选择={cfg.ws_config.whews_endpoint_mode}"
        )
    return True


def _sync_p2pquake_http_with_wss(cfg) -> None:
    """P2PQuake 以 WSS 为实时通道；HTTP 键强制关闭，避免 HTTPPollingManager 持续轮询。
    启动补拉由 WebSocketManager._fetch_p2p_initial_http 单独完成。
    """
    cfg._migrate_p2pquake_http_keys()
    for u in P2PQUAKE_HTTP_SOURCE_KEYS:
        cfg.enabled_sources[u] = False


def _migrate_p2pquake_http_keys(cfg) -> None:
    """将旧版 P2PQuake HTTP 键迁移为聚合 history URL，并清理废弃键。"""
    legacy_keys = [
        "https://api.p2pquake.net/v2/history?codes=551&limit=3",
        "https://api.p2pquake.net/v2/jma/tsunami?limit=1",
    ]
    for key in legacy_keys:
        cfg.enabled_sources.pop(key, None)
        cfg.http_poll_intervals.pop(key, None)
    agg = P2PQUAKE_HISTORY_AGGREGATE_URL
    if agg not in cfg.enabled_sources:
        cfg.enabled_sources[agg] = False
    if agg not in cfg.http_poll_intervals:
        cfg.http_poll_intervals[agg] = DEFAULT_HTTP_POLL_INTERVALS.get(agg, 2)


def _ensure_eqsc_ws_defaults(cfg) -> None:
    """补全 EQSC WebSocket 开关键；归一旧端口/根路径到 /v1。"""
    for legacy in (
        "wss://equake.top:50023/",
        "wss://equake.top:50023",
        "wss://equake.top/",
        "wss://equake.top",
    ):
        if legacy.rstrip("/") == EQSC_WS_URL.rstrip("/"):
            continue
        if cfg.enabled_sources.pop(legacy, False):
            cfg.enabled_sources[EQSC_WS_URL] = True
            logger.info(f"已迁移 EQSC WebSocket 地址: {legacy} -> {EQSC_WS_URL}")
    # 清掉 equake.top 的残留 HTTP 轮询键（已不再使用）
    for key in list(cfg.enabled_sources.keys()):
        low = str(key).lower()
        if "equake.top" in low and low.startswith(("http://", "https://")):
            cfg.enabled_sources.pop(key, None)
            cfg.http_poll_intervals.pop(key, None)
    if EQSC_WS_URL not in cfg.enabled_sources:
        cfg.enabled_sources[EQSC_WS_URL] = False
    cfg._sync_eqsc_ws_master()


def _sync_eqsc_ws_master(cfg) -> None:
    """按主数据源对齐 EQSC WSS（选中 EQSC 时启用；解析勾选只影响 scopes）。"""
    cfg.enabled_sources[EQSC_WS_URL] = (
        cfg.get_active_data_provider() == DATA_PROVIDER_EQSC
    )


def _ensure_whews_source_defaults(cfg) -> None:
    """补全无界科技 WebSocket 开关缺项；迁移 URL 键 → WHEWS_MASTER_KEY。"""
    cfg._migrate_whews_url_keys_to_master()
    if WHEWS_MASTER_KEY not in cfg.enabled_sources:
        cfg.enabled_sources[WHEWS_MASTER_KEY] = False
    for url in all_whews_ws_urls():
        if url not in cfg.enabled_sources:
            cfg.enabled_sources[url] = False
    cfg._disable_whews_dedicated_endpoints()


def _migrate_whews_url_keys_to_master(cfg) -> None:
    """将以 /ws/all URL（含 token 查询参数）为键的开关迁移为 WHEWS_MASTER_KEY。"""
    enabled = False
    for key, val in list(cfg.enabled_sources.items()):
        if not isinstance(key, str):
            continue
        if is_whews_all_url(key) and val:
            enabled = True
    if enabled:
        cfg.enabled_sources[WHEWS_MASTER_KEY] = True
    for key in list(cfg.enabled_sources.keys()):
        if isinstance(key, str) and is_whews_all_url(key):
            del cfg.enabled_sources[key]


def _disable_whews_dedicated_endpoints(cfg) -> None:
    """强制关闭 cenc 与全部 CEA 专用线；CEA/CEA-PR 仅经 /ws/all。"""
    for url in list(cfg.enabled_sources.keys()):
        if (
            is_whews_dedicated_endpoint(url)
            or is_whews_cea_split_endpoint(url)
            or is_whews_cea_endpoint(url)
        ):
            if cfg.enabled_sources.get(url):
                logger.info(f"已关闭 Whews 专用端点（改走 /ws/all）: {url}")
            cfg.enabled_sources[url] = False
    for url in all_whews_ws_urls():
        if (
            is_whews_dedicated_endpoint(url)
            or is_whews_cea_split_endpoint(url)
            or is_whews_cea_endpoint(url)
        ):
            cfg.enabled_sources[url] = False


def _migrate_pancakes_ws_url(cfg) -> None:
    """PancakesAPI 聚合路径：旧 /ws/all → /api/v1/alert/ws/all。"""
    legacy = PANCAKES_WS_ALL_URL_LEGACY
    new_url = PANCAKES_WS_ALL_URL
    if legacy == new_url:
        return
    if legacy in cfg.enabled_sources:
        on = bool(cfg.enabled_sources.pop(legacy))
        if new_url not in cfg.enabled_sources or on:
            cfg.enabled_sources[new_url] = on
        logger.info(f"已迁移 PancakesAPI WebSocket：{legacy} → {new_url}")


def _migrate_nowquake_cencint_ws_url(cfg) -> None:
    """Nowquake CENC 烈度速报：旧 V1 /websocket → V2 /v2/websocket。"""
    legacy = NOWQUAKE_CENCINT_WSS_URL_LEGACY
    new_url = NOWQUAKE_CENCINT_WSS_URL
    if legacy == new_url:
        return
    # 兼容带尾斜杠的旧键
    candidates = [legacy, legacy.rstrip("/") + "/", legacy.rstrip("/")]
    moved_on = False
    found = False
    for key in list(cfg.enabled_sources.keys()):
        low = str(key).strip().lower().rstrip("/")
        if low in {c.lower().rstrip("/") for c in candidates}:
            found = True
            on = bool(cfg.enabled_sources.pop(key))
            moved_on = moved_on or on
    if found:
        if new_url not in cfg.enabled_sources or moved_on:
            cfg.enabled_sources[new_url] = moved_on or bool(
                cfg.enabled_sources.get(new_url, False)
            )
        logger.info(f"已迁移 Nowquake CENC 烈度速报 WebSocket：{legacy} → {new_url}")


def _ensure_http_poll_interval_defaults(cfg) -> None:
    """补全已知 HTTP 源的默认轮询间隔（不覆盖用户已设值）。"""
    for url, default_sec in DEFAULT_HTTP_POLL_INTERVALS.items():
        if url not in cfg.http_poll_intervals:
            cfg.http_poll_intervals[url] = default_sec
    if "__custom_http__" not in cfg.http_poll_intervals:
        cfg.http_poll_intervals["__custom_http__"] = 1
    # 旧默认 60s：同 IP 多客户端易撞 GET 全站 1 次/秒限额，抬到 120s
    try:
        typhoon_sec = int(cfg.http_poll_intervals.get(JIAN_TYPHOON_HTTP, 0) or 0)
    except (TypeError, ValueError):
        typhoon_sec = 0
    if typhoon_sec == 60:
        cfg.http_poll_intervals[JIAN_TYPHOON_HTTP] = 120
        logger.info("台风 HTTP 轮询间隔已由旧默认 60s 调整为 120s（降低 429）")


def _ensure_capqht_source_defaults(cfg) -> None:
    """补全 CAPQHT 总开关缺项。"""
    if CAPQHT_MASTER_KEY not in cfg.enabled_sources:
        cfg.enabled_sources[CAPQHT_MASTER_KEY] = False
    if CAPQHT_WS_ALL_URL in cfg.enabled_sources:
        if cfg.enabled_sources.pop(CAPQHT_WS_ALL_URL, False):
            cfg.enabled_sources[CAPQHT_MASTER_KEY] = True


def _ensure_jian_source_defaults(cfg) -> None:
    """补全 Jian Project 总开关缺项；迁移旧逻辑键到 jian_parse_*。"""
    cfg._migrate_legacy_http_to_jian_logical_keys()
    cfg._migrate_jian_logical_keys_to_parse_flags()
    cfg._purge_obsolete_intl_http_config()
    if JIAN_MASTER_KEY not in cfg.enabled_sources:
        cfg.enabled_sources[JIAN_MASTER_KEY] = False
    if JIAN_PROJECT_ALL_URL in cfg.enabled_sources:
        if cfg.enabled_sources.pop(JIAN_PROJECT_ALL_URL, False):
            cfg.enabled_sources[JIAN_MASTER_KEY] = True
    for key in JIAN_SUB_SOURCE_KEYS:
        cfg.enabled_sources.pop(key, None)


def _migrate_jian_logical_keys_to_parse_flags(cfg) -> bool:
    """将 jian://短名 连接开关迁移为 jian_parse_* 解析开关。"""
    migrated = False
    mc = cfg.message_config
    for short, flag in JIAN_SHORT_TO_PARSE_FLAG.items():
        logical = jian_logical_key(short)
        if cfg.enabled_sources.pop(logical, False):
            if hasattr(mc, flag):
                setattr(mc, flag, True)
                migrated = True
    if cfg.enabled_sources.pop(JIAN_MASTER_KEY, False):
        cfg.enabled_sources[JIAN_MASTER_KEY] = True
        if cfg.data_provider not in DATA_PROVIDERS:
            cfg.data_provider = DATA_PROVIDER_JIAN
        migrated = True
    return migrated


def _legacy_http_to_jian_logical_map() -> Dict[str, str]:
    """旧版国际 HTTP 开关键 → Jian 逻辑键（仅迁移用）。"""
    pairs = [
        ("early-est", "early-est.rm.ingv.it"),
        ("usgs", "earthquake.usgs.gov"),
        ("hko", "weather.gov.hk"),
        ("gfz", "geofon.gfz.de"),
        ("cwa", "api.core.exptech.dev"),
        ("emsc", "seismicportal.eu"),
        ("cenc", "dizhensubao.igexin.com"),
    ]
    out: Dict[str, str] = {}
    for short, marker in pairs:
        out[marker] = jian_logical_key(short)
    return out


def _migrate_legacy_http_to_jian_logical_keys(cfg) -> None:
    """将遗留国际 HTTP 开关键迁移为 Jian 逻辑键。"""
    migrated = False
    marker_map = cfg._legacy_http_to_jian_logical_map()
    for key in list(cfg.enabled_sources.keys()):
        if not isinstance(key, str):
            continue
        low = key.lower()
        if not low.startswith(("http://", "https://")):
            continue
        logical = None
        for marker, lk in marker_map.items():
            if marker in low:
                logical = lk
                break
        if logical and cfg.enabled_sources.pop(key, False):
            cfg.enabled_sources[logical] = True
            migrated = True
    if migrated:
        logger.info("已将遗留国际 HTTP 开关键迁移为 Jian Project 解析开关")
    if normalize_data_provider(cfg.data_provider) != cfg.data_provider:
        cfg.data_provider = normalize_data_provider(cfg.data_provider)


def _purge_obsolete_intl_http_config(cfg) -> None:
    """移除不应再轮询的国际 HTTP 配置残留（保留 P2P / 台风 / 自定义）。"""
    keep_markers = (
        "api.p2pquake.net",
        "sismotide.top",  # Jian Project GET（台风等）
        "tsunami.gov",
        "kma.go.kr",
        "jma.go.jp/developer/xml/feed/eqvol",
    )
    keep_http = keep_markers[:2]
    removed = False
    for key in list(cfg.enabled_sources.keys()):
        if not isinstance(key, str):
            continue
        low = key.lower()
        if not low.startswith(("http://", "https://")):
            continue
        if any(m in low for m in keep_http):
            continue
        if any(m in low for m in keep_markers[2:]):
            del cfg.enabled_sources[key]
            removed = True
            continue
        if any(m in low for m in (
            "bmkg.go.id", "geonet.org.nz", "terraquakeapi.com", "early-est.rm.ingv.it",
            "earthquake.usgs.gov", "weather.gov.hk", "geofon.gfz.de", "moho.iag.usp.br",
            "api.core.exptech.dev", "seismicportal.eu", "eq.tmd.go.th", "franceseisme.fr",
            "mygempa.met.gov.my", "dizhensubao.igexin.com",
        )):
            del cfg.enabled_sources[key]
            removed = True
    for key in list(cfg.http_poll_intervals.keys()):
        if not isinstance(key, str):
            continue
        low = key.lower()
        if low.startswith(("http://", "https://")) and not any(
            m in low for m in keep_http
        ):
            del cfg.http_poll_intervals[key]
            removed = True
    if removed:
        logger.info("已清理遗留国际 HTTP 数据源配置项")


def _ensure_wolfx_source_defaults(cfg) -> None:
    """补全 Wolfx 全局辅助源开关键；总开关与 all_eew 连接项保持一致。"""
    if WOLFX_MASTER_KEY not in cfg.enabled_sources:
        cfg.enabled_sources[WOLFX_MASTER_KEY] = bool(
            cfg.enabled_sources.get(WOLFX_ALL_EEW_URL, False)
        )
    list_needs_all = (
        cfg.enabled_sources.get(WOLFX_CENC_EQLIST_URL, False)
        or cfg.enabled_sources.get(WOLFX_JMA_EQLIST_URL, False)
    )
    master_on = bool(cfg.enabled_sources.get(WOLFX_MASTER_KEY, False))
    if list_needs_all:
        master_on = True
        cfg.enabled_sources[WOLFX_MASTER_KEY] = True
    cfg.enabled_sources[WOLFX_ALL_EEW_URL] = master_on
    for url in (WOLFX_CWA_EEW_URL, WOLFX_CENC_EQLIST_URL, WOLFX_JMA_EQLIST_URL):
        if url not in cfg.enabled_sources:
            cfg.enabled_sources[url] = False
    # 禁止残留「单源」Wolfx 端点建连键（除 all_eew / cwa_eew 外一律剥离）
    connectable = {(u or "").strip().lower().rstrip("/") for u in WOLFX_CONNECTABLE_URLS}
    virtual = {(u or "").strip().lower().rstrip("/") for u in WOLFX_VIRTUAL_SOURCE_KEYS}
    for key in list(cfg.enabled_sources.keys()):
        if not isinstance(key, str):
            continue
        low = key.strip().lower()
        if "ws-api.wolfx.jp" not in low:
            continue
        norm = low.rstrip("/")
        if norm in connectable or norm in virtual:
            continue
        del cfg.enabled_sources[key]
        logger.info(f"已移除 Wolfx 单源端点配置（改走 all_eew）: {key}")


def _remove_legacy_jian_project_settings(cfg, config_data: Dict[str, Any]) -> bool:
    """
    清理 settings.json 中遗留的 Jian Project 配置项。
    返回值:
        True: 本次有清理动作
        False: 无需清理
    """
    changed = False
    try:
        # 1) 删除历史顶层块（若存在）
        for top_key in ("JIAN_PROJECT_CONFIG", "JIANPROJECT_CONFIG", "ALI_ALL_CONFIG"):
            if top_key in config_data:
                del config_data[top_key]
                changed = True
        if "INTEGRATION_CONFIG" in config_data:
            del config_data["INTEGRATION_CONFIG"]
            changed = True

        # 2) 删除 MESSAGE_CONFIG 中已废弃的 Jian 子源开关
        msg_cfg = config_data.get("MESSAGE_CONFIG")
        if isinstance(msg_cfg, dict):
            deprecated_msg_keys = (
                "ali_all_parse_geonet",
                "ali_all_parse_ptwc",
                "jian_parse_usgs_volcano",
                "jian_parse_ipma",
                "jian_parse_noa",
                "jian_parse_sed",
                "jian_parse_scsn",
                "jian_parse_ipgp",
                "jian_parse_infp",
                "jian_parse_isc",
                "jian_parse_knmi",
                "jian_parse_ncedc",
                "jian_parse_lmu",
                "jian_parse_koeri",
                "jian_parse_gsras",
                "jian_parse_csn",
                "jian_parse_phivolcs",
                "jian_parse_ssn",
                "jian_parse_igepn",
                "jian_parse_peru",
                # 2026-12-25 公开面 / 真正下架后再清一轮
                "jian_parse_cwa_tsunami",
                "jian_parse_jma_volcano",
                "jian_parse_usgs_tsunami",
                "jian_parse_tmd",
                "jian_parse_mmd",
                "jian_parse_bmkg",
                "jian_parse_geonet",
                "jian_parse_bcsf",
                "jian_parse_ingv",
                "jian_parse_usp",
                "jian_parse_afad",
                "jian_parse_ga",
            )
            for key in deprecated_msg_keys:
                if key in msg_cfg:
                    del msg_cfg[key]
                    changed = True

        # 3) 迁移 ENABLED_SOURCES 中遗留的 sismotide URL → 新 Jian /all
        enabled = config_data.get("ENABLED_SOURCES")
        if isinstance(enabled, dict):
            for k, v in list(enabled.items()):
                if "sismotide.top" in (k or "").lower():
                    if v:
                        enabled[JIAN_MASTER_KEY] = True
                    del enabled[k]
                    changed = True
            # 4) 清理已下架 Jian 子源逻辑键（jian://tmd 等）
            deprecated_jian_shorts = (
                "cwa-tsunami",
                "jma-volcano",
                "usgs-tsunami",
                "tmd",
                "mmd",
                "bmkg",
                "geonet",
                "bcsf",
                "ingv",
                "usp",
                "afad",
                "ga",
                "usgs-volcano",
                "neo",
            )
            for short in deprecated_jian_shorts:
                key = jian_logical_key(short)
                if key in enabled:
                    del enabled[key]
                    changed = True
    except Exception as e:
        logger.debug(f"清理遗留 Jian Project 配置失败(可忽略): {e}")
    return changed


def _migrate_tiered_sound_fields(cfg, alert_section: Dict[str, Any]) -> None:
    """有感/强震内置音已移除，旧分级字段不再迁移。"""
    return


def _migrate_alert_feedback_mode(cfg, alert_section: Dict[str, Any]) -> None:
    """预设 WAV 已移除：告警反馈固定为 TTS。"""
    cfg.alert_config.alert_feedback_mode = "tts"


def _migrate_legacy_alert_fields(cfg, config_data: Dict[str, Any]) -> None:
    """
    从旧版 GUI_CONFIG / MESSAGE_CONFIG 中迁移告警相关字段到新的 ``AlertConfig``。

    触发条件：``ALERT_CONFIG`` 节缺失（首次升级）。
    旧字段保留在原 section 中以保证降级兼容；下个版本会清理。
    """
    try:
        msg_section = config_data.get('MESSAGE_CONFIG', {}) or {}

        enable_china = bool(msg_section.get('enable_china_intensity', False))
        cfg.alert_config.enabled = enable_china

        cfg.alert_config.flash_interval_ms = int(
            msg_section.get('alert_flash_interval_ms', 400) or 400
        )
        cfg.alert_config.flash_scope = "scrolling_only"
        logger.info("已从旧版字段迁移 AlertConfig（首次升级）")
    except Exception as e:
        logger.warning(f"迁移旧版告警配置失败（使用默认值）: {e}")


