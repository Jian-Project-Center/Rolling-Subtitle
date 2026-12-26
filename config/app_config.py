#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Config 单例：加载 / 保存 / 迁移。"""
from __future__ import annotations

import json
import os
import threading
from typing import Dict, List, Any, Optional, Callable, Tuple
from pathlib import Path

from utils.logger import get_logger

from config.app_meta import *  # noqa: F403
from config.constants import *  # noqa: F403
from config.providers import *  # noqa: F403
from config.schema import (  # noqa: F401
    GUIConfig,
    MessageConfig,
    AlertConfig,
    WebSocketConfig,
    TranslationConfig,
    LogConfig,
)

logger = get_logger()

class Config:
    """配置管理类 - 单例模式，支持动态重载"""
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(Config, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        if hasattr(self, '_initialized') and self._initialized:
            return
        
        # 配置实例
        self.gui_config = GUIConfig()  # GUI 相关配置
        self.message_config = MessageConfig()
        self.alert_config = AlertConfig()
        self.ws_config = WebSocketConfig()
        self.translation_config = TranslationConfig()
        self.log_config = LogConfig()

        # 数据源配置
        # 当前选用的数据源提供者：whews / jian / capqht / eqsc（默认 Jian Project）
        self.data_provider: str = DATA_PROVIDER_JIAN
        self.whews_host_schema: int = WHEWS_HOST_SCHEMA
        self.enabled_sources: Dict[str, bool] = {}
        self.ws_urls: List[str] = []
        self.custom_data_source_url: str = ""  # 自定义数据源 URL（http/https/ws/wss），空为关闭
        self.custom_data_source_insecure_ssl: bool = False  # 自定义 HTTP 源跳过 SSL 证书校验
        self.http_poll_intervals: Dict[str, int] = dict(DEFAULT_HTTP_POLL_INTERVALS)
        
        # 配置变更回调
        self._config_callbacks: List[Callable] = []
        
        # 配置文件路径：C:\Users\账户名\AppData\Roaming\subtitl\settings.json
        # 日志文件：C:\Users\账户名\AppData\Roaming\subtitl\log.txt（或log_YYYYMMDD.txt）
        # 翻译缓存：C:\Users\账户名\AppData\Roaming\subtitl\translation_cache.json
        # 注意：日志文件和翻译缓存都在同一个文件夹（subtitl目录）中
        try:
            config_dir = Path.home() / 'AppData' / 'Roaming' / 'subtitl'
            
            # 如果目录不存在，自动创建（使用try-except避免阻塞）
            if not config_dir.exists():
                try:
                    config_dir.mkdir(parents=True, exist_ok=True)
                    logger.info(f"已创建配置目录: {config_dir}")
                except (OSError, PermissionError) as e:
                    logger.warning(f"无法创建配置目录 {config_dir}: {e}，使用默认配置")
            else:
                logger.debug(f"配置目录已存在: {config_dir}")
            
            self.config_file = config_dir / 'settings.json'
        except Exception as e:
            logger.error(f"配置目录初始化失败: {e}，使用默认配置")
            self.config_file = None
        
        # 加载配置（使用try-except避免阻塞）
        try:
            self.load_config()
        except Exception as e:
            logger.error(f"配置加载失败: {e}，使用默认配置")
            self._apply_default_config()
            self._maybe_auto_match_performance_mode(had_saved_performance_mode=False)
        
        self._initialized = True
        logger.debug("配置管理器初始化完成")
    
    def add_config_callback(self, callback: Callable):
        """添加配置变更回调"""
        self._config_callbacks.append(callback)
    
    def remove_config_callback(self, callback: Callable):
        """移除配置变更回调"""
        if callback in self._config_callbacks:
            self._config_callbacks.remove(callback)
    
    def _notify_config_changed(self):
        """通知配置变更"""
        for callback in self._config_callbacks:
            try:
                callback()
            except Exception as e:
                logger.error(f"配置变更回调执行失败: {e}")
    
    def _get_full_config_dict(self, *args, **kwargs):
        """实现见 config.persist。"""
        from config.persist import _get_full_config_dict as _impl
        return _impl(self, *args, **kwargs)
    

    def _is_websocket_url(self, url: str) -> bool:
        """判断 URL 是否为 WebSocket 协议。"""
        return isinstance(url, str) and url.startswith(("ws://", "wss://"))

    def _migrate_whews_host_primary_swap(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_whews_host_primary_swap as _impl
        return _impl(self, *args, **kwargs)

    def _sync_p2pquake_http_with_wss(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _sync_p2pquake_http_with_wss as _impl
        return _impl(self, *args, **kwargs)

    def _migrate_p2pquake_http_keys(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_p2pquake_http_keys as _impl
        return _impl(self, *args, **kwargs)


    def _ensure_eqsc_ws_defaults(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _ensure_eqsc_ws_defaults as _impl
        return _impl(self, *args, **kwargs)

    def _sync_eqsc_ws_master(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _sync_eqsc_ws_master as _impl
        return _impl(self, *args, **kwargs)

    def _allowed_logical_source_keys(self) -> set:
        """允许持久化的逻辑开关键（非 ws/http URL）。"""
        return {
            JIAN_MASTER_KEY,
            WHEWS_MASTER_KEY,
            CAPQHT_MASTER_KEY,
            WOLFX_MASTER_KEY,
            AUX_SOURCES_MASTER_KEY,
            *JIAN_SUB_SOURCE_KEYS,
            *WOLFX_VIRTUAL_SOURCE_KEYS,
        }

    def _is_persisted_source_key(self, key: str) -> bool:
        """判断 enabled_sources 键是否应写入配置文件。"""
        if not isinstance(key, str) or not key:
            return False
        if key in self._allowed_logical_source_keys() or is_jian_logical_key(key):
            return True
        allowed_ws = self._allowed_public_ws_urls()
        allowed_http = set(ALL_KNOWN_HTTP_SOURCE_KEYS)
        if self._is_websocket_url(key):
            return key in allowed_ws
        return key in allowed_http

    def _allowed_public_ws_urls(self) -> set:
        """允许持久化/连接的 WebSocket URL 集合。"""
        return {
            JIAN_PROJECT_ALL_URL,
            CAPQHT_WS_ALL_URL,
            P2PQUAKE_WSS_URL,
            NOWQUAKE_CENCINT_WSS_URL,
            WOLFX_ALL_EEW_URL,
            WOLFX_CWA_EEW_URL,
            PANCAKES_WS_ALL_URL,
            EQSC_WS_URL,
            *WOLFX_VIRTUAL_SOURCE_KEYS,
            *all_whews_ws_urls(),
        }

    def _enforce_public_ws_sources(self) -> List[str]:
        """
        公开版连接策略：仅保留 Whews / Jian / Wolfx / P2P / EQSC / Pancakes 等公开 WebSocket，
        并仅保留已知 HTTP 拉取配置项。
        Returns:
            被移除的 URL 列表
        """
        allowed_ws = self._allowed_public_ws_urls()
        allowed_http = set(ALL_KNOWN_HTTP_SOURCE_KEYS)
        allowed_logical = self._allowed_logical_source_keys()
        removed: List[str] = []
        for url in list(self.enabled_sources.keys()):
            if url in allowed_logical or is_jian_logical_key(url):
                continue
            if self._is_websocket_url(url):
                # Whews URL 常带 ?token=，与无 query 的白名单做路径级匹配
                if url in allowed_ws:
                    continue
                if is_whews_all_url(url) or is_whews_cea_all_endpoint(url):
                    continue
                if is_whews_url(url) and (
                    is_whews_dedicated_endpoint(url) or is_whews_cea_split_endpoint(url)
                ):
                    # 废弃/拆分线：删除键
                    removed.append(url)
                    del self.enabled_sources[url]
                    continue
                if is_whews_url(url):
                    continue
                removed.append(url)
                del self.enabled_sources[url]
                continue
            if url not in allowed_http:
                removed.append(url)
                del self.enabled_sources[url]
        return removed

    def _get_persisted_enabled_sources(self) -> Dict[str, bool]:
        """供保存到配置文件的 enabled_sources。"""
        return {
            k: v
            for k, v in self.enabled_sources.items()
            if self._is_persisted_source_key(k)
        }

    def _ensure_whews_source_defaults(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _ensure_whews_source_defaults as _impl
        return _impl(self, *args, **kwargs)

    def _migrate_whews_url_keys_to_master(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_whews_url_keys_to_master as _impl
        return _impl(self, *args, **kwargs)

    def _disable_whews_dedicated_endpoints(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _disable_whews_dedicated_endpoints as _impl
        return _impl(self, *args, **kwargs)

    def get_whews_host(self) -> str:
        """返回当前应连接的 Whews 主机（含自动切换后的活动主机）。"""
        mode = normalize_whews_endpoint_mode(
            getattr(self.ws_config, "whews_endpoint_mode", WHEWS_ENDPOINT_MODE_AUTO)
        )
        return whews_active_host(mode)

    def get_whews_endpoint_urls(self, host: Any = None) -> Dict[str, str]:
        """Whews 端点：配置键固定主服务器；运行时再按模式改写。"""
        h = normalize_whews_host(host) if host is not None else WHEWS_HOST_PRIMARY
        token = (getattr(self.ws_config, "whews_token", "") or "").strip()
        return {"all": whews_ws_url("all", h, token=token)}

    def get_active_data_provider(self) -> str:
        """返回当前规范化后的数据源提供者。"""
        return normalize_data_provider(getattr(self, "data_provider", DATA_PROVIDER_JIAN))

    def _sync_main_provider_master_flags(self) -> None:
        """按 DATA_PROVIDER 对齐主源 master 开关，避免非活动源残留 True。"""
        provider = self.get_active_data_provider()
        self.enabled_sources[JIAN_MASTER_KEY] = False
        self.enabled_sources[WHEWS_MASTER_KEY] = False
        self.enabled_sources[CAPQHT_MASTER_KEY] = False
        self.enabled_sources[EQSC_WS_URL] = False
        for u in list(self.enabled_sources.keys()):
            if isinstance(u, str) and is_whews_all_url(u):
                self.enabled_sources[u] = False
        if provider == DATA_PROVIDER_WHEWS:
            self.enabled_sources[WHEWS_MASTER_KEY] = True
            return
        if provider == DATA_PROVIDER_CAPQHT:
            self.enabled_sources[CAPQHT_MASTER_KEY] = True
            return
        if provider == DATA_PROVIDER_EQSC:
            self.enabled_sources[EQSC_WS_URL] = True
            return
        self.enabled_sources[JIAN_MASTER_KEY] = True

    def is_url_active_for_provider(self, url: str, provider: Optional[str] = None) -> bool:
        """判断 URL 是否属于当前（或指定）数据源提供者。P2PQuake / Nowquake / 台风 HTTP 始终可用。"""
        provider = normalize_data_provider(provider if provider is not None else self.get_active_data_provider())
        u = (url or "").strip()
        if not u:
            return False
        low = u.lower()
        # 辅助数据源（Wolfx / P2PQuake / PancakesAPI）：总开关关闭时不可用
        if u == P2PQUAKE_WSS_URL or "api.p2pquake.net" in low:
            return aux_sources_enabled(self.enabled_sources)
        if (
            "wolfx.jp" in low
            or u in WOLFX_VIRTUAL_SOURCE_KEYS
            or u == WOLFX_MASTER_KEY
        ):
            return aux_sources_enabled(self.enabled_sources)
        if (
            u == PANCAKES_WS_ALL_URL
            or u == PANCAKES_WS_ALL_URL_LEGACY
            or "api.aloys23.link" in low
        ):
            return aux_sources_enabled(self.enabled_sources)
        # 自定义数据源：与主提供者无关，始终可用
        if is_custom_data_source_url(u, self):
            return True
        # CENC 烈度速报（Nowquake）：任意提供者下均可连接（不计入辅助源）
        if u == NOWQUAKE_CENCINT_WSS_URL or "nowquake.cn" in low:
            return True
        # 台风 HTTP：任意提供者下均可轮询（全局，与主提供者/辅助源解耦）
        if (
            u == JIAN_TYPHOON_HTTP
            or JIAN_TYPHOON_HTTP in u
            or "typhoon.php" in low
        ):
            return True
        if provider == DATA_PROVIDER_WHEWS:
            return u == WHEWS_MASTER_KEY or is_whews_all_url(u)
        if provider == DATA_PROVIDER_JIAN:
            return u == JIAN_MASTER_KEY or u == JIAN_PROJECT_ALL_URL or is_jian_project_url(u)
        if provider == DATA_PROVIDER_CAPQHT:
            return u == CAPQHT_MASTER_KEY or u == CAPQHT_WS_ALL_URL or is_capqht_url(u)
        if provider == DATA_PROVIDER_EQSC:
            return u == EQSC_WS_URL or is_eqsc_url(u)
        if is_whews_url(u) or is_jian_project_url(u) or is_capqht_url(u) or is_eqsc_url(u):
            return False
        return False

    def get_http_poll_interval(self, url: str) -> int:
        """获取指定 HTTP 数据源的轮询间隔（秒），最低 1 秒。"""
        if self.custom_data_source_url and url == self.custom_data_source_url:
            custom_key = "__custom_http__"
            if custom_key in self.http_poll_intervals:
                return max(1, int(self.http_poll_intervals[custom_key]))
            return 1
        lookup_url = url
        try:
            val = self.http_poll_intervals.get(
                lookup_url, DEFAULT_HTTP_POLL_INTERVALS.get(lookup_url, 2)
            )
            return max(1, int(val))
        except (TypeError, ValueError):
            return max(1, DEFAULT_HTTP_POLL_INTERVALS.get(lookup_url, 2))


    def _migrate_pancakes_ws_url(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_pancakes_ws_url as _impl
        return _impl(self, *args, **kwargs)

    def _migrate_nowquake_cencint_ws_url(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_nowquake_cencint_ws_url as _impl
        return _impl(self, *args, **kwargs)

    def _ensure_http_poll_interval_defaults(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _ensure_http_poll_interval_defaults as _impl
        return _impl(self, *args, **kwargs)


    def _ensure_capqht_source_defaults(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _ensure_capqht_source_defaults as _impl
        return _impl(self, *args, **kwargs)

    def _ensure_jian_source_defaults(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _ensure_jian_source_defaults as _impl
        return _impl(self, *args, **kwargs)

    def _migrate_jian_logical_keys_to_parse_flags(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_jian_logical_keys_to_parse_flags as _impl
        return _impl(self, *args, **kwargs)

    @staticmethod
    def _legacy_http_to_jian_logical_map(*args, **kwargs):
        from config.migrate import _legacy_http_to_jian_logical_map as _impl
        return _impl(*args, **kwargs)

    def _migrate_legacy_http_to_jian_logical_keys(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_legacy_http_to_jian_logical_keys as _impl
        return _impl(self, *args, **kwargs)

    def _purge_obsolete_intl_http_config(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _purge_obsolete_intl_http_config as _impl
        return _impl(self, *args, **kwargs)

    def _ensure_wolfx_source_defaults(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _ensure_wolfx_source_defaults as _impl
        return _impl(self, *args, **kwargs)


    def _merge_config_file(self, *args, **kwargs):
        """实现见 config.persist。"""
        from config.persist import _merge_config_file as _impl
        return _impl(self, *args, **kwargs)
    
    def _has_missing_keys(self, *args, **kwargs):
        """实现见 config.persist。"""
        from config.persist import _has_missing_keys as _impl
        return _impl(self, *args, **kwargs)

    def _remove_legacy_jian_project_settings(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _remove_legacy_jian_project_settings as _impl
        return _impl(self, *args, **kwargs)
    
    def _write_config_dict(self, *args, **kwargs):
        """实现见 config.persist。"""
        from config.persist import _write_config_dict as _impl
        return _impl(self, *args, **kwargs)
    
    def load_config(self, *args, **kwargs):
        """实现见 config.persist。"""
        from config.persist import load_config as _impl
        return _impl(self, *args, **kwargs)
    
    def save_config(self, *args, **kwargs):
        """实现见 config.persist。"""
        from config.persist import save_config as _impl
        return _impl(self, *args, **kwargs)
    
    def _migrate_tiered_sound_fields(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_tiered_sound_fields as _impl
        return _impl(self, *args, **kwargs)

    def _migrate_alert_feedback_mode(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_alert_feedback_mode as _impl
        return _impl(self, *args, **kwargs)

    def _migrate_legacy_alert_fields(self, *args, **kwargs):
        """实现见 config.migrate。"""
        from config.migrate import _migrate_legacy_alert_fields as _impl
        return _impl(self, *args, **kwargs)

    def _apply_default_config(self, *args, **kwargs):
        """实现见 config.persist。"""
        from config.persist import _apply_default_config as _impl
        return _impl(self, *args, **kwargs)
    
    def _build_ws_urls_ordered(self) -> List[str]:
        """按主提供者构建 ws_urls；Wolfx / P2P / Nowquake 为全局辅助源。"""
        self._migrate_pancakes_ws_url()
        self._migrate_nowquake_cencint_ws_url()
        self._enforce_public_ws_sources()
        self._disable_whews_dedicated_endpoints()
        self._migrate_whews_url_keys_to_master()
        provider = self.get_active_data_provider()
        ws_urls: List[str] = []
        if provider == DATA_PROVIDER_WHEWS:
            if is_whews_all_enabled(self.enabled_sources):
                all_url = self.get_whews_endpoint_urls().get("all")
                if all_url:
                    ws_urls.append(all_url)
        elif provider == DATA_PROVIDER_JIAN:
            if any_jian_source_enabled(self):
                ws_urls.append(JIAN_PROJECT_ALL_URL)
        elif provider == DATA_PROVIDER_CAPQHT:
            if any_capqht_source_enabled(self):
                ws_urls.append(CAPQHT_WS_ALL_URL)
        elif provider == DATA_PROVIDER_EQSC:
            if any_eqsc_source_enabled(self):
                ws_urls.append(EQSC_WS_URL)
        # Wolfx / P2PQuake / PancakesAPI（辅助源；受 aux://master 门控）
        if aux_sources_enabled(self.enabled_sources):
            if wolfx_master_enabled(self.enabled_sources):
                if WOLFX_ALL_EEW_URL not in ws_urls:
                    ws_urls.append(WOLFX_ALL_EEW_URL)
            # CWA 单独建连；列表虚拟键与其它单源端点绝不当独立连接
            if self.enabled_sources.get(WOLFX_CWA_EEW_URL, False):
                if WOLFX_CWA_EEW_URL not in ws_urls:
                    ws_urls.append(WOLFX_CWA_EEW_URL)
            if self.enabled_sources.get(P2PQUAKE_WSS_URL, False):
                if P2PQUAKE_WSS_URL not in ws_urls:
                    ws_urls.append(P2PQUAKE_WSS_URL)
            if self.enabled_sources.get(PANCAKES_WS_ALL_URL, False):
                if PANCAKES_WS_ALL_URL not in ws_urls:
                    ws_urls.append(PANCAKES_WS_ALL_URL)
        # Nowquake（独立全局源，不受辅助总开关影响）
        if self.enabled_sources.get(NOWQUAKE_CENCINT_WSS_URL, False):
            if NOWQUAKE_CENCINT_WSS_URL not in ws_urls:
                ws_urls.append(NOWQUAKE_CENCINT_WSS_URL)
        filtered: List[str] = []
        for u in ws_urls:
            if is_whews_dedicated_endpoint(u):
                continue
            if not self.is_url_active_for_provider(u, provider):
                continue
            filtered.append(u)
        return filtered

    def update_enabled_sources(self, sources: Dict[str, bool]):
        """更新启用的数据源"""
        self.enabled_sources.update(sources)
        removed_ws = self._enforce_public_ws_sources()
        if removed_ws:
            logger.info(f"更新数据源时已清理非公开 WebSocket 数据源: {removed_ws}")
        self.ws_urls = self._build_ws_urls_ordered()
        logger.info(f"更新数据源配置，当前启用 {len(self.ws_urls)} 个WebSocket数据源: {self.ws_urls}")
        self._notify_config_changed()

    def _maybe_auto_match_performance_mode(self, had_saved_performance_mode: bool) -> None:
        """首次初始化时应用默认高性能预设；已有用户选择或自定义时不覆盖。"""
        if had_saved_performance_mode:
            from utils.performance_presets import normalize_performance_mode

            self.gui_config.performance_mode = normalize_performance_mode(
                getattr(self.gui_config, "performance_mode", "high")
            )
            return
        from utils.performance_presets import (
            apply_performance_preset,
            PERFORMANCE_MODE_HIGH,
            PERFORMANCE_MODE_LABELS,
        )

        mode = PERFORMANCE_MODE_HIGH
        apply_performance_preset(self, mode)
        label = PERFORMANCE_MODE_LABELS.get(mode, mode)
        logger.info("已应用默认性能模式: %s（目标帧率 60fps）", label)

    def apply_performance_preset(self, mode: str) -> Dict[str, Any]:
        """应用低/中/高/极致性能预设，返回变更信息（均已支持热重载）。"""
        from utils.performance_presets import apply_performance_preset

        result = apply_performance_preset(self, mode)
        self._notify_config_changed()
        logger.info(
            "已应用性能模式 %s（render_changed=%s, sources_changed=%s）",
            mode,
            result.get("render_backend_changed"),
            result.get("sources_changed"),
        )
        return result
    

    def get_source_name(self, url: str) -> str:
        """获取数据源名称。"""
        if self.custom_data_source_url and url == self.custom_data_source_url:
            return "custom"
        normalized_url = (url or "").rstrip("/")
        http_url_to_name = {
            JIAN_TYPHOON_HTTP: "jian_typhoon",
            P2PQUAKE_HISTORY_AGGREGATE_URL: "p2pquake",
            "https://api.p2pquake.net/v2/history?codes=551&limit=3": "p2pquake",
            "https://api.p2pquake.net/v2/jma/tsunami?limit=1": "p2pquake_tsunami",
            EQSC_WS_URL: "eqsc",
        }
        if normalized_url in http_url_to_name:
            return http_url_to_name[normalized_url]
        if is_jian_logical_key(normalized_url):
            internal = JIAN_LOGICAL_TO_INTERNAL.get(normalized_url)
            if internal:
                return internal
        if normalized_url == JIAN_MASTER_KEY:
            return "jian"
        if normalized_url == CAPQHT_MASTER_KEY or is_capqht_all_url(normalized_url):
            return "capqht"
        if is_capqht_url(normalized_url) and normalized_url.startswith(("wss://", "ws://")):
            return "capqht"
        # Jian Project /all（主站 api.sismotide.top 或备站 api.jianproject.cloud）
        if is_jian_project_url(normalized_url) and normalized_url.startswith(("wss://", "ws://")):
            return "jian"
        if normalized_url == WOLFX_MASTER_KEY:
            return "wolfx"
        # 无界科技（主站或备用）
        if is_whews_url(normalized_url) and normalized_url.startswith(("wss://", "ws://")):
            path = normalized_url.rstrip("/").split("?")[0].split("/")[-1] or "all"
            whews_path_to_name = {
                "all": "whews",
                "cea_all": "whews_cea",
                "cenc": "cenc",
            }
            return whews_path_to_name.get(path, "whews")
        url_to_name = {
            WOLFX_MASTER_KEY: "wolfx",
            WOLFX_ALL_EEW_URL: "wolfx_all_eew",
            WOLFX_CWA_EEW_URL: "wolfx_cwa_eew",
            WOLFX_CENC_EQLIST_URL: "wolfx_cenc",
            WOLFX_JMA_EQLIST_URL: "wolfx_jma_eqlist",
            NOWQUAKE_CENCINT_WSS_URL: "cenc-ir",
            "wss://api.p2pquake.net/v2/ws": "p2pquake_ws",
            PANCAKES_WS_ALL_URL: "PancakesAPI",
        }
        return url_to_name.get(normalized_url, url)
    
    def get_organization_name(self, source_name: str) -> str:
        """获取机构名称"""
        organization_name_mapping = {
            "custom": "自定义数据源",
            "whews": "Whews",
            "whews_cea": "中国地震预警网",
            "weatheralarm": "气象预警",
            "cenc": "中国地震台网中心自动测定/正式测定",
            "cenc-ir": "中国地震台网中心地震烈度速报",
            "capqht": "CAPQHT",
            "icl": "成都高新减灾研究所",
            "sasmex_warning": "墨西哥 SASMEX 预警",
            "sasmex_city": "墨西哥 SASMEX 城市烈度",
            "sasmex_report": "墨西哥 SASMEX 速报",
            "gdacs_tsunami": "全球灾害警报协调系统海啸预警",
            "bmkg_intensity": "印尼 BMKG 烈度速报",
            "geonet_dyfi": "新西兰 GeoNet DYFI",
            "geonet_intensity": "新西兰 GeoNet 烈度",
            "cenais": "古巴国家地震研究中心",
            "jma_lpgm": "日本气象厅长周期地震动",
            "palert_eq": "P-Alert",
            "cea": "中国地震预警网",
            "cea-pr": "中国地震预警网-省级预警",
            "ningxia": "宁夏地震局",
            "guangxi": "广西地震局",
            "shanxi": "山西地震局",
            "beijing": "北京地震局",
            "yunnan": "云南地震局",
            "fujian": "福建地震局",
            "sichuan": "四川地震局",
            "shaanxi": "陕西地震局",
            "hubei": "湖北地震局",
            "mmd": "马来西亚气象局",
            "tsunami": "自然资源部海啸预警中心",
            "海啸信息": "自然资源部海啸预警中心",
            "cwa": "台湾中央气象署",
            "cwa-eew": "台湾中央气象署地震预警",
            "jma": "日本气象厅地震预警",
            "jma_eq": "日本气象厅地震情报",
            "p2pquake": "日本气象厅地震情报",
            "p2pquake_tsunami": "日本气象厅海啸预报",
            "pancakes": "PancakesAPI",
            "PancakesAPI": "PancakesAPI",
            "pancakes_gq": "GlobalQuake地震预警",
            "hko": "香港天文台",
            "jian_typhoon": "实时台风",
            "typhoon": "实时台风",
            "usgs": "美国地质调查局",
            "sa": "美国ShakeAlert地震预警",
            "emsc": "欧洲地中海地震中心",
            "bcsf": "法国中央地震研究所",
            "gfz": "德国地学研究中心",
            "usp": "巴西圣保罗大学",
            "kma": "韩国气象厅",
            "kma-eew": "韩国气象厅地震预警",
            "cenc_int": "中国地震台网中心地震烈度速报",
            "cmt_gfz": "GFZ 矩心矩张量解",
            "funvisis": "委内瑞拉地震研究中心",
            "cheji": "自然资源部自然灾害风险预警中心",
            "nea": "新加坡国家环境局",
            "p2pquake_ws": "日本气象厅地震/海啸 (P2PQuake WSS)",
            "wolfx_jma_eew": "日本气象厅地震预警",
            "wolfx_sc_eew": "四川省地震局",
            "wolfx_fj_eew": "福建省地震局",
            "wolfx_cenc_eew": "中国地震台网",
            "wolfx_cq_eew": "重庆市地震局",
            "wolfx_cwa_eew": "台湾中央气象署",
            "wolfx_cenc": "中国地震台网中心自动测定/正式测定",
            "wolfx_jma_eqlist": "日本气象厅地震情报",
            "wolfx_jma_tsunami": "日本气象厅海啸预警",
            "wolfx_jma_special_eq": "日本气象厅特别地震信息",
            "bmkg": "印尼气象气候和地球物理局",
            "geonet": "新西兰 GeoNet",
            "ingv": "意大利国家地球物理与火山学研究所",
            "tmd": "泰国地震局",
            "early_est": "Early-est",
            "jma_volcano": "日本气象厅火山情报",
            "usgs_volcano": "美国地质调查局火山警戒",
            "usgs_tsunami": "美国国家海啸预警中心 (NTWC)",
            "eqsc": "EQSC",
            "eqsc_jma_eew": "日本气象厅地震预警",
            "eqsc_cea": "中国地震预警网",
            "eqsc_cea_pr": "中国地震预警网-省级预警",
            "eqsc_cwa_eew": "台湾中央气象署地震预警",
            "eqsc_jma_report": "日本气象厅地震情报",
            "eqsc_jma_tsunami": "日本气象厅海啸预警",
            "eqsc_cenc": "中国地震台网中心自动测定/正式测定",
            "eqsc_cenc_ir": "中国地震台网中心地震烈度速报",
            "eqsc_cwa": "台湾中央气象署",
            "eqsc_hko": "香港天文台",
            "eqsc_usgs": "美国地质调查局",
            "eqsc_emsc": "欧洲地中海地震中心",
            "eqsc_typhoon": "中央气象台台风",
            "eqsc_volcano": "日本气象厅火山情报",
            "ptwc": "太平洋海啸预警中心 (PTWC)",
            "ntwc": "美国国家海啸预警中心 (NTWC)",
            "incois": "印度海啸早期预警中心 (INCOIS)",
            "cwa_tsunami": "台湾气象署海啸信息",
            "jma_tsunami": "日本气象厅海啸预警",
            "cmt_usgs": "USGS 矩心矩张量解",
            "cmt_emsc": "EMSC 矩心矩张量解",
            "cmt_cenc": "中国地震台网中心矩心矩张量解",
            "cmt_ingv": "INGV 矩心矩张量解",
            "phivolcs": "菲律宾火山与地震研究所",
            "ga": "澳大利亚地质局",
            "gsras": "俄罗斯地球物理局",
            "ipma": "葡萄牙气象局",
            "afad": "土耳其灾害和应急管理总局",
            "noa": "希腊国家天文台",
            "ipgp": "巴黎地球物理研究所",
            "infp": "罗马尼亚国家地球物理研究所",
            "isc": "国际地震中心",
            "knmi": "荷兰皇家气象研究所",
            "ncedc": "北加州地震数据中心",
            "lmu": "慕尼黑大学地震服务",
            "koeri": "土耳其坎迪利天文台",
            "csn": "智利国家地震中心",
            "igepn": "厄瓜多尔地球物理研究所",
            "peru": "秘鲁地球物理研究所",
            "nepal": "尼泊尔地震局",
        }
        
        return organization_name_mapping.get(source_name, source_name)
