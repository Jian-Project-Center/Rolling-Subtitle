#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配置读写：load / save / 默认值 / 写盘合并。"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from utils.logger import get_logger

from config.app_meta import *  # noqa: F403
from config.constants import *  # noqa: F403
from config.providers import *  # noqa: F403
from config.schema import (
    GUIConfig,
    MessageConfig,
    AlertConfig,
    WebSocketConfig,
    TranslationConfig,
    LogConfig,
)

logger = get_logger()

def _get_full_config_dict(cfg) -> Dict[str, Any]:
    """根据当前内存中的各 config 对象生成完整配置 dict（与 save 结构一致）"""
    try:
        from utils.whews_cea_builtin import apply_builtin_whews_cea_credentials

        apply_builtin_whews_cea_credentials(cfg.ws_config)
    except Exception:
        pass
    return {
        'config_version': APP_VERSION,
        'GUI_CONFIG': {
            'font_size': cfg.gui_config.font_size,
            'font_family': cfg.gui_config.font_family,
            'font_bold': cfg.gui_config.font_bold,
            'font_italic': cfg.gui_config.font_italic,
            'text_speed': cfg.gui_config.text_speed,
            'bg_color': cfg.gui_config.bg_color,
            'info_color': cfg.gui_config.info_color,
            'opacity': cfg.gui_config.opacity,
            'window_width': cfg.gui_config.window_width,
            'window_height': cfg.gui_config.window_height,
            'window_x': getattr(cfg.gui_config, 'window_x', -1),
            'window_y': getattr(cfg.gui_config, 'window_y', -1),
            'resizable': cfg.gui_config.resizable,
            'vsync_enabled': cfg.gui_config.vsync_enabled,
            'target_fps': cfg.gui_config.target_fps,
            'timezone': cfg.gui_config.timezone,
            'last_seen_changelog_version': cfg.gui_config.last_seen_changelog_version,
            'use_gpu_rendering': cfg.gui_config.use_gpu_rendering,
            'render_backend': cfg.gui_config.render_backend,
            'always_on_top': cfg.gui_config.always_on_top,
            'borderless': getattr(cfg.gui_config, 'borderless', False),
            'background_image_path': getattr(cfg.gui_config, 'background_image_path', "") or "",
            'background_blur_radius': int(getattr(cfg.gui_config, 'background_blur_radius', 12) or 0),
            'background_overlay_opacity': float(
                getattr(cfg.gui_config, 'background_overlay_opacity', 0.35) or 0.0
            ),
            'watermark_text': cfg.gui_config.watermark_text,
            'watermark_angle': cfg.gui_config.watermark_angle,
            'watermark_font_family': getattr(cfg.gui_config, 'watermark_font_family', ""),
            'watermark_font_size': getattr(cfg.gui_config, 'watermark_font_size', 0),
            'watermark_position': getattr(cfg.gui_config, 'watermark_position', "diagonal"),
            'auto_update_check_on_startup': getattr(cfg.gui_config, 'auto_update_check_on_startup', True),
            'auto_update_upgrade_only': getattr(cfg.gui_config, 'auto_update_upgrade_only', True),
            'auto_update_manifest_url': getattr(cfg.gui_config, 'auto_update_manifest_url', "") or AUTO_UPDATE_MANIFEST_URL_DEFAULT,
            'auto_update_timeout_seconds': getattr(cfg.gui_config, 'auto_update_timeout_seconds', 15),
            'auto_update_package_kind': getattr(cfg.gui_config, 'auto_update_package_kind', "installer"),
            'last_dismissed_update_offer_version': getattr(
                cfg.gui_config, 'last_dismissed_update_offer_version', ""
            ),
            'minimize_to_tray': getattr(cfg.gui_config, 'minimize_to_tray', False),
            'toast_notifications_enabled': getattr(
                cfg.gui_config, 'toast_notifications_enabled', False
            ),
            'performance_mode': getattr(cfg.gui_config, 'performance_mode', 'high'),
            'image_cache_max': getattr(cfg.gui_config, 'image_cache_max', 16),
            'text_texture_cache_max': getattr(cfg.gui_config, 'text_texture_cache_max', 10),
            'opengl_msaa_samples': getattr(cfg.gui_config, 'opengl_msaa_samples', 0),
            'auto_save_settings': getattr(cfg.gui_config, 'auto_save_settings', False),
        },
        'MESSAGE_CONFIG': {
            'max_message_length': cfg.message_config.max_message_length,
            'display_duration': cfg.message_config.display_duration,
            'max_warning_inactivity_time': cfg.message_config.max_warning_inactivity_time,
            'warning_shock_validity_seconds': cfg.message_config.warning_shock_validity_seconds,
            'warning_shock_validity_seconds_nied': getattr(
                cfg.message_config,
                'warning_shock_validity_seconds_nied',
                cfg.message_config.warning_shock_validity_seconds,
            ),
            'warning_shock_validity_seconds_early_est': getattr(
                cfg.message_config,
                'warning_shock_validity_seconds_early_est',
                max(
                    cfg.message_config.warning_shock_validity_seconds,
                    getattr(
                        cfg.message_config,
                        'warning_shock_validity_seconds_nied',
                        cfg.message_config.warning_shock_validity_seconds,
                    ),
                ),
            ),
            'warning_min_display_seconds': cfg.message_config.warning_min_display_seconds,
            'disable_warning_expiry_for_test': getattr(
                cfg.message_config, "disable_warning_expiry_for_test", False
            ),
            'max_report_inactivity_time': cfg.message_config.max_report_inactivity_time,
            'max_other_inactivity_time': cfg.message_config.max_other_inactivity_time,
            'message_queue_maxsize': getattr(cfg.message_config, 'message_queue_maxsize', 100),
            'message_buffer_max_size': getattr(cfg.message_config, 'message_buffer_max_size', 40),
            'no_activity_message': cfg.message_config.no_activity_message,
            'custom_text': cfg.message_config.custom_text,
            'use_custom_text': cfg.message_config.use_custom_text,
            'ali_all_parse_nied': getattr(cfg.message_config, 'ali_all_parse_nied', True),
            'ali_all_parse_early_est': getattr(cfg.message_config, 'ali_all_parse_early_est', True),
            'ali_all_parse_jma_volcano': getattr(cfg.message_config, 'ali_all_parse_jma_volcano', True),
            'ali_all_parse_bmkg': getattr(cfg.message_config, 'ali_all_parse_bmkg', True),
            'ali_all_parse_cq_eew': getattr(cfg.message_config, 'ali_all_parse_cq_eew', True),
            'eqsc_parse_jma_eew': getattr(cfg.message_config, 'eqsc_parse_jma_eew', True),
            'eqsc_parse_cea': getattr(cfg.message_config, 'eqsc_parse_cea', True),
            'eqsc_parse_cea_pr': getattr(cfg.message_config, 'eqsc_parse_cea_pr', True),
            'eqsc_parse_cwa_eew': getattr(cfg.message_config, 'eqsc_parse_cwa_eew', True),
            'eqsc_parse_jma_report': getattr(cfg.message_config, 'eqsc_parse_jma_report', True),
            'eqsc_parse_jma_tsunami': getattr(cfg.message_config, 'eqsc_parse_jma_tsunami', True),
            'eqsc_parse_cenc': getattr(cfg.message_config, 'eqsc_parse_cenc', True),
            'eqsc_parse_cenc_ir': getattr(cfg.message_config, 'eqsc_parse_cenc_ir', True),
            'eqsc_parse_cwa': getattr(cfg.message_config, 'eqsc_parse_cwa', True),
            'eqsc_parse_hko': getattr(cfg.message_config, 'eqsc_parse_hko', True),
            'eqsc_parse_usgs': getattr(cfg.message_config, 'eqsc_parse_usgs', True),
            'eqsc_parse_emsc': getattr(cfg.message_config, 'eqsc_parse_emsc', True),
            'eqsc_parse_typhoon': getattr(cfg.message_config, 'eqsc_parse_typhoon', True),
            'eqsc_parse_volcano': getattr(cfg.message_config, 'eqsc_parse_volcano', False),
            # 默认 False，与 MessageConfig / 主源 JMA 情报互斥约定一致
            'p2pquake_parse_551': getattr(cfg.message_config, 'p2pquake_parse_551', False),
            'p2pquake_parse_552': getattr(cfg.message_config, 'p2pquake_parse_552', True),
            'pancakes_parse_gq': getattr(cfg.message_config, 'pancakes_parse_gq', True),
            'pancakes_gq_min_magnitude': float(
                getattr(cfg.message_config, 'pancakes_gq_min_magnitude', 4.5) or 0.0
            ),
            'warning_color': cfg.message_config.warning_color,
            'report_color': cfg.message_config.report_color,
            'custom_text_color': cfg.message_config.custom_text_color,
            'default_color': cfg.message_config.default_color,
            'weather_warning_color': cfg.message_config.weather_warning_color,
            'show_one_alert_per_received': cfg.message_config.show_one_alert_per_received,
            'force_single_line': getattr(cfg.message_config, 'force_single_line', True),
            'custom_text_return_after_warning': getattr(cfg.message_config, 'custom_text_return_after_warning', False),
            'custom_text_return_seconds': getattr(cfg.message_config, 'custom_text_return_seconds', 300),
            'enable_china_intensity': getattr(cfg.message_config, 'enable_china_intensity', False),
            'enable_felt_alert_flow': getattr(cfg.message_config, 'enable_felt_alert_flow', False),
            'enable_strong_felt_alert_flow': getattr(cfg.message_config, 'enable_strong_felt_alert_flow', True),
            'felt_alert_stage1_ms': getattr(cfg.message_config, 'felt_alert_stage1_ms', 1500),
            'felt_alert_stage2_ms': getattr(cfg.message_config, 'felt_alert_stage2_ms', 2500),
            'strong_felt_stage1_ms': getattr(cfg.message_config, 'strong_felt_stage1_ms', 1500),
            'strong_felt_stage2_ms': getattr(cfg.message_config, 'strong_felt_stage2_ms', 2500),
            'alert_flash_interval_ms': getattr(cfg.message_config, 'alert_flash_interval_ms', 400),
            # Whews 子源解析开关
            'whews_parse_jma_eew': getattr(cfg.message_config, 'whews_parse_jma_eew', True),
            'whews_parse_jma': getattr(cfg.message_config, 'whews_parse_jma', True),
            'whews_parse_cwa_eew': getattr(cfg.message_config, 'whews_parse_cwa_eew', True),
            'whews_parse_sa_eew': getattr(cfg.message_config, 'whews_parse_sa_eew', True),
            'whews_parse_cea': getattr(cfg.message_config, 'whews_parse_cea', True),
            'whews_parse_cea_pr': getattr(cfg.message_config, 'whews_parse_cea_pr', True),
            'whews_parse_cenc': getattr(cfg.message_config, 'whews_parse_cenc', True),
            'whews_parse_cwa': getattr(cfg.message_config, 'whews_parse_cwa', True),
            'whews_parse_hko': getattr(cfg.message_config, 'whews_parse_hko', True),
            'whews_parse_usgs': getattr(cfg.message_config, 'whews_parse_usgs', True),
            'whews_parse_emsc': getattr(cfg.message_config, 'whews_parse_emsc', True),
            'whews_parse_bcsf': getattr(cfg.message_config, 'whews_parse_bcsf', True),
            'whews_parse_gfz': getattr(cfg.message_config, 'whews_parse_gfz', True),
            'whews_parse_usp': getattr(cfg.message_config, 'whews_parse_usp', True),
            'whews_parse_kma': getattr(cfg.message_config, 'whews_parse_kma', True),
            'whews_parse_bmkg': getattr(cfg.message_config, 'whews_parse_bmkg', True),
            'whews_parse_geonet': getattr(cfg.message_config, 'whews_parse_geonet', True),
            'whews_parse_tmd': getattr(cfg.message_config, 'whews_parse_tmd', True),
            'whews_parse_ingv': getattr(cfg.message_config, 'whews_parse_ingv', True),
            'whews_parse_mmd': getattr(cfg.message_config, 'whews_parse_mmd', True),
            'whews_parse_kma_eew': getattr(cfg.message_config, 'whews_parse_kma_eew', True),
            'whews_parse_beijing': getattr(cfg.message_config, 'whews_parse_beijing', True),
            'whews_parse_yunnan': getattr(cfg.message_config, 'whews_parse_yunnan', True),
            'whews_parse_ningxia': getattr(cfg.message_config, 'whews_parse_ningxia', True),
            'whews_parse_fujian': getattr(cfg.message_config, 'whews_parse_fujian', True),
            'whews_parse_jma_volcano': getattr(cfg.message_config, 'whews_parse_jma_volcano', True),
            'whews_parse_tsunami': getattr(cfg.message_config, 'whews_parse_tsunami', True),
            # 默认 False，与 MessageConfig / 气象互斥约定一致
            'whews_parse_weatheralarm': getattr(cfg.message_config, 'whews_parse_weatheralarm', False),
            'whews_parse_phivolcs': getattr(cfg.message_config, 'whews_parse_phivolcs', True),
            'whews_parse_ga': getattr(cfg.message_config, 'whews_parse_ga', True),
            'whews_parse_ntwc': getattr(cfg.message_config, 'whews_parse_ntwc', True),
            'whews_parse_ptwc': getattr(cfg.message_config, 'whews_parse_ptwc', True),
            'whews_parse_incois': getattr(cfg.message_config, 'whews_parse_incois', True),
            'whews_parse_jma_tsunami': getattr(cfg.message_config, 'whews_parse_jma_tsunami', True),
            'whews_parse_cwa_tsunami': getattr(cfg.message_config, 'whews_parse_cwa_tsunami', True),
            'whews_parse_early_est': getattr(cfg.message_config, 'whews_parse_early_est', True),
            'whews_parse_cmt_usgs': getattr(cfg.message_config, 'whews_parse_cmt_usgs', True),
            'whews_parse_cmt_emsc': getattr(cfg.message_config, 'whews_parse_cmt_emsc', True),
            'whews_parse_cmt_cenc': getattr(cfg.message_config, 'whews_parse_cmt_cenc', True),
            'whews_parse_cmt_ingv': getattr(cfg.message_config, 'whews_parse_cmt_ingv', True),
            'whews_parse_gsras': getattr(cfg.message_config, 'whews_parse_gsras', True),
            'whews_parse_ipma': getattr(cfg.message_config, 'whews_parse_ipma', True),
            'whews_parse_afad': getattr(cfg.message_config, 'whews_parse_afad', True),
            'whews_parse_noa': getattr(cfg.message_config, 'whews_parse_noa', True),
            'whews_parse_nepal': getattr(cfg.message_config, 'whews_parse_nepal', True),
            'whews_parse_cenc_int': getattr(cfg.message_config, 'whews_parse_cenc_int', True),
            'whews_parse_cmt_gfz': getattr(cfg.message_config, 'whews_parse_cmt_gfz', True),
            'whews_parse_funvisis': getattr(cfg.message_config, 'whews_parse_funvisis', True),
            'whews_parse_cheji': getattr(cfg.message_config, 'whews_parse_cheji', True),
            'whews_parse_nea': getattr(cfg.message_config, 'whews_parse_nea', True),
            **{
                flag: getattr(cfg.message_config, flag, True)
                for flag in JIAN_SHORT_TO_PARSE_FLAG.values()
            },
            **{
                flag: getattr(cfg.message_config, flag, True)
                for flag in CAPQHT_SHORT_TO_PARSE_FLAG.values()
            },
            'min_report_magnitude': 0.0,  # 已下线
            'geo_filter_enabled': False,  # 已下线
            'geo_filter_latitude': getattr(cfg.message_config, 'geo_filter_latitude', 39.9042),
            'geo_filter_longitude': getattr(cfg.message_config, 'geo_filter_longitude', 116.4074),
            'geo_filter_radius_km': getattr(cfg.message_config, 'geo_filter_radius_km', 1000.0),
            'weather_region_filter_enabled': getattr(
                cfg.message_config, 'weather_region_filter_enabled', False
            ),
            'weather_region_filter': getattr(cfg.message_config, 'weather_region_filter', '') or '',
            'weather_level_filter': getattr(cfg.message_config, 'weather_level_filter', 'none') or 'none',
        },
        'ALERT_CONFIG': {
            'enabled': cfg.alert_config.enabled,
            'min_magnitude': cfg.alert_config.min_magnitude,
            'flash_interval_ms': cfg.alert_config.flash_interval_ms,
            'flash_scope': cfg.alert_config.flash_scope,
            'flash_target_screen': cfg.alert_config.flash_target_screen,
            'flash_color': cfg.alert_config.flash_color,
            'flash_max_alpha': cfg.alert_config.flash_max_alpha,
            'nhk_news_bell_enabled': getattr(cfg.alert_config, 'nhk_news_bell_enabled', False),
            'nhk_news_bell_path': getattr(cfg.alert_config, 'nhk_news_bell_path', ''),
            'nhk_news_bell_repeat': getattr(cfg.alert_config, 'nhk_news_bell_repeat', 1),
            'jma_eew_alert_sound_enabled': getattr(cfg.alert_config, 'jma_eew_alert_sound_enabled', True),
            'jma_eew_alert_sound_path': getattr(cfg.alert_config, 'jma_eew_alert_sound_path', ''),
            'jma_eew_alert_sound_repeat': getattr(cfg.alert_config, 'jma_eew_alert_sound_repeat', 2),
            'alert_feedback_mode': 'tts',
            'felt_tts_enabled': getattr(cfg.alert_config, 'felt_tts_enabled', False),
            'critical_tts_enabled': getattr(cfg.alert_config, 'critical_tts_enabled', False),
            'felt_tts_repeat': getattr(cfg.alert_config, 'felt_tts_repeat', 1),
            'critical_tts_repeat': getattr(cfg.alert_config, 'critical_tts_repeat', 1),
            'report_tts_enabled': getattr(cfg.alert_config, 'report_tts_enabled', True),
            'report_tts_repeat': getattr(cfg.alert_config, 'report_tts_repeat', 1),
            'weather_tts_enabled': getattr(cfg.alert_config, 'weather_tts_enabled', True),
            'weather_tts_repeat': getattr(cfg.alert_config, 'weather_tts_repeat', 1),
            'tsunami_tts_enabled': getattr(cfg.alert_config, 'tsunami_tts_enabled', True),
            'tsunami_tts_repeat': getattr(cfg.alert_config, 'tsunami_tts_repeat', 1),
            'tts_playback_mode': getattr(cfg.alert_config, 'tts_playback_mode', 'supplement'),
            'tts_rate': getattr(cfg.alert_config, 'tts_rate', 150),
            'tts_voice': getattr(cfg.alert_config, 'tts_voice', ''),
            'tts_include_safety_hint': getattr(cfg.alert_config, 'tts_include_safety_hint', True),
            'tts_repeat_policy': getattr(cfg.alert_config, 'tts_repeat_policy', 'smart'),
            'tts_cooldown_seconds': getattr(cfg.alert_config, 'tts_cooldown_seconds', 60),
            'warning_feedback_policy': getattr(
                cfg.alert_config, 'warning_feedback_policy', 'first_received'
            ),
        },
        'WS_CONFIG': {
            'reconnect_interval': cfg.ws_config.reconnect_interval,
            'max_reconnect_attempts': cfg.ws_config.max_reconnect_attempts,
            'ping_interval': cfg.ws_config.ping_interval,
            'ping_timeout': cfg.ws_config.ping_timeout,
            'close_timeout': cfg.ws_config.close_timeout,
            'connection_timeout': cfg.ws_config.connection_timeout,
            'startup_stagger_seconds': cfg.ws_config.startup_stagger_seconds,
            'whews_token': getattr(cfg.ws_config, 'whews_token', '') or '',
            'whews_cea_app_id': getattr(cfg.ws_config, 'whews_cea_app_id', '') or '',
            'whews_cea_app_secret': getattr(cfg.ws_config, 'whews_cea_app_secret', '') or '',
            'eqsc_login_token': getattr(cfg.ws_config, 'eqsc_login_token', '') or '',
            'eqsc_refresh_token': getattr(cfg.ws_config, 'eqsc_refresh_token', '') or '',
            'eqsc_refresh_expire_at': float(
                getattr(cfg.ws_config, 'eqsc_refresh_expire_at', 0) or 0
            ),
            'jian_login_token': getattr(cfg.ws_config, 'jian_login_token', '') or '',
            'jian_refresh_token': getattr(cfg.ws_config, 'jian_refresh_token', '') or '',
            'jian_refresh_expire_at': float(
                getattr(cfg.ws_config, 'jian_refresh_expire_at', 0) or 0
            ),
            'whews_host': WHEWS_HOST_PRIMARY,
            'whews_endpoint_mode': normalize_whews_endpoint_mode(
                getattr(cfg.ws_config, 'whews_endpoint_mode', WHEWS_ENDPOINT_MODE_AUTO)
            ),
            'jian_endpoint_mode': normalize_jian_endpoint_mode(
                getattr(cfg.ws_config, 'jian_endpoint_mode', JIAN_ENDPOINT_MODE_AUTO)
            ),
        },
        'TRANSLATION_CONFIG': {
            'use_place_name_fix': cfg.translation_config.use_place_name_fix,
            'enabled': cfg.translation_config.enabled,
            'baidu_app_id': getattr(cfg.translation_config, 'baidu_app_id', ''),
            'baidu_secret': getattr(cfg.translation_config, 'baidu_secret', ''),
        },
        'LOG_CONFIG': {
            'output_to_file': cfg.log_config.output_to_file,
            'clear_log_on_startup': cfg.log_config.clear_log_on_startup,
            'split_by_date': cfg.log_config.split_by_date,
            'max_log_size': cfg.log_config.max_log_size,
        },
        'DATA_PROVIDER': normalize_data_provider(getattr(cfg, 'data_provider', DATA_PROVIDER_JIAN)),
        'WHEWS_HOST_SCHEMA': int(
            getattr(cfg, "whews_host_schema", WHEWS_HOST_SCHEMA) or WHEWS_HOST_SCHEMA
        ),
        'ENABLED_SOURCES': cfg._get_persisted_enabled_sources(),
        'CUSTOM_DATA_SOURCE_URL': cfg.custom_data_source_url,
        'CUSTOM_DATA_SOURCE_INSECURE_SSL': bool(
            getattr(cfg, 'custom_data_source_insecure_ssl', False)
        ),
        'HTTP_POLL_INTERVALS': dict(cfg.http_poll_intervals),
    }


def _merge_config_file(cfg, existing: Dict[str, Any], full: Dict[str, Any]) -> Dict[str, Any]:
    """仅对 existing 做缺项补全：只补 full 中有而 existing 中没有的键，不删除 existing 中任何键。"""
    import copy
    merged = copy.deepcopy(existing)
    for key, full_value in full.items():
        if key not in merged:
            merged[key] = copy.deepcopy(full_value)
        elif isinstance(full_value, dict) and isinstance(merged.get(key), dict):
            # 嵌套 dict：只补全缺失的子键
            for subkey, subval in full_value.items():
                if subkey not in merged[key]:
                    merged[key][subkey] = copy.deepcopy(subval)
    return merged


def _has_missing_keys(cfg, existing: Dict[str, Any], full: Dict[str, Any]) -> bool:
    """检查 existing 是否缺少 full 中的键（用于决定是否写回补全后的配置）。"""
    for key in full:
        if key not in existing:
            return True
        if isinstance(full[key], dict) and isinstance(existing.get(key), dict):
            for subkey in full[key]:
                if subkey not in existing[key]:
                    return True
    return False


def _write_config_dict(cfg, config_data: Dict[str, Any]) -> bool:
    """将配置 dict 原子写入配置文件（敏感字段 DPAPI 加密后落盘）。"""
    if not cfg.config_file:
        return False
    import shutil
    try:
        from utils.secret_store import protect_secrets_in_config_dict

        config_data = protect_secrets_in_config_dict(config_data)
    except Exception as e:
        logger.warning(f"敏感配置加密失败，将按明文写入: {e}")
    temp_file = cfg.config_file.with_suffix('.tmp')
    try:
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, ensure_ascii=False, indent=2)
        shutil.move(str(temp_file), str(cfg.config_file))
        return True
    except Exception as e:
        if temp_file.exists():
            try:
                temp_file.unlink()
            except OSError:
                pass
        logger.warning(f"写回配置文件失败: {e}")
        return False


def load_config(cfg) -> bool:
    """加载配置文件"""
    try:
        if cfg.config_file is None or not cfg.config_file.exists():
            logger.warning(f"配置文件不存在，使用默认配置")
            cfg._apply_default_config()
            cfg._maybe_auto_match_performance_mode(had_saved_performance_mode=False)
            return True
        
        # 使用try-except包裹文件读取，避免阻塞
        try:
            with open(cfg.config_file, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
        except (OSError, PermissionError, json.JSONDecodeError) as e:
            logger.warning(f"读取配置文件失败: {e}，使用默认配置")
            cfg._apply_default_config()
            cfg._maybe_auto_match_performance_mode(had_saved_performance_mode=False)
            return False

        # 敏感字段：磁盘可能为 DPAPI 密文，加载时还原为明文供内存使用
        try:
            from utils.secret_store import reveal_secrets_in_config_dict

            reveal_secrets_in_config_dict(config_data)
        except Exception as e:
            logger.warning(f"敏感配置解密失败(可忽略): {e}")
        
        # 版本不一致或缺少版本时，仅备份并继续按 section 合并加载（缺项补全，保留用户自定义）
        saved_version = config_data.get('config_version') or config_data.get('app_version') or ''
        version_changed = (saved_version != APP_VERSION)
        legacy_jian_settings_removed = cfg._remove_legacy_jian_project_settings(config_data)
        if version_changed:
            logger.info(f"配置版本({saved_version or '无'})与当前程序版本({APP_VERSION})不一致，将合并加载并补全缺失项，保留用户设置")
            try:
                if cfg.config_file and cfg.config_file.exists():
                    bak = cfg.config_file.with_suffix('.json.bak')
                    import shutil
                    shutil.copy2(str(cfg.config_file), str(bak))
                    logger.debug(f"已备份旧配置到 {bak}")
            except Exception as e:
                logger.debug(f"备份旧配置失败(可忽略): {e}")
        
        # 加载各模块配置（缺失的键保持 dataclass 默认值）
        success = True

        # 先解析主数据源，供 MESSAGE_CONFIG 气象互斥 prefer 使用
        raw_provider = config_data.get('DATA_PROVIDER', None)
        raw_sources_preview = config_data.get('ENABLED_SOURCES', {}) or {}
        if raw_provider is None or str(raw_provider).strip() == '':
            jian_on = bool(
                raw_sources_preview.get(JIAN_MASTER_KEY, False)
                or raw_sources_preview.get(JIAN_PROJECT_ALL_URL, False)
            )
            whews_on = is_whews_all_enabled(raw_sources_preview)
            if whews_on and not jian_on:
                cfg.data_provider = DATA_PROVIDER_WHEWS
            else:
                cfg.data_provider = DATA_PROVIDER_JIAN
        else:
            cfg.data_provider = normalize_data_provider(raw_provider)
        
        if 'GUI_CONFIG' in config_data:
            gui_section = config_data['GUI_CONFIG']
            had_saved_performance_mode = 'performance_mode' in gui_section
            gui_data = {k: v for k, v in gui_section.items() if hasattr(cfg.gui_config, k)}
            # 只更新配置文件中存在的字段，对于不存在的字段保留当前值
            for key, value in gui_data.items():
                if hasattr(cfg.gui_config, key):
                    setattr(cfg.gui_config, key, value)
            # 兼容旧配置：无 render_backend 时根据 use_gpu_rendering 推导
            if 'render_backend' not in config_data.get('GUI_CONFIG', {}):
                cfg.gui_config.render_backend = "opengl" if cfg.gui_config.use_gpu_rendering else "cpu"
            # 规范化并迁移：统一为小写，不支持的取值改为 opengl
            backend = (cfg.gui_config.render_backend or "").strip().lower()
            if backend in ("cpu", "opengl"):
                cfg.gui_config.render_backend = backend
            else:
                # 非法取值回退 CPU，避免配置损坏后静默切到 GPU
                cfg.gui_config.render_backend = "cpu"
            # 根据 render_backend 同步 use_gpu_rendering，保证一致
            cfg.gui_config.use_gpu_rendering = (cfg.gui_config.render_backend == "opengl")
            if not cfg.gui_config.validate():
                success = False
        else:
            had_saved_performance_mode = False
        
        if 'MESSAGE_CONFIG' in config_data:
            msg_data = {k: v for k, v in config_data['MESSAGE_CONFIG'].items() if hasattr(cfg.message_config, k)}
            # 只更新配置文件中存在的字段，对于不存在的字段保留当前值
            for key, value in msg_data.items():
                if hasattr(cfg.message_config, key):
                    setattr(cfg.message_config, key, value)
            if not cfg.message_config.validate():
                success = False
            enforce_weather_source_mutex(
                cfg.message_config,
                prefer=normalize_data_provider(
                    getattr(cfg, "data_provider", DATA_PROVIDER_JIAN)
                ),
            )
            enforce_jma_report_mutex(cfg.message_config, prefer="main")
            # 子源迁移可能重新打开气象开关，再按当前主源收敛互斥
            enforce_weather_source_mutex(
                cfg.message_config,
                prefer=cfg.get_active_data_provider(),
            )
            enforce_jma_report_mutex(cfg.message_config, prefer="main")
            # 速报最低震级 / 关注区域过滤已下线：加载时强制关闭旧配置残留
            cfg.message_config.min_report_magnitude = 0.0
            cfg.message_config.geo_filter_enabled = False
        
        # 加载 ALERT_CONFIG（若不存在，则触发一次旧字段迁移）
        if 'ALERT_CONFIG' in config_data:
            alert_section = config_data.get('ALERT_CONFIG') or {}
            alert_data = {
                k: v for k, v in alert_section.items()
                if hasattr(cfg.alert_config, k)
            }
            for key, value in alert_data.items():
                setattr(cfg.alert_config, key, value)
            cfg._migrate_tiered_sound_fields(alert_section)
            cfg._migrate_alert_feedback_mode(alert_section)
        else:
            cfg._migrate_legacy_alert_fields(config_data)
        if not cfg.alert_config.validate():
            success = False

        if 'WS_CONFIG' in config_data:
            ws_data = {k: v for k, v in config_data['WS_CONFIG'].items() if hasattr(cfg.ws_config, k)}
            # 只更新配置文件中存在的字段，对于不存在的字段保留当前值
            for key, value in ws_data.items():
                if hasattr(cfg.ws_config, key):
                    setattr(cfg.ws_config, key, value)
            if not cfg.ws_config.validate():
                success = False
        # 公开版：CEA App 凭证始终用内置值（不对外开放设置）
        try:
            from utils.whews_cea_builtin import apply_builtin_whews_cea_credentials

            apply_builtin_whews_cea_credentials(cfg.ws_config)
        except Exception as e:
            logger.debug(f"注入内置 CEA 凭证失败(可忽略): {e}")
        
        if 'TRANSLATION_CONFIG' in config_data:
            raw_trans = config_data['TRANSLATION_CONFIG']
            # 兼容旧版：use_volcano_translation → enabled
            if 'enabled' not in raw_trans and raw_trans.get('use_volcano_translation'):
                raw_trans = dict(raw_trans)
                raw_trans['enabled'] = True
                raw_trans['use_place_name_fix'] = False
            # 兼容 PySide6 版密钥字段名
            if 'baidu_secret_key' in raw_trans and 'baidu_secret' not in raw_trans:
                raw_trans = dict(raw_trans)
                raw_trans['baidu_secret'] = raw_trans.pop('baidu_secret_key')
            trans_data = {k: v for k, v in raw_trans.items() if hasattr(cfg.translation_config, k)}
            for key, value in trans_data.items():
                if hasattr(cfg.translation_config, key):
                    setattr(cfg.translation_config, key, value)
            if not cfg.translation_config.validate():
                success = False
        
        if 'LOG_CONFIG' in config_data:
            log_data = {k: v for k, v in config_data['LOG_CONFIG'].items() if hasattr(cfg.log_config, k)}
            # 只更新配置文件中存在的字段，对于不存在的字段保留当前值
            for key, value in log_data.items():
                if hasattr(cfg.log_config, key):
                    setattr(cfg.log_config, key, value)
            if not cfg.log_config.validate():
                success = False

        # 加载数据源配置
        raw_sources = config_data.get('ENABLED_SOURCES', {})
        cfg.enabled_sources = dict(raw_sources) if isinstance(raw_sources, dict) else {}
        cfg._migrate_pancakes_ws_url()
        cfg._migrate_nowquake_cencint_ws_url()
        # EQSC 旧根路径须先迁到 /v1，再跑公开源清理，否则会丢开关
        cfg._ensure_eqsc_ws_defaults()
        removed_ws = cfg._enforce_public_ws_sources()
        if removed_ws:
            logger.info(f"已清理非公开 WebSocket 数据源: {removed_ws}")
        cfg.custom_data_source_url = (config_data.get('CUSTOM_DATA_SOURCE_URL') or "").strip()
        cfg.custom_data_source_insecure_ssl = bool(
            config_data.get('CUSTOM_DATA_SOURCE_INSECURE_SSL', False)
        )

        raw_poll = config_data.get('HTTP_POLL_INTERVALS', {})
        if isinstance(raw_poll, dict) and raw_poll:
            try:
                cfg.http_poll_intervals = {
                    k: max(1, int(v)) for k, v in raw_poll.items()
                }
            except (TypeError, ValueError):
                cfg.http_poll_intervals = dict(DEFAULT_HTTP_POLL_INTERVALS)
        else:
            cfg.http_poll_intervals = dict(DEFAULT_HTTP_POLL_INTERVALS)
        cfg._ensure_http_poll_interval_defaults()

        # 如果配置文件中没有数据源配置，使用默认配置（Jian Project 为主源）
        if not cfg.enabled_sources:
            cfg.enabled_sources = {}
            # P2PQuake 仅 WSS + 启动时 HTTP 拉取，不启用 HTTP 轮询
            cfg.enabled_sources[P2PQUAKE_HISTORY_AGGREGATE_URL] = False
            cfg.enabled_sources[JIAN_TYPHOON_HTTP] = True
            cfg.enabled_sources[WOLFX_MASTER_KEY] = False
            cfg.enabled_sources[WOLFX_ALL_EEW_URL] = False
            cfg.enabled_sources[WOLFX_CWA_EEW_URL] = False
            cfg.enabled_sources[WOLFX_CENC_EQLIST_URL] = False
            cfg.enabled_sources[WOLFX_JMA_EQLIST_URL] = False
            cfg.enabled_sources[NOWQUAKE_CENCINT_WSS_URL] = False
            cfg.enabled_sources["wss://api.p2pquake.net/v2/ws"] = False
            cfg.enabled_sources[PANCAKES_WS_ALL_URL] = False
            cfg.enabled_sources[AUX_SOURCES_MASTER_KEY] = True
            cfg.enabled_sources[JIAN_MASTER_KEY] = True
            cfg.enabled_sources[WHEWS_MASTER_KEY] = False
            cfg.enabled_sources[CAPQHT_MASTER_KEY] = False
            cfg.enabled_sources[EQSC_WS_URL] = False
            cfg.data_provider = DATA_PROVIDER_JIAN
            logger.info("配置文件中没有数据源配置，使用默认配置（Jian Project）")
        else:
            # 补全缺失项；P2PQuake HTTP 不用于轮询，仅启动时拉取
            if P2PQUAKE_HISTORY_AGGREGATE_URL not in cfg.enabled_sources:
                cfg.enabled_sources[P2PQUAKE_HISTORY_AGGREGATE_URL] = False
            if JIAN_TYPHOON_HTTP not in cfg.enabled_sources:
                cfg.enabled_sources[JIAN_TYPHOON_HTTP] = True
            if (
                cfg.get_active_data_provider() == DATA_PROVIDER_JIAN
                and JIAN_MASTER_KEY not in cfg.enabled_sources
                and JIAN_PROJECT_ALL_URL not in cfg.enabled_sources
            ):
                cfg.enabled_sources[JIAN_MASTER_KEY] = True
            other_wss_urls = [
                WOLFX_ALL_EEW_URL,
                WOLFX_CWA_EEW_URL,
                WOLFX_CENC_EQLIST_URL,
                WOLFX_JMA_EQLIST_URL,
                NOWQUAKE_CENCINT_WSS_URL,
                "wss://api.p2pquake.net/v2/ws",
                PANCAKES_WS_ALL_URL,
            ]
            for wss_url in other_wss_urls:
                if wss_url not in cfg.enabled_sources:
                    cfg.enabled_sources[wss_url] = False

        # P2PQuake：一个总开关，两条 HTTP 拉取与 WSS 项保持一致
        cfg._sync_p2pquake_http_with_wss()
        cfg._ensure_jian_source_defaults()
        cfg._ensure_capqht_source_defaults()
        cfg._ensure_wolfx_source_defaults()
        cfg._ensure_whews_source_defaults()
        cfg._ensure_eqsc_ws_defaults()
        cfg._sync_main_provider_master_flags()

        removed_ws = cfg._enforce_public_ws_sources()
        if removed_ws:
            logger.info(f"URL 规范化后再次清理非公开 WebSocket 数据源: {removed_ws}")

        # Whews 主备对调：旧默认 api.2v8.cn → api.beecld.com（一次性）
        raw_host_schema = config_data.get("WHEWS_HOST_SCHEMA", 1)
        whews_host_migrated = cfg._migrate_whews_host_primary_swap(raw_host_schema)
        
        # 按固定顺序构建 ws_urls，确保轮播数据源顺序不变
        cfg.ws_urls = cfg._build_ws_urls_ordered()
        for u in cfg.ws_urls:
            logger.debug(f"已添加数据源到ws_urls: {u}")
        logger.info(f"配置加载成功，启用 {len(cfg.ws_urls)} 个WebSocket数据源")
        cfg._maybe_auto_match_performance_mode(had_saved_performance_mode=had_saved_performance_mode)
        cfg._notify_config_changed()
        # 缺项补全：仅添加缺失的键并写回，不覆盖用户已有设置；ENABLED_SOURCES 使用过滤后的值
        full = cfg._get_full_config_dict()
        merged = cfg._merge_config_file(config_data, full)
        merged['ENABLED_SOURCES'] = full['ENABLED_SOURCES']
        if version_changed:
            merged['config_version'] = APP_VERSION
        if (
            version_changed
            or cfg._has_missing_keys(config_data, full)
            or legacy_jian_settings_removed
            or whews_host_migrated
        ):
            try:
                if cfg._write_config_dict(merged):
                    if legacy_jian_settings_removed:
                        logger.info("已清理 settings.json 中遗留的 Jian Project 配置并写回")
                    elif whews_host_migrated:
                        logger.info("已写回 Whews 主备对调后的主机配置")
                    else:
                        logger.info("已补全缺失配置项并写回，保留用户自定义设置")
                else:
                    logger.warning("补全配置写回失败(可忽略)")
            except Exception as e:
                logger.warning(f"写回补全配置失败(可忽略): {e}")
        return success
        
    except json.JSONDecodeError as e:
        logger.error(f"配置文件格式错误: {e}")
        cfg._apply_default_config()
        cfg._maybe_auto_match_performance_mode(had_saved_performance_mode=False)
        return False
    except Exception as e:
        logger.error(f"配置加载失败: {e}")
        cfg._apply_default_config()
        cfg._maybe_auto_match_performance_mode(had_saved_performance_mode=False)
        return False


def save_config(cfg) -> bool:
    """保存当前配置到文件（合并写入：程序已知键用内存值更新，文件中多出的键保留）"""
    import threading
    import shutil
    
    if not hasattr(cfg, '_save_lock'):
        cfg._save_lock = threading.Lock()
    
    if not cfg._save_lock.acquire(timeout=5):
        logger.error("配置保存失败: 无法获取文件锁，可能正在被其他线程使用")
        return False
    
    try:
        our_config = cfg._get_full_config_dict()
        # 若配置文件存在，先读取再合并，保留用户自定义键
        if cfg.config_file and cfg.config_file.exists():
            try:
                with open(cfg.config_file, 'r', encoding='utf-8') as f:
                    existing = json.load(f)
            except (OSError, json.JSONDecodeError):
                existing = {}
            # 逐 section 合并：existing 中多出的键保留，程序已知键用内存值覆盖
            merged = dict(existing)
            for key, our_value in our_config.items():
                if key == 'ENABLED_SOURCES':
                    # 写入过滤后的数据源，避免历史敏感 WS URL 被保留
                    merged[key] = dict(our_value)
                elif isinstance(our_value, dict):
                    merged[key] = {**existing.get(key, {}), **our_value}
                else:
                    merged[key] = our_value
            config_data = merged
        else:
            config_data = our_config

        if cfg.config_file:
            if cfg._write_config_dict(config_data):
                logger.info("配置保存成功")
                return True
            raise RuntimeError("_write_config_dict 返回 False")
        logger.error("配置保存失败: 配置文件路径未设置")
        return False
    except Exception as e:
        logger.error(f"配置保存失败: {e}", exc_info=True)
        return False
    finally:
        cfg._save_lock.release()


def _apply_default_config(cfg):
    """应用默认配置"""
    cfg.gui_config = GUIConfig()
    cfg.message_config = MessageConfig()
    cfg.alert_config = AlertConfig()
    cfg.ws_config = WebSocketConfig()
    cfg.translation_config = TranslationConfig()
    cfg.log_config = LogConfig()
    cfg.enabled_sources = {}
    # P2PQuake 仅 WSS + 启动时 HTTP 拉取，不启用 HTTP 轮询
    cfg.enabled_sources[P2PQUAKE_HISTORY_AGGREGATE_URL] = False
    cfg.enabled_sources[JIAN_TYPHOON_HTTP] = True
    cfg.enabled_sources[WOLFX_MASTER_KEY] = False
    cfg.enabled_sources[WOLFX_ALL_EEW_URL] = False
    cfg.enabled_sources[WOLFX_CWA_EEW_URL] = False
    cfg.enabled_sources[WOLFX_CENC_EQLIST_URL] = False
    cfg.enabled_sources[WOLFX_JMA_EQLIST_URL] = False
    cfg.enabled_sources[NOWQUAKE_CENCINT_WSS_URL] = False
    cfg.enabled_sources["wss://api.p2pquake.net/v2/ws"] = False
    cfg.enabled_sources[PANCAKES_WS_ALL_URL] = False
    cfg.enabled_sources[AUX_SOURCES_MASTER_KEY] = True
    cfg.enabled_sources[JIAN_MASTER_KEY] = True
    cfg.enabled_sources[WHEWS_MASTER_KEY] = False
    cfg.enabled_sources[CAPQHT_MASTER_KEY] = False
    cfg.enabled_sources[EQSC_WS_URL] = False
    cfg.data_provider = DATA_PROVIDER_JIAN
    cfg._ensure_jian_source_defaults()
    cfg._ensure_wolfx_source_defaults()
    cfg._ensure_whews_source_defaults()
    cfg._ensure_eqsc_ws_defaults()
    cfg._ensure_http_poll_interval_defaults()
    cfg._enforce_public_ws_sources()
    enforce_weather_source_mutex(cfg.message_config, prefer=DATA_PROVIDER_JIAN)
    enforce_jma_report_mutex(cfg.message_config, prefer="main")

    cfg.ws_urls = cfg._build_ws_urls_ordered()
    cfg.custom_data_source_url = ""
    cfg.custom_data_source_insecure_ssl = False
    logger.info(f"已应用默认配置（主源 Jian Project）: {cfg.ws_urls}")


