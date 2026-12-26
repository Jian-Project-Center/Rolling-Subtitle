#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置窗：按页/全量保存壳与数据源热保存。"""
from __future__ import annotations

import os

from PyQt5.QtWidgets import QMessageBox, QDialog
from PyQt5.QtCore import QTimer, Qt

from utils.logger import get_logger
from gui.qt_light_theme import show_info, show_warning, show_critical, styled_message_box
from gui.color_manager import Color48Picker

logger = get_logger()

def restore_default_and_confirm(win):
    """恢复默认数据源选中，弹窗提供「保存」与「取消」；点保存则保存并热重载。"""
    if hasattr(win, '_restore_default_selection') and hasattr(win, 'source_vars'):
        win._restore_default_selection()
        win._is_all_selected = False
        if hasattr(win, 'select_all_btn'):
            win.select_all_btn.setText("全选")
        msg = styled_message_box(win)
        msg.setWindowTitle("提示")
        msg.setIcon(QMessageBox.Information)
        msg.setText(
            "数据源已恢复为默认选中（主数据源：Jian Project）。"
            "点击「保存」将保存并立即生效。"
        )
        save_btn = msg.addButton("保存", QMessageBox.AcceptRole)
        msg.addButton("取消", QMessageBox.RejectRole)
        msg.exec_()
        if msg.clickedButton() == save_btn:
            try:
                win._save_data_source_settings()
            except Exception as e:
                logger.error(f"保存数据源默认选中失败: {e}")
                show_critical(win, "错误", f"保存失败：{e}")
    else:
        show_info(win, "提示", "当前页面无数据源选项，请切换到「数据源」标签页使用恢复默认。")
def save_current_tab_settings(win):
    """保存当前标签页的设置。"""
    idx = win.notebook.currentIndex()
    if idx in (
        getattr(win, '_appearance_tab_index', 0),
        getattr(win, '_display_tab_index', 1),
    ):
        win._save_appearance_settings()
    elif idx == getattr(win, '_audio_tab_index', 2):
        win._save_audio_settings_and_persist()
    elif idx == getattr(win, '_data_source_tab_index', 3):
        win._save_data_source_settings()
    elif idx == getattr(win, '_advanced_tab_index', 5):
        adv = getattr(win, 'advanced_vars', {}) or {}
        required = (
            'fix_radio', 'baidu_radio', 'output_file_checkbox', 'clear_log_checkbox',
            'split_date_checkbox', 'log_size_spinbox', 'custom_url_entry',
            'baidu_app_id_entry', 'baidu_secret_entry',
        )
        if all(k in adv for k in required):
            win._save_advanced_settings(
                adv['fix_radio'],
                adv['baidu_radio'],
                adv['output_file_checkbox'],
                adv['clear_log_checkbox'],
                adv['split_date_checkbox'],
                adv['log_size_spinbox'],
                adv['custom_url_entry'],
                adv['baidu_app_id_entry'],
                adv['baidu_secret_entry'],
            )
        else:
            show_warning(win, "提示", "高级设置未就绪，请稍后再试。")
    else:
        show_info(win, "提示", "当前页无可保存的设置项。")
def save_all_settings(win, show_success_message: bool = True):
    """保存全部标签页设置（单次写盘，全部热重载生效）。"""
    try:
        if hasattr(win, 'source_vars'):
            win._apply_data_source_settings_to_config()
        win._apply_appearance_settings_to_config()
        advanced_ok = win._apply_advanced_settings_to_config(
            show_url_warning=show_success_message
        )

        if not win._save_config_with_data_source_toggles():
            if show_success_message:
                show_critical(win, "错误", "配置保存失败，请检查磁盘权限后重试。")
            return False

        win._clear_settings_dirty()
        win.config._notify_config_changed()

        if show_success_message:
            hint = ""
            if not advanced_ok:
                hint = "\n部分高级设置未写入（请检查日志配置）。"
            show_info(win, "成功", f"所有设置已保存！{hint}\n设置已立即生效，无需重启。")
        logger.debug("所有设置已保存（save_all）")
        return True
    except Exception as e:
        logger.error(f"保存设置失败: {e}")
        if show_success_message:
            show_critical(win, "错误", f"保存设置失败: {e}")
        return False
def on_auto_update_check_clicked(win):
    """手动触发软件更新检查（成功则退出以应用更新）。"""
    try:
        from utils.app_update_check import run_interactive_update_check
        if run_interactive_update_check(win, win.config):
            os._exit(0)
    except Exception as e:
        logger.error(f"检查更新失败: {e}")
        show_critical(win, "错误", str(e))
def get_data_source_restart_snapshot(win):
    """采集数据源连接/解析开关快照，用于保存前后判断是否需要重启。"""
    from utils.performance_presets import _data_source_snapshot
    return _data_source_snapshot(win.config)
def save_config_with_data_source_toggles(win):
    """保存配置前同步数据源连接开关，防止跨标签页保存把旧开关写回文件。"""
    win._sync_data_source_connection_switches_to_config()
    return bool(win.config.save_config())
def save_data_source_settings(win):
    """保存数据源设置并热重载。"""
    try:
        win._apply_data_source_settings_to_config()
        logger.info(
            f"已更新ws_urls，包含{len(win.config.ws_urls)}个WebSocket数据源: {win.config.ws_urls}"
        )

        if not win._save_config_with_data_source_toggles():
            show_critical(win, "错误", "数据源设置保存失败")
            return

        win._clear_settings_dirty()
        win.config._notify_config_changed()
        logger.debug("数据源设置已保存")
        show_info(
            win,
            "成功",
            "数据源设置已保存！\n设置已立即生效，无需重启程序。",
        )
        return
        
    except Exception as e:
        logger.error(f"保存数据源设置失败: {e}")
        show_critical(win, "错误", f"保存设置失败: {e}")
def open_color_picker(win, color_type: str):
    """
    打开颜色选择器
    
    Args:
        color_type: 颜色类型，'report'、'warning' 或 'custom_text'
    """
    try:
        if color_type == 'report':
            initial_color = win.current_report_color
            default_color = '#00FFFF'  # 默认青色
        elif color_type == 'warning':
            initial_color = win.current_warning_color
            default_color = '#FF0000'  # 默认红色
        elif color_type == 'custom_text':
            initial_color = win.current_custom_text_color
            default_color = '#01FF00'  # 默认绿色
        else:
            logger.error(f"未知的颜色类型: {color_type}")
            return
        
        # 创建颜色选择器对话框
        color_picker = Color48Picker(initial_color, default_color, win)
        color_picker.colorSelected.connect(lambda color: win._on_color_selected(color_type, color))
        
        # 显示对话框
        if color_picker.exec_() == QDialog.Accepted:
            # 颜色已在信号中处理
            pass
            
    except Exception as e:
        logger.error(f"打开颜色选择器失败: {e}")
        show_critical(win, "错误", f"打开颜色选择器失败: {e}")
def save_render_settings(win):
    """保存渲染方式设置（仅渲染方式页使用）"""
    try:
        render_required = ('cpu_radio', 'opengl_radio')
        if not all(k in win.render_vars for k in render_required):
            logger.warning("渲染设置未就绪，请先打开「外观」或「显示」页")
            return
        if win.render_vars['opengl_radio'].isChecked():
            new_backend = "opengl"
        else:
            new_backend = "cpu"
        win.config.gui_config.render_backend = new_backend
        win.config.gui_config.use_gpu_rendering = (new_backend != "cpu")
        win._mark_performance_mode_custom()
        win._save_config_with_data_source_toggles()
        win.config._notify_config_changed()
        show_info(win, "成功", "渲染方式已保存！\n设置已立即生效，无需重启程序。")
        logger.debug("渲染方式已保存（热更新）")
    except Exception as e:
        logger.error(f"保存渲染方式失败: {e}")
        show_critical(win, "错误", f"保存设置失败: {e}")
def save_color_settings(win):
    """保存字体颜色设置"""
    try:
        # 更新颜色配置
        win.config.message_config.report_color = win.current_report_color
        win.config.message_config.warning_color = win.current_warning_color
        win.config.message_config.custom_text_color = win.current_custom_text_color
        
        # 保存到文件
        win._save_config_with_data_source_toggles()
        
        # 通知主窗口更新（热更新，立即生效）
        win.config._notify_config_changed()
        
        show_info(win, "成功", "字体颜色设置已保存！\n设置已立即生效，无需重启程序。")
        logger.debug("字体颜色设置已保存（热更新）")
        
    except Exception as e:
        logger.error(f"保存字体颜色设置失败: {e}")
        show_critical(win, "错误", f"保存设置失败: {e}")
def on_custom_text_return_after_warning_toggled(win, checked: bool, minutes_spin):
    """勾选「预警后限时显示速报再回自定义（beta版）」时弹出二次确认；取消则恢复未勾选。"""
    minutes_spin.setEnabled(checked)
    if not checked:
        return
    warning_text = (
        "功能仅为 Beta 测试版本，仅供测试与评估使用，不建议在直播场景中使用；"
        "开发者不提供任何明示或默示的适用性、稳定性保证，由此产生的一切后果及相关责任均由用户自行承担！"
    )
    msg = styled_message_box(win)
    msg.setWindowTitle("请确认")
    msg.setTextFormat(Qt.RichText)
    msg.setText(
        f'<p style="font-weight: bold; color: #000000;">{warning_text}</p>'
    )
    msg.setIcon(QMessageBox.Warning)
    confirm_btn = msg.addButton("确认", QMessageBox.AcceptRole)
    cancel_btn = msg.addButton("取消", QMessageBox.RejectRole)
    msg.setDefaultButton(cancel_btn)
    msg.exec_()
    if msg.clickedButton() != confirm_btn:
        win.custom_text_return_after_warning_checkbox.blockSignals(True)
        win.custom_text_return_after_warning_checkbox.setChecked(False)
        win.custom_text_return_after_warning_checkbox.blockSignals(False)
        minutes_spin.setEnabled(False)
def update_weather_image(win, weather_data: Dict[str, Any]):
    """
    更新气象预警图片显示（已移除，不再在设置页面显示）
    
    Args:
        weather_data: 气象预警数据字典
    """
    # 不再在设置页面显示气象预警图片
    pass
def on_cancel_clicked(win):
    """取消：从磁盘重新加载配置并刷新控件，避免未保存的修改残留"""
    try:
        win.config.load_config()
        win._reload_controls_from_config()
    except Exception as e:
        logger.error(f"取消时恢复配置失败: {e}")
    win.reject()
def close_event(win, event):
    """关闭前提示未保存修改；启用自动保存时直接写盘。"""
    if getattr(win, "_settings_dirty", False) and win._is_auto_save_enabled():
        if win._save_all_settings(show_success_message=False):
            win._settings_dirty = False
            QDialog.closeEvent(win, event)
            return
    if not getattr(win, "_settings_dirty", False):
        QDialog.closeEvent(win, event)
        return
    msg = styled_message_box(win)
    msg.setWindowTitle("未保存的修改")
    msg.setText("有未保存的设置，是否在关闭前保存？")
    msg.setIcon(QMessageBox.Question)
    save_btn = msg.addButton("保存", QMessageBox.AcceptRole)
    discard_btn = msg.addButton("不保存", QMessageBox.DestructiveRole)
    msg.addButton("取消", QMessageBox.RejectRole)
    msg.exec_()
    clicked = msg.clickedButton()
    if clicked == save_btn:
        if win._save_all_settings(show_success_message=False):
            win._settings_dirty = False
            QDialog.closeEvent(win, event)
        else:
            event.ignore()
    elif clicked == discard_btn:
        win._settings_dirty = False
        QDialog.closeEvent(win, event)
    else:
        event.ignore()
def show_event(win, event):
    """窗口显示时的事件处理，确保窗口不超出屏幕"""
    # 自由函数里不能用 super()（无 __class__ cell），须显式调 QDialog
    QDialog.showEvent(win, event)
    # 在显示后再次调整窗口位置和大小，确保不超出屏幕
    win._adjust_window_to_screen()
    if win.notebook.currentIndex() == win._data_source_tab_index:
        if not win._status_refresh_timer.isActive():
            win._status_refresh_timer.start()
        win._update_parse_status_labels()
        win._sync_whews_cea_auth_status_label()
        win._sync_eqsc_auth_status_label()
    elif win.notebook.currentIndex() == win._data_source_status_tab_index:
        if not win._status_refresh_timer.isActive():
            win._status_refresh_timer.start()
        win._update_data_source_health_table()
def hide_event(win, event):
    """窗口隐藏或关闭时停止自定义数据源状态刷新定时器"""
    win._status_refresh_timer.stop()
    win._custom_source_status_timer.stop()
    QDialog.hideEvent(win, event)
