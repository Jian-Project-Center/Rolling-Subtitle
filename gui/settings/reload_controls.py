#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页：从 Config 回填控件。"""
from __future__ import annotations

from config import (
    normalize_data_provider,
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDER_JIAN,
    DATA_PROVIDER_CAPQHT,
    DATA_PROVIDER_EQSC,
    CAPQHT_SHORT_TO_PARSE_FLAG,
    pancakes_master_enabled,
)
from utils.logger import get_logger
from utils.performance_presets import PERFORMANCE_MODE_CUSTOM

logger = get_logger()

def reload_controls_from_config(win):
    """将各标签页控件同步为当前 Config 中的已保存值"""
    try:
        g = win.config.gui_config
        mc = win.config.message_config
        if hasattr(win, 'display_vars') and win.display_vars:
            if 'always_on_top' in win.display_vars:
                win.display_vars['always_on_top'].setChecked(getattr(g, 'always_on_top', False))
            if 'borderless' in win.display_vars:
                win.display_vars['borderless'].setChecked(getattr(g, 'borderless', False))
            if 'background_image_path' in win.display_vars:
                _bgp = str(getattr(g, 'background_image_path', '') or '')
                win.display_vars['background_image_path'].setText(_bgp)
                _sync = getattr(win, '_sync_bg_preset_combo', None)
                if callable(_sync):
                    _sync(_bgp)
            if 'background_blur_radius' in win.display_vars:
                win.display_vars['background_blur_radius'].setValue(
                    int(getattr(g, 'background_blur_radius', 12) or 0)
                )
            if 'background_overlay_opacity' in win.display_vars:
                _ov = float(getattr(g, 'background_overlay_opacity', 0.35) or 0.0)
                win.display_vars['background_overlay_opacity'].setValue(
                    int(round(max(0.0, min(0.9, _ov)) * 100))
                )
            if 'speed' in win.display_vars:
                win.display_vars['speed'].setValue(int(round(g.text_speed * 10)))
            if 'width' in win.display_vars:
                win.display_vars['width'].setValue(int(g.window_width))
            if 'height' in win.display_vars:
                win.display_vars['height'].setValue(int(g.window_height))
            if 'opacity' in win.display_vars:
                win.display_vars['opacity'].setValue(int(round(g.opacity * 10)))
            if 'vsync_enabled' in win.display_vars:
                win.display_vars['vsync_enabled'].setChecked(g.vsync_enabled)
            if 'target_fps' in win.display_vars:
                win.display_vars['target_fps'].setValue(int(g.target_fps))
            if 'font_bold' in win.display_vars:
                win.display_vars['font_bold'].setChecked(g.font_bold)
            if 'font_italic' in win.display_vars:
                win.display_vars['font_italic'].setChecked(g.font_italic)
            if 'warning_min_display_seconds' in win.display_vars:
                # 配置存秒，控件单位为分钟（1–15）；切勿把秒数直接 setValue
                wm_sec = int(getattr(mc, 'warning_min_display_seconds', 300) or 300)
                win.display_vars['warning_min_display_seconds'].setValue(
                    max(1, min(15, wm_sec // 60))
                )
            if 'custom_text_return_seconds' in win.display_vars:
                ct_sec = int(getattr(mc, 'custom_text_return_seconds', 300) or 300)
                win.display_vars['custom_text_return_seconds'].setValue(
                    max(1, min(60, ct_sec // 60))
                )
            if 'weather_region_filter_enabled' in win.display_vars:
                win.display_vars['weather_region_filter_enabled'].setChecked(
                    bool(getattr(mc, 'weather_region_filter_enabled', False))
                )
            if 'weather_region_filter' in win.display_vars:
                win.display_vars['weather_region_filter'].setText(
                    getattr(mc, 'weather_region_filter', '') or ''
                )
            if 'weather_level_filter' in win.display_vars:
                _wl = (getattr(mc, 'weather_level_filter', 'none') or 'none').strip().lower()
                _combo = win.display_vars['weather_level_filter']
                _idx = _combo.findData(_wl)
                _combo.setCurrentIndex(_idx if _idx >= 0 else 0)
            if 'watermark_text' in win.display_vars:
                win.display_vars['watermark_text'].setText(
                    getattr(g, 'watermark_text', '') or ''
                )
            if 'watermark_font_family' in win.display_vars:
                wm_ff = getattr(g, 'watermark_font_family', '') or ''
                combo_ff = win.display_vars['watermark_font_family']
                idx_ff = combo_ff.findData(wm_ff) if wm_ff else -1
                if idx_ff >= 0:
                    combo_ff.setCurrentIndex(idx_ff)
            if 'watermark_font_auto' in win.display_vars and 'watermark_font_size' in win.display_vars:
                wm_fs = int(getattr(g, 'watermark_font_size', 0) or 0)
                auto_wm = wm_fs <= 0
                win.display_vars['watermark_font_auto'].setChecked(auto_wm)
                base_fs = int(getattr(g, 'font_size', 40) or 40)
                auto_fs = max(8, int(base_fs * 0.7))
                win.display_vars['watermark_font_size'].setValue(wm_fs if wm_fs > 0 else auto_fs)
                win.display_vars['watermark_font_size'].setEnabled(not auto_wm)
            if 'watermark_position' in win.display_vars:
                pos = getattr(g, 'watermark_position', 'diagonal') or 'diagonal'
                combo_pos = win.display_vars['watermark_position']
                idx_pos = combo_pos.findData(pos)
                if idx_pos < 0:
                    idx_pos = combo_pos.findData('diagonal')
                if idx_pos >= 0:
                    combo_pos.setCurrentIndex(idx_pos)
            if 'timezone' in win.display_vars:
                tz = getattr(g, 'timezone', 'Asia/Shanghai') or 'Asia/Shanghai'
                combo_tz = win.display_vars['timezone']
                idx_tz = combo_tz.findData(tz)
                if idx_tz >= 0:
                    combo_tz.setCurrentIndex(idx_tz)
            if 'font_size' in win.display_vars:
                fs = getattr(g, 'font_size', 40)
                combo_fs = win.display_vars['font_size']
                idx_fs = combo_fs.findData(fs)
                if idx_fs >= 0:
                    combo_fs.setCurrentIndex(idx_fs)
            if 'font_family' in win.display_vars:
                ff = getattr(g, 'font_family', '') or ''
                combo_family = win.display_vars['font_family']
                idx_family = combo_family.findData(ff) if ff else -1
                if idx_family >= 0:
                    combo_family.setCurrentIndex(idx_family)
            if 'minimize_to_tray' in win.display_vars:
                win.display_vars['minimize_to_tray'].setChecked(
                    getattr(g, 'minimize_to_tray', False)
                )
            if 'toast_notifications_enabled' in win.display_vars:
                win.display_vars['toast_notifications_enabled'].setChecked(
                    getattr(g, 'toast_notifications_enabled', False)
                )
            if 'auto_update_check_on_startup' in win.display_vars:
                win.display_vars['auto_update_check_on_startup'].setChecked(
                    getattr(g, 'auto_update_check_on_startup', True)
                )
        cb_auto = getattr(win, "auto_save_settings_cb", None)
        if cb_auto is not None:
            cb_auto.blockSignals(True)
            cb_auto.setChecked(getattr(g, "auto_save_settings", False))
            cb_auto.blockSignals(False)
        adv = getattr(win, 'advanced_vars', {}) or {}
        alert_cb = adv.get('alert_enable_cb')
        if alert_cb is not None:
            alert_cb.setChecked(bool(getattr(win.config.alert_config, 'enabled', False)))
        audio = getattr(win, 'audio_vars', {}) or {}
        if audio:
            win._refresh_audio_tab_from_config()
        if hasattr(win, 'render_vars') and win.render_vars:
            backend = getattr(g, 'render_backend', None) or (
                'opengl' if g.use_gpu_rendering else 'cpu'
            )
            if 'cpu_radio' in win.render_vars:
                win.render_vars['cpu_radio'].setChecked(backend != 'opengl')
            if 'opengl_radio' in win.render_vars:
                win.render_vars['opengl_radio'].setChecked(backend == 'opengl')
        if hasattr(win, 'performance_vars') and win.performance_vars:
            combo = win.performance_vars.get('performance_mode_combo')
            if combo is not None:
                mode = getattr(g, 'performance_mode', 'high') or 'high'
                idx = combo.findData(mode)
                if idx < 0:
                    idx = combo.findData(PERFORMANCE_MODE_CUSTOM)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
        if hasattr(win, 'source_vars'):
            for url, cb in win.source_vars.items():
                cb.setChecked(win.config.enabled_sources.get(url, True))
        if hasattr(win, "radio_provider_whews") and hasattr(win, "radio_provider_jian"):
            provider = normalize_data_provider(
                getattr(win.config, "data_provider", DATA_PROVIDER_JIAN)
            )
            if provider == DATA_PROVIDER_WHEWS:
                win.radio_provider_whews.setChecked(True)
            elif provider == DATA_PROVIDER_CAPQHT and hasattr(win, "radio_provider_capqht"):
                win.radio_provider_capqht.setChecked(True)
            elif provider == DATA_PROVIDER_EQSC and hasattr(win, "radio_provider_eqsc"):
                win.radio_provider_eqsc.setChecked(True)
            else:
                win.radio_provider_jian.setChecked(True)
        if hasattr(win, 'eqsc_login_token_entry'):
            saved_rt = (getattr(win.config.ws_config, 'eqsc_refresh_token', '') or '').strip()
            saved_lk = (getattr(win.config.ws_config, 'eqsc_login_token', '') or '').strip()
            win.eqsc_login_token_entry.setText("" if saved_rt else saved_lk)
            if hasattr(win, '_refresh_eqsc_auth_status_label'):
                win._refresh_eqsc_auth_status_label(force=True)
        if hasattr(win, 'jian_login_token_entry'):
            saved_rt = (getattr(win.config.ws_config, 'jian_refresh_token', '') or '').strip()
            saved_lk = (getattr(win.config.ws_config, 'jian_login_token', '') or '').strip()
            win.jian_login_token_entry.setText("" if saved_rt else saved_lk)
            if hasattr(win, '_refresh_jian_auth_status_label'):
                win._refresh_jian_auth_status_label(force=True)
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
        ]:
            cb = getattr(win, attr, None)
            if cb is not None:
                # 气象/台风默认关，与 MessageConfig 一致
                _def = cfg_name not in (
                    'whews_parse_weatheralarm',
                )
                cb.setChecked(getattr(mc, cfg_name, _def))
        for flag in CAPQHT_SHORT_TO_PARSE_FLAG.values():
            cb = getattr(win, f"{flag}_cb", None)
            if cb is not None:
                cb.setChecked(getattr(mc, flag, True))
        if hasattr(win, 'ali_all_parse_nied_cb'):
            win.ali_all_parse_nied_cb.setChecked(getattr(mc, 'ali_all_parse_nied', True))
        if hasattr(win, 'ali_all_parse_early_est_cb'):
            win.ali_all_parse_early_est_cb.setChecked(getattr(mc, 'ali_all_parse_early_est', True))
        if hasattr(win, 'ali_all_parse_jma_volcano_cb'):
            win.ali_all_parse_jma_volcano_cb.setChecked(getattr(mc, 'ali_all_parse_jma_volcano', True))
        if hasattr(win, 'ali_all_parse_bmkg_cb'):
            win.ali_all_parse_bmkg_cb.setChecked(getattr(mc, 'ali_all_parse_bmkg', True))
        if hasattr(win, 'ali_all_parse_cq_eew_cb'):
            win.ali_all_parse_cq_eew_cb.setChecked(getattr(mc, 'ali_all_parse_cq_eew', True))
        if hasattr(win, 'ali_all_parse_jma_tsunami_cb'):
            win.ali_all_parse_jma_tsunami_cb.setChecked(
                getattr(mc, 'ali_all_parse_jma_tsunami', True)
            )
        if hasattr(win, 'ali_all_parse_jma_special_eq_cb'):
            win.ali_all_parse_jma_special_eq_cb.setChecked(
                getattr(mc, 'ali_all_parse_jma_special_eq', True)
            )
        if hasattr(win, 'p2pquake_parse_551_cb'):
            win.p2pquake_parse_551_cb.setChecked(getattr(mc, 'p2pquake_parse_551', False))
        if hasattr(win, 'p2pquake_parse_552_cb'):
            win.p2pquake_parse_552_cb.setChecked(getattr(mc, 'p2pquake_parse_552', True))
        for attr, cfg_name, default in [
            ('eqsc_parse_jma_eew_cb', 'eqsc_parse_jma_eew', True),
            ('eqsc_parse_cea_cb', 'eqsc_parse_cea', True),
            ('eqsc_parse_cea_pr_cb', 'eqsc_parse_cea_pr', True),
            ('eqsc_parse_cwa_eew_cb', 'eqsc_parse_cwa_eew', True),
            ('eqsc_parse_jma_report_cb', 'eqsc_parse_jma_report', True),
            ('eqsc_parse_jma_tsunami_cb', 'eqsc_parse_jma_tsunami', True),
            ('eqsc_parse_cenc_cb', 'eqsc_parse_cenc', True),
            ('eqsc_parse_cenc_ir_cb', 'eqsc_parse_cenc_ir', True),
            ('eqsc_parse_cwa_cb', 'eqsc_parse_cwa', True),
            ('eqsc_parse_hko_cb', 'eqsc_parse_hko', True),
            ('eqsc_parse_usgs_cb', 'eqsc_parse_usgs', True),
            ('eqsc_parse_emsc_cb', 'eqsc_parse_emsc', True),
            ('eqsc_parse_typhoon_cb', 'eqsc_parse_typhoon', True),
            ('eqsc_parse_volcano_cb', 'eqsc_parse_volcano', False),
            ('pancakes_parse_gq_cb', 'pancakes_parse_gq', True),
        ]:
            cb = getattr(win, attr, None)
            if cb is not None:
                cb.setChecked(getattr(mc, cfg_name, default))
        if hasattr(win, "pancakes_gq_min_magnitude_spin"):
            win.pancakes_gq_min_magnitude_spin.setValue(
                float(getattr(mc, "pancakes_gq_min_magnitude", 4.5) or 0.0)
            )
        if hasattr(win, "pancakes_connect_cb"):
            win.pancakes_connect_cb.setChecked(
                pancakes_master_enabled(win.config.enabled_sources)
            )
        if hasattr(win, 'radio_custom_text') and hasattr(win, 'radio_report'):
            use_custom = getattr(mc, 'use_custom_text', False)
            win.radio_custom_text.setChecked(use_custom)
            win.radio_report.setChecked(not use_custom)
        if hasattr(win, 'show_one_alert_per_received_checkbox'):
            win.show_one_alert_per_received_checkbox.setChecked(
                bool(getattr(mc, 'show_one_alert_per_received', False))
            )
        if hasattr(win, 'custom_text_return_after_warning_checkbox'):
            win.custom_text_return_after_warning_checkbox.setChecked(
                bool(getattr(mc, 'custom_text_return_after_warning', False))
            )
        if hasattr(win, 'disable_warning_expiry_test_cb'):
            win.disable_warning_expiry_test_cb.setChecked(
                bool(getattr(mc, 'disable_warning_expiry_for_test', False))
            )
        if hasattr(win, 'custom_text_edit'):
            win.custom_text_edit.setPlainText(getattr(mc, 'custom_text', '') or '')
        if hasattr(win, 'whews_token_entry'):
            win.whews_token_entry.setText(
                getattr(win.config.ws_config, 'whews_token', '') or ''
            )
        if hasattr(win, 'http_poll_spinboxes'):
            for url, spin in win.http_poll_spinboxes.items():
                spin.setValue(max(1, int(win.config.get_http_poll_interval(url))))
        if hasattr(win, 'custom_http_poll_spinbox'):
            win.custom_http_poll_spinbox.setValue(
                max(1, int(win.config.get_http_poll_interval("__custom_http__")))
            )
        adv = getattr(win, 'advanced_vars', {}) or {}
        insecure_cb = adv.get('custom_insecure_ssl_cb')
        if insecure_cb is not None:
            insecure_cb.setChecked(
                bool(getattr(win.config, 'custom_data_source_insecure_ssl', False))
            )
        win.current_report_color = mc.report_color
        win.current_warning_color = mc.warning_color
        win.current_custom_text_color = getattr(mc, 'custom_text_color', '#01FF00')
        # 气象意向：配置已开或软标记；再按当前主源对齐勾选
        jian_w = getattr(win, "jian_parse_weather_cb", None)
        whews_w = getattr(win, "whews_parse_weatheralarm_cb", None)
        win._weather_wanted = bool(
            getattr(mc, "_weather_wanted", False)
            or (jian_w is not None and jian_w.isChecked())
            or (whews_w is not None and whews_w.isChecked())
            or bool(getattr(mc, "jian_parse_weather", False))
            or bool(getattr(mc, "whews_parse_weatheralarm", False))
        )
        if hasattr(win, "_sync_weather_checkboxes_to_provider"):
            win._sync_weather_checkboxes_to_provider()
    except Exception as e:
        logger.debug(f"刷新设置控件时部分项失败: {e}")
    finally:
        win._clear_settings_dirty()
    

