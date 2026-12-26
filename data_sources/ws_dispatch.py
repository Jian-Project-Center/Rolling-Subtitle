#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WebSocket 消息分发：解析 raw → 选 adapter 逻辑产物并回调。"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Dict, Optional

from config import (
    Config,
    is_whews_url,
    is_whews_cea_endpoint,
    is_ws_url_enabled,
    is_custom_data_source_url,
)
from utils.logger import get_logger
from utils.message_processor import warning_shock_validity_remaining_seconds
from data_sources.ws_constants import (
    WOLFX_QUERY_STAGGER_INTERVAL_SEC,
    WOLFX_QUERY_RESPONSE_DEADLINE_SEC,
    WOLFX_QUERY_RECV_CHUNK_SEC,
    WOLFX_DIRECT_SOURCE_TYPES,
    WOLFX_EEW_JSON_TYPES,
    WOLFX_LIST_JSON_TYPES,
)
from data_sources.ws_helpers import (
    _apply_bulk_dispatch_limit,
    _dispatch_parsed_message,
    _emit_bulk_parse_status,
)

logger = get_logger()

def get_source_name_from_data(mgr, parsed_data: Dict, default_source: str) -> str:
    """
    从解析后的数据中获取实际的数据源名称
    
    Args:
        parsed_data: 解析后的数据
        default_source: 默认数据源名称
        
    Returns:
        实际的数据源名称
    """
    try:
        config = Config()
        
        # 优先使用source_type字段（适配器已添加）
        source_type = parsed_data.get('source_type', '')
        # Wolfx 与 P2PQuake 子源：直接返回 source_type 参与轮播优先级排序。
        if source_type in WOLFX_DIRECT_SOURCE_TYPES:
            return source_type
        from adapters.eqsc_adapter import EQSC_DIRECT_SOURCE_TYPES
        if source_type in EQSC_DIRECT_SOURCE_TYPES:
            return source_type
        from adapters.pancakes_api_adapter import PANCAKES_DIRECT_SOURCE_TYPES
        if source_type in PANCAKES_DIRECT_SOURCE_TYPES:
            return source_type
        if source_type in ("ptwc", "emsc", "cenc-ir"):
            return source_type
        if source_type:
            if parsed_data.get('whews'):
                return source_type
                return source_type
            if parsed_data.get('jian') and source_type:
                return source_type
            if parsed_data.get('pancakes') and source_type:
                return source_type
            return source_type
        
        # 尝试从raw_data中获取数据源信息
        raw_data = parsed_data.get('raw_data', {})
        if 'source' in raw_data:
            source = raw_data['source']
            return source
        elif '_update_source' in raw_data:
            source = raw_data['_update_source']
            return source
        
        # 根据organization推断
        organization = parsed_data.get('organization', '')
        org_mapping = {
            "中国地震台网中心自动测定/正式测定": "cenc",
            "中国地震预警网": "cea",
            "中国地震预警网-省级预警": "cea-pr",
            "宁夏地震局": "ningxia",
            "广西地震局": "guangxi",
            "山西地震局": "shanxi",
            "北京地震局": "beijing",
            "云南地震局": "yunnan",
            "福建地震局": "fujian",
            "四川地震局": "sichuan",
            "陕西地震局": "shaanxi",
            "湖北地震局": "hubei",
            "台湾中央气象署": "cwa",
            "台湾中央气象署地震预警": "cwa-eew",
            "日本气象厅": "jma",
            "香港天文台": "hko",
            "美国地质调查局": "usgs",
            "美国ShakeAlert地震预警": "sa",
            "欧洲地中海地震中心": "emsc",
            "法国中央地震研究所": "bcsf",
            "德国地学研究中心": "gfz",
            "巴西圣保罗大学": "usp",
            "韩国气象厅": "kma",
            "韩国气象厅地震预警": "kma-eew",
            "气象预警": "weatheralarm",
            "自然资源部海啸预警中心": "tsunami",
        }
        source = org_mapping.get(organization, default_source)
        return source if source != default_source else default_source
    except Exception as e:
        logger.error(f"获取数据源名称失败: {e}")
        return default_source
    

async def process_message(mgr, message: str, adapter: Any, source_name: str, url: str, websocket: Any = None, ):
    """
    处理接收到的消息
    
    Args:
        message: 原始消息字符串
        adapter: 适配器实例
        source_name: 数据源名称
        url: WebSocket URL
        websocket: 当前连接（EQSC 心跳需原样回显）
    """
    try:
        mgr._mark_message_received(url, source_name)
        # bytes / memoryview 先解码，避免 sanitize 时 str(bytes) 变成 b'...' 无法解析
        if not isinstance(message, str):
            message = mgr._normalize_recv_text(message)
        message_text = message.strip().lower()
        if message_text == "heartbeat":
            mgr._mark_heartbeat_received(url, source_name)
            if mgr._is_eqsc_url(url) and websocket is not None:
                try:
                    await websocket.send(message)
                    logger.debug(f"[{source_name}] 已回显 EQSC 文本心跳")
                except Exception as e:
                    logger.warning(f"[{source_name}] 回显 EQSC 心跳失败: {e}")
            else:
                logger.debug(f"[{source_name}] 收到文本心跳消息")
            return
        if message_text == "ping":
            mgr._mark_ping_received(url, source_name)
            logger.debug(f"[{source_name}] 收到文本 ping")
            return
        if message_text == "pong":
            mgr._mark_pong_received(url, source_name)
            logger.debug(f"[{source_name}] 收到文本 pong")
            return

        # 解析JSON（Whews 首连数组偶发 updates:016 等非法前导零）
        try:
            data = json.loads(message)
        except json.JSONDecodeError:
            cleaned_message = mgr._sanitize_json_text(message)
            try:
                data = json.loads(cleaned_message)
            except (json.JSONDecodeError, ValueError, TypeError):
                preview = (cleaned_message or message or "")[:120].replace("\n", " ")
                logger.warning(
                    f"[{source_name}] JSON解析失败，跳过消息"
                    + (f"：{preview}" if preview else "")
                )
                return
        
        # 跳过心跳消息（记录状态，不下发业务）
        if isinstance(data, dict):
            msg_type = str(data.get('type', '')).strip().lower()
            if msg_type == 'heartbeat':
                mgr._mark_heartbeat_received(url, source_name)
                if mgr._is_eqsc_url(url) and websocket is not None:
                    try:
                        # 官方要求原样回传服务端 heartbeat
                        await websocket.send(message if isinstance(message, str) else json.dumps(data, ensure_ascii=False))
                        logger.debug(f"[{source_name}] 已回显 EQSC heartbeat")
                    except Exception as e:
                        logger.warning(f"[{source_name}] 回显 EQSC heartbeat 失败: {e}")
                else:
                    logger.debug(f"[{source_name}] 收到心跳消息")
                return
            if mgr._is_eqsc_url(url) and msg_type in (
                "request_authentication",
                "authentication_result",
                "error",
            ):
                await mgr._handle_eqsc_control(
                    websocket=websocket,
                    url=url,
                    source_name=source_name,
                    data=data,
                    msg_type=msg_type,
                )
                return
            if msg_type == 'ping':
                mgr._mark_ping_received(url, source_name)
                logger.debug(f"[{source_name}] 收到 ping 消息")
                return
            if msg_type == 'pong':
                mgr._mark_pong_received(url, source_name)
                logger.debug(f"[{source_name}] 收到 pong 消息")
                return
            # Whews CEA App 控制帧（hello / auth_ok / auth_fail / error）
            if is_whews_url(url or "") and msg_type in (
                "hello",
                "auth_ok",
                "auth_fail",
                "error",
            ):
                # hello 仅在 CEA 端点或 needAuth 时进入鉴权流程；其它端点忽略
                if msg_type == "hello" and not is_whews_cea_endpoint(url or ""):
                    payload = data.get("data") if isinstance(data.get("data"), dict) else {}
                    if not bool(payload.get("needAuth", False)):
                        return
                await mgr._handle_whews_cea_control(url=url, source_name=source_name, data=data)
                return
            if int(data.get("code") or 0) == 555:
                mgr._mark_heartbeat_received(url, source_name)
                logger.debug(f"[{source_name}] 收到 P2PQuake 心跳(code=555)")
                return
        cfg = Config()
        if not is_ws_url_enabled(cfg, url):
            logger.debug(f"[{source_name}] 该 WebSocket 已在配置中关闭，跳过业务消息: {url}")
            return

        # 获取数据源类型
        data_source_type = getattr(adapter, '_manager_source_type', 'unknown')
        
        # 处理initial_all类型
        if isinstance(data, dict) and data.get('type') == 'initial_all' and data_source_type == 'all':
            logger.info(f"[{source_name}] 收到initial_all类型消息，开始处理所有数据源")
            all_parsed_data = await asyncio.to_thread(adapter.parse_all_sources, data)
            logger.info(f"[{source_name}] initial_all解析完成，共{len(all_parsed_data)}条有效数据")
            _emit_bulk_parse_status(mgr, all_parsed_data, source_name)
            for parsed_data in _apply_bulk_dispatch_limit(all_parsed_data):
                if parsed_data:
                    parsed_data["_suppress_tts"] = True
                    actual_source = mgr._get_source_name_from_data(parsed_data, source_name)
                    _dispatch_parsed_message(mgr, parsed_data, actual_source, source_name)
        # 无界科技 /ws/all 首连为 JSON 数组
        elif isinstance(data, list) and str(data_source_type).startswith("whews"):
            logger.info(f"[{source_name}] 收到 Whews 首连数组，共 {len(data)} 帧")
            all_parsed_data = await asyncio.to_thread(adapter.parse_all_sources, data)
            _emit_bulk_parse_status(mgr, all_parsed_data, source_name)
            for parsed_data in _apply_bulk_dispatch_limit(all_parsed_data):
                if parsed_data:
                    parsed_data["_suppress_tts"] = True
                    actual_source = mgr._get_source_name_from_data(parsed_data, source_name)
                    _dispatch_parsed_message(mgr, parsed_data, actual_source, source_name)
            # 首连数组入队后再放行轮播，避免辅助源先到抢先上屏
            try:
                mgr.message_callback(
                    "__order_gate__",
                    {"_order_gate": "whews_snapshot"},
                )
            except Exception as gate_err:
                logger.debug(f"[{source_name}] 通知轮播顺序就绪失败: {gate_err}")
            # /ws/all 不含 CMT/NEA 等专用端点：后台冷启动补拉（不阻塞主循环）
            if str(data_source_type) in ("whews_all", "whews"):
                asyncio.create_task(
                    mgr._whews_bootstrap_dedicated_sources(adapter, source_name)
                )
        elif data_source_type == "jian_all":
            msg_type = ""
            if isinstance(data, dict):
                msg_type = str(data.get("type", "")).strip().lower()
            if isinstance(data, dict) and msg_type == "all":
                logger.info(f"[{source_name}] 收到 Jian Project 聚合快照")
                all_parsed_data = await asyncio.to_thread(adapter.parse_all_sources, data)
            elif isinstance(data, list):
                logger.info(f"[{source_name}] 收到 Jian Project 批量帧，共 {len(data)} 条")
                all_parsed_data = await asyncio.to_thread(adapter.parse_all_sources, data)
            elif isinstance(data, dict) and msg_type.endswith("_response"):
                all_parsed_data = await asyncio.to_thread(adapter.parse_all_sources, data)
            else:
                one = await asyncio.to_thread(adapter.parse, data)
                all_parsed_data = [one] if one else []
            _emit_bulk_parse_status(mgr, all_parsed_data, source_name)
            for parsed_data in _apply_bulk_dispatch_limit(all_parsed_data):
                if parsed_data:
                    actual_source = mgr._get_source_name_from_data(
                        parsed_data, source_name
                    )
                    _dispatch_parsed_message(
                        mgr, parsed_data, actual_source, source_name
                    )
            # 首连聚合快照入队后再放行轮播，避免辅助源先到抢先上屏
            if isinstance(data, dict) and msg_type == "all":
                try:
                    mgr.message_callback(
                        "__order_gate__",
                        {"_order_gate": "jian_snapshot"},
                    )
                except Exception as gate_err:
                    logger.debug(f"[{source_name}] 通知轮播顺序就绪失败: {gate_err}")
        elif data_source_type == "capqht_all":
            msg_type = ""
            if isinstance(data, dict):
                msg_type = str(data.get("type", "")).strip().lower()
            if isinstance(data, dict) and msg_type == "all":
                logger.info(f"[{source_name}] 收到 CAPQHT 聚合快照")
                all_parsed_data = await asyncio.to_thread(adapter.parse_all_sources, data)
            elif isinstance(data, list):
                logger.info(f"[{source_name}] 收到 CAPQHT 批量帧，共 {len(data)} 条")
                all_parsed_data = await asyncio.to_thread(adapter.parse_all_sources, data)
            else:
                one = await asyncio.to_thread(adapter.parse, data)
                all_parsed_data = [one] if one else []
            _emit_bulk_parse_status(mgr, all_parsed_data, source_name)
            for parsed_data in _apply_bulk_dispatch_limit(all_parsed_data):
                if parsed_data:
                    actual_source = mgr._get_source_name_from_data(
                        parsed_data, source_name
                    )
                    _dispatch_parsed_message(
                        mgr, parsed_data, actual_source, source_name
                    )
            if isinstance(data, dict) and msg_type == "all":
                try:
                    mgr.message_callback(
                        "__order_gate__",
                        {"_order_gate": "capqht_snapshot"},
                    )
                except Exception as gate_err:
                    logger.debug(f"[{source_name}] 通知轮播顺序就绪失败: {gate_err}")
        else:
            # 普通解析（包括 update 类型、NIED、P2PQuake、自定义源）
            if is_custom_data_source_url(url, cfg) and hasattr(adapter, "parse_all"):
                all_parsed = await asyncio.to_thread(adapter.parse_all, data)
                if not all_parsed:
                    logger.debug(f"[{source_name}] 数据无效或被过滤")
                    return
                for parsed_data in all_parsed:
                    if not parsed_data:
                        continue
                    pt = parsed_data.get("source_type", "") or "custom"
                    actual_source = pt if pt not in ("", "custom") else source_name
                    _dispatch_parsed_message(
                        mgr, parsed_data, actual_source, source_name
                    )
                return

            parsed = await asyncio.to_thread(adapter.parse, data)
            suppress_tts = False
            if isinstance(parsed, list):
                batch = [item for item in parsed if isinstance(item, dict) and item]
                if isinstance(data, dict):
                    list_type = str(data.get("type") or "").strip().lower()
                    if list_type in (
                        "cmtlist_response",
                        "initial_all",
                    ):
                        suppress_tts = True
                if batch and suppress_tts:
                    logger.info(
                        f"[{source_name}] 收到列表响应，共 {len(batch)} 条"
                    )
                    _emit_bulk_parse_status(mgr, batch, source_name)
                    batch = _apply_bulk_dispatch_limit(batch)
            elif isinstance(parsed, dict):
                batch = [parsed]
            else:
                batch = []
            if not batch:
                if mgr._is_eqsc_url(url):
                    raw_type = ""
                    if isinstance(data, dict):
                        raw_type = str(data.get("type") or data.get("Type") or "")
                    logger.debug(
                        f"[{source_name}] 数据无效或被过滤"
                        f"（type={raw_type or '?'} len={len(message) if isinstance(message, str) else 'n/a'}）"
                    )
                else:
                    logger.debug(f"[{source_name}] 数据无效或被过滤")
                return
            for parsed_data in batch:
                if suppress_tts:
                    parsed_data["_suppress_tts"] = True
                # EQSC 烈度列表：详情失败则丢弃薄事件，不入队
                if (
                    parsed_data.get("eqsc_need_intensity_detail")
                    and parsed_data.get("event_id")
                ):
                    from adapters.eqsc_adapter import EqscAdapter
                    if isinstance(adapter, EqscAdapter):
                        ws_cfg = Config().ws_config
                        login_key = (
                            getattr(ws_cfg, "eqsc_login_token", "") or ""
                        ).strip()
                        refresh = (
                            getattr(ws_cfg, "eqsc_refresh_token", "") or ""
                        ).strip()
                        refresh_exp = float(
                            getattr(ws_cfg, "eqsc_refresh_expire_at", 0) or 0
                        )
                        detail = None
                        if login_key or refresh:
                            detail = await asyncio.to_thread(
                                adapter.fetch_intensity_detail,
                                str(parsed_data.get("event_id")),
                                login_key,
                                12.0,
                                persisted_refresh=refresh,
                                persisted_refresh_expire_at=refresh_exp,
                            )
                        if detail:
                            parsed_data = detail
                        else:
                            logger.debug(
                                f"[{source_name}] EQSC CENC IR 详情失败，丢弃列表摘要"
                            )
                            parsed_data = None
                if not parsed_data:
                    continue
                # Wolfx / P2PQuake / EMSC / Nowquake / EQSC / PancakesAPI：用 parsed_data 的 source_type
                pt = parsed_data.get('source_type', '')
                direct_sources = WOLFX_DIRECT_SOURCE_TYPES + (
                    'p2pquake',
                    'p2pquake_tsunami',
                    'emsc',
                    'cenc-ir',
                )
                from adapters.eqsc_adapter import EQSC_DIRECT_SOURCE_TYPES
                from adapters.pancakes_api_adapter import PANCAKES_DIRECT_SOURCE_TYPES
                if pt and (
                    pt in direct_sources
                    or pt in EQSC_DIRECT_SOURCE_TYPES
                    or pt in PANCAKES_DIRECT_SOURCE_TYPES
                ):
                    actual_source = pt
                elif parsed_data.get("whews") and pt:
                    actual_source = mgr._get_source_name_from_data(parsed_data, source_name)
                elif parsed_data.get("jian") and pt:
                    actual_source = mgr._get_source_name_from_data(parsed_data, source_name)
                    actual_source = mgr._get_source_name_from_data(parsed_data, source_name)
                elif parsed_data.get("pancakes") and pt:
                    actual_source = pt
                elif isinstance(data, dict) and data.get('type') == 'update':
                    actual_source = mgr._get_source_name_from_data(parsed_data, source_name)
                else:
                    actual_source = source_name
                _dispatch_parsed_message(mgr, parsed_data, actual_source, source_name)
    except Exception as e:
        logger.error(f"[{source_name}] 处理消息时出错: {e}", exc_info=True)
    

def wolfx_message_is_query_response_frame(mgr, message: str, adapter: Any) -> bool:
    """
    判断是否为 Wolfx 查询对应的业务回包（非心跳/控制帧，且为 EEW JSON 或适配器可解析为预警）。
    """
    if not message or not message.strip():
        return False
    t = message.strip().lower()
    if t in ("heartbeat", "ping", "pong"):
        return False
    try:
        data = json.loads(message)
    except json.JSONDecodeError:
        try:
            data = json.loads(mgr._sanitize_json_text(message))
        except (json.JSONDecodeError, ValueError, TypeError):
            return False
    if not isinstance(data, dict):
        return False
    msg_type = str(data.get("type", "")).strip().lower()
    if msg_type in ("heartbeat", "ping", "pong", ""):
        return False
    if int(data.get("code") or 0) == 555:
        return False
    if msg_type in WOLFX_EEW_JSON_TYPES or msg_type in WOLFX_LIST_JSON_TYPES:
        return True
    try:
        return adapter.parse(data) is not None
    except Exception:
        return False


async def wolfx_run_staggered_queries(mgr, websocket: Any, url: str, source_name: str, adapter: Any, commands: tuple[str, ...], ) -> None:
    """逐条发送 Wolfx 查询指令：每条发送后轮询 recv，直到收到业务 EEW 或超时，再间隔 1s 发下一条。"""
    n = len(commands)
    for idx, cmd in enumerate(commands):
        try:
            await websocket.send(cmd)
        except Exception as e:
            logger.warning(f"[{source_name}] 发送 Wolfx 查询指令失败({cmd}): {e}")
            if idx < n - 1:
                await asyncio.sleep(WOLFX_QUERY_STAGGER_INTERVAL_SEC)
            continue
        logger.info(f"[{source_name}] 已发送 Wolfx 查询指令: {cmd}")
        deadline = time.monotonic() + WOLFX_QUERY_RESPONSE_DEADLINE_SEC
        got_business = False
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            recv_timeout = min(WOLFX_QUERY_RECV_CHUNK_SEC, max(0.05, remaining))
            try:
                raw = await asyncio.wait_for(websocket.recv(), timeout=recv_timeout)
            except asyncio.TimeoutError:
                continue
            msg_str = mgr._wolfx_normalize_recv_text(raw)
            looks = mgr._wolfx_message_is_query_response_frame(msg_str, adapter)
            await mgr._process_message(msg_str, adapter, source_name, url)
            if looks:
                got_business = True
                break
        if not got_business:
            logger.warning(
                f"[{source_name}] 查询指令 {cmd!r} 在等待业务回包时超时"
                f"（{WOLFX_QUERY_RESPONSE_DEADLINE_SEC:g}s），继续下一条"
            )
        if idx < n - 1:
            await asyncio.sleep(WOLFX_QUERY_STAGGER_INTERVAL_SEC)
    
