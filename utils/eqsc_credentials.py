#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EQSC（equake.top）鉴权凭证辅助。

流程（与官方文档一致）：
  equake.top/auth 邮件临时密钥（约 5 分钟、一次性）
  → RefreshToken（约 180 天，须本地持久化）
  → AccessToken（约 1 小时，WS/HTTP 使用）。

文档：https://equake.top/apidocs
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional, Tuple

import requests

from config import USER_AGENT
from utils.logger import get_logger

logger = get_logger()

EQSC_BASE_URL = "https://equake.top"
EQSC_WS_URL = "wss://equake.top/v1"
EQSC_CREATE_REFRESH_TOKEN_URL = f"{EQSC_BASE_URL}/createRefreshToken/v1"
EQSC_CREATE_ACCESS_TOKEN_URL = f"{EQSC_BASE_URL}/createAccessToken/v1"
EQSC_AUTH_PAGE = "https://equake.top/auth"

# AccessToken 默认约 3600s；提前刷新避免边界失效
_ACCESS_REFRESH_SKEW_SEC = 120
# RefreshToken 默认约 259200 分钟；本地缓存失败时再重新换取
_REFRESH_FALLBACK_TTL_SEC = 259200 * 60

_lock = threading.RLock()
# cache_key（优先 refresh / 临时密钥）-> 缓存
_cache: Dict[str, Dict[str, Any]] = {}


class _TokenFlight:
    """单次换票飞行：多路轮询共用同一 HTTP 结果，避免 stampede。"""

    __slots__ = ("event", "result")

    def __init__(self) -> None:
        self.event = threading.Event()
        self.result: Optional[Tuple[bool, str, str]] = None


_flights: Dict[str, _TokenFlight] = {}


def localize_eqsc_auth_message(msg: str) -> str:
    """将 EQSC 接口英文错误转为中文提示。"""
    raw = (msg or "").strip()
    low = raw.lower()
    if "invalid key" in low:
        return (
            "密钥无效或已用过（临时密钥约 5 分钟且仅一次有效）。"
            f"请到 {EQSC_AUTH_PAGE} 重新申请，点「连接」换取并保存长期 Token。"
        )
    if "too many" in low or "429" in low:
        return "请求过于频繁，请稍后再试。"
    if "unauthorized" in low or "401" in low:
        return "鉴权被拒绝，请重新申请临时密钥或检查长期 Token 是否失效。"
    return raw or "鉴权失败"


def format_eqsc_refresh_expire(expire_at: float) -> str:
    """把 refresh 过期时间格式化为本地日期文案。"""
    try:
        ts = float(expire_at or 0)
    except (TypeError, ValueError):
        return ""
    if ts <= 0:
        return ""
    try:
        return time.strftime("%Y-%m-%d", time.localtime(ts))
    except (OverflowError, OSError, ValueError):
        return ""


def _bearer_headers(token: str) -> Dict[str, str]:
    """构造 Bearer 鉴权头。"""
    return {
        "Authorization": f"Bearer {(token or '').strip()}",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }


def _parse_token_response(body: Any) -> Tuple[bool, str, str, int]:
    """
    解析 createRefreshToken / createAccessToken 响应。

    Returns:
        (ok, token, message, expires_hint)
        expires_hint：秒（Access）或分钟（Refresh，调用方自行换算）
    """
    if not isinstance(body, dict):
        return False, "", "响应格式无效", 0
    code = body.get("code")
    try:
        code_i = int(code)
    except (TypeError, ValueError):
        code_i = -1
    desc = str(body.get("description") or "").strip()
    token = str(body.get("token") or "").strip()
    if code_i != 0 or not token:
        return False, "", localize_eqsc_auth_message(desc or f"鉴权失败(code={code})"), 0
    expires = 0
    for key in ("expiresAfterSec", "expiresAfterMin"):
        if key in body:
            try:
                expires = int(body.get(key) or 0)
            except (TypeError, ValueError):
                expires = 0
            break
    return True, token, desc or "OK", expires


def create_refresh_token(login_key: str, timeout: float = 15.0) -> Tuple[bool, str, str, int]:
    """
    使用临时登录密钥换取 RefreshToken。

    Returns:
        (ok, refresh_token, message, expires_after_min)
    """
    key = (login_key or "").strip()
    if not key:
        return False, "", "请先填写 EQSC 临时登录密钥", 0
    try:
        resp = requests.get(
            EQSC_CREATE_REFRESH_TOKEN_URL,
            headers=_bearer_headers(key),
            timeout=timeout,
        )
        body = resp.json() if resp.content else {}
        ok, token, msg, expires = _parse_token_response(body)
        if not ok:
            return False, "", msg or f"HTTP {resp.status_code}", 0
        return True, token, msg, expires
    except Exception as e:
        logger.warning(f"[EQSC] 获取 RefreshToken 失败: {e}")
        return False, "", f"获取 RefreshToken 失败: {e}", 0


def create_access_token(refresh_token: str, timeout: float = 15.0) -> Tuple[bool, str, str, int]:
    """
    使用 RefreshToken 换取 AccessToken。

    Returns:
        (ok, access_token, message, expires_after_sec)
    """
    token = (refresh_token or "").strip()
    if not token:
        return False, "", "RefreshToken 为空", 0
    try:
        resp = requests.get(
            EQSC_CREATE_ACCESS_TOKEN_URL,
            headers=_bearer_headers(token),
            timeout=timeout,
        )
        body = resp.json() if resp.content else {}
        ok, access, msg, expires = _parse_token_response(body)
        if not ok:
            return False, "", msg or f"HTTP {resp.status_code}", 0
        return True, access, msg, expires
    except Exception as e:
        logger.warning(f"[EQSC] 获取 AccessToken 失败: {e}")
        return False, "", f"获取 AccessToken 失败: {e}", 0


def invalidate_eqsc_token_cache(cache_key: Optional[str] = None) -> None:
    """清除指定键（或全部）的本地 Token 缓存。"""
    with _lock:
        if cache_key is None:
            _cache.clear()
            return
        _cache.pop((cache_key or "").strip(), None)


def seed_eqsc_refresh_cache(
    refresh: str,
    expire_at: float = 0.0,
    *,
    cache_key: str = "",
) -> str:
    """把已持久化的 RefreshToken 写入进程内缓存，返回 cache_key。"""
    rt = (refresh or "").strip()
    if not rt:
        return ""
    key = (cache_key or rt).strip()
    with _lock:
        entry = dict(_cache.get(key) or {})
        entry["refresh_token"] = rt
        entry["refresh_expire_at"] = float(expire_at or 0) or (
            time.time() + _REFRESH_FALLBACK_TTL_SEC
        )
        entry.setdefault("access_token", "")
        entry.setdefault("access_expire_at", 0.0)
        _cache[key] = entry
    return key


def peek_eqsc_refresh_bundle(cache_key: str = "") -> Tuple[str, float]:
    """读取缓存中的 RefreshToken 与过期时刻。"""
    with _lock:
        if cache_key:
            entry = _cache.get((cache_key or "").strip())
            if entry and entry.get("refresh_token"):
                return (
                    str(entry["refresh_token"]),
                    float(entry.get("refresh_expire_at") or 0),
                )
        for entry in _cache.values():
            if entry.get("refresh_token"):
                return (
                    str(entry["refresh_token"]),
                    float(entry.get("refresh_expire_at") or 0),
                )
    return "", 0.0


def _cached_access_if_valid(
    key: str, *, force_refresh: bool
) -> Optional[Tuple[bool, str, str]]:
    """锁内：若缓存 AccessToken 仍可用则返回结果，否则 None。"""
    if force_refresh:
        return None
    now = time.time()
    entry = _cache.get(key)
    if (
        entry
        and entry.get("access_token")
        and float(entry.get("access_expire_at") or 0) > now + 5
    ):
        return True, str(entry["access_token"]), "OK(cached)"
    return None


def _store_bundle(
    cache_key: str,
    *,
    refresh: str,
    refresh_expire_at: float,
    access: str,
    access_ttl: float,
) -> None:
    with _lock:
        _cache[cache_key] = {
            "refresh_token": refresh,
            "refresh_expire_at": refresh_expire_at,
            "access_token": access,
            "access_expire_at": time.time() + access_ttl,
        }


def _fetch_and_cache_access_token(
    cache_key: str,
    *,
    login_key: str = "",
    seed_refresh: str = "",
    seed_expire_at: float = 0.0,
    force_new_refresh: bool = False,
    timeout: float = 15.0,
) -> Tuple[bool, str, str]:
    """执行 临时密钥→Refresh→Access 或 Refresh→Access（调用方负责 single-flight）。"""
    now = time.time()
    lk = (login_key or "").strip()
    with _lock:
        entry = _cache.get(cache_key) or {}
        refresh = str(entry.get("refresh_token") or seed_refresh or "").strip()
        refresh_expire_at = float(
            entry.get("refresh_expire_at") or seed_expire_at or 0
        )
        need_new_refresh = bool(
            force_new_refresh
            or not refresh
            or (refresh_expire_at and refresh_expire_at <= now + 60)
        )

    if need_new_refresh:
        if not lk:
            if refresh:
                # 仅有长期 Token 但标记需换新：仍先试 Access；失败再提示重申临时密钥
                need_new_refresh = False
            else:
                return False, "", "请先填写 equake.top/auth 申请的临时密钥"
        if need_new_refresh:
            ok, refresh, msg, expires_min = create_refresh_token(lk, timeout=timeout)
            if not ok:
                return False, "", localize_eqsc_auth_message(msg)
            refresh_ttl = max(
                3600, int(expires_min or 0) * 60 or _REFRESH_FALLBACK_TTL_SEC
            )
            refresh_expire_at = now + refresh_ttl
            with _lock:
                _cache[cache_key] = {
                    "refresh_token": refresh,
                    "refresh_expire_at": refresh_expire_at,
                    "access_token": "",
                    "access_expire_at": 0.0,
                }

    ok, access, msg, expires_sec = create_access_token(refresh, timeout=timeout)
    if not ok:
        # Refresh 可能已失效：有临时密钥则再换一次；否则提示重申
        if lk:
            ok2, refresh2, msg2, expires_min2 = create_refresh_token(lk, timeout=timeout)
            if not ok2:
                return False, "", localize_eqsc_auth_message(msg or msg2)
            ok3, access, msg3, expires_sec = create_access_token(
                refresh2, timeout=timeout
            )
            if not ok3:
                return False, "", localize_eqsc_auth_message(msg3)
            refresh = refresh2
            refresh_ttl = max(
                3600, int(expires_min2 or 0) * 60 or _REFRESH_FALLBACK_TTL_SEC
            )
            refresh_expire_at = time.time() + refresh_ttl
            msg = msg3
        else:
            return (
                False,
                "",
                localize_eqsc_auth_message(msg)
                if msg
                else (
                    "长期 Token 已失效。请到 equake.top/auth 重新申请临时密钥，"
                    "点「连接」换取新的长期 Token。"
                ),
            )

    access_ttl = max(60, int(expires_sec or 3600) - _ACCESS_REFRESH_SKEW_SEC)
    _store_bundle(
        cache_key,
        refresh=refresh,
        refresh_expire_at=refresh_expire_at
        or (time.time() + _REFRESH_FALLBACK_TTL_SEC),
        access=access,
        access_ttl=float(access_ttl),
    )
    return True, access, msg or "OK"


def get_eqsc_access_token(
    login_key: str = "",
    *,
    persisted_refresh: str = "",
    persisted_refresh_expire_at: float = 0.0,
    force_refresh: bool = False,
    timeout: float = 15.0,
) -> Tuple[bool, str, str]:
    """
    获取可用 AccessToken。

    优先使用已持久化的 RefreshToken；仅在强制换新或缺失时用临时登录密钥。

    Returns:
        (ok, access_token, message)
    """
    lk = (login_key or "").strip()
    rt = (persisted_refresh or "").strip()
    if not rt and not lk:
        return (
            False,
            "",
            "请先填写 equake.top/auth 申请的临时密钥，或确认已保存长期 Token",
        )

    if rt:
        cache_key = seed_eqsc_refresh_cache(
            rt, persisted_refresh_expire_at, cache_key=rt
        )
    else:
        cache_key = lk

    # 仅当提供了临时密钥时才允许强制重新 createRefreshToken
    force_new = bool(force_refresh and lk)

    wait_timeout = max(5.0, float(timeout) + 10.0)
    while True:
        with _lock:
            cached = _cached_access_if_valid(cache_key, force_refresh=force_new)
            if cached is not None:
                return cached
            flight = _flights.get(cache_key)
            if flight is None:
                flight = _TokenFlight()
                _flights[cache_key] = flight
                leader = True
            else:
                leader = False

        if not leader:
            if not flight.event.wait(timeout=wait_timeout):
                return False, "", "等待鉴权超时"
            if flight.result is not None:
                return flight.result
            force_new = False
            continue

        try:
            result = _fetch_and_cache_access_token(
                cache_key,
                login_key=lk,
                seed_refresh=rt,
                seed_expire_at=float(persisted_refresh_expire_at or 0),
                force_new_refresh=force_new,
                timeout=timeout,
            )
            if not result[0]:
                result = (False, "", localize_eqsc_auth_message(result[2]))
            flight.result = result
            return result
        except Exception as e:
            result = (False, "", f"鉴权异常: {e}")
            flight.result = result
            logger.warning(f"[EQSC] AccessToken single-flight 异常: {e}")
            return result
        finally:
            with _lock:
                if _flights.get(cache_key) is flight:
                    _flights.pop(cache_key, None)
            flight.event.set()


def warm_eqsc_access_token(
    login_key: str = "",
    *,
    persisted_refresh: str = "",
    persisted_refresh_expire_at: float = 0.0,
    timeout: float = 15.0,
) -> Tuple[bool, str]:
    """启用 EQSC 时预热 AccessToken。"""
    ok, _token, msg = get_eqsc_access_token(
        login_key,
        persisted_refresh=persisted_refresh,
        persisted_refresh_expire_at=persisted_refresh_expire_at,
        timeout=timeout,
    )
    return ok, msg or ("OK" if ok else "鉴权失败")


def eqsc_auth_headers(
    login_key: str = "",
    *,
    persisted_refresh: str = "",
    persisted_refresh_expire_at: float = 0.0,
) -> Tuple[bool, Dict[str, str], str]:
    """构造带 AccessToken 的 HTTP 请求头。"""
    ok, token, msg = get_eqsc_access_token(
        login_key,
        persisted_refresh=persisted_refresh,
        persisted_refresh_expire_at=persisted_refresh_expire_at,
    )
    if not ok:
        return False, {}, msg
    return True, _bearer_headers(token), msg


def test_eqsc_auth(
    login_key: str = "",
    *,
    persisted_refresh: str = "",
    persisted_refresh_expire_at: float = 0.0,
    timeout: float = 15.0,
) -> Tuple[bool, str, str, float]:
    """
    设置页「连接」：用临时密钥换 RefreshToken（并验证可换 Access），或验证已保存 Refresh。

    Returns:
        (ok, message, refresh_token, refresh_expire_at)
    """
    lk = (login_key or "").strip()
    rt = (persisted_refresh or "").strip()

    if lk:
        invalidate_eqsc_token_cache(lk)
        if rt:
            invalidate_eqsc_token_cache(rt)
        ok, _access, msg = get_eqsc_access_token(
            lk,
            force_refresh=True,
            timeout=timeout,
        )
        if not ok:
            return False, msg or "鉴权失败", "", 0.0
        refresh, exp = peek_eqsc_refresh_bundle(lk)
        if not refresh:
            refresh, exp = peek_eqsc_refresh_bundle()
        if not refresh:
            return False, "未返回长期 Token", "", 0.0
        date_s = format_eqsc_refresh_expire(exp)
        suffix = f"，约有效至 {date_s}" if date_s else "（约 180 天）"
        return True, f"鉴权成功，已换取并保存长期 Token{suffix}", refresh, exp

    if not rt:
        return False, "请先粘贴 equake.top/auth 邮件中的临时密钥", "", 0.0

    invalidate_eqsc_token_cache(rt)
    seed_eqsc_refresh_cache(rt, persisted_refresh_expire_at, cache_key=rt)
    ok, _access, msg = get_eqsc_access_token(
        "",
        persisted_refresh=rt,
        persisted_refresh_expire_at=persisted_refresh_expire_at,
        force_refresh=False,
        timeout=timeout,
    )
    if not ok:
        return False, msg or "鉴权失败", "", 0.0
    refresh, exp = peek_eqsc_refresh_bundle(rt)
    if not refresh:
        refresh, exp = rt, float(persisted_refresh_expire_at or 0)
    date_s = format_eqsc_refresh_expire(exp)
    if date_s:
        return True, f"长期 Token 有效（约至 {date_s}）", refresh, exp
    return True, "长期 Token 有效", refresh, exp


# WebSocket/HTTP scope 名（与 API URL 主干一致）
EQSC_ALL_SCOPES: Tuple[str, ...] = (
    "jma_eew",
    "eewCEA",
    "eewPRCEA",
    "eewCWA",
    "jma_report",
    "jma_tsunami",
    "eqlistCENC",
    "listIntensityReportCENC",
    "intensityReportCENC",
    "eqlistCWA",
    "eqlistHKO",
    "eqlistUSGS",
    "eqlistEMSC",
    "typhoonNMC",
    "volcanoJMA",
)

# scope -> MessageConfig 解析开关字段
EQSC_SCOPE_FLAG_FIELD: Dict[str, str] = {
    "jma_eew": "eqsc_parse_jma_eew",
    "eewCEA": "eqsc_parse_cea",
    "eewPRCEA": "eqsc_parse_cea_pr",
    "eewCWA": "eqsc_parse_cwa_eew",
    "jma_report": "eqsc_parse_jma_report",
    "jma_tsunami": "eqsc_parse_jma_tsunami",
    "eqlistCENC": "eqsc_parse_cenc",
    "listIntensityReportCENC": "eqsc_parse_cenc_ir",
    "intensityReportCENC": "eqsc_parse_cenc_ir",
    "eqlistCWA": "eqsc_parse_cwa",
    "eqlistHKO": "eqsc_parse_hko",
    "eqlistUSGS": "eqsc_parse_usgs",
    "eqlistEMSC": "eqsc_parse_emsc",
    "typhoonNMC": "eqsc_parse_typhoon",
    "volcanoJMA": "eqsc_parse_volcano",
}


def build_eqsc_scopes(enabled_parse_flags: Dict[str, bool]) -> list:
    """
    根据解析开关构造 WebSocket scopes 列表。

    enabled_parse_flags 键为 eqsc_parse_* 字段名。
    全部开启时返回 ["ALL"]。
    """
    selected = []
    # 订阅用 scope：与服务端 ALL 展开一致，烈度用 intensityReportCENC（非 list*）
    subscribe_scopes = [s for s in EQSC_ALL_SCOPES if s != "listIntensityReportCENC"]
    for scope in subscribe_scopes:
        flag = EQSC_SCOPE_FLAG_FIELD.get(scope)
        if flag and bool(enabled_parse_flags.get(flag, True)):
            selected.append(scope)
    if not selected:
        return []
    if len(selected) >= len(subscribe_scopes):
        return ["ALL"]
    return selected


def build_authenticate_message(
    access_token: str,
    scopes,
    *,
    include_training: bool = False,
) -> str:
    """构造 EQSC WebSocket authenticate JSON（文档：wss://equake.top/v1）。"""
    import json

    if isinstance(scopes, str):
        scopes_list = [s.strip() for s in scopes.split(",") if s.strip()] or ["ALL"]
    elif isinstance(scopes, (list, tuple)):
        scopes_list = [str(s).strip() for s in scopes if str(s).strip()] or ["ALL"]
    else:
        scopes_list = ["ALL"]
    payload = {
        "type": "authenticate",
        "data": {
            "accessToken": (access_token or "").strip(),
            "scopes": scopes_list,
        },
    }
    # include_training 保留参数兼容旧调用；新协议示例未使用该字段
    _ = include_training
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


# 兼容旧名
def build_respond_authentication_message(
    access_token: str,
    scopes,
    *,
    include_training: bool = False,
) -> str:
    """兼容旧调用名，实际发送 authenticate。"""
    return build_authenticate_message(
        access_token, scopes, include_training=include_training
    )


def build_request_data_message(data_type: str) -> str:
    """构造 EQSC WebSocket request_data（鉴权通过后拉取最新一条）。"""
    import json

    return json.dumps(
        {
            "type": "request_data",
            "data": str(data_type or "").strip(),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def normalize_eqsc_request_scopes(scopes, *, skip_types=None) -> list:
    """
    将鉴权结果 / 订阅 scopes 规范为可 request_data 的类型列表。

    - 展开 ALL 为 EQSC_ALL_SCOPES
    - WebSocket 侧烈度用 intensityReportCENC（勿用 listIntensityReportCENC，服务端会报 Unsupported）
    - 跳过 *_xml 原始包与已知不支持类型
    """
    raw: list = []
    if isinstance(scopes, str):
        raw = [s.strip() for s in scopes.split(",") if s.strip()]
    elif isinstance(scopes, (list, tuple)):
        raw = [str(s).strip() for s in scopes if str(s).strip()]

    skip = {str(x).strip() for x in (skip_types or []) if str(x).strip()}
    # 列表摘要名仅用于 HTTP；WS request_data 须用 intensityReportCENC
    skip.add("listIntensityReportCENC")

    expand_all = (not raw) or any(s.upper() == "ALL" for s in raw)
    if expand_all:
        candidates = list(EQSC_ALL_SCOPES)
    else:
        candidates = []
        for s in raw:
            if s.upper() == "ALL":
                continue
            if s.lower().endswith("_xml"):
                continue
            if s == "listIntensityReportCENC":
                s = "intensityReportCENC"
            candidates.append(s)

    out: list = []
    seen = set()
    for s in candidates:
        if not s or s in seen or s in skip:
            continue
        if s == "listIntensityReportCENC":
            continue
        seen.add(s)
        out.append(s)
    return out
