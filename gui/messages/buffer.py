#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轮播缓冲区：同事件替换、优先级排序与跨源融合。"""
from __future__ import annotations

import threading
import time
from typing import Optional, List, Dict

from utils.logger import get_logger
from gui.messages.item import MessageItem
from gui.messages.priority import (
    get_source_priority,
    get_fusion_rank,
    _report_recency_rank,
    _shock_time_sort_key,
    _EVICT_PRIORITY_OVERRIDE,
    SOURCE_FIXED_ORDER_INDEX,
    SOURCE_FIXED_ORDER,
)

logger = get_logger()

class MessageBuffer:
    """消息缓冲区，用于循环显示消息，支持按优先级排序和轮播"""
    
    def __init__(self, max_size: int = 40, use_priority: bool = True):
        """
        初始化消息缓冲区
        
        Args:
            max_size: 缓冲区最大容量
            use_priority: 是否使用优先级排序
        """
        self.buffer: List[MessageItem] = []
        self.max_size = max_size
        self.current_index = 0
        self.use_priority = use_priority
        self._lock = threading.Lock()
        self._priority_group_index: Dict[int, int] = {}
        # 用于记录消息的添加顺序，确保相同优先级内的消息按添加顺序排序
        self._add_order_counter = 0
        # 记录每个消息的添加顺序（使用消息对象的内存地址作为键）
        self._message_add_order: Dict[int, int] = {}
        # 记录当前正在显示的消息ID，用于排序后重新定位
        self._current_displaying_msg_id: Optional[int] = None
        # 本轮已播过的 source：中途插入的更高优先级（如气象）不会被跳到下一轮才播
        self._shown_sources_this_round: set = set()

    def set_max_size(self, new_max: int) -> None:
        """热调整缓冲上限，并剔除超出容量的低优先级项。"""
        new_max = max(4, int(new_max or 4))
        with self._lock:
            self.max_size = new_max
            while len(self.buffer) > self.max_size:
                self._remove_lowest_priority_message()
            if self.buffer and self.current_index >= len(self.buffer):
                self.current_index = 0
    
    def add(self, message: MessageItem):
        """
        添加消息到缓冲区，如果启用优先级，会自动排序
        
        Args:
            message: 消息项
        """
        with self._lock:
            # 限制缓冲区大小
            if len(self.buffer) >= self.max_size:
                self._remove_lowest_priority_message()
            
            # 记录消息的添加顺序
            msg_id = id(message)
            self._add_order_counter += 1
            self._message_add_order[msg_id] = self._add_order_counter
            
            self.buffer.append(message)
            
            # 如果启用优先级，按优先级和添加顺序排序
            if self.use_priority:
                self._sort_by_priority()
    
    def replace_or_add(self, message: MessageItem) -> bool:
        from gui.messages.buffer_batch import replace_or_add as _impl
        return _impl(self, message)

    def batch_replace_or_add(self, messages: List[MessageItem]) -> List[bool]:
        from gui.messages.buffer_batch import batch_replace_or_add as _impl
        return _impl(self, messages)

    def find_by_event_id(self, event_id: str, source: str) -> Optional[MessageItem]:
        """
        根据event_id和source查找消息
        
        Args:
            event_id: 事件ID
            source: 数据源名称
            
        Returns:
            找到的消息项，如果未找到返回None
        """
        with self._lock:
            for msg in self.buffer:
                if msg.event_id == event_id and msg.source == source:
                    return msg
            return None
    
    def replace_by_source(self, message: MessageItem) -> bool:
        from gui.messages.buffer_batch import replace_by_source as _impl
        return _impl(self, message)

    def batch_replace_by_source(self, messages: List[MessageItem]) -> List[bool]:
        from gui.messages.buffer_batch import batch_replace_by_source as _impl
        return _impl(self, messages)

    def find_by_source(self, source: str) -> Optional[MessageItem]:
        """
        根据数据源查找消息
        
        Args:
            source: 数据源名称
            
        Returns:
            找到的消息项，如果未找到返回None
        """
        with self._lock:
            for msg in self.buffer:
                if msg.source == source:
                    return msg
            return None
    
    def remove_by_event_id(self, event_id: str, source: str) -> bool:
        """
        根据event_id和source移除消息
        
        Args:
            event_id: 事件ID
            source: 数据源名称
            
        Returns:
            True表示成功移除，False表示未找到
        """
        with self._lock:
            for i, msg in enumerate(self.buffer):
                if msg.event_id == event_id and msg.source == source:
                    # 移除消息
                    removed_msg = self.buffer.pop(i)
                    # 清理被移除消息的添加顺序记录
                    msg_id = id(removed_msg)
                    if msg_id in self._message_add_order:
                        del self._message_add_order[msg_id]
                    
                    # 调整当前索引
                    if self.current_index > i:
                        self.current_index -= 1
                    elif self.current_index == i:
                        # 如果移除的是当前显示的消息，重置索引
                        if self.current_index >= len(self.buffer):
                            self.current_index = 0
                        self._current_displaying_msg_id = None
                    
                    # 如果启用优先级，重新排序
                    if self.use_priority:
                        self._sort_by_priority()
                    
                    logger.info(f"已从缓冲区移除消息: {source} - {event_id}")
                    return True
            return False
    
    def _retarget_displaying_id_if_needed(self, old_msg_id: int, new_msg_id: int) -> None:
        """buffer 中原地替换 MessageItem 后，将当前展示指针从旧对象 id 指向新对象 id。"""
        if self._current_displaying_msg_id == old_msg_id:
            self._current_displaying_msg_id = new_msg_id

    def _remove_lowest_priority_message(self) -> Optional[MessageItem]:
        """从缓冲区中移除最低优先级、最旧的消息。"""
        if not self.buffer:
            return None

        def removal_key(msg: MessageItem) -> tuple:
            """缓冲区溢出时的移除排序键：低优先级、较旧的消息优先淘汰。"""
            priority = _EVICT_PRIORITY_OVERRIDE.get(
                msg.source, get_source_priority(msg.source)
            )
            add_order = self._message_add_order.get(id(msg), float('inf'))
            # 先按优先级降序，低优先级先被移除；同优先级内先移除最旧消息
            return (-priority, add_order)

        remove_index = min(range(len(self.buffer)), key=lambda i: removal_key(self.buffer[i]))
        removed_msg = self.buffer.pop(remove_index)
        msg_id = id(removed_msg)
        if msg_id in self._message_add_order:
            del self._message_add_order[msg_id]
        # 被挤出缓冲后允许本轮稍后再播同 source 的新条目
        if removed_msg.source:
            self._shown_sources_this_round.discard(removed_msg.source)

        if self.current_index > remove_index:
            self.current_index -= 1
        elif self.current_index == remove_index:
            self._current_displaying_msg_id = None
            if self.current_index >= len(self.buffer):
                self.current_index = 0

        return removed_msg

    def _sort_by_priority(self):
        """按优先级与固定 source 顺序排序缓冲区"""
        # 保存当前正在显示的消息ID
        current_msg_id = self._current_displaying_msg_id
        
        def sort_key(msg: MessageItem) -> tuple:
            """缓冲区排序键：(优先级, 固定 source 顺序, 添加顺序)。"""
            # 排序键：(优先级, 固定source顺序, 添加顺序)
            # 优先级越小越靠前；同优先级内按固定 source 次序；同 source 才回退添加顺序
            priority = get_source_priority(msg.source)
            source_order = SOURCE_FIXED_ORDER_INDEX.get(msg.source, len(SOURCE_FIXED_ORDER_INDEX) + 999)
            msg_id = id(msg)
            add_order = self._message_add_order.get(msg_id, float('inf'))  # 如果没有记录，放在最后
            return (priority, source_order, add_order)
        
        # 排序前保存当前消息的引用（如果存在）
        current_msg = None
        if current_msg_id is not None:
            for msg in self.buffer:
                if id(msg) == current_msg_id:
                    current_msg = msg
                    break
        
        # 执行排序
        self.buffer.sort(key=sort_key)
        
        # 排序后，找到当前显示消息的新位置并更新索引
        if current_msg is not None:
            for i, msg in enumerate(self.buffer):
                if id(msg) == id(current_msg):
                    self.current_index = i
                    logger.debug(f"排序后更新索引: 当前消息位置={i}, 数据源={msg.source}")
                    return
        
        # 如果当前显示的消息不在缓冲区中（被移除了），重置索引为0
        # 这样下次轮播会从第一条消息开始
        if self.current_index >= len(self.buffer) or self.current_index < 0:
            self.current_index = 0
            logger.debug(f"排序后重置索引为0（当前消息不在缓冲区中）")
    
    def get_current(self) -> Optional[MessageItem]:
        """获取当前消息"""
        with self._lock:
            if not self.buffer:
                self._current_displaying_msg_id = None
                return None
            
            # 如果当前显示的消息ID存在，尝试找到它的位置
            if self._current_displaying_msg_id is not None:
                for i, msg in enumerate(self.buffer):
                    if id(msg) == self._current_displaying_msg_id:
                        self.current_index = i
                        return msg
            
            # 如果没找到，使用索引获取（确保索引有效）
            if self.current_index < 0 or self.current_index >= len(self.buffer):
                self.current_index = 0
            
            msg = self.buffer[self.current_index]
            # 更新当前正在显示的消息ID
            self._current_displaying_msg_id = id(msg)
            return msg
    
    def get_next(self) -> Optional[MessageItem]:
        """
        获取下一条消息（按优先级轮播）
        
        轮播策略：
        1. 如果启用优先级，按优先级组轮播（先轮播完高优先级组，再轮播低优先级组）
        2. 如果未启用优先级，简单循环轮播
        """
        with self._lock:
            if not self.buffer:
                self._current_displaying_msg_id = None
                return None
            
            if not self.use_priority:  # 关闭优先级时按队列顺序循环
                # 简单循环轮播
                self.current_index = (self.current_index + 1) % len(self.buffer)
                msg = self.buffer[self.current_index]
                self._current_displaying_msg_id = id(msg)
                return msg
            
            # 按优先级轮播
            return self._get_next_by_priority()

    def mark_source_shown(self, source: str) -> None:
        """标记某 source 已在本轮播过（首条上屏、同事件待更新重显时调用）。"""
        if not source:
            return
        with self._lock:
            self._shown_sources_this_round.add(source)

    def begin_round_with(self, message: MessageItem) -> None:
        """从预警切到速报等场景：新开一轮并从该消息起算已播。"""
        with self._lock:
            self._shown_sources_this_round.clear()
            if message is not None and message.source:
                self._shown_sources_this_round.add(message.source)
            if message is not None:
                self._current_displaying_msg_id = id(message)
                for i, msg in enumerate(self.buffer):
                    if id(msg) == id(message):
                        self.current_index = i
                        break

    def get_next_excluding_sources(self, exclude_sources: List[str]) -> Optional[MessageItem]:
        """
        获取下一条消息（按优先级轮播），但跳过 source 在 exclude_sources 中的消息。
        若有非排除消息则返回其中下一条；若全部被排除则返回第一条（用于回退到如自定义文本）。
        """
        with self._lock:
            if not self.buffer:
                self._current_displaying_msg_id = None
                return None
            exclude_set = set(exclude_sources)
            if self.use_priority:
                self._sort_by_priority()
                prev_source = "None"
                if self._current_displaying_msg_id is not None:
                    for msg in self.buffer:
                        if id(msg) == self._current_displaying_msg_id:
                            prev_source = msg.source
                            break
                for i, msg in enumerate(self.buffer):
                    if msg.source in exclude_set:
                        continue
                    if msg.source in self._shown_sources_this_round:
                        continue
                    self.current_index = i
                    self._current_displaying_msg_id = id(msg)
                    self._shown_sources_this_round.add(msg.source)
                    logger.debug(
                        f"轮播顺序: {prev_source}(p={get_source_priority(prev_source) if prev_source != 'None' else -1}) -> "
                        f"{msg.source}(p={get_source_priority(msg.source)}, idx={i})"
                    )
                    return msg
                # 本轮非排除源均已播完：开新一轮
                self._shown_sources_this_round.clear()
                logger.debug("完成一轮轮播，从气象预警开始重复轮播")
                for i, msg in enumerate(self.buffer):
                    if msg.source in exclude_set:
                        continue
                    self.current_index = i
                    self._current_displaying_msg_id = id(msg)
                    self._shown_sources_this_round.add(msg.source)
                    return msg
            first_excluded_msg = None
            for msg in self.buffer:
                if msg.source not in exclude_set:
                    for i, m in enumerate(self.buffer):
                        if id(m) == id(msg):
                            self.current_index = i
                            self._current_displaying_msg_id = id(m)
                            break
                    return msg
                if first_excluded_msg is None:
                    first_excluded_msg = msg
            if first_excluded_msg is not None:
                for i, m in enumerate(self.buffer):
                    if id(m) == id(first_excluded_msg):
                        self.current_index = i
                        self._current_displaying_msg_id = id(m)
                        break
                return first_excluded_msg
            self._current_displaying_msg_id = None
            return None

    def _get_next_by_priority(self) -> Optional[MessageItem]:
        """
        按优先级轮播消息。

        策略：缓冲区按优先级排序后，取「本轮尚未播过」的第一条。
        这样中途插入的更高优先级（如气象预警）会在当前条滚完后立刻插入播放，
        而不会被跳到整轮结束后才出现。
        本轮全部播完后清空已播集合，从队首（通常为气象）重新开始。
        """
        if not self.buffer:
            self._current_displaying_msg_id = None
            return None
        
        self._sort_by_priority()

        prev_source = "None"
        current_msg_index = -1
        if self._current_displaying_msg_id is not None:
            for i, msg in enumerate(self.buffer):
                if id(msg) == self._current_displaying_msg_id:
                    current_msg_index = i
                    prev_source = msg.source
                    break

        # 本轮尚未播过的第一条（按已排序缓冲）
        for i, msg in enumerate(self.buffer):
            if msg.source in self._shown_sources_this_round:
                continue
            self.current_index = i
            self._current_displaying_msg_id = id(msg)
            self._shown_sources_this_round.add(msg.source)
            priority = get_source_priority(msg.source)
            prev_priority = get_source_priority(prev_source) if prev_source != "None" else -1
            logger.debug(
                f"轮播顺序: {prev_source}(p={prev_priority}, idx={current_msg_index}) -> "
                f"{msg.source}(p={priority}, idx={i})"
            )
            return msg

        # 全部播完：新开一轮
        self._shown_sources_this_round.clear()
        logger.debug("完成一轮轮播，从气象预警开始重复轮播")
        msg = self.buffer[0]
        self.current_index = 0
        self._current_displaying_msg_id = id(msg)
        self._shown_sources_this_round.add(msg.source)
        priority = get_source_priority(msg.source)
        prev_priority = get_source_priority(prev_source) if prev_source != "None" else -1
        logger.debug(
            f"轮播顺序: {prev_source}(p={prev_priority}, idx={current_msg_index}) -> "
            f"{msg.source}(p={priority}, idx=0)"
        )
        return msg
    
    def size(self) -> int:
        """获取缓冲区大小"""
        with self._lock:
            return len(self.buffer)

    def remove_where(self, predicate) -> int:
        """
        按条件移除缓冲消息。

        Args:
            predicate: 接受 MessageItem，返回 True 表示应移除

        Returns:
            移除条数
        """
        with self._lock:
            if not self.buffer:
                return 0
            kept: List[MessageItem] = []
            removed = 0
            for msg in self.buffer:
                if predicate(msg):
                    msg_id = id(msg)
                    self._message_add_order.pop(msg_id, None)
                    if self._current_displaying_msg_id == msg_id:
                        self._current_displaying_msg_id = None
                    if msg.source:
                        self._shown_sources_this_round.discard(msg.source)
                    removed += 1
                    continue
                kept.append(msg)
            if removed:
                self.buffer = kept
                if self.current_index >= len(self.buffer):
                    self.current_index = max(0, len(self.buffer) - 1)
                if self._current_displaying_msg_id is not None:
                    for i, msg in enumerate(self.buffer):
                        if id(msg) == self._current_displaying_msg_id:
                            self.current_index = i
                            break
                    else:
                        self._current_displaying_msg_id = None
                        self.current_index = 0
            return removed
    
    def clear(self):
        """清空缓冲区"""
        with self._lock:
            self.buffer.clear()
            self.current_index = 0
            self._priority_group_index.clear()
            self._message_add_order.clear()
            self._add_order_counter = 0
            self._current_displaying_msg_id = None
            self._shown_sources_this_round.clear()

