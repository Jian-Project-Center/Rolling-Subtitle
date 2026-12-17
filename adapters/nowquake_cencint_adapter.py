#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Nowquake CENC 烈度速报 WebSocket / HTTP 适配器（V2）。

文档：https://doc.nowquake.cn/?url=./docs/cencint.json
WS：wss://api-cencint-public.nowquake.cn/v2/websocket
HTTP：https://api-cencint-public.nowquake.cn （首连建议 GET 一次详情，后续靠 WS 推送）
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import requests

from .base_adapter import BaseAdapter
from utils import timezone_utils
from utils.logger import get_logger

logger = get_logger()

NOWQUAKE_CENCINT_HTTP_BASE = "https://api-cencint-public.nowquake.cn"
NOWQUAKE_CENCINT_ORG = "中国地震台网中心地震烈度速报"


class NowquakeCencintAdapter(BaseAdapter):
    """解析 Nowquake CENC 烈度速报 V2（heartbeat / report / collection）。"""

    def __init__(self, source_name: str, source_url: str):
        """初始化并准备事件去重状态。"""
        super().__init__(source_name, source_url)
        self._last_event_key = ""

    def parse(self, raw_data: Any) -> Optional[Dict[str, Any]]:
        """解析 WebSocket / HTTP JSON。"""
        if isinstance(raw_data, str):
            try:
                import json

                raw_data = json.loads(raw_data)
            except (json.JSONDecodeError, TypeError, ValueError):
                return None
        if not isinstance(raw_data, dict):
            return None

        msg_type = str(raw_data.get("type") or "").strip().lower()
        if msg_type in ("heartbeat", "pong", "ping", "error"):
            return None
        meta = raw_data.get("metadata") if isinstance(raw_data.get("metadata"), dict) else {}
        meta_type = str(meta.get("type") or "").strip().lower()
        if meta_type in ("heartbeat", "pong"):
            return None
        schema_type = str((raw_data.get("schema") or {}).get("type") or "").strip()
        if schema_type in (
            "cenc-intensity-stream",
            "cenc-intensity-event-list",
            "cenc-intensity-report-list",
            "cenc-intensity-error",
        ):
            return None
        if schema_type == "cenc-intensity-report-collection":
            items = raw_data.get("data") if isinstance(raw_data.get("data"), list) else []
            last = None
            for item in items:
                if isinstance(item, dict):
                    parsed = self._parse_v2_report(item)
                    if parsed:
                        last = parsed
            return last
        if schema_type == "cenc-intensity-report":
            return self._parse_v2_report(raw_data)
        # 无 schema 时不当业务（V2 必有 schema）
        return None

    def fetch_latest_event(self, timeout: float = 12.0) -> Optional[Dict[str, Any]]:
        """首连 HTTP 拉取最新事件完整报（仅一次，不做持续轮询）。"""
        try:
            listing = requests.get(
                f"{NOWQUAKE_CENCINT_HTTP_BASE}/v2/events",
                params={"offset": 0, "limit": 1},
                timeout=timeout,
            )
            if listing.status_code in (404, 410):
                logger.debug("[cenc-ir/nowquake] /v2/events 无可用事件")
                return None
            listing.raise_for_status()
            body = listing.json()
            rows = body.get("data") if isinstance(body, dict) else None
            if not isinstance(rows, list) or not rows:
                logger.debug("[cenc-ir/nowquake] /v2/events 空列表")
                return None
            event_id = str((rows[0] or {}).get("eventId") or "").strip()
            if not event_id:
                logger.debug("[cenc-ir/nowquake] /v2/events 无有效 eventId")
                return None
            detail = requests.get(
                f"{NOWQUAKE_CENCINT_HTTP_BASE}/v2/events/{event_id}/reports/latest",
                timeout=timeout,
            )
            if detail.status_code in (404, 410):
                detail = requests.get(
                    f"{NOWQUAKE_CENCINT_HTTP_BASE}/v2/events/{event_id}",
                    timeout=timeout,
                )
            if detail.status_code in (404, 410):
                logger.debug("[cenc-ir/nowquake] 事件 %s 已撤销或不可用", event_id)
                return None
            detail.raise_for_status()
            report = detail.json()
            if not isinstance(report, dict):
                return None
            return self.parse(report)
        except Exception as e:
            logger.warning(f"[cenc-ir/nowquake] 首连拉取最新烈度速报失败: {e}")
            return None

    def _parse_v2_report(self, envelope: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """将 V2Report 转为内部 cenc-ir 标准结构。"""
        schema_type = str((envelope.get("schema") or {}).get("type") or "").strip()
        if schema_type and schema_type != "cenc-intensity-report":
            return None

        meta = envelope.get("metadata") if isinstance(envelope.get("metadata"), dict) else {}
        identity = meta.get("identity") if isinstance(meta.get("identity"), dict) else {}
        timestamps = meta.get("timestamps") if isinstance(meta.get("timestamps"), dict) else {}
        data = envelope.get("data") if isinstance(envelope.get("data"), dict) else {}
        event = data.get("event") if isinstance(data.get("event"), dict) else {}
        report = data.get("report") if isinstance(data.get("report"), dict) else {}
        details = data.get("details") if isinstance(data.get("details"), dict) else {}
        epicenter = event.get("epicenter") if isinstance(event.get("epicenter"), dict) else {}

        place_name = str(epicenter.get("name") or "").strip()
        shock_raw = event.get("originTime")
        if not place_name and not shock_raw:
            return None

        shock_time = ""
        if shock_raw is not None and shock_raw != "":
            try:
                if isinstance(shock_raw, (int, float)):
                    shock_time = timezone_utils.ms_timestamp_utc_to_display(float(shock_raw))
                else:
                    # 文档：yyyy-MM-ddTHH:mm:ss.SSS+08:00
                    shock_time = timezone_utils.flexible_time_to_display(str(shock_raw))
            except Exception:
                shock_time = str(shock_raw)

        mag = self._safe_float(event.get("magnitude"), 0.0)
        lat = self._safe_float(epicenter.get("latitude"), 0.0)
        lon = self._safe_float(epicenter.get("longitude"), 0.0)
        depth_raw = event.get("depth")
        depth: Optional[float] = None
        if depth_raw is not None and str(depth_raw).strip() != "":
            d = self._safe_float(depth_raw, -1.0)
            if d >= 0:
                depth = d
        event_id = str(identity.get("eventId") or event.get("eventId") or "").strip()
        report_number = int(identity.get("reportNumber") or report.get("reportNumber") or 0)
        update_time = str(
            timestamps.get("updatedAt") or report.get("internalUpdateTime") or ""
        ).strip()
        if not event_id:
            event_id = f"nowquake_{shock_time}_{lat}_{lon}"

        stations_raw = data.get("stations") if isinstance(data.get("stations"), list) else []
        max_int = self._safe_float(details.get("maximumIntensity"), 0.0)
        dedup_key = f"{event_id}|{report_number}|{update_time}"
        if self._last_event_key == dedup_key:
            return None
        self._last_event_key = dedup_key

        stations = [self._normalize_station(s) for s in stations_raw if isinstance(s, dict)]
        info_text = ""
        if details.get("info") is not None:
            info_text = str(details.get("info") or "").strip()
        contour = data.get("intensityContours")
        if not isinstance(contour, dict):
            contour = None

        result: Dict[str, Any] = {
            "type": "report",
            "source_type": "cenc-ir",
            "place_name": place_name or "未知地区",
            "shock_time": shock_time,
            "magnitude": mag,
            "latitude": lat,
            "longitude": lon,
            "organization": NOWQUAKE_CENCINT_ORG,
            "event_id": event_id,
            "max_intensity": max_int if max_int > 0 else None,
            "maxIntensity": max_int if max_int > 0 else None,
            "report_number": report_number,
            "raw_data": envelope,
        }
        if depth is not None:
            result["depth"] = depth
        is_jump = identity.get("isJump")
        if is_jump is None:
            is_jump = report.get("isJump")
        if isinstance(is_jump, bool):
            result["cenc_ir_is_jump"] = is_jump
        if info_text:
            result["cenc_ir_intensity_info_text"] = info_text
        if stations:
            result["cenc_ir_instrument_intensity_json"] = stations
        if isinstance(contour, dict):
            result["cenc_ir_contour_geojson"] = contour

        logger.info(
            "[cenc-ir/nowquake] 解析: eq_id=%s report=%s place=%s M%s stations=%s contour=%s",
            event_id,
            report_number,
            place_name,
            mag,
            len(stations),
            "yes" if "cenc_ir_contour_geojson" in result else "no",
        )
        return result

    def _normalize_station(self, s: Dict[str, Any]) -> Dict[str, Any]:
        """将 Nowquake 台站字段归一为现有烈度图/文案所用键名。"""
        out = dict(s)
        lon = self._safe_float(s.get("longitude"), 0.0)
        lat = self._safe_float(s.get("latitude"), 0.0)
        intensity = self._safe_float(s.get("int"), 0.0)
        pga = self._safe_float(s.get("pga"), 0.0)
        pgv = self._safe_float(s.get("pgv"), 0.0)

        out.setdefault("stlo", lon)
        out.setdefault("stla", lat)
        out.setdefault("longitude", lon)
        out.setdefault("latitude", lat)
        out.setdefault("INT", intensity)
        out.setdefault("estimateInt", intensity)
        out.setdefault("PGA", pga)
        out.setdefault("PGV", pgv)

        loc = s.get("location_name")
        if isinstance(loc, dict):
            out.setdefault("Province", str(loc.get("province") or "").strip())
            out.setdefault("City", str(loc.get("city") or "").strip())
            out.setdefault("County", str(loc.get("county") or "").strip())
            out.setdefault("Town", str(loc.get("town") or "").strip())
            placename = str(loc.get("placename") or "").strip()
            if placename:
                out.setdefault("placeName", placename)
        return out

    def _safe_float(self, value: Any, default: float = 0.0) -> float:
        """安全转换为浮点数。"""
        try:
            if value is None or value == "":
                return default
            return float(value)
        except (TypeError, ValueError):
            return default

    def get_message_type(self, data: Dict[str, Any]) -> str:
        """获取消息类型（烈度速报按 report）。"""
        return data.get("type", "report")

    def get_organization_name(self) -> str:
        """机构显示名。"""
        return NOWQUAKE_CENCINT_ORG
