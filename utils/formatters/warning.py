#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""预警消息字幕句式。"""
from __future__ import annotations

from typing import Any, Dict

from utils.logger import get_logger

logger = get_logger()

def format_warning_message(proc, data: Dict[str, Any]):
    """
    格式化预警消息
    格式：【中国地震预警网预警】第1报，shocktime地点发生X级地震，震源深度X公里
    省级预警格式：【province地震局地震预警】第1报，shocktime地点发生X.X级地震，震源深度X公里
    日本气象厅格式：【日本气象厅 紧急地震速报 infoTypeName】 第1报，shocktime地点发生X.X级地震，震源深度X公里
    日本气象厅最终报格式：【日本气象厅 紧急地震速报 infoTypeName】 最终报，shocktime地点发生X.X级地震，震源深度X公里
    
    注意：
    - cancel / isCancel 为真时，format_message 直接返回 None（由主窗口统一撤回）
    - final字段为true时，显示"最终报"而不是"第x报"
    - 预警地名：百度翻译模式下对非中文数据源翻译；地名修正模式下保持适配器处理结果
    """
    try:
        organization = data.get('organization', '')
        source_type = data.get('source_type', '')  # 获取数据源类型
        province = data.get('province', '')  # 获取省份（用于省级预警）
        info_type = data.get('info_type', '')  # 获取infoTypeName字段（用于日本气象厅，保持日语原文）
        magnitude = proc._safe_float(data.get('magnitude', 0), 0.0)
        # KMA 等：优先使用适配器写入的中文地名
        place_name = (data.get('placename_zh') or '').strip() or data.get('place_name', '')
    except Exception as e:
        logger.error(f"【消息处理器】获取预警消息字段时出错: {e}")
        organization = ''
        source_type = ''
        province = ''
        info_type = ''
        magnitude = proc._safe_float(data.get('magnitude', 0), 0.0)
        place_name = (data.get('placename_zh') or '').strip() or data.get('place_name', '')

    place_name = proc._localize_place_name(
        place_name,
        source_type,
        data.get('latitude'),
        data.get('longitude'),
    )
    
    # 获取updates、shock_time、depth等字段并构建消息
    updates = data.get('updates')
    # 确保updates是整数
    if updates is not None:
        try:
            updates = int(updates)
            if updates <= 0:
                updates = None
        except (ValueError, TypeError):
            updates = None
    # SA（ShakeAlert）预警如果没有updates，按第1报处理
    if updates is None and source_type == 'sa':
        updates = 1
    shock_time = data.get('shock_time', '')  # 获取发震时间
    # JMA 特殊手法（PLUM/Level/IPF单点）深度不可靠时不展示
    jma_omit_depth = bool(data.get("jma_omit_depth"))
    # 上游缺失或不合法时不捏造深度（勿默认 10km）；0 表示极浅，保留
    depth = None
    if not jma_omit_depth and data.get("depth") is not None:
        try:
            depth_v = proc._safe_float(data.get("depth"), -1.0)
            if depth_v >= 0:
                depth = depth_v
        except Exception:
            depth = None
    
    try:
        # 构建消息
        message_parts = []
        
        # 机构名称：统一「机构中文名 + 地震预警/速报」，不带数据源前缀
        if source_type in ('jma', 'wolfx_jma_eew', 'eqsc_jma_eew'):
            warn_area_type = (data.get('warn_area_type') or info_type or '').strip()
            if warn_area_type:
                message_parts.append(f"【日本气象厅 紧急地震速报 {warn_area_type}】")
            else:
                message_parts.append("【日本气象厅 紧急地震速报】")
        elif source_type in ('cea', 'eqsc_cea'):
            message_parts.append("【中国地震预警网预警】")
        elif source_type in ('cea-pr', 'eqsc_cea_pr') and (province or data.get('province')):
            prov = province or data.get('province')
            message_parts.append(f"【{prov}地震局地震预警】")
        elif source_type in ('cea-pr', 'eqsc_cea_pr'):
            message_parts.append("【中国地震预警网-省级预警】")
        elif source_type in ('cwa-eew', 'eqsc_cwa_eew', 'wolfx_cwa_eew'):
            message_parts.append("【台湾中央气象署地震预警】")
        elif source_type in ('pancakes_gq', 'globalquake'):
            message_parts.append("【GlobalQuake地震预警】")
        elif source_type == 'wolfx_sc_eew':
            message_parts.append("【四川省地震局地震预警】")
        elif source_type == 'wolfx_fj_eew':
            message_parts.append("【福建省地震局地震预警】")
        elif source_type == 'wolfx_cenc_eew':
            message_parts.append("【中国地震台网地震预警】")
        elif source_type == 'wolfx_cq_eew':
            message_parts.append("【重庆市地震局地震预警】")
        elif source_type == 'early_est':
            message_parts.append("【Early-est地震预警】")
        elif organization:
            # 对于其他预警，处理机构名称
            # 如果机构名称已经包含"地震预警"或"地震情报"，直接使用，不再添加后缀
            if "地震预警" in organization or "地震情报" in organization:
                message_parts.append(f"【{organization}】")
            elif organization.endswith("地震预警网"):
                message_parts.append(f"【{organization}预警】")
            elif organization.endswith("预警"):
                # 已有「预警」结尾（如美国ShakeAlert预警），不再追加，避免「预警预警」
                message_parts.append(f"【{organization}】")
            else:
                message_parts.append(f"【{organization}预警】")
        else:
            # 如果没有机构名称，根据source_type生成默认名称
            source_name_map = {
                'cea': '中国地震预警网',
                'cea-pr': '省级地震局',
                'cwa-eew': '台湾中央气象署',
                'jma': '日本气象厅',
                'sa': '美国ShakeAlert',
                'kma-eew': '韩国气象厅',
                'wolfx_jma_eew': '日本气象厅',
                'wolfx_sc_eew': '四川省地震局',
                'wolfx_fj_eew': '福建省地震局',
                'wolfx_cenc_eew': '中国地震台网',
                'eqsc_jma_eew': '日本气象厅',
                'eqsc_cea': '中国地震预警网',
            }
            default_org = source_name_map.get(source_type, '地震')
            if default_org.endswith('预警'):
                message_parts.append(f"【{default_org}】")
            else:
                message_parts.append(f"【{default_org}地震预警】")

        # 报数（放在机构名称后面）
        # 只有存在updates字段且大于0时才显示报数
        # 某些数据源（如sa）可能没有updates字段
        # JMA数据的final为true时，显示"最终报"而不是"第x报"
        if updates and updates > 0:
            # JMA / Wolfx-JMA / Wolfx-福建：final 为真时显示「最终报」（与 Wolfx jma_eew、fj_eew 字段 isFinal 一致）
            is_final = data.get('final', False)
            if is_final and source_type in ('jma', 'wolfx_jma_eew', 'wolfx_fj_eew', 'eqsc_jma_eew'):
                message_parts.append("最终报")
            else:
                message_parts.append(f"第{updates}报")
        
        # 发震时间（放在报数后面，如果报数不存在，时间前也需要逗号）
        # 格式要求：【机构】第N报，shocktime，地点发生X级地震，震源深度X公里
        if shock_time:
            # 如果前面有报数，时间前加逗号；如果没有报数，时间前也加逗号（紧跟在机构名称后）
            # 时间后面也需要加逗号
            message_parts.append(f"，{shock_time}，")
        
        # 地点和震级（震级保留一位小数）
        if place_name and magnitude > 0:
            message_parts.append(f"{place_name}发生{magnitude:.1f}级地震")
        elif place_name:
            message_parts.append(f"{place_name}发生地震")
        elif magnitude > 0:
            message_parts.append(f"发生{magnitude:.1f}级地震")
        # 如果既没有地点也没有震级，至少添加一个基本描述
        elif not place_name and magnitude == 0:
            message_parts.append("发生地震")
        
        # 添加深度信息（深度保留整数；0=极浅；JMA 特殊手法省略不可靠深度）
        if depth is not None and depth >= 0:
            depth_int = int(round(depth, 0))
            message_parts.append(f"，震源深度{depth_int}公里")
        proc._append_epi_intensity_after_depth(message_parts, data, source_type)
        proc._append_lg_intensity(message_parts, data)
        if data.get("warning_areas"):
            label = "警报区域"
            message_parts.append(f"，{label}：{data['warning_areas']}")
        proc._append_wolfx_jma_accuracy_line(message_parts, data, source_type)

        result = "".join(message_parts)
        # 如果结果为空或只包含机构名称和标点，返回默认消息
        if not result or result.strip() == "" or (len(message_parts) <= 2 and "【" in result and "】" in result):
            logger.warning(f"预警消息格式化结果为空或不完整，数据: {data}")
            # 尝试构建一个基本的预警消息
            org_name = data.get('organization', '')
            source_type = data.get('source_type', '')
            if org_name:
                result = f"【{org_name}预警】数据更新"
            elif source_type:
                # 根据source_type生成默认机构名称
                source_name_map = {
                    'cea': '中国地震预警网',
                    'cea-pr': '省级地震局',
                    'cwa-eew': '台湾中央气象局',
                    'jma': '日本气象厅',
                    'sa': '美国ShakeAlert',
                    'kma-eew': '韩国气象厅',
                    'wolfx_jma_eew': '緊急地震速報',
                    'wolfx_sc_eew': '四川省地震局',
                    'wolfx_fj_eew': '福建省地震局',
                    'wolfx_cenc_eew': '中国地震台网地震预警',
                }
                default_org = source_name_map.get(source_type, '地震预警')
                result = f"【{default_org}预警】数据更新"
            else:
                result = "【地震预警】数据更新"
        return result
    except Exception as e:
        logger.error(f"格式化预警消息时出错: {e}, 数据: {data}", exc_info=True)
        # 返回一个基本的预警消息，避免完全失败
        try:
            org_name = data.get('organization', '')
            if org_name:
                return f"【{org_name}预警】数据更新"
        except Exception:
            pass
        return "【地震预警】数据更新"

