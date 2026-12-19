#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗消息定时派发：从队列取批并写入缓冲/切换显示。"""
from __future__ import annotations

import threading

from PyQt5.QtCore import QTimer

from utils.logger import get_logger

logger = get_logger()

def schedule_message_processing(win):
    """启动消息处理循环"""
    def process_messages():
        """定时从队列批量取消息并分类写入缓冲区、驱动字幕切换。"""
        if not win.running:
            return
        
        try:
            new_messages = []
            max_batch_size = 5  # 增加批量大小，减少处理频率
            count = 0
            while count < max_batch_size:
                try:
                    msg = win.message_queue.get(block=False)
                    if msg is None:
                        break
                    new_messages.append(msg)
                    count += 1
                except Exception:
                    # 队列为空或其他异常，退出循环
                    break
            
            if new_messages:
                logger.info(f"开始处理 {len(new_messages)} 条新消息")
                
                # 分类消息
                warning_messages = []
                weather_messages = []
                report_messages = []
                
                for msg in new_messages:
                    if msg.message_type == 'warning':
                        warning_messages.append(msg)
                    elif msg.message_type == 'weather':
                        weather_messages.append(msg)
                    else:
                        report_messages.append(msg)
                
                will_update_text = False
                
                # 处理预警消息
                if warning_messages:
                    # 【速报/初始状态下收到预警】立即切换，且必须加入缓冲区，否则滚动完成后会因 buffer 为空而切回速报
                    if win._display_mode_like_report_for_incoming_warning(win.current_display_type):
                        from .message_manager import get_source_priority
                        # 先加入缓冲区，确保滚动完成后能继续显示预警（而非切回速报）
                        replace_results = win.warning_buffer.batch_replace_by_source(warning_messages)
                        logger.info(
                            f"预警入缓冲区（打断速报模式）: total={len(warning_messages)}, "
                            f"updated={sum(1 for r in replace_results if r)}, "
                            f"added={sum(1 for r in replace_results if not r)}, "
                            f"buffer_size={win.warning_buffer.size()}, "
                            f"sources={[m.source for m in warning_messages]}"
                        )
                        first_warning = sorted(warning_messages, key=lambda m: get_source_priority(m.source))[0]
                        if win.scrolling_text and first_warning:
                            win._switch_to_warning_mode(first_warning, force_interrupt=True)
                            logger.info(
                                f"[速报-打断] 收到预警立即切换: {first_warning.source} | {first_warning.text}"
                            )
                    else:
                        # 【预警模式下】保持原有逻辑：加入缓冲区，按轮播规则切换
                        results = win.warning_buffer.batch_replace_by_source(warning_messages)
                        updated = 0
                        added = 0
                        for i, msg in enumerate(warning_messages):
                            replaced = results[i] if i < len(results) else False
                            if replaced:
                                updated += 1
                                logger.debug(
                                    f"预警数据源【{msg.source}】消息已更新: "
                                    f"event_id={msg.event_id}, shock_time={msg.shock_time}, text={msg.text}"
                                )
                            else:
                                added += 1
                                logger.debug(
                                    f"新增预警数据源【{msg.source}】消息: "
                                    f"event_id={msg.event_id}, shock_time={msg.shock_time}, text={msg.text}"
                                )
                        logger.info(
                            f"预警入缓冲区（预警模式）: total={len(warning_messages)}, "
                            f"updated={updated}, added={added}, buffer_size={win.warning_buffer.size()}"
                        )
                        
                        # 预警消息的“update 更新报”不应打断当前正在滚动的同一事件
                        if win.scrolling_text:
                            need_switch = False
                            if (win._current_displaying_message is None or
                                win._current_displaying_message.message_type != 'warning'):
                                need_switch = True
                            else:
                                current_warning = win._current_displaying_message
                                for msg in warning_messages:
                                    if not msg.is_same_event(current_warning):
                                        need_switch = True
                                        break
                            
                            if need_switch:
                                first_warning = None
                                with win.warning_buffer._lock:
                                    if win.warning_buffer.buffer:
                                        first_warning = win.warning_buffer.buffer[0]
                                
                                if first_warning:
                                    if not win.scrolling_text.is_scrolling():
                                        win._switch_to_warning_mode(first_warning)
                                        win.current_display_type = 'warning'
                                        logger.info(
                                            f"收到 {len(warning_messages)} 条预警消息，开始播放排序后的第一条预警"
                                        )
                                    else:
                                        logger.info(
                                            f"收到 {len(warning_messages)} 条预警消息，已有内容正在滚动，新预警已加入缓冲区等待当前滚动结束"
                                        )
                                else:
                                    logger.warning("预警缓冲区为空，无法切换显示")
                            else:
                                # 同一事件更新报：根据「收到预警更新报立即切换」设置决定是否立即打断
                                if getattr(win.config.message_config, 'show_one_alert_per_received', False):
                                    first_warning = None
                                    with win.warning_buffer._lock:
                                        if win.warning_buffer.buffer:
                                            first_warning = win.warning_buffer.buffer[0]
                                    if first_warning:
                                        win._switch_to_warning_mode(first_warning, force_interrupt=True)
                                        logger.info(
                                            f"[收到预警更新报立即切换] 同事件更新报立即打断并更新: {first_warning.source} | {first_warning.text}"
                                        )
                                else:
                                    logger.info(
                                        f"收到 {len(warning_messages)} 条预警更新报（同一事件），已后台替换缓冲区，不打断当前正在滚动的内容"
                                    )
                    will_update_text = True
                
                # 处理气象预警和速报消息：速报始终入队；气象预警仅在非自定义或开启「预警后限时显示速报再回自定义」时入队
                use_custom = getattr(win.config.message_config, 'use_custom_text', False)
                return_after_warning = getattr(win.config.message_config, 'custom_text_return_after_warning', False)
                allow_weather = not use_custom or (use_custom and return_after_warning)
                all_messages = (weather_messages if allow_weather else []) + report_messages
                if all_messages:
                    
                    # 对于气象预警/海啸预警消息，检查图片路径并预加载；气象预警无图时异步获取
                    for msg in all_messages:
                        if msg.message_type == 'weather':
                            logger.info(f"处理气象预警消息: 数据源={msg.source}, 图片路径={msg.image_path if msg.image_path else '无'}, parsed_data={'有' if msg.parsed_data else '无'}")
                            # 主线程中再次触发 NMC URL 预加载，使 start() 立即执行，尽早开始网络请求
                            if msg.image_path and msg.image_path.startswith(('http://', 'https://')) and win.scrolling_text and hasattr(win.scrolling_text, 'preload_image_url'):
                                win.scrolling_text.preload_image_url(msg.image_path)
                        # 速报带远程图片（如海啸 logoUrl）同样预加载
                        if msg.message_type == 'report' and msg.image_path and msg.image_path.startswith(('http://', 'https://')) and win.scrolling_text and hasattr(win.scrolling_text, 'preload_image_url'):
                            win.scrolling_text.preload_image_url(msg.image_path)

                        if msg.message_type == 'weather' and not msg.image_path and msg.parsed_data:
                            # 在后台线程中异步获取图片路径
                            def get_image_path_async(msg_item=msg):
                                """后台线程：解析气象预警图片 URL 并回主线程更新。"""
                                try:
                                    image_path = win.message_processor.get_weather_image_path(msg_item.parsed_data)
                                    if image_path:
                                        # 在主线程中更新图片路径
                                        QTimer.singleShot(0, lambda path=image_path, m=msg_item: win._update_message_image_path(m, path))
                                        logger.debug(f"异步获取气象预警图片路径成功: {image_path}")
                                except Exception as e:
                                    logger.error(f"异步获取气象预警图片路径失败: {e}")
                            
                            # 使用线程异步执行，避免阻塞
                            thread = threading.Thread(target=get_image_path_async, daemon=True, name="WeatherImagePathLoader")
                            thread.start()
                        elif msg.message_type == 'report' and not msg.image_path and msg.parsed_data:
                            st = msg.parsed_data.get('source_type', '')
                            if st == 'cenc-ir' or msg.parsed_data.get('nodal_plane_1'):
                                win._start_deferred_report_image_render(msg)
                    
                    # 检查是否正在滚动
                    is_scrolling = win.scrolling_text and win.scrolling_text.is_scrolling()
                    
                    # 按数据源批量替换消息
                    update_results = win.report_buffer.batch_replace_by_source(all_messages)
                    
                    # 检查是否有消息更新，并处理当前正在显示的数据源
                    for i, msg in enumerate(all_messages):
                        if update_results[i]:
                            logger.info(f"收到数据源更新 【{msg.source}】: {msg.text}")
                            
                            # 对于气象预警，确保图片已匹配（如果已获取）
                            if msg.message_type == 'weather':
                                # 从缓冲区中获取实际的消息（因为batch_replace_by_source可能已经替换了）
                                buffer_msg = win.report_buffer.find_by_source(msg.source)
                                if buffer_msg:
                                    logger.info(f"气象预警缓冲区消息: 数据源={buffer_msg.source}, 图片路径={buffer_msg.image_path if buffer_msg.image_path else '无'}")
                                if msg.image_path:
                                    logger.info(f"气象预警更新消息已包含图片路径: {msg.image_path}")
                                else:
                                    logger.debug(f"气象预警更新消息图片路径正在异步获取中...")
                            
                            # 检查当前正在显示的消息是否来自同一数据源
                            is_currently_displaying_source = (win._current_displaying_message and 
                                                              win._current_displaying_message.source == msg.source)
                            
                            if is_currently_displaying_source:
                                # 仅「同事件」更新才挂 pending：滚完后重显最新报
                                # 不同事件（尤其气象换条）只改缓冲，等下一轮该 source 槽位再播，避免连播占坑
                                updated_msg = win.report_buffer.find_by_source(msg.source)
                                if updated_msg and win._current_displaying_message and updated_msg.is_same_event(win._current_displaying_message):
                                    win._pending_update_message = updated_msg
                                    logger.debug(f"[{msg.source}] 同事件更新，等待轮播完成后刷新")
                                elif updated_msg:
                                    logger.debug(f"[{msg.source}] 不同事件，已静默更新缓冲区，不打断当前轮播")
                                else:
                                    logger.warning(f"无法在缓冲区中找到更新后的消息: {msg.source}")
                            else:
                                # 如果不在显示该数据源的消息，已静默更新缓冲区，不打断当前轮播
                                logger.debug(f"数据源【{msg.source}】不在显示，已静默更新缓冲区，不打断当前轮播")
                    
                    if not warning_messages:
                        # 只有在当前没有滚动时才切换，否则等待滚动完成
                        if not is_scrolling:
                            # 延迟执行，避免阻塞UI
                            QTimer.singleShot(100, win._switch_to_report_mode)
                        else:
                            logger.debug("当前正在滚动，等待滚动完成后再切换速报消息")
                    will_update_text = True
                    
                    # 记录添加到缓冲区的消息
                    sources = [msg.source for msg in all_messages]
                    logger.info(f"已添加 {len(all_messages)} 条消息到速报缓冲区: {sources}")
                    logger.info(f"当前速报缓冲区大小: {win.report_buffer.size()}")
                
                logger.debug(f"处理了{len(new_messages)}条消息")
        
        except Exception as e:
            logger.error(f"处理消息时出错: {e}", exc_info=True)

        win._maybe_open_report_order()
        
        # 继续处理（增加延迟，减少CPU占用）
        if win.running:
            QTimer.singleShot(100, process_messages)
    
    # 延迟启动，避免初始化时阻塞
    QTimer.singleShot(500, process_messages)
    
