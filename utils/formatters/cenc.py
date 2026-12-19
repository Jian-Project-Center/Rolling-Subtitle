#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CENC / 烈度速报相关字幕句式与测定类型。"""
from __future__ import annotations

import re
import sys
from typing import Any, Dict, Optional

from utils.logger import get_logger
from utils import timezone_utils

logger = get_logger()

def _shock_time_to_cmt_display(shock_time: str):
    """将 shock_time（YYYY-MM-DD HH:mm:ss）转为 CMT 展示格式：YYYY年M月D日HH:mm:ss。"""
    if not shock_time or not shock_time.strip():
        return shock_time or ""
    dt = timezone_utils.parse_display_time(shock_time.strip())
    if dt is None:
        return shock_time
    return dt.strftime("%Y年%-m月%-d日%H:%M:%S") if sys.platform != "win32" else f"{dt.year}年{dt.month}月{dt.day}日{dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}"

def _parse_depth_with_error(depth_str: str):
    """解析 depth 字符串如 '612(+/- 8)'，返回 (主值km, 误差km或None)。"""
    if not depth_str:
        return (10.0, None)
    s = depth_str.strip()
    main_match = re.match(r'^([\d.]+)', s)
    main_km = float(main_match.group(1)) if main_match else 10.0
    err_match = re.search(r'[+＋]\s*/\s*-\s*([\d.]+)', s)
    err_km = float(err_match.group(1)) if err_match else None
    return (main_km, err_km)

def _csis_roman_intensity(value: Any):
    """仪器烈度四舍五入为 CSIS 罗马数字（NowQuake 文档建议）。"""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return ""
    if v < 0:
        return ""
    n = int(round(v))
    romans = {
        1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI",
        7: "VII", 8: "VIII", 9: "IX", 10: "X", 11: "XI", 12: "XII",
    }
    if n <= 0:
        return "I"
    return romans.get(min(n, 12), str(n))

def _is_cenc_report_source(source_type: str, organization: str = ""):
    """CENC 速报（不含烈度速报 / 矩张量）。"""
    st = (source_type or "").strip().lower()
    if st in ("cenc", "wolfx_cenc", "eqsc_cenc"):
        return True
    org = (organization or "").strip()
    return org == "中国地震台网中心自动测定/正式测定" or (
        "中国地震台网中心" in org
        and "烈度" not in org
        and "矩" not in org
        and ("自动" in org or "正式" in org or "Wolfx" in org or "EQSC" in org)
    )

def _resolve_cenc_determination(data: Dict[str, Any]):
    """
    CENC 仅两种标头：正式测定 / 自动测定。
    优先 infoTypeName / type / info_type，其次事件 id 后缀 _M/_A。
    """
    raw = data.get("raw_data") if isinstance(data.get("raw_data"), dict) else {}
    candidates: list = [
        data.get("info_type"),
        data.get("infoTypeName"),
        raw.get("infoTypeName"),
        raw.get("info_type"),
        raw.get("type"),
        data.get("type"),
    ]
    for cand in candidates:
        if cand is None or isinstance(cand, (dict, list)):
            continue
        clean = str(cand).strip().strip("[]")
        if not clean:
            continue
        low = clean.lower()
        if "正式" in clean or low in (
            "reviewed",
            "manual",
            "confirmed",
            "final",
            "m",
        ):
            return "正式测定"
        if "自动" in clean or low in (
            "automatic",
            "auto",
            "preliminary",
            "auto_determined",
            "a",
        ):
            return "自动测定"

    # 事件 id：…_M 正式 / …_A 自动（含基座后带后缀）
    eid = str(data.get("event_id") or raw.get("id") or raw.get("eventId") or "").strip()
    if re.search(r"_M(?:\b|$)", eid) or eid.endswith("_M"):
        return "正式测定"
    if re.search(r"_A(?:\b|$)", eid) or eid.endswith("_A"):
        return "自动测定"

    # isAuto / automatic 布尔
    for key in ("isAuto", "is_auto", "automatic", "auto"):
        for src in (data, raw):
            if not isinstance(src, dict) or key not in src:
                continue
            val = src.get(key)
            if val is True or str(val).strip().lower() in ("1", "true", "yes"):
                return "自动测定"
            if val is False or str(val).strip().lower() in ("0", "false", "no"):
                return "正式测定"

    # 无法区分时：有测定类速报默认按正式测定展示（不再用「地震信息」）
    return "正式测定"

def format_cenc_ir_message(proc, data: Dict[str, Any]):
    """
    CENC 烈度速报（cenc-ir）：对齐 PySide6 版显示文案。
    格式：标头 + 时间地点震级 + 烈度文本摘要 + 最大PGA/PGV。
    """
    org = (data.get('organization') or '中国地震台网中心烈度速报').strip()
    t = (data.get('shock_time') or '').strip()
    place = (data.get('place_name') or '').strip()
    mag = proc._safe_float(data.get('magnitude', 0), 0.0)
    raw_text = (data.get('cenc_ir_intensity_info_text') or '').strip()
    if not raw_text and data.get('raw_data'):
        raw = data.get('raw_data') or {}
        if isinstance(raw, dict):
            raw_text = (raw.get('intensity_info_text') or '').strip()

    # 清理常见脏字符与换行；与 PySide6 版保持一致
    body = raw_text.replace('\ufeff', '').replace('\r', '').replace('\n', '')
    body = re.sub(r'\s+', ' ', body).strip()
    body = re.sub(r"基于\s*'([^']+)'", r"基于《\1》", body, count=1)
    if "《" not in body[:24]:
        body = re.sub(r"基于\s*\u2018([^\u2019]+)\u2019", r"基于《\1》", body, count=1)
    body = body.replace(",", "，")
    body = re.sub(r"(\d度)\.(\d)", r"\1。\2", body)
    body = re.sub(r"(平方千米)\.", r"\1。", body)

    instruments = data.get('cenc_ir_instrument_intensity_json')
    if instruments is None and data.get('raw_data'):
        raw = data.get('raw_data') or {}
        if isinstance(raw, dict):
            instruments = raw.get('instrument_intensity_json')
    max_pga = None
    max_pgv = None
    max_estimate_int = None
    max_estimate_place = ""
    station_count = 0
    if isinstance(instruments, list):
        for row in instruments:
            if not isinstance(row, dict):
                continue
            station_count += 1
            try:
                pga = float(row.get('PGA', row.get('pga', 0)) or 0)
                pgv = float(row.get('PGV', row.get('pgv', 0)) or 0)
            except (TypeError, ValueError):
                continue
            max_pga = pga if max_pga is None or pga > max_pga else max_pga
            max_pgv = pgv if max_pgv is None or pgv > max_pgv else max_pgv
            try:
                est_i = float(row.get('estimateInt', row.get('INT', row.get('int', 0))) or 0)
            except (TypeError, ValueError):
                est_i = None
            if est_i is not None and (max_estimate_int is None or est_i > max_estimate_int):
                max_estimate_int = est_i
                province = str(row.get('Province') or '').strip()
                city = str(row.get('City') or '').strip()
                county = str(row.get('County') or '').strip()
                town = str(row.get('Town') or '').strip()
                if not (province or city or county or town):
                    loc = row.get('location_name')
                    if isinstance(loc, dict):
                        province = str(loc.get('province') or '').strip()
                        city = str(loc.get('city') or '').strip()
                        county = str(loc.get('county') or '').strip()
                        town = str(loc.get('town') or '').strip()
                name_parts = [x for x in (province, city, county, town) if x]
                max_estimate_place = "".join(name_parts) if name_parts else ""

    mag_str = f"{mag:.1f}".rstrip('0').rstrip('.') if mag else "0"
    parts = [f"【{org}】"]
    if t:
        parts.append(t)
    parts.append(" ，" if t else "，")
    if place:
        parts.append(place)
    parts.append(f"发生{mag_str}级地震")
    obs_max = data.get("max_intensity")
    if obs_max is None:
        obs_max = data.get("maxIntensity")
    if obs_max is None and max_estimate_int is not None:
        obs_max = max_estimate_int
    roman = proc._csis_roman_intensity(obs_max) if obs_max is not None else ""
    obs_phrase = f"本次事件观测到的最大仪器烈度{roman}" if roman else ""

    if not body:
        # 当数据源未给 intensity_info_text 时，基于台站烈度自动补全摘要
        auto_bits = []
        if station_count > 0:
            auto_bits.append(f"共接入{station_count}个台站烈度样本")
        if obs_phrase:
            auto_bits.append(obs_phrase)
        if max_estimate_place:
            auto_bits.append(f"代表区域{max_estimate_place}")
        if auto_bits:
            body = "，".join(auto_bits)
        else:
            body = "台站烈度数据已接收"
    elif obs_phrase and obs_phrase not in body:
        # 官方 info 多为等震线推测文案；按文档另行标注观测最大仪器烈度
        if body.endswith(("。", "！", "？", ".", "!", "?")):
            body = f"{body}{obs_phrase}"
        else:
            body = f"{body}。{obs_phrase}"

    if body:
        parts.append("，")
        parts.append(body)
    tail_bits = []
    if max_pga is not None:
        tail_bits.append(f"最大PGA {max_pga:g}")
    if max_pgv is not None:
        tail_bits.append(f"最大PGV {max_pgv:g}")
    if tail_bits:
        if parts and not str(parts[-1]).endswith(('。', '！', '？')):
            parts.append("。")
        parts.append(" ".join(tail_bits))
    out = "".join(parts)
    if not out.endswith(('。', '！', '？')):
        out += "。"
    return out

