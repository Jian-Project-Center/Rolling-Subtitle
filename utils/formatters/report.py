#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""地震速报 / 海啸等 report 类字幕句式。"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from utils import timezone_utils
from utils.logger import get_logger
from utils.jma_shindo import jma_special_eq_organization

logger = get_logger()

def format_report_message(proc, data: Dict[str, Any]):
    """
    格式化速报消息
    格式：【机构名称地震信息】时间，地点发生X.X级地震，震源深度X公里
    特殊处理：
    - CENC根据infoTypeName显示为【中国地震台网中心自动测定】或【中国地震台网中心正式测定】
    """
    organization = data.get('organization', '')
    magnitude = data.get('magnitude', 0)
    # KMA 等：优先使用适配器写入的中文地名
    place_name = (data.get('placename_zh') or '').strip() or data.get('place_name', '')
    shock_time = data.get('shock_time', '')
    # 上游无深度时不捏造（勿默认 10km）；0 表示极浅，保留
    depth = None
    if data.get('depth') is not None:
        try:
            depth_v = proc._safe_float(data.get('depth'), -1.0)
            if depth_v >= 0:
                depth = depth_v
        except Exception:
            depth = None
    info_type = data.get('info_type', '')  # 获取infoTypeName字段（用于CENC）
    source_type = str(data.get('source_type') or '').strip()
    
    place_name = proc._localize_place_name(
        place_name,
        source_type,
        data.get('latitude'),
        data.get('longitude'),
    )
    
    # 格式化时间
    if not shock_time:
        shock_time = timezone_utils.now_display_str()
    
    # 构建消息
    # 格式：【机构名称地震信息】时间，地点发生X.X级地震，震源深度X公里
    # 特殊处理：CENC 等（HKO/USGS 不再根据 infoTypeName、verify 区分标头）
    message_parts = []
    
    # 机构名称：统一中文机构名，不带 Wolfx/EQSC 等数据源前缀
    # CENC：一律「中国地震台网中心自动测定/正式测定」
    if proc._is_cenc_report_source(source_type, organization):
        det = proc._resolve_cenc_determination(data)
        message_parts.append(f"【中国地震台网中心{det}】")
    elif source_type in ("jma_eq", "wolfx_jma_eqlist", "eqsc_jma_report", "p2pquake"):
        message_parts.append("【日本气象厅地震情报】")
    elif source_type in (
        "jma_tsunami",
        "wolfx_jma_tsunami",
        "eqsc_jma_tsunami",
        "p2pquake_tsunami",
    ):
        # 海啸标头可能已含报次/级别，优先用 organization
        if organization and "海啸" in organization:
            message_parts.append(f"【{organization}】")
        else:
            message_parts.append("【日本气象厅海啸预警】")
    elif source_type == "wolfx_jma_special_eq":
        # 标头按 product（VYSE50/51/52/60）映射；定期解说 ≠ 临时警戒
        org_special = (organization or "").strip() or jma_special_eq_organization(
            data.get("wolfx_special_product")
        )
        message_parts.append(f"【{org_special}】")
    elif source_type in ("cwa", "eqsc_cwa"):
        message_parts.append("【台湾中央气象署地震信息】")
    elif source_type in ("hko", "eqsc_hko"):
        message_parts.append("【香港天文台地震信息】")
    elif source_type in ("usgs", "eqsc_usgs"):
        message_parts.append("【美国地质调查局地震信息】")
    elif source_type in ("emsc", "eqsc_emsc"):
        message_parts.append("【欧洲地中海地震中心地震信息】")
    elif organization:
        # 海啸类 / 已含完整语义后缀：直接用机构名，勿再拼「地震信息」
        if (
            data.get("is_tsunami")
            or source_type in (
                "ntwc", "ptwc", "incois", "tsunami",
                "cwa_tsunami", "usgs_tsunami", "gdacs_tsunami",
                "海啸信息",
            )
            or "地震信息" in organization
            or "地震情报" in organization
            or "海啸" in organization
            or "烈度速报" in organization
            or "相关情报" in organization
            or "火山情报" in organization
            or "正式测定" in organization
            or "自动测定" in organization
        ):
            message_parts.append(f"【{organization}】")
        else:
            message_parts.append(f"【{organization}地震信息】")
    else:
        message_parts.append("【地震信息】")
    
    # 时间
    message_parts.append(shock_time)

    # Wolfx 南海海槽/北海道三陆情报：标题 + 官方全文（text/notice/next/附录）
    if source_type == "wolfx_jma_special_eq":
        place = (place_name or "").strip()
        desc = str(data.get("description") or "").strip()
        if place:
            message_parts.append(f"，{place}")
        if desc and desc not in place:
            message_parts.append(f"。{desc}")
        return "".join(message_parts)
    
    # 海啸：NMEFC 备注全文优先；海外/JMA 用地点+震级+标题/摘要
    if data.get('is_tsunami'):
        remarks = (data.get('tsunami_remarks') or '').strip()
        if remarks:
            # 去掉备注开头重复的机构名，避免与【机构】时间，后的正文重复显示
            org = data.get('organization', '')
            base_org = "自然资源部海啸预警中心"
            while True:
                stripped = False
                if org and remarks.startswith(org):
                    remarks = remarks[len(org):].strip()
                    stripped = True
                if base_org and remarks.startswith(base_org):
                    remarks = remarks[len(base_org):].strip()
                    stripped = True
                if not stripped:
                    break
            # 去掉开头重复的「海啸信息」（标题已有「海啸信息通报」）
            while remarks == "海啸信息" or remarks.startswith("海啸信息 ") or remarks.startswith("海啸信息　"):
                if remarks == "海啸信息":
                    remarks = ""
                    break
                for prefix in ("海啸信息 ", "海啸信息　"):
                    if remarks.startswith(prefix):
                        remarks = remarks[len(prefix):].strip()
                        break
            # 正文中「签发： 海啸信息 据…」里的重复「海啸信息」去掉一处
            if "签发： 海啸信息 " in remarks:
                remarks = remarks.replace("签发： 海啸信息 ", " ", 1)
            # 海啸预警去掉「签发」二字（含「签发：」「签发： 」等）
            remarks = remarks.replace("签发： ", " ").replace("签发：", "")
            # 避免时间接时间：正文已有 shock_time，去掉「编号：」前整段「时间：…」
            if remarks.startswith("时间：") and "编号：" in remarks:
                remarks = remarks[remarks.find("编号："):].strip()
            # 删除「地图如下」类句子（整句去掉，不保留）
            for phrase in (
                "地震位置图如下: ", "地震位置图如下：", "地震位置图如下: ", "地震位置图如下： ",
                "地图如下所示：", "地图如下所示: ", "地震位置图如下:", "地图如下所示： ",
            ):
                remarks = remarks.replace(phrase, "").strip()
            # 去掉结尾可能残留的「如下」类短句
            for suffix in ("地震位置图如下:", "地震位置图如下：", "地图如下所示：", "地图如下所示:"):
                s = suffix.strip()
                if remarks.endswith(s):
                    remarks = remarks[:-len(s)].strip()
                elif remarks.endswith(s + " "):
                    remarks = remarks[: -(len(s) + 1)].strip()
            # 去掉后置水位监测表格与说明，保留前面的通报正文
            for marker in (
                "水位监测信息如下：",
                "水位监测信息如下:",
                "水位监测信息如下",
                "潮位监测信息如下：",
                "潮位监测信息如下:",
                "潮位监测信息如下",
            ):
                idx = remarks.find(marker)
                if idx >= 0:
                    remarks = remarks[:idx].strip()
                    break
            if remarks:
                message_parts.append(f"，{remarks}")
        if not remarks:
            st = str(source_type or "").strip().lower()
            area = str(data.get("tsunami_area") or "").strip()
            # JMA / P2P：WHEWS 的 place_name 已是「级别+浪高+区域」；
            # Jian 扁平帧则 place=震源地名 + tsunami_area=预报区摘要
            if st in (
                "jma_tsunami",
                "p2pquake_tsunami",
                "eqsc_jma_tsunami",
                "wolfx_jma_tsunami",
            ):
                if place_name and magnitude > 0 and area:
                    message_parts.append(f"，{place_name}发生{magnitude:.1f}级地震")
                    if depth and depth > 0:
                        message_parts.append(
                            f"，震源深度{int(round(depth, 0))}公里"
                        )
                    message_parts.append(f"。{area}")
                elif place_name:
                    message_parts.append(f"，{place_name}")
                    if area and area not in place_name:
                        message_parts.append(f"。{area}")
                elif area:
                    message_parts.append(f"，{area}")
                extra = proc._tsunami_overseas_extra_text(data)
                if extra and extra not in (place_name or "") and extra not in area:
                    message_parts.append(f"。{extra}")
            # NMEFC：震中 + 震级/深度 + 浪高/预报区（勿把整段预报当地名套「发生地震」）
            elif st in ("tsunami", "海啸信息"):
                epi = (
                    str(data.get("tsunami_warning_subtitle") or "").strip()
                    or str(data.get("tsunami_place") or "").strip()
                )
                detail = (place_name or "").strip()
                if epi and magnitude > 0:
                    message_parts.append(f"，{epi}发生{magnitude:.1f}级地震")
                    if depth and depth > 0:
                        message_parts.append(
                            f"，震源深度{int(round(depth, 0))}公里"
                        )
                    rest = detail
                    if rest.startswith(epi):
                        rest = rest[len(epi) :].lstrip("。 ").strip()
                    if rest:
                        message_parts.append(f"。{rest}")
                elif detail:
                    message_parts.append(f"，{detail}")
                    if magnitude > 0:
                        message_parts.append(f"发生{magnitude:.1f}级地震")
                        if depth and depth > 0:
                            message_parts.append(
                                f"，震源深度{int(round(depth, 0))}公里"
                            )
                elif magnitude > 0:
                    message_parts.append(f"，发生{magnitude:.1f}级地震")
            elif magnitude <= 0 and place_name:
                message_parts.append(f"，{place_name}")
                if area and area not in place_name:
                    message_parts.append(f"。{area}")
                extra = proc._tsunami_overseas_extra_text(data)
                if extra and extra not in (place_name or ""):
                    message_parts.append(f"。{extra}")
            else:
                # NTWC / PTWC / INCOIS / USGS / CWA：地点 + 震级/深度 + 摘要（勿展示 WMO 产品码）
                if place_name and magnitude > 0:
                    message_parts.append(f"，{place_name}发生{magnitude:.1f}级地震")
                    if depth and depth > 0:
                        message_parts.append(
                            f"，震源深度{int(round(depth, 0))}公里"
                        )
                elif place_name:
                    message_parts.append(f"，{place_name}")
                if area and area not in (place_name or ""):
                    message_parts.append(f"。{area}")
                extra = proc._tsunami_overseas_extra_text(data)
                if extra and extra not in (place_name or "") and extra not in area:
                    message_parts.append(f"。{extra}")
        return "".join(message_parts)

    # PTWC（太平洋海啸预警中心）海啸/信息：按字段顺序展示（与 CAP 类字段一致）
    if data.get('source_type') == 'ptwc':
        headline = (data.get('headline') or '').strip()
        event = (data.get('event') or '').strip()
        severity = (data.get('severity') or '').strip()
        description = (data.get('description') or '').strip()
        certainty = (data.get('certainty') or '').strip()
        urgency = (data.get('urgency') or '').strip()
        onset = (data.get('onset') or '').strip()
        expires = (data.get('expires') or '').strip()
        web = (data.get('web') or '').strip()
        sender_name = (data.get('senderName') or '').strip()
        mag_type = (data.get('magnitudeType') or '').strip()

        if headline:
            message_parts.append(f"，{headline}")
        if event and event != headline:
            message_parts.append(f"，{event}")

        if place_name and magnitude > 0:
            message_parts.append(f" - {place_name} M{magnitude:.1f}")
        elif place_name:
            message_parts.append(f" - {place_name}")
        elif magnitude > 0:
            message_parts.append(f" - M{magnitude:.1f}")

        depth_int = int(round(depth, 0)) if depth is not None and depth >= 0 else None
        if depth_int is not None:
            message_parts.append(f" 深度{depth_int}公里")

        if severity:
            message_parts.append(f" ({severity})")
        if mag_type:
            message_parts.append(f" 震级类型 {mag_type}")

        meta_bits = []
        if certainty:
            meta_bits.append(f"确定性 {certainty}")
        if urgency:
            meta_bits.append(f"紧急度 {urgency}")
        if onset:
            meta_bits.append(f"生效 {onset}")
        if expires:
            meta_bits.append(f"失效 {expires}")
        if sender_name:
            meta_bits.append(f"发送方 {sender_name}")
        if meta_bits:
            message_parts.append("，" + "，".join(meta_bits))

        if description:
            desc = re.sub(r'\s+', ' ', description).strip()
            message_parts.append(f"。{desc}")

        if web:
            message_parts.append(f" {web}")

        return "".join(message_parts)

    # 地点和震级
    if place_name and magnitude > 0:
        message_parts.append(f"，{place_name}发生{magnitude:.1f}级地震")
    elif place_name:
        message_parts.append(f"，{place_name}发生地震")
    elif magnitude > 0:
        message_parts.append(f"，发生{magnitude:.1f}级地震")
    
    # 震源深度：仅上游有有效深度时展示（含 0=极浅）
    if depth is not None and depth >= 0:
        depth_int = int(round(depth, 0))
        message_parts.append(f"，震源深度{depth_int}公里")
    st_rep = data.get("source_type") or ""
    proc._append_epi_intensity_after_depth(message_parts, data, st_rep)
    proc._append_lg_intensity(message_parts, data)
    proc._append_jma_intensity_areas_detail(message_parts, data, st_rep)
    # Wolfx jma_eqlist：官方 ForecastComment/Text（含海啸展望等）
    if (st_rep or "").strip().lower() == "wolfx_jma_eqlist":
        info = str(data.get("tsunami_info") or "").strip()
        if not info:
            raw = data.get("raw_data") if isinstance(data.get("raw_data"), dict) else {}
            info = str(raw.get("info") or "").strip()
        if info:
            message_parts.append(f"。{info}")

    return "".join(message_parts)

