#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页：将控件写入 Config / 保存。"""
from __future__ import annotations

import os

from config import (
    WHEWS_HOST_PRIMARY,
    set_whews_endpoint_mode,
    set_jian_endpoint_mode,
    JIAN_SHORT_TO_PARSE_FLAG,
    CAPQHT_SHORT_TO_PARSE_FLAG,
    sync_weather_source_to_provider,
    enforce_weather_source_mutex,
    enforce_jma_report_mutex,
    AUX_SOURCES_MASTER_KEY,
    is_whews_url,
    aux_sources_enabled,
    P2PQUAKE_WSS_URL,
    P2PQUAKE_HTTP_SOURCE_KEYS,
    WOLFX_MASTER_KEY,
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
    WOLFX_CENC_EQLIST_URL,
    WOLFX_JMA_EQLIST_URL,
    PANCAKES_WS_ALL_URL,
)
from utils.logger import get_logger
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFontMetrics
from gui.qt_light_theme import show_info, show_warning, show_critical

logger = get_logger()

def apply_data_source_settings_to_config(win) -> None:
    """将数据源页控件写入内存 Config（不写盘、不重启）。"""
    win._apply_main_provider_connection_flags()
    if hasattr(win, "eqsc_login_token_entry"):
        # 输入框仅承载待换票的临时密钥；已保存的 RefreshToken 不在此覆盖清除
        typed = win.eqsc_login_token_entry.text().strip()
        saved_rt = (getattr(win.config.ws_config, "eqsc_refresh_token", "") or "").strip()
        win.config.ws_config.eqsc_login_token = "" if saved_rt and not typed else typed
    if hasattr(win, "jian_login_token_entry"):
        typed = win.jian_login_token_entry.text().strip()
        # 输入框仅承载待换票的 lk_；已保存的 rt_ 不在此覆盖清除
        win.config.ws_config.jian_login_token = typed if typed.startswith("lk_") else ""
    if hasattr(win, "whews_token_entry"):
        win.config.ws_config.whews_token = win.whews_token_entry.text().strip()
    # CEA App 凭证内置，不从界面读写
    try:
        from utils.whews_cea_builtin import apply_builtin_whews_cea_credentials

        apply_builtin_whews_cea_credentials(win.config.ws_config)
    except Exception:
        pass
    if hasattr(win, "_current_whews_endpoint_mode_from_ui"):
        mode = win._current_whews_endpoint_mode_from_ui()
        win.config.ws_config.whews_endpoint_mode = mode
        win.config.ws_config.whews_host = WHEWS_HOST_PRIMARY
        set_whews_endpoint_mode(mode)
    if hasattr(win, "_current_jian_endpoint_from_ui"):
        mode = win._current_jian_endpoint_from_ui()
        win.config.ws_config.jian_endpoint_mode = mode
        set_jian_endpoint_mode(mode)
    for flag in JIAN_SHORT_TO_PARSE_FLAG.values():
        cb = getattr(win, f"{flag}_cb", None)
        if cb is not None:
            setattr(win.config.message_config, flag, cb.isChecked())
    for flag in CAPQHT_SHORT_TO_PARSE_FLAG.values():
        cb = getattr(win, f"{flag}_cb", None)
        if cb is not None:
            setattr(win.config.message_config, flag, cb.isChecked())
    for attr, cfg_name in [
        ('whews_parse_jma_eew_cb', 'whews_parse_jma_eew'),
        ('whews_parse_jma_cb', 'whews_parse_jma'),
        ('whews_parse_jma_volcano_cb', 'whews_parse_jma_volcano'),
        ('whews_parse_cwa_eew_cb', 'whews_parse_cwa_eew'),
        ('whews_parse_sa_eew_cb', 'whews_parse_sa_eew'),
        ('whews_parse_kma_eew_cb', 'whews_parse_kma_eew'),
        ('whews_parse_early_est_cb', 'whews_parse_early_est'),
        ('whews_parse_cea_cb', 'whews_parse_cea'),
        ('whews_parse_cea_pr_cb', 'whews_parse_cea_pr'),
        ('whews_parse_cenc_cb', 'whews_parse_cenc'),
        ('whews_parse_cwa_cb', 'whews_parse_cwa'),
        ('whews_parse_hko_cb', 'whews_parse_hko'),
        ('whews_parse_usgs_cb', 'whews_parse_usgs'),
        ('whews_parse_emsc_cb', 'whews_parse_emsc'),
        ('whews_parse_bcsf_cb', 'whews_parse_bcsf'),
        ('whews_parse_gfz_cb', 'whews_parse_gfz'),
        ('whews_parse_usp_cb', 'whews_parse_usp'),
        ('whews_parse_kma_cb', 'whews_parse_kma'),
        ('whews_parse_bmkg_cb', 'whews_parse_bmkg'),
        ('whews_parse_geonet_cb', 'whews_parse_geonet'),
        ('whews_parse_tmd_cb', 'whews_parse_tmd'),
        ('whews_parse_ingv_cb', 'whews_parse_ingv'),
        ('whews_parse_mmd_cb', 'whews_parse_mmd'),
        ('whews_parse_beijing_cb', 'whews_parse_beijing'),
        ('whews_parse_yunnan_cb', 'whews_parse_yunnan'),
        ('whews_parse_ningxia_cb', 'whews_parse_ningxia'),
        ('whews_parse_fujian_cb', 'whews_parse_fujian'),
        ('whews_parse_tsunami_cb', 'whews_parse_tsunami'),
        ('whews_parse_ntwc_cb', 'whews_parse_ntwc'),
        ('whews_parse_ptwc_cb', 'whews_parse_ptwc'),
        ('whews_parse_incois_cb', 'whews_parse_incois'),
        ('whews_parse_jma_tsunami_cb', 'whews_parse_jma_tsunami'),
        ('whews_parse_cwa_tsunami_cb', 'whews_parse_cwa_tsunami'),
        ('whews_parse_phivolcs_cb', 'whews_parse_phivolcs'),
        ('whews_parse_ga_cb', 'whews_parse_ga'),
        ('whews_parse_gsras_cb', 'whews_parse_gsras'),
        ('whews_parse_ipma_cb', 'whews_parse_ipma'),
        ('whews_parse_afad_cb', 'whews_parse_afad'),
        ('whews_parse_noa_cb', 'whews_parse_noa'),
        ('whews_parse_nepal_cb', 'whews_parse_nepal'),
        ('whews_parse_cmt_usgs_cb', 'whews_parse_cmt_usgs'),
        ('whews_parse_cmt_emsc_cb', 'whews_parse_cmt_emsc'),
        ('whews_parse_cmt_cenc_cb', 'whews_parse_cmt_cenc'),
        ('whews_parse_cmt_ingv_cb', 'whews_parse_cmt_ingv'),
            ('whews_parse_cenc_int_cb', 'whews_parse_cenc_int'),
            ('whews_parse_cmt_gfz_cb', 'whews_parse_cmt_gfz'),
            ('whews_parse_funvisis_cb', 'whews_parse_funvisis'),
            ('whews_parse_cheji_cb', 'whews_parse_cheji'),
            ('whews_parse_nea_cb', 'whews_parse_nea'),
        ('whews_parse_weatheralarm_cb', 'whews_parse_weatheralarm'),
        ('eqsc_parse_jma_eew_cb', 'eqsc_parse_jma_eew'),
        ('eqsc_parse_cea_cb', 'eqsc_parse_cea'),
        ('eqsc_parse_cea_pr_cb', 'eqsc_parse_cea_pr'),
        ('eqsc_parse_cwa_eew_cb', 'eqsc_parse_cwa_eew'),
        ('eqsc_parse_jma_report_cb', 'eqsc_parse_jma_report'),
        ('eqsc_parse_jma_tsunami_cb', 'eqsc_parse_jma_tsunami'),
        ('eqsc_parse_cenc_cb', 'eqsc_parse_cenc'),
        ('eqsc_parse_cenc_ir_cb', 'eqsc_parse_cenc_ir'),
        ('eqsc_parse_cwa_cb', 'eqsc_parse_cwa'),
        ('eqsc_parse_hko_cb', 'eqsc_parse_hko'),
        ('eqsc_parse_usgs_cb', 'eqsc_parse_usgs'),
        ('eqsc_parse_emsc_cb', 'eqsc_parse_emsc'),
        ('eqsc_parse_typhoon_cb', 'eqsc_parse_typhoon'),
        ('eqsc_parse_volcano_cb', 'eqsc_parse_volcano'),
        ('pancakes_parse_gq_cb', 'pancakes_parse_gq'),
    ]:
        cb = getattr(win, attr, None)
        if cb is not None:
            setattr(win.config.message_config, cfg_name, cb.isChecked())
    # JMA 情报仅走 P2PQuake：强制关闭无界科技情报解析（若配置残留）
    if hasattr(win, 'ali_all_parse_nied_cb'):
        win.config.message_config.ali_all_parse_nied = win.ali_all_parse_nied_cb.isChecked()
    if hasattr(win, 'ali_all_parse_early_est_cb'):
        win.config.message_config.ali_all_parse_early_est = win.ali_all_parse_early_est_cb.isChecked()
    if hasattr(win, 'ali_all_parse_jma_volcano_cb'):
        win.config.message_config.ali_all_parse_jma_volcano = win.ali_all_parse_jma_volcano_cb.isChecked()
    if hasattr(win, 'ali_all_parse_bmkg_cb'):
        win.config.message_config.ali_all_parse_bmkg = win.ali_all_parse_bmkg_cb.isChecked()
    if hasattr(win, 'ali_all_parse_cq_eew_cb'):
        win.config.message_config.ali_all_parse_cq_eew = win.ali_all_parse_cq_eew_cb.isChecked()
    if hasattr(win, 'ali_all_parse_jma_tsunami_cb'):
        win.config.message_config.ali_all_parse_jma_tsunami = (
            win.ali_all_parse_jma_tsunami_cb.isChecked()
        )
    if hasattr(win, 'ali_all_parse_jma_special_eq_cb'):
        win.config.message_config.ali_all_parse_jma_special_eq = (
            win.ali_all_parse_jma_special_eq_cb.isChecked()
        )
    if hasattr(win, 'p2pquake_parse_551_cb'):
        win.config.message_config.p2pquake_parse_551 = win.p2pquake_parse_551_cb.isChecked()
    if hasattr(win, 'p2pquake_parse_552_cb'):
        win.config.message_config.p2pquake_parse_552 = win.p2pquake_parse_552_cb.isChecked()
    if hasattr(win, "pancakes_gq_min_magnitude_spin"):
        win.config.message_config.pancakes_gq_min_magnitude = float(
            win.pancakes_gq_min_magnitude_spin.value()
        )
    provider = win._current_data_provider_from_ui()
    sync_weather_source_to_provider(
        win.config.message_config,
        provider,
        weather_wanted=getattr(win, "_weather_wanted", None),
    )
    # 写回意向，供下次打开设置 / 热保存后仍能跟随主源
    win._weather_wanted = bool(
        getattr(win.config.message_config, "_weather_wanted", False)
    )
    enforce_weather_source_mutex(
        win.config.message_config,
        prefer=provider,
    )
    enforce_jma_report_mutex(win.config.message_config, prefer="main")
    win._sync_data_source_connection_switches_to_config()
    win.config.message_config.use_custom_text = win.radio_custom_text.isChecked()
    for url, spin in win.http_poll_spinboxes.items():
        win.config.http_poll_intervals[url] = max(1, int(spin.value()))
    if hasattr(win, "custom_http_poll_spinbox"):
        win.config.http_poll_intervals["__custom_http__"] = max(
            1, int(win.custom_http_poll_spinbox.value())
        )
    win.config._ensure_http_poll_interval_defaults()
    win._mark_performance_mode_custom()


def apply_appearance_settings_to_config(win) -> tuple:
    """将外观/显示页写入内存，返回 (timezone_changed, render_changed)。"""
    display_required = (
        'timezone', 'speed', 'font_size', 'font_family', 'font_bold', 'font_italic',
        'width', 'height', 'opacity', 'vsync_enabled', 'target_fps', 'watermark_text',
        'watermark_font_family', 'watermark_font_auto', 'watermark_font_size',
        'watermark_position', 'auto_update_check_on_startup', 'warning_min_display_seconds',
        'custom_text_return_seconds',
    )
    render_required = ('cpu_radio', 'opengl_radio')
    if not all(k in win.display_vars for k in display_required) or not all(
        k in win.render_vars for k in render_required
    ):
        return False, False

    old_timezone = getattr(win.config.gui_config, 'timezone', 'Asia/Shanghai')
    new_timezone = win.display_vars['timezone'].currentData()
    if new_timezone is None:
        display_text = win.display_vars['timezone'].currentText().strip()
        from utils.timezone_names_zh import get_tz_options
        for disp, iana_id in get_tz_options():
            if disp == display_text:
                new_timezone = iana_id
                break
        else:
            new_timezone = old_timezone
    timezone_changed = old_timezone != new_timezone
    old_backend = getattr(win.config.gui_config, 'render_backend', None) or (
        "opengl" if win.config.gui_config.use_gpu_rendering else "cpu"
    )
    new_backend = "opengl" if win.render_vars['opengl_radio'].isChecked() else "cpu"
    render_changed = old_backend != new_backend

    g = win.config.gui_config
    mc = win.config.message_config
    g.text_speed = win.display_vars['speed'].value() / 10.0
    g.font_size = win.display_vars['font_size'].currentData()
    g.font_family = (
        win.display_vars['font_family'].currentData()
        or win.display_vars['font_family'].currentText()
    )
    g.font_bold = win.display_vars['font_bold'].isChecked()
    g.font_italic = win.display_vars['font_italic'].isChecked()
    g.window_width = win.display_vars['width'].value()
    g.window_height = win.display_vars['height'].value()
    g.opacity = win.display_vars['opacity'].value() / 10.0
    g.vsync_enabled = win.display_vars['vsync_enabled'].isChecked()
    g.target_fps = win.display_vars['target_fps'].value()
    g.timezone = new_timezone
    g.always_on_top = win.display_vars['always_on_top'].isChecked() if 'always_on_top' in win.display_vars else False
    if 'borderless' in win.display_vars:
        g.borderless = win.display_vars['borderless'].isChecked()
    if 'background_image_path' in win.display_vars:
        g.background_image_path = (win.display_vars['background_image_path'].text() or "").strip()
    if 'background_blur_radius' in win.display_vars:
        g.background_blur_radius = int(win.display_vars['background_blur_radius'].value())
    if 'background_overlay_opacity' in win.display_vars:
        g.background_overlay_opacity = win.display_vars['background_overlay_opacity'].value() / 100.0
    if 'minimize_to_tray' in win.display_vars:
        g.minimize_to_tray = win.display_vars['minimize_to_tray'].isChecked()
    if 'toast_notifications_enabled' in win.display_vars:
        g.toast_notifications_enabled = win.display_vars['toast_notifications_enabled'].isChecked()
    if hasattr(win, "auto_save_settings_cb") and win.auto_save_settings_cb is not None:
        g.auto_save_settings = win.auto_save_settings_cb.isChecked()
    win._save_audio_settings()
    mc.min_report_magnitude = 0.0
    mc.geo_filter_enabled = False
    if 'weather_region_filter_enabled' in win.display_vars:
        mc.weather_region_filter_enabled = win.display_vars['weather_region_filter_enabled'].isChecked()
    if 'weather_region_filter' in win.display_vars:
        mc.weather_region_filter = (win.display_vars['weather_region_filter'].text() or "").strip()
    if 'weather_level_filter' in win.display_vars:
        _wl = win.display_vars['weather_level_filter'].currentData()
        mc.weather_level_filter = (_wl or "none").strip().lower()
    g.auto_update_check_on_startup = win.display_vars['auto_update_check_on_startup'].isChecked()
    g.watermark_text = (win.display_vars['watermark_text'].text() or "").strip()
    wm_ff_widget = win.display_vars.get('watermark_font_family')
    if wm_ff_widget is not None:
        ff = wm_ff_widget.currentData() or wm_ff_widget.currentText() or ""
        g.watermark_font_family = (ff or "").strip() if isinstance(ff, str) else ""
    wm_auto_widget = win.display_vars.get('watermark_font_auto')
    wm_size_widget = win.display_vars.get('watermark_font_size')
    if wm_auto_widget is not None and wm_size_widget is not None:
        g.watermark_font_size = 0 if wm_auto_widget.isChecked() else max(8, wm_size_widget.value())
    wm_pos_widget = win.display_vars.get('watermark_position')
    if wm_pos_widget is not None:
        pos = wm_pos_widget.currentData() or 'diagonal'
        g.watermark_position = pos
        g.watermark_angle = "45" if pos == "diagonal" else "horizontal"
    g.render_backend = new_backend
    g.use_gpu_rendering = new_backend != "cpu"
    win._mark_performance_mode_custom()

    mc.report_color = win.current_report_color
    mc.warning_color = win.current_warning_color
    mc.custom_text_color = win.current_custom_text_color
    mc.custom_text = win.custom_text_edit.toPlainText().strip() or ""
    mc.show_one_alert_per_received = win.show_one_alert_per_received_checkbox.isChecked()
    mc.force_single_line = win.force_single_line_checkbox.isChecked()
    mc.custom_text_return_after_warning = win.custom_text_return_after_warning_checkbox.isChecked()
    cb_exp = getattr(win, "disable_warning_expiry_test_cb", None)
    if cb_exp is not None:
        mc.disable_warning_expiry_for_test = cb_exp.isChecked()
    wm_min_spin = win.display_vars.get('warning_min_display_seconds')
    if wm_min_spin is not None:
        mc.warning_min_display_seconds = max(60, wm_min_spin.value() * 60)
    ct_min_spin = win.display_vars.get('custom_text_return_seconds')
    if ct_min_spin is not None:
        mc.custom_text_return_seconds = max(60, min(3600, ct_min_spin.value() * 60))
    return timezone_changed, render_changed


def apply_advanced_settings_to_config(win, *, show_url_warning: bool = True) -> bool:
    """将高级页写入内存；URL 非法时保留原值，仍保存告警/日志等。"""
    adv = getattr(win, 'advanced_vars', {}) or {}
    required = (
        'fix_radio', 'baidu_radio', 'output_file_checkbox', 'clear_log_checkbox',
        'split_date_checkbox', 'log_size_spinbox', 'custom_url_entry',
        'baidu_app_id_entry', 'baidu_secret_entry',
    )
    if not all(k in adv for k in required):
        return False

    custom_url = adv['custom_url_entry'].text().strip()
    if custom_url:
        low = custom_url.lower()
        if not (
            low.startswith('http://') or low.startswith('https://')
            or low.startswith('ws://') or low.startswith('wss://')
        ):
            if show_url_warning:
                show_warning(
                    win, "警告",
                    "自定义数据源 URL 格式不正确，已保留原 URL；其余高级设置仍将保存。"
                )
            custom_url = win.config.custom_data_source_url or ""

    use_baidu = adv['baidu_radio'].isChecked()
    win.config.translation_config.enabled = use_baidu
    win.config.translation_config.use_place_name_fix = not use_baidu
    win.config.translation_config.baidu_app_id = adv['baidu_app_id_entry'].text().strip()
    win.config.translation_config.baidu_secret = adv['baidu_secret_entry'].text().strip()
    if use_baidu and (
        not win.config.translation_config.baidu_app_id
        or not win.config.translation_config.baidu_secret
    ):
        if show_url_warning:
            show_warning(
                win, "警告",
                "启用百度翻译需要 AppID 与密钥，翻译功能将保持禁用。"
            )
        win.config.translation_config.enabled = False
        win.config.translation_config.use_place_name_fix = True

    win.config.log_config.output_to_file = adv['output_file_checkbox'].isChecked()
    win.config.log_config.clear_log_on_startup = adv['clear_log_checkbox'].isChecked()
    win.config.log_config.split_by_date = adv['split_date_checkbox'].isChecked()
    win.config.log_config.max_log_size = adv['log_size_spinbox'].value()
    win.config.custom_data_source_url = custom_url
    insecure_cb = adv.get('custom_insecure_ssl_cb')
    if insecure_cb is not None:
        win.config.custom_data_source_insecure_ssl = bool(insecure_cb.isChecked())
    if hasattr(win, "custom_http_poll_spinbox"):
        win.config.http_poll_intervals["__custom_http__"] = max(
            1, int(win.custom_http_poll_spinbox.value())
        )
    try:
        win._save_alert_settings()
    except Exception as e_int:
        logger.debug(f"保存告警设置失败（忽略）: {e_int}")
    if not win.config.log_config.validate():
        return False
    win._mark_performance_mode_custom()
    return True
    

def sync_data_source_connection_switches_to_config(win):
    """将「数据源」页连接开关同步到内存，避免在其他标签页保存时覆盖用户勾选。"""
    if not hasattr(win, "source_vars"):
        return
    win._apply_main_provider_connection_flags()
    if hasattr(win, "eqsc_login_token_entry"):
        typed = win.eqsc_login_token_entry.text().strip()
        saved_rt = (getattr(win.config.ws_config, "eqsc_refresh_token", "") or "").strip()
        win.config.ws_config.eqsc_login_token = "" if saved_rt and not typed else typed
    if hasattr(win, "jian_login_token_entry"):
        typed = win.jian_login_token_entry.text().strip()
        win.config.ws_config.jian_login_token = typed if typed.startswith("lk_") else ""
    if hasattr(win, "whews_token_entry"):
        win.config.ws_config.whews_token = win.whews_token_entry.text().strip()
    try:
        from utils.whews_cea_builtin import apply_builtin_whews_cea_credentials

        apply_builtin_whews_cea_credentials(win.config.ws_config)
    except Exception:
        pass
    if hasattr(win, "_current_whews_endpoint_mode_from_ui"):
        mode = win._current_whews_endpoint_mode_from_ui()
        win.config.ws_config.whews_endpoint_mode = mode
        win.config.ws_config.whews_host = WHEWS_HOST_PRIMARY
        set_whews_endpoint_mode(mode)
    if hasattr(win, "aux_sources_master_cb"):
        win.config.enabled_sources[AUX_SOURCES_MASTER_KEY] = (
            win.aux_sources_master_cb.isChecked()
        )
    for flag in JIAN_SHORT_TO_PARSE_FLAG.values():
        cb = getattr(win, f"{flag}_cb", None)
        if cb is not None:
            setattr(win.config.message_config, flag, cb.isChecked())
    for flag in CAPQHT_SHORT_TO_PARSE_FLAG.values():
        cb = getattr(win, f"{flag}_cb", None)
        if cb is not None:
            setattr(win.config.message_config, flag, cb.isChecked())
    all_url = win.all_source_url
    for url, checkbox in win.source_vars.items():
        if url and url != all_url and not is_whews_url(url):
            win.config.enabled_sources[url] = checkbox.isChecked()  # 逐项同步单项源开关
    aux_on = aux_sources_enabled(win.config.enabled_sources)
    if hasattr(win, "p2pquake_connect_cb"):
        p2p_master = bool(aux_on and win.p2pquake_connect_cb.isChecked())
        win.config.enabled_sources[P2PQUAKE_WSS_URL] = p2p_master  # 总开关只控制 WSS
        for http_u in P2PQUAKE_HTTP_SOURCE_KEYS:
            # HTTP 仅启动补拉，不进入 HTTPPollingManager 持续轮询
            win.config.enabled_sources[http_u] = False
        if hasattr(win.config, "_sync_p2pquake_http_with_wss"):
            win.config._sync_p2pquake_http_with_wss()
    if hasattr(win, "wolfx_all_connect_cb"):
        wolfx_on = bool(aux_on and win.wolfx_all_connect_cb.isChecked())
        # 中国地震台网/JMA 列表经 all_eew，勾选时自动打开 Wolfx 聚合连接
        if aux_on and (
            win.config.enabled_sources.get(WOLFX_CENC_EQLIST_URL, False)
            or win.config.enabled_sources.get(WOLFX_JMA_EQLIST_URL, False)
        ):
            wolfx_on = True
            win.wolfx_all_connect_cb.setChecked(True)
        win.config.enabled_sources[WOLFX_MASTER_KEY] = wolfx_on
        win.config.enabled_sources[WOLFX_ALL_EEW_URL] = wolfx_on
        if hasattr(win.config, "_ensure_wolfx_source_defaults"):
            win.config._ensure_wolfx_source_defaults()
    if hasattr(win, "pancakes_connect_cb"):
        win.config.enabled_sources[PANCAKES_WS_ALL_URL] = bool(
            aux_on and win.pancakes_connect_cb.isChecked()
        )
    if not aux_on:
        win.config.enabled_sources[WOLFX_MASTER_KEY] = False
        win.config.enabled_sources[WOLFX_ALL_EEW_URL] = False
        win.config.enabled_sources[WOLFX_CWA_EEW_URL] = False
        win.config.enabled_sources[WOLFX_CENC_EQLIST_URL] = False
        win.config.enabled_sources[WOLFX_JMA_EQLIST_URL] = False
        win.config.enabled_sources[P2PQUAKE_WSS_URL] = False
        win.config.enabled_sources[PANCAKES_WS_ALL_URL] = False
    # EQSC：解析勾选写入 message_config；WSS 总开关由主源单选对齐
    for attr, cfg_name in (
        ("eqsc_parse_jma_eew_cb", "eqsc_parse_jma_eew"),
        ("eqsc_parse_cea_cb", "eqsc_parse_cea"),
        ("eqsc_parse_cea_pr_cb", "eqsc_parse_cea_pr"),
        ("eqsc_parse_cwa_eew_cb", "eqsc_parse_cwa_eew"),
        ("eqsc_parse_jma_report_cb", "eqsc_parse_jma_report"),
        ("eqsc_parse_jma_tsunami_cb", "eqsc_parse_jma_tsunami"),
        ("eqsc_parse_cenc_cb", "eqsc_parse_cenc"),
        ("eqsc_parse_cenc_ir_cb", "eqsc_parse_cenc_ir"),
        ("eqsc_parse_cwa_cb", "eqsc_parse_cwa"),
        ("eqsc_parse_hko_cb", "eqsc_parse_hko"),
        ("eqsc_parse_usgs_cb", "eqsc_parse_usgs"),
        ("eqsc_parse_emsc_cb", "eqsc_parse_emsc"),
        ("eqsc_parse_typhoon_cb", "eqsc_parse_typhoon"),
        ("eqsc_parse_volcano_cb", "eqsc_parse_volcano"),
        ("pancakes_parse_gq_cb", "pancakes_parse_gq"),
    ):
        cb = getattr(win, attr, None)
        if cb is not None:
            setattr(win.config.message_config, cfg_name, cb.isChecked())
    if hasattr(win, "pancakes_gq_min_magnitude_spin"):
        win.config.message_config.pancakes_gq_min_magnitude = float(
            win.pancakes_gq_min_magnitude_spin.value()
        )
    provider = win._current_data_provider_from_ui()
    sync_weather_source_to_provider(
        win.config.message_config,
        provider,
        weather_wanted=getattr(win, "_weather_wanted", None),
    )
    win._weather_wanted = bool(
        getattr(win.config.message_config, "_weather_wanted", False)
    )
    enforce_weather_source_mutex(
        win.config.message_config,
        prefer=provider,
    )
    enforce_jma_report_mutex(win.config.message_config, prefer="main")
    # EQSC 总开关按主数据源对齐（选中 EQSC 时启用）
    if hasattr(win.config, "_sync_eqsc_ws_master"):
        win.config._sync_eqsc_ws_master()
    if hasattr(win.config, "_ensure_whews_source_defaults"):
        win.config._ensure_whews_source_defaults()
    removed_ws = win.config._enforce_public_ws_sources()  # 移除非公开版允许的 WS 地址
    if removed_ws:
        logger.debug(f"同步数据源连接开关时已清理非公开 WebSocket: {removed_ws}")
    win.config.ws_urls = win.config._build_ws_urls_ordered()  # 按启用状态重建 WS 连接列表


def save_appearance_settings(win):
    """保存「外观」+「显示」页全部设置，保存后热重载生效。"""
    try:
        display_required = ('timezone', 'speed', 'font_size', 'font_family', 'font_bold', 'font_italic', 'width', 'height', 'opacity', 'vsync_enabled', 'target_fps', 'watermark_text', 'watermark_font_family', 'watermark_font_auto', 'watermark_font_size', 'watermark_position', 'auto_update_check_on_startup', 'warning_min_display_seconds', 'custom_text_return_seconds')
        render_required = ('cpu_radio', 'opengl_radio')
        if not all(k in win.display_vars for k in display_required) or not all(k in win.render_vars for k in render_required):
            logger.warning("外观/显示设置未就绪，请先打开「外观」或「显示」页")
            return
        old_timezone = getattr(win.config.gui_config, 'timezone', 'Asia/Shanghai')
        new_timezone = win.display_vars['timezone'].currentData()
        if new_timezone is None:
            display_text = win.display_vars['timezone'].currentText().strip()
            from utils.timezone_names_zh import get_tz_options
            for disp, iana_id in get_tz_options():
                if disp == display_text:
                    new_timezone = iana_id
                    break
            else:
                new_timezone = old_timezone
        timezone_changed = (old_timezone != new_timezone)
        old_backend = getattr(win.config.gui_config, 'render_backend', None) or ("opengl" if win.config.gui_config.use_gpu_rendering else "cpu")
        if win.render_vars['opengl_radio'].isChecked():
            new_backend = "opengl"
        else:
            new_backend = "cpu"
        render_changed = (old_backend != new_backend)
        
        # 写入 gui_config（显示 + 渲染）
        win.config.gui_config.text_speed = win.display_vars['speed'].value() / 10.0
        win.config.gui_config.font_size = win.display_vars['font_size'].currentData()
        win.config.gui_config.font_family = (
            win.display_vars['font_family'].currentData()
            or win.display_vars['font_family'].currentText()
        )
        win.config.gui_config.font_bold = win.display_vars['font_bold'].isChecked()
        win.config.gui_config.font_italic = win.display_vars['font_italic'].isChecked()
        win.config.gui_config.window_width = win.display_vars['width'].value()
        win.config.gui_config.window_height = win.display_vars['height'].value()
        win.config.gui_config.opacity = win.display_vars['opacity'].value() / 10.0
        win.config.gui_config.vsync_enabled = win.display_vars['vsync_enabled'].isChecked()
        win.config.gui_config.target_fps = win.display_vars['target_fps'].value()
        win.config.gui_config.timezone = new_timezone
        win.config.gui_config.always_on_top = win.display_vars['always_on_top'].isChecked() if 'always_on_top' in win.display_vars else False
        if 'borderless' in win.display_vars:
            win.config.gui_config.borderless = win.display_vars['borderless'].isChecked()
        if 'background_image_path' in win.display_vars:
            win.config.gui_config.background_image_path = (
                win.display_vars['background_image_path'].text() or ""
            ).strip()
        if 'background_blur_radius' in win.display_vars:
            win.config.gui_config.background_blur_radius = int(
                win.display_vars['background_blur_radius'].value()
            )
        if 'background_overlay_opacity' in win.display_vars:
            win.config.gui_config.background_overlay_opacity = (
                win.display_vars['background_overlay_opacity'].value() / 100.0
            )
        if 'minimize_to_tray' in win.display_vars:
            win.config.gui_config.minimize_to_tray = win.display_vars['minimize_to_tray'].isChecked()
        if 'toast_notifications_enabled' in win.display_vars:
            win.config.gui_config.toast_notifications_enabled = win.display_vars['toast_notifications_enabled'].isChecked()
        if hasattr(win, "auto_save_settings_cb") and win.auto_save_settings_cb is not None:
            win.config.gui_config.auto_save_settings = win.auto_save_settings_cb.isChecked()
        win._save_audio_settings()
        win.config.message_config.min_report_magnitude = 0.0
        win.config.message_config.geo_filter_enabled = False
        if 'weather_region_filter_enabled' in win.display_vars:
            win.config.message_config.weather_region_filter_enabled = (
                win.display_vars['weather_region_filter_enabled'].isChecked()
            )
        if 'weather_region_filter' in win.display_vars:
            win.config.message_config.weather_region_filter = (
                win.display_vars['weather_region_filter'].text() or ""
            ).strip()
        if 'weather_level_filter' in win.display_vars:
            _wl = win.display_vars['weather_level_filter'].currentData()
            win.config.message_config.weather_level_filter = (_wl or "none").strip().lower()
        win.config.gui_config.auto_update_check_on_startup = win.display_vars['auto_update_check_on_startup'].isChecked()
        win.config.gui_config.watermark_text = (win.display_vars['watermark_text'].text() or "").strip()
        wm_ff_widget = win.display_vars.get('watermark_font_family')
        if wm_ff_widget is not None:
            ff = wm_ff_widget.currentData() or wm_ff_widget.currentText() or ""
            win.config.gui_config.watermark_font_family = (ff or "").strip() if isinstance(ff, str) else ""
        wm_auto_widget = win.display_vars.get('watermark_font_auto')
        wm_size_widget = win.display_vars.get('watermark_font_size')
        if wm_auto_widget is not None and wm_size_widget is not None:
            if wm_auto_widget.isChecked():
                win.config.gui_config.watermark_font_size = 0
            else:
                win.config.gui_config.watermark_font_size = max(8, wm_size_widget.value())
        wm_pos_widget = win.display_vars.get('watermark_position')
        if wm_pos_widget is not None:
            pos = wm_pos_widget.currentData() or 'diagonal'
            win.config.gui_config.watermark_position = pos
            win.config.gui_config.watermark_angle = "45" if pos == "diagonal" else "horizontal"
        win.config.gui_config.render_backend = new_backend
        win.config.gui_config.use_gpu_rendering = (new_backend != "cpu")

        win._mark_performance_mode_custom()

        # 写入 message_config（颜色 + 自定义文本 + 预警/消息更新）
        win.config.message_config.report_color = win.current_report_color
        win.config.message_config.warning_color = win.current_warning_color
        win.config.message_config.custom_text_color = win.current_custom_text_color
        win.config.message_config.custom_text = win.custom_text_edit.toPlainText().strip() or ""
        win.config.message_config.show_one_alert_per_received = win.show_one_alert_per_received_checkbox.isChecked()
        win.config.message_config.force_single_line = win.force_single_line_checkbox.isChecked()
        win.config.message_config.custom_text_return_after_warning = win.custom_text_return_after_warning_checkbox.isChecked()
        cb_exp = getattr(win, "disable_warning_expiry_test_cb", None)
        if cb_exp is not None:
            win.config.message_config.disable_warning_expiry_for_test = (
                cb_exp.isChecked()
            )
        wm_min_spin = win.display_vars.get('warning_min_display_seconds')
        if wm_min_spin is not None:
            win.config.message_config.warning_min_display_seconds = max(60, wm_min_spin.value() * 60)
        ct_min_spin = win.display_vars.get('custom_text_return_seconds')
        if ct_min_spin is not None:
            win.config.message_config.custom_text_return_seconds = max(60, min(3600, ct_min_spin.value() * 60))

        win._save_config_with_data_source_toggles()
        win.config._notify_config_changed()
        win._clear_settings_dirty()
        
        show_info(win, "成功", "设置已保存！\n设置已立即生效，无需重启程序。")
        logger.debug("外观/显示设置已保存")
    except Exception as e:
        logger.error(f"保存外观/显示设置失败: {e}")
        show_critical(win, "错误", f"保存设置失败: {e}")
    

def save_display_settings(win):
    """保存显示设置"""
    try:
        required = ('timezone', 'speed', 'font_size', 'font_family', 'font_bold', 'font_italic', 'width', 'height', 'opacity', 'vsync_enabled', 'target_fps', 'watermark_text', 'watermark_font_family', 'watermark_font_auto', 'watermark_font_size', 'watermark_position')
        if not all(k in win.display_vars for k in required):
            logger.warning("显示设置未就绪，请先打开「外观」或「显示」页")
            return
        old_timezone = getattr(win.config.gui_config, 'timezone', 'Asia/Shanghai')
        new_timezone = win.display_vars['timezone'].currentData()
        if new_timezone is None:
            display_text = win.display_vars['timezone'].currentText().strip()
            from utils.timezone_names_zh import get_tz_options
            for disp, iana_id in get_tz_options():
                if disp == display_text:
                    new_timezone = iana_id
                    break
            else:
                new_timezone = old_timezone
        timezone_changed = (old_timezone != new_timezone)
        
        # 更新GUI配置
        win.config.gui_config.text_speed = win.display_vars['speed'].value() / 10.0
        win.config.gui_config.font_size = win.display_vars['font_size'].currentData()
        win.config.gui_config.font_family = (
            win.display_vars['font_family'].currentData()
            or win.display_vars['font_family'].currentText()
        )
        win.config.gui_config.font_bold = win.display_vars['font_bold'].isChecked()
        win.config.gui_config.font_italic = win.display_vars['font_italic'].isChecked()
        win.config.gui_config.window_width = win.display_vars['width'].value()
        win.config.gui_config.window_height = win.display_vars['height'].value()
        win.config.gui_config.opacity = win.display_vars['opacity'].value() / 10.0
        win.config.gui_config.vsync_enabled = win.display_vars['vsync_enabled'].isChecked()
        win.config.gui_config.target_fps = win.display_vars['target_fps'].value()
        win.config.gui_config.timezone = new_timezone
        win._mark_performance_mode_custom()
        win.config.gui_config.watermark_text = (win.display_vars['watermark_text'].text() or '').strip()
        wm_ff_widget = win.display_vars.get('watermark_font_family')
        if wm_ff_widget is not None:
            ff = wm_ff_widget.currentData() or wm_ff_widget.currentText() or ""
            win.config.gui_config.watermark_font_family = (ff or "").strip() if isinstance(ff, str) else ""
        wm_auto_widget = win.display_vars.get('watermark_font_auto')
        wm_size_widget = win.display_vars.get('watermark_font_size')
        if wm_auto_widget is not None and wm_size_widget is not None:
            if wm_auto_widget.isChecked():
                win.config.gui_config.watermark_font_size = 0
            else:
                win.config.gui_config.watermark_font_size = max(8, wm_size_widget.value())
        wm_pos_widget = win.display_vars.get('watermark_position')
        if wm_pos_widget is not None:
            pos = wm_pos_widget.currentData() or 'diagonal'
            win.config.gui_config.watermark_position = pos
            win.config.gui_config.watermark_angle = "45" if pos == "diagonal" else "horizontal"
        if 'always_on_top' in win.display_vars:
            win.config.gui_config.always_on_top = win.display_vars['always_on_top'].isChecked()
        if 'borderless' in win.display_vars:
            win.config.gui_config.borderless = win.display_vars['borderless'].isChecked()
        if 'background_image_path' in win.display_vars:
            win.config.gui_config.background_image_path = (
                win.display_vars['background_image_path'].text() or ""
            ).strip()
        if 'background_blur_radius' in win.display_vars:
            win.config.gui_config.background_blur_radius = int(
                win.display_vars['background_blur_radius'].value()
            )
        if 'background_overlay_opacity' in win.display_vars:
            win.config.gui_config.background_overlay_opacity = (
                win.display_vars['background_overlay_opacity'].value() / 100.0
            )

        # 保存到文件
        win._save_config_with_data_source_toggles()

        # 通知主窗口更新（热更新，立即生效）
        win.config._notify_config_changed()

        show_info(win, "成功", "显示设置已保存！\n设置已立即生效，无需重启程序。")
        logger.debug("显示设置已保存（热更新）")
        
    except Exception as e:
        logger.error(f"保存显示设置失败: {e}")
        show_critical(win, "错误", f"保存设置失败: {e}")


def save_audio_settings(win) -> None:
    """从 audio_vars 写回 Config.alert_config（不持久化）。"""
    av = getattr(win, 'audio_vars', {}) or {}
    if not av:
        return
    ac = win.config.alert_config
    ac.alert_feedback_mode = 'tts'
    win._write_tier_cbs_to_config()
    for btn_key, attr in (
        ('nhk_path_btn', 'nhk_news_bell_path'),
        ('jma_eew_path_btn', 'jma_eew_alert_sound_path'),
    ):
        btn = av.get(btn_key)
        if btn is not None:
            setattr(ac, attr, (btn.property('_sound_path') or '').strip())
    nhk_cb = av.get('nhk_news_bell_cb')
    if nhk_cb is not None:
        ac.nhk_news_bell_enabled = bool(nhk_cb.isChecked())
    jma_eew_cb = av.get('jma_eew_alert_cb')
    if jma_eew_cb is not None:
        ac.jma_eew_alert_sound_enabled = bool(jma_eew_cb.isChecked())
    for spin_key, attr, lo, hi in (
        ('nhk_repeat_spin', 'nhk_news_bell_repeat', 1, 10),
        ('jma_eew_repeat_spin', 'jma_eew_alert_sound_repeat', 1, 10),
        ('warning_tts_repeat_spin', 'felt_tts_repeat', 1, 10),
        ('report_tts_repeat_spin', 'report_tts_repeat', 1, 10),
        ('weather_tts_repeat_spin', 'weather_tts_repeat', 1, 10),
        ('tsunami_tts_repeat_spin', 'tsunami_tts_repeat', 1, 10),
        ('tts_rate_spin', 'tts_rate', 80, 300),
        ('tts_cooldown_spin', 'tts_cooldown_seconds', 0, 600),
    ):
        spin = av.get(spin_key)
        if spin is not None:
            setattr(ac, attr, max(lo, min(hi, int(spin.value()))))
    warning_spin = av.get('warning_tts_repeat_spin')
    if warning_spin is not None:
        ac.critical_tts_repeat = ac.felt_tts_repeat
    combo = av.get('tts_policy_combo')
    if combo is not None:
        ac.tts_repeat_policy = str(combo.currentData() or 'smart')
    ac.validate()



def refresh_audio_tab_from_config(win) -> None:
    """从磁盘配置刷新音频标签页全部控件。"""
    av = getattr(win, 'audio_vars', {}) or {}
    if not av:
        return
    ac = win.config.alert_config
    win._apply_tier_cb_from_config()
    spin_map = (
        ('warning_tts_repeat_spin', 'felt_tts_repeat'),
        ('report_tts_repeat_spin', 'report_tts_repeat'),
        ('weather_tts_repeat_spin', 'weather_tts_repeat'),
        ('tsunami_tts_repeat_spin', 'tsunami_tts_repeat'),
        ('tts_rate_spin', 'tts_rate'),
        ('tts_cooldown_spin', 'tts_cooldown_seconds'),
    )
    for ui_key, cfg_key in spin_map:
        spin = av.get(ui_key)
        if spin is None:
            continue
        try:
            spin.setValue(int(getattr(ac, cfg_key, spin.value()) or spin.value()))
        except RuntimeError:
            continue
    combo = av.get('tts_policy_combo')
    if combo is not None:
        policy = str(getattr(ac, 'tts_repeat_policy', 'smart') or 'smart')
        idx = combo.findData(policy)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
    for btn_key, path_attr, default_rel in (
        ('nhk_path_btn', 'nhk_news_bell_path', 'media/NHK一級ニュースベル.wav'),
        ('jma_eew_path_btn', 'jma_eew_alert_sound_path', 'media/NHK緊急地震速報の音.wav'),
    ):
        btn = av.get(btn_key)
        if btn is not None:
            path_val = getattr(ac, path_attr, '') or ''
            btn.setProperty('_sound_path', path_val)
            name = os.path.basename(str(path_val or default_rel).replace(chr(92), '/'))
            btn.setToolTip(path_val or default_rel)
            avail = max(40, btn.width() - 12) if btn.width() > 0 else 120
            btn.setText(QFontMetrics(btn.font()).elidedText(name, Qt.ElideMiddle, avail))
    nhk_cb = av.get('nhk_news_bell_cb')
    if nhk_cb is not None:
        nhk_cb.setChecked(bool(getattr(ac, 'nhk_news_bell_enabled', False)))
    jma_eew_cb = av.get('jma_eew_alert_cb')
    if jma_eew_cb is not None:
        jma_eew_cb.setChecked(bool(getattr(ac, 'jma_eew_alert_sound_enabled', True)))
    for spin_key, attr, default in (
        ('nhk_repeat_spin', 'nhk_news_bell_repeat', 1),
        ('jma_eew_repeat_spin', 'jma_eew_alert_sound_repeat', 2),
    ):
        spin = av.get(spin_key)
        if spin is not None:
            try:
                spin.setValue(int(getattr(ac, attr, default) or default))
            except RuntimeError:
                pass

