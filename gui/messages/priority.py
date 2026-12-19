#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""消息源优先级与融合排序（对齐 Jian /all 键序）。"""
from __future__ import annotations

from typing import Dict, List, Optional, TYPE_CHECKING

from utils.logger import get_logger

if TYPE_CHECKING:
    from gui.messages.item import MessageItem

logger = get_logger()

# 数据源优先级定义（数字越小越靠前）
# 预警仍为 0（进 warning 缓冲）；速报轮播对齐 Jian /all 快照键序（见 api/all.php）
# /all：weather → nmefc-tsunami → cea… → … → jma-volcano → usgs-volcano → usgs-tsunami
# 台风不在 /all，放队尾

# Jian /all 全数据流顺序（短名 → 已映射为内部 source_type）
_ALL_STREAM_ORDER: List[str] = [
    # 灾害/气象（报告缓冲）
    "weatheralarm",  # weather
    "tsunami",  # nmefc-tsunami
    # 地震预警（warning 缓冲，priority=0）
    "cea",
    "cwa-eew",
    "jma",  # jma-eew
    "sa",
    "kma-eew",
    "early_est",  # early-est
    # 国内/地区速报
    "cenc",
    "ningxia",
    "yunnan",
    "shanxi",
    "beijing",
    "cwa",
    "cwa_tsunami",
    "jma_eq",  # jma
    "jma_tsunami",
    "hko",
    # 国际速报（与 /all 键序一致）
    "tmd",
    "mmd",
    "bmkg",
    "geonet",
    "usgs",
    "emsc",
    "gfz",
    "bcsf",
    "ingv",
    "usp",
    "afad",
    "ipma",
    "noa",
    "ipgp",
    "infp",
    "isc",
    "knmi",
    "ncedc",
    "lmu",
    "kma",
    "koeri",
    "gsras",
    "csn",
    "phivolcs",
    "ga",
    "igepn",
    "peru",
    "jma_volcano",
    "usgs_volcano",
    "usgs_tsunami",
]

# 不在 /all、但客户端会播的源：插在语义相邻位置，或队尾
_ALL_STREAM_EXTRAS: List[str] = [
    "海啸信息", "ntwc", "ptwc", "incois", "eqsc_jma_tsunami",
    "cenc-ir", "wolfx_cenc", "eqsc_cenc", "eqsc_cenc_ir",
    "guangxi", "fujian", "sichuan", "shaanxi", "hubei",
    "eqsc_cwa", "eqsc_cwa_eew", "eqsc_cea", "eqsc_cea_pr",
    "p2pquake", "wolfx_jma_eqlist", "eqsc_jma_report", "p2pquake_tsunami",
    "wolfx_jma_tsunami", "wolfx_jma_special_eq",
    "eqsc_volcano",
    "eqsc_hko", "eqsc_usgs", "eqsc_emsc",
    "cmt_usgs", "cmt_emsc", "cmt_cenc", "cmt_ingv",
    # 台风：不在 /all，放最后
    "jian_typhoon", "eqsc_typhoon",
]

_WARNING_SOURCES = frozenset({
    "cea", "cea-pr", "cwa-eew", "jma", "sa", "kma-eew", "early_est",
    "wolfx_jma_eew", "wolfx_sc_eew", "wolfx_fj_eew", "wolfx_cenc_eew",
    "wolfx_cq_eew", "wolfx_cwa_eew", "eqsc_jma_eew",
    "eqsc_cea", "eqsc_cea_pr", "eqsc_cwa_eew",
    "pancakes_gq",
})


def _build_all_stream_priority_and_order() -> tuple:
    """由 /all 键序生成 SOURCE_PRIORITY 与 SOURCE_FIXED_ORDER。"""
    fixed: List[str] = []
    # 预警先列（缓冲分离，顺序仅作同组稳定）
    for s in (
        "cea", "cea-pr", "cwa-eew", "jma", "sa", "kma-eew", "early_est",
        "wolfx_jma_eew", "wolfx_sc_eew", "wolfx_fj_eew", "wolfx_cenc_eew",
        "wolfx_cq_eew", "wolfx_cwa_eew", "eqsc_jma_eew",
        "eqsc_cea", "eqsc_cea_pr", "eqsc_cwa_eew",
        "pancakes_gq",
    ):
        if s not in fixed:
            fixed.append(s)

    # /all 正文序（跳过已在预警区的）
    for s in _ALL_STREAM_ORDER:
        if s not in fixed:
            fixed.append(s)

    # 邻近插入：cenc-ir 紧跟 cenc；省局跟在北京后；p2p 跟 jma_eq 等
    def _insert_after(anchor: str, item: str) -> None:
        if item in fixed:
            return
        if anchor in fixed:
            fixed.insert(fixed.index(anchor) + 1, item)
        else:
            fixed.append(item)

    _insert_after("tsunami", "海啸信息")
    _insert_after("海啸信息", "ntwc")
    _insert_after("ntwc", "ptwc")
    _insert_after("ptwc", "incois")
    _insert_after("jma_tsunami", "eqsc_jma_tsunami")
    _insert_after("jma_tsunami", "p2pquake_tsunami")
    _insert_after("cenc", "cenc-ir")
    _insert_after("cenc-ir", "wolfx_cenc")
    _insert_after("wolfx_cenc", "eqsc_cenc")
    _insert_after("eqsc_cenc", "eqsc_cenc_ir")
    _insert_after("beijing", "guangxi")
    _insert_after("guangxi", "fujian")
    _insert_after("fujian", "sichuan")
    _insert_after("sichuan", "shaanxi")
    _insert_after("shaanxi", "hubei")
    _insert_after("cea", "eqsc_cea")
    _insert_after("cea-pr", "eqsc_cea_pr")
    _insert_after("cwa-eew", "eqsc_cwa_eew")
    _insert_after("cwa", "eqsc_cwa")
    _insert_after("jma_eq", "p2pquake")
    _insert_after("p2pquake", "wolfx_jma_eqlist")
    _insert_after("wolfx_jma_eqlist", "eqsc_jma_report")
    _insert_after("eqsc_jma_report", "wolfx_jma_tsunami")
    _insert_after("wolfx_jma_tsunami", "wolfx_jma_special_eq")
    _insert_after("hko", "eqsc_hko")
    _insert_after("usgs", "eqsc_usgs")
    _insert_after("emsc", "eqsc_emsc")
    _insert_after("usgs_volcano", "eqsc_volcano")

    for s in _ALL_STREAM_EXTRAS:
        if s not in fixed:
            fixed.append(s)

    priority: Dict[str, int] = {}
    report_rank = 1
    for s in fixed:
        if s in _WARNING_SOURCES:
            priority[s] = 0
        else:
            priority[s] = report_rank
            report_rank += 1
    priority["default"] = 999
    return priority, fixed


SOURCE_PRIORITY, SOURCE_FIXED_ORDER = _build_all_stream_priority_and_order()
SOURCE_FIXED_ORDER_INDEX: Dict[str, int] = {
    source: idx for idx, source in enumerate(SOURCE_FIXED_ORDER)
}

# 淘汰缓冲时的优先级覆盖（越小越不易被挤掉）。台风播最后，但尽量留在缓冲里。
_EVICT_PRIORITY_OVERRIDE: Dict[str, int] = {
    "jian_typhoon": 20,
    "eqsc_typhoon": 20,
    "weatheralarm": 1,
    "tsunami": 2,
    "海啸信息": 2,
}


def get_source_priority(source: str) -> int:
    """
    获取数据源优先级
    
    Args:
        source: 数据源名称
        
    Returns:
        优先级数字（越小优先级越高）
    """
    return SOURCE_PRIORITY.get(source, SOURCE_PRIORITY['default'])


def get_fusion_rank(source: str) -> tuple:
    """
    跨源融合排名：先比 SOURCE_PRIORITY，再比固定键序（预警多为 priority=0，需键序区分 cea 与 eqsc_cea）。
    元组越小越优先。
    """
    pri = get_source_priority(source)
    order = SOURCE_FIXED_ORDER_INDEX.get(
        source, len(SOURCE_FIXED_ORDER_INDEX) + 999
    )
    return (pri, order)


def _shock_time_sort_key(shock_time: Optional[str]) -> float:
    """发震时间越大越新；无法解析为 0。"""
    text = str(shock_time or "").strip()
    if not text:
        return 0.0
    try:
        from utils import timezone_utils

        dt = timezone_utils.parse_display_time(text)
        if dt is None:
            return 0.0
        return (
            dt.year * 1e10
            + dt.month * 1e8
            + dt.day * 1e6
            + dt.hour * 1e4
            + dt.minute * 100
            + dt.second
        )
    except Exception:
        return 0.0


def _report_recency_rank(message: "MessageItem") -> tuple:
    """同 source 择新：先发震时间，再入队墙钟，再 event_id/文本。"""
    return (
        _shock_time_sort_key(getattr(message, "shock_time", None)),
        float(getattr(message, "timestamp", 0.0) or 0.0),
        str(getattr(message, "event_id", "") or ""),
        str(getattr(message, "text", "") or ""),
    )

