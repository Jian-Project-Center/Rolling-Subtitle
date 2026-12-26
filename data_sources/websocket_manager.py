#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WebSocket连接管理器
负责管理所有WebSocket数据源的连接、消息接收和发送
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import websockets
from typing import Dict, Callable, Optional, Any, Tuple, List
from collections import defaultdict
from queue import Queue, Empty
import requests

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config  # 读取全局配置与开关
from config import USER_AGENT
from config import (
    WHEWS_WS_URLS,
    WHEWS_HOSTS,
    is_whews_url,
    is_whews_dedicated_endpoint,
    is_whews_cea_endpoint,
    is_whews_cea_split_endpoint,
    whews_cea_app_configured,
    whews_ws_url,
    rewrite_whews_api_url,
    whews_active_host,
    note_whews_connect_result,
    set_whews_endpoint_mode,
    normalize_whews_endpoint_mode,
    is_jian_project_url,
    JIAN_PROJECT_ALL_URL,
    CAPQHT_WS_ALL_URL,
    CAPQHT_HTTP_ALL_URL,
    CAPQHT_MASTER_KEY,
    is_capqht_url,
    is_capqht_all_url,
    any_capqht_source_enabled,
    JIAN_API_HOST_PRIMARY,
    JIAN_API_HOST_BACKUP,
    rewrite_jian_api_url,
    jian_active_host,
    note_jian_connect_result,
    set_jian_endpoint_mode,
    normalize_jian_endpoint_mode,
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
    WOLFX_CENC_EQLIST_URL,
    WOLFX_JMA_EQLIST_URL,
    NOWQUAKE_CENCINT_WSS_URL,
    EQSC_WS_URL,
    PANCAKES_WS_ALL_URL,
    is_custom_data_source_url,
    is_ws_url_enabled,
)
from utils.logger import get_logger

logger = get_logger()

from data_sources.ws_constants import (  # noqa: F401
    P2PQUAKE_HISTORY_URL,
    P2PQUAKE_WSS_URL,
    HEARTBEAT_TIMEOUT_SECONDS,
    WOLFX_ALL_EEW_QUERY_COMMANDS,
    WOLFX_CWA_EEW_QUERY_COMMANDS,
    WOLFX_QUERY_STAGGER_INTERVAL_SEC,
    WOLFX_QUERY_RESPONSE_DEADLINE_SEC,
    WOLFX_QUERY_RECV_CHUNK_SEC,
    WOLFX_EEW_JSON_TYPES,
    WOLFX_LIST_JSON_TYPES,
    WOLFX_DIRECT_SOURCE_TYPES,
    WOLFX_CWA_WAIT_ALL_EEW_BOOTSTRAP_SEC,
    RELOAD_STOP_TIMEOUT_SEC,
    WOLFX_URLS,
)
from data_sources.ws_helpers import (  # noqa: F401
    _parsed_warning_still_valid,
    _invalid_status_http_code,
    _reconnect_wait_seconds,
    _dispatch_parsed_message,
    _apply_bulk_dispatch_limit,
    _emit_bulk_parse_status,
)





class WebSocketManager:
    """WebSocket连接管理器"""
    
    def __init__(self, message_callback: Callable[[str, Dict], None]):
        """
        初始化WebSocket管理器
        
        Args:
            message_callback: 消息回调函数，接收(source_name, parsed_data)
        """
        self.message_callback = message_callback
        self.connections: Dict[str, Any] = {}  # 存储活跃的WebSocket连接 {url: websocket}
        self.connection_states: Dict[str, str] = {}  # url -> connected/connecting/disconnected/unconnected
        self.reconnect_attempts = defaultdict(int)
        self.enabled_sources: Dict[str, bool] = {}  # 数据源启用状态
        self._send_queues: Dict[str, Queue] = {}  # 每个URL的消息发送队列
        self._connection_tasks: Dict[str, asyncio.Task] = {}  # 连接任务字典
        self._health_status: Dict[str, Dict[str, Any]] = {}  # 心跳/健康状态快照
        self._wolfx_all_eew_bootstrap_done: Optional[asyncio.Event] = None  # Wolfx 启动放行事件
        self._keepalive_task: Optional[asyncio.Task] = None  # 保持事件循环，供热启停连接
        self._reload_lock: Optional[asyncio.Lock] = None  # 串行化热重载，避免并发停启打架
        self._running = True  # 全局运行标志
        self._connect_error_log: Dict[str, tuple] = {}  # 连接错误降噪记录
        # EQSC 鉴权结果：url -> ("none"|"pending"|"ok"|"failed", message)
        self._eqsc_auth_status: Dict[str, Tuple[str, str]] = {}
        # EQSC 鉴权失败冷却：url -> {"until": ts, "fp": cred_fingerprint, "msg": str}
        self._eqsc_auth_block: Dict[str, Dict[str, Any]] = {}
        # 上次热重载所见的 EQSC 凭证指纹（变更时强制重连）
        self._eqsc_cred_fingerprint: Optional[Tuple[str, str, float]] = None
        # 最近一次 authenticate 使用的 scopes；鉴权成功后 request_data 补拉
        self._eqsc_auth_scopes: Dict[str, List[str]] = {}
        self._eqsc_bootstrap_tasks: Dict[str, asyncio.Task] = {}
        self._eqsc_last_request_type: str = ""
        self._eqsc_unsupported_types: set = set()
        # Whews CEA App 鉴权：url -> 状态；accessToken；续票任务
        self._whews_cea_auth_status: Dict[str, Tuple[str, str]] = {}
        self._whews_cea_access_token: Dict[str, str] = {}
        self._whews_cea_refresh_tasks: Dict[str, asyncio.Task] = {}
        self._whews_cea_awaiting_auth: Dict[str, bool] = {}
        config = Config()
        self.max_reconnect_attempts = config.ws_config.max_reconnect_attempts  # 最大重连次数
        self.reconnect_interval = config.ws_config.reconnect_interval  # 基础重连间隔
        self.ping_interval = config.ws_config.ping_interval  # WebSocket ping 周期
        self.ping_timeout = config.ws_config.ping_timeout  # ping 超时阈值
        self.close_timeout = config.ws_config.close_timeout  # 关闭等待超时
        self.open_timeout = config.ws_config.connection_timeout  # 握手连接超时

    def _get_source_kind(self, url: str) -> str:
        """按 URL 识别数据源类型（用于心跳策略）"""
        normalized = (url or "").strip().lower().rstrip("/")
        if is_whews_url(url or ""):
            return "whews"
        if is_jian_project_url(url or "") or "sismotide.top" in normalized:
            return "jian"
        if is_capqht_url(url or "") or "capquake.top" in normalized:
            return "capqht"
        if "wolfx.jp" in normalized:
            return "wolfx"
        if normalized == NOWQUAKE_CENCINT_WSS_URL.strip().lower().rstrip("/") or "nowquake.cn" in normalized:
            return "nowquake"
        if normalized == P2PQUAKE_WSS_URL or "p2pquake" in normalized:
            return "p2pquake"
        if "equake.top" in normalized:
            return "eqsc"
        if normalized == PANCAKES_WS_ALL_URL or "api.aloys23.link" in normalized:
            return "pancakes"
        return "other"

    def _ensure_health_entry(self, url: str, source_name: str = "") -> Dict[str, Any]:
        """获取或初始化指定 URL 的健康状态条目（心跳、超时计数等）。"""
        entry = self._health_status.get(url)
        if entry is None:
            kind = self._get_source_kind(url)
            timeout_seconds = HEARTBEAT_TIMEOUT_SECONDS.get(kind, 0)
            entry = {
                "source_name": source_name,
                "source_kind": kind,
                "timeout_seconds": timeout_seconds,
                "last_message_ts": 0.0,
                "last_heartbeat_ts": 0.0,
                "last_ping_ts": 0.0,
                "last_pong_ts": 0.0,
                "last_auto_ping_ts": 0.0,
                "timeout_count": 0,
                "auto_ping_count": 0,
                "heartbeat_state": "unknown",
            }
            self._health_status[url] = entry
        elif source_name and not entry.get("source_name"):
            entry["source_name"] = source_name
        return entry

    def _mark_message_received(self, url: str, source_name: str):
        """记录收到任意业务或控制消息的时间戳。"""
        entry = self._ensure_health_entry(url, source_name)
        entry["last_message_ts"] = time.time()

    def _mark_heartbeat_received(self, url: str, source_name: str):
        """记录心跳到达时间并将心跳状态置为正常。"""
        now = time.time()
        entry = self._ensure_health_entry(url, source_name)
        entry["last_heartbeat_ts"] = now
        entry["last_message_ts"] = now
        entry["heartbeat_state"] = "ok"

    def _mark_ping_received(self, url: str, source_name: str):
        """记录收到 ping 控制帧的时间戳。"""
        entry = self._ensure_health_entry(url, source_name)
        entry["last_ping_ts"] = time.time()

    def _mark_pong_received(self, url: str, source_name: str):
        """记录收到 pong 响应并将心跳状态置为正常。"""
        now = time.time()
        entry = self._ensure_health_entry(url, source_name)
        entry["last_pong_ts"] = now
        entry["last_message_ts"] = now
        entry["heartbeat_state"] = "ok"

    async def _check_heartbeat_timeout(self, websocket: Any, url: str, source_name: str):
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import check_heartbeat_timeout as _impl
        return await _impl(self, websocket, url, source_name)
    def get_adapter(self, url: str) -> Optional[Any]:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import get_adapter as _impl
        return _impl(self, url)
    def _get_source_name_from_data(self, parsed_data: Dict, default_source: str) -> str:
        """实现见 data_sources.ws_dispatch。"""
        from data_sources.ws_dispatch import get_source_name_from_data as _impl
        return _impl(self, parsed_data, default_source)
    async def _process_message(
        self,
        message: str,
        adapter: Any,
        source_name: str,
        url: str,
        websocket: Any = None,
    ):
        """实现见 data_sources.ws_dispatch。"""
        from data_sources.ws_dispatch import process_message as _impl
        return await _impl(self, message, adapter, source_name, url, websocket)
    async def _send_pending_messages(self, websocket: Any, url: str, source_name: str):
        """
        发送队列中的待发送消息
        
        Args:
            websocket: WebSocket连接对象
            url: WebSocket URL
            source_name: 数据源名称
        """
        try:
            send_queue = self._send_queues.get(url)
            if send_queue:
                while True:
                    try:
                        message_to_send = send_queue.get_nowait()
                        await websocket.send(message_to_send)
                        logger.info(f"[{source_name}] 已发送消息: {message_to_send[:100]}...")
                    except Empty:
                        break
                    except Exception as e:
                        logger.error(f"[{source_name}] 发送消息失败: {e}")
        except (KeyError, AttributeError):
            pass
        except Exception as e:
            logger.debug(f"[{source_name}] 检查发送队列失败: {e}")

    @staticmethod
    def _normalize_recv_text(message: Any) -> str:
        """将 WebSocket 帧统一转为 UTF-8 字符串（禁止 str(bytes) 产生 b'...'）。"""
        if isinstance(message, memoryview):
            message = message.tobytes()
        if isinstance(message, bytearray):
            message = bytes(message)
        if isinstance(message, bytes):
            try:
                return message.decode("utf-8")
            except UnicodeDecodeError:
                return message.decode("utf-8", errors="replace")
        if isinstance(message, str):
            return message
        return str(message)

    @staticmethod
    def _sanitize_json_text(message: Any) -> str:
        """清理非法控制字符与 Whews 偶发的整数前导零（如 updates:016）。"""
        text = WebSocketManager._normalize_recv_text(message)
        cleaned = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]+", "", text)
        # JSON 禁止 016 这类八进制写法；上游火山等帧偶发，导致整段首连数组失败
        cleaned = re.sub(r'("(?:updates|Updates)"\s*:\s*)0+(\d+)\b', r"\1\2", cleaned)
        return cleaned

    @staticmethod
    def _wolfx_normalize_recv_text(message: Any) -> str:
        """兼容旧名：统一转为 UTF-8 字符串。"""
        return WebSocketManager._normalize_recv_text(message)

    def _wolfx_message_is_query_response_frame(self, message: str, adapter: Any) -> bool:
        """实现见 data_sources.ws_dispatch。"""
        from data_sources.ws_dispatch import wolfx_message_is_query_response_frame as _impl
        return _impl(self, message, adapter)
    @staticmethod
    def _wolfx_all_eew_query_commands(enabled_sources: Optional[Dict[str, Any]] = None) -> tuple[str, ...]:
        """all_eew 建连后查询指令：固定 EEW + 已勾选的列表/海啸/特殊情报。"""
        cmds = list(WOLFX_ALL_EEW_QUERY_COMMANDS)
        # 列表源是虚拟开关（不单独建连），必须以 Config.enabled_sources 为准；
        # manager.enabled_sources 通常只有真实 wss URL，读不到 eqlist 勾选。
        try:
            cfg_es = Config().enabled_sources
        except Exception:
            cfg_es = {}
        mgr_es = enabled_sources if isinstance(enabled_sources, dict) else {}
        if cfg_es.get(WOLFX_CENC_EQLIST_URL, False) or mgr_es.get(WOLFX_CENC_EQLIST_URL, False):
            cmds.append("query_cenceqlist")
        if cfg_es.get(WOLFX_JMA_EQLIST_URL, False) or mgr_es.get(WOLFX_JMA_EQLIST_URL, False):
            cmds.append("query_jmaeqlist")
        try:
            mc = Config().message_config
            if bool(getattr(mc, "ali_all_parse_jma_tsunami", True)):
                cmds.append("query_jmatsunami")
            if bool(getattr(mc, "ali_all_parse_jma_special_eq", True)):
                cmds.append("query_jmaspecialeq")
        except Exception:
            pass
        return tuple(cmds)

    async def _wolfx_run_staggered_queries(
        self,
        websocket: Any,
        url: str,
        source_name: str,
        adapter: Any,
        commands: tuple[str, ...],
    ) -> None:
        """实现见 data_sources.ws_dispatch。"""
        from data_sources.ws_dispatch import wolfx_run_staggered_queries as _impl
        return await _impl(self, websocket, url, source_name, adapter, commands)
    async def connect_to_source(self, url: str, source_name: str):
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import connect_to_source as _impl
        return await _impl(self, url, source_name)
    async def _run_until_stopped(self) -> None:
        """保持事件循环存活，直到 stop_all；避免全部连接任务结束后线程退出。"""
        while self._running:
            await asyncio.sleep(1.0)

    async def stop_all(self):
        """停止所有 WebSocket 连接任务"""
        if not self._running:
            return
        self._running = False
        logger.info("正在停止所有 WebSocket 连接...")
        if self._keepalive_task and not self._keepalive_task.done():
            self._keepalive_task.cancel()
        for url, task in list(self._connection_tasks.items()):
            if task and not task.done():
                task.cancel()
        wait_tasks = list(self._connection_tasks.values())
        if self._keepalive_task is not None:
            wait_tasks.append(self._keepalive_task)
        if wait_tasks:
            await asyncio.gather(*wait_tasks, return_exceptions=True)
        self._connection_tasks.clear()
        self._keepalive_task = None
        self.connections.clear()
        logger.info("所有 WebSocket 连接已停止")
    
    def is_connection_active(self, url: str) -> bool:
        """
        检查指定 URL 的 WebSocket 连接是否处于活跃状态（供设置页状态指示使用）。

        Args:
            url: WebSocket URL

        Returns:
            若该 URL 在 connections 中则视为已连接，否则为未连接
        """
        if url not in self.connections:
            return False
        ws = self.connections[url]
        try:
            return getattr(ws, 'open', True)
        except Exception:
            return True

    def _cleanup_connection(self, url: str, source_name: str):
        """
        清理连接资源

        Args:
            url: WebSocket URL
            source_name: 数据源名称
        """
        if url in self.connections:
            del self.connections[url]
            logger.debug(f"[{source_name}] 已从connections字典移除，当前连接数: {len(self.connections)}")
        if self._is_eqsc_url(url):
            boot = getattr(self, "_eqsc_bootstrap_tasks", None) or {}
            boot_task = boot.pop(url, None)
            if boot_task is not None and not boot_task.done():
                boot_task.cancel()
            block = (getattr(self, "_eqsc_auth_block", None) or {}).get(url)
            if block:
                # 保留失败原因，避免被「连接已断开」盖掉后设置页看不到
                self._eqsc_auth_status[url] = (
                    "failed",
                    (block.get("msg") or "").strip() or "鉴权失败",
                )
            else:
                self._eqsc_auth_status[url] = ("none", "连接已断开")
        self._cancel_whews_cea_refresh(url)
        self._whews_cea_awaiting_auth.pop(url, None)
        self._whews_cea_access_token.pop(url, None)
        if is_whews_cea_endpoint(url or ""):
            self._whews_cea_auth_status[url] = ("none", "连接已断开")
        self.connection_states[url] = "disconnected"
        entry = self._ensure_health_entry(url, source_name)
        entry["heartbeat_state"] = "disconnected"

    def _jian_status_url_keep(self) -> set:
        """Jian 状态页只保留配置规范键（任务/启用表中的 URL），去掉主备改写残留。"""
        keep = set()
        for u in list(self.enabled_sources.keys()) + list(self._connection_tasks.keys()):
            if is_jian_project_url(u or ""):
                keep.add(u)
        if keep:
            return keep
        return {JIAN_PROJECT_ALL_URL}

    def _prune_orphan_jian_status_keys(self) -> None:
        """清理旧逻辑把 url 改写成备站后残留的双卡片状态键。"""
        keep = self._jian_status_url_keep()
        for store in (
            self.connection_states,
            self._health_status,
            self.reconnect_attempts,
            self._connect_error_log,
        ):
            for u in list(store.keys()):
                if is_jian_project_url(u or "") and u not in keep:
                    store.pop(u, None)
        # connections 不应挂在改写后的备站键上；若有残留且无活任务则丢掉引用
        for u in list(self.connections.keys()):
            if is_jian_project_url(u or "") and u not in keep:
                self.connections.pop(u, None)

    def get_connection_status(self) -> Dict[str, str]:
        """
        获取连接状态快照，供设置页状态指示使用。

        Returns:
            Dict[url, state]，state: connected/connecting/disconnected/unconnected
        """
        self._prune_orphan_jian_status_keys()
        status = dict(self.connection_states)
        for url in self.connections.keys():
            status[url] = "connected"
        for url in self.enabled_sources.keys():
            status.setdefault(url, "unconnected")
        # 不把残留的备站改写键暴露给状态页
        keep_jian = self._jian_status_url_keep()
        return {
            u: s
            for u, s in status.items()
            if (not is_jian_project_url(u or "")) or u in keep_jian
        }

    def get_health_status(self) -> Dict[str, Dict[str, Any]]:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import get_health_status as _impl
        return _impl(self)
    async def _should_reconnect(self, url: str, source_name: str) -> bool:
        """
        判断是否应该重连
        
        Args:
            url: WebSocket URL
            source_name: 数据源名称
            
        Returns:
            是否应该重连
        """
        self.reconnect_attempts[url] += 1
        
        # 检查是否超过最大重连次数
        if self.max_reconnect_attempts > 0 and self.reconnect_attempts[url] >= self.max_reconnect_attempts:
            logger.warning(f"[{source_name}] 重连失败{self.max_reconnect_attempts}次，暂停")
            self.enabled_sources[url] = False
            return False
        
        return True
    
    async def _fetch_p2p_initial_http(self, config: Config):
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import fetch_p2p_initial_http as _impl
        return await _impl(self, config)
    @staticmethod
    def _sort_wolfx_startup_urls(urls: list) -> list:
        """Wolfx 阶段固定顺序：all_eew → cwa_eew。"""
        order = {
            WOLFX_ALL_EEW_URL: 0,
            WOLFX_CWA_EEW_URL: 1,
        }

        def _key(u: str) -> tuple[int, str]:
            """Wolfx 启动排序键。"""
            n = (u or "").strip().lower().rstrip("/")
            return (order.get(n, 50), u or "")

        return sorted(urls, key=_key)

    @staticmethod
    def _is_eqsc_url(url: str) -> bool:
        """判断是否为 EQSC WebSocket 地址。"""
        normalized = (url or "").strip().lower().rstrip("/")
        known = {
            EQSC_WS_URL.strip().lower().rstrip("/"),
            "wss://equake.top/v1",
            "wss://equake.top:50023",
            "wss://equake.top",
        }
        return normalized in known

    def get_eqsc_auth_status(self) -> Tuple[str, str]:
        """返回 EQSC WebSocket 鉴权状态（供设置页状态行）。"""
        for url, status in self._eqsc_auth_status.items():
            if self._is_eqsc_url(url) and status:
                return status
        return ("none", "")

    async def _maybe_send_eqsc_auth(self, websocket: Any, url: str, source_name: str) -> None:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import maybe_send_eqsc_auth as _impl
        return await _impl(self, websocket, url, source_name)
    async def _handle_eqsc_control(
        self,
        *,
        websocket: Any,
        url: str,
        source_name: str,
        data: Dict[str, Any],
        msg_type: str,
    ) -> None:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import handle_eqsc_control as _impl
        return await _impl(self, websocket=websocket, url=url, source_name=source_name, data=data, msg_type=msg_type)
    def _cancel_whews_cea_refresh(self, url: str) -> None:
        """取消指定连接的 CEA AccessToken 续票任务。"""
        task = self._whews_cea_refresh_tasks.pop(url, None)
        if task and not task.done():
            task.cancel()

    async def _send_whews_cea_app_auth(self, url: str, source_name: str) -> bool:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import send_whews_cea_app_auth as _impl
        return await _impl(self, url, source_name)
    async def _send_whews_cea_refresh(self, url: str, source_name: str) -> bool:
        """到期前用当前 accessToken 续票。"""
        websocket = self.connections.get(url)
        token = (self._whews_cea_access_token.get(url) or "").strip()
        if websocket is None or not token:
            return False
        payload = {"type": "refresh", "data": {"accessToken": token}}
        try:
            await websocket.send(json.dumps(payload, ensure_ascii=False))
            logger.info(f"[{source_name}] 已发送 CEA AccessToken 续票")
            return True
        except Exception as e:
            logger.warning(f"[{source_name}] CEA 续票发送失败: {e}")
            return False

    def _schedule_whews_cea_refresh(
        self, url: str, source_name: str, expires_in: int
    ) -> None:
        """约在到期前 60 秒续票；expires_in 过短则立即续。"""
        self._cancel_whews_cea_refresh(url)
        try:
            ttl = max(1, int(expires_in or 600))
        except (TypeError, ValueError):
            ttl = 600
        delay = max(5.0, float(ttl) - 60.0)

        async def _runner() -> None:
            try:
                await asyncio.sleep(delay)
                if url not in self.connections:
                    return
                await self._send_whews_cea_refresh(url, source_name)
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.warning(f"[{source_name}] CEA 续票任务异常: {e}")

        self._whews_cea_refresh_tasks[url] = asyncio.create_task(_runner())

    async def _handle_whews_cea_control(
        self, url: str, source_name: str, data: Dict[str, Any]
    ) -> None:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import handle_whews_cea_control as _impl
        return await _impl(self, url, source_name, data)
    def get_whews_cea_auth_status(self) -> Tuple[str, str]:
        """
        返回 Whews CEA App 鉴权状态（优先已连接的 CEA 端点）。

        Returns:
            (state, message)：state 为 none/pending/ok/failed
        """
        for url in list(self.connections.keys()):
            if is_whews_cea_endpoint(url):
                return self._whews_cea_auth_status.get(url, ("none", ""))
        for url, status in self._whews_cea_auth_status.items():
            if is_whews_cea_endpoint(url):
                return status
        return ("none", "")



    async def _capqht_bootstrap_http_all(self, adapter: Any, source_name: str):
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import capqht_bootstrap_http_all as _impl
        return await _impl(self, adapter, source_name)
    def _classify_startup_group(self, url: str) -> str:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import classify_startup_group as _impl
        return _impl(self, url)
    async def _nowquake_bootstrap_latest(self, adapter: Any, source_name: str):
        """Nowquake 建连后拉取最新烈度速报并下发（抑制 TTS）。"""
        try:
            parsed = await asyncio.to_thread(adapter.fetch_latest_event)
            if not parsed:
                logger.info(f"[{source_name}] Nowquake 首连无可用烈度速报")
                return
            parsed["_suppress_tts"] = True
            actual_source = parsed.get("source_type") or "cenc-ir"
            logger.info(f"[{source_name}] Nowquake 首连已拉取最新烈度速报: {parsed.get('event_id')}")
            _dispatch_parsed_message(self, parsed, actual_source, source_name)
        except Exception as e:
            logger.warning(f"[{source_name}] Nowquake 首连拉取失败: {e}")

    async def _whews_bootstrap_dedicated_sources(
        self, all_adapter: Any, source_name: str
    ) -> None:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import whews_bootstrap_dedicated_sources as _impl
        return await _impl(self, all_adapter, source_name)
    def _collect_desired_ws_urls(self, config: Config) -> list:
        """按当前配置收集应连接的 WebSocket URL 列表。"""
        # 关闭废弃 cenc / 拆分 cea 线；保留 /ws/cea_all
        if hasattr(config, "_disable_whews_dedicated_endpoints"):
            config._disable_whews_dedicated_endpoints()
        if hasattr(config, "_ensure_wolfx_source_defaults"):
            config._ensure_wolfx_source_defaults()
        wolfx_ok = {(u or "").strip().lower().rstrip("/") for u in WOLFX_URLS}
        enabled_urls = []
        for url in config.ws_urls:
            if hasattr(config, "is_url_active_for_provider") and not config.is_url_active_for_provider(url):
                continue
            # Wolfx：仅允许 all_eew / cwa_eew 建连；虚拟列表键与其它单源端点一律跳过
            low = (url or "").strip().lower()
            if "ws-api.wolfx.jp" in low:
                if low.rstrip("/") not in wolfx_ok:
                    continue
            if config.enabled_sources.get(url, True):
                enabled_urls.append(url)
        custom_url = (config.custom_data_source_url or "").strip()
        if custom_url and (custom_url.startswith('ws://') or custom_url.startswith('wss://')):
            if custom_url not in enabled_urls:
                enabled_urls.append(custom_url)
                logger.debug(f"添加自定义WebSocket数据源: {custom_url}")
        return enabled_urls

    async def start_all_connections(self):
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import start_all_connections as _impl
        return await _impl(self)
    async def reload_connections(self) -> None:
        """根据当前 Config 热启停 WebSocket（无需重启进程）。并发调用会串行执行。"""
        if not self._running:
            logger.warning("WebSocket 管理器未运行，无法热重载连接")
            return
        if self._reload_lock is None:
            self._reload_lock = asyncio.Lock()
        async with self._reload_lock:
            await self._reload_connections_unlocked()

    async def _reload_connections_unlocked(self) -> None:
        """实现见 data_sources.ws_connect。"""
        from data_sources.ws_connect import reload_connections_unlocked as _impl
        return await _impl(self)
    async def send_message_async(self, url: str, message: str) -> bool:
        """
        异步发送消息到指定的WebSocket连接
        
        Args:
            url: WebSocket URL
            message: 要发送的消息（字符串或JSON字符串）
            
        Returns:
            是否发送成功
        """
        try:
            if url not in self.connections:
                logger.warning(f"连接不存在: {url}")
                return False
            
            websocket = self.connections[url]
            await websocket.send(message)
            logger.info(f"已发送消息到 {url}: {message[:100]}...")
            return True
        except Exception as e:
            logger.error(f"发送消息失败: {e}")
            return False
    
    def send_message(self, url: str, message: str) -> bool:
        """
        同步方法：发送消息到指定的WebSocket连接
        将消息添加到发送队列，由连接循环处理
        
        Args:
            url: WebSocket URL
            message: 要发送的消息（字符串或JSON字符串）
            
        Returns:
            是否成功添加到队列
        """
        try:
            # 检查连接是否存在
            if url not in self.connections:
                logger.warning(f"连接不存在: {url}")
                return False
            
            # 创建发送队列（如果不存在）
            if url not in self._send_queues:
                self._send_queues[url] = Queue()
            
            # 将消息添加到队列
            self._send_queues[url].put(message)
            logger.debug(f"消息已添加到发送队列: {url}")
            return True
        except Exception as e:
            logger.error(f"添加消息到发送队列失败: {e}")
            return False



    def update_enabled_sources(self, enabled_sources: Dict[str, bool]):
        """
        更新启用的数据源（仅更新标志；完整热启停请用 reload_connections）
        
        Args:
            enabled_sources: 数据源启用状态字典
        """
        self.enabled_sources.update(enabled_sources)
