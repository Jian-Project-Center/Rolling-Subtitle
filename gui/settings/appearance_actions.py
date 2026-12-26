#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页：外观/显示相关动作（颜色、背景图、性能预设）。"""
from __future__ import annotations

from typing import Any, Optional, Tuple

from PyQt5.QtWidgets import QFileDialog, QMessageBox
from PyQt5.QtGui import QColor

from utils.logger import get_logger
from utils.performance_presets import (
    PERFORMANCE_MODE_CUSTOM,
    PERFORMANCE_MODE_EXTREME,
    PERFORMANCE_MODE_HIGH,
    PERFORMANCE_MODE_MEDIUM,
    PERFORMANCE_MODE_LABELS,
    PERFORMANCE_MODES,
)
from gui.qt_light_theme import show_info, show_warning, show_critical
from gui.image_crop_dialog import ImageCropDialog
from gui.settings.ui_chrome import _set_widget_style

logger = get_logger()

def on_color_selected(win, color_type: str, color: str):
    """
    颜色选择回调
    
    Args:
        color_type: 颜色类型，'report' 或 'warning'
        color: 选中的颜色值（十六进制格式）
    """
    try:
        color_upper = color.upper()
        
        if color_type == 'report':
            win.current_report_color = color_upper
            _set_widget_style(win.report_color_preview, 
                f"background-color: {color_upper}; "
                "border: 1px solid #000; "
                "border-radius: 3px;"
            )
            win.report_color_label.setText(color_upper)
        elif color_type == 'warning':
            win.current_warning_color = color_upper
            _set_widget_style(win.warning_color_preview, 
                f"background-color: {color_upper}; "
                "border: 1px solid #000; "
                "border-radius: 3px;"
            )
            win.warning_color_label.setText(color_upper)
        elif color_type == 'custom_text':
            win.current_custom_text_color = color_upper
            _set_widget_style(win.custom_text_color_preview, 
                f"background-color: {color_upper}; "
                "border: 1px solid #000; "
                "border-radius: 3px;"
            )
            win.custom_text_color_label.setText(color_upper)
        
        logger.debug(f"颜色已选择: {color_type} -> {color_upper}")
        
    except Exception as e:
        logger.error(f"处理颜色选择失败: {e}")
    

def reset_color(win, color_type: str):
    """
    恢复默认颜色
    
    Args:
        color_type: 颜色类型，'report'、'warning' 或 'custom_text'
    """
    try:
        if color_type == 'report':
            default_color = '#00FFFF'  # 默认青色
            win.current_report_color = default_color
            _set_widget_style(win.report_color_preview, 
                f"background-color: {default_color}; "
                "border: 1px solid #000; "
                "border-radius: 3px;"
            )
            win.report_color_label.setText(default_color)
        elif color_type == 'warning':
            default_color = '#FF0000'  # 默认红色
            win.current_warning_color = default_color
            _set_widget_style(win.warning_color_preview, 
                f"background-color: {default_color}; "
                "border: 1px solid #000; "
                "border-radius: 3px;"
            )
            win.warning_color_label.setText(default_color)
        elif color_type == 'custom_text':
            default_color = '#01FF00'  # 默认绿色
            win.current_custom_text_color = default_color
            _set_widget_style(win.custom_text_color_preview, 
                f"background-color: {default_color}; "
                "border: 1px solid #000; "
                "border-radius: 3px;"
            )
            win.custom_text_color_label.setText(default_color)
        
        logger.debug(f"颜色已恢复默认: {color_type} -> {default_color}")
        
    except Exception as e:
        logger.error(f"恢复默认颜色失败: {e}")
    

def subtitle_window_size_for_crop(win):
    """
    裁切目标尺寸：绑定当前字幕窗口。
    优先设置页宽高（可能尚未应用），其次主窗口实时尺寸，最后配置值。
    """
    aw = ah = 0
    # 1) 设置页上的窗口宽高
    try:
        dv = getattr(win, "display_vars", {}) or {}
        for wkey in ("width", "window_width"):
            if wkey in dv:
                aw = int(dv[wkey].value())
                break
        for hkey in ("height", "window_height"):
            if hkey in dv:
                ah = int(dv[hkey].value())
                break
    except Exception:
        aw = ah = 0
    # 2) 主窗口实时尺寸（用户拖拽改过后最准）
    if aw < 50 or ah < 20:
        try:
            parent = win.parent()
            if parent is not None:
                pw, ph = int(parent.width()), int(parent.height())
                if pw >= 50 and ph >= 20:
                    aw, ah = pw, ph
        except Exception:
            pass
    # 3) 配置兜底
    if aw < 50 or ah < 20:
        try:
            aw = int(getattr(win.config.gui_config, "window_width", 1000) or 1000)
            ah = int(getattr(win.config.gui_config, "window_height", 100) or 100)
        except (TypeError, ValueError):
            aw, ah = 1000, 100
    aw = max(50, min(20000, int(aw)))
    ah = max(20, min(5000, int(ah)))
    return aw, ah


def store_background_image(win, src_path: str = "", qimage=None, keep_source: bool = False, ) -> str:
    """
    将用户选择/裁切后的背景图写入 AppData/subtitl/backgrounds/。
    - qimage：裁切后的展示图，存为 custom_bg.png
    - src_path：上传原图，另存为 custom_bg_source.* 供再次裁切
    - keep_source=True：仅更新展示图，不改动原图缓存
    """
    try:
        import shutil
        from pathlib import Path
        from PyQt5.QtGui import QImage

        bg_dir = win._backgrounds_dir()
        bg_dir.mkdir(parents=True, exist_ok=True)

        if src_path and not keep_source:
            src = Path(src_path)
            if src.is_file():
                ext = src.suffix.lower() or ".png"
                if ext not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
                    ext = ".png"
                for old in bg_dir.glob("custom_bg_source.*"):
                    try:
                        old.unlink()
                    except OSError:
                        pass
                shutil.copy2(str(src), str(bg_dir / f"custom_bg_source{ext}"))

        if qimage is not None and isinstance(qimage, QImage) and not qimage.isNull():
            dest_name = "custom_bg.png"
            dest = bg_dir / dest_name
            for old in bg_dir.glob("custom_bg.*"):
                # 勿误删 custom_bg_source.*
                if old.stem != "custom_bg" or old.name == dest_name:
                    continue
                try:
                    old.unlink()
                except OSError:
                    pass
            if not qimage.save(str(dest), "PNG"):
                show_critical(win, "错误", "保存裁切后的背景图失败")
                return ""
            logger.info(f"已保存自定义背景(裁切): {dest}")
            return dest_name

        src = Path(src_path or "")
        if not src.is_file():
            show_critical(win, "错误", "所选文件不存在")
            return ""
        ext = src.suffix.lower() or ".png"
        if ext not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
            ext = ".png"
        dest_name = f"custom_bg{ext}"
        dest = bg_dir / dest_name
        for old in bg_dir.glob("custom_bg.*"):
            if old.stem != "custom_bg" or old.name == dest_name:
                continue
            try:
                old.unlink()
            except OSError:
                pass
        shutil.copy2(str(src), str(dest))
        logger.info(f"已保存自定义背景: {dest}")
        return dest_name
    except Exception as e:
        logger.error(f"保存背景图失败: {e}")
        show_critical(win, "错误", f"保存背景图失败: {e}")
        return ""


def apply_performance_preset(win) -> None:
    """应用所选低/中/高/极致性能模式。"""
    perf = getattr(win, 'performance_vars', {}) or {}
    combo = perf.get('performance_mode_combo')
    if combo is None:
        return
    mode = combo.currentData()
    if mode in (None, PERFORMANCE_MODE_CUSTOM):
        show_info(
            win,
            "提示",
            "请在下拉框中选择「低性能模式」「中性能模式」「高性能模式」或「极致模式」后再点击应用。",
        )
        return
    if mode == PERFORMANCE_MODE_EXTREME:
        hint = performance_mode_budget_hint(PERFORMANCE_MODE_EXTREME)
        msg = styled_message_box(win)
        msg.setWindowTitle("开启极致模式")
        msg.setIcon(QMessageBox.Warning)
        msg.setText(
            "极致模式将显著提高 CPU 与内存占用，以换取最佳渲染与数据处理能力。"
        )
        msg.setInformativeText(
            f"目标资源上限：{hint}。\n\n"
            "若本机配置较低，可能出现卡顿或内存不足。是否继续开启？"
        )
        confirm_btn = msg.addButton("开启极致模式", QMessageBox.AcceptRole)
        msg.addButton("取消", QMessageBox.RejectRole)
        msg.exec_()
        if msg.clickedButton() != confirm_btn:
            return
    try:
        result = win.config.apply_performance_preset(mode)
        win._reload_controls_from_config()
        win._save_config_with_data_source_toggles()
        win.config._notify_config_changed()
        label = PERFORMANCE_MODE_LABELS.get(mode, mode)
        show_info(
            win,
            "成功",
            f"已应用{label}，相关设置已保存并立即生效。",
        )
        logger.info(
            "用户已应用性能模式: %s (render_changed=%s, sources_changed=%s)",
            mode,
            result.get("render_backend_changed"),
            result.get("sources_changed"),
        )
    except Exception as e:
        logger.error(f"应用性能模式失败: {e}", exc_info=True)
        show_critical(win, "错误", f"应用性能模式失败：{e}")

