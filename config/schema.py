#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配置 dataclass 结构。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Any, Optional, Tuple

from utils.logger import get_logger

from config.app_meta import AUTO_UPDATE_MANIFEST_URL_DEFAULT
from config.constants import (
    JIAN_ENDPOINT_MODE_AUTO,
    WHEWS_ENDPOINT_MODE_AUTO,
    WHEWS_HOST_PRIMARY,
    normalize_jian_endpoint_mode,
    normalize_whews_endpoint_mode,
)

logger = get_logger()

@dataclass
class GUIConfig:
    """GUI配置类"""
    font_size: int = 40
    font_family: str = "SimSun"
    font_bold: bool = False
    font_italic: bool = False
    text_speed: float = 4.0
    bg_color: str = 'black'
    info_color: str = '#01FF00'
    opacity: float = 1.0
    window_width: int = 1000
    window_height: int = 100
    # 主窗口位置：均为 -1 表示从未保存，启动时居中；否则为上次关闭时的坐标（支持多屏负坐标）
    window_x: int = -1
    window_y: int = -1
    resizable: bool = True
    vsync_enabled: bool = True  # 垂直同步开关
    target_fps: int = 60  # 默认对齐高性能预设；低/中档应用预设时为 30
    timezone: str = "Asia/Shanghai"  # 显示时区（IANA 名称），默认北京时间
    last_seen_changelog_version: str = ""  # 上次已读的更新说明版本，用于弹窗仅展示一次
    use_gpu_rendering: bool = False  # True=GPU 渲染，False=CPU(软件) 渲染，与 render_backend 同步
    render_backend: str = "cpu"  # "cpu" | "opengl"，默认 cpu
    always_on_top: bool = False  # 窗口置顶
    borderless: bool = False  # 无边框模式（FramelessWindowHint）
    # 自定义背景图：存 AppData/subtitl/backgrounds/ 下文件名或绝对路径；空=纯色 bg_color
    background_image_path: str = ""
    background_blur_radius: int = 12  # 毛玻璃模糊半径，0=关闭
    background_overlay_opacity: float = 0.35  # 背景半透明遮罩（保证字幕可读）
    watermark_text: str = ""  # 背景水印文字，空则不显示
    watermark_angle: str = "horizontal"  # 水印方向："horizontal" 横向，"45" 斜向45度
    watermark_font_family: str = ""  # 水印字体族名，空表示跟随主字体
    watermark_font_size: int = 0  # 水印字体大小，0 表示自动（按主字体比例）
    watermark_position: str = "diagonal"  # 水印位置: diagonal | top_left | top_right | bottom_left | bottom_right
    # 自动更新（仅 PyInstaller 打包 exe 生效；启动时拉取清单比对 APP_VERSION）
    auto_update_check_on_startup: bool = True
    auto_update_upgrade_only: bool = True  # True：仅当服务器版本高于本地时更新；False：版本不一致即更新（含降级）
    auto_update_manifest_url: str = AUTO_UPDATE_MANIFEST_URL_DEFAULT
    auto_update_timeout_seconds: int = 15
    auto_update_package_kind: str = "installer"  # installer | zip（zip 为便携 onedir 目录结构）
    # 启动时「发现新版本」弹窗用户点否后记录的服务器版本，避免同版本每次启动反复询问
    last_dismissed_update_offer_version: str = ""
    minimize_to_tray: bool = False
    toast_notifications_enabled: bool = False
    performance_mode: str = "high"  # low | medium | high | extreme | custom
    image_cache_max: int = 16  # 图片纹理缓存上限（气象/沙滩球等）
    text_texture_cache_max: int = 10  # 文本纹理缓存上限
    opengl_msaa_samples: int = 0  # OpenGL 多重采样（0/2/4）；0 更省显存/内存
    auto_save_settings: bool = False  # Auto-save settings window changes to disk

    def validate(self) -> bool:
        """验证配置有效性"""
        try:
            assert 10 <= self.font_size <= 100, "字体大小必须在10-100之间"
            assert 0.1 <= self.text_speed <= 20.0, "滚动速度必须在0.1-20.0之间"
            assert 0.1 <= self.opacity <= 1.0, "不透明度必须在0.1-1.0之间"
            # 窗口尺寸不受系统分辨率限制，允许超出屏幕；仅做合理范围校验
            assert 800 <= self.window_width <= 20000, "窗口宽度必须在800-20000之间"
            assert 100 <= self.window_height <= 5000, "窗口高度必须在100-5000之间"
            wx = getattr(self, "window_x", -1)
            wy = getattr(self, "window_y", -1)
            for name, v in (("window_x", wx), ("window_y", wy)):
                if v != -1 and not (-32768 <= v <= 32767):
                    logger.warning(f"{name}={v} 超出范围，重置为 -1")
                    setattr(self, name, -1)
            if (getattr(self, "window_x", -1) == -1) != (getattr(self, "window_y", -1) == -1):
                self.window_x, self.window_y = -1, -1
            assert 1 <= self.target_fps <= 240, "目标帧率必须在1-240之间"
            assert self.render_backend in ("cpu", "opengl"), "render_backend 必须为 cpu 或 opengl"
            from utils.performance_presets import normalize_performance_mode

            pm = normalize_performance_mode(getattr(self, "performance_mode", "high"))
            self.performance_mode = pm
            self.borderless = bool(getattr(self, "borderless", False))
            try:
                br = int(getattr(self, "background_blur_radius", 12) or 0)
                self.background_blur_radius = max(0, min(40, br))
            except (TypeError, ValueError):
                self.background_blur_radius = 12
            try:
                msaa = int(getattr(self, "opengl_msaa_samples", 0) or 0)
                if msaa not in (0, 2, 4, 8):
                    msaa = 0
                self.opengl_msaa_samples = msaa
            except (TypeError, ValueError):
                self.opengl_msaa_samples = 0
            try:
                ic = int(getattr(self, "image_cache_max", 16) or 16)
                self.image_cache_max = max(4, min(32, ic))
            except (TypeError, ValueError):
                self.image_cache_max = 16
            try:
                tc = int(getattr(self, "text_texture_cache_max", 10) or 10)
                self.text_texture_cache_max = max(4, min(24, tc))
            except (TypeError, ValueError):
                self.text_texture_cache_max = 10
            try:
                ov = float(getattr(self, "background_overlay_opacity", 0.35) or 0.0)
                self.background_overlay_opacity = max(0.0, min(0.9, ov))
            except (TypeError, ValueError):
                self.background_overlay_opacity = 0.35
            self.background_image_path = str(getattr(self, "background_image_path", "") or "").strip()
            if getattr(self, 'watermark_angle', 'horizontal') not in ("horizontal", "45"):
                self.watermark_angle = "horizontal"
            try:
                if getattr(self, 'watermark_font_size', 0) < 0:
                    self.watermark_font_size = 0
            except Exception:
                self.watermark_font_size = 0
            allowed_positions = {"diagonal", "top_left", "top_right", "bottom_left", "bottom_right"}
            if getattr(self, 'watermark_position', 'diagonal') not in allowed_positions:
                self.watermark_position = "diagonal"
            if getattr(self, 'auto_update_package_kind', 'installer') not in ('installer', 'zip'):
                self.auto_update_package_kind = 'installer'
            try:
                tout = int(getattr(self, 'auto_update_timeout_seconds', 15))
                if tout < 5 or tout > 120:
                    self.auto_update_timeout_seconds = 15
            except (TypeError, ValueError):
                self.auto_update_timeout_seconds = 15
            mu = (getattr(self, 'auto_update_manifest_url', '') or '').strip()
            # 旧自建站清单地址迁移到 Gitee 仓库 raw
            if (not mu) or ('sismotide.top/rolling-update/manifest.json' in mu.lower()):
                self.auto_update_manifest_url = AUTO_UPDATE_MANIFEST_URL_DEFAULT
            elif len(mu) > 2048:
                self.auto_update_manifest_url = mu[:2048]
            else:
                self.auto_update_manifest_url = mu
            return True
        except AssertionError as e:
            logger.error(f"GUI配置验证失败: {e}")
            return False

@dataclass
class MessageConfig:
    """消息处理配置"""
    max_message_length: int = 0  # 兼容旧配置；字幕/TTS 已不再按此截断
    display_duration: int = 0
    # 预警无活动时长（秒）：自最后一次收到该事件更新报起，超过此时长且无更新则视为过期（默认 10 分钟）
    max_warning_inactivity_time: int = 600
    # 预警按发震时间的有效期（秒）：超过此时长的预警入队时丢弃、展示时移除，默认 5 分钟
    warning_shock_validity_seconds: int = 300
    # Wolfx JMA 预警的发震时间有效期（秒），默认 5 分钟
    warning_shock_validity_seconds_nied: int = 300
    # Wolfx 四川地震局预警的发震时间有效期（秒），默认 10 分钟
    warning_shock_validity_seconds_early_est: int = 600
    # 预警最少展示宽限（秒）：发震已过期后，已上屏预警最多再保留此时长；
    # 实际宽限还会被发震有效期窗口夹紧，默认 5 分钟
    warning_min_display_seconds: int = 300
    # 测试用：为 True 时跳过发震时间窗口与「展示满最少时长即移除」等过期判定（勿在生产长期开启）
    disable_warning_expiry_for_test: bool = False
    max_report_inactivity_time: int = 300
    max_other_inactivity_time: int = 300
    # 主线程消息队列与展示缓冲区容量（字幕场景无需过大缓冲）
    message_queue_maxsize: int = 100
    message_buffer_max_size: int = 40
    no_activity_message: str = '系统运行中，等待最新地震信息...'
    custom_text: str = '系统运行中，等待最新地震信息...'
    use_custom_text: bool = False  # True=自定义文本模式(与地震速报二选一)，False=地震速报模式
    # Wolfx 聚合源 (ws-api.wolfx.jp/all_eew)：勾选则解析对应子源，不勾选则不解析
    ali_all_parse_nied: bool = True         # 解析 JMA 緊急地震速報
    ali_all_parse_early_est: bool = True    # 解析 四川省地震局预警
    ali_all_parse_jma_volcano: bool = True  # 解析 福建省地震局预警
    ali_all_parse_bmkg: bool = True         # 解析 中国地震台网地震预警
    ali_all_parse_cq_eew: bool = True       # 解析 重庆市地震局预警
    ali_all_parse_jma_tsunami: bool = True  # 解析 JMA 海啸信息
    ali_all_parse_jma_special_eq: bool = True  # 解析南海海槽/北海道三陆情报
    # EQSC（equake.top）全局辅助源：勾选则解析对应类型
    eqsc_parse_jma_eew: bool = True
    eqsc_parse_cea: bool = True
    eqsc_parse_cea_pr: bool = True
    eqsc_parse_cwa_eew: bool = True
    eqsc_parse_jma_report: bool = True
    eqsc_parse_jma_tsunami: bool = True
    eqsc_parse_cenc: bool = True
    eqsc_parse_cenc_ir: bool = True
    eqsc_parse_cwa: bool = True
    eqsc_parse_hko: bool = True
    eqsc_parse_usgs: bool = True
    eqsc_parse_emsc: bool = True
    eqsc_parse_typhoon: bool = True
    eqsc_parse_volcano: bool = False  # 数据量大，默认关闭
    warning_color: str = '#FF0000'  # 红色
    report_color: str = '#00FFFF'  # 青色
    custom_text_color: str = '#01FF00'  # 自定义文本颜色（绿色，与默认颜色一致）
    default_color: str = '#01FF00'
    weather_warning_color: str = '#FFF500'
    # 收到预警更新报立即切换：开启则同事件更新报立即打断并替换，否则仅后台替换；默认关闭
    show_one_alert_per_received: bool = False
    # 强制单行：将数据源中的换行符替换为空格，保证滚动字幕单行显示；默认开启
    force_single_line: bool = True
    # 预警后限时显示速报再回自定义：仅在「自定义文本」模式下生效；速报连续显示 custom_text_return_seconds 秒后自动恢复为仅显示自定义文本
    custom_text_return_after_warning: bool = False
    custom_text_return_seconds: int = 300  # 限时秒数，默认 5 分钟；仅当 custom_text_return_after_warning 为 True 时生效
    # 中国经验烈度与有感/强有感红屏流程
    enable_china_intensity: bool = False  # 是否启用中国预估烈度算法
    enable_felt_alert_flow: bool = False  # 有感地震是否启用红屏提示
    enable_strong_felt_alert_flow: bool = True  # 强有感地震是否启用红屏提示
    felt_alert_stage1_ms: int = 1500  # 有感阶段一时长
    felt_alert_stage2_ms: int = 2500  # 有感阶段二时长
    strong_felt_stage1_ms: int = 1500  # 强有感阶段一时长
    strong_felt_stage2_ms: int = 2500  # 强有感阶段二时长
    alert_flash_interval_ms: int = 400  # 红色背景闪烁间隔
    # 无界科技（WHEWS）子源解析开关
    whews_parse_jma_eew: bool = True
    whews_parse_jma: bool = True  # WeJet /ws/jma 地震情报（与紧急地震速报分开）
    whews_parse_cwa_eew: bool = True
    whews_parse_sa_eew: bool = True
    whews_parse_cea: bool = True  # WeJet CEA 国家级预警（经 /ws/all）
    whews_parse_cea_pr: bool = True  # WeJet CEA 省级预警（经 /ws/all）
    whews_parse_cenc: bool = True
    whews_parse_cwa: bool = True
    whews_parse_hko: bool = True
    whews_parse_usgs: bool = True
    whews_parse_emsc: bool = True
    whews_parse_bcsf: bool = True
    whews_parse_gfz: bool = True
    whews_parse_usp: bool = True
    whews_parse_kma: bool = True
    whews_parse_bmkg: bool = True
    whews_parse_geonet: bool = True
    whews_parse_tmd: bool = True
    whews_parse_ingv: bool = True
    whews_parse_mmd: bool = True
    whews_parse_kma_eew: bool = True
    whews_parse_beijing: bool = True
    whews_parse_yunnan: bool = True
    whews_parse_ningxia: bool = True
    whews_parse_fujian: bool = True
    whews_parse_jma_volcano: bool = True  # 无界科技 source=va 火山情报
    whews_parse_tsunami: bool = True
    whews_parse_weatheralarm: bool = False  # 与 jian_parse_weather 互斥，默认关
    whews_parse_phivolcs: bool = True
    whews_parse_ga: bool = True
    whews_parse_ntwc: bool = True
    whews_parse_ptwc: bool = True
    whews_parse_incois: bool = True
    whews_parse_jma_tsunami: bool = True
    whews_parse_cwa_tsunami: bool = True
    whews_parse_early_est: bool = True
    whews_parse_cmt_usgs: bool = True
    whews_parse_cmt_emsc: bool = True
    whews_parse_cmt_cenc: bool = True
    whews_parse_cmt_ingv: bool = True
    whews_parse_gsras: bool = True
    whews_parse_ipma: bool = True
    whews_parse_afad: bool = True
    whews_parse_noa: bool = True
    whews_parse_nepal: bool = True
    whews_parse_cenc_int: bool = True
    whews_parse_cmt_gfz: bool = True
    whews_parse_funvisis: bool = True
    whews_parse_cheji: bool = True
    whews_parse_nea: bool = True
    # Jian Project 子源解析开关（主提供者 api.sismotide.top/all）
    jian_parse_cea: bool = True
    jian_parse_cea_pr: bool = True
    jian_parse_cwa_eew: bool = True
    jian_parse_jma_eew: bool = True
    jian_parse_sa: bool = True
    jian_parse_kma_eew: bool = True
    jian_parse_early_est: bool = True
    jian_parse_weather: bool = True
    jian_parse_nmefc_tsunami: bool = True
    jian_parse_cwa_tsunami: bool = True
    jian_parse_jma_tsunami: bool = True
    jian_parse_jma_volcano: bool = True
    jian_parse_usgs_tsunami: bool = True
    jian_parse_cenc: bool = True
    jian_parse_ningxia: bool = True
    jian_parse_yunnan: bool = True
    jian_parse_shanxi: bool = True
    jian_parse_beijing: bool = True
    jian_parse_cwa: bool = True
    jian_parse_jma: bool = True  # Jian /jma 地震情报（与 jma-eew 分开）
    jian_parse_hko: bool = True
    jian_parse_kma: bool = True
    jian_parse_tmd: bool = True
    jian_parse_mmd: bool = True
    jian_parse_bmkg: bool = True
    jian_parse_geonet: bool = True
    jian_parse_usgs: bool = True
    jian_parse_emsc: bool = True
    jian_parse_gfz: bool = True
    jian_parse_bcsf: bool = True
    jian_parse_ingv: bool = True
    jian_parse_usp: bool = True
    jian_parse_afad: bool = True
    jian_parse_ga: bool = True
    # CAPQHT 子源解析开关
    capqht_parse_cea: bool = True
    capqht_parse_cea_pr: bool = True
    capqht_parse_cwa_eew: bool = True
    capqht_parse_jma_eew: bool = True
    capqht_parse_shakealert: bool = True
    capqht_parse_kma_eew: bool = True
    capqht_parse_early_est: bool = True
    capqht_parse_icl: bool = True
    capqht_parse_sasmex_warning: bool = True
    capqht_parse_nmefc_tsunami: bool = True
    capqht_parse_jma_tsunami: bool = True
    capqht_parse_noaa_tsunami: bool = True
    capqht_parse_gdacs_tsunami: bool = True
    capqht_parse_cenc: bool = True
    capqht_parse_cwa_report: bool = True
    capqht_parse_jma_report: bool = True
    capqht_parse_kma_report: bool = True
    capqht_parse_hko: bool = True
    capqht_parse_usgs: bool = True
    capqht_parse_emsc: bool = True
    capqht_parse_gfz: bool = True
    capqht_parse_bcsf: bool = True
    capqht_parse_bmkg: bool = True
    capqht_parse_bmkg_intensity: bool = True
    capqht_parse_geonet: bool = True
    capqht_parse_geonet_dyfi: bool = True
    capqht_parse_geonet_intensity: bool = True
    capqht_parse_tmd: bool = True
    capqht_parse_phivolcs: bool = True
    capqht_parse_usp: bool = True
    capqht_parse_funvisis: bool = True
    capqht_parse_cenais: bool = True
    capqht_parse_jma_lpgm: bool = True
    capqht_parse_palert_eq: bool = True
    capqht_parse_sasmex_city: bool = True
    capqht_parse_sasmex_report: bool = True
    # P2PQuake WSS：同一连接下按 code 分别控制是否解析（551 地震情報 / 552 津波予報）
    p2pquake_parse_551: bool = False  # 与主源 JMA 情报互斥；默认关，优先主源
    p2pquake_parse_552: bool = True
    # PancakesAPI（/api/v1/alert/ws/all）：按子源分别控制是否解析
    pancakes_parse_gq: bool = True
    # GlobalQuake 专用震级阈值（0 表示不限制；与全局 min_report_magnitude 独立）
    pancakes_gq_min_magnitude: float = 4.5
    # 速报震级过滤（0 表示不限制）
    min_report_magnitude: float = 0.0  # 已下线
    # 关注区域过滤已下线（字段仅兼容旧配置）
    geo_filter_enabled: bool = False
    geo_filter_latitude: float = 39.9042
    geo_filter_longitude: float = 116.4074
    geo_filter_radius_km: float = 1000.0
    # 气象预警过滤：地区（市/县/区，逗号分隔）与等级档位
    weather_region_filter_enabled: bool = False
    weather_region_filter: str = ""
    # none=不过滤 / yellow_up=黄及以上 / orange_up=橙及以上 / red=仅红色
    weather_level_filter: str = "none"

    def validate(self) -> bool:
        """验证配置有效性"""
        try:
            assert self.max_message_length >= 0, "消息最大长度不能为负数"
            assert self.display_duration >= 0, "显示持续时间不能为负数"
            assert self.max_warning_inactivity_time > 0, "预警无活动时长必须大于0"
            assert self.warning_shock_validity_seconds > 0, "预警发震时间有效期必须大于0"
            if getattr(self, 'warning_shock_validity_seconds_nied', 0) <= 0:
                self.warning_shock_validity_seconds_nied = self.warning_shock_validity_seconds
            if getattr(self, 'warning_shock_validity_seconds_early_est', 0) <= 0:
                self.warning_shock_validity_seconds_early_est = max(
                    self.warning_shock_validity_seconds,
                    self.warning_shock_validity_seconds_nied,
                )
            assert self.warning_min_display_seconds > 0, "预警最少展示时长必须大于0"
            # 历史配置可能被设到 60 分钟；夹紧到 15 分钟，避免拖死过期预警
            if self.warning_min_display_seconds > 900:
                self.warning_min_display_seconds = 900
            assert self.max_report_inactivity_time > 0, "速报无活动时长必须大于0"
            assert self.max_other_inactivity_time > 0, "其他消息无活动时长必须大于0"
            assert 1 <= self.custom_text_return_seconds <= 3600, "custom_text_return_seconds 必须在 1–3600 之间"
            self.disable_warning_expiry_for_test = bool(
                getattr(self, "disable_warning_expiry_for_test", False)
            )
            # 气象预警等级档位：不过滤 / 黄及以上 / 橙及以上 / 仅红
            _wl = (getattr(self, "weather_level_filter", "none") or "none").strip().lower()
            if _wl not in ("none", "yellow_up", "orange_up", "red"):
                _wl = "none"
            self.weather_level_filter = _wl
            return True
        except AssertionError as e:
            logger.error(f"消息配置验证失败: {e}")
            return False

@dataclass
class AlertConfig:
    """
    预警告警闪烁与有感/强有感提示配置。

    单位约定：
    - ``flash_interval_ms``：左侧「地震预警」条明灭间隔。
    - 提示期兜底时长由报文发震时间与 ``MessageConfig.warning_shock_validity_seconds*`` 决定，不再单独配置。
    """
    enabled: bool = False
    min_magnitude: float = 3.0
    flash_interval_ms: int = 400
    flash_scope: str = "scrolling_only"
    flash_target_screen: int = -1
    flash_color: str = "#FF0000"
    flash_max_alpha: int = 180
    # 有感/强震内置 WAV 已移除；通用预警走 TTS。NHK / JMA 警報音保留。
    nhk_news_bell_enabled: bool = False
    nhk_news_bell_path: str = ""
    nhk_news_bell_repeat: int = 1
    jma_eew_alert_sound_enabled: bool = True
    jma_eew_alert_sound_path: str = ""
    jma_eew_alert_sound_repeat: int = 2
    alert_feedback_mode: str = "tts"
    felt_tts_enabled: bool = False
    critical_tts_enabled: bool = False
    felt_tts_repeat: int = 1
    critical_tts_repeat: int = 1
    report_tts_enabled: bool = True
    report_tts_repeat: int = 1
    weather_tts_enabled: bool = True
    weather_tts_repeat: int = 1
    tsunami_tts_enabled: bool = True
    tsunami_tts_repeat: int = 1
    tts_playback_mode: str = "supplement"
    tts_rate: int = 150
    tts_voice: str = ""
    tts_include_safety_hint: bool = True
    tts_repeat_policy: str = "smart"
    tts_cooldown_seconds: int = 60
    # 预警主反馈去重：first_received=本程序首条视为内部第1报仅播一次；smart=更新报/震级变化可再播
    warning_feedback_policy: str = "first_received"

    def validate(self) -> bool:
        try:
            if self.min_magnitude < 0:
                self.min_magnitude = 0.0
            if self.flash_interval_ms < 50:
                self.flash_interval_ms = 50
            if self.flash_interval_ms > 2000:
                self.flash_interval_ms = 2000
            # 仅保留字幕条左侧「地震预警」标识闪烁，不再使用主窗口四边叠加
            self.flash_scope = "scrolling_only"
            try:
                self.flash_target_screen = int(self.flash_target_screen)
            except (TypeError, ValueError):
                self.flash_target_screen = -1
            if not isinstance(self.flash_color, str) or not self.flash_color.strip():
                self.flash_color = "#FF0000"
            if self.flash_max_alpha < 30:
                self.flash_max_alpha = 30
            if self.flash_max_alpha > 255:
                self.flash_max_alpha = 255
            self.nhk_news_bell_path = (self.nhk_news_bell_path or "").strip()
            self.jma_eew_alert_sound_path = (self.jma_eew_alert_sound_path or "").strip()
            try:
                self.nhk_news_bell_repeat = int(self.nhk_news_bell_repeat)
            except (TypeError, ValueError):
                self.nhk_news_bell_repeat = 1
            try:
                self.jma_eew_alert_sound_repeat = int(self.jma_eew_alert_sound_repeat)
            except (TypeError, ValueError):
                self.jma_eew_alert_sound_repeat = 2
            self.nhk_news_bell_repeat = max(1, min(10, self.nhk_news_bell_repeat))
            self.jma_eew_alert_sound_repeat = max(1, min(10, self.jma_eew_alert_sound_repeat))
            # 通用预警反馈固定 TTS（有感/强震预设音已移除）
            self.alert_feedback_mode = "tts"
            try:
                self.felt_tts_repeat = int(self.felt_tts_repeat)
            except (TypeError, ValueError):
                self.felt_tts_repeat = 1
            try:
                self.critical_tts_repeat = int(self.critical_tts_repeat)
            except (TypeError, ValueError):
                self.critical_tts_repeat = 1
            try:
                self.report_tts_repeat = int(self.report_tts_repeat)
            except (TypeError, ValueError):
                self.report_tts_repeat = 1
            try:
                self.weather_tts_repeat = int(self.weather_tts_repeat)
            except (TypeError, ValueError):
                self.weather_tts_repeat = 1
            try:
                self.tsunami_tts_repeat = int(self.tsunami_tts_repeat)
            except (TypeError, ValueError):
                self.tsunami_tts_repeat = 1
            self.felt_tts_repeat = max(1, min(10, self.felt_tts_repeat))
            self.critical_tts_repeat = max(1, min(10, self.critical_tts_repeat))
            self.report_tts_repeat = max(1, min(10, self.report_tts_repeat))
            self.weather_tts_repeat = max(1, min(10, self.weather_tts_repeat))
            self.tsunami_tts_repeat = max(1, min(10, self.tsunami_tts_repeat))
            self.tts_playback_mode = (self.tts_playback_mode or "supplement").strip().lower()
            if self.tts_playback_mode not in ("supplement", "replace"):
                self.tts_playback_mode = "supplement"
            self.tts_voice = (self.tts_voice or "").strip()
            self.tts_repeat_policy = (self.tts_repeat_policy or "smart").strip().lower()
            if self.tts_repeat_policy not in ("smart", "first_only", "always"):
                self.tts_repeat_policy = "smart"
            self.warning_feedback_policy = (
                self.warning_feedback_policy or "first_received"
            ).strip().lower()
            if self.warning_feedback_policy in ("first_report_only", "first_only"):
                self.warning_feedback_policy = "first_received"
            if self.warning_feedback_policy not in ("smart", "first_received"):
                self.warning_feedback_policy = "first_received"
            try:
                self.tts_rate = int(self.tts_rate)
            except (TypeError, ValueError):
                self.tts_rate = 150
            self.tts_rate = max(80, min(300, self.tts_rate))
            try:
                self.tts_cooldown_seconds = int(self.tts_cooldown_seconds)
            except (TypeError, ValueError):
                self.tts_cooldown_seconds = 60
            self.tts_cooldown_seconds = max(0, min(600, self.tts_cooldown_seconds))
            return True
        except Exception as e:
            logger.error(f"告警配置验证失败: {e}")
            return False

@dataclass
class WebSocketConfig:
    """WebSocket配置类"""
    reconnect_interval: int = 5
    max_reconnect_attempts: int = -1
    ping_interval: int = 30
    ping_timeout: int = 10
    close_timeout: int = 5
    connection_timeout: int = 10
    # 启动时相邻两路 WebSocket 建连任务之间的间隔（秒），0 表示不间隔（与旧版同时发起）
    startup_stagger_seconds: float = 1.5
    # 历史字段：WeJet 已无需鉴权，保留以免旧配置报错
    whews_token: str = ""
    # CEA App 凭证（历史字段保留兼容；公开版已不再二次鉴权）
    whews_cea_app_id: str = ""
    whews_cea_app_secret: str = ""
    # EQSC 登录密钥（https://equake.top/auth）；软件内自动换取 Refresh/Access Token
    eqsc_login_token: str = ""
    # Jian Project：邮件 lk_ 仅用于一次性换票（约 5 分钟、用后作废）；勿长期依赖
    jian_login_token: str = ""
    # Jian 长期 Token（rt_…，约 180 天）；换票成功后本地持久化，建连用它换 at_
    jian_refresh_token: str = ""
    # 长期 Token 过期时刻（Unix 秒）；0 表示未知（仍尝试使用直至服务端拒绝）
    jian_refresh_expire_at: float = 0.0
    # WeJet：配置键固定写主服务器；实际连接由 whews_endpoint_mode 决定
    whews_host: str = WHEWS_HOST_PRIMARY
    # WeJet 服务器选择：auto / primary / backup
    whews_endpoint_mode: str = WHEWS_ENDPOINT_MODE_AUTO
    # Jian API：auto / primary / backup
    jian_endpoint_mode: str = JIAN_ENDPOINT_MODE_AUTO

    def validate(self) -> bool:
        """验证配置有效性"""
        try:
            assert self.reconnect_interval > 0, "重连间隔必须大于0"
            assert self.max_reconnect_attempts >= -1, "最大重连次数必须≥-1"
            assert self.ping_interval > 0, "心跳间隔必须大于0"
            assert self.ping_timeout > 0, "心跳超时必须大于0"
            assert self.close_timeout > 0, "关闭超时必须大于0"
            assert self.connection_timeout > 0, "连接超时必须大于0"
            assert self.startup_stagger_seconds >= 0, "启动建连间隔不能为负"
            self.whews_host = WHEWS_HOST_PRIMARY
            self.whews_endpoint_mode = normalize_whews_endpoint_mode(
                getattr(self, "whews_endpoint_mode", WHEWS_ENDPOINT_MODE_AUTO)
            )
            self.jian_endpoint_mode = normalize_jian_endpoint_mode(
                getattr(self, "jian_endpoint_mode", JIAN_ENDPOINT_MODE_AUTO)
            )
            return True
        except AssertionError as e:
            logger.error(f"WebSocket配置验证失败: {e}")
            return False

@dataclass
class TranslationConfig:
    """地名处理配置：地名修正与百度翻译二选一。"""
    use_place_name_fix: bool = True  # 国外数据源优先 FE 地名修正（与百度翻译互斥）；CENC/CWA/JMA/HKO/P2P 保留原文
    enabled: bool = False  # 非中文数据源使用百度翻译（与地名修正互斥）
    baidu_app_id: str = ""  # 百度翻译开放平台 AppID
    baidu_secret: str = ""  # 百度翻译开放平台密钥
    # 兼容旧版配置（仅加载时使用，不再持久化）
    use_volcano_translation: bool = False

    def validate(self) -> bool:
        """验证配置有效性，并强制地名修正与百度翻译互斥。"""
        if self.enabled and self.use_place_name_fix:
            self.use_place_name_fix = False
        if self.enabled and not self.baidu_app_id.strip():
            logger.warning("百度翻译已启用但未配置 AppID，翻译功能将不可用")
        if self.enabled and not self.baidu_secret.strip():
            logger.warning("百度翻译已启用但未配置密钥，翻译功能将不可用")
        return True

@dataclass
class LogConfig:
    """日志配置类"""
    output_to_file: bool = True  # 是否输出日志到文件（默认开启）
    clear_log_on_startup: bool = True  # 每次程序启动前是否清空日志（默认开启）
    split_by_date: bool = False  # 是否按日期分割日志（默认关闭）
    max_log_size: int = 10  # 日志文件最大大小（MB，默认10MB）
    
    def validate(self) -> bool:
        """验证配置有效性"""
        try:
            assert self.max_log_size > 0, "日志大小必须大于0"
            assert self.max_log_size <= 1000, "日志大小不能超过1000MB"
            return True
        except AssertionError as e:
            logger.error(f"日志配置验证失败: {e}")
            return False

