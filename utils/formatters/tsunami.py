#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""海啸等级色 / 气象预警色 / 海外海啸附加文案。"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from utils.logger import get_logger

logger = get_logger()

def _tsunami_overseas_extra_text(proc, data: Dict[str, Any]):
    """海外/Jian 海啸字幕附加文：优先真实摘要，跳过 WMO 产品码类 headline。"""
    def _is_product_code(text: str) -> bool:
        s = (text or "").strip()
        if not s:
            return True
        if re.fullmatch(r"\d{6,}", s):
            return True
        # WEAK53 / WECA42 / VTSE41 等
        if re.fullmatch(r"[A-Z]{3,6}\d{0,4}", s, flags=re.IGNORECASE):
            return True
        return False

    # 摘要优先（description / instruction），避免把产品码当正文
    for key in ("tsunami_description", "description", "tsunami_instruction"):
        raw = str(data.get(key) or "").strip()
        if not raw or _is_product_code(raw):
            continue
        first = re.split(r"(?<=[.!?。！？])\s+", raw, maxsplit=1)[0].strip()
        return proc._translate_text_if_needed(first)

    headline = str(data.get("tsunami_headline") or data.get("headline") or "").strip()
    if headline and not _is_product_code(headline):
        return proc._translate_text_if_needed(headline)

    title = str(data.get("tsunami_warning_title") or data.get("title") or "").strip()
    if title and not _is_product_code(title) and "·" in title:
        # CWA「海嘯警報 · 地点」类标题：级别段可作补充
        left = title.split("·", 1)[0].strip()
        if left:
            return proc._translate_text_if_needed(left)
    return ""

def _get_tsunami_level_color(proc, parsed_data: Dict[str, Any]):
    """海啸级别着色：NMEFC 色级 / 海外英文级 / JMA 警报种类；信息级返回 None。"""
    raw_en = (parsed_data.get("tsunami_level_raw") or "").strip()
    raw_level = (
        parsed_data.get("tsunami_warning_level")
        or parsed_data.get("tsunami_level")
        or raw_en
        or ""
    ).strip()
    if not raw_level and not raw_en:
        return None
    key_en = re.sub(r"[\s_\-]+", "", raw_en).lower()
    # 海外原级优先：Warning/Alert 作红档
    if key_en in ("warning", "alert", "majorwarning", "threat"):
        return "#FF0000"
    if key_en in ("watch",):
        return "#FFFF00"
    if key_en in ("advisory",):
        return "#00BFFF"
    if key_en in (
        "information",
        "info",
        "cancellation",
        "cancel",
        "cancelled",
        "canceled",
    ):
        return None
    # 中文/日文展示级
    if any(x in raw_level for x in ("解除", "信息", "予報", "预报")):
        return None
    if "红" in raw_level or "大津波" in raw_level or "大海啸" in raw_level:
        return "#FF0000"
    if "橙" in raw_level or (
        ("警報" in raw_level or "警报" in raw_level)
        and "大" not in raw_level
        and "注意" not in raw_level
    ):
        return "#FF8C00"
    if "黄" in raw_level or "注意" in raw_level:
        return "#FFFF00"
    if "蓝" in raw_level or "咨询" in raw_level:
        return "#00BFFF"
    return None

def _get_weather_warning_color(proc, parsed_data: Dict[str, Any]):
    """
    根据气象预警等级取字体色（红/橙/黄/蓝）。
    优先复用 geo_utils.extract_weather_level（文案 + 中央台 p00 码 + weather_level），
    避免精简入库后仅剩 place_name/warning_type 时退回默认黄。
    """
    DEFAULT_WEATHER_COLOR = '#FFF500'  # 黄色
    color_by_level = {
        'red': '#FF0000',
        'orange': '#FF8C00',
        'yellow': '#FFFF00',
        'blue': '#00BFFF',
    }
    try:
        from utils.geo_utils import extract_weather_level

        level = extract_weather_level(parsed_data or {})
        if level in color_by_level:
            color = color_by_level[level]
            logger.info(f"气象预警颜色: level={level} -> {color}")
            return color

        # 兼容旧路径：仅 raw_data 文案能匹配时
        raw_data = parsed_data.get('raw_data', {}) if isinstance(parsed_data, dict) else {}
        if not isinstance(raw_data, dict):
            raw_data = {}
        for text in (
            raw_data.get('headline'),
            raw_data.get('title'),
            raw_data.get('description'),
            (parsed_data or {}).get('place_name'),
            (parsed_data or {}).get('title'),
        ):
            if not text:
                continue
            match = re.search(r'(红色|橙色|黄色|蓝色|白色)预警', str(text))
            if not match:
                continue
            cn_map = {
                '红色': '#FF0000',
                '橙色': '#FF8C00',
                '黄色': '#FFFF00',
                '蓝色': '#00BFFF',
                '白色': '#FFFFFF',
            }
            color = cn_map.get(match.group(1))
            if color:
                logger.info(f"气象预警颜色(文案): {match.group(1)} -> {color}")
                return color

        logger.debug("无法提取气象预警颜色，使用默认黄色")
        return DEFAULT_WEATHER_COLOR
    except Exception as e:
        logger.error(f"获取气象预警颜色失败: {e}")
        return DEFAULT_WEATHER_COLOR
