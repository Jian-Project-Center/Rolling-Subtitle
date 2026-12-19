#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""线程安全入站消息队列。"""
from __future__ import annotations

import queue
import threading
from typing import Optional, List

from utils.logger import get_logger
from gui.messages.item import MessageItem

logger = get_logger()

class MessageQueue:
    """线程安全的消息队列"""
    
    def __init__(self, maxsize: int = 100):
        """
        初始化消息队列
        
        Args:
            maxsize: 队列最大容量
        """
        self._maxsize = max(10, int(maxsize or 10))
        self.queue = queue.Queue(maxsize=self._maxsize)
        self._lock = threading.Lock()

    @property
    def maxsize(self) -> int:
        return self._maxsize

    def rebuild_with_maxsize(self, new_max: int) -> "MessageQueue":
        """按新容量重建队列，尽量保留已有消息（从新到旧截断）。"""
        new_max = max(10, int(new_max or 10))
        if new_max == self._maxsize:
            return self
        kept: List[MessageItem] = []
        try:
            while True:
                kept.append(self.queue.get_nowait())
        except queue.Empty:
            pass
        if len(kept) > new_max:
            kept = kept[-new_max:]
        rebuilt = MessageQueue(maxsize=new_max)
        for item in kept:
            rebuilt.put(item, block=False)
        return rebuilt
        
    def put(self, item: MessageItem, block: bool = True, timeout: Optional[float] = None) -> bool:
        """
        添加消息
        
        Args:
            item: 消息项
            block: 是否阻塞
            timeout: 超时时间
            
        Returns:
            bool: 是否成功添加
        """
        try:
            self.queue.put(item, block=block, timeout=timeout)
            return True
        except queue.Full:
            try:
                # 优先保留更高优先级消息，低优先级消息先被丢弃
                oldest_item = None
                with self.queue.mutex:
                    if len(self.queue.queue) > 0:
                        oldest_item = self.queue.queue[0]
                if isinstance(oldest_item, MessageItem) and isinstance(item, MessageItem):
                    oldest_priority = get_source_priority(oldest_item.source)
                    incoming_priority = get_source_priority(item.source)
                    if incoming_priority >= oldest_priority:
                        logger.warning("消息队列已满，丢弃新消息")
                        return False
                logger.warning("消息队列已满，丢弃最旧低优先级消息")
                self.queue.get_nowait()  # 移除最旧消息
                self.queue.put(item, block=False)  # 添加新消息
                return True
            except queue.Empty:
                return False
    
    def get(self, block: bool = True, timeout: Optional[float] = None) -> Optional[MessageItem]:
        """
        获取消息
        
        Args:
            block: 是否阻塞
            timeout: 超时时间
            
        Returns:
            MessageItem或None
        """
        try:
            return self.queue.get(block=block, timeout=timeout)
        except queue.Empty:
            return None
    
    def get_all(self) -> List[MessageItem]:
        """获取所有消息"""
        messages = []
        with self._lock:
            while not self.queue.empty():
                try:
                    messages.append(self.queue.get_nowait())
                except queue.Empty:
                    break
        return messages
    
    def clear(self):
        """清空队列"""
        with self._lock:
            while not self.queue.empty():
                try:
                    self.queue.get_nowait()
                except queue.Empty:
                    break
    
    def qsize(self) -> int:
        """获取队列大小"""
        return self.queue.qsize()


