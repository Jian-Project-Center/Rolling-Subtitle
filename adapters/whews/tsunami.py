#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Whews 海啸相关解析（Mixin）。"""
from __future__ import annotations

import json
import re
import ssl
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from utils import timezone_utils
from utils.logger import get_logger
from adapters.whews.helpers import _get_organization_name, _safe_float

logger = get_logger()

class WhewsTsunamiMixin:
    """海啸 / 海外海啸 / JMA 海啸解析。"""

    @staticmethod
    def _build_tsunami_detail(
        warning_info: Dict[str, Any],
        shock_info: Dict[str, Any],
        forecasts: List[Dict[str, Any]],
        *,
        include_level: bool = False,
    ) -> str:
        """拼接 NMEFC 海啸详细说明（地点 + 浪高 + 预报区）。"""
        parts: List[str] = []
        level = (warning_info.get("level") or "").strip()
        if include_level and level:
            parts.append(level + " ")
        place = (
            (shock_info.get("placeName") or warning_info.get("subtitle") or "").strip()
        )
        if place:
            parts.append(place)
        flist = [x for x in (forecasts or []) if isinstance(x, dict)]
        max_height_str = None
        for f in flist:
            if f.get("maxWaveHeight"):
                max_height_str = f.get("maxWaveHeight")
                break
        if isinstance(max_height_str, str):
            mh = max_height_str.strip()
            if mh and not any(u in mh for u in ("厘米", "cm", "CM", "米", "m", "M")):
                max_height_str = f"{mh}厘米"
        region_bits = []
        for f in flist[:8]:
            # 文档：forecasts[i] 含 province / forecastArea / forecastPoint / ETA / maxWaveHeight / warningLevel
            prov = (
                str(f.get("province") or "").strip()
                or str(f.get("forecastArea") or "").strip()
                or str(f.get("forecastPoint") or "").strip()
                or str(f.get("warningLevel") or "").strip()
            )
            eta = str(f.get("estimatedArrivalTime") or "").strip()
            if not prov:
                continue
            region_bits.append(f"{prov}({eta})" if eta else prov)
        if max_height_str or region_bits:
            if parts:
                parts.append("。")
            if max_height_str:
                parts.append(f"预计浪高约{max_height_str}。")
            if region_bits:
                parts.append("、".join(region_bits))
        return "".join(parts).strip() or (place or level or "海啸信息")

    @staticmethod
    def _fetch_tsunami_remarks(html_url: str) -> str:
        """从 details.htmlUrl 拉取备注正文。"""
        if not html_url or not isinstance(html_url, str):
            return ""
        try:
            req = urllib.request.Request(
                html_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
            )
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                raw = resp.read()
            html = raw.decode("utf-8", errors="replace")
        except Exception as e:
            logger.debug(f"[WHEWS][海啸] 拉取 htmlUrl 失败: {html_url[:60]}..., {e}")
            return ""
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            return ""
        try:
            soup = BeautifulSoup(html, "html.parser")
            full_text = soup.get_text(separator="\n", strip=True)
        except Exception as e:
            logger.debug(f"[WHEWS][海啸] 解析 HTML 失败: {e}")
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

    def _parse_tsunami(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """解析自然资源部海啸预警（/ws/tsunami，嵌套结构，UTC+8）。"""
        if not data or not isinstance(data, dict):
            return None
        warning_info = data.get("warningInfo") or {}
        if not isinstance(warning_info, dict):
            warning_info = {}
        time_info = data.get("timeInfo") or {}
        if not isinstance(time_info, dict):
            time_info = {}
        shock_info = data.get("shockInfo") or {}
        if not isinstance(shock_info, dict):
            shock_info = {}
        details = data.get("details") or {}
        if not isinstance(details, dict):
            details = {}
        forecasts = data.get("forecasts") or []
        water_level_monitoring = data.get("waterLevelMonitoring") or []
        shock_time = shock_info.get("shockTime") or time_info.get("alarmDate") or ""
        if not shock_time:
            return None
        shock_time = timezone_utils.cst_to_display(str(shock_time))
        organization = warning_info.get("orgUnit") or _get_organization_name("tsunami")
        batch = str(details.get("batch") or "").strip()
        title = (warning_info.get("title") or "海啸信息").strip()
        level = (warning_info.get("level") or "").strip()
        # 标头：机构 + 第N报 + 级别（信息/蓝/黄/橙/红/解除），与海外海啸一致
        organization = self._append_report_suffix(organization, batch or None, level)

        place_name = self._build_tsunami_detail(
            warning_info, shock_info, forecasts, include_level=False
        )
        logo_url = (details.get("logoUrl") or "").strip()
        if logo_url and not logo_url.startswith(("http://", "https://")):
            html_url_for_base = (details.get("htmlUrl") or "").strip()
            if html_url_for_base:
                logo_url = urllib.parse.urljoin(html_url_for_base, logo_url)
        if logo_url and "obs.nmefc.cn" in logo_url:
            try:
                parsed_logo = urllib.parse.urlparse(logo_url)
                path_decoded = urllib.parse.unquote(parsed_logo.path, encoding="utf-8")
                path_encoded = urllib.parse.quote(path_decoded, safe="/", encoding="utf-8")
                scheme = "https" if parsed_logo.scheme == "http" else parsed_logo.scheme
                logo_url = urllib.parse.urlunparse(
                    (
                        scheme,
                        parsed_logo.netloc,
                        path_encoded,
                        parsed_logo.params,
                        parsed_logo.query,
                        parsed_logo.fragment,
                    )
                )
            except Exception:
                pass

        maps = details.get("maps") if isinstance(details.get("maps"), dict) else {}
        result: Dict[str, Any] = {
            "type": "report",
            "is_tsunami": True,
            "source_type": "tsunami",
            "place_name": place_name,
            "shock_time": shock_time,
            "organization": organization,
            "magnitude": _safe_float(shock_info.get("magnitude"), 0),
            "depth": _safe_float(shock_info.get("depth"), 0),
            "latitude": _safe_float(shock_info.get("latitude"), 0),
            "longitude": _safe_float(shock_info.get("longitude"), 0),
            "event_id": data.get("id") or data.get("code") or "",
            "tsunami_code": data.get("code", ""),
            "tsunami_warning_level": level,
            "tsunami_level": level,
            "tsunami_warning_title": title,
            "tsunami_warning_subtitle": (warning_info.get("subtitle") or "").strip(),
            "tsunami_place": (
                (shock_info.get("placeName") or warning_info.get("subtitle") or "").strip()
            ),
            "tsunami_update_time": (time_info.get("updateDate") or "").strip(),
            "tsunami_alarm_time": (time_info.get("alarmDate") or "").strip(),
            "tsunami_forecasts": forecasts if isinstance(forecasts, list) else [],
            "tsunami_water_level_monitoring": (
                water_level_monitoring if isinstance(water_level_monitoring, list) else []
            ),
            "tsunami_maps": maps,
            "raw_data": data,
        }
        if logo_url:
            result["logo_url"] = logo_url
        html_url = (details.get("htmlUrl") or "").strip()
        if html_url:
            result["detail_url"] = html_url
            remarks = self._fetch_tsunami_remarks(html_url)
            if remarks:
                result["tsunami_remarks"] = remarks
        return result

    @staticmethod
    def _localize_overseas_tsunami_level(level: str) -> str:
        """将 NTWC/PTWC/INCOIS 英文等级译为中文展示名。"""
        raw = (level or "").strip()
        if not raw:
            return ""
        key = re.sub(r"[\s_\-]+", "", raw).lower()
        mapping = {
            "information": "信息",
            "info": "信息",
            "advisory": "咨询",
            "watch": "注意报",
            "warning": "警报",
            "alert": "警报",  # INCOIS Alert
            "threat": "威胁",
            "cancellation": "解除",
            "cancel": "解除",
            "cancelled": "解除",
            "canceled": "解除",
        }
        return mapping.get(key, raw)

    @staticmethod
    def _normalize_overseas_place(place: str) -> str:
        """清理 CAP/公报式地点前缀（如 in Colombia）。"""
        text = (place or "").strip()
        if not text:
            return ""
        text = re.sub(
            r"^(?:in|near|off(?:\s+the)?|offshore(?:\s+of)?)\s+",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip(" ,.-")
        return text or (place or "").strip()

    @staticmethod
    def _localize_jma_tsunami_kind(kind: str) -> str:
        """将 JMA 海啸警报种类译为中文展示名。"""
        raw = (kind or "").strip()
        if not raw:
            return ""
        mapping = {
            "大津波警報": "大海啸警报",
            "津波警報": "海啸警报",
            "津波注意報": "海啸注意报",
            "津波予報": "海啸预报",
            "津波情報": "海啸情报",
        }
        return mapping.get(raw, raw)

    def _build_jma_tsunami_detail(
        self,
        areas: List[Dict[str, Any]],
        *,
        title: str = "",
        headline: str = "",
        cancel: bool = False,
    ) -> str:
        """按区域拼 JMA 海啸正文：级别 + 浪高 + 区域(到达时刻)。"""
        if cancel:
            lead = "解除"
        else:
            lead = ""
        flist = [a for a in (areas or []) if isinstance(a, dict)]
        kind_rank = {
            "大津波警報": 4,
            "津波警報": 3,
            "津波注意報": 2,
            "津波予報": 1,
        }
        top_kind = ""
        top_rank = -1
        max_height_desc = ""
        max_height_rank = -1
        for a in flist:
            kind = str(a.get("kind") or "").strip()
            rank = kind_rank.get(kind, 0)
            if rank > top_rank:
                top_rank = rank
                top_kind = kind
            mh = str(a.get("maxHeightDesc") or "").strip()
            hv = str(a.get("maxHeight") or "").strip()
            desc = ""
            if mh:
                desc = mh
            elif hv:
                desc = hv if re.search(r"[mｍメートル米]", hv, re.I) else f"{hv}m"
            if desc and rank >= max_height_rank:
                max_height_rank = rank
                max_height_desc = desc
        parts: List[str] = []
        kind_zh = self._localize_jma_tsunami_kind(top_kind)
        if lead:
            parts.append(lead + " ")
        elif kind_zh:
            parts.append(kind_zh + " ")
        if max_height_desc:
            parts.append(f"预计浪高约{max_height_desc}。")
        region_bits: List[str] = []
        for a in flist[:8]:
            name = str(a.get("name") or "").strip()
            if not name:
                continue
            arrival = str(a.get("arrivalTime") or "").strip()
            condition = str(a.get("condition") or "").strip()
            eta = ""
            if arrival:
                try:
                    dt_str = timezone_utils.jst_to_display(arrival)
                    eta = dt_str.split(" ")[1][:5] if " " in dt_str else arrival
                except Exception:
                    eta = arrival[-8:-3] if len(arrival) >= 8 else arrival
            elif condition:
                eta = condition
            region_bits.append(f"{name}({eta})" if eta else name)
        if region_bits:
            parts.append("、".join(region_bits))
        detail = "".join(parts).strip()
        if detail:
            return detail
        fallback = self._clean_ws_text(headline) or self._clean_ws_text(title)
        return fallback or "海啸信息"

    def _parse_overseas_tsunami(
        self, data: Dict[str, Any], source_type: str
    ) -> Optional[Dict[str, Any]]:
        """解析 NTWC / PTWC / INCOIS 海啸（扁平帧，UTC+8）。"""
        if not data or not isinstance(data, dict):
            return None
        shock_time_raw = data.get("shockTime") or data.get("issueTime") or ""
        if not shock_time_raw:
            return None
        # 文档：shockTime / issueTime 均为 UTC+8
        shock_time = timezone_utils.cst_to_display(str(shock_time_raw))
        issue_time_raw = str(data.get("issueTime") or "").strip()
        issue_time = (
            timezone_utils.cst_to_display(issue_time_raw) if issue_time_raw else ""
        )
        level_raw = str(data.get("level") or "").strip()
        level = self._localize_overseas_tsunami_level(level_raw)
        headline = self._clean_ws_text(data.get("headline") or data.get("title"))
        description = self._clean_ws_text(data.get("description"))
        instruction = self._clean_ws_text(data.get("instruction"))
        # 地点单独存，避免 FE/翻译把「地点+标题」整段覆盖
        place = self._normalize_overseas_place(str(data.get("placeName") or ""))
        updates = data.get("updates")
        org = self._append_report_suffix(
            _get_organization_name(source_type), updates, level
        )
        place_name = place or level or "海啸信息"
        event_id = str(data.get("eventId") or data.get("id") or "").strip()
        maps = data.get("maps") if isinstance(data.get("maps"), dict) else {}
        result: Dict[str, Any] = {
            "type": "report",
            "is_tsunami": True,
            "source_type": source_type,
            "place_name": place_name,
            "shock_time": shock_time,
            "organization": org,
            "magnitude": _safe_float(data.get("magnitude"), 0),
            "depth": _safe_float(data.get("depth"), 0),
            "latitude": _safe_float(data.get("latitude"), 0),
            "longitude": _safe_float(data.get("longitude"), 0),
            "event_id": event_id,
            "tsunami_level": level,
            "tsunami_level_raw": level_raw,
            "tsunami_warning_level": level,  # 统一走级别着色
            "tsunami_headline": headline,
            "tsunami_description": description,
            "tsunami_instruction": instruction,
            "tsunami_mag_type": str(data.get("magType") or "").strip(),
            "tsunami_issue_time": issue_time,
            "tsunami_bulletin_type": str(data.get("bulletinType") or "").strip(),
            "tsunami_maps": maps,
            "raw_data": data,
        }
        for url_key, out_key in (
            ("capUrl", "cap_url"),
            ("bulletinUrl", "bulletin_url"),
            ("detailUrl", "detail_url"),
        ):
            url = str(data.get(url_key) or "").strip()
            if url:
                result[out_key] = url
        return result

    def _parse_jma_tsunami(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """解析日本气象厅海啸预警（/ws/jma_tsunami，UTC+9）。"""
        if not data or not isinstance(data, dict):
            return None
        create_time = data.get("createTime") or ""
        if not create_time:
            return None
        # 文档：时间为 UTC+9
        shock_time = timezone_utils.jst_to_display(str(create_time))
        title = str(data.get("title") or "").strip()
        headline = self._clean_ws_text(data.get("headline"))
        info_type = str(data.get("infoTypeName") or "").strip()
        cancel = bool(data.get("cancel")) or info_type == "取消"
        updates = data.get("updates")
        areas_raw = data.get("areas") or []
        areas: List[Dict[str, Any]] = (
            [a for a in areas_raw if isinstance(a, dict)]
            if isinstance(areas_raw, list)
            else []
        )
        kind_rank = {
            "大津波警報": 4,
            "津波警報": 3,
            "津波注意報": 2,
            "津波予報": 1,
        }
        top_kind = ""
        top_rank = -1
        for a in areas:
            kind = str(a.get("kind") or "").strip()
            rank = kind_rank.get(kind, 0)
            if rank > top_rank:
                top_rank = rank
                top_kind = kind
        level_zh = "解除" if cancel else self._localize_jma_tsunami_kind(top_kind)
        org = self._append_report_suffix(
            _get_organization_name("jma_tsunami"), updates, level_zh or info_type
        )
        place_name = self._build_jma_tsunami_detail(
            areas, title=title, headline=headline, cancel=cancel
        )
        return {
            "type": "report",
            "is_tsunami": True,
            "source_type": "jma_tsunami",
            "place_name": place_name,
            "shock_time": shock_time,
            "organization": org,
            "magnitude": 0,
            "depth": 0,
            "latitude": 0,
            "longitude": 0,
            "event_id": str(data.get("id") or "").strip(),
            "tsunami_cancel": cancel,
            "tsunami_headline": headline,
            "tsunami_title": title,
            "tsunami_info_type": info_type,
            "tsunami_level": level_zh,
            "tsunami_warning_level": level_zh,
            "tsunami_areas": areas,
            "raw_data": data,
        }

