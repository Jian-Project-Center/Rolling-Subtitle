#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗消息管线：门控过滤、入队、缓冲清理、定时派发。"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from PyQt5.QtCore import QTimer

from config import (
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDER_CAPQHT,
    NOWQUAKE_CENCINT_WSS_URL,
    EQSC_WS_URL,
    JIAN_TYPHOON_HTTP,
    PANCAKES_WS_ALL_URL,
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
    WOLFX_CENC_EQLIST_URL,
    WOLFX_JMA_EQLIST_URL,
    active_weather_source,
    weather_provider_for_parsed,
    main_jma_report_enabled,
    p2p_jma_report_enabled,
    any_jian_source_enabled,
    jian_internal_enabled,
    any_capqht_source_enabled,
    capqht_internal_enabled,
    wolfx_master_enabled,
    pancakes_master_enabled,
)
from utils.logger import get_logger
from utils.geo_utils import should_accept_message
from utils.audio_alert import play_jma_eew_alert_sound, play_nhk_news_bell
from utils.tts_alert import trigger_alert_feedback
from utils.desktop_notify import show_event_notification
from gui.message_manager import MessageItem

logger = get_logger()

# 过期预警入口日志降噪：同一 event 10 分钟内只 WARN 一次
_EXPIRED_WARNING_LOG: Dict[str, float] = {}
_EXPIRED_WARNING_LOG_TTL_SEC = 600

# 切换主提供者时仍可保留的全局辅助源（与设置页「始终可用」一致）
_GLOBAL_BUFFER_SOURCES: Set[str] = {
    "__custom_text__",
    "jian_typhoon",
    "cenc-ir",
    "p2pquake",
    "p2pquake_ws",
    "p2pquake_tsunami",
    # EQSC 各子源（全局辅助 WebSocket）
    "eqsc_jma_eew",
    "eqsc_cea",
    "eqsc_cea_pr",
    "eqsc_cwa_eew",
    "eqsc_jma_report",
    "eqsc_jma_tsunami",
    "eqsc_cenc",
    "eqsc_cenc_ir",
    "eqsc_cwa",
    "eqsc_hko",
    "eqsc_usgs",
    "eqsc_emsc",
    "eqsc_typhoon",
    "eqsc_volcano",
    # PancakesAPI
    "pancakes",
    "pancakes_gq",
    "custom",
    "globalquake",
}
# 入队时始终保留的溯源字段（避免速报不存 parsed_data 导致切换后无法识别归属）
_MSG_PROVENANCE_KEYS: Tuple[str, ...] = (
    "source_type",
    "whews",
    "eqsc",
    "jian",
    "capqht",
    "pancakes",
    "type",
    "event_id",
    "is_tsunami",
)
# 跨源融合字段（速报也入库，供 event_id 缺失时按时空接近合并）
_MSG_FUSION_KEYS: Tuple[str, ...] = (
    "latitude",
    "longitude",
    "magnitude",
    "shock_time",
    "place_name",
    "updates",
    "info_type",
    "infoTypeName",
    "type",
)


def _log_expired_warning_ignored(source_name: str, parsed_data: Dict[str, Any]) -> None:
    """记录被丢弃的过期预警（带降噪，避免同事件重复刷屏）。"""
    event_id = str(parsed_data.get("event_id") or "").strip()
    source_type = str(parsed_data.get("source_type") or "").strip()
    place_name = parsed_data.get("place_name")
    key = f"{source_type}|{event_id}" if event_id else f"{source_name}|{source_type}|{place_name}"
    msg = (
        f"预警消息已过期（on_message_received 阶段），忽略: "
        f"source={source_name}, source_type={source_type}, "
        f"place_name={place_name}, event_id={event_id}"
    )
    now = time.time()
    if parsed_data.get("_suppress_tts"):
        logger.debug(msg)
        return
    last = _EXPIRED_WARNING_LOG.get(key)
    if last is not None and now - last < _EXPIRED_WARNING_LOG_TTL_SEC:
        logger.debug(msg)
        return
    logger.warning(msg)
    _EXPIRED_WARNING_LOG[key] = now



def is_global_buffer_source(source_name: str, parsed_data: Optional[Dict[str, Any]] = None) -> bool:
    """判断消息是否属于全局辅助源（台风 / 烈度 / P2P 等）。"""
    sn = (source_name or "").strip()
    st = ""
    if isinstance(parsed_data, dict):
        st = (parsed_data.get("source_type") or "").strip()
    return sn in _GLOBAL_BUFFER_SOURCES or st in _GLOBAL_BUFFER_SOURCES





def process_message_received(win, source_name: str, parsed_data: Dict[str, Any]):
    """在主线程中处理数据源消息"""
    try:
        if isinstance(parsed_data, dict) and parsed_data.get("_order_gate") in (
            "jian_snapshot",
            "whews_snapshot",
            "capqht_snapshot",
        ):
            win._jian_snapshot_seen = True
            gate = parsed_data.get("_order_gate")
            logger.info(f"主源聚合快照已下发({gate})，等待缓冲排空后按优先级开播")
            win._maybe_open_report_order()
            return
        # 过期预警 / 批量状态补记：仅记「已解析」，不上屏
        if isinstance(parsed_data, dict) and (
            parsed_data.get("_ws_expired") or parsed_data.get("_parse_status_only")
        ):
            win._mark_source_parsed(source_name, parsed_data)
            return

        # 适配器已成功解析即记入会话状态（含 initial / 首连数组）。
        # 须在门控过滤之前，避免「解析成功却因互斥/总开关一直显示未解析」。
        win._mark_source_parsed(source_name, parsed_data)

        if not win._should_process_data_source_message(source_name, parsed_data):
            return

        message_type = parsed_data.get('type', 'report')
        if not should_accept_message(parsed_data, win.config, message_type):
            logger.debug(
                f"消息被过滤: source={source_name}, type={message_type}, "
                f"mag={parsed_data.get('magnitude')}, "
                f"place={parsed_data.get('place_name') or parsed_data.get('title')}"
            )
            return
        
        # 统一取消报：cancel / isCancel → 按 event_id 撤回缓冲与告警序列（JMA/GQ/Wolfx/P2P/EQSC 等）
        if message_type == "warning" and (
            parsed_data.get("cancel")
            or parsed_data.get("isCancel")
            or parsed_data.get("is_cancel")
        ):
            event_id = str(parsed_data.get("event_id") or "").strip()
            st_cancel = str(parsed_data.get("source_type") or "").strip()
            if event_id:
                try:
                    from utils.event_fusion import event_ids_match_for_fusion as _eid_match
                except Exception:
                    def _eid_match(a: str, b: str) -> bool:
                        return str(a or "") == str(b or "")

                current_msg = win._current_displaying_message
                current_msg_will_be_removed = bool(
                    current_msg
                    and _eid_match(str(current_msg.event_id or ""), event_id)
                )

                with win.warning_buffer._lock:
                    original_size = len(win.warning_buffer.buffer)
                    win.warning_buffer.buffer = [
                        msg
                        for msg in win.warning_buffer.buffer
                        if not _eid_match(str(msg.event_id or ""), event_id)
                    ]
                    removed_count = original_size - len(win.warning_buffer.buffer)
                    if removed_count > 0:
                        logger.info(
                            f"取消报：已从预警缓冲区移除 {removed_count} 条"
                            f"（source={source_name}, source_type={st_cancel}, event_id={event_id}）"
                        )
                    else:
                        logger.debug(
                            f"取消报：缓冲中未找到对应消息"
                            f"（source={source_name}, source_type={st_cancel}, event_id={event_id}）"
                        )
                    if win.warning_buffer.current_index >= len(win.warning_buffer.buffer):
                        win.warning_buffer.current_index = 0

                # 仅在实际撤掉缓冲/当前屏后登记，避免空取消误杀他源尚未到达的首报
                if removed_count > 0 or current_msg_will_be_removed:
                    win._remember_cancelled_warning(event_id)

                if current_msg_will_be_removed:
                    logger.info(
                        f"取消报：当前显示消息已撤回"
                        f"（source={source_name}, event_id={event_id}）"
                    )
                    notice_source = (
                        str(parsed_data.get("organization") or "").strip()
                        or st_cancel
                        or source_name
                    )
                    win._show_cancellation_notice(notice_source, current_msg)
                    if win.warning_buffer.size() == 0:
                        logger.info("取消报：预警缓冲区已空，切换到速报轮播模式")
                        win._after_warning_buffer_emptied()
                    elif win.warning_buffer.size() > 0:
                        next_msg = win.warning_buffer.get_next()
                        if next_msg:
                            if win.scrolling_text and not win.scrolling_text.is_scrolling():
                                win._switch_to_warning_mode(next_msg)
                            else:
                                logger.info(
                                    "取消报：已有内容正在滚动，新预警将在当前滚动结束后显示"
                                )

            try:
                if win.alert_controller is not None:
                    win.alert_controller.cancel(event_id or None)
            except Exception:
                pass
            return

        # 对于预警消息，先检查是否过期，避免将过期消息误报为格式化失败
        if message_type == 'warning':
            eid_live = str(parsed_data.get("event_id") or "").strip()
            if eid_live and win._is_warning_event_cancelled(eid_live):
                logger.debug(
                    f"已忽略已取消事件的后续预警: source={source_name}, "
                    f"source_type={parsed_data.get('source_type')}, event_id={eid_live}"
                )
                return
            logger.info(f"收到预警消息: source={source_name}, place_name={parsed_data.get('place_name')}, magnitude={parsed_data.get('magnitude')}, source_type={parsed_data.get('source_type')}")
            # 入口侧统一按发震时间窗口过滤预警：
            # - 全局默认窗口：warning_shock_validity_seconds
            # - Wolfx JMA 使用 warning_shock_validity_seconds_nied
            # - Wolfx 四川使用 warning_shock_validity_seconds_early_est
            if not win.message_processor._is_warning_valid(parsed_data):
                _log_expired_warning_ignored(source_name, parsed_data)
                return
        
        message = win.message_processor.format_message(parsed_data)
        if not message:
            # 只有在消息未过期但格式化失败时才记录警告
            logger.warning(f"[{source_name}] 消息格式化失败: {message_type}, parsed_data keys: {list(parsed_data.keys())}")
            return

        if isinstance(parsed_data, dict) and "intensity_result" in parsed_data:
            try:
                del parsed_data["intensity_result"]
            except Exception:
                pass

        if message_type in ("warning", "report", "weather"):
            trigger_alert_feedback(
                win.config,
                message_type,
                parsed_data,
                display_text=message,
            )
        if message_type == "warning":
            play_jma_eew_alert_sound(win.config, parsed_data=parsed_data)
        elif message_type == "report" and (parsed_data.get("source_type") or "").strip().lower() == "p2pquake":
            play_nhk_news_bell(win.config, parsed_data=parsed_data)
        if message_type == "warning":
            show_event_notification(
                win.config,
                "地震预警",
                message[:200],
            )
        
        # 对于预警消息，记录格式化成功的信息；按 AlertConfig 阈值触发告警序列
        if message_type == 'warning':
            logger.info(f"预警消息格式化成功: {message}")
            try:
                if win.alert_controller is not None:
                    win.alert_controller.trigger(
                        parsed_data,
                        None,
                        message,
                        win.config.message_config.warning_color,
                    )
            except Exception as e_int:
                logger.debug(f"触发告警序列失败（忽略，仅影响提示效果）: {e_int}")
        
        # 对于气象预警/海啸速报，传递 parsed_data 以提取动态颜色
        color = win.message_processor.get_message_color(
            message_type,
            parsed_data if message_type in ('weather', 'report') else None
        )
        # 图片路径不在on_message_received中同步获取，避免阻塞主线程
        # 图片路径将在消息处理循环中异步获取
        image_path = None
        fallback_image_path = None
        if message_type == 'weather':
            # 尝试快速获取图片路径（如果已经在缓存中或路径已知）
            # 如果获取失败，将在消息处理循环中异步获取
            try:
                image_path = win.message_processor.get_weather_image_path(parsed_data)
                if image_path:
                    logger.info(f"✓ 气象预警图片路径已获取: {image_path}")
                else:
                    logger.debug(f"气象预警图片路径未找到，将在消息处理循环中异步获取")
            except Exception as e:
                logger.warning(f"快速获取气象预警图片路径失败（将在消息处理循环中异步获取）: {e}")
                image_path = None
            
            # 延迟通知设置窗口更新气象预警图片（使用信号确保线程安全）
            # 使用QTimer.singleShot延迟执行，避免阻塞
            try:
                raw_data = parsed_data.get('raw_data', {})
                if raw_data:
                    QTimer.singleShot(0, lambda: win.weather_image_update.emit(raw_data))
            except Exception as e:
                logger.error(f"延迟通知设置窗口更新气象预警图片失败: {e}")
        elif message_type == 'report' and parsed_data.get('is_tsunami') and parsed_data.get('logo_url'):
            # 自然资源部海啸预警：使用 details.logoUrl 作为图标（海啸消息灰图标等）
            image_path = parsed_data.get('logo_url')
            if image_path:
                logger.info(f"✓ 海啸预警图标路径: {image_path}")
        # CMT / CENC 烈度图在 process_messages 中异步生成，避免阻塞主线程

        # 获取event_id（用于识别同一条地震事件的更新）
        event_id = parsed_data.get('event_id', '')
        # 获取发震时间（用于预警消息有效期检查）
        shock_time = parsed_data.get('shock_time', '')

        image_after_text = bool(
            message_type == 'report'
            and (
                False
                or parsed_data.get('source_type') == 'cenc-ir'
                or parsed_data.get('nodal_plane_1')
            )
        )
        pd_store = None
        if isinstance(parsed_data, dict):
            # 始终保留提供者溯源字段，供主源切换时清理缓冲、拦截窜数据
            pd_store = {
                k: parsed_data[k]
                for k in _MSG_PROVENANCE_KEYS
                if k in parsed_data
            }
            if message_type in ("weather", "warning"):
                # 精简入库：剔除 raw_data 等大字段，保留轮播/白字提示所需键
                try:
                    from utils.memory_policy import slim_parsed_for_storage
                    slim = slim_parsed_for_storage(parsed_data, message_type)
                    if slim:
                        pd_store = dict(slim)
                        for k in _MSG_PROVENANCE_KEYS:
                            if k in parsed_data:
                                pd_store[k] = parsed_data[k]
                    else:
                        pd_store = dict(parsed_data)
                        pd_store.pop("raw_data", None)
                except Exception:
                    pd_store = dict(parsed_data)
                    pd_store.pop("raw_data", None)
            elif message_type == 'report' and (
                False
                or parsed_data.get('source_type') == 'cenc-ir'
                or parsed_data.get('nodal_plane_1')
            ):
                pd_store = dict(parsed_data)
            elif parsed_data.get("is_tsunami"):
                # 海啸：保留级别着色与图标，避免轮播/重绘时退回默认速报色
                pd_store = dict(pd_store)
                pd_store["is_tsunami"] = True
                for _k in (
                    "logo_url",
                    "tsunami_warning_level",
                    "tsunami_level",
                    "tsunami_level_raw",
                ):
                    if _k in parsed_data and parsed_data.get(_k) not in (None, ""):
                        pd_store[_k] = parsed_data.get(_k)
            # 速报跨源融合：必须保留发震时空/震级等，否则 CAPQHT 与 Wolfx 等同机构通道会双播
            if message_type == "report":
                pd_store = dict(pd_store or {})
                for k in _MSG_FUSION_KEYS:
                    if k in parsed_data and parsed_data.get(k) not in (None, ""):
                        pd_store[k] = parsed_data[k]
        # 预警有效期与速报跨源融合都依赖发震时间（勿再对速报置空）
        shock_time_store = str(shock_time or "").strip() or None
        msg_item = MessageItem(
            text=message,
            color=color,
            timestamp=time.time(),
            message_type=message_type,
            source=source_name,
            image_path=image_path,
            fallback_image_path=fallback_image_path if message_type == 'weather' else None,
            image_after_text=image_after_text,
            event_id=event_id,
            shock_time=shock_time_store,
            parsed_data=pd_store,
        )
        
        # 对于气象预警，记录图片路径信息并预加载 NMC URL 到缓存，轮播到该条时可立即显示图标
        if message_type == 'weather':
            logger.info(f"创建气象预警MessageItem: 数据源={source_name}, 图片路径={image_path if image_path else '无'}, parsed_data={'有' if parsed_data else '无'}")
        # 气象预警/海啸预警：远程 URL 统一在此预加载（与气象预警图片解析同顺序，确保首次轮播可命中缓存）
        if image_path and image_path.startswith(('http://', 'https://')) and win.scrolling_text and hasattr(win.scrolling_text, 'preload_image_url'):
            win.scrolling_text.preload_image_url(image_path)

        if win.message_queue.put(msg_item, block=False):
            # 只保留“新预警”的日志；速报(report)的“收到新消息”日志不再输出
            if message_type == 'warning':
                logger.info(f"收到新预警消息 【{source_name}】: {message}")
            elif message_type == 'weather':
                logger.info(f"收到新气象预警消息 【{source_name}】: {message}")
        else:
            logger.warning("消息队列已满，丢弃消息")
    except Exception as e:
        logger.error(f"处理消息时出错: {e}")


def purge_inactive_buffer_messages(win, *, force_clear_all: bool = False) -> None:
    """按当前启用状态清理速报/预警缓冲区；切换主提供者时整表清空。"""
    if force_clear_all:
        removed_report = 0
        removed_warning = 0
        if getattr(win, "report_buffer", None) is not None:
            removed_report = win.report_buffer.size()
            win.report_buffer.clear()
        if getattr(win, "warning_buffer", None) is not None:
            removed_warning = win.warning_buffer.size()
            win.warning_buffer.clear()
        win._current_displaying_message = None
        win._pending_update_message = None
        # 自定义文本模式：清空后重新注入；否则显示加载提示，等待新源首包
        if getattr(win.config.message_config, "use_custom_text", False):
            new_text = (
                win.config.message_config.custom_text
                or "系统运行中，等待最新地震信息..."
            )
            custom_color = (
                getattr(win.config.message_config, "custom_text_color", None)
                or "#01FF00"
            )
            custom_msg = MessageItem(
                text=new_text,
                color=custom_color,
                timestamp=time.time(),
                message_type="custom_text",
                source="__custom_text__",
            )
            win.report_buffer.add(custom_msg)
            if win.scrolling_text is not None:
                try:
                    win.scrolling_text.update_text(
                        new_text,
                        custom_color,
                        None,
                        force=True,
                        message_type="custom_text",
                    )
                    win._current_displaying_message = custom_msg
                except Exception:
                    pass
        elif win.scrolling_text is not None and hasattr(
            win.scrolling_text, "show_loading_message"
        ):
            try:
                win.scrolling_text.show_loading_message()
            except Exception:
                pass
        logger.info(
            f"热切换提供者：已清空全部缓冲，等待新数据源拉取 "
            f"(速报={removed_report}, 预警={removed_warning})"
        )
        win._jian_snapshot_seen = False
        win._report_order_ready = not win._should_wait_main_snapshot_order()
        return

    def _should_remove(msg: MessageItem) -> bool:
        pd = dict(msg.parsed_data or {})
        if not pd.get("source_type") and msg.source:
            pd.setdefault("source_type", msg.source)
        return not win._should_process_data_source_message(msg.source or "", pd)

    removed_report = 0
    removed_warning = 0
    if getattr(win, "report_buffer", None) is not None:
        removed_report = win.report_buffer.remove_where(_should_remove)
    if getattr(win, "warning_buffer", None) is not None:
        removed_warning = win.warning_buffer.remove_where(_should_remove)
    if removed_report or removed_warning:
        logger.info(
            f"热切换后已清理失效缓冲消息（开关/归属过滤）: "
            f"速报={removed_report}, 预警={removed_warning}"
        )


def resolve_parse_status_keys( source_name: str, parsed_data: Optional[Dict[str, Any]], ) -> List[str]:
    """将消息映射到设置页「已解析」状态键。"""
    pd = parsed_data if isinstance(parsed_data, dict) else {}
    st = str(pd.get("source_type") or "").strip().lower()
    sn = str(source_name or "").strip()
    sn_low = sn.lower()
    keys: List[str] = []

    try:
        from adapters.wolfx_adapter import WOLFX_PARSE_FLAG
        from config import WOLFX_CENC_EQLIST_URL, WOLFX_CWA_EEW_URL, WOLFX_JMA_EQLIST_URL
        flag = WOLFX_PARSE_FLAG.get(st)
        if flag:
            keys.append(flag)
        if st == "wolfx_cwa_eew":
            keys.append(WOLFX_CWA_EEW_URL)
        if st == "wolfx_cenc":
            keys.append(WOLFX_CENC_EQLIST_URL)
        if st == "wolfx_jma_eqlist":
            keys.append(WOLFX_JMA_EQLIST_URL)
    except Exception:
        pass

    try:
        from adapters.eqsc_adapter import EQSC_PARSE_FLAG
        from config import EQSC_WS_URL as _EQSC_WS_URL

        eq_flag = EQSC_PARSE_FLAG.get(st)
        if eq_flag:
            keys.append(eq_flag)
            keys.append(_EQSC_WS_URL)
    except Exception:
        pass

    fs_st = st
    if fs_st in ("海啸信息", "tsunami"):
        fs_st = "tsunami"

    # 无界科技：状态键为 whews_parse_*（与设置页勾选字段一致）
    if pd.get("whews") and fs_st and not fs_st.startswith("wolfx_"):
        try:
            from adapters.whews_adapter import WHEWS_SOURCE_FLAG_FIELD
            wh_flag = WHEWS_SOURCE_FLAG_FIELD.get(fs_st)
            if wh_flag:
                keys.append(wh_flag)
        except Exception:
            pass
    elif pd.get("jian") and fs_st and not fs_st.startswith("wolfx_"):
        try:
            from config import jian_parse_flag_for_internal
            j_flag = jian_parse_flag_for_internal(fs_st)
            if j_flag:
                keys.append(j_flag)
        except Exception:
            pass
    elif pd.get("capqht") and fs_st and not fs_st.startswith("wolfx_"):
        try:
            from config import capqht_parse_flag_for_internal
            c_flag = capqht_parse_flag_for_internal(fs_st)
            if c_flag:
                keys.append(c_flag)
        except Exception:
            pass
    if st == "jian_typhoon" or sn_low == "jian_typhoon":
        keys.append(JIAN_TYPHOON_HTTP)

    if st == "p2pquake" or sn_low == "p2pquake":
        keys.append("p2pquake_parse_551")
    if st == "p2pquake_tsunami" or sn_low == "p2pquake_tsunami":
        keys.append("p2pquake_parse_552")

    pancakes_status_map = {
        "pancakes_gq": "pancakes_parse_gq",
    }
    if st in pancakes_status_map:
        keys.append(pancakes_status_map[st])
    if sn_low in ("custom", "globalquake") or st in ("custom", "globalquake"):
        keys.append("custom")
    if sn_low in ("pancakes", "pancakesapi") or st in ("pancakes", "pancakesapi"):
        keys.append(PANCAKES_WS_ALL_URL)

    if sn.startswith(("http://", "https://")):
        keys.append(sn)

    # 去重并保持顺序
    seen = set()
    out: List[str] = []
    for k in keys:
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out

def schedule_message_processing(win):
    """实现见 gui.message_dispatch。"""
    from gui.message_dispatch import schedule_message_processing as _impl
    return _impl(win)

