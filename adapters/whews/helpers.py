#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WeJet 适配器：常量与模块级辅助。"""
from __future__ import annotations

import json
import re
import ssl
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Set

from utils.logger import get_logger
from utils import timezone_utils

logger = get_logger()

# WeJet CEA 已恢复：需 WAuth + App 鉴权；不再整源丢弃
WHEWS_SKIP_SOURCES = frozenset()



def _is_whews_training(data: Dict[str, Any]) -> bool:
    """判断 WeJet 业务载荷是否为训练报（全部源统一跳过）。"""
    if not isinstance(data, dict):
        return False
    for key in ("isTraining", "is_training", "training", "isDrill", "is_drill", "drill"):
        v = data.get(key)
        if v is True:
            return True
        if isinstance(v, str) and v.strip().lower() in ("1", "true", "yes", "y"):
            return True
        if isinstance(v, (int, float)) and int(v) == 1:
            return True
    for key in ("infoTypeName", "infoType", "info_type", "typeName", "messageType"):
        s = str(data.get(key) or "").strip().lower()
        if not s:
            continue
        if any(tok in s for tok in ("训练", "演習", "演习", "試驗", "试验", "drill", "training")):
            return True
    return False


def _is_whews_cea_source(short: str) -> bool:
    """判断是否为 WeJet CEA / CEA-PR 源名。"""
    s = (short or "").strip().lower().replace("_", "-")
    return s in ("cea", "cea-pr", "cea_pr", "cea_all") or s.startswith("cea-")

# 省级地震局情报（api.beecld.com：北京 / 云南 / 宁夏 / 福建）
WHEWS_PROVINCIAL_SOURCES = (
    "beijing",
    "yunnan",
    "ningxia",
    "fujian",
)

# WHEWS source 短名 → 内部 source_type（与展示层一致）
# 键一律小写；实际查找走 _WHEWS_SOURCE_LOOKUP（兼容大小写与 -/_）
WHEWS_SOURCE_TO_INTERNAL = {
    "jma_eew": "jma",
    "jma": "jma_eq",
    "cwa_eew": "cwa-eew",
    "sa_eew": "sa",
    "kma_eew": "kma-eew",
    "cea": "cea",
    "cea-pr": "cea-pr",
    "cea_pr": "cea-pr",
    "cenc": "cenc",
    "cwa": "cwa",
    "hko": "hko",
    "usgs": "usgs",
    "emsc": "emsc",
    "bcsf": "bcsf",
    "gfz": "gfz",
    "usp": "usp",
    "kma": "kma",
    "bmkg": "bmkg",
    "geonet": "geonet",
    "tmd": "tmd",
    "ingv": "ingv",
    "mmd": "mmd",
    "phivolcs": "phivolcs",
    "ga": "ga",
    "gsras": "gsras",
    "ipma": "ipma",
    "afad": "afad",
    "noa": "noa",
    "nepal": "nepal",
    "tsunami": "tsunami",
    "ntwc": "ntwc",
    "ptwc": "ptwc",
    "incois": "incois",
    "cwa_tsunami": "cwa_tsunami",
    "jma_tsunami": "jma_tsunami",
    "weatheralarm": "weatheralarm",
    "va": "jma_volcano",
    "early_est": "early_est",
    "cmt_usgs": "cmt_usgs",
    "cmt_emsc": "cmt_emsc",
    "cmt_cenc": "cmt_cenc",
    "cmt_ingv": "cmt_ingv",
    "cmt_gfz": "cmt_gfz",
    "cenc_int": "cenc_int",
    "funvisis": "funvisis",
    "cheji": "cheji",
    "nea": "nea",
}
for _prov in WHEWS_PROVINCIAL_SOURCES:
    WHEWS_SOURCE_TO_INTERNAL[_prov] = _prov


def _build_whews_source_lookup() -> Dict[str, str]:
    """构建 source 短名查找表：小写，并同时登记 - / _ 两种写法。"""
    out: Dict[str, str] = {}
    for key, internal in WHEWS_SOURCE_TO_INTERNAL.items():
        kl = str(key).strip().lower()
        if not kl:
            continue
        for alias in (kl, kl.replace("_", "-"), kl.replace("-", "_")):
            out.setdefault(alias, internal)
    return out


_WHEWS_SOURCE_LOOKUP = _build_whews_source_lookup()


def normalize_whews_source(value: Any) -> str:
    """将 API source 规范为小写短名（兼容大小写混杂）。"""
    return str(value or "").strip().lower()


def resolve_whews_internal_source(short: str) -> Optional[str]:
    """将规范化后的 source 短名解析为内部 source_type。"""
    key = normalize_whews_source(short)
    if not key:
        return None
    return _WHEWS_SOURCE_LOOKUP.get(key)


# 内部 source_type → message_config.whews_parse_* 字段名
WHEWS_SOURCE_FLAG_FIELD = {
    "jma": "whews_parse_jma_eew",
    "jma_eq": "whews_parse_jma",
    "cwa-eew": "whews_parse_cwa_eew",
    "sa": "whews_parse_sa_eew",
    "kma-eew": "whews_parse_kma_eew",
    "cea": "whews_parse_cea",
    "cea-pr": "whews_parse_cea_pr",
    "cenc": "whews_parse_cenc",
    "cwa": "whews_parse_cwa",
    "hko": "whews_parse_hko",
    "usgs": "whews_parse_usgs",
    "emsc": "whews_parse_emsc",
    "bcsf": "whews_parse_bcsf",
    "gfz": "whews_parse_gfz",
    "usp": "whews_parse_usp",
    "kma": "whews_parse_kma",
    "bmkg": "whews_parse_bmkg",
    "geonet": "whews_parse_geonet",
    "tmd": "whews_parse_tmd",
    "ingv": "whews_parse_ingv",
    "mmd": "whews_parse_mmd",
    "phivolcs": "whews_parse_phivolcs",
    "ga": "whews_parse_ga",
    "gsras": "whews_parse_gsras",
    "ipma": "whews_parse_ipma",
    "afad": "whews_parse_afad",
    "noa": "whews_parse_noa",
    "nepal": "whews_parse_nepal",
    "tsunami": "whews_parse_tsunami",
    "ntwc": "whews_parse_ntwc",
    "ptwc": "whews_parse_ptwc",
    "incois": "whews_parse_incois",
    "cwa_tsunami": "whews_parse_cwa_tsunami",
    "jma_tsunami": "whews_parse_jma_tsunami",
    "weatheralarm": "whews_parse_weatheralarm",
    "jma_volcano": "whews_parse_jma_volcano",
    "early_est": "whews_parse_early_est",
    "cmt_usgs": "whews_parse_cmt_usgs",
    "cmt_emsc": "whews_parse_cmt_emsc",
    "cmt_cenc": "whews_parse_cmt_cenc",
    "cmt_ingv": "whews_parse_cmt_ingv",
    "cmt_gfz": "whews_parse_cmt_gfz",
    "cenc_int": "whews_parse_cenc_int",
    "funvisis": "whews_parse_funvisis",
    "cheji": "whews_parse_cheji",
    "nea": "whews_parse_nea",
}
for _prov in WHEWS_PROVINCIAL_SOURCES:
    WHEWS_SOURCE_FLAG_FIELD[_prov] = f"whews_parse_{_prov}"

WHEWS_WARNING_INTERNAL = frozenset(
    {"jma", "cwa-eew", "sa", "kma-eew", "cea", "cea-pr", "early_est"}
)
WHEWS_CMT_INTERNAL = frozenset({"cmt_usgs", "cmt_emsc", "cmt_cenc", "cmt_ingv", "cmt_gfz"})
WHEWS_FLAT_TSUNAMI_INTERNAL = frozenset(
    {"ntwc", "ptwc", "incois", "cwa_tsunami"}
)
# 官方 /ws/all 不含这些专用端点（见文档「聚合推送」）；需单独冷启动补拉
WHEWS_DEDICATED_BOOTSTRAP_PATHS: tuple[str, ...] = (
    "cmt_usgs",
    "cmt_emsc",
    "cmt_cenc",
    "cmt_ingv",
    "cmt_gfz",
    "cenc_int",
    "cheji",
    "nea",
)

# 发震时间为 UTC+9（JST/KST）的预警源
WHEWS_UTC9_WARNING = frozenset({"jma", "kma-eew"})



def _safe_float(value: Any, default: float = 0.0) -> float:
    """安全转换为浮点数。"""
    if value is None:
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def _resolve_event_id(
    data: Dict[str, Any],
    source_type: str,
    place_name: str = "",
    shock_time: str = "",
    latitude: float = 0.0,
    longitude: float = 0.0,
) -> str:
    """eventId/id 缺失时用稳定字段合成。"""
    for key in ("eventId", "uniEventId", "id"):
        val = data.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    parts = [
        source_type or "",
        (place_name or "").strip(),
        (shock_time or "").strip(),
    ]
    if latitude or longitude:
        parts.append(f"{latitude:.4f},{longitude:.4f}")
    joined = ":".join(p for p in parts if p)
    return joined or f"{source_type}:unknown"


def _get_organization_name(source_type: str) -> str:
    """按内部 source_type 取机构名。"""
    try:
        from config import Config

        return Config().get_organization_name(source_type)
    except Exception as e:
        logger.debug(f"[WHEWS] 获取机构名称失败: {e}")
        return source_type


def _extract_cwa_location(data: Dict[str, Any]) -> str:
    """提取 CWA 速报地名（括号内「位於…」优先）。"""
    location_raw = data.get("loc", data.get("placeName", "未知地区"))
    if not location_raw or not isinstance(location_raw, str):
        location_raw = "未知地区"
    bracket_match = re.search(r"\(([^)]+)\)", location_raw)
    if bracket_match:
        location = bracket_match.group(1).replace("位於", "")
        location = re.sub(r"\s+", " ", location).strip()
    else:
        location = location_raw.strip()
    return location or location_raw.strip()


def _maybe_fix_place_name(
    place_name: str,
    latitude: float,
    longitude: float,
    source_type: str,
    *,
    is_warning: bool = False,
) -> str:
    """按配置尝试地名修正（失败则返回原名）。"""
    if not place_name or not latitude or not longitude:
        return place_name
    try:
        from config import Config
        from utils.place_name_utils import should_apply_place_name_fix

        config = Config()
        if not should_apply_place_name_fix(config):
            return place_name
        if is_warning and source_type == "sa":
            from utils.region_name_fixer import get_sa_region_fixer

            fixer = get_sa_region_fixer()
            if fixer and fixer.is_supported():
                return fixer.fix_place_name(place_name, latitude, longitude)
        if is_warning and source_type in ("kma", "kma-eew"):
            from utils.region_name_fixer import get_kma_region_fixer

            fixer = get_kma_region_fixer()
            if fixer and fixer.is_supported():
                return fixer.fix_place_name(place_name, latitude, longitude)
        if not is_warning:
            from utils.place_name_fixer import get_place_name_fixer
            from utils.place_name_utils import should_apply_fe_place_fix

            if should_apply_fe_place_fix(source_type):
                fixer = get_place_name_fixer()
                if fixer and fixer.is_supported(source_type):
                    return fixer.fix_place_name(
                        place_name, latitude, longitude, source_type
                    )
    except Exception as e:
        logger.debug(f"[WHEWS] 地名修正失败: {e}")
    return place_name
