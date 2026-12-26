#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WebSocket 连接：建连循环、启停、热重载、健康快照。"""
from __future__ import annotations

import asyncio
import json
import ssl
import time
from queue import Queue
from typing import Any, Dict, Optional, List

import websockets

import requests

from config import (
    Config,
    USER_AGENT,
    WHEWS_WS_URLS,
    is_whews_url,
    is_whews_dedicated_endpoint,
    rewrite_whews_api_url,
    whews_active_host,
    note_whews_connect_result,
    set_whews_endpoint_mode,
    normalize_whews_endpoint_mode,
    is_jian_project_url,
    JIAN_API_HOST_PRIMARY,
    rewrite_jian_api_url,
    jian_active_host,
    note_jian_connect_result,
    set_jian_endpoint_mode,
    normalize_jian_endpoint_mode,
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
    WOLFX_CENC_EQLIST_URL,
    WOLFX_JMA_EQLIST_URL,
    P2PQUAKE_WSS_URL,
    NOWQUAKE_CENCINT_WSS_URL,
    EQSC_WS_URL,
    is_capqht_url,
    is_capqht_all_url,
    is_custom_data_source_url,
)
from utils.logger import get_logger
from data_sources.ws_auth_jian import prepare_jian_connect_url
from data_sources.ws_constants import (
    HEARTBEAT_TIMEOUT_SECONDS,
    WOLFX_CWA_EEW_QUERY_COMMANDS,
    WOLFX_CWA_WAIT_ALL_EEW_BOOTSTRAP_SEC,
    RELOAD_STOP_TIMEOUT_SEC,
)
from data_sources.ws_helpers import (
    _invalid_status_http_code,
    _reconnect_wait_seconds,
)

logger = get_logger()


def _ws_ssl_context(*, insecure: bool = False) -> ssl.SSLContext:
    """构建 WSS SSL 上下文；优先加载 certifi CA（缓解 Windows 缺系统根证书）。"""
    ctx = ssl.create_default_context()
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    try:
        import certifi

        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx


async def connect_to_source(mgr, url: str, source_name: str):
    """
    连接到单个数据源
    
    Args:
        url: WebSocket URL
        source_name: 数据源名称
    """
    adapter = mgr.get_adapter(url)
    
    while mgr._running:
        pending_reconnect_wait: Optional[int] = None
        # 检查是否启用
        if not mgr.enabled_sources.get(url, True):
            mgr.connection_states[url] = "unconnected"
            # 热停后结束任务；再次启用由 reload_connections 新建任务
            break
        
        try:
            norm_url = url.rstrip("/").lower()
            # CWA 专用线：在 TCP/WebSocket 建连之前就等 all_eew 首轮错峰 query 跑完，避免与 all_eew 并行占线
            if norm_url == WOLFX_CWA_EEW_URL:
                ev = mgr._wolfx_all_eew_bootstrap_done
                if ev is None:
                    logger.warning(
                        f"[{source_name}] 未注册 all_eew 放行事件（应经 start_all_connections 启动），将直接连接"
                    )
                elif not ev.is_set():
                    logger.info(
                        f"[{source_name}] 等待 all_eew 首轮错峰查询完成后再建立 WebSocket…"
                    )
                    try:
                        await asyncio.wait_for(ev.wait(), timeout=WOLFX_CWA_WAIT_ALL_EEW_BOOTSTRAP_SEC)
                    except asyncio.TimeoutError:
                        logger.warning(
                            f"[{source_name}] 等待 all_eew 首轮错峰查询完成超时"
                            f"（{WOLFX_CWA_WAIT_ALL_EEW_BOOTSTRAP_SEC:g}s），仍将尝试连接 cwa_eew"
                        )
                    else:
                        logger.info(f"[{source_name}] 已放行，开始连接 {url}")

            logger.debug(f"[{source_name}] 连接中...")
            mgr.connection_states[url] = "connecting"

            connect_url = url
            # Whews 已公开接入，无需令牌
            if mgr._is_eqsc_url(url):
                from data_sources.ws_bootstrap import (
                    eqsc_cred_fingerprint,
                    clear_eqsc_auth_block,
                )

                ws_cfg = Config().ws_config
                login = (getattr(ws_cfg, "eqsc_login_token", "") or "").strip()
                refresh = (getattr(ws_cfg, "eqsc_refresh_token", "") or "").strip()
                if not login and not refresh:
                    logger.error(
                        f"[{source_name}] 未配置 EQSC 凭证，暂停连接"
                        "（请在设置中用 equake.top/auth 临时密钥点「连接」换取长期 Token）"
                    )
                    mgr._eqsc_auth_status[url] = ("failed", "未填写登录密钥或长期 Token")
                    mgr.connection_states[url] = "unconnected"
                    await asyncio.sleep(30)
                    continue
                # 鉴权失败冷却：凭证未变更时拉长间隔，避免 1008 后每 2s 狂连
                block = (getattr(mgr, "_eqsc_auth_block", None) or {}).get(url)
                if block:
                    fp_now = eqsc_cred_fingerprint(ws_cfg)
                    if fp_now != block.get("fp"):
                        clear_eqsc_auth_block(mgr, url)
                        logger.info(
                            f"[{source_name}] 检测到 EQSC 凭证已更新，清除鉴权冷却并重连"
                        )
                    else:
                        until = float(block.get("until") or 0)
                        remaining = until - time.time()
                        if remaining > 0:
                            hint = (block.get("msg") or "").strip()
                            logger.warning(
                                f"[{source_name}] EQSC 鉴权失败冷却中，约 {int(remaining)}s 后再连"
                                f"（更新凭证后立即重试）"
                                + (f"：{hint}" if hint else "")
                            )
                            while remaining > 0 and mgr._running and mgr.enabled_sources.get(url, True):
                                if eqsc_cred_fingerprint() != block.get("fp"):
                                    clear_eqsc_auth_block(mgr, url)
                                    logger.info(
                                        f"[{source_name}] 冷却期间检测到 EQSC 凭证更新，立即重连"
                                    )
                                    break
                                step = min(2.0, remaining)
                                await asyncio.sleep(step)
                                remaining = until - time.time()
                            else:
                                if not mgr._running or not mgr.enabled_sources.get(url, True):
                                    continue
                            # 冷却未结束且凭证未变：回到循环顶部再判断
                            block2 = (getattr(mgr, "_eqsc_auth_block", None) or {}).get(url)
                            if block2 and time.time() < float(block2.get("until") or 0):
                                if eqsc_cred_fingerprint() == block2.get("fp"):
                                    continue
                        else:
                            clear_eqsc_auth_block(mgr, url)

            if is_jian_project_url(url or ""):
                prep = await prepare_jian_connect_url(url, source_name)
                if not prep.ok:
                    mgr.connection_states[url] = "unconnected"
                    await asyncio.sleep(prep.sleep_seconds or 15)
                    continue
                connect_url = prep.connect_url or url

            if is_whews_url(url or ""):
                ws_cfg = Config().ws_config
                wh_mode = normalize_whews_endpoint_mode(
                    getattr(ws_cfg, "whews_endpoint_mode", "auto")
                )
                set_whews_endpoint_mode(wh_mode)
                active_wh = whews_active_host(wh_mode)
                connect_url = rewrite_whews_api_url(url, active_wh)

            # EQSC（equake.top）在部分 Windows/Python 环境缺中间证书，与 CAPQHT HTTP 一致跳过校验
            ssl_ctx = None
            if str(connect_url).lower().startswith("wss://"):
                ssl_ctx = _ws_ssl_context(insecure=mgr._is_eqsc_url(url))
            async with websockets.connect(
                connect_url,
                ping_interval=mgr.ping_interval,
                ping_timeout=mgr.ping_timeout,
                close_timeout=mgr.close_timeout,
                open_timeout=mgr.open_timeout,
                user_agent_header=USER_AGENT,
                ssl=ssl_ctx,
            ) as websocket:
                if is_jian_project_url(url or ""):
                    note_jian_connect_result(
                        True,
                        getattr(Config().ws_config, "jian_endpoint_mode", "auto"),
                    )
                if is_whews_url(url or ""):
                    note_whews_connect_result(
                        True,
                        getattr(Config().ws_config, "whews_endpoint_mode", "auto"),
                    )
                logger.info(f"[{source_name}] 已连接到 {connect_url.split('?', 1)[0]}")
                mgr.reconnect_attempts[url] = 0
                mgr.connections[url] = websocket
                mgr.connection_states[url] = "connected"
                health = mgr._ensure_health_entry(url, source_name)
                health["heartbeat_state"] = "connected"
                health["last_message_ts"] = time.time()
                if is_jian_project_url(url or ""):
                    health["connect_host"] = jian_active_host(
                        getattr(Config().ws_config, "jian_endpoint_mode", "auto")
                    )
                if is_whews_url(url or ""):
                    health["connect_host"] = whews_active_host(
                        getattr(Config().ws_config, "whews_endpoint_mode", "auto")
                    )
                mgr._prune_orphan_jian_status_keys()
                # EQSC：建连后立即 authenticate
                if mgr._is_eqsc_url(url):
                    await mgr._maybe_send_eqsc_auth(websocket, url, source_name)

                # Wolfx：all_eew 错峰查询 EEW+列表；CWA 仅走独立端点
                if norm_url == WOLFX_ALL_EEW_URL:
                    await mgr._wolfx_run_staggered_queries(
                        websocket,
                        url,
                        source_name,
                        adapter,
                        mgr._wolfx_all_eew_query_commands(mgr.enabled_sources),
                    )
                    ev = mgr._wolfx_all_eew_bootstrap_done
                    if ev is not None and not ev.is_set():
                        ev.set()
                        logger.info(f"[{source_name}] all_eew 首轮错峰查询已完成，已放行 cwa_eew 建连")
                elif norm_url == WOLFX_CWA_EEW_URL:
                    await mgr._wolfx_run_staggered_queries(
                        websocket, url, source_name, adapter, WOLFX_CWA_EEW_QUERY_COMMANDS
                    )

                # Nowquake：建连后 HTTP 拉取最新一条烈度速报（仅一次，后续靠 WS 推送）
                if (
                    norm_url == NOWQUAKE_CENCINT_WSS_URL.strip().lower().rstrip("/")
                    or "api-cencint-public.nowquake.cn" in norm_url
                ):
                    from adapters.nowquake_cencint_adapter import NowquakeCencintAdapter
                    if isinstance(adapter, NowquakeCencintAdapter):
                        try:
                            await websocket.send(
                                json.dumps(
                                    {"type": "query_latest", "limit": 1},
                                    ensure_ascii=False,
                                    separators=(",", ":"),
                                )
                            )
                            logger.info(f"[{source_name}] 已发送 Nowquake query_latest")
                        except Exception as e:
                            logger.debug(f"[{source_name}] Nowquake query_latest 发送失败: {e}")
                        await mgr._nowquake_bootstrap_latest(adapter, source_name)


                # CAPQHT：建连后 HTTP /v3/all 冷启动（WS 未必推全量快照）
                if is_capqht_url(url or ""):
                    asyncio.create_task(
                        mgr._capqht_bootstrap_http_all(adapter, source_name)
                    )

                # Jian Project /all：高配模式才拉取历史列表，减轻内存尖峰
                if is_jian_project_url(url or ""):
                    try:
                        from utils.memory_policy import should_fetch_jian_alllist

                        perf = getattr(
                            Config().gui_config, "performance_mode", "high"
                        )
                        if should_fetch_jian_alllist(perf):
                            await websocket.send("alllist")
                            logger.info(
                                f"[{source_name}] 已发送 Jian Project alllist 拉取历史列表"
                            )
                        else:
                            logger.debug(
                                f"[{source_name}] 当前性能模式({perf})跳过 Jian alllist"
                            )
                    except Exception as e:
                        logger.warning(f"[{source_name}] Jian Project alllist 发送失败: {e}")
                
                # 创建发送队列（如果不存在）
                if url not in mgr._send_queues:
                    mgr._send_queues[url] = Queue()
                
                # 主消息循环
                while mgr._running:
                    # 热重载禁用：主动退出内层循环以关闭连接
                    if not mgr.enabled_sources.get(url, True):
                        logger.info(f"[{source_name}] 数据源已禁用，主动断开连接")
                        break
                    # 发送待发送的消息
                    await mgr._send_pending_messages(websocket, url, source_name)
                    
                    # 接收消息（使用超时，以便定期检查发送队列）
                    try:
                        message = await asyncio.wait_for(websocket.recv(), timeout=0.5)
                        if isinstance(message, (bytes, bytearray, memoryview)):
                            msg_len = len(message)
                        else:
                            msg_len = len(message) if isinstance(message, str) else -1
                        logger.debug(f"[{source_name}] 收到消息，长度: {msg_len}")
                        await mgr._process_message(
                            message, adapter, source_name, url, websocket=websocket
                        )
                    except asyncio.TimeoutError:
                        # 超时：继续循环并执行心跳检查
                        await mgr._check_heartbeat_timeout(websocket, url, source_name)
                        continue
                mgr._cleanup_connection(url, source_name)
                        
        except websockets.ConnectionClosed as e:
            logger.warning(f"[{source_name}] 连接断开: code={e.code}, reason={getattr(e, 'reason', 'N/A')}")
            if is_jian_project_url(url or ""):
                note_jian_connect_result(
                    False,
                    getattr(Config().ws_config, "jian_endpoint_mode", "auto"),
                )
            if is_whews_url(url or ""):
                note_whews_connect_result(
                    False,
                    getattr(Config().ws_config, "whews_endpoint_mode", "auto"),
                )
            mgr._cleanup_connection(url, source_name)
        except TimeoutError as e:
            logger.warning(f"[{source_name}] 连接超时（握手阶段）: {e}，将按重连间隔重试")
            if is_jian_project_url(url or ""):
                note_jian_connect_result(
                    False,
                    getattr(Config().ws_config, "jian_endpoint_mode", "auto"),
                )
            if is_whews_url(url or ""):
                note_whews_connect_result(
                    False,
                    getattr(Config().ws_config, "whews_endpoint_mode", "auto"),
                )
            mgr._cleanup_connection(url, source_name)
        except (ConnectionResetError, ConnectionAbortedError, ConnectionRefusedError, BrokenPipeError) as e:
            logger.warning(
                f"[{source_name}] 连接被重置或拒绝（握手/建连阶段）: {e}，将按重连间隔重试"
            )
            if is_jian_project_url(url or ""):
                note_jian_connect_result(
                    False,
                    getattr(Config().ws_config, "jian_endpoint_mode", "auto"),
                )
            if is_whews_url(url or ""):
                note_whews_connect_result(
                    False,
                    getattr(Config().ws_config, "whews_endpoint_mode", "auto"),
                )
            mgr._cleanup_connection(url, source_name)
        except OSError as e:
            logger.warning(f"[{source_name}] 网络错误: {e}，将按重连间隔重试")
            if is_jian_project_url(url or ""):
                note_jian_connect_result(
                    False,
                    getattr(Config().ws_config, "jian_endpoint_mode", "auto"),
                )
            if is_whews_url(url or ""):
                note_whews_connect_result(
                    False,
                    getattr(Config().ws_config, "whews_endpoint_mode", "auto"),
                )
            mgr._cleanup_connection(url, source_name)
        except Exception as e:
            err_summary = f"{type(e).__name__}: {str(e)[:120]}"
            now = time.time()
            last = mgr._connect_error_log.get(url)
            if isinstance(e, websockets.exceptions.InvalidStatus):
                pending_reconnect_wait = _reconnect_wait_seconds(
                    _invalid_status_http_code(e),
                    mgr.reconnect_attempts[url] + 1,
                )
            if last and now - last[0] < 60 and last[1] == err_summary:
                logger.debug(f"[{source_name}] 连接错误（已降噪）: {e}")
            else:
                if isinstance(e, websockets.exceptions.InvalidStatus):
                    logger.warning(
                        f"[{source_name}] 连接错误: {e}，将按重连间隔重试"
                    )
                else:
                    logger.error(f"[{source_name}] 连接错误: {e}")
                mgr._connect_error_log[url] = (now, err_summary)
            if is_jian_project_url(url or ""):
                note_jian_connect_result(
                    False,
                    getattr(Config().ws_config, "jian_endpoint_mode", "auto"),
                )
            if is_whews_url(url or ""):
                note_whews_connect_result(
                    False,
                    getattr(Config().ws_config, "whews_endpoint_mode", "auto"),
                )
            mgr._cleanup_connection(url, source_name)
        
        # 重连逻辑
        if not mgr._running:
            break
        # 已禁用：结束任务（再次启用由 reload_connections 新建）
        if not mgr.enabled_sources.get(url, True):
            mgr.connection_states[url] = "unconnected"
            break
        if not await mgr._should_reconnect(url, source_name):
            continue
        
        # 等待后重连（指数退避；429/5xx 使用更长间隔）
        if pending_reconnect_wait is not None:
            wait_time = pending_reconnect_wait
        else:
            wait_time = min(mgr.reconnect_attempts[url] * 2, 30)
        attempt = mgr.reconnect_attempts[url]
        logger.debug(f"[{source_name}] {wait_time}秒后重连(第{attempt}次)")
        if not mgr._running:
            break
        await asyncio.sleep(wait_time)
    

def get_health_status(mgr) -> Dict[str, Dict[str, Any]]:
    """获取数据源健康状态快照（供设置页状态面板展示）"""
    mgr._prune_orphan_jian_status_keys()
    now = time.time()
    result: Dict[str, Dict[str, Any]] = {}
    keep_jian = mgr._jian_status_url_keep()
    for url, entry in mgr._health_status.items():
        if is_jian_project_url(url or "") and url not in keep_jian:
            continue
        copied = dict(entry)
        enabled = bool(mgr.enabled_sources.get(url, False))
        connection_state = mgr.connection_states.get(
            url,
            "connected" if url in mgr.connections else "unconnected",
        )
        # 已禁用：展示为未连接，勿用过期心跳冒充「心跳超时」
        if not enabled:
            connection_state = "unconnected"
            if copied.get("heartbeat_state") == "timeout":
                copied["heartbeat_state"] = "disconnected"
        timeout_seconds = int(copied.get("timeout_seconds", 0) or 0)
        last_heartbeat = float(copied.get("last_heartbeat_ts", 0.0) or 0.0)
        # 仅在仍应保持连接时，才按心跳年龄判定超时
        if (
            enabled
            and connection_state == "connected"
            and timeout_seconds > 0
            and last_heartbeat > 0
            and (now - last_heartbeat) > timeout_seconds
        ):
            copied["heartbeat_state"] = "timeout"
        copied["enabled"] = enabled
        copied["connection_state"] = connection_state
        copied["heartbeat_age_seconds"] = (now - last_heartbeat) if last_heartbeat > 0 else None
        if is_jian_project_url(url or "") and not copied.get("connect_host"):
            copied["connect_host"] = jian_active_host(
                getattr(Config().ws_config, "jian_endpoint_mode", "auto")
            )
        result[url] = copied
    for url in mgr.enabled_sources.keys():
        enabled = bool(mgr.enabled_sources.get(url, False))
        result.setdefault(
            url,
            {
                "source_name": "",
                "source_kind": mgr._get_source_kind(url),
                "timeout_seconds": HEARTBEAT_TIMEOUT_SECONDS.get(mgr._get_source_kind(url), 0),
                "last_message_ts": 0.0,
                "last_heartbeat_ts": 0.0,
                "last_ping_ts": 0.0,
                "last_pong_ts": 0.0,
                "last_auto_ping_ts": 0.0,
                "timeout_count": 0,
                "auto_ping_count": 0,
                "heartbeat_state": "unknown",
                "enabled": enabled,
                "connection_state": (
                    mgr.connection_states.get(url, "unconnected")
                    if enabled
                    else "unconnected"
                ),
                "heartbeat_age_seconds": None,
            },
        )
    return result
    

async def start_all_connections(mgr):
    """启动所有数据源连接"""
    config = Config()
    enabled_urls = mgr._collect_desired_ws_urls(config)
    for url in enabled_urls:
        mgr.enabled_sources[url] = True
    # 同步 Wolfx 列表虚拟开关（经 all_eew 查询，不单独建连）
    for vurl in (WOLFX_CENC_EQLIST_URL, WOLFX_JMA_EQLIST_URL):
        mgr.enabled_sources[vurl] = bool(config.enabled_sources.get(vurl, False))

    if not enabled_urls:
        logger.warning("ws_urls为空，没有可连接的数据源！")
        logger.warning(f"config.ws_urls = {config.ws_urls}")
        logger.warning(f"config.enabled_sources中包含的WebSocket URL: {[url for url in config.enabled_sources.keys() if url.startswith(('ws://', 'wss://'))]}")
    else:
        logger.info(f"准备连接{len(enabled_urls)}个数据源: {enabled_urls}")
    
    # 创建所有连接任务
    grouped_urls: Dict[str, list] = {
        "jian": [],
        "capqht": [],
        "whews": [],
        "p2pquake": [],
        "wolfx": [],
        "eqsc": [],
        "pancakes": [],
        "other": [],
    }
    for url in enabled_urls:
        grouped_urls[mgr._classify_startup_group(url)].append(url)

    # 启动阶段顺序固定：whews -> p2pquake -> wolfx -> eqsc -> pancakes -> other
    startup_stages = ("whews", "jian", "capqht", "p2pquake", "wolfx", "eqsc", "pancakes", "other")
    tasks = []
    urls_for_tasks = []
    stagger = float(getattr(config.ws_config, "startup_stagger_seconds", 1.5) or 0.0)
    if stagger < 0:
        stagger = 0.0
    any_ws_task_started = False

    for stage in startup_stages:
        stage_urls = grouped_urls.get(stage, [])
        if not stage_urls:
            continue

        # P2PQuake 在其阶段启动前，先进行一次 HTTP 初始拉取
        if stage == "p2pquake" and P2PQUAKE_WSS_URL in stage_urls:
            try:
                await mgr._fetch_p2p_initial_http(config)
            except Exception as e:
                logger.error(f"P2PQuake 启动前 HTTP 拉取失败: {e}", exc_info=True)

        stage_label = "PancakesAPI" if stage == "pancakes" else stage
        logger.info(
            f"启动阶段[{stage_label}]，准备创建 {len(stage_urls)} 个连接任务"
            + (f"（相邻任务间隔 {stagger}s）" if stagger > 0 else "（同时发起）")
        )
        if stage == "wolfx" and stage_urls:
            stage_urls = mgr._sort_wolfx_startup_urls(list(stage_urls))
            mgr._wolfx_all_eew_bootstrap_done = asyncio.Event()
            if WOLFX_ALL_EEW_URL not in {(u or "").strip().lower().rstrip("/") for u in stage_urls}:
                mgr._wolfx_all_eew_bootstrap_done.set()
                logger.debug("Wolfx 阶段未启用 all_eew，已放行 cwa_eew 首轮查询等待")

        for url in stage_urls:
            adapter = mgr.get_adapter(url)
            if adapter is None:
                logger.debug(f"跳过无适配器的数据源: {url}")
                continue
            if any_ws_task_started and stagger > 0:
                await asyncio.sleep(stagger)
            source_name = config.get_source_name(url)
            logger.debug(f"创建连接任务[{stage}]: {url} -> {source_name}")
            task = asyncio.create_task(mgr.connect_to_source(url, source_name))
            tasks.append(task)
            urls_for_tasks.append(url)
            mgr._connection_tasks[url] = task
            any_ws_task_started = True

        # 阶段让步：确保创建顺序稳定且不阻塞事件循环
        await asyncio.sleep(0)
    
    logger.info(f"已创建{len(tasks)}个连接任务，按序异步建连中...")
    # keepalive：即使连接任务被热停光，事件循环仍保持，供后续热启停
    mgr._keepalive_task = asyncio.create_task(mgr._run_until_stopped())
    wait_list = list(tasks) + [mgr._keepalive_task]
    results = await asyncio.gather(*wait_list, return_exceptions=True)
    
    # 检查是否有任务异常退出（忽略 keepalive 的取消）
    for i, result in enumerate(results):
        if i >= len(urls_for_tasks):
            continue
        if isinstance(result, Exception) and not isinstance(result, asyncio.CancelledError):
            url = urls_for_tasks[i]
            logger.error(f"连接任务异常退出: {url}, 错误: {result}", exc_info=True)


async def reload_connections_unlocked(mgr) -> None:
    """热启停实现（调用方须已持有 _reload_lock）。"""
    config = Config()
    jian_mode = normalize_jian_endpoint_mode(
        getattr(config.ws_config, "jian_endpoint_mode", "auto")
    )
    set_jian_endpoint_mode(jian_mode)
    whews_mode = normalize_whews_endpoint_mode(
        getattr(config.ws_config, "whews_endpoint_mode", "auto")
    )
    set_whews_endpoint_mode(whews_mode)
    jian_host = jian_active_host(jian_mode)
    desired = mgr._collect_desired_ws_urls(config)
    desired_set = set(desired)
    desired_norm = {(u or "").strip().lower().rstrip("/") for u in desired}

    for url in list(mgr.enabled_sources.keys()):
        mgr.enabled_sources[url] = url in desired_set
    for url in desired:
        mgr.enabled_sources[url] = True
    for vurl in (WOLFX_CENC_EQLIST_URL, WOLFX_JMA_EQLIST_URL):
        mgr.enabled_sources[vurl] = bool(config.enabled_sources.get(vurl, False))

    # Jian 主/备切换：规范 URL 不变，但需强制重连以换握手主机
    force_restart: set = set()
    for url in list(mgr._connection_tasks.keys()):
        if url not in desired_set or not is_jian_project_url(url or ""):
            continue
        entry = mgr._health_status.get(url) or {}
        last_host = (entry.get("connect_host") or "").strip()
        if last_host and last_host != jian_host:
            force_restart.add(url)
        elif not last_host and jian_host != JIAN_API_HOST_PRIMARY:
            # 旧会话无 connect_host，切到备站时也重启一次
            force_restart.add(url)

    # EQSC 凭证变更 / 鉴权失败后换票：强制重连以重新 authenticate
    from data_sources.ws_bootstrap import (
        eqsc_cred_fingerprint,
        clear_eqsc_auth_block,
    )

    eqsc_fp = eqsc_cred_fingerprint(config.ws_config)
    prev_eqsc_fp = getattr(mgr, "_eqsc_cred_fingerprint", None)
    need_eqsc_restart = False
    if prev_eqsc_fp is not None and prev_eqsc_fp != eqsc_fp:
        need_eqsc_restart = True
    elif prev_eqsc_fp is None:
        # 首次热重载：若已有鉴权失败/冷却，用最新凭证立刻重连
        blocks = getattr(mgr, "_eqsc_auth_block", None) or {}
        for url in list(mgr._connection_tasks.keys()):
            if not mgr._is_eqsc_url(url):
                continue
            if url in blocks:
                need_eqsc_restart = True
                break
            st = (mgr._eqsc_auth_status.get(url) or ("none", ""))[0]
            if st == "failed":
                need_eqsc_restart = True
                break
    if need_eqsc_restart:
        for url in list(mgr._connection_tasks.keys()):
            if url in desired_set and mgr._is_eqsc_url(url):
                force_restart.add(url)
                clear_eqsc_auth_block(mgr, url)
                logger.info(
                    f"EQSC 凭证/鉴权状态变更，将强制重连: {config.get_source_name(url)}"
                )
    mgr._eqsc_cred_fingerprint = eqsc_fp

    # 停止不再需要的连接（含 Jian / EQSC 强制重连）
    for url in list(mgr._connection_tasks.keys()):
        if url in desired_set and url not in force_restart:
            continue
        # 先置 False，让旧循环自行退出；稍后 to_start 会再打开
        mgr.enabled_sources[url] = False
        source_name = config.get_source_name(url)
        ws = mgr.connections.get(url)
        if ws is not None:
            try:
                await asyncio.wait_for(ws.close(), timeout=RELOAD_STOP_TIMEOUT_SEC)
            except Exception as e:
                logger.debug(f"关闭 WebSocket 失败 [{source_name}]: {e}")
        task = mgr._connection_tasks.get(url)
        if task is not None and not task.done():
            task.cancel()
            try:
                await asyncio.wait_for(task, timeout=RELOAD_STOP_TIMEOUT_SEC)
            except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                pass
        mgr._connection_tasks.pop(url, None)
        mgr._cleanup_connection(url, source_name)
        if url in force_restart:
            if is_jian_project_url(url or ""):
                logger.info(
                    f"已按 Jian 服务器选择重启 WebSocket: {source_name} → {jian_host}"
                )
            elif mgr._is_eqsc_url(url):
                logger.info(f"已按 EQSC 凭证变更重启 WebSocket: {source_name}")
            else:
                logger.info(f"已强制重启 WebSocket: {source_name} ({url})")
        else:
            logger.info(f"已热停止 WebSocket: {source_name} ({url})")

    mgr._prune_orphan_jian_status_keys()

    # 收集需新建的连接（任务已结束或尚未创建）
    to_start: List[str] = []
    for url in desired:
        existing = mgr._connection_tasks.get(url)
        if existing is not None and not existing.done():
            continue
        adapter = mgr.get_adapter(url)
        if adapter is None:
            logger.debug(f"热重载跳过无适配器的数据源: {url}")
            continue
        to_start.append(url)

    # 与冷启动一致：分组顺序 + Wolfx all_eew 优先于 cwa_eew
    stage_order = {
        "whews": 1,
        "p2pquake": 2,
        "wolfx": 3,
        "eqsc": 4,
        "pancakes": 5,
        "other": 6,
    }

    def _start_key(u: str) -> tuple:
        """热启动排序键：分组 → Wolfx 子顺序 → URL。"""
        group = mgr._classify_startup_group(u)
        wolfx_extra = 0
        if group == "wolfx":
            n = (u or "").strip().lower().rstrip("/")
            wolfx_extra = 0 if n == WOLFX_ALL_EEW_URL else 1
        return (stage_order.get(group, 9), wolfx_extra, u or "")

    to_start.sort(key=_start_key)

    # 热启 Wolfx：注册 all_eew 放行事件（与 start_all_connections 对齐）
    wolfx_starting = [u for u in to_start if mgr._classify_startup_group(u) == "wolfx"]
    if wolfx_starting:
        mgr._wolfx_all_eew_bootstrap_done = asyncio.Event()
        all_eew_in_desired = WOLFX_ALL_EEW_URL in desired_norm
        all_eew_task = mgr._connection_tasks.get(WOLFX_ALL_EEW_URL)
        all_eew_already_up = (
            all_eew_task is not None
            and not all_eew_task.done()
            and WOLFX_ALL_EEW_URL not in to_start
        )
        if (not all_eew_in_desired) or all_eew_already_up:
            mgr._wolfx_all_eew_bootstrap_done.set()
            if not all_eew_in_desired:
                logger.debug("热重载 Wolfx：未启用 all_eew，已放行 cwa_eew")
            else:
                logger.debug("热重载 Wolfx：all_eew 已在运行，已放行 cwa_eew")

    for url in to_start:
        source_name = config.get_source_name(url)
        mgr.enabled_sources[url] = True
        mgr.reconnect_attempts[url] = 0
        task = asyncio.create_task(mgr.connect_to_source(url, source_name))
        mgr._connection_tasks[url] = task
        logger.info(f"已热启动 WebSocket: {source_name} ({url})")


async def check_heartbeat_timeout(mgr, websocket: Any, url: str, source_name: str):
    """心跳超时检测与自动 ping（Fan/Wolfx/Whews；EQSC 仅监控，靠服务端心跳回显）"""
    entry = mgr._ensure_health_entry(url, source_name)
    timeout_seconds = int(entry.get("timeout_seconds", 0) or 0)
    if timeout_seconds <= 0:
        return

    now = time.time()
    last_heartbeat = float(entry.get("last_heartbeat_ts", 0.0) or 0.0)
    if last_heartbeat <= 0:
        return
    if (now - last_heartbeat) <= timeout_seconds:
        return

    entry["heartbeat_state"] = "timeout"
    entry["timeout_count"] = int(entry.get("timeout_count", 0) or 0) + 1
    source_kind = entry.get("source_kind", "other")
    # EQSC 需回显服务端 heartbeat，不发客户端 ping
    if source_kind not in ("jian", "wolfx", "whews"):
        return
    # 防止超时后每个循环都发送 ping：最短间隔取阈值一半，至少 10 秒
    min_retry_gap = max(10, timeout_seconds // 2)
    last_auto_ping = float(entry.get("last_auto_ping_ts", 0.0) or 0.0)
    if last_auto_ping > 0 and (now - last_auto_ping) < min_retry_gap:
        return
    try:
        if source_kind in ("whews", "jian"):
            await websocket.send(json.dumps({"type": "ping"}))
        else:
            await websocket.send("ping")
        entry["last_ping_ts"] = now
        entry["last_auto_ping_ts"] = now
        entry["auto_ping_count"] = int(entry.get("auto_ping_count", 0) or 0) + 1
        logger.info(f"[{source_name}] 心跳超时，已自动发送 ping")
    except Exception as e:
        logger.warning(f"[{source_name}] 心跳超时后发送 ping 失败: {e}")
    

def get_adapter(mgr, url: str) -> Optional[Any]:
    """
    根据URL获取对应的适配器
    
    Args:
        url: WebSocket URL
        
    Returns:
        适配器实例
    """
    # Wolfx：除 CWA 专线外一律走 all_eew（列表速报亦经聚合端）
    if 'ws-api.wolfx.jp' in url:
        from adapters.wolfx_adapter import WolfxAdapter
        normalized = url.rstrip('/').lower()
        if normalized.endswith('/all_eew'):
            adapter = WolfxAdapter('wolfx_all_eew', url)
            adapter._manager_source_type = 'wolfx_all_eew'
            return adapter
        if normalized.endswith('/cwa_eew'):
            adapter = WolfxAdapter('wolfx_cwa_eew', url)
            adapter._manager_source_type = 'wolfx_cwa_eew'
            return adapter
        # 旧专线 URL 不再建连；若仍出现在配置中则跳过
        return None
    # Nowquake CENC 烈度速报（V2）
    _nq = (url or "").strip().lower().rstrip("/")
    if _nq == NOWQUAKE_CENCINT_WSS_URL.strip().lower().rstrip("/") or "api-cencint-public.nowquake.cn" in _nq:
        from adapters.nowquake_cencint_adapter import NowquakeCencintAdapter
        adapter = NowquakeCencintAdapter('cenc-ir', url)
        adapter._manager_source_type = 'cenc-ir'
        return adapter
    # EQSC：wss://equake.top/（443）
    if mgr._is_eqsc_url(url or ""):
        from adapters.eqsc_adapter import EqscAdapter
        adapter = EqscAdapter("eqsc", EQSC_WS_URL)
        adapter._manager_source_type = "eqsc"
        return adapter
    # 无界科技（WHEWS 主站 / 备用）
    if is_whews_url(url or ""):
        from adapters.whews_adapter import WhewsAdapter
        path = (url or "").rstrip("/").split("?")[0].split("/")[-1] or "all"
        adapter = WhewsAdapter(f"whews_{path}", url)
        adapter._manager_source_type = "whews_all" if path == "all" else f"whews_{path}"
        return adapter
    # Jian Project 国际源聚合
    if is_jian_project_url(url or ""):
        from adapters.jian_project_adapter import JianProjectAdapter
        adapter = JianProjectAdapter("jian", url)
        adapter._manager_source_type = "jian_all"
        return adapter
    # CAPQHT / CapQuake v3 聚合
    if is_capqht_url(url or ""):
        from adapters.capqht_adapter import CapqhtAdapter
        adapter = CapqhtAdapter("capqht", url)
        adapter._manager_source_type = "capqht_all"
        return adapter
    # P2PQuake WebSocket（解析 551 / 552）
    if 'api.p2pquake.net' in url and (url.startswith('ws://') or url.startswith('wss://')):
        from adapters.p2pquake_ws_adapter import P2PQuakeWebSocketAdapter
        adapter = P2PQuakeWebSocketAdapter('p2pquake_ws', url)
        adapter._manager_source_type = 'p2pquake_ws'
        return adapter
    # PancakesAPI WebSocket（/api/v1/alert/ws/all 聚合）
    if 'api.aloys23.link' in url and (url.startswith('ws://') or url.startswith('wss://')):
        from adapters.pancakes_api_adapter import PancakesApiAdapter
        adapter = PancakesApiAdapter('PancakesAPI', url)
        adapter._manager_source_type = 'pancakes'
        return adapter
    # 自定义数据源（WS/WSS）
    config = Config()
    if is_custom_data_source_url(url, config) and (
        url.startswith("ws://") or url.startswith("wss://")
    ):
        from adapters.custom_adapter import CustomAdapter
        adapter = CustomAdapter("custom", url)
        adapter._manager_source_type = "custom"
        return adapter
    logger.warning(f"未识别的 WebSocket URL，跳过建连: {url}")
    return None


# 兼容 websocket_manager 委托入口
from data_sources.ws_bootstrap import (  # noqa: F401,E402
    classify_startup_group,
    fetch_p2p_initial_http,
    maybe_send_eqsc_auth,
    handle_eqsc_control,
    send_whews_cea_app_auth,
    handle_whews_cea_control,
    capqht_bootstrap_http_all,
    whews_bootstrap_dedicated_sources,
)
