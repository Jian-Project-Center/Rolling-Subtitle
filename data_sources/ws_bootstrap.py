#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WebSocket 建连附属：P2P 首拉、EQSC/Whews/CAPQHT 鉴权与专用线引导。"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Dict, List, Optional, Tuple

import requests
import websockets

from config import (
    Config,
    EQSC_WS_URL,
    is_capqht_all_url,
    WHEWS_WS_URLS,
    is_whews_url,
    is_whews_dedicated_endpoint,
    is_whews_cea_endpoint,
    WHEWS_HOSTS,
    whews_ws_url,
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
    is_capqht_url,
    CAPQHT_HTTP_ALL_URL,
    PANCAKES_WS_ALL_URL,
    NOWQUAKE_CENCINT_WSS_URL,
    is_custom_data_source_url,
)
from utils.logger import get_logger
from data_sources.ws_constants import P2PQUAKE_HISTORY_URL, P2PQUAKE_WSS_URL
from data_sources.ws_helpers import (
    _apply_bulk_dispatch_limit,
    _dispatch_parsed_message,
    _emit_bulk_parse_status,
)

logger = get_logger()

# 换票 / WebSocket 鉴权失败后的冷却，避免 1008 后每 2s 狂重连
_EQSC_AUTH_FAIL_COOLDOWN_SEC = 120.0


def eqsc_cred_fingerprint(ws_cfg: Any = None) -> Tuple[str, str, float]:
    """EQSC 凭证指纹：临时密钥 + RefreshToken + 过期时间。"""
    cfg = ws_cfg if ws_cfg is not None else Config().ws_config
    return (
        (getattr(cfg, "eqsc_login_token", "") or "").strip(),
        (getattr(cfg, "eqsc_refresh_token", "") or "").strip(),
        float(getattr(cfg, "eqsc_refresh_expire_at", 0) or 0),
    )


def set_eqsc_auth_block(mgr, url: str, msg: str = "") -> None:
    """记录 EQSC 鉴权失败冷却（凭证不变则暂缓重连）。"""
    block = getattr(mgr, "_eqsc_auth_block", None)
    if block is None:
        mgr._eqsc_auth_block = {}
        block = mgr._eqsc_auth_block
    block[url] = {
        "until": time.time() + _EQSC_AUTH_FAIL_COOLDOWN_SEC,
        "fp": eqsc_cred_fingerprint(),
        "msg": (msg or "").strip(),
    }


def clear_eqsc_auth_block(mgr, url: str = "") -> None:
    """清除 EQSC 鉴权冷却；url 为空则清空全部。"""
    block = getattr(mgr, "_eqsc_auth_block", None)
    if not block:
        return
    if url:
        block.pop(url, None)
    else:
        block.clear()


def classify_startup_group(mgr, url: str) -> str:
    """
    启动分组：
    1) whews
    2) p2pquake(wss)
    3) wolfx(all_eew)
    4) eqsc
    5) 其他
    """
    normalized_url = (url or "").strip().lower().rstrip("/")
    if is_whews_url(url or ""):
        return "whews"
    if "sismotide.top" in normalized_url or "jianproject.cloud" in normalized_url or "jian://" in normalized_url:
        return "jian"
    if "capquake.top" in normalized_url or "capqht://" in normalized_url:
        return "capqht"
    if "p2pquake" in normalized_url:
        return "p2pquake"
    if "wolfx.jp" in normalized_url:
        return "wolfx"
    if normalized_url == EQSC_WS_URL.strip().lower().rstrip("/"):
        return "eqsc"
    if normalized_url == PANCAKES_WS_ALL_URL.strip().lower().rstrip("/"):
        return "pancakes"
    if is_custom_data_source_url(url or ""):
        return "other"
    if (
        normalized_url == NOWQUAKE_CENCINT_WSS_URL.strip().lower().rstrip("/")
        or "api-cencint-public.nowquake.cn" in normalized_url
    ):
        return "other"
    return "other"
    

async def fetch_p2p_initial_http(mgr, config: Config):
    """
    在启用 P2PQuake WebSocket 时，启动阶段先通过 HTTP 拉取一次最新地震与海啸情报。
    """
    try:
        logger.info("P2PQuake WSS 启动前，先通过 HTTP 拉取一次最新地震/海啸情报（聚合 551/552）")

        async def _fetch_history():
            """异步拉取 P2PQuake 历史 HTTP 接口并逐条解析推送。"""
            def _request():
                """在线程池中执行同步 HTTP GET 请求。"""
                try:
                    resp = requests.get(
                        P2PQUAKE_HISTORY_URL,
                        timeout=10,
                        proxies={"http": None, "https": None},
                    )
                    resp.raise_for_status()
                    return resp.json()
                except Exception as e:
                    logger.error(f"[p2pquake] 启动前 HTTP 获取地震/海啸情报失败: {e}")
                    return None

            data = await asyncio.to_thread(_request)
            if not data:
                return
            if not isinstance(data, list):
                logger.error(f"[p2pquake] 启动前 HTTP 返回数据格式错误，期望 list，实际 {type(data)}")
                return
            if not data:
                logger.info("[p2pquake] 启动前 HTTP 无返回记录")
                return

            from adapters.p2pquake_adapter import P2PQuakeAdapter
            from adapters.p2pquake_tsunami_adapter import P2PQuakeTsunamiAdapter
            eq_adapter = P2PQuakeAdapter("p2pquake", P2PQUAKE_HISTORY_URL)
            tsu_adapter = P2PQuakeTsunamiAdapter("p2pquake_tsunami", P2PQUAKE_HISTORY_URL)
            eq_count = 0
            tsu_count = 0

            msg_cfg = config.message_config
            parse_551 = getattr(msg_cfg, "p2pquake_parse_551", False)
            parse_552 = getattr(msg_cfg, "p2pquake_parse_552", True)
            for item in data:
                if not isinstance(item, dict):
                    continue
                code_raw = item.get("code")
                try:
                    code = int(code_raw) if code_raw is not None else None
                except (TypeError, ValueError):
                    code = None
                if code == 551:
                    if not parse_551:
                        continue
                    try:
                        parsed = eq_adapter._parse_single_item(item)
                    except Exception as e:
                        logger.error(f"[p2pquake] 启动前 HTTP 解析地震情报单条失败: {e}", exc_info=True)
                        continue
                    if parsed:
                        parsed["_suppress_tts"] = True
                        mgr.message_callback("p2pquake", parsed)
                        eq_count += 1
                elif code == 552:
                    if not parse_552:
                        continue
                    try:
                        parsed = tsu_adapter.parse_single_item(item)
                    except Exception as e:
                        logger.error(f"[p2pquake_tsunami] 启动前 HTTP 解析海啸情报单条失败: {e}", exc_info=True)
                        continue
                    if parsed:
                        parsed["_suppress_tts"] = True
                        mgr.message_callback("p2pquake_tsunami", parsed)
                        tsu_count += 1
            logger.info(
                f"[p2pquake] 启动前 HTTP 推送 {eq_count} 条地震情报, "
                f"{tsu_count} 条海啸情报；"
                "后续由 WSS 长连接接收实时更新"
            )

        await _fetch_history()
    except Exception as e:
        logger.error(f"P2PQuake 启动前 HTTP 拉取阶段异常: {e}", exc_info=True)


async def maybe_send_eqsc_auth(mgr, websocket: Any, url: str, source_name: str) -> None:
    """EQSC 建连后发送 authenticate（AccessToken + scopes 数组）。"""
    if not mgr._is_eqsc_url(url):
        return
    try:
        from utils.eqsc_credentials import (
            get_eqsc_access_token,
            build_eqsc_scopes,
            build_respond_authentication_message,
            peek_eqsc_refresh_bundle,
        )

        cfg = Config()
        ws_cfg = cfg.ws_config
        login = (getattr(ws_cfg, "eqsc_login_token", "") or "").strip()
        refresh = (getattr(ws_cfg, "eqsc_refresh_token", "") or "").strip()
        refresh_exp = float(getattr(ws_cfg, "eqsc_refresh_expire_at", 0) or 0)
        if not login and not refresh:
            fail_msg = "未填写登录密钥或长期 Token"
            mgr._eqsc_auth_status[url] = ("failed", fail_msg)
            logger.warning(f"[{source_name}] EQSC 凭证为空，无法鉴权")
            set_eqsc_auth_block(mgr, url, fail_msg)
            try:
                await websocket.close(code=1008, reason="eqsc credentials empty")
            except Exception:
                pass
            return
        mgr._eqsc_auth_status[url] = ("pending", "正在换取 AccessToken…")
        ok, token, msg = await asyncio.to_thread(
            get_eqsc_access_token,
            login,
            persisted_refresh=refresh,
            persisted_refresh_expire_at=refresh_exp,
        )
        if not ok or not token:
            fail_msg = msg or "换取 AccessToken 失败"
            mgr._eqsc_auth_status[url] = ("failed", fail_msg)
            logger.error(f"[{source_name}] EQSC 换取 AccessToken 失败: {fail_msg}")
            # 一次性临时密钥已作废：清掉避免反复 createRefreshToken
            low = fail_msg.lower()
            if login and ("invalid key" in low or "无效或已用过" in fail_msg):
                ws_cfg.eqsc_login_token = ""
                try:
                    cfg.save_config()
                except Exception:
                    pass
            set_eqsc_auth_block(mgr, url, fail_msg)
            try:
                await websocket.close(code=1008, reason="eqsc access token failed")
            except Exception:
                pass
            return
        # 换票成功后持久化 RefreshToken，并清空已用过的临时密钥
        new_rt, new_exp = peek_eqsc_refresh_bundle(refresh or login)
        if not new_rt:
            new_rt, new_exp = peek_eqsc_refresh_bundle()
        if new_rt:
            changed = (
                new_rt != refresh
                or float(new_exp or 0) != refresh_exp
                or bool(login)
            )
            ws_cfg.eqsc_refresh_token = new_rt
            ws_cfg.eqsc_refresh_expire_at = float(new_exp or 0)
            ws_cfg.eqsc_login_token = ""
            if changed:
                try:
                    cfg.save_config()
                except Exception:
                    pass
        clear_eqsc_auth_block(mgr, url)
        mc = cfg.message_config
        flags = {
            "eqsc_parse_jma_eew": bool(getattr(mc, "eqsc_parse_jma_eew", True)),
            "eqsc_parse_cea": bool(getattr(mc, "eqsc_parse_cea", True)),
            "eqsc_parse_cea_pr": bool(getattr(mc, "eqsc_parse_cea_pr", True)),
            "eqsc_parse_cwa_eew": bool(getattr(mc, "eqsc_parse_cwa_eew", True)),
            "eqsc_parse_jma_report": bool(getattr(mc, "eqsc_parse_jma_report", True)),
            "eqsc_parse_jma_tsunami": bool(getattr(mc, "eqsc_parse_jma_tsunami", True)),
            "eqsc_parse_cenc": bool(getattr(mc, "eqsc_parse_cenc", True)),
            "eqsc_parse_cenc_ir": bool(getattr(mc, "eqsc_parse_cenc_ir", True)),
            "eqsc_parse_cwa": bool(getattr(mc, "eqsc_parse_cwa", True)),
            "eqsc_parse_hko": bool(getattr(mc, "eqsc_parse_hko", True)),
            "eqsc_parse_usgs": bool(getattr(mc, "eqsc_parse_usgs", True)),
            "eqsc_parse_emsc": bool(getattr(mc, "eqsc_parse_emsc", True)),
            "eqsc_parse_typhoon": bool(getattr(mc, "eqsc_parse_typhoon", True)),
            "eqsc_parse_volcano": bool(getattr(mc, "eqsc_parse_volcano", False)),
        }
        scopes = build_eqsc_scopes(flags) or ["ALL"]
        if getattr(mgr, "_eqsc_auth_scopes", None) is None:
            mgr._eqsc_auth_scopes = {}
        mgr._eqsc_auth_scopes[url] = list(scopes)
        payload = build_respond_authentication_message(token, scopes, include_training=False)
        await websocket.send(payload)
        mgr._eqsc_auth_status[url] = ("pending", f"已发送鉴权（scopes={scopes}）")
        logger.info(f"[{source_name}] 已发送 EQSC authenticate scopes={scopes}")
    except Exception as e:
        mgr._eqsc_auth_status[url] = ("failed", str(e))
        logger.warning(f"[{source_name}] 发送 EQSC 鉴权失败: {e}")
        set_eqsc_auth_block(mgr, url, str(e))
        try:
            await websocket.close(code=1008, reason="eqsc auth exception")
        except Exception:
            pass


# 鉴权成功后错峰 request_data，避免首包打满
_EQSC_REQUEST_DATA_STAGGER_SEC = 1.0


async def eqsc_run_staggered_request_data(
    mgr,
    websocket: Any,
    url: str,
    source_name: str,
    scopes: List[str],
) -> None:
    """鉴权通过后按 scopes 逐条 request_data 拉取最新数据（响应走主 recv 循环）。"""
    from utils.eqsc_credentials import (
        build_request_data_message,
        normalize_eqsc_request_scopes,
    )

    skip = getattr(mgr, "_eqsc_unsupported_types", None) or set()
    types = normalize_eqsc_request_scopes(scopes, skip_types=skip)
    if not types:
        logger.debug(f"[{source_name}] EQSC 无可 request_data 的 scopes，跳过首拉")
        return
    logger.info(
        f"[{source_name}] 鉴权成功，开始错峰 request_data（{len(types)} 项，间隔 "
        f"{_EQSC_REQUEST_DATA_STAGGER_SEC:g}s）"
    )
    for idx, data_type in enumerate(types):
        if not mgr._running:
            break
        if mgr.connections.get(url) is not websocket:
            break
        try:
            mgr._eqsc_last_request_type = data_type
            await websocket.send(build_request_data_message(data_type))
            logger.info(f"[{source_name}] 已发送 EQSC request_data: {data_type}")
        except Exception as e:
            logger.warning(f"[{source_name}] 发送 EQSC request_data({data_type}) 失败: {e}")
            break
        if idx < len(types) - 1:
            await asyncio.sleep(_EQSC_REQUEST_DATA_STAGGER_SEC)


def _cancel_eqsc_bootstrap(mgr, url: str) -> None:
    """取消进行中的 EQSC request_data 首拉任务。"""
    tasks = getattr(mgr, "_eqsc_bootstrap_tasks", None)
    if not tasks:
        return
    task = tasks.pop(url, None)
    if task is not None and not task.done():
        task.cancel()


def _start_eqsc_bootstrap(
    mgr,
    websocket: Any,
    url: str,
    source_name: str,
    scopes: List[str],
) -> None:
    """启动鉴权后 request_data 首拉（不阻塞主收包循环）。"""
    _cancel_eqsc_bootstrap(mgr, url)
    if getattr(mgr, "_eqsc_bootstrap_tasks", None) is None:
        mgr._eqsc_bootstrap_tasks = {}
    task = asyncio.create_task(
        eqsc_run_staggered_request_data(mgr, websocket, url, source_name, scopes)
    )
    mgr._eqsc_bootstrap_tasks[url] = task

    def _done(t: asyncio.Task) -> None:
        try:
            t.result()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"[{source_name}] EQSC request_data 首拉结束异常: {e}")
        store = getattr(mgr, "_eqsc_bootstrap_tasks", None) or {}
        if store.get(url) is t:
            store.pop(url, None)

    task.add_done_callback(_done)


async def handle_eqsc_control(mgr, *, websocket: Any, url: str, source_name: str, data: Dict[str, Any], msg_type: str, ) -> None:
    """处理 EQSC 控制帧：request_authentication / authentication_result / error。"""
    if msg_type == "request_authentication":
        logger.info(f"[{source_name}] 收到 EQSC request_authentication，重新发送鉴权")
        await mgr._maybe_send_eqsc_auth(websocket, url, source_name)
        return
    if msg_type == "error":
        payload = data.get("data") if isinstance(data.get("data"), dict) else data
        if not isinstance(payload, dict):
            payload = {}
        desc = str(
            payload.get("description") or payload.get("message") or payload.get("msg") or ""
        ).strip()
        disconnect = bool(payload.get("disconnect"))
        action = str(payload.get("suggestedAction") or "").strip().lower()
        logger.warning(
            f"[{source_name}] EQSC error: {desc or data}"
            f"（disconnect={disconnect}, suggestedAction={action or '-'}）"
        )
        low_desc = desc.lower()
        # request_data 类型不被支持：记入黑名单并正常重连，勿当鉴权失败冷却
        if "unsupported content" in low_desc or "unsupported" in low_desc:
            bad = str(getattr(mgr, "_eqsc_last_request_type", "") or "").strip()
            if bad:
                store = getattr(mgr, "_eqsc_unsupported_types", None)
                if store is None:
                    mgr._eqsc_unsupported_types = set()
                    store = mgr._eqsc_unsupported_types
                store.add(bad)
                logger.warning(
                    f"[{source_name}] 已跳过后续 request_data 类型: {bad}"
                )
            _cancel_eqsc_bootstrap(mgr, url)
            clear_eqsc_auth_block(mgr, url)
            if disconnect or action == "reconnect":
                try:
                    await websocket.close(
                        code=1000, reason=(desc or "unsupported content")[:120]
                    )
                except Exception:
                    pass
            return
        if disconnect or action == "reconnect":
            # 仅鉴权类错误才拉长冷却；其它错误按普通重连
            if any(
                k in low_desc
                for k in ("auth", "token", "signature", "unauthorized", "invalid key")
            ):
                set_eqsc_auth_block(mgr, url, desc or "服务端要求重连")
            else:
                clear_eqsc_auth_block(mgr, url)
            _cancel_eqsc_bootstrap(mgr, url)
            try:
                await websocket.close(code=1008, reason=(desc or "eqsc error")[:120])
            except Exception:
                pass
        return
    # authentication_result：data 可能为 dict / bool / "200" / "ok"
    raw_payload = data.get("data", data)
    ok = False
    detail = ""
    result_scopes: List[str] = []
    if isinstance(raw_payload, bool):
        ok = bool(raw_payload)
        detail = "true" if raw_payload else "false"
    elif isinstance(raw_payload, (int, float)):
        ok = int(raw_payload) in (0, 1, 200)
        detail = f"code={raw_payload}"
    elif isinstance(raw_payload, str):
        low_p = raw_payload.strip().lower()
        ok = low_p in ("1", "true", "ok", "success", "yes", "200", "0")
        detail = raw_payload.strip()
    elif isinstance(raw_payload, dict):
        payload = raw_payload
        detail = str(
            payload.get("message")
            or payload.get("msg")
            or payload.get("error")
            or payload.get("reason")
            or ""
        ).strip()
        code = payload.get("code")
        # 新文档：code=0 表示鉴权成功
        if code is not None:
            try:
                ok = int(code) == 0
            except (TypeError, ValueError):
                ok = str(code).strip().lower() in ("0", "200", "ok")
            if not detail:
                detail = f"code={code}"
        else:
            for key in ("success", "ok", "authenticated", "result", "status"):
                if key in payload:
                    val = payload.get(key)
                    if isinstance(val, bool):
                        ok = val
                    else:
                        ok = str(val).strip().lower() in (
                            "1", "true", "ok", "success", "yes", "200", "0",
                        )
                    break
        raw_scopes = payload.get("scopes")
        if isinstance(raw_scopes, (list, tuple)):
            result_scopes = [str(s).strip() for s in raw_scopes if str(s).strip()]
        elif isinstance(raw_scopes, str) and raw_scopes.strip():
            result_scopes = [raw_scopes.strip()]
    if ok:
        clear_eqsc_auth_block(mgr, url)
        mgr._eqsc_auth_status[url] = ("ok", detail or "WebSocket 鉴权成功")
        logger.info(f"[{source_name}] EQSC authentication_result 成功: {detail or 'ok'}")
        if result_scopes:
            logger.info(f"[{source_name}] EQSC 实际订阅 scopes={result_scopes}")
        bootstrap_scopes = result_scopes or list(
            (getattr(mgr, "_eqsc_auth_scopes", None) or {}).get(url) or []
        )
        _start_eqsc_bootstrap(mgr, websocket, url, source_name, bootstrap_scopes)
    else:
        fail_msg = detail or "WebSocket 鉴权失败"
        mgr._eqsc_auth_status[url] = ("failed", fail_msg)
        logger.warning(f"[{source_name}] EQSC authentication_result 失败: {detail or data}")
        set_eqsc_auth_block(mgr, url, fail_msg)
        _cancel_eqsc_bootstrap(mgr, url)
        try:
            await websocket.close(code=1008, reason="eqsc authentication_result failed")
        except Exception:
            pass


async def send_whews_cea_app_auth(mgr, url: str, source_name: str) -> bool:
    """向 CEA 端点发送 appId/appSecret 鉴权帧。"""
    websocket = mgr.connections.get(url)
    if websocket is None:
        return False
    cfg = Config().ws_config
    try:
        from utils.whews_cea_builtin import apply_builtin_whews_cea_credentials

        apply_builtin_whews_cea_credentials(cfg)
    except Exception:
        pass
    app_id = (getattr(cfg, "whews_cea_app_id", "") or "").strip()
    app_secret = (getattr(cfg, "whews_cea_app_secret", "") or "").strip()
    if not app_id or not app_secret:
        mgr._whews_cea_auth_status[url] = (
            "failed",
            "未配置 CEA AppId/AppSecret",
        )
        logger.warning(f"[{source_name}] CEA 需要 App 鉴权但未配置凭证")
        return False
    payload = {
        "type": "auth",
        "data": {"appId": app_id, "appSecret": app_secret},
    }
    try:
        mgr._whews_cea_awaiting_auth[url] = True
        mgr._whews_cea_auth_status[url] = ("pending", "正在进行 CEA App 鉴权…")
        await websocket.send(json.dumps(payload, ensure_ascii=False))
        logger.info(f"[{source_name}] 已发送 CEA App 鉴权 (cea_all)")
        return True
    except Exception as e:
        mgr._whews_cea_awaiting_auth.pop(url, None)
        mgr._whews_cea_auth_status[url] = ("failed", f"发送 App 鉴权失败: {e}")
        logger.warning(f"[{source_name}] 发送 CEA App 鉴权失败: {e}")
        return False


async def handle_whews_cea_control(mgr, url: str, source_name: str, data: Dict[str, Any] ) -> None:
    """处理 Whews CEA 的 hello / auth_ok / auth_fail / error。"""
    msg_type = str(data.get("type", "")).strip().lower()
    payload = data.get("data") if isinstance(data.get("data"), dict) else {}

    if msg_type == "hello":
        # 公开版已取消 CEA/CEA-PR 二次 App 鉴权；仅记录状态
        mgr._whews_cea_auth_status[url] = ("ok", "无需 App 鉴权（已取消二次鉴权）")
        return

    if msg_type == "auth_ok":
        mgr._whews_cea_awaiting_auth.pop(url, None)
        access_token = str(payload.get("accessToken") or "").strip()
        if access_token:
            mgr._whews_cea_access_token[url] = access_token
        expires_in = payload.get("expiresIn", 600)
        try:
            expires_in_i = int(expires_in)
        except (TypeError, ValueError):
            expires_in_i = 600
        mgr._whews_cea_auth_status[url] = (
            "ok",
            f"CEA App 鉴权成功（约 {expires_in_i}s 有效）",
        )
        logger.info(f"[{source_name}] CEA App 鉴权成功, expiresIn={expires_in_i}")
        mgr._schedule_whews_cea_refresh(url, source_name, expires_in_i)
        return

    if msg_type == "auth_fail":
        mgr._whews_cea_awaiting_auth.pop(url, None)
        mgr._cancel_whews_cea_refresh(url)
        mgr._whews_cea_access_token.pop(url, None)
        code = str(payload.get("code") or "").strip()
        message = str(payload.get("message") or "鉴权失败").strip()
        detail = f"{code}: {message}" if code else message
        mgr._whews_cea_auth_status[url] = ("failed", detail)
        logger.warning(f"[{source_name}] CEA App 鉴权失败: {detail}")
        return

    if msg_type == "error":
        # 鉴权相关错误（如 auth_timeout）反映到状态行
        code = str(payload.get("code") or data.get("code") or "").strip()
        message = str(
            payload.get("message") or data.get("message") or "服务端错误"
        ).strip()
        detail = f"{code}: {message}" if code else message
        if mgr._whews_cea_awaiting_auth.get(url) or is_whews_cea_endpoint(url or ""):
            mgr._whews_cea_awaiting_auth.pop(url, None)
            mgr._cancel_whews_cea_refresh(url)
            mgr._whews_cea_auth_status[url] = ("failed", detail)
            logger.warning(f"[{source_name}] CEA 控制错误: {detail}")
        else:
            logger.warning(f"[{source_name}] Whews 错误: {detail}")
        return


async def capqht_bootstrap_http_all(mgr, adapter: Any, source_name: str):
    """CAPQHT 建连后拉取 HTTP /v3/all 并下发（抑制 TTS），再放行轮播门控。"""
    try:
        from adapters.capqht_adapter import CapqhtAdapter

        if not isinstance(adapter, CapqhtAdapter):
            return
        all_parsed = await asyncio.to_thread(adapter.fetch_http_all, CAPQHT_HTTP_ALL_URL)
        if not all_parsed:
            # 无数据也放行门控，避免一直卡在加载提示
            try:
                mgr.message_callback(
                    "__order_gate__",
                    {"_order_gate": "capqht_snapshot"},
                )
            except Exception:
                pass
            return
        _emit_bulk_parse_status(mgr, all_parsed, source_name)
        for parsed_data in _apply_bulk_dispatch_limit(all_parsed):
            if not parsed_data:
                continue
            parsed_data["_suppress_tts"] = True
            actual_source = mgr._get_source_name_from_data(parsed_data, source_name)
            _dispatch_parsed_message(mgr, parsed_data, actual_source, source_name)
        try:
            mgr.message_callback(
                "__order_gate__",
                {"_order_gate": "capqht_snapshot"},
            )
        except Exception as gate_err:
            logger.debug(f"[{source_name}] CAPQHT 快照门控通知失败: {gate_err}")
    except Exception as e:
        logger.warning(f"[{source_name}] CAPQHT HTTP 冷启动异常: {e}")


async def whews_bootstrap_dedicated_sources(mgr, all_adapter: Any, source_name: str ) -> None:
    """
    Whews /ws/all 不含 CMT / NEA / cenc_int / cheji 等专用端点。
    对已勾选解析的源各连一次专用 WS，取首帧补「已解析」与可选上屏。
    """
    try:
        from adapters.whews_adapter import (
            WHEWS_DEDICATED_BOOTSTRAP_PATHS,
            WhewsAdapter,
            resolve_whews_internal_source,
        )
    except Exception as e:
        logger.debug(f"[{source_name}] Whews 专用端点冷启动导入失败: {e}")
        return
    try:
        cfg = Config()
        host = cfg.get_whews_host()
        enabled = set()
        if hasattr(all_adapter, "_enabled_internal_sources"):
            enabled = set(all_adapter._enabled_internal_sources() or set())
        paths: List[str] = []
        for path in WHEWS_DEDICATED_BOOTSTRAP_PATHS:
            internal = resolve_whews_internal_source(path) or path
            if internal in enabled:
                paths.append(path)
        if not paths:
            return
        logger.info(
            f"[{source_name}] Whews 专用端点冷启动：{', '.join(paths)}"
        )
        # 当前活动主机优先，失败再试另一台
        hosts: List[str] = [host] + [h for h in WHEWS_HOSTS if h != host]
        ok_n = 0
        for path in paths:
            if not mgr._running:
                break
            last_err: Optional[BaseException] = None
            got = False
            for try_host in hosts:
                url = whews_ws_url(path, try_host)
                try:
                    async with websockets.connect(
                        url,
                        open_timeout=10,
                        max_size=4 * 1024 * 1024,
                        ping_interval=20,
                        ping_timeout=20,
                    ) as ws:
                        raw = await asyncio.wait_for(ws.recv(), timeout=12)
                    if isinstance(raw, (bytes, bytearray)):
                        raw = raw.decode("utf-8", errors="replace")
                    data = json.loads(raw)
                    ded_adapter = WhewsAdapter(f"whews_{path}", url)
                    if hasattr(all_adapter, "_config"):
                        ded_adapter._config = all_adapter._config
                    parsed = await asyncio.to_thread(ded_adapter.parse, data)
                    if not parsed:
                        last_err = RuntimeError("首帧无法解析")
                        continue
                    parsed["_suppress_tts"] = True
                    # 先记设置页「已解析」，再视情况入队
                    status_msg = dict(parsed)
                    status_msg["_parse_status_only"] = True
                    actual = mgr._get_source_name_from_data(parsed, path)
                    try:
                        mgr.message_callback(actual, status_msg)
                    except Exception:
                        pass
                    _dispatch_parsed_message(mgr, parsed, actual, source_name)
                    ok_n += 1
                    got = True
                    if try_host != host:
                        logger.info(
                            f"[{source_name}] 专用端点 {path} 主站失败，已用备用 {try_host} 冷启动成功"
                        )
                    break
                except Exception as e:
                    last_err = e
                    continue
            if not got:
                logger.debug(
                    f"[{source_name}] 专用端点 {path} 冷启动失败: {last_err}"
                )
            await asyncio.sleep(0.35)
        if ok_n:
            logger.info(
                f"[{source_name}] Whews 专用端点冷启动完成：成功 {ok_n}/{len(paths)}"
            )
    except Exception as e:
        logger.warning(f"[{source_name}] Whews 专用端点冷启动异常: {e}")

