#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""消息门控：按启用源 / 解析开关 / 互斥规则决定是否入队。"""
from __future__ import annotations

from typing import Any, Dict

from config import (
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDER_CAPQHT,
    NOWQUAKE_CENCINT_WSS_URL,
    EQSC_WS_URL,
    JIAN_TYPHOON_HTTP,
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

logger = get_logger()

def should_process_data_source_message(win, source_name: str, parsed_data: Dict[str, Any]) -> bool:
    """
    关闭某路数据源后，仍可能从聚合通道收到同源 update。
    在此按 enabled_sources / 解析开关丢弃，避免继续格式化并入队滚动。
    """
    es = win.config.enabled_sources
    mc = win.config.message_config
    # source_type 统一小写，兼容上游（尤其无界科技）大小写混杂
    st = (parsed_data.get("source_type") or "").strip().lower()
    sn = source_name or ""
    provider = win.config.get_active_data_provider()

    # 气象预警：全局仅允许一个数据源（Jian / WeJet）
    weather_provider = weather_provider_for_parsed(parsed_data)
    if weather_provider:
        active_weather = active_weather_source(mc)
        if weather_provider != active_weather:
            logger.debug(
                "已忽略消息：气象预警源「%s」未启用（当前为 %s）",
                weather_provider,
                active_weather or "无",
            )
            return False

    # JMA 地震情报：P2PQuake 551 与主源 jma_eq 互斥（冲突时优先主源）
    msg_type = str(parsed_data.get("type") or "").strip().lower()
    if msg_type == "report":
        is_p2p_jma = st == "p2pquake" or sn == "p2pquake"
        is_main_jma = st == "jma_eq"
        main_on = main_jma_report_enabled(mc)
        p2p_on = p2p_jma_report_enabled(mc)
        if is_p2p_jma and main_on:
            logger.debug("已忽略消息：主源 JMA 情报已启用，互斥丢弃 P2PQuake 551")
            return False
        if is_main_jma and p2p_on and not main_on:
            logger.debug("已忽略消息：P2PQuake 551 已启用，互斥丢弃主源 JMA 情报")
            return False

    # 台风 HTTP 为全局源，不随主提供者切换丢弃，也不走 Jian 子源门控
    is_typhoon = (
        st == "jian_typhoon"
        or sn == "jian_typhoon"
        or source_name == "jian_typhoon"
        or bool(parsed_data.get("jian_typhoon"))
    )
    if parsed_data.get("whews") and provider != DATA_PROVIDER_WHEWS:
        logger.debug("已忽略消息：当前非 WeJet 提供者")
        return False
    if parsed_data.get("capqht") and provider != DATA_PROVIDER_CAPQHT:
        logger.debug("已忽略消息：当前非 CAPQHT 提供者")
        return False

    # 烈度速报（Nowquake）：未勾选时丢弃
    if source_name == "cenc-ir" or st == "cenc-ir":
        if not es.get(NOWQUAKE_CENCINT_WSS_URL, False):
            logger.debug("已忽略消息：CENC 烈度速报（Nowquake）已关闭")
            return False

    # EQSC WebSocket 全局辅助源（wss://equake.top/）
    is_eqsc = bool(parsed_data.get("eqsc")) or st.startswith("eqsc_") or sn.startswith("eqsc_")
    if is_eqsc:
        if not es.get(EQSC_WS_URL, False):
            logger.debug("已忽略消息：EQSC 总开关已关闭")
            return False
        from adapters.eqsc_adapter import EQSC_PARSE_FLAG
        flag = EQSC_PARSE_FLAG.get(st)
        if flag and not getattr(mc, flag, True):
            logger.debug(f"已忽略消息：EQSC 子源「{st}」解析已关闭（{flag}=False）")
            return False

    if parsed_data.get("whews"):
        from config import is_whews_all_enabled
        if not is_whews_all_enabled(es):
            logger.debug("已忽略消息：WeJet /ws/all 已关闭")
            return False
        if st:
            from adapters.whews_adapter import WHEWS_SOURCE_FLAG_FIELD
            flag = WHEWS_SOURCE_FLAG_FIELD.get(st)
            if flag and not getattr(mc, flag, True):
                logger.debug(f"已忽略消息：WeJet 子源「{st}」解析已关闭（{flag}=False）")
                return False
        if st in ("jma_eq",) and not getattr(mc, "whews_parse_jma", True):
            logger.debug("已忽略消息：WeJet JMA 地震情报解析已关闭")
            return False

    if parsed_data.get("jian") and not is_typhoon:
        if not any_jian_source_enabled(win.config):
            logger.debug("已忽略消息：Jian Project 国际源均未启用")
            return False
        if st and not jian_internal_enabled(win.config, st):
            logger.debug(f"已忽略消息：Jian Project 子源「{st}」未启用或解析已关闭")
            return False

    if parsed_data.get("capqht"):
        if not any_capqht_source_enabled(win.config):
            logger.debug("已忽略消息：CAPQHT 源均未启用")
            return False
        if st and not capqht_internal_enabled(win.config, st):
            logger.debug(f"已忽略消息：CAPQHT 子源「{st}」未启用或解析已关闭")
            return False

    # 辅助源总开关（Wolfx / EQSC / P2PQuake / PancakesAPI）
    from config import aux_sources_enabled
    sn_l = sn.strip().lower()
    is_aux_msg = (
        bool(parsed_data.get("eqsc"))
        or bool(parsed_data.get("pancakes"))
        or st.startswith("eqsc_")
        or sn.startswith("eqsc_")
        or st.startswith("pancakes")
        or sn.startswith("pancakes")
        or sn_l in ("pancakesapi", "pancakes")
        or "api.aloys23.link" in sn_l
        or st.startswith("wolfx_")
        or sn.startswith("wolfx_")
        or st in ("p2pquake", "p2pquake_tsunami", "wolfx_cenc", "wolfx_jma_eqlist")
        or sn in ("p2pquake", "p2pquake_ws", "p2pquake_tsunami")
    )
    if is_aux_msg and not aux_sources_enabled(es):
        logger.debug("已忽略消息：辅助数据源总开关已关闭")
        return False

    wolfx_all_url = WOLFX_ALL_EEW_URL
    wolfx_cwa_url = WOLFX_CWA_EEW_URL
    is_wolfx_msg = (
        st.startswith("wolfx_")
        or sn.startswith("wolfx_")
        or st == "wolfx_cwa_eew"
        or source_name in ("wolfx_cwa_eew", "wolfx_cenc", "wolfx_cenc_eqlist", "wolfx_jma_eqlist")
    )
    if is_wolfx_msg:
        if not wolfx_master_enabled(es) and not es.get(WOLFX_CWA_EEW_URL, False):
            logger.debug("已忽略消息：Wolfx 全局辅助源已关闭")
            return False
    if st == "wolfx_cwa_eew" or source_name == "wolfx_cwa_eew":
        if not es.get(wolfx_cwa_url, False):
            logger.debug("已忽略消息：Wolfx 台湾中央气象署专线已关闭")
            return False
    elif st == "wolfx_cenc" or source_name in ("wolfx_cenc", "wolfx_cenc_eqlist"):
        if not es.get(WOLFX_CENC_EQLIST_URL, False):
            logger.debug("已忽略消息：Wolfx 中国地震台网地震信息已关闭")
            return False
    elif st == "wolfx_jma_eqlist" or source_name in ("wolfx_jma_eqlist",):
        if not es.get(WOLFX_JMA_EQLIST_URL, False):
            logger.debug("已忽略消息：Wolfx JMA 地震情報已关闭")
            return False
    elif st.startswith("wolfx_") or sn.startswith("wolfx_"):
        if not wolfx_master_enabled(es):
            logger.debug("已忽略消息：Wolfx 聚合预警（all_eew）已关闭")
            return False

    p2p_wss_url = "wss://api.p2pquake.net/v2/ws"
    p2p_on = es.get(p2p_wss_url, False)
    is_p2p_eq = (
        source_name in ("p2pquake", "p2pquake_ws")
        or st == "p2pquake"
        or ("api.p2pquake.net" in sn and "551" in sn)
        or ("api.p2pquake.net" in sn and "/v2/history" in sn)
    )
    is_p2p_tsu = (
        source_name == "p2pquake_tsunami"
        or st == "p2pquake_tsunami"
        or ("api.p2pquake.net" in sn and "tsunami" in sn.lower())
    )
    if is_p2p_eq or is_p2p_tsu:
        # 与设置页一致：总开关关闭则既不连 WSS 也不投递 HTTP 拉取结果
        if not p2p_on:
            logger.debug("已忽略消息：P2PQuake 总开关已关闭")
            return False
        if is_p2p_eq and not getattr(mc, "p2pquake_parse_551", False):
            logger.debug("已忽略消息：P2PQuake 地震情報解析已关闭")
            return False
        if is_p2p_tsu and not getattr(mc, "p2pquake_parse_552", True):
            logger.debug("已忽略消息：P2PQuake 津波予報解析已关闭")
            return False

    # PancakesAPI 辅助源
    is_pancakes = (
        bool(parsed_data.get("pancakes"))
        or st.startswith("pancakes")
        or sn.startswith("pancakes")
        or sn_l in ("pancakesapi", "pancakes")
        or "api.aloys23.link" in sn_l
    )
    if is_pancakes:
        if not pancakes_master_enabled(es):
            logger.debug("已忽略消息：PancakesAPI 总开关已关闭")
            return False
        pancakes_flag_map = {
            "pancakes_gq": "pancakes_parse_gq",
        }
        flag = pancakes_flag_map.get(st)
        if flag and not getattr(mc, flag, True):
            logger.debug(f"已忽略消息：PancakesAPI 子源「{st}」解析已关闭（{flag}=False）")
            return False

    typhoon_http_map = {
        "jian_typhoon": JIAN_TYPHOON_HTTP,
    }
    typhoon_url = typhoon_http_map.get(sn) or typhoon_http_map.get(st)
    if is_typhoon or typhoon_url:
        key = typhoon_url or JIAN_TYPHOON_HTTP
        if not es.get(key, False):
            logger.debug(f"已忽略消息：台风 HTTP 源「{sn or st}」已关闭")
            return False

    return True
