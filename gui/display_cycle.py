#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗显示循环：滚动完成、预警/速报切换、过期清理、图片回填。"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional

from PyQt5.QtCore import QTimer

from utils.logger import get_logger
from gui.message_manager import MessageItem
from gui.alert import build_warning_hint_segments
from utils.message_processor import (
    warning_shock_validity_max_seconds,
    warning_shock_validity_remaining_seconds,
)
from gui.message_manager import MessageItem

logger = get_logger()

def on_scroll_completed(win):
    """滚动完成回调"""
    try:
        # 提示期：本条分段字幕滚完一周则结束闪烁并切纯条文；已处理则不再走下方轮播（避免盖掉刚切的纯条文）
        if win.alert_controller is not None:
            if win.alert_controller.consume_scroll_completed_for_hint_phase():
                return
        # 优先检查是否有预警消息
        if win.warning_buffer.size() > 0:
            # 清理过期的预警消息
            win._clean_expired_warnings()
            
            # 如果清理后预警缓冲区为空，根据配置切换到速报或仅自定义文本
            if win.warning_buffer.size() == 0:
                logger.info("预警缓冲区已空（清理过期消息后），切换到速报/自定义模式")
                win._after_warning_buffer_emptied()
                return
            
            next_msg = win.warning_buffer.get_next()
            if next_msg:
                # 首先检查预警消息是否仍然有效（无论是否是同一条消息）
                if not win._is_warning_still_valid(next_msg):
                    # 预警消息已过期，移除并切换到速报模式
                    logger.info(f"预警消息已过期，移除并切换到速报模式: {next_msg.text}")
                    with win.warning_buffer._lock:
                        # 从缓冲区中移除这条消息
                        win.warning_buffer.buffer = [msg for msg in win.warning_buffer.buffer 
                                                     if not msg.is_same_event(next_msg)]
                        win.warning_buffer.current_index = 0
                    
                    # 再次清理过期预警，确保所有过期消息都被移除
                    win._clean_expired_warnings()
                    
                    # 如果清理后预警缓冲区为空，根据配置切换到速报或仅自定义文本
                    if win.warning_buffer.size() == 0:
                        win._after_warning_buffer_emptied()
                        return
                    else:
                        # 如果还有有效预警，继续获取下一条
                        next_msg = win.warning_buffer.get_next()
                        if not next_msg or not win._is_warning_still_valid(next_msg):
                            win._after_warning_buffer_emptied()
                            return
                
                # 预警消息在当前滚动完成后进入播放
                prev_msg = win._current_displaying_message
                warn_seg = (
                    win._warning_display_segments(next_msg)
                    if next_msg.message_type == "warning"
                    else None
                )
                ut_kw: Dict[str, Any] = dict(
                    image_path=next_msg.image_path,
                    force=False,
                    message_type=next_msg.message_type,
                    parsed_data=next_msg.parsed_data,
                    fallback_image_path=getattr(next_msg, "fallback_image_path", None),
                    image_after_text=getattr(next_msg, "image_after_text", False),
                )
                if warn_seg:
                    ut_kw["text_color_segments"] = warn_seg
                success = win.scrolling_text.update_text(
                    next_msg.text, next_msg.color, **ut_kw
                )
                if success:
                    win.current_display_type = 'warning'
                    win._current_displaying_message = next_msg
                    if next_msg.message_type == 'warning' and next_msg.first_displayed_at is None:
                        next_msg.first_displayed_at = time.time()
                    win._pending_update_message = None  # 清除待更新消息
                    logger.info(f"【当前显示-预警】{next_msg.text} | 预警缓冲区: {win.warning_buffer.size()}")
                    # 仅在实际切屏时记录（同一事件轮播回同一条不记录，避免刷屏）
                    prev_source = prev_msg.source if prev_msg else 'None'
                    prev_type = prev_msg.message_type if prev_msg else 'None'
                    prev_event = prev_msg.event_id if prev_msg else ''
                    is_same_item = (
                        prev_source == next_msg.source
                        and prev_event == (next_msg.event_id or '')
                    )
                    if not is_same_item:
                        logger.warning(
                            f"[切屏-预警-轮播] from source={prev_source}, type={prev_type}, event_id={prev_event} "
                            f"to source={next_msg.source}, type={next_msg.message_type}, event_id={next_msg.event_id}"
                        )
        elif win.report_buffer.size() > 0:
            if not win._report_order_ready:
                win._hold_loading_until_order_ready()
                return
            # 预警缓冲区已空、轮播切到速报：同步关闪烁（含模拟 test、过期后仍亮条）
            if win._display_type_is_warning_or_test(win.current_display_type):
                win._stop_alert_flash_sync()
            # 预警后限时显示速报再回自定义：到期则强制只显示自定义文本
            if (getattr(win.config.message_config, 'custom_text_return_after_warning', False) and
                    win._custom_text_return_at is not None and time.time() >= win._custom_text_return_at):
                win._switch_to_custom_text_only("timeout")
                return
            # 检查是否有待更新的消息（仅同事件更新：滚完后重显最新报，不打乱轮播）
            # 不同事件（如另一条气象预警）只静默进缓冲，本轮滚完后按优先级插入，不连播占坑
            if (
                win._pending_update_message
                and win._current_displaying_message
                and win._pending_update_message.is_same_event(win._current_displaying_message)
            ):
                # 使用待更新的消息（当前数据源的最新消息）
                next_msg = win._pending_update_message
                win._pending_update_message = None
                # 从缓冲区中获取该数据源的最新消息（确保使用最新的）
                updated_msg = win.report_buffer.find_by_source(next_msg.source)
                if updated_msg:
                    next_msg = updated_msg
                    # 更新缓冲区的索引，找到这条更新后的消息在缓冲区中的位置
                    # 尽量减少锁的持有时间
                    found = False
                    with win.report_buffer._lock:
                        for i, msg in enumerate(win.report_buffer.buffer):
                            # 通过数据源匹配，找到更新后的消息
                            if msg.source == next_msg.source:
                                # 确保使用缓冲区中的消息（最新版本）
                                next_msg = msg
                                win.report_buffer.current_index = i
                                win.report_buffer._current_displaying_msg_id = id(msg)
                                found = True
                                logger.debug(f"找到待更新数据源【{next_msg.source}】在缓冲区中的位置: 索引={i}")
                                break
                    
                    if not found:
                        logger.warning(f"待更新数据源【{next_msg.source}】未在缓冲区中找到")
                else:
                    logger.warning(f"无法在缓冲区中找到数据源【{next_msg.source}】的最新消息")
                logger.info(f"使用待更新的数据源【{next_msg.source}】消息: {next_msg.text}")
                win.report_buffer.mark_source_shown(next_msg.source)
            else:
                if win._pending_update_message:
                    # 不同事件的更新：丢掉 pending，正常 dig 下一条
                    win._pending_update_message = None
                # 无待更新消息时：根据是否启用自定义文本模式选择下一条
                use_custom_text = getattr(win.config.message_config, 'use_custom_text', False)
                enable_limited = getattr(win.config.message_config, 'custom_text_return_after_warning', False)
                if use_custom_text:
                    custom_msg = win.report_buffer.find_by_source('__custom_text__')
                    next_msg = win.report_buffer.get_next_excluding_sources(['__custom_text__']) or custom_msg
                    if (enable_limited and win._custom_text_return_at is None and
                            next_msg is not None and next_msg.source != '__custom_text__'):
                        has_non_custom = any(m.source != '__custom_text__' for m in win.report_buffer.buffer)
                        if has_non_custom:
                            win._start_limited_report_mode(from_warning=False)
                else:
                    next_msg = win.report_buffer.get_next()
            
            if next_msg:
                # 滚动完成后，应该立即显示下一条消息
                if next_msg.message_type == 'weather':
                    logger.info(f"准备显示气象预警: 数据源={next_msg.source}, 图片路径={next_msg.image_path if next_msg.image_path else '无'}")
                prev_msg = win._current_displaying_message
                success = win.scrolling_text.update_text(
                    next_msg.text,
                    next_msg.color,
                    next_msg.image_path,
                    force=False,
                    message_type=next_msg.message_type,
                    parsed_data=next_msg.parsed_data,
                    fallback_image_path=getattr(next_msg, 'fallback_image_path', None),
                    image_after_text=getattr(next_msg, 'image_after_text', False)
                )
                if success:
                    win._assign_current_display_type("report")
                    win._current_displaying_message = next_msg
                    logger.info(f"【当前轮播】{next_msg.text} | 数据源: {next_msg.source} | 缓冲区大小: {win.report_buffer.size()}")
                    # 仅在实际切屏时记录（首次显示无上一条，不记录）
                    if prev_msg:
                        prev_source = prev_msg.source
                        prev_type = prev_msg.message_type
                        prev_event = prev_msg.event_id or ''
                        logger.warning(
                            f"[切屏-速报-轮播] from source={prev_source}, type={prev_type}, event_id={prev_event} "
                            f"to source={next_msg.source}, type={next_msg.message_type}, event_id={next_msg.event_id}"
                        )
                else:
                    logger.warning(f"速报消息更新失败: {next_msg.source} - {next_msg.text}")
        
        # 如果当前显示的是预警，但预警缓冲区已空，根据配置切换到速报或仅自定义文本
        if win._display_type_is_warning_or_test(win.current_display_type) and win.warning_buffer.size() == 0:
            logger.info("预警缓冲区已空，立即切换到速报/自定义模式")
            win._after_warning_buffer_emptied()
            return

        # 两侧缓冲皆空（切主源后首包全被过滤、加载文案滚完等）→ 必须回落，否则黑屏
        if win.warning_buffer.size() == 0 and win.report_buffer.size() == 0:
            win._ensure_nonempty_display("scroll_completed_empty")
    except Exception as e:
        logger.error(f"处理滚动完成事件失败: {e}")
    

def update_message_image_path(win, message: MessageItem, image_path: str):
    """
    更新消息的图片路径（在主线程中执行）
    
    Args:
        message: 消息项
        image_path: 图片路径
    """
    try:
        # 更新消息的图片路径
        message.image_path = image_path
        # 若为 NMC URL，预加载入缓存，便于后续轮播到该条时立即显示
        if image_path and image_path.startswith(('http://', 'https://')) and win.scrolling_text and hasattr(win.scrolling_text, 'preload_image_url'):
            win.scrolling_text.preload_image_url(image_path)

        # 如果当前正在显示该消息，更新显示
        if (win._current_displaying_message and 
            win._current_displaying_message.source == message.source and
            win._current_displaying_message.message_type == message.message_type):
            # 当前正在显示该消息，更新图片
            if win.scrolling_text:
                # 更新滚动文本的图片
                win.scrolling_text.current_image_path = image_path
                # 如果图片在缓存中，立即显示
                # 直接检查缓存，避免文件系统操作导致的阻塞
                if image_path:
                    from pathlib import Path
                    try:
                        # URL 直接用作缓存 key，不对其做 Path 解析
                        if image_path.startswith(('http://', 'https://')):
                            img_path_resolved = image_path
                        else:
                            img_path = Path(image_path)
                            try:
                                img_path_resolved = str(img_path.resolve())
                            except (OSError, PermissionError) as e:
                                logger.debug(f"解析图片路径时出错（非阻塞）: {e}")
                                img_path_resolved = str(image_path)

                        current_height = win.scrolling_text.height()
                        cache_key = f"{img_path_resolved}_{current_height}"
                        
                        with win.scrolling_text._image_cache_lock:
                            if cache_key in win.scrolling_text._image_cache:
                                found_pixmap = win.scrolling_text._image_cache[cache_key]
                                win.scrolling_text.current_image = found_pixmap
                                win.scrolling_text._cached_image_width = found_pixmap.width() + 10
                                win.scrolling_text.set_loading(False)
                                win.scrolling_text.update()
                                logger.info(f"已更新当前显示消息的图片: {image_path}")
                                return
                        
                        # 如果不在缓存中，异步加载（高度由主线程传入）
                        win.scrolling_text._current_load_task_id += 1
                        current_task_id = win.scrolling_text._current_load_task_id
                        load_height = current_height if current_height > 10 else win.scrolling_text.config.gui_config.window_height
                        thread = threading.Thread(
                            target=win.scrolling_text._load_image_async,
                            args=(image_path, current_task_id, load_height),
                            daemon=True,
                            name="ImageLoader"
                        )
                        thread.start()
                    except Exception as e:
                        logger.debug(f"检查图片缓存时出错（非阻塞）: {e}")
                        logger.info(f"已触发当前显示消息的图片异步加载: {image_path}")
        
        # 更新缓冲区中的消息图片路径
        # 对于速报缓冲区
        with win.report_buffer._lock:
            for msg in win.report_buffer.buffer:
                if (msg.source == message.source and 
                    msg.message_type == message.message_type):
                    msg.image_path = image_path
                    logger.debug(f"已更新缓冲区中消息的图片路径: {message.source}")
                    break
        
        logger.debug(f"已更新消息图片路径: {message.source} -> {image_path}")
    except Exception as e:
        logger.error(f"更新消息图片路径失败: {e}")
    

def switch_to_warning_mode(win, message: MessageItem, force_interrupt: bool = False):
    """
    切换到预警模式
    
    Args:
        message: 要显示的预警消息
        force_interrupt: 是否强制打断当前滚动（速报模式下收到预警时使用，不加入缓冲区）
    """
    try:
        if win.scrolling_text and message:
            # 确保加载状态被清除（如果没有图片）
            if not message.image_path:
                win.scrolling_text.set_loading(False)
            
            # 更新缓冲区的当前显示消息索引（供 get_next 轮播使用；速报打断时消息已先加入缓冲区）
            found_index = -1
            with win.warning_buffer._lock:
                for i, msg in enumerate(win.warning_buffer.buffer):
                    if id(msg) == id(message) or msg.is_same_event(message):
                        found_index = i
                        break
                
                if found_index >= 0:
                    win.warning_buffer.current_index = found_index
                    win.warning_buffer._current_displaying_msg_id = id(win.warning_buffer.buffer[found_index])
                    logger.debug(f"更新预警缓冲区当前显示消息: 索引={found_index}, 数据源={message.source}")
                else:
                    win.warning_buffer._current_displaying_msg_id = id(message)
                    logger.debug(f"预警消息未在缓冲区中找到，已更新当前显示消息ID: 数据源={message.source}")

            # 告警序列（阶段一/二/三）由 AlertController 驱动字幕；勿在此处 update_text 覆盖，否则会盖住分段提示且左侧闪烁看似「不工作」
            if win.alert_controller is not None and win.alert_controller.alert_sequence_active():
                win.current_display_type = 'warning'
                win._current_displaying_message = message
                if message.message_type == 'warning' and message.first_displayed_at is None:
                    message.first_displayed_at = time.time()
                win._pending_update_message = None
                logger.debug(
                    "【当前显示-预警】告警序列进行中，已同步缓冲区状态，跳过重复 update_text"
                )
                return

            # force_interrupt：立即打断当前滚动；否则等待当前滚动结束
            prev_msg = win._current_displaying_message
            warn_seg = (
                win._warning_display_segments(message)
                if message.message_type == "warning"
                else None
            )
            ut_kw2: Dict[str, Any] = dict(
                image_path=message.image_path,
                force=force_interrupt,
                message_type=message.message_type,
                parsed_data=message.parsed_data,
                fallback_image_path=getattr(message, "fallback_image_path", None),
                image_after_text=getattr(message, "image_after_text", False),
            )
            if warn_seg:
                ut_kw2["text_color_segments"] = warn_seg
            success = win.scrolling_text.update_text(
                message.text, message.color, **ut_kw2
            )
            if success:
                win.current_display_type = 'warning'
                win._current_displaying_message = message
                if message.message_type == 'warning' and message.first_displayed_at is None:
                    message.first_displayed_at = time.time()
                win._pending_update_message = None  # 清除待更新消息
                logger.info(f"【当前显示-预警】{message.text} | 预警缓冲区: {win.warning_buffer.size()}")
                # 使用WARNING级别记录切屏日志，便于长期追踪上古bug（会写入日志文件）
                prev_source = prev_msg.source if prev_msg else 'None'
                prev_type = prev_msg.message_type if prev_msg else 'None'
                prev_event = prev_msg.event_id if prev_msg else ''
                logger.warning(
                    f"[切屏-预警] from source={prev_source}, type={prev_type}, event_id={prev_event} "
                    f"to source={message.source}, type={message.message_type}, event_id={message.event_id}"
                )
            else:
                # 即使更新失败，也记录日志，但保持状态
                logger.warning(f"预警消息更新失败（可能正在滚动）: {message.text}，将在下次滚动完成时重试")
                # 确保状态正确，即使更新失败
                win.current_display_type = 'warning'
                win._current_displaying_message = message
    except Exception as e:
        logger.error(f"切换到预警模式失败: {e}", exc_info=True)


def switch_to_report_mode(win):
    """切换到轮播模式"""
    try:
        if not win._report_order_ready:
            win._hold_loading_until_order_ready()
            win._switching_to_report = False
            return
        if win._display_type_is_warning_or_test(win.current_display_type):
            # 从预警模式（含设置页 test 模拟态）切换到速报模式，应该从第一条消息开始
            # 防止重复调用
            if win._switching_to_report:
                logger.debug("正在切换到速报模式，忽略重复调用")
                return
            
            if win.report_buffer.size() > 0:
                if win.scrolling_text and not win.scrolling_text.is_scrolling():
                    win._switching_to_report = True
                    try:
                        # 尽量减少锁的持有时间
                        current_msg = None
                        with win.report_buffer._lock:
                            if win.report_buffer.buffer:
                                # 从预警切换到速报，重置索引为0
                                win.report_buffer.current_index = 0
                                current_msg = win.report_buffer.buffer[0]
                        
                        # 在锁外调用可能阻塞的操作
                        if current_msg and win.scrolling_text:
                            win._do_switch_to_report(current_msg)
                        else:
                            win._switching_to_report = False
                    except Exception as e:
                        logger.error(f"获取速报消息失败: {e}", exc_info=True)
                        win._switching_to_report = False
            else:
                win._switching_to_report = False
            return
        
        if win._switching_to_report:
            return
        
        if win.report_buffer.size() > 0:
            # 只有在当前没有滚动时才切换，否则等待滚动完成
            if win.scrolling_text and win.scrolling_text.is_scrolling():
                logger.debug("当前正在滚动，等待滚动完成后再切换速报消息")
                win._switching_to_report = False
                return
            
            # 已经在速报模式，不需要重置索引，继续轮播
            # 索引会在 get_next() 中自动更新
            win._switching_to_report = False
        else:
            win._switching_to_report = False
    except Exception as e:
        logger.error(f"切换到速报模式失败: {e}", exc_info=True)
        win._switching_to_report = False
    

def do_switch_to_report(win, current_msg: MessageItem):
    """实际执行切换到轮播模式"""
    try:
        if current_msg and win.scrolling_text:
            win._stop_alert_flash_sync()
            # 确保加载状态被清除
            win.scrolling_text.set_loading(False)
            # 速报消息不强制，确保上一条滚动完
            # 但如果当前没有滚动，应该可以立即显示
            is_scrolling = win.scrolling_text.is_scrolling()
            logger.info(f"切换到速报模式，图片路径: {current_msg.image_path if current_msg.image_path else '无'}, 消息类型: {current_msg.message_type}")
            prev_msg = win._current_displaying_message
            success = win.scrolling_text.update_text(
                current_msg.text,
                current_msg.color,
                current_msg.image_path,
                force=not is_scrolling,
                message_type=current_msg.message_type,
                parsed_data=current_msg.parsed_data,
                fallback_image_path=getattr(current_msg, 'fallback_image_path', None),
                image_after_text=getattr(current_msg, 'image_after_text', False)
            )
            if success:
                win._assign_current_display_type("report")
                win._current_displaying_message = current_msg
                win._pending_update_message = None  # 清除待更新消息
                # 从预警切入速报：新开一轮并标记首条已播，避免 get_next 再播一次
                win.report_buffer.begin_round_with(current_msg)
                # 显示当前正在轮播的数据
                logger.info(f"【当前轮播】{current_msg.text} | 数据源: {current_msg.source} | 缓冲区大小: {win.report_buffer.size()}")
                # 记录速报模式下的切屏行为（从预警或上一条速报切到当前速报）
                prev_source = prev_msg.source if prev_msg else 'None'
                prev_type = prev_msg.message_type if prev_msg else 'None'
                prev_event = prev_msg.event_id if prev_msg else ''
                logger.warning(
                    f"[切屏-速报] from source={prev_source}, type={prev_type}, event_id={prev_event} "
                    f"to source={current_msg.source}, type={current_msg.message_type}, event_id={current_msg.event_id}"
                )
            else:
                logger.warning(f"速报消息更新失败: {current_msg.source} - {current_msg.text} (正在滚动: {is_scrolling})")
    except Exception as e:
        logger.error(f"更新滚动文本失败: {e}")
    finally:
        win._switching_to_report = False


def show_cancellation_notice(win, source_name: str, cancelled_message: Optional[MessageItem] = None):
    """
    立即展示取消报通知，并撤回当前预警
    """
    if not win.scrolling_text:
        return
    
    try:
        # 获取原消息前缀，保持显示一致
        prefix = None
        if cancelled_message and cancelled_message.text:
            text = cancelled_message.text
            if '】' in text:
                prefix = text.split('】', 1)[0] + '】'
        if not prefix:
            org = str(source_name or "").strip()
            if org.endswith("预警") or org.endswith("速报") or org.startswith("【"):
                prefix = org if org.startswith("【") else f"【{org}】"
            else:
                prefix = f"【{org}预警】" if org else "【地震预警】"
        
        notice_text = f"{prefix}收到取消报，撤回当前预警信息"
        notice_color = win.config.message_config.warning_color
        
        logger.info(f"展示取消报通知: {notice_text}")
        win.scrolling_text.update_text(
            notice_text,
            notice_color,
            image_path=None,
            force=True,
            message_type='warning',
            parsed_data=None
        )
        
        # 当前显示内容已撤回
        win._current_displaying_message = None
        win._pending_update_message = None
        win.current_display_type = 'warning'
    except Exception as e:
        logger.error(f"展示取消报通知失败: {e}")


def start_deferred_report_image_render(win, msg_item: MessageItem):
    """在后台线程生成 CMT 沙滩球或 CENC 烈度图，完成后更新消息项"""
    if not msg_item.parsed_data:
        return

    def render_worker():
        """后台线程：生成沙滩球或烈度图并回主线程更新消息项。"""
        image_path = None
        pd = msg_item.parsed_data
        try:
            source_type = pd.get('source_type', '')
            if pd.get('nodal_plane_1'):
                from utils.beachball import render_beachball_to_file
                nodal_plane_1 = pd.get('nodal_plane_1') or (pd.get('raw_data') or {}).get('nodalPlane1', '')
                if nodal_plane_1:
                    image_path = render_beachball_to_file(
                        nodal_plane_1,
                        parsed_data=pd,
                        event_id=pd.get('event_id') or None,
                    )
            elif source_type == 'cenc-ir':
                from utils.cenc_station_intensity_map import render_cenc_station_map_to_file
                image_path = render_cenc_station_map_to_file(pd)
        except Exception as e:
            logger.warning(f"异步生成速报配图失败 ({msg_item.source}): {e}")
        if image_path:
            def apply_update():
                """回主线程：将生成的配图路径写入当前消息项，并丢掉大体积原始字段。"""
                msg_item.image_after_text = True
                win._update_message_image_path(msg_item, image_path)
                # 台站列表 / raw_data 仅用于出图，出图后从缓冲中剔除以省内存
                pd_keep = msg_item.parsed_data
                if isinstance(pd_keep, dict):
                    for heavy_key in (
                        "stations",
                        "station_list",
                        "StationList",
                        "raw_data",
                        "raw",
                        "intensity_map",
                    ):
                        pd_keep.pop(heavy_key, None)
                logger.info(f"✓ 速报配图已异步生成: {image_path}")
            QTimer.singleShot(0, apply_update)

    threading.Thread(
        target=render_worker,
        daemon=True,
        name="ReportImageRenderer",
    ).start()
    

def clean_expired_warnings(win) -> bool:
    """
    清理过期的预警消息
    
    Returns:
        bool: 如果清理后预警缓冲区为空且需要切换到速报模式，返回True；否则返回False
    """
    try:
        import time
        
        expired_count = 0
        current_msg_expired = False
        
        with win.warning_buffer._lock:
            valid_messages = []
            for msg in win.warning_buffer.buffer:
                if win._is_warning_still_valid(msg):
                    valid_messages.append(msg)
                else:
                    expired_count += 1
                    logger.debug(f"移除过期预警消息: {msg.text}")
                    # 检查当前显示的消息是否过期
                    if (win._current_displaying_message and 
                        msg.is_same_event(win._current_displaying_message)):
                        current_msg_expired = True
            
            if expired_count > 0:
                win.warning_buffer.buffer = valid_messages
                # 重置索引
                if win.warning_buffer.current_index >= len(win.warning_buffer.buffer):
                    win.warning_buffer.current_index = 0
                logger.info(f"清理了 {expired_count} 条过期预警消息，剩余: {len(win.warning_buffer.buffer)}")
                
                # 如果当前显示的消息已过期，标记需要切换
                if current_msg_expired:
                    logger.info("当前显示的预警消息已过期，需要切换到速报模式")
                    win._stop_alert_flash_sync()
                
                # 如果清理后预警缓冲区为空，且当前显示的是预警，需要切换到速报
                if len(win.warning_buffer.buffer) == 0 and win._display_type_is_warning_or_test(
                    win.current_display_type
                ):
                    logger.info("清理过期预警后，预警缓冲区已空，准备切换到速报模式")
                    win._stop_alert_flash_sync()
                    return True
        
        return False
    except Exception as e:
        logger.error(f"清理过期预警消息失败: {e}")
        return False
    

def is_warning_still_valid(win, message: MessageItem) -> bool:
    """
    检查预警消息是否仍然有效（展示侧）。

    - 发震时间有效期为主硬上限（与入口 format / WS 丢弃一致，含分源窗口）。
    - 「最少展示时长」仅在发震已过期时提供宽限，且宽限不超过该源发震有效期窗口，
      避免把最少展示设成 60 分钟后，把已过期 JMA 继续滚十几分钟。
    - 无发震时间时：已展示则按最少展示时长截止；未展示则默认有效。
    """
    try:
        if getattr(
            win.config.message_config,
            "disable_warning_expiry_for_test",
            False,
        ):
            return True
        inactivity_limit = getattr(
            win.config.message_config, "max_warning_inactivity_time", 600
        )
        if message.timestamp and (time.time() - message.timestamp) > inactivity_limit:
            logger.debug(
                f"预警无活动超时: 距上次更新 {time.time() - message.timestamp:.0f}s"
            )
            return False

        msg_cfg = win.config.message_config
        data: Dict[str, Any] = dict(message.parsed_data or {})
        shock_time_str = message.shock_time or data.get("shock_time") or ""
        if not shock_time_str:
            import re
            time_patterns = [
                r'，(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{1,2}:\d{1,2})',
                r'(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{1,2}:\d{1,2})',
            ]
            for pattern in time_patterns:
                match = re.search(pattern, message.text or "")
                if match:
                    shock_time_str = match.group(1)
                    break
        if shock_time_str:
            data["shock_time"] = shock_time_str
        source_type = (
            str(data.get("source_type") or message.source or "").strip()
        )
        if source_type:
            data["source_type"] = source_type

        rem = warning_shock_validity_remaining_seconds(data, msg_cfg)
        min_display = float(getattr(msg_cfg, "warning_min_display_seconds", 300) or 300)
        validity_window = warning_shock_validity_max_seconds(source_type, msg_cfg)
        # 宽限不超过发震有效期窗口（默认 300s），防止「最少展示」被设成 1 小时拖死滚动
        grace = min(min_display, validity_window)

        if message.first_displayed_at is not None:
            displayed_seconds = time.time() - message.first_displayed_at
            if rem is None:
                # 无发震时间：仅按最少展示时长截止
                if displayed_seconds < min_display:
                    logger.debug(
                        f"预警无发震时间，仍在最少展示期内: 已展示 {displayed_seconds:.0f}秒"
                    )
                    return True
                logger.debug(
                    f"预警无发震时间且已展示满 {min_display:.0f} 秒，视为过期"
                )
                return False
            if rem > 0:
                logger.debug(
                    f"预警发震窗口内仍有效: 剩余 {rem:.0f}秒, 已展示 {displayed_seconds:.0f}秒"
                )
                return True
            # 发震已过期：仅宽限期内保留
            if displayed_seconds < grace:
                logger.debug(
                    f"预警发震已过期，仍在最少展示宽限期: "
                    f"已展示 {displayed_seconds:.0f}/{grace:.0f}秒"
                )
                return True
            logger.info(
                f"预警消息已过期: shock_time={shock_time_str}, "
                f"发震窗口剩余={rem:.0f}s, 已展示={displayed_seconds:.0f}s"
            )
            return False

        # 未首次展示：只看发震窗口（与入口一致）
        if rem is None:
            logger.debug(
                f"无法提取预警消息的发震时间，默认有效: {message.text}"
            )
            return True
        if rem > 0:
            logger.debug(
                f"预警消息仍然有效: {shock_time_str}, 剩余时间: {rem:.0f}秒"
            )
            return True
        logger.info(
            f"预警消息已过期: {shock_time_str}, 发震窗口剩余: {rem:.0f}秒"
        )
        return False
    except Exception as e:
        logger.error(f"检查预警有效性失败: {e}")
        # 出错时默认有效，避免误删除
        return True


def _warning_display_segments(win, message: MessageItem):
    """预警轮播/切屏时复用与告警序列阶段一/二一致的白字安全提示分段。"""
    try:
        if str(getattr(message, "message_type", "") or "") != "warning":
            return None
        if not getattr(win.config.alert_config, "enabled", False):
            return None
        pd = getattr(message, "parsed_data", None) or {}
        return build_warning_hint_segments(
            win.config, pd, None, message.text or ""
        )
    except Exception as e:
        logger.debug(f"_warning_display_segments 失败: {e}")
        return None


def _display_type_is_warning_or_test(t):
    """是否为预警展示态：正式 warning（含书写为 Warning）、设置页模拟 test。"""
    if not isinstance(t, str) or not t:
        return False
    return t.lower() in ("warning", "test")


def _display_mode_like_report_for_incoming_warning(t):
    """与速报轮播相同、收到真预警时可打断的模式（含 test 模拟态）。"""
    if t is None or t == "loading":
        return True
    if isinstance(t, str):
        return t.lower() in ("report", "test")
    return False


def _stop_alert_flash_sync(win) -> None:
    """结束告警序列并关闭左侧「地震预警」条（与预警过期、warning→report 切换一致）。"""
    if win.alert_controller is not None:
        try:
            win.alert_controller.cancel()
        except Exception:
            pass
    if win.scrolling_text is not None:
        try:
            fn = getattr(
                win.scrolling_text, "set_lead_earthquake_badge_flashing", None
            )
            if fn is not None:
                fn(False)
        except Exception:
            pass

def assign_current_display_type(win, new_type) -> None:
    """统一写入 current_display_type；预警态切速报时结束闪烁条。"""
    prev = getattr(win, "current_display_type", None)
    if _display_type_is_warning_or_test(prev) and new_type == "report":
        _stop_alert_flash_sync(win)
    win.current_display_type = new_type
