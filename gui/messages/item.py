#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""消息项 MessageItem 与预警文本归一化。"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Optional, Dict

from utils.logger import get_logger

logger = get_logger()


@dataclass
class MessageItem:
    """消息项"""
    text: str
    color: str
    timestamp: float
    message_type: str = "report"  # 消息类型：'warning'（预警）、'report'（速报）、'weather'（气象预警）
    source: str = ""
    image_path: Optional[str] = None  # 图片路径（用于气象预警）
    fallback_image_path: Optional[str] = None  # 兼容字段；气象预警优先本地 p00 图库，缺失再官方拉取
    event_id: str = ""  # 事件唯一ID，用于识别同一条地震事件的更新
    shock_time: Optional[str] = None  # 发震时间（用于预警消息有效期检查）
    parsed_data: Optional[Dict] = None  # 气象：颜色/图片热更新；预警：轮播时白字提示与烈度需保留解析字段
    first_displayed_at: Optional[float] = None  # 首次在窗口显示的时间（用于预警至少展示5分钟）
    image_after_text: bool = False  # 为 True 时图片绘制在文字之后（如 CMT 沙滩球在消息末尾）

    def __post_init__(self):
        """dataclass 初始化后补全 timestamp 默认值。"""
        if not hasattr(self, 'timestamp') or self.timestamp is None:
            self.timestamp = time.time()
    
    def inherit_display_meta_from(self, existing: "MessageItem") -> None:
        """更新报替换时保留首次上屏时间，避免展示计时被重置。"""
        if (
            existing is not None
            and existing.first_displayed_at is not None
            and self.first_displayed_at is None
        ):
            self.first_displayed_at = existing.first_displayed_at

    def is_same_event(self, other: 'MessageItem') -> bool:
        """
        判断是否是同一条地震事件的更新。

        同 source：按 event_id / 文本回退。
        跨 source：仅在融合通道族内（如 cea ↔ eqsc_cea）按 id 或发震+震中接近判定。
        """
        if other is None:
            return False

        # 同数据源
        if self.source == other.source:
            if self.event_id and other.event_id:
                try:
                    from utils.event_fusion import event_ids_match_for_fusion
                    if event_ids_match_for_fusion(self.event_id, other.event_id):
                        return True
                except Exception:
                    pass
                return self.event_id == other.event_id

            if not self.event_id and not other.event_id:
                normalized_self = _normalize_warning_text(self.text)
                normalized_other = _normalize_warning_text(other.text)
                if normalized_self and normalized_self == normalized_other:
                    return True
                if self.shock_time and other.shock_time and self.shock_time == other.shock_time:
                    return True
                if normalized_self and normalized_other:
                    time_diff = abs(self.timestamp - other.timestamp)
                    if time_diff < 30.0 and normalized_self[:80] == normalized_other[:80]:
                        return True
            return False

        # 跨源：通道族融合
        try:
            from utils.event_fusion import messages_are_same_fused_event
            return messages_are_same_fused_event(
                source_a=self.source,
                event_id_a=self.event_id,
                shock_time_a=self.shock_time,
                parsed_a=self.parsed_data,
                source_b=other.source,
                event_id_b=other.event_id,
                shock_time_b=other.shock_time,
                parsed_b=other.parsed_data,
            )
        except Exception:
            return False



def _normalize_warning_text(text: str) -> str:
    """
    归一化预警文本用于比较：
    - 去掉报次标记（如“第3报”“最终报”）
    - 去掉空白和常见标点
    """
    if not text:
        return ""
    
    normalized = text
    normalized = re.sub(r'第\s*\d+\s*报', '', normalized)
    normalized = normalized.replace('最终报', '')
    normalized = normalized.replace('Final Report', '')
    normalized = normalized.replace('final report', '')
    normalized = normalized.replace('FINAL REPORT', '')
    normalized = re.sub(r'\s+', '', normalized)
    normalized = normalized.replace(',', '').replace('，', '')
    normalized = normalized.replace('。', '').replace('.', '')
    return normalized.strip()
