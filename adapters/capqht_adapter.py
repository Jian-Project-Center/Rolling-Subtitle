#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPQHT / CapQuake API 适配器（https://api.capquake.top）

- WebSocket：wss://api.capquake.top/v3/ws/all
- HTTP 冷启动：https://api.capquake.top/v3/all
- 帧格式：{type, Data, md5}；心跳 type=heartbeat
- HTTP /v3/all：{type:all, <source>:{Data, md5}, ...}
"""

from __future__ import annotations

import json
import re
import ssl
from typing import Any, Dict, List, Optional, Set
from urllib.request import Request, urlopen

from .base_adapter import BaseAdapter
from utils.logger import get_logger
from utils import timezone_utils

logger = get_logger()

# API type → 内部 source_type（对齐现有机构名 / 轮播键）
CAPQHT_TYPE_TO_INTERNAL: Dict[str, str] = {
    "cea": "cea",
    "cea_pr": "cea-pr",
    "cwa_eew": "cwa-eew",
    "jma_eew": "jma",
    "shakealert": "sa",
    "kma_eew": "kma-eew",
    "early_est": "early_est",
    "icl": "icl",
    "sasmex_warning": "sasmex_warning",
    "cenc": "cenc",
    "cwa_report": "cwa",
    "jma_report": "jma_eq",
    "kma_report": "kma",
    "usgs": "usgs",
    "emsc": "emsc",
    "gfz": "gfz",
    "hko": "hko",
    "bmkg": "bmkg",
    "bmkg_intensity": "bmkg_intensity",
    "geonet": "geonet",
    "geonet_dyfi": "geonet_dyfi",
    "geonet_intensity": "geonet_intensity",
    "tmd": "tmd",
    "phivolcs": "phivolcs",
    "usp": "usp",
    "bcsf": "bcsf",
    "funvisis": "funvisis",
    "cenais": "cenais",
    "jma_tsunami": "jma_tsunami",
    "nmefc_tsunami": "tsunami",
    "noaa_tsunami": "usgs_tsunami",
    "gdacs_tsunami": "gdacs_tsunami",
    "jma_lpgm": "jma_lpgm",
    "palert_eq": "palert_eq",
    "sasmex_city": "sasmex_city",
    "sasmex_report": "sasmex_report",
}

CAPQHT_WARNING_INTERNAL = frozenset(
    {
        "cea",
        "cea-pr",
        "cwa-eew",
        "jma",
        "sa",
        "kma-eew",
        "early_est",
        "icl",
        "sasmex_warning",
    }
)
CAPQHT_TSUNAMI_INTERNAL = frozenset(
    {"tsunami", "jma_tsunami", "usgs_tsunami", "gdacs_tsunami"}
)

# 非现行警戒（信息/解除/预报等）超过此时长不再冷启动上屏
_TSUNAMI_MILD_MAX_AGE_SEC = 72 * 3600

_SKIP_TOP_KEYS = frozenset({"type", "md5", "heartbeat", "ping", "pong", "error"})


def _tsunami_level_is_active_alert(level: str, *, cancelled: bool = False) -> bool:
    """是否仍属现行警戒档（警报/注意报等）；解除与纯信息不算。"""
    if cancelled:
        return False
    s = str(level or "").strip()
    if not s:
        return False
    low = s.lower()
    if any(x in s for x in ("解除", "なし", "无海啸", "不会引发")):
        return False
    if any(x in low for x in ("clear", "none", "cancel", "information", "info")):
        # 「信息」中文单独判断；Information 英文明示为信息级
        if "信息" in s or "information" in low or low in ("info", "none", "clear"):
            return False
    if "信息" in s and "警报" not in s and "注意" not in s:
        return False
    markers = ("警报", "注意报", "注意", "warning", "advisory", "watch", "监视", "大海啸")
    return any(m.lower() in low if m.isascii() else m in s for m in markers)


def _tsunami_shock_too_old_for_mild(shock_time: str) -> bool:
    """发震/发布时间过旧（用于过滤陈旧信息级海啸）。"""
    text = str(shock_time or "").strip()
    if not text:
        return False
    try:
        dt = timezone_utils.parse_display_time(text)
        if dt is None:
            return False
        age = (timezone_utils.now_in_display_tz() - dt).total_seconds()
        return age > _TSUNAMI_MILD_MAX_AGE_SEC
    except Exception:
        return False


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default
    text = str(value).strip()
    if not text:
        return default
    m = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    if not m:
        return default
    try:
        return float(m.group(0))
    except (TypeError, ValueError):
        return default


def _clean_text(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.replace("\n", " ")).strip()


def _normalize_type(value: Any) -> str:
    return str(value or "").strip().lower().replace("-", "_")


def _resolve_internal(api_type: str) -> Optional[str]:
    key = _normalize_type(api_type)
    if not key or key in _SKIP_TOP_KEYS:
        return None
    if key in CAPQHT_TYPE_TO_INTERNAL:
        return CAPQHT_TYPE_TO_INTERNAL[key]
    # 未知源：保留 API 名（下划线），便于后续扩展勾选
    return key


def _get_organization_name(source_type: str) -> str:
    try:
        from config import Config

        return Config().get_organization_name(source_type)
    except Exception:
        return source_type


def _parse_origin_time(data: Dict[str, Any], *, source_type: str) -> str:
    """优先 OriginTime（毫秒）；其次 originTime 字符串 / announcedTime。"""
    _ = source_type
    raw = data.get("OriginTime")
    if raw is None:
        raw = data.get("originTime")
    if raw is None:
        for key in ("AnnouncedTime", "announcedTime", "Recvtime", "recvtime", "time", "time_ts"):
            val = data.get(key)
            if val is not None and str(val).strip():
                raw = val
                break
    if raw is None:
        return ""
    if isinstance(raw, (int, float)) or (isinstance(raw, str) and raw.strip().isdigit()):
        try:
            return timezone_utils.timestamp_to_display(int(raw))
        except (ValueError, TypeError, OSError, OverflowError):
            return ""
    text = str(raw).strip()
    if not text:
        return ""
    # CAPQHT 字符串多为 "YYYY/MM/DD HH:MM:SS.mmm"（按 UTC 朴素串理解后转显示区）
    converted = timezone_utils.flexible_time_to_display(text)
    if converted:
        return converted
    try:
        # 去掉毫秒后按 UTC 朴素串
        base = text.split(".", 1)[0].replace("/", "-")
        return timezone_utils.flexible_time_to_display(base) or text
    except Exception:
        return text


def _normalize_shindo_text(value: Any) -> str:
    """震度文案：整级写成 2 而非 2.0；≤0 / 空则丢弃。"""
    if value is None or isinstance(value, (dict, list)):
        return ""
    text = str(value).strip()
    if not text or text.lower() in ("0", "0.0", "null", "none"):
        return ""
    try:
        num = float(text.replace(",", ""))
        if num <= 0:
            return ""
        if abs(num - round(num)) < 1e-9 and 0 < num < 10:
            return str(int(round(num)))
        return text
    except (TypeError, ValueError):
        return text


def _extract_intensity(data: Dict[str, Any]) -> str:
    for key in (
        "max_intensity",
        "maxIntensity",
        "epiIntensity",
        "intensity",
        "max_mmi",
        "maxMMI",
        "mmi",
        "maxLgInt",
        "max_lg_int",
    ):
        val = data.get(key)
        if val is None or isinstance(val, (dict, list)):
            continue
        text = _normalize_shindo_text(val)
        if text:
            return text
    # CWA：intensity 为 {area:[{maxIntensity,...}]}
    nested = data.get("intensity")
    if isinstance(nested, dict):
        areas = nested.get("area") or nested.get("areas") or []
        best = ""
        best_rank = -1
        if isinstance(areas, list):
            for area in areas:
                if not isinstance(area, dict):
                    continue
                t = _normalize_shindo_text(
                    area.get("maxIntensity") or area.get("max_intensity") or area.get("intensity")
                )
                if not t:
                    continue
                try:
                    rank = float(t)
                except (TypeError, ValueError):
                    rank = 0.0
                if rank > best_rank:
                    best_rank = rank
                    best = t
        if best:
            return best
    return ""


def _extract_depth(data: Dict[str, Any]) -> Optional[float]:
    """深度：depth / depth_km / hypocenter.depth_km；缺则 None（勿写 0 占位）。"""
    for key in ("depth", "depth_km"):
        val = data.get(key)
        if val is None or val == "":
            continue
        if isinstance(val, (dict, list)):
            continue
        text = str(val).strip()
        if not text or text.lower() in ("null", "none"):
            continue
        depth = _safe_float(val, float("nan"))
        if depth == depth and depth >= 0:
            return depth
    hypo = data.get("hypocenter")
    if isinstance(hypo, dict):
        for key in ("depth_km", "depth", "Depth"):
            val = hypo.get(key)
            if val is None or val == "":
                continue
            depth = _safe_float(val, float("nan"))
            if depth == depth and depth >= 0:
                return depth
    return None


def _cenc_info_type(data: Dict[str, Any]) -> str:
    """CAPQHT cenc.type=reviewed/automatic → 正式/自动测定。"""
    raw = _clean_text(
        data.get("infoTypeName") or data.get("info_type") or data.get("type")
    )
    if not raw:
        return ""
    low = raw.lower()
    if "正式" in raw or low in ("reviewed", "manual", "confirmed", "final"):
        return "正式测定"
    if "自动" in raw or low in ("automatic", "auto", "preliminary", "auto_determined"):
        return "自动测定"
    return raw


def _normalize_jma_area_name(value: Any) -> str:
    """地名空白清理 + 中间点统一（・→·，避免字幕/日志显示为 ?）。"""
    name = _clean_text(value)
    if not name:
        return ""
    try:
        from utils.jma_shindo import normalize_jma_area_name

        return normalize_jma_area_name(name)
    except Exception:
        return name


def _jma_intensity_areas(data: Dict[str, Any]) -> Optional[List[Dict[str, str]]]:
    """
    CAPQHT jma_report.intensity（都道府県→areas）压成
    [{name, intensity}, ...] 供 format_jma_intensity_areas_detail。
    """
    raw = data.get("intensityAreas") or data.get("intensity_areas") or data.get("intensity")
    if isinstance(raw, list) and raw and isinstance(raw[0], dict) and "intensity" in raw[0] and "areas" not in raw[0]:
        # 已是扁平 intensityAreas
        out = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = _normalize_jma_area_name(item.get("name"))
            inten = _normalize_shindo_text(item.get("intensity") or item.get("max_int"))
            if name and inten:
                out.append({"name": name, "intensity": inten})
        return out or None
    if not isinstance(raw, list):
        return None
    out: List[Dict[str, str]] = []
    for pref in raw:
        if not isinstance(pref, dict):
            continue
        areas = pref.get("areas")
        if isinstance(areas, list) and areas:
            for area in areas:
                if not isinstance(area, dict):
                    continue
                name = _normalize_jma_area_name(area.get("name"))
                inten = _normalize_shindo_text(
                    area.get("max_int") or area.get("intensity") or area.get("maxIntensity")
                )
                if name and inten:
                    out.append({"name": name, "intensity": inten})
        else:
            name = _normalize_jma_area_name(pref.get("name"))
            inten = _normalize_shindo_text(
                pref.get("max_int") or pref.get("intensity") or pref.get("maxIntensity")
            )
            if name and inten:
                out.append({"name": name, "intensity": inten})
    return out or None


def _maybe_fix_place_name(
    place_name: str,
    lat: float,
    lon: float,
    source_type: str,
    *,
    is_warning: bool,
) -> str:
    """与 Jian 同策略：预警 SA/KMA 区域表；速报 FE 查表。"""
    if not place_name or (lat == 0.0 and lon == 0.0):
        return place_name
    try:
        from config import Config
        from utils.place_name_utils import should_apply_place_name_fix, should_apply_fe_place_fix

        config = Config()
        if not should_apply_place_name_fix(config):
            return place_name
        if is_warning and source_type in ("sa", "kma-eew"):
            from utils.region_name_fixer import get_sa_region_fixer, get_kma_region_fixer

            fixer = (
                get_sa_region_fixer()
                if source_type == "sa"
                else get_kma_region_fixer()
            )
            if fixer and fixer.is_supported():
                return fixer.fix_place_name(place_name, lat, lon)
        if not is_warning and should_apply_fe_place_fix(source_type):
            from utils.place_name_fixer import get_place_name_fixer

            fixer = get_place_name_fixer()
            if fixer and fixer.is_supported(source_type):
                return fixer.fix_place_name(place_name, lat, lon, source_type)
    except Exception as e:
        logger.debug(f"[CAPQHT] 地名修正失败: {e}")
    return place_name


def _lookup_kma_placename_zh(lat: float, lon: float) -> str:
    """按坐标查韩国行政区中文名；失败返回空串。"""
    if lat == 0.0 and lon == 0.0:
        return ""
    try:
        from config import Config
        from utils.place_name_utils import should_apply_place_name_fix

        if not should_apply_place_name_fix(Config()):
            return ""
        from utils.region_name_fixer import get_kma_region_fixer

        fixer = get_kma_region_fixer()
        if not fixer or not fixer.is_supported():
            return ""
        name = fixer.lookup_zh_name(lat, lon)
        return str(name).strip() if name else ""
    except Exception as e:
        logger.debug(f"[CAPQHT] KMA placename_zh 查表失败: {e}")
        return ""


def _extract_place(data: Dict[str, Any]) -> str:
    for key in (
        "location",
        "placeName",
        "place",
        "placeEs",
        "regionZh",
        "region",
        "epicenter",
        "epicenter_name",
        "epicenterPlace",
        "headline",
        "title",
    ):
        text = _clean_text(data.get(key))
        if text:
            return text
    return ""


def _extract_event_id(data: Dict[str, Any], internal: str) -> str:
    for key in ("id", "event_id", "eventId", "identifier", "event"):
        text = str(data.get(key) or "").strip()
        if text:
            return text
    return f"{internal}:{data.get('OriginTime') or data.get('originTime') or ''}"


def _localize_tsunami_level(level: Any) -> str:
    raw = str(level or "").strip()
    if not raw:
        return ""
    mapping = {
        "0": "信息",
        "1": "注意",
        "2": "警报",
        "3": "大海啸警报",
        "信息": "信息",
        "蓝色": "蓝色",
        "黄色": "黄色",
        "橙色": "橙色",
        "红色": "红色",
        "绿色": "绿色",
        "Green": "绿色",
        "Yellow": "黄色",
        "Orange": "橙色",
        "Red": "红色",
        "Blue": "蓝色",
        "Information": "信息",
        "Warning": "警报",
        "Advisory": "注意报",
        "Watch": "监视",
        "Tsunami Warning": "海啸警报",
        "津波予報": "海啸预报",
        "津波注意報": "海啸注意报",
        "津波警報": "海啸警报",
        "大津波警報": "大海啸警报",
    }
    return mapping.get(raw, mapping.get(raw.capitalize(), raw))


def _fetch_tsunami_remarks(html_url: str) -> str:
    """从 NMEFC html_url 拉取备注正文（对齐 WeJet）。"""
    if not html_url or not isinstance(html_url, str):
        return ""
    try:
        req = Request(
            html_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            },
        )
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urlopen(req, timeout=10, context=ctx) as resp:
            raw = resp.read()
        html = raw.decode("utf-8", errors="replace")
    except Exception as e:
        logger.debug(f"[CAPQHT][海啸] 拉取 html_url 失败: {html_url[:60]}..., {e}")
        return ""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return ""
    try:
        soup = BeautifulSoup(html, "html.parser")
        full_text = soup.get_text(separator="\n", strip=True)
    except Exception as e:
        logger.debug(f"[CAPQHT][海啸] 解析 HTML 失败: {e}")
        return ""
    if not full_text:
        return ""

    def _strip_note_section(s: str) -> str:
        for note_marker in ("注：", "注:"):
            if note_marker in s:
                s = s.split(note_marker)[0].strip()
                break
        return s

    for marker in ("|| 备注:", "备注:", "|| 备注：", "备注："):
        idx = full_text.find(marker)
        if idx >= 0:
            remarks = full_text[idx + len(marker) :].strip()
            remarks = re.sub(r"\n+", "。", remarks)
            remarks = re.sub(r"\s+", " ", remarks).strip()
            remarks = _strip_note_section(remarks)
            return remarks if remarks else ""
    full_clean = re.sub(r"\n+", "。", re.sub(r"\s+", " ", full_text).strip())
    return _strip_note_section(full_clean)


def _jma_tsunami_area_text(data: Dict[str, Any]) -> str:
    """JMA areas → 预报区摘要。"""
    areas = data.get("areas")
    if not isinstance(areas, list) or not areas:
        return ""
    chunks: List[str] = []
    for item in areas:
        if not isinstance(item, dict):
            continue
        name = _clean_text(item.get("name") or item.get("area") or item.get("region"))
        grade = _clean_text(
            item.get("grade")
            or item.get("level")
            or item.get("level_name")
            or item.get("warning")
        )
        height = _clean_text(item.get("maxHeight") or item.get("height") or item.get("max_height"))
        if not name:
            continue
        bit = name
        if grade:
            bit = f"{bit} {grade}"
        if height:
            bit = f"{bit} {height}"
        chunks.append(bit)
    return "；".join(chunks)


def _noaa_center_org_name(data: Dict[str, Any]) -> str:
    """NOAA/NTWC/PTWC 中文机构名。"""
    info = data.get("center_info")
    if isinstance(info, dict):
        for key in ("kind_zh", "name_zh", "issuer_zh"):
            text = _clean_text(info.get(key))
            if text:
                # kind_zh 常为「国家海啸预警中心（NTWC）」——补美国前缀更清晰
                if key == "kind_zh" and "美国" not in text and "太平洋" not in text:
                    return f"美国{text}"
                return text
    center = _clean_text(data.get("center") or data.get("source")).upper()
    mapping = {
        "NTWC": "美国国家海啸预警中心 (NTWC)",
        "PTWC": "太平洋海啸预警中心 (PTWC)",
        "NWS": "美国国家气象局 (NWS)",
        "NOAA": "美国国家海啸预警中心 (NTWC)",
    }
    return mapping.get(center, "")


def _shock_time_epoch(shock_time: str) -> float:
    """显示用发震时间 → 可比较数值（不依赖系统本地时区）；无法解析为 0。"""
    text = str(shock_time or "").strip()
    if not text:
        return 0.0
    try:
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


class CapqhtAdapter(BaseAdapter):
    """CAPQHT v3 /ws/all + HTTP /v3/all 适配器。"""

    def __init__(self, source_type: str, url: str):
        super().__init__(source_type, url)
        # 每源只保留最新一报：{internal: (shock_epoch, event_id)}
        self._last_report_meta: Dict[str, tuple] = {}

    def _enabled_internals(self) -> Set[str]:
        try:
            from config import (
                Config,
                CAPQHT_SHORT_TO_PARSE_FLAG,
                capqht_internal_enabled,
                capqht_short_to_internal,
            )

            cfg = Config()
            out: Set[str] = set()
            for short in CAPQHT_SHORT_TO_PARSE_FLAG:
                internal = capqht_short_to_internal(short)
                if capqht_internal_enabled(cfg, internal):
                    out.add(internal)
            return out
        except Exception as e:
            logger.debug(f"[CAPQHT] 读取子源开关失败: {e}")
            return set()

    def _parse_warning(self, data: Dict[str, Any], internal: str) -> Optional[Dict[str, Any]]:
        place_name = _extract_place(data)
        shock_time = _parse_origin_time(data, source_type=internal)
        if not place_name and not shock_time:
            return None
        if data.get("is_cancel") is True or data.get("isCancel") is True:
            # 取消报仍展示，带 cancel 标记
            pass
        if internal == "jma" and (
            data.get("is_training") is True
            or data.get("isTraining") is True
            or str(data.get("status") or "").strip() in ("訓練", "训练")
        ):
            logger.debug("[CAPQHT] JMA 训练报，跳过")
            return None

        magnitude = _safe_float(data.get("magnitude", data.get("mag")))
        latitude = _safe_float(data.get("latitude"))
        longitude = _safe_float(data.get("longitude"))
        depth = _extract_depth(data)

        placename_zh = ""
        if internal == "kma-eew":
            placename_zh = _clean_text(
                data.get("placename_zh") or data.get("placeName_zh")
            )
            if not placename_zh:
                placename_zh = _lookup_kma_placename_zh(latitude, longitude)
            if placename_zh:
                place_name = placename_zh
            else:
                place_name = _maybe_fix_place_name(
                    place_name, latitude, longitude, internal, is_warning=True
                )
        else:
            place_name = _maybe_fix_place_name(
                place_name, latitude, longitude, internal, is_warning=True
            )

        intensity = _extract_intensity(data)
        if internal == "kma-eew" and not intensity:
            intensity = _extract_intensity(
                {"maxMMI": data.get("maxMMI"), "mmi": data.get("mmi")}
            )
        updates = data.get("serial") or data.get("number") or data.get("updates")
        try:
            updates_i = int(updates) if updates is not None else None
        except (TypeError, ValueError):
            updates_i = None

        result: Dict[str, Any] = {
            "type": "warning",
            "magnitude": magnitude,
            "latitude": latitude,
            "longitude": longitude,
            "place_name": place_name,
            "shock_time": shock_time,
            "organization": _get_organization_name(internal),
            "event_id": _extract_event_id(data, internal),
            "source_type": internal,
            "raw_data": data,
            "capqht": True,
        }
        if depth is not None:
            result["depth"] = depth
        if placename_zh:
            result["placename_zh"] = placename_zh
        if updates_i is not None:
            result["updates"] = updates_i
        if intensity:
            result["intensity"] = intensity
        if data.get("is_cancel") is not None or data.get("isCancel") is not None:
            result["cancel"] = bool(data.get("is_cancel") or data.get("isCancel"))
        if internal == "cea-pr":
            provinces = data.get("provinces")
            if isinstance(provinces, list) and provinces:
                names = []
                for p in provinces:
                    if isinstance(p, dict):
                        n = str(p.get("name") or p.get("province") or "").strip()
                    else:
                        n = str(p).strip()
                    if n:
                        names.append(n)
                if names:
                    result["province"] = "、".join(names)
        if internal == "jma":
            title = _clean_text(data.get("title"))
            if title:
                result["info_type"] = title
            if data.get("isWarn") is True or str(data.get("info_type") or "").find("警報") >= 0:
                result["warn_area_type"] = "警報"
            elif data.get("isWarn") is False:
                result["warn_area_type"] = "予報"
        return result

    def _parse_report(self, data: Dict[str, Any], internal: str) -> Optional[Dict[str, Any]]:
        place_name = _extract_place(data)
        shock_time = _parse_origin_time(data, source_type=internal)
        if not place_name and not shock_time:
            return None
        magnitude = _safe_float(data.get("magnitude", data.get("mag")))
        latitude = _safe_float(data.get("latitude"))
        longitude = _safe_float(data.get("longitude"))
        depth = _extract_depth(data)

        placename_zh = ""
        if internal == "kma":
            placename_zh = _clean_text(
                data.get("placename_zh") or data.get("placeName_zh")
            )
            if not placename_zh:
                placename_zh = _lookup_kma_placename_zh(latitude, longitude)
            if placename_zh:
                place_name = placename_zh
            else:
                place_name = _maybe_fix_place_name(
                    place_name, latitude, longitude, internal, is_warning=False
                )
        else:
            place_name = _maybe_fix_place_name(
                place_name, latitude, longitude, internal, is_warning=False
            )

        intensity = _extract_intensity(data)
        if internal == "cenc":
            info_type = _cenc_info_type(data)
        elif internal == "jma_eq":
            info_type = _clean_text(
                data.get("infoTypeName") or data.get("title") or data.get("info_kind")
            )
        else:
            info_type = _clean_text(
                data.get("infoTypeName") or data.get("info_type") or data.get("title")
            )
        event_id = _extract_event_id(data, internal)
        # 同槽多事件连推（如 funvisis 一次三条）：只收下发震更新者；同 event_id 仍可更新
        shock_ep = _shock_time_epoch(shock_time)
        prev = self._last_report_meta.get(internal)
        if prev is not None:
            prev_ep, prev_eid = prev
            if event_id and prev_eid and event_id == prev_eid:
                pass  # 同事件续报
            elif shock_ep and prev_ep and shock_ep < prev_ep:
                logger.debug(
                    f"[CAPQHT] 忽略更旧速报: source={internal} "
                    f"shock_time={shock_time!r} keep_eid={prev_eid!r}"
                )
                return None
        self._last_report_meta[internal] = (shock_ep, event_id)

        result: Dict[str, Any] = {
            "type": "report",
            "magnitude": magnitude,
            "latitude": latitude,
            "longitude": longitude,
            "place_name": place_name,
            "shock_time": shock_time,
            "organization": _get_organization_name(internal),
            "event_id": event_id,
            "source_type": internal,
            "raw_data": data,
            "capqht": True,
        }
        if depth is not None:
            result["depth"] = depth
        if placename_zh:
            result["placename_zh"] = placename_zh
        if info_type:
            result["info_type"] = info_type
        if intensity:
            result["intensity"] = intensity
        if internal == "jma_eq":
            areas = _jma_intensity_areas(data)
            if areas:
                result["intensity_areas"] = areas
        return result

    def _parse_tsunami(self, data: Dict[str, Any], internal: str) -> Optional[Dict[str, Any]]:
        shock_time = _parse_origin_time(data, source_type=internal)
        title = _clean_text(data.get("title") or data.get("headline"))
        product = data.get("product") if isinstance(data.get("product"), dict) else {}
        level_raw = (
            data.get("level_text")
            or data.get("level_name")
            or data.get("alert_level")
            or product.get("kind_zh")
            or data.get("level")
            or ""
        )
        level = _localize_tsunami_level(level_raw)
        # 数值级若已有中文 level_text/kind 则优先；纯数字再映射
        if str(level_raw).strip().isdigit() and data.get("level_text"):
            level = _localize_tsunami_level(data.get("level_text"))
        place = _extract_place(data)
        if not place:
            place = _clean_text(
                product.get("title_zh")
                or product.get("region_zh")
                or data.get("region_zh")
                or data.get("region")
            )
        description = _clean_text(
            data.get("narration")
            or data.get("description")
            or data.get("summary")
            or data.get("tex")
        )
        area_text = _jma_tsunami_area_text(data)
        cancelled = bool(data.get("cancelled") or data.get("is_cancel") or data.get("isCancel"))
        if cancelled and not description:
            description = "海啸预警已解除" if internal == "jma_tsunami" else "海啸信息已取消"
        if not shock_time and not title and not place and not description and not area_text:
            return None
        # 冷启动常带回十几天前的「信息/不会引发/已解除」：非现行警戒则按发布时间裁掉
        desc_for_age = f"{description} {title} {level}"
        mild_by_text = any(
            x in desc_for_age
            for x in ("不会引发海啸", "海啸预警已解除", "海啸信息已取消", "津波なし")
        )
        if (
            _tsunami_shock_too_old_for_mild(shock_time)
            and (
                cancelled
                or mild_by_text
                or not _tsunami_level_is_active_alert(level, cancelled=cancelled)
            )
        ):
            logger.debug(
                f"[CAPQHT] 海啸非现行且过旧，跳过: source={internal} "
                f"shock_time={shock_time!r} level={level!r} cancelled={cancelled}"
            )
            return None
        updates = data.get("batch") or data.get("serial") or data.get("number") or data.get("revision")
        try:
            updates_i = int(updates) if updates is not None else None
        except (TypeError, ValueError):
            updates_i = None

        org = _clean_text(data.get("org"))
        if not org and internal == "usgs_tsunami":
            org = _noaa_center_org_name(data)
        if not org:
            org = _get_organization_name(internal)
        if updates_i is not None:
            org = f"{org} 第{updates_i}报"
        # 「无」等空级别不拼进标头
        if level and level not in org and level not in ("无", "なし", "none", "None", "-"):
            org = f"{org} {level}".strip()

        lat = _safe_float(data.get("latitude"))
        lon = _safe_float(data.get("longitude"))
        if place and internal in ("usgs_tsunami", "gdacs_tsunami"):
            place = _maybe_fix_place_name(place, lat, lon, internal, is_warning=False) or place
        place_name = place or level or title or "海啸信息"
        if cancelled and internal == "jma_tsunami" and place_name in ("海啸信息", level, title):
            place_name = description or "海啸预警已解除"

        depth = _extract_depth(data)
        result: Dict[str, Any] = {
            "type": "report",
            "is_tsunami": True,
            "source_type": internal,
            "place_name": place_name,
            "shock_time": shock_time,
            "organization": org,
            "magnitude": _safe_float(data.get("magnitude")),
            "latitude": lat,
            "longitude": lon,
            "event_id": _extract_event_id(data, internal),
            "tsunami_level": level,
            "tsunami_level_raw": str(level_raw),
            "tsunami_warning_level": level,
            "tsunami_headline": title or _clean_text(product.get("title_zh")),
            "tsunami_description": description,
            "tsunami_warning_title": title or _clean_text(product.get("title_zh")),
            "raw_data": data,
            "capqht": True,
        }
        if depth is not None:
            result["depth"] = depth
        if place and internal == "tsunami":
            # NMEFC：地点作震中副标题，便于拼「…发生X级」
            result["tsunami_place"] = place
            result["tsunami_warning_subtitle"] = place
        if area_text:
            result["tsunami_area"] = area_text
        html_url = str(data.get("html_url") or data.get("htmlUrl") or data.get("url") or "").strip()
        if html_url:
            result["detail_url"] = html_url
            if internal == "tsunami":
                remarks = _fetch_tsunami_remarks(html_url)
                if remarks:
                    result["tsunami_remarks"] = remarks
        return result

    def _parse_by_internal(
        self, data: Dict[str, Any], internal: str
    ) -> Optional[Dict[str, Any]]:
        if not isinstance(data, dict) or not data:
            return None
        if internal in CAPQHT_TSUNAMI_INTERNAL:
            return self._parse_tsunami(data, internal)
        if internal in CAPQHT_WARNING_INTERNAL:
            return self._parse_warning(data, internal)
        return self._parse_report(data, internal)

    def _parse_one_frame(self, frame: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(frame, dict):
            return None
        msg_type = _normalize_type(frame.get("type"))
        if msg_type in ("heartbeat", "ping", "pong", "error", "all"):
            return None
        data_obj = frame.get("Data")
        if not isinstance(data_obj, dict) or not data_obj:
            return None
        internal = _resolve_internal(msg_type)
        if not internal:
            return None
        if internal not in self._enabled_internals():
            return None
        return self._parse_by_internal(data_obj, internal)

    def _parse_http_all_snapshot(self, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        """解析 HTTP /v3/all 聚合快照。"""
        enabled = self._enabled_internals()
        results: List[Dict[str, Any]] = []
        for key, item in payload.items():
            if not isinstance(key, str):
                continue
            api_type = _normalize_type(key)
            if api_type in _SKIP_TOP_KEYS:
                continue
            internal = _resolve_internal(api_type)
            if not internal or internal not in enabled:
                continue
            if not isinstance(item, dict):
                continue
            data_obj = item.get("Data") if isinstance(item.get("Data"), dict) else item
            if not isinstance(data_obj, dict) or not data_obj:
                continue
            parsed = self._parse_by_internal(data_obj, internal)
            if parsed:
                results.append(parsed)
        return results

    def parse_all_sources(self, raw_data: Any) -> List[Dict[str, Any]]:
        try:
            if isinstance(raw_data, str):
                data = json.loads(raw_data)
            else:
                data = raw_data
            if isinstance(data, list):
                results: List[Dict[str, Any]] = []
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    one = self._parse_one_frame(item)
                    if one:
                        results.append(one)
                if results:
                    logger.info(f"[CAPQHT] 批量解析 {len(results)} 条")
                return results
            if isinstance(data, dict):
                msg_type = _normalize_type(data.get("type"))
                if msg_type == "all" or any(
                    isinstance(k, str)
                    and _normalize_type(k) not in _SKIP_TOP_KEYS
                    and isinstance(v, dict)
                    and ("Data" in v or "md5" in v)
                    for k, v in data.items()
                ):
                    # HTTP 快照或带 type=all 的聚合
                    return self._parse_http_all_snapshot(data)
                one = self._parse_one_frame(data)
                return [one] if one else []
            return []
        except Exception as e:
            logger.error(f"[CAPQHT] parse_all_sources 失败: {e}")
            return []

    def parse(self, raw_data: Any) -> Optional[Dict[str, Any]]:
        try:
            if isinstance(raw_data, str):
                try:
                    data = json.loads(raw_data)
                except (json.JSONDecodeError, TypeError, ValueError):
                    return None
            else:
                data = raw_data
            if isinstance(data, list):
                all_parsed = self.parse_all_sources(data)
                return all_parsed[0] if all_parsed else None
            if isinstance(data, dict):
                msg_type = _normalize_type(data.get("type"))
                if msg_type == "all":
                    items = self._parse_http_all_snapshot(data)
                    return items[0] if items else None
                return self._parse_one_frame(data)
            return None
        except Exception as e:
            logger.error(f"[CAPQHT] parse 失败: {e}")
            return None

    def fetch_http_all(self, http_url: str = "") -> List[Dict[str, Any]]:
        """HTTP 冷启动拉取 /v3/all。"""
        try:
            from config import CAPQHT_HTTP_ALL_URL, USER_AGENT

            url = (http_url or CAPQHT_HTTP_ALL_URL or "").strip()
            if not url:
                return []
            req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urlopen(req, timeout=25) as resp:
                raw = resp.read()
            payload = json.loads(raw.decode("utf-8", errors="replace"))
            if not isinstance(payload, dict):
                return []
            results = self._parse_http_all_snapshot(payload)
            logger.info(f"[CAPQHT] HTTP /v3/all 冷启动解析 {len(results)} 条")
            return results
        except Exception as e:
            logger.warning(f"[CAPQHT] HTTP 冷启动失败: {e}")
            return []

    def get_message_type(self, data: Dict[str, Any]) -> str:
        return data.get("type", "report")
