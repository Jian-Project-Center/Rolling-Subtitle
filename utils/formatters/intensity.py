#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""震中烈度 / 震度区划等字幕附加行。"""
from __future__ import annotations

from typing import Any, Dict

from utils.logger import get_logger
from utils.epi_intensity_estimate import (
    SOURCE_NO_CHINA_EPI_ESTIMATE,
    SOURCE_JP_TW_REPORT_MAX_SHINDO,
)
from utils.jma_shindo import format_jma_intensity_areas_detail

logger = get_logger()

def _raw_or_data_has_epi_intensity_key(data: Dict[str, Any]):
    """是否存在报文自带的强度字段（含 Jian/CWA/JMA 的 intensity）。"""
    keys = (
        "intensity",
        "max_intensity",
        "epiIntensity",
        "epi_intensity",
        "MaxIntensity",
        "maxIntensity",
    )
    raw = data.get("raw_data")
    if isinstance(raw, dict) and any(k in raw for k in keys):
        return True
    return any(k in data for k in keys)

def _resolve_epi_intensity_value(data: Dict[str, Any]):
    """从解析结果或 raw_data 中提取震中烈度/震度数值。"""
    keys = (
        "intensity",
        "max_intensity",
        "epi_intensity",
        "epiIntensity",
        "MaxIntensity",
        "maxIntensity",
    )
    raw = data.get("raw_data")
    for k in keys:
        v = data.get(k)
        if v is None or isinstance(v, (dict, list)):
            continue
        if str(v).strip() != "":
            return v
    if isinstance(raw, dict):
        for k in keys:
            rv = raw.get(k)
            if rv is None or isinstance(rv, (dict, list)):
                continue
            if str(rv).strip() != "":
                return rv
    return None

def _append_epi_intensity_after_depth(proc, message_parts: list, data: Dict[str, Any], source_type: str,):
    """
    深度之后：仅当报文自带强度字段时追加；官方未提供则不写。
    - 日台情报（jma_eq/cwa/p2pquake 等）：「最大震度」
    - 日台 EEW：「预估最大震度」
    - 其它源：「最大烈度」
    """
    st = (source_type or "").strip().lower()
    if not proc._raw_or_data_has_epi_intensity_key(data):
        return
    epi_intensity = proc._resolve_epi_intensity_value(data)
    if epi_intensity is None:
        return
    es = str(epi_intensity).strip()
    if not es or es.lower() in ("0", "0.0", "null", "none"):
        return

    # 情报观测最大震度：沿用原文（避免 2 → 2.0）
    if st in SOURCE_JP_TW_REPORT_MAX_SHINDO:
        message_parts.append(f"，最大震度{es}")
        return

    if st in SOURCE_NO_CHINA_EPI_ESTIMATE:
        # EEW 预估震度（含 5弱/5強 等）
        message_parts.append(f"，预估最大震度{es}")
        return

    try:
        intensity_val = proc._safe_float(epi_intensity, float("nan"))
    except (ValueError, TypeError):
        intensity_val = float("nan")
    if intensity_val == intensity_val:  # 非 NaN：纯数值
        if intensity_val > 0:
            message_parts.append(f"，最大烈度{intensity_val:.1f}")
        # ≤0 为上游占位，不展示
        return
    # 非数值烈度（如 GlobalQuake MMI 罗马数字 I–XII）按原文展示
    message_parts.append(f"，最大烈度{es}")

def _append_jma_intensity_areas_detail(message_parts: list, data: Dict[str, Any], source_type: str,):
    """JMA 情报：最大震度后追加 intensityAreas 分区详情。"""
    st = (source_type or "").strip().lower()
    if st not in ("jma_eq", "wolfx_jma_eqlist", "eqsc_jma_report"):
        return
    areas = data.get("intensity_areas")
    if not isinstance(areas, list) or not areas:
        raw = data.get("raw_data")
        if isinstance(raw, dict):
            areas = raw.get("intensityAreas")
    detail = format_jma_intensity_areas_detail(areas)
    if detail:
        message_parts.append(f"。{detail}")

def _append_lg_intensity(message_parts: list, data: Dict[str, Any]):
    """追加长周期地震动阶级（含 Wolfx jma_eqlist 的 max_lpgm）。"""
    lg = str(data.get("lg_intensity") or "").strip()
    if not lg:
        raw = data.get("raw_data") if isinstance(data.get("raw_data"), dict) else {}
        lg = str(
            raw.get("lgIntensity") or raw.get("max_lpgm") or ""
        ).strip()
    # 0 为气象厅明确观测值，亦展示；空串/不明跳过
    if not lg or lg in ("不明",):
        return
    message_parts.append(f"，长周期地震动阶级{lg}")

def _append_wolfx_jma_accuracy_line(message_parts: list, data: Dict[str, Any], source_type: str,):
    """Wolfx JMA EEW：Accuracy 震中/深度/震级精度说明（新 JSON 格式）。"""
    if (source_type or "").strip().lower() != "wolfx_jma_eew":
        return
    ae = (data.get("wolfx_jma_accuracy_epicenter") or "").strip()
    ad = (data.get("wolfx_jma_accuracy_depth") or "").strip()
    am = (data.get("wolfx_jma_accuracy_magnitude") or "").strip()
    chunks: list[str] = []
    if ae:
        chunks.append(f"震中精度：{ae}")
    if ad:
        chunks.append(f"深度精度：{ad}")
    if am:
        chunks.append(f"震级精度：{am}")
    if not chunks:
        return
    message_parts.append("。" + "，".join(chunks) + "，")

