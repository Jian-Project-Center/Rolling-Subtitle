#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""气象预警 / 火山 / 通用字幕句式。"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from utils.logger import get_logger

logger = get_logger()

def _match_weather_image(proc, weather_data: Dict[str, Any]):
    """气象预警图标：本地图库优先，没有再回退官方 NMC/中央台（及数据源 img）。"""
    try:
        from utils.weather_alarm_images import resolve_weather_alarm_image

        return resolve_weather_alarm_image(weather_data if isinstance(weather_data, dict) else {})
    except Exception as e:
        logger.error(f"匹配气象预警图片时出错: {e}", exc_info=True)
        return None

def format_weather_message(proc, data: Dict[str, Any]):
    """
    格式化气象预警消息
    格式：图片 【气象预警】 标题。时间，描述
    """
    title = (data.get('title', data.get('headline', '')) or '').strip()
    effective = (data.get('shock_time', '') or '').strip()
    description = (data.get('description', '') or '').strip()
    source_type = str(data.get('source_type') or '').strip().lower()
    if getattr(proc.config.message_config, 'force_single_line', True):
        title = title.replace('\n', ' ')
        description = description.replace('\n', ' ')
    if description:
        description = re.sub(r'\s+', ' ', description).strip()

    if data.get("whews") or data.get("jian"):
        prefix = "【中国气象局气象预警】"
    else:
        prefix = "【气象预警】"
    parts = [prefix, title]

    if effective:
        parts.append(f"。{effective}")

    if description:
        parts.append(f"，{description}")

    return "".join(parts)

def get_weather_image_path(proc, parsed_data: Dict[str, Any]):
    """
    获取气象预警图标路径/URL。
    顺序：本地图库 → 官方 type 图床 → 数据源 img。

    Args:
        parsed_data: 解析后的数据字典

    Returns:
        本地绝对路径或 https URL；未找到则返回 None
    """
    if parsed_data.get('type') != 'weather':
        return None
    raw_data = parsed_data.get('raw_data', {})
    payload = dict(raw_data) if isinstance(raw_data, dict) else {}
    # 顶层标题/类型补进查找载荷，避免 raw 缺字段时本地库 miss
    for k in ("title", "headline", "description", "warning_type"):
        v = parsed_data.get(k)
        if v and k not in payload:
            payload[k] = v
    if parsed_data.get("warning_type") and not payload.get("type"):
        payload["type"] = parsed_data.get("warning_type")
    return proc._match_weather_image(payload)

def format_volcano_message(proc, data: Dict[str, Any]):
    """
    格式化 JMA 火山情报消息
    格式：【日本气象厅火山情报  title】volcano：description，name time发布
    """
    title = (data.get('title') or '').strip()
    volcano = (data.get('volcano') or '').strip()
    description = (data.get('description') or '').strip()
    name = (data.get('name') or '').strip()
    shock_time = (data.get('shock_time') or '').strip()
    title = proc._translate_text_if_needed(title)
    volcano = proc._translate_text_if_needed(volcano)
    description = proc._translate_text_if_needed(description)
    name = proc._translate_text_if_needed(name)
    if getattr(proc.config.message_config, 'force_single_line', True):
        title = (title or '').replace('\n', ' ')
        volcano = (volcano or '').replace('\n', ' ')
        description = (description or '').replace('\n', ' ')
        name = (name or '').replace('\n', ' ')
    head = f"【日本气象厅火山情报  {title}】" if title else "【日本气象厅火山情报】"
    volcano_part = f"{volcano}：" if volcano else ""
    tail = f"，{name} {shock_time}发布".strip() if (name or shock_time) else "发布"
    return f"{head}{volcano_part}{description}{tail}"

def format_generic_message(proc, data: Dict[str, Any]):
    """格式化通用消息"""
    organization = data.get('organization', '')
    place_name = proc._localize_place_name(
        data.get('place_name', ''),
        data.get('source_type', ''),
        data.get('latitude'),
        data.get('longitude'),
    )
    shock_time = data.get('shock_time', '')
    
    parts = [f"【{organization}】"]
    if place_name:
        parts.append(place_name)
    if shock_time:
        parts.append(shock_time)
    
    return " ".join(parts) if len(parts) > 1 else f"【{organization}】 数据更新"

