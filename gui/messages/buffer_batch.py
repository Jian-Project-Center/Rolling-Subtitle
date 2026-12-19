#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MessageBuffer 同事件/同源替换与批量合并。"""
from __future__ import annotations

from typing import List

from utils.logger import get_logger
from gui.messages.item import MessageItem
from gui.messages.priority import (
    get_fusion_rank,
    _report_recency_rank,
    _shock_time_sort_key,
)

logger = get_logger()

def replace_or_add(buf, message: MessageItem):
    """
    替换或添加消息到缓冲区
    如果找到同一条事件的消息（通过event_id和source匹配），则替换；否则添加
    
    Args:
        message: 消息项
        
    Returns:
        True表示替换了已有消息，False表示添加了新消息
    """
    with buf._lock:
        # 查找是否有同一条事件的消息
        for i, existing_msg in enumerate(buf.buffer):
            if message.is_same_event(existing_msg):
                # 跨源：低优先级不覆盖高优先级槽
                if message.source != existing_msg.source:
                    if get_fusion_rank(message.source) > get_fusion_rank(existing_msg.source):
                        logger.debug(
                            f"跨源融合保留高优先级: keep={existing_msg.source} drop={message.source}"
                        )
                        return False
                # 如果内容完全一致，则认为是重复更新，忽略它，避免重复轮播相同内容
                if message.text == existing_msg.text and message.image_path == existing_msg.image_path:
                    logger.debug(f"忽略重复更新消息: {message.source} / {message.event_id}")
                    return False  # 内容完全一致则不重复入缓冲
                # 找到同一条事件，替换
                message.inherit_display_meta_from(existing_msg)
                old_msg_id = id(existing_msg)
                new_msg_id = id(message)
                # 保持原有的添加顺序
                if old_msg_id in buf._message_add_order:
                    buf._message_add_order[new_msg_id] = buf._message_add_order[old_msg_id]
                    del buf._message_add_order[old_msg_id]
                else:
                    # 如果没有原有顺序，使用当前计数器
                    buf._add_order_counter += 1
                    buf._message_add_order[new_msg_id] = buf._add_order_counter
                
                buf.buffer[i] = message
                buf._retarget_displaying_id_if_needed(old_msg_id, new_msg_id)
                # 如果启用优先级，重新排序
                if buf.use_priority:
                    buf._sort_by_priority()
                return True
        
        # 没有找到同一条事件，添加新消息
        if len(buf.buffer) >= buf.max_size:
            buf._remove_lowest_priority_message()
        
        # 记录消息的添加顺序
        msg_id = id(message)
        buf._add_order_counter += 1
        buf._message_add_order[msg_id] = buf._add_order_counter
        
        buf.buffer.append(message)
        
        # 如果启用优先级，按优先级和添加顺序排序
        if buf.use_priority:
            buf._sort_by_priority()
        
        return False

def batch_replace_or_add(buf, messages: List[MessageItem]):
    """
    批量替换或添加消息到缓冲区
    如果找到同一条事件的消息（通过event_id和source匹配），则替换；否则添加
    批量操作完成后统一排序，确保顺序稳定
    同时处理批量消息列表中的重复项
    
    Args:
        messages: 消息项列表
        
    Returns:
        结果列表，True表示替换了已有消息，False表示添加了新消息
    """
    results = []
    with buf._lock:
        # 先对批量消息列表去重（避免同一条消息在列表中重复）
        seen_in_batch = {}  # 用于记录本次批量中已处理的消息 {msg_key: unique_index}
        unique_messages = []
        message_index_map = []  # 记录原始消息索引到去重后消息索引的映射
        
        for idx, message in enumerate(messages):
            # 生成唯一标识（event_id + source）
            msg_key = (message.event_id, message.source)
            if msg_key not in seen_in_batch:
                unique_index = len(unique_messages)
                seen_in_batch[msg_key] = unique_index
                unique_messages.append(message)
                message_index_map.append(unique_index)
            else:
                # 跳过重复的消息，记录为已处理（使用之前消息的索引）
                logger.debug(f"跳过批量消息列表中的重复消息: {message.source} - {message.event_id}")
                message_index_map.append(seen_in_batch[msg_key])
        
        # 处理去重后的消息
        unique_results = []
        for message in unique_messages:
            replaced = False
            # 查找是否有同一条事件的消息（在缓冲区中）
            for i, existing_msg in enumerate(buf.buffer):
                if message.is_same_event(existing_msg):
                    # 跨源：低优先级不覆盖高优先级槽
                    if message.source != existing_msg.source:
                        if get_fusion_rank(message.source) > get_fusion_rank(existing_msg.source):
                            logger.debug(
                                f"跨源融合保留高优先级: keep={existing_msg.source} drop={message.source}"
                            )
                            unique_results.append(False)
                            replaced = True
                            break
                    # 如果内容完全一致，则认为是重复更新，忽略它，避免重复轮播相同内容
                    if message.text == existing_msg.text and message.image_path == existing_msg.image_path:
                        logger.debug(f"忽略重复更新消息: {message.source} / {message.event_id}")
                        unique_results.append(False)
                        replaced = True
                        break
                    # 找到同一条事件，替换
                    message.inherit_display_meta_from(existing_msg)
                    old_msg_id = id(existing_msg)
                    new_msg_id = id(message)
                    # 保持原有的添加顺序
                    if old_msg_id in buf._message_add_order:
                        buf._message_add_order[new_msg_id] = buf._message_add_order[old_msg_id]
                        del buf._message_add_order[old_msg_id]
                    else:
                        # 如果没有原有顺序，使用当前计数器
                        buf._add_order_counter += 1
                        buf._message_add_order[new_msg_id] = buf._add_order_counter
                    
                    buf.buffer[i] = message
                    buf._retarget_displaying_id_if_needed(old_msg_id, new_msg_id)
                    unique_results.append(True)
                    replaced = True
                    break
            
            if not replaced:
                # 没有找到同一条事件，添加新消息
                if len(buf.buffer) >= buf.max_size:
                    buf._remove_lowest_priority_message()
                
                # 记录消息的添加顺序
                msg_id = id(message)
                buf._add_order_counter += 1
                buf._message_add_order[msg_id] = buf._add_order_counter
                
                buf.buffer.append(message)
                unique_results.append(False)
        
        # 根据映射关系构建结果列表（保持与输入消息列表长度一致）
        results = [unique_results[message_index_map[i]] for i in range(len(messages))]
        
        # 批量操作完成后统一排序
        if buf.use_priority:
            buf._sort_by_priority()
    
    return results

def replace_by_source(buf, message: MessageItem):
    """
    按数据源替换消息（每个数据源只保留一条最新消息）
    如果找到相同数据源的消息，则替换；否则添加
    静默替换，不打断当前轮播顺序
    
    Args:
        message: 消息项
        
    Returns:
        True表示替换了已有消息，False表示添加了新消息
    """
    with buf._lock:
        # 查找同 source 或跨源同事件
        for i, existing_msg in enumerate(buf.buffer):
            same_source = message.source == existing_msg.source
            if not same_source and not message.is_same_event(existing_msg):
                continue
            if not same_source:
                if get_fusion_rank(message.source) > get_fusion_rank(existing_msg.source):
                    logger.debug(
                        f"跨源融合保留高优先级: keep={existing_msg.source} drop={message.source}"
                    )
                    return False
            # 如果内容完全一致，则认为是重复更新，忽略它，避免重复轮播相同内容
            if message.text == existing_msg.text and message.image_path == existing_msg.image_path:
                logger.debug(f"忽略重复更新消息: {message.source}")
                return False
            # 替换（同源更新或跨源融合）
            message.inherit_display_meta_from(existing_msg)
            old_msg_id = id(existing_msg)
            new_msg_id = id(message)
            # 保持原有的添加顺序，确保轮播顺序不变
            if old_msg_id in buf._message_add_order:
                buf._message_add_order[new_msg_id] = buf._message_add_order[old_msg_id]
                del buf._message_add_order[old_msg_id]
            else:
                # 如果没有原有顺序，使用当前计数器
                buf._add_order_counter += 1
                buf._message_add_order[new_msg_id] = buf._add_order_counter

            # 静默替换：直接替换缓冲区中的消息，不改变位置
            buf.buffer[i] = message
            buf._retarget_displaying_id_if_needed(old_msg_id, new_msg_id)
            # 如果启用优先级，重新排序（但保持当前显示的消息位置）
            if buf.use_priority:
                buf._sort_by_priority()
            return True
        
        # 没有找到相同数据源，添加新消息
        if len(buf.buffer) >= buf.max_size:
            buf._remove_lowest_priority_message()
        
        # 记录消息的添加顺序
        msg_id = id(message)
        buf._add_order_counter += 1
        buf._message_add_order[msg_id] = buf._add_order_counter
        
        buf.buffer.append(message)
        
        # 如果启用优先级，按优先级和添加顺序排序
        if buf.use_priority:
            buf._sort_by_priority()
        
        return False

def batch_replace_by_source(buf, messages: List[MessageItem]):
    """
    批量写入缓冲区：同 source 更新；跨源同事件（融合通道族）合并为一槽。
    冲突时保留优先级更高的源（数字更小），同级取更新时间戳。
    """
    results = []
    with buf._lock:
        # 先对批量消息列表按数据源去重（每个数据源只保留最新的消息）
        source_to_latest_msg = {}  # {source: message}
        message_source_map = []  # 记录原始消息索引到数据源的映射
        
        for idx, message in enumerate(messages):
            source = message.source
            # 如果该数据源已有消息，保留发震更新者（避免 funvisis 等多事件连推留下旧震）
            if source in source_to_latest_msg:
                existing_msg = source_to_latest_msg[source]
                if _report_recency_rank(message) > _report_recency_rank(existing_msg):
                    source_to_latest_msg[source] = message
                message_source_map.append(source)
            else:
                source_to_latest_msg[source] = message
                message_source_map.append(source)
        
        # 跨源同事件再折叠（cea 与 eqsc_cea 等同通道）
        try:
            from utils.event_fusion import collapse_batch_by_fusion
            unique_messages = collapse_batch_by_fusion(
                list(source_to_latest_msg.values()), get_fusion_rank
            )
        except Exception:
            unique_messages = list(source_to_latest_msg.values())
        unique_results = []
        
        for message in unique_messages:
            replaced = False
            # 同 source 或跨源同事件
            for i, existing_msg in enumerate(buf.buffer):
                same_source = message.source == existing_msg.source
                same_event = same_source or message.is_same_event(existing_msg)
                if not same_event:
                    continue
                if same_source:
                    # 如果内容完全一致，则认为是重复更新，忽略它，避免重复轮播相同内容
                    if message.text == existing_msg.text and message.image_path == existing_msg.image_path:
                        logger.debug(f"忽略重复更新消息: {message.source}")
                        unique_results.append(False)
                        replaced = True
                        break
                    # 不同事件：勿用更旧发震覆盖槽内更新者
                    if (
                        message.event_id
                        and existing_msg.event_id
                        and message.event_id != existing_msg.event_id
                        and _shock_time_sort_key(message.shock_time)
                        < _shock_time_sort_key(existing_msg.shock_time)
                    ):
                        logger.debug(
                            f"忽略更旧速报覆盖: keep={existing_msg.source} "
                            f"keep_shock={existing_msg.shock_time} drop_shock={message.shock_time}"
                        )
                        unique_results.append(False)
                        replaced = True
                        break
                    # 找到相同数据源，替换
                    message.inherit_display_meta_from(existing_msg)
                    old_msg_id = id(existing_msg)
                    new_msg_id = id(message)
                    # 保持原有的添加顺序
                    if old_msg_id in buf._message_add_order:
                        buf._message_add_order[new_msg_id] = buf._message_add_order[old_msg_id]
                        del buf._message_add_order[old_msg_id]
                    else:
                        # 如果没有原有顺序，使用当前计数器
                        buf._add_order_counter += 1
                        buf._message_add_order[new_msg_id] = buf._add_order_counter
                    
                    # 对于气象预警消息，如果新消息没有图片路径但旧消息有，保留旧消息的图片路径
                    # 这样可以避免图片路径丢失
                    if (message.message_type == 'weather' and 
                        not message.image_path and 
                        existing_msg.image_path):
                        message.image_path = existing_msg.image_path
                        logger.debug(f"保留旧消息的图片路径: {message.source} -> {existing_msg.image_path}")
                    
                    # 静默替换：直接替换缓冲区中的消息
                    buf.buffer[i] = message
                    buf._retarget_displaying_id_if_needed(old_msg_id, new_msg_id)
                    unique_results.append(True)
                    replaced = True
                    break

                # 跨源同事件：排名更优者覆盖槽位；更差则丢弃入队（保留已有）
                re_rank = get_fusion_rank(existing_msg.source)
                ri_rank = get_fusion_rank(message.source)
                if ri_rank > re_rank:
                    logger.debug(
                        f"跨源融合保留高优先级: keep={existing_msg.source} drop={message.source} "
                        f"event_id={message.event_id or existing_msg.event_id}"
                    )
                    unique_results.append(False)
                    replaced = True
                    break
                if (
                    message.text == existing_msg.text
                    and message.image_path == existing_msg.image_path
                    and ri_rank == re_rank
                ):
                    unique_results.append(False)
                    replaced = True
                    break
                message.inherit_display_meta_from(existing_msg)
                old_msg_id = id(existing_msg)
                new_msg_id = id(message)
                if old_msg_id in buf._message_add_order:
                    buf._message_add_order[new_msg_id] = buf._message_add_order[old_msg_id]
                    del buf._message_add_order[old_msg_id]
                else:
                    buf._add_order_counter += 1
                    buf._message_add_order[new_msg_id] = buf._add_order_counter
                if (
                    message.message_type == "weather"
                    and not message.image_path
                    and existing_msg.image_path
                ):
                    message.image_path = existing_msg.image_path
                buf.buffer[i] = message
                buf._retarget_displaying_id_if_needed(old_msg_id, new_msg_id)
                logger.info(
                    f"跨源融合替换: {existing_msg.source} -> {message.source} "
                    f"event_id={message.event_id or existing_msg.event_id}"
                )
                unique_results.append(True)
                replaced = True
                break
            
            if not replaced:
                # 没有找到同 source / 同融合事件，添加新消息
                if len(buf.buffer) >= buf.max_size:
                    buf._remove_lowest_priority_message()
                
                # 记录消息的添加顺序
                msg_id = id(message)
                buf._add_order_counter += 1
                buf._message_add_order[msg_id] = buf._add_order_counter
                
                buf.buffer.append(message)
                unique_results.append(False)
        
        # 按原始输入 source 回填结果；被融合折叠掉的源视为已处理(False)
        source_to_result = {msg.source: unique_results[i] for i, msg in enumerate(unique_messages)}
        results = []
        for i in range(len(messages)):
            src = message_source_map[i]
            results.append(bool(source_to_result.get(src, False)))
        
        # 批量操作完成后统一排序
        if buf.use_priority:
            buf._sort_by_priority()
    
    return results

