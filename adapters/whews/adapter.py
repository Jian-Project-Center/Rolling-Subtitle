#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WeJet 数据源适配器主体。"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Set

from adapters.base_adapter import BaseAdapter
from adapters.whews.helpers import (  # noqa: F401
    WHEWS_CMT_INTERNAL,
    WHEWS_FLAT_TSUNAMI_INTERNAL,
    WHEWS_SKIP_SOURCES,
    WHEWS_SOURCE_FLAG_FIELD,
    WHEWS_UTC9_WARNING,
    WHEWS_WARNING_INTERNAL,
    _extract_cwa_location,
    _get_organization_name,
    _is_whews_training,
    _maybe_fix_place_name,
    _resolve_event_id,
    _safe_float,
    logger,
    normalize_whews_source,
    resolve_whews_internal_source,
)
from adapters.whews.tsunami import WhewsTsunamiMixin
from utils import timezone_utils

class WhewsAdapter(WhewsTsunamiMixin, BaseAdapter):
    """WeJet WebSocket 适配器（独立解析）。"""

    def __init__(self, source_name: str, source_url: str):
        super().__init__(source_name, source_url)
        path = (source_url or "").rstrip("/").split("/")[-1].split("?")[0].lower()
        self.endpoint = path or "all"

    def _enabled_internal_sources(self) -> Set[str]:
        """根据配置返回当前允许解析的内部 source_type 集合。"""
        from config import Config, is_whews_all_enabled, DATA_PROVIDER_WHEWS

        config = getattr(self, "_config", None) or Config()
        if config.get_active_data_provider() != DATA_PROVIDER_WHEWS:
            return set()
        if not is_whews_all_enabled(config.enabled_sources):
            return set()
        msg = getattr(config, "message_config", None)
        if msg is None:
            return set()
        out: Set[str] = set()
        for internal, field in WHEWS_SOURCE_FLAG_FIELD.items():
            if getattr(msg, field, True):
                out.add(internal)
        return out

    @staticmethod
    def _dict_get_ci(d: Any, *keys: str) -> Any:
        """按候选键取值；键名大小写不敏感。"""
        if not isinstance(d, dict) or not keys:
            return None
        wanted = {str(k).lower() for k in keys}
        for k, v in d.items():
            if isinstance(k, str) and k.lower() in wanted:
                return v
        return None

    @classmethod
    def _extract_source_short(cls, frame: Dict[str, Any]) -> str:
        """从帧中提取 WHEWS source 短名（值与键名均兼容大小写）。"""
        src = cls._dict_get_ci(frame, "source")
        if src is not None and str(src).strip():
            return normalize_whews_source(src)
        data = cls._dict_get_ci(frame, "Data", "data")
        if isinstance(data, dict):
            inner = cls._dict_get_ci(data, "source")
            if inner is not None and str(inner).strip():
                return normalize_whews_source(inner)
        return ""

    # ------------------------------------------------------------------
    # 独立字段解析
    # ------------------------------------------------------------------

    def _parse_warning(self, data: Dict[str, Any], source_type: str) -> Optional[Dict[str, Any]]:
        """解析地震预警（jma_eew / cwa_eew / sa_eew / kma_eew）。"""
        place_name = (
            data.get("placeName")
            or data.get("place_name")
            or data.get("location")
            or data.get("loc")
            or data.get("epicenter")
            or data.get("locationDesc")
            or ""
        )
        if source_type == "kma-eew" and not place_name:
            place_name = data.get("placeNameKo") or ""

        shock_time = (
            data.get("shockTime")
            or data.get("shock_time")
            or data.get("createTime")
            or data.get("time")
            or data.get("timestamp")
            or ""
        )
        # kma_eew 可用 epoch 毫秒补全
        if not shock_time and source_type == "kma-eew":
            origin_ms = data.get("originTime")
            if origin_ms is not None:
                try:
                    from datetime import datetime, timezone, timedelta

                    ms = int(origin_ms)
                    dt = datetime.fromtimestamp(ms / 1000.0, tz=timezone(timedelta(hours=9)))
                    shock_time = dt.strftime("%Y-%m-%d %H:%M:%S")
                except (ValueError, TypeError, OSError):
                    pass

        if not place_name and not shock_time:
            event_id = data.get("eventId", data.get("id", "unknown"))
            logger.warning(
                f"[WHEWS] 预警缺少 placeName/shockTime: source_type={source_type}, eventId={event_id}"
            )

        magnitude = _safe_float(data.get("magnitude", 0))
        # Early-est 等源常用 mb / Mw，无统一 magnitude 字段
        if magnitude <= 0:
            for mag_key in ("mb", "mB", "Mw", "mw", "Ms", "ms", "ML", "ml"):
                if data.get(mag_key) is not None and data.get(mag_key) != "":
                    magnitude = _safe_float(data.get(mag_key), 0)
                    if magnitude > 0:
                        break
        latitude = _safe_float(data.get("latitude", 0))
        longitude = _safe_float(data.get("longitude", 0))
        depth = _safe_float(data.get("depth", 0))

        place_name = _maybe_fix_place_name(
            str(place_name), latitude, longitude, source_type, is_warning=True
        )

        if shock_time:
            if source_type in WHEWS_UTC9_WARNING:
                shock_time = timezone_utils.jst_to_display(str(shock_time))
            else:
                shock_time = timezone_utils.cst_to_display(str(shock_time))

        intensity = data.get("epiIntensity") or data.get("maxIntensity") or ""
        if source_type == "kma-eew":
            intensity = data.get("maxMmi")
            if intensity is None or intensity == "":
                intensity = data.get("maxMmiLabel") or ""
        if isinstance(intensity, (int, float)):
            intensity = str(intensity)

        updates = data.get("updates", 1)
        if isinstance(updates, str):
            try:
                updates = int(updates)
            except (ValueError, TypeError):
                updates = 1

        result: Dict[str, Any] = {
            "type": "warning",
            "magnitude": magnitude,
            "latitude": latitude,
            "longitude": longitude,
            "depth": depth,
            "place_name": place_name,
            "shock_time": shock_time,
            "organization": _get_organization_name(source_type),
            "event_id": data.get("eventId", data.get("id", "")),
            "intensity": intensity,
            "updates": updates,
            "source_type": source_type,
            "raw_data": data,
            "whews": True,
        }

        if source_type == "jma":
            if "infoTypeName" in data:
                result["info_type"] = data.get("infoTypeName")
            if "isFinal" in data or "final" in data:
                result["final"] = bool(data.get("isFinal", data.get("final", False)))
            if "isCancel" in data or "cancel" in data:
                result["cancel"] = bool(data.get("isCancel", data.get("cancel", False)))
            if "isWarn" in data:
                result["isWarn"] = bool(data.get("isWarn"))
            if "isPLUM" in data:
                result["isPLUM"] = bool(data.get("isPLUM"))
            lg = str(data.get("lgIntensity") or "").strip()
            if lg and lg not in ("0", "不明"):
                result["lg_intensity"] = lg
            warn_area = data.get("warnArea") or data.get("WarnArea")
            if isinstance(warn_area, list) and warn_area:
                result["wolfx_warn_areas"] = warn_area
                # 推断预报/警报
                for item in warn_area:
                    if isinstance(item, dict):
                        t = str(item.get("Type") or item.get("type") or "").strip()
                        if t:
                            result["warn_area_type"] = t
                            break
                if not result.get("warn_area_type"):
                    if data.get("isWarn") is True:
                        result["warn_area_type"] = "警報"
                    elif data.get("isWarn") is False:
                        result["warn_area_type"] = "予報"

        if source_type == "cwa-eew" and "locationDesc" in data:
            result["location_desc"] = data.get("locationDesc")

        if source_type == "kma-eew":
            areas = data.get("maxAreasZh") or data.get("affectedAreas")
            if areas:
                result["affected_areas"] = areas
            if data.get("infoType"):
                result["info_type"] = data.get("infoType")

        if source_type == "cea-pr":
            province = str(data.get("province") or "").strip()
            if province:
                result["province"] = province

        return result

    def _parse_report(self, data: Dict[str, Any], source_type: str) -> Optional[Dict[str, Any]]:
        """解析地震速报（国际/国内台网与省级）。"""
        if source_type == "cwa":
            place_name = _extract_cwa_location(data)
        else:
            place_name = data.get("placeName", data.get("title", "")) or ""

        shock_time = data.get("shockTime", data.get("createTime", "")) or ""
        if not place_name and not shock_time:
            return None

        raw_mag = data.get("magnitude")
        if raw_mag is None:
            raw_mag = data.get("magnitudel")
        magnitude = _safe_float(raw_mag, 0)
        latitude = _safe_float(data.get("latitude", 0))
        longitude = _safe_float(data.get("longitude", 0))
        depth = _safe_float(data.get("depth", 0))

        place_name = _maybe_fix_place_name(
            str(place_name), latitude, longitude, source_type, is_warning=False
        )

        if shock_time:
            shock_time = timezone_utils.cst_to_display(str(shock_time))

        event_id = _resolve_event_id(
            data, source_type, place_name, shock_time, latitude, longitude
        )
        info_type = (
            data.get("infoTypeName", "")
            if source_type not in ("hko", "usgs")
            else ""
        )

        result: Dict[str, Any] = {
            "type": "report",
            "magnitude": magnitude,
            "latitude": latitude,
            "longitude": longitude,
            "depth": depth,
            "place_name": place_name,
            "shock_time": shock_time,
            "organization": _get_organization_name(source_type),
            "event_id": event_id,
            "source_type": source_type,
            "raw_data": data,
        }
        if info_type:
            result["info_type"] = info_type

        intensity = data.get("maxIntensity") or data.get("epiIntensity")
        if intensity is not None and intensity != "":
            result["intensity"] = intensity if isinstance(intensity, str) else str(intensity)

        if source_type == "hko" and "region" in data:
            result["region"] = data.get("region")
        if source_type == "usgs" and "url" in data:
            result["url"] = data.get("url")

        return result

    def _parse_weather(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """解析气象预警（国内为主、香港为辅的展示文案）。"""
        event_id = data.get("id", data.get("eventId", ""))
        headline = str(data.get("headline") or data.get("title") or "").strip()
        title = str(data.get("title") or headline or "").strip()
        if not event_id:
            effective = data.get("effective", "")
            if headline and effective:
                event_id = f"{headline}_{effective}"

        display_title = self._format_weatheralarm_display(headline or title)

        eff_raw = data.get("effective", "")
        eff_display = (
            timezone_utils.flexible_time_to_display(str(eff_raw)) if eff_raw else ""
        )
        description = str(data.get("description") or "").strip()
        if description:
            description = re.sub(r"\s+", " ", description.replace("\n", " ")).strip()

        return {
            "type": "weather",
            "magnitude": 0,
            "latitude": _safe_float(data.get("latitude", 0)),
            "longitude": _safe_float(data.get("longitude", 0)),
            "depth": 0,
            "place_name": display_title,
            "shock_time": eff_display or str(eff_raw).strip(),
            "organization": _get_organization_name("weatheralarm"),
            "title": display_title,
            "description": description,
            "warning_type": data.get("type", ""),
            "event_id": event_id,
            "source_type": "weatheralarm",
            "raw_data": data,
        }

    @staticmethod
    def _format_weatheralarm_display(headline: str) -> str:
        """
        重写气象预警滚动文案：大陆 NMC 预警保留省市区主体；
        香港/澳门相关预警单独标注，不作为大陆主体。
        """
        text = (headline or "").strip()
        if not text:
            return ""
        hk_markers = ("香港", "澳門", "澳门", "HKO", "Hong Kong")
        is_hk = any(m in text for m in hk_markers)
        m = re.match(r"^(.+?)发布(.+)$", text)
        if m:
            region = m.group(1).strip()
            warning = m.group(2).strip()
            if is_hk or any(x in region for x in ("香港", "澳门", "澳門")):
                return f"【港澳气象预警】{region} {warning}"
            return f"{region} {warning}"
        if is_hk:
            return f"【港澳气象预警】{text}"
        return text

    def _parse_volcano(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """解析日本气象厅火山情报（source=va）。"""
        if not data or not isinstance(data, dict):
            return None
        volcano = str(data.get("volcanoName") or "").strip()
        title = str(
            data.get("kindName") or data.get("title") or data.get("infoKind") or ""
        ).strip()
        description = str(
            data.get("observation")
            or data.get("headline")
            or data.get("activity")
            or ""
        ).strip()
        name = str(data.get("publishingOffice") or "日本气象厅").strip()
        report_time = data.get("reportTime") or data.get("targetTime") or ""
        shock_time = ""
        if report_time:
            try:
                shock_time = timezone_utils.jst_to_display(str(report_time))
            except Exception:
                shock_time = str(report_time).strip()
        if not volcano and not title and not description:
            return None
        return {
            "type": "volcano",
            "source_type": "jma_volcano",
            "title": title,
            "volcano": volcano,
            "description": description,
            "name": name,
            "shock_time": shock_time,
            "place_name": volcano or title,
            "organization": _get_organization_name("jma_volcano"),
            "event_id": str(data.get("id") or ""),
            "latitude": _safe_float(data.get("latitude"), 0),
            "longitude": _safe_float(data.get("longitude"), 0),
            "raw_data": data,
        }

    @staticmethod
    def _clean_ws_text(value: Any) -> str:
        """压缩空白，保留可读标点。"""
        text = str(value or "").strip()
        if not text:
            return ""
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def _append_report_suffix(org: str, updates: Any, level: str = "") -> str:
        """统一追加「第N报」与级别后缀。"""
        out = (org or "").strip()
        if updates not in (None, "", 0, "0"):
            try:
                out = f"{out} 第{int(updates)}报"
            except (TypeError, ValueError):
                out = f"{out} 第{updates}报"
        level = (level or "").strip()
        if level:
            out = f"{out} {level}".strip()
        return out




    def _parse_cmt(
        self, data: Dict[str, Any], source_type: str
    ) -> Optional[Dict[str, Any]]:
        """解析矩心矩张量解（cmt_usgs / cmt_emsc / cmt_cenc / cmt_ingv）。"""
        if not data or not isinstance(data, dict):
            return None
        place_name = str(data.get("placeName") or data.get("title") or "").strip()
        shock_time = str(data.get("shockTime") or data.get("createTime") or "").strip()
        if not place_name and not shock_time:
            return None
        latitude = _safe_float(data.get("latitude", 0))
        longitude = _safe_float(data.get("longitude", 0))
        depth_raw = data.get("depth", "")
        if isinstance(depth_raw, str):
            match = re.match(r"^([\d.]+)", depth_raw.strip())
            depth = _safe_float(match.group(1), 10.0) if match else 10.0
        else:
            depth = _safe_float(depth_raw, 10.0)
        all_mag = data.get("allMagnitudes") or {}
        magnitude = _safe_float(
            all_mag.get("Mww")
            or all_mag.get("Mw")
            or all_mag.get("M")
            or all_mag.get("mB")
            or all_mag.get("mb")
            or all_mag.get("Mwp")
            or data.get("magnitude")
            or 0
        )
        nodal_plane_1 = str(data.get("nodalPlane1") or data.get("np1") or "").strip()
        nodal_plane_2 = str(data.get("nodalPlane2") or data.get("np2") or "").strip()
        if shock_time:
            shock_time = timezone_utils.cst_to_display(shock_time)
        place_name = _maybe_fix_place_name(
            place_name, latitude, longitude, source_type, is_warning=False
        )
        event_id = _resolve_event_id(
            data, source_type, place_name, shock_time, latitude, longitude
        )
        result: Dict[str, Any] = {
            "type": "report",
            "is_cmt": True,
            "source_type": source_type,
            "place_name": place_name,
            "shock_time": shock_time,
            "magnitude": magnitude,
            "latitude": latitude,
            "longitude": longitude,
            "depth": depth,
            "organization": _get_organization_name(source_type),
            "event_id": event_id,
            "raw_data": data,
        }
        if nodal_plane_1:
            result["nodal_plane_1"] = nodal_plane_1
        if nodal_plane_2:
            result["nodal_plane_2"] = nodal_plane_2
        for key in ("mnn", "mee", "mdd", "mne", "mnd", "med"):
            val = data.get(key)
            if val is not None and (val != "" if isinstance(val, str) else True):
                result[key] = val
        return result

    def _parse_by_internal(
        self, data_obj: Dict[str, Any], internal: str
    ) -> Optional[Dict[str, Any]]:
        """按内部 source_type 分发到独立解析函数。"""
        if internal == "weatheralarm":
            return self._parse_weather(data_obj)
        if internal == "tsunami":
            return self._parse_tsunami(data_obj)
        if internal in WHEWS_FLAT_TSUNAMI_INTERNAL:
            return self._parse_overseas_tsunami(data_obj, internal)
        if internal == "jma_tsunami":
            return self._parse_jma_tsunami(data_obj)
        if internal == "jma_volcano":
            return self._parse_volcano(data_obj)
        if internal in WHEWS_CMT_INTERNAL:
            return self._parse_cmt(data_obj, internal)
        if internal == "cenc_int":
            return self._parse_cenc_int(data_obj)
        if internal == "cheji":
            return self._parse_cheji(data_obj)
        if internal == "nea":
            return self._parse_nea(data_obj)
        if internal in WHEWS_WARNING_INTERNAL:
            return self._parse_warning(data_obj, internal)
        return self._parse_report(data_obj, internal)







    # ------------------------------------------------------------------
    # 帧入口
    # ------------------------------------------------------------------

    def _parse_one_frame(self, frame: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """解析单帧业务数据。"""
        if not isinstance(frame, dict):
            return None
        msg_type = normalize_whews_source(self._dict_get_ci(frame, "type") or "")
        if msg_type in (
            "heartbeat",
            "ping",
            "pong",
            "hello",
            "auth_ok",
            "auth_fail",
            "auth",
            "refresh",
            "error",
        ):
            return None
        data_obj = self._dict_get_ci(frame, "Data", "data")
        if data_obj is None:
            return None

        short = self._extract_source_short(frame)
        if not short and self.endpoint == "cenc":
            short = "cenc"
        if not short and self.endpoint in ("cea", "cea-pr", "cea_pr"):
            short = "cea-pr" if self.endpoint in ("cea-pr", "cea_pr") else "cea"
        if not short:
            logger.debug("[WHEWS] 无法识别 source，跳过")
            return None

        if short in WHEWS_SKIP_SOURCES or short.replace("_", "-") in WHEWS_SKIP_SOURCES:
            logger.debug(f"[WHEWS] source={short} 已下线/跳过，忽略")
            return None

        internal = resolve_whews_internal_source(short)
        if not internal:
            logger.info(f"[WHEWS] 未支持的 source={short}，跳过")
            return None

        enabled = self._enabled_internal_sources()
        if internal not in enabled:
            logger.debug(f"[WHEWS] source={short}({internal}) 未勾选解析，跳过")
            return None

        if not isinstance(data_obj, dict) or not data_obj:
            return None

        if _is_whews_training(data_obj):
            logger.debug(f"[WHEWS] 训练报跳过: source={short}({internal})")
            return None

        parsed = self._parse_by_internal(data_obj, internal)
        if not parsed:
            return None
        parsed["whews"] = True
        parsed["jian"] = False
        # 溯源：规范化短名写入 raw 旁注，便于调试
        parsed.setdefault("update_source", short)
        return parsed

    def parse_all_sources(self, raw_data: Any) -> List[Dict[str, Any]]:
        """解析首连补发的数组帧。"""
        try:
            if isinstance(raw_data, str):
                data = json.loads(raw_data)
            else:
                data = raw_data
            if not isinstance(data, list):
                one = self._parse_one_frame(data) if isinstance(data, dict) else None
                return [one] if one else []
            results: List[Dict[str, Any]] = []
            for item in data:
                parsed = self._parse_one_frame(item) if isinstance(item, dict) else None
                if parsed:
                    results.append(parsed)
            if results:
                logger.info(f"[WHEWS] 首连数组解析出 {len(results)} 条")
            return results
        except Exception as e:
            logger.error(f"[WHEWS] parse_all_sources 失败: {e}")
            return []


    def _parse_cenc_int(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """CENC 烈度速报（/ws/cenc_int）。"""
        if not isinstance(data, dict):
            return None
        place = str(data.get("placeName") or data.get("place") or data.get("title") or "").strip()
        shock_time = str(data.get("shockTime") or data.get("originTime") or data.get("createTime") or "").strip()
        if not place and not shock_time:
            return None
        if shock_time:
            shock_time = timezone_utils.cst_to_display(shock_time)
        lat = _safe_float(data.get("latitude", 0))
        lon = _safe_float(data.get("longitude", 0))
        mag = _safe_float(data.get("magnitude", 0))
        depth = _safe_float(data.get("depth", 0))
        intensity = data.get("intensity") or data.get("maxIntensity") or data.get("epiIntensity")
        result: Dict[str, Any] = {
            "type": "report",
            "source_type": "cenc_int",
            "place_name": place,
            "shock_time": shock_time,
            "magnitude": mag,
            "latitude": lat,
            "longitude": lon,
            "depth": depth,
            "organization": _get_organization_name("cenc_int"),
            "event_id": _resolve_event_id(data, "cenc_int", place, shock_time, lat, lon),
            "raw_data": data,
            "whews": True,
        }
        if intensity is not None and str(intensity).strip():
            result["intensity"] = str(intensity)
        return result

    def _parse_cheji(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """自然资源部自然灾害风险预警（/ws/cheji）。"""
        if not isinstance(data, dict):
            return None
        title = str(data.get("title") or data.get("headline") or data.get("placeName") or "").strip()
        t = str(data.get("shockTime") or data.get("publishTime") or data.get("createTime") or data.get("time") or "").strip()
        if not title and not t:
            return None
        if t:
            t = timezone_utils.flexible_time_to_display(t) if hasattr(timezone_utils, "flexible_time_to_display") else timezone_utils.cst_to_display(t)
        return {
            "type": "report",
            "source_type": "cheji",
            "place_name": title,
            "shock_time": t,
            "magnitude": 0,
            "latitude": _safe_float(data.get("latitude", 0)),
            "longitude": _safe_float(data.get("longitude", 0)),
            "depth": 0,
            "organization": _get_organization_name("cheji"),
            "event_id": str(data.get("id") or data.get("eventId") or title),
            "raw_data": data,
            "whews": True,
            "is_hazard": True,
        }

    def _parse_nea(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """新加坡 NEA / 近地小行星（/ws/nea）；Data 为汇总对象含 items 列表。"""
        if not isinstance(data, dict):
            return None
        items = data.get("items")
        chosen: Optional[Dict[str, Any]] = None
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and it.get("impactRisk") is True:
                    chosen = it
                    break
            if chosen is None:
                for it in items:
                    if isinstance(it, dict):
                        chosen = it
                        break
        if chosen is None:
            # 兼容单条形态
            if data.get("name") or data.get("flybyTime"):
                chosen = data
            else:
                return None
        name = str(chosen.get("name") or chosen.get("designation") or "").strip() or "近地小行星"
        flyby = str(
            chosen.get("flybyTime")
            or chosen.get("flybyTimeUtc")
            or data.get("updateTime")
            or ""
        ).strip()
        dist_km = chosen.get("missDistanceKm")
        place = name
        try:
            if dist_km is not None and float(dist_km) > 0:
                place = f"{name} 近地飞越（约 {float(dist_km):.0f} km）"
        except (TypeError, ValueError):
            place = f"{name} 近地飞越"
        if flyby:
            try:
                flyby = (
                    timezone_utils.flexible_time_to_display(flyby)
                    if hasattr(timezone_utils, "flexible_time_to_display")
                    else timezone_utils.cst_to_display(flyby)
                )
            except Exception:
                pass
        risk_n = data.get("impactRiskCount")
        event_id = str(
            chosen.get("id")
            or data.get("id")
            or f"nea:{name}:{flyby}"
        )
        result: Dict[str, Any] = {
            "type": "report",
            "source_type": "nea",
            "place_name": place,
            "shock_time": flyby,
            "magnitude": 0,
            "latitude": 0,
            "longitude": 0,
            "depth": 0,
            "organization": _get_organization_name("nea"),
            "event_id": event_id,
            "raw_data": data,
            "whews": True,
            "is_nea": True,
        }
        if risk_n is not None:
            try:
                result["nea_impact_risk_count"] = int(risk_n)
            except (TypeError, ValueError):
                pass
        return result

    def parse(self, raw_data: Any) -> Optional[Dict[str, Any]]:
        """解析单条消息；若为数组则返回第一条有效数据（完整列表走 parse_all_sources）。"""
        try:
            if isinstance(raw_data, str):
                try:
                    data = json.loads(raw_data)
                except (json.JSONDecodeError, TypeError, ValueError):
                    logger.debug("[WHEWS] 非 JSON 字符串，跳过")
                    return None
            else:
                data = raw_data
            if isinstance(data, list):
                all_parsed = self.parse_all_sources(data)
                return all_parsed[0] if all_parsed else None
            if isinstance(data, dict):
                return self._parse_one_frame(data)
            return None
        except Exception as e:
            logger.error(f"[WHEWS] parse 失败: {e}")
            return None

    def get_message_type(self, data: Dict[str, Any]) -> str:
        """获取消息类型。"""
        return data.get("type", "report") if isinstance(data, dict) else "report"
