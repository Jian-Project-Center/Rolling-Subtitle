#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TTS 播报文案生成。"""
from __future__ import annotations

import re
from typing import Any, Dict

_SOURCE_NAME_MAP = {
    "cea": "中国地震预警网",
    "cea-pr": "省级地震局",
    "cwa-eew": "台湾中央气象局",
    "jma": "日本气象厅",
    "sa": "美国ShakeAlert",
    "kma-eew": "韩国气象厅",
    "wolfx_jma_eew": "日本气象厅",
    "wolfx_sc_eew": "四川省地震局",
    "wolfx_fj_eew": "福建省地震局",
    "wolfx_cenc_eew": "中国地震台网",
    "eqsc_jma_eew": "日本气象厅",
    "eqsc_cea": "中国地震预警网",
    "eqsc_cea_pr": "省级地震局",
    "eqsc_cwa_eew": "台湾中央气象局",
}


def _strip_brackets(text: str) -> str:
    """去掉文本外层【】或 [] 括号。"""
    t = (text or "").strip()
    while len(t) >= 2 and t.startswith("【") and t.endswith("】"):
        t = t[1:-1].strip()
    while len(t) >= 2 and t.startswith("[") and t.endswith("]"):
        t = t[1:-1].strip()
    return t

def _sanitize_place_name(place_name: str) -> str:
    """清理地名中的括号与多余空白，空值时返回「未知地点」。"""
    text = (place_name or "").strip()
    if not text:
        return "未知地点"
    text = re.sub(r"[【】\[\]()（）｜|]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or "未知地点"

def _safe_float(value: Any, default: float = 0.0) -> float:
    """安全转换为浮点数。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default

def _cea_pr_org_for_tts(province: str) -> str:
    """将省级名称格式化为 TTS 可读机构名（如「四川省地震局」）。"""
    p = (province or "").strip()
    if not p:
        return "省级地震局"
    if p.endswith("地震局"):
        return p
    for suffix in ("省", "市", "壮族自治区", "回族自治区", "维吾尔自治区", "自治区"):
        if p.endswith(suffix):
            return f"{p}地震局"
    if p in ("北京", "上海", "天津", "重庆"):
        return f"{p}市地震局"
    if p in ("北京市", "上海市", "天津市", "重庆市"):
        return f"{p}地震局"
    autonomous_short = {
        "内蒙古": "内蒙古自治区",
        "广西": "广西壮族自治区",
        "西藏": "西藏自治区",
        "宁夏": "宁夏回族自治区",
        "新疆": "新疆维吾尔自治区",
    }
    if p in autonomous_short:
        return f"{autonomous_short[p]}地震局"
    return f"{p}省地震局"

def _warning_org_for_tts(data: Dict[str, Any]) -> str:
    """预警机构名（无方括号），对齐字幕格式。"""
    source_type = (data.get("source_type") or "").strip()
    organization = (data.get("organization") or "").strip()
    province = (data.get("province") or "").strip()
    info_type = (data.get("info_type") or "").strip()

    if source_type == "jma":
        warn_area_type = (data.get("warn_area_type") or info_type or "").strip()
        if warn_area_type:
            return f"日本气象厅 {warn_area_type}".strip()
        return "日本气象厅"
    if source_type == "wolfx_jma_eew":
        warn_area_type = (data.get("warn_area_type") or "").strip()
        if warn_area_type:
            return f"Wolfx 緊急地震速報 {warn_area_type}"
        return "Wolfx 緊急地震速報"
    if source_type == "cea-pr" and province:
        return _cea_pr_org_for_tts(province)
    if organization:
        if "地震预警" in organization or "地震情报" in organization:
            return _strip_brackets(organization)
        if organization.endswith("地震预警网"):
            return organization
        if organization.endswith("预警"):
            return organization
        return f"{organization}地震预警"

    default_org = _SOURCE_NAME_MAP.get(source_type, "地震预警")
    return default_org

def _cenc_determination_label(data: Dict[str, Any]) -> str:
    """从 info_type / raw_data 解析 CENC 测定类型（自动测定或正式测定）。"""
    candidates = [
        data.get("info_type"),
        data.get("infoTypeName"),
    ]
    raw = data.get("raw_data")
    if isinstance(raw, dict):
        candidates.append(raw.get("infoTypeName"))
    for item in candidates:
        clean = _strip_brackets(str(item or "").strip())
        if "正式测定" in clean:
            return "正式测定"
        if "自动测定" in clean:
            return "自动测定"
    return ""

def _report_org_for_tts(data: Dict[str, Any]) -> str:
    """速报机构名（无方括号）。"""
    organization = (data.get("organization") or "").strip()
    info_type = (data.get("info_type") or "").strip()
    source_type = (data.get("source_type") or "").strip()
    if organization == "香港天文台":
        return "香港天文台"
    if organization == "美国地质调查局":
        return "美国地质调查局"
    if (
        organization == "中国地震台网中心自动测定/正式测定"
        or source_type == "cenc"
    ):
        det = _cenc_determination_label(data) or _cenc_determination_label(
            {"info_type": info_type}
        )
        if det:
            return f"中国地震台网中心{det}"
        return "中国地震台网中心"
    if organization:
        if "地震信息" in organization or "地震情报" in organization or "海啸" in organization:
            return _strip_brackets(organization)
        return f"{organization}地震信息"
    return "地震信息"

def _format_shock_time_for_tts(shock_time: str) -> str:
    """将发震时间格式化为 TTS 中文读法（年月日时分秒）。"""
    if not shock_time or not str(shock_time).strip():
        return ""
    try:
        from utils import timezone_utils

        dt = timezone_utils.parse_display_time(str(shock_time).strip())
        if dt is None:
            return str(shock_time).strip()
        if sys.platform == "win32":
            return (
                f"{dt.year}年{dt.month}月{dt.day}日"
                f"{dt.hour}时{dt.minute}分{dt.second}秒"
            )
        return dt.strftime("%Y年%-m月%-d日%-H时%-M分%-S秒")
    except Exception:
        return str(shock_time).strip()

def _warning_updates_part(data: Dict[str, Any]) -> str:
    """生成预警报数片段（第 N 报 / 最终报），无报数时返回空串。"""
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
        return ""
    is_final = bool(data.get("final", False))
    if is_final and source_type in ("jma", "wolfx_jma_eew", "wolfx_fj_eew", "eqsc_jma_eew"):
        return "最终报"
    return f"第{updates}报"

def build_warning_tts_script(parsed_data: Dict[str, Any], config: Any = None) -> str:
    """
    预警 TTS：机构 第N报，地点发生X.X级地震
    示例：中国地震预警网 第1报，四川某地发生5.2级地震
    """
    _ = config
    pd = parsed_data or {}
    org = _warning_org_for_tts(pd)
    updates_part = _warning_updates_part(pd)
    place = _sanitize_place_name(str(pd.get("place_name") or ""))
    magnitude = _safe_float(pd.get("magnitude"), 0.0)

    if place and magnitude > 0:
        body = f"{place}发生{magnitude:.1f}级地震"
    elif place:
        body = f"{place}发生地震"
    elif magnitude > 0:
        body = f"发生{magnitude:.1f}级地震"
    else:
        body = "发生地震"

    if updates_part:
        return f"{org} {updates_part}，{body}"
    return f"{org}，{body}"

def build_report_tts_script(parsed_data: Dict[str, Any], config: Any = None) -> str:
    """
    速报 TTS：机构，时间，地点发生X.X级地震，震源深度X公里
    """
    _ = config
    pd = parsed_data or {}
    org = _report_org_for_tts(pd)
    shock_time = _format_shock_time_for_tts(str(pd.get("shock_time") or ""))
    place = _sanitize_place_name(str(pd.get("place_name") or ""))
    magnitude = _safe_float(pd.get("magnitude"), 0.0)
    # 上游缺失或不合法时不播深度（勿默认 10km）；0 表示极浅，保留
    depth_part = ""
    depth_value = pd.get("depth")
    if depth_value is not None:
        depth = _safe_float(depth_value, -1.0)
        if depth >= 0:
            depth_part = f"，震源深度{int(round(depth, 0))}公里"

    if place and magnitude > 0:
        body = f"{place}发生{magnitude:.1f}级地震{depth_part}"
    elif place:
        body = f"{place}发生地震{depth_part}"
    elif magnitude > 0:
        body = f"发生{magnitude:.1f}级地震{depth_part}"
    else:
        body = f"发生地震{depth_part}"

    if shock_time:
        return f"{org}，{shock_time}，{body}"
    return f"{org}，{body}"

def sanitize_display_text(text: str, config: Any = None) -> str:
    """将滚动字幕显示文本清理为 TTS 可读脚本（与屏幕一致，仅做空白/括号/长度处理）。"""
    t = (text or "").replace("\n", " ").replace("\r", " ").strip()
    if not t:
        return ""
    t = re.sub(r"【([^】]+)】", r"\1，", t)
    t = re.sub(r"\[([^\]]+)\]", r"\1，", t)
    t = re.sub(r"\s+", " ", t).strip("，, ")
    return t

def build_tts_script(
    parsed_data: Dict[str, Any],
    config: Any = None,
    message_type: str = "warning",
) -> str:
    """按消息类型生成 TTS 脚本。"""
    mt = (message_type or "warning").strip().lower()
    if mt == "report":
        return build_report_tts_script(parsed_data, config)
    return build_warning_tts_script(parsed_data, config)

