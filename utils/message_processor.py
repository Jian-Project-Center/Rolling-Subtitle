#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
消息处理和格式化模块
负责将解析后的数据格式化为显示消息
"""

from typing import Dict, Any, Optional
import re

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config
from utils.logger import get_logger
from utils import timezone_utils
from utils.place_name_utils import (
    should_apply_place_name_fix,
    should_keep_original_place_name,
    should_translate_place_name,
)
from utils.translation_service import TranslationService

def warning_shock_validity_max_seconds(source_type: str, msg_cfg: Any) -> float:
    """与入口校验一致：按 source_type 取发震时间有效期窗口（秒）。"""
    st = (source_type or "").strip()
    if st == "wolfx_jma_eew":
        return float(
            getattr(
                msg_cfg,
                "warning_shock_validity_seconds_nied",
                msg_cfg.warning_shock_validity_seconds,
            )
        )
    if st in ("wolfx_sc_eew", "early_est"):
        return float(
            getattr(
                msg_cfg,
                "warning_shock_validity_seconds_early_est",
                msg_cfg.warning_shock_validity_seconds,
            )
        )
    return float(msg_cfg.warning_shock_validity_seconds)


def warning_shock_validity_remaining_seconds(
    data: Dict[str, Any],
    msg_cfg: Any,
) -> Optional[float]:
    """
    发震时间有效期剩余秒数：max_seconds - (now - shock_time)。

    - ``None``：无发震时间或无法解析（与入口「默认有效」语义一致，由调用方决定兜底时长）。
    - ``float('inf')``：``disable_warning_expiry_for_test`` 开启。
    - 否则为剩余秒数，可能 ≤0 表示已过期。
    """
    if getattr(msg_cfg, "disable_warning_expiry_for_test", False):
        return float("inf")
    shock_time_str = (data or {}).get("shock_time", "") or ""
    if not shock_time_str:
        return None
    shock_time = timezone_utils.parse_display_time(shock_time_str)
    if shock_time is None:
        return None
    time_diff = (timezone_utils.now_in_display_tz() - shock_time).total_seconds()
    source_type = (data or {}).get("source_type", "") or ""
    max_seconds = warning_shock_validity_max_seconds(source_type, msg_cfg)
    return max_seconds - time_diff
from utils.epi_intensity_estimate import (
    SOURCE_NO_CHINA_EPI_ESTIMATE,
    SOURCE_JP_TW_REPORT_MAX_SHINDO,
)
from utils.jma_shindo import format_jma_intensity_areas_detail, jma_special_eq_organization

logger = get_logger()



class MessageProcessor:
    """消息处理器"""
    
    def __init__(self):
        """初始化配置与可选的百度翻译服务。"""
        self.config = Config()
        try:
            self.translator = TranslationService(self.config)
            logger.info("翻译服务已初始化")
        except Exception as e:
            logger.error(f"初始化翻译服务失败: {e}")
            self.translator = None

    def _apply_coord_place_name_fix(
        self,
        place_name: str,
        source_type: str,
        lat: Optional[float],
        lon: Optional[float],
    ) -> str:
        """按经纬度修正地名（fe_fix 区域库）。"""
        if lat is None or lon is None:  # 无坐标无法做 bbox 修正
            return place_name
        from utils.place_name_fixer import get_place_name_fixer

        fixer = get_place_name_fixer()
        if not fixer or not fixer.is_supported(source_type):
            return place_name
        try:
            fixed = fixer.fix_place_name(place_name, lat, lon, source_type)
            if fixed and fixed != place_name:
                logger.debug(f"地名修正: {place_name} -> {fixed} ({source_type})")
                return fixed
        except Exception as e:
            logger.debug(f"地名修正失败: {e}")
        return place_name

    def _localize_place_name(
        self,
        place_name: str,
        source_type: str,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> str:
        """地名修正或百度翻译：国外源二选一；CENC/CWA/JMA/HKO/P2P 保留原文。"""
        if not place_name:
            return place_name
        if should_keep_original_place_name(source_type):
            return place_name

        lat = self._safe_float(latitude, 0.0) if latitude is not None else None
        lon = self._safe_float(longitude, 0.0) if longitude is not None else None
        if lat is not None and lon is not None and lat == 0.0 and lon == 0.0:
            lat = lon = None

        if should_apply_place_name_fix(self.config):  # 地名修正模式（与翻译互斥）
            return self._apply_coord_place_name_fix(
                place_name, source_type, lat, lon
            )

        if not getattr(self.config.translation_config, "enabled", False):  # 未启用百度翻译
            return place_name
        if not should_translate_place_name(source_type, place_name):  # 无需翻译的地名
            return place_name
        if not self.translator:  # 翻译服务初始化失败
            return place_name
        original = place_name
        try:
            translated = self.translator.translate(place_name, quick_mode=False)
            if translated and translated != place_name:
                logger.info(f"地名翻译: {place_name} -> {translated} ({source_type})")
                return translated
        except Exception as e:
            logger.warning(f"翻译地名失败，保持原文: {place_name}, 错误: {e}")
        # 百度翻译未生效时，仍尝试经纬度修正（如 BMKG / GeoNet / INGV 等）
        return self._apply_coord_place_name_fix(original, source_type, lat, lon)

    def _translate_text_if_needed(self, text: str) -> str:
        """百度翻译模式下，翻译含非中文的文本（如火山情报字段）。"""
        if not text or not getattr(self.config.translation_config, "enabled", False):
            return text
        if not self.translator:
            return text
        has_non_chinese = bool(re.search(r"[^\u4e00-\u9fff\s]", text))
        if not has_non_chinese:  # 纯中文文本无需翻译
            return text
        try:
            translated = self.translator.translate(text, quick_mode=False)
            if translated and translated.strip():
                return translated.strip()
        except Exception as e:
            logger.debug(f"文本翻译失败，保持原文: {e}")
        return text
    
    @staticmethod
    def _safe_float(value: Any, default: float = 0.0) -> float:
        """
        安全转换为浮点数（参考fused_eew_api_v2.py的Utils类）
        
        Args:
            value: 要转换的值
            default: 转换失败时的默认值
            
        Returns:
            转换后的浮点数
        """
        try:
            return float(value)
        except (ValueError, TypeError):
            return default
    
    def format_message(
        self,
        parsed_data: Dict[str, Any],
        *,
        ignore_warning_expiry: bool = False,
    ) -> Optional[str]:
        """
        格式化消息
        
        Args:
            parsed_data: 解析后的数据字典
            
        Returns:
            格式化后的消息字符串，如果无法格式化则返回None
        """
        try:
            message_type = parsed_data.get('type', 'report')
            # 对于预警消息，检查有效时间（见 _is_warning_valid：发震时间在配置窗口内有效）
            # 无论是initial_all还是update类型的消息，都需要检查有效性
            # 避免显示明显过期的历史预警数据
            if message_type == 'warning':
                source_type = parsed_data.get('source_type', '')
                # 统一取消报：不进入字幕格式化（由主窗口按 event_id 撤回）
                if (
                    parsed_data.get("cancel")
                    or parsed_data.get("isCancel")
                    or parsed_data.get("is_cancel")
                ):
                    event_id = parsed_data.get("event_id", "")
                    logger.info(
                        f"预警取消报（cancel=true），跳过格式化: "
                        f"source_type={source_type}, event_id={event_id}"
                    )
                    return None

                # 检查有效性（发震时间在配置的有效期内）
                # 对 Wolfx 的 JMA / 四川预警使用单独有效期窗口：
                # - wolfx_jma_eew: warning_shock_validity_seconds_nied（默认 5 分钟）
                # - wolfx_sc_eew: warning_shock_validity_seconds_early_est（默认 10 分钟）
                is_valid = self._is_warning_valid(parsed_data)
                if not is_valid and not ignore_warning_expiry:
                    shock_time = parsed_data.get('shock_time', '')
                    event_id = parsed_data.get('event_id', '')
                    logger.debug(f"预警消息已过期（format_message 阶段），忽略: event_id={event_id}, shock_time={shock_time}, source_type={source_type}")
                    return None
                if not is_valid and ignore_warning_expiry:
                    logger.debug(
                        "预警已过期，但 ignore_warning_expiry=True，仍格式化供历史/TTS 测试: "
                        f"event_id={parsed_data.get('event_id')}, source_type={source_type}"
                    )
                
                # 格式化预警消息
                try:
                    logger.debug(f"开始格式化预警消息，数据: organization={parsed_data.get('organization')}, place_name={parsed_data.get('place_name')}, magnitude={parsed_data.get('magnitude')}, source_type={parsed_data.get('source_type')}")
                    result = self._format_warning_message(parsed_data)
                    if not result or result.strip() == "":
                        logger.warning(f"预警消息格式化结果为空，数据: {parsed_data}")
                        return None
                    logger.debug(f"预警消息格式化成功: {result}")
                    return result
                except Exception as e:
                    logger.error(f"格式化预警消息时发生异常: {e}, 数据: {parsed_data}", exc_info=True)
                    return None
            elif message_type == 'report':
                if parsed_data.get('source_type') == 'jian_typhoon':
                    return self._format_typhoon_live_message(parsed_data)
                if parsed_data.get('source_type') == 'eqsc_typhoon':
                    place = parsed_data.get('place_name') or '台风情报'
                    return f"【中央气象台台风报告】{place}"
                if parsed_data.get('source_type') == 'eqsc_volcano':
                    place = parsed_data.get('place_name') or '火山情报'
                    return f"【日本气象厅火山情报】{place}"
                if parsed_data.get('source_type') in ('cenc-ir', 'eqsc_cenc_ir'):
                    return self._format_cenc_ir_message(parsed_data)
                return self._format_report_message(parsed_data)
            elif message_type == 'weather':
                if parsed_data.get('source_type') == 'eqsc_typhoon':
                    place = parsed_data.get('place_name') or '台风情报'
                    return f"【中央气象台台风】{place}"
                return self._format_weather_message(parsed_data)
            elif message_type == 'volcano':
                return self._format_volcano_message(parsed_data)
            else:
                return self._format_generic_message(parsed_data)
        except Exception as e:
            logger.error(f"【消息处理器】 格式化消息时出错: {e}, 数据: {parsed_data}", exc_info=True)
            return None
    
    def _is_warning_valid(self, data: Dict[str, Any]) -> bool:
        """
        检查预警消息是否有效（入口侧：按发震时间窗口）。
        超过发震时间有效期的预警在入队时丢弃，不进入缓冲区、不展示。
        发震时间在 warning_shock_validity_seconds（默认 5 分钟）内有效。

        Args:
            data: 解析后的数据字典
            
        Returns:
            True表示有效，False表示已过期
        """
        try:
            msg_cfg = self.config.message_config
            rem = warning_shock_validity_remaining_seconds(data, msg_cfg)
            if rem is None:
                return True
            if rem == float("inf") or rem > 1e200:
                return True

            source_type = (data or {}).get("source_type", "") or ""
            event_id = (data or {}).get("event_id", "")
            shock_time_str = (data or {}).get("shock_time", "") or ""
            max_seconds = warning_shock_validity_max_seconds(source_type, msg_cfg)
            time_diff = max_seconds - rem
            is_valid = rem > 0
            if not is_valid:
                minutes_diff = time_diff / 60
                logger.info(
                    f"预警消息已过期(入口判定): source_type={source_type}, event_id={event_id}, "
                    f"shock_time={shock_time_str}, time_diff={int(time_diff)}秒({minutes_diff:.1f}分钟), "
                    f"max_seconds={int(max_seconds)}"
                )
            else:
                logger.debug(
                    f"预警消息仍在有效期内: source_type={source_type}, event_id={event_id}, "
                    f"shock_time={shock_time_str}, remained={int(rem)}秒"
                )
            return is_valid
        except Exception as e:
            logger.error(f"【消息处理器】 检查预警有效性时出错: {e}")
            # 出错时默认有效，避免误过滤
            return True

    # ---- formatters 委托（P5） ----
    @staticmethod
    def _raw_or_data_has_epi_intensity_key(data: Dict[str, Any]) -> bool:
        from utils.formatters.intensity import _raw_or_data_has_epi_intensity_key
        return _raw_or_data_has_epi_intensity_key(data)

    @staticmethod
    def _resolve_epi_intensity_value(data: Dict[str, Any]) -> Any:
        from utils.formatters.intensity import _resolve_epi_intensity_value
        return _resolve_epi_intensity_value(data)

    def _append_epi_intensity_after_depth(
        self,
        message_parts: list,
        data: Dict[str, Any],
        source_type: str,
    ) -> None:
        from utils.formatters.intensity import _append_epi_intensity_after_depth
        return _append_epi_intensity_after_depth(self, message_parts, data, source_type)

    @staticmethod
    def _append_jma_intensity_areas_detail(
        message_parts: list,
        data: Dict[str, Any],
        source_type: str,
    ) -> None:
        from utils.formatters.intensity import _append_jma_intensity_areas_detail
        return _append_jma_intensity_areas_detail(message_parts, data, source_type)

    @staticmethod
    def _append_lg_intensity(message_parts: list, data: Dict[str, Any]) -> None:
        from utils.formatters.intensity import _append_lg_intensity
        return _append_lg_intensity(message_parts, data)

    @staticmethod
    def _append_wolfx_jma_accuracy_line(
        message_parts: list,
        data: Dict[str, Any],
        source_type: str,
    ) -> None:
        from utils.formatters.intensity import _append_wolfx_jma_accuracy_line
        return _append_wolfx_jma_accuracy_line(message_parts, data, source_type)

    def _format_warning_message(self, data: Dict[str, Any]) -> str:
        from utils.formatters.warning import format_warning_message
        return format_warning_message(self, data)

    @staticmethod
    def _shock_time_to_cmt_display(shock_time: str) -> str:
        from utils.formatters.cenc import _shock_time_to_cmt_display
        return _shock_time_to_cmt_display(shock_time)

    @staticmethod
    def _parse_depth_with_error(depth_str: str) -> tuple:
        from utils.formatters.cenc import _parse_depth_with_error
        return _parse_depth_with_error(depth_str)

    @staticmethod
    def _csis_roman_intensity(value: Any) -> str:
        from utils.formatters.cenc import _csis_roman_intensity
        return _csis_roman_intensity(value)

    @staticmethod
    def _is_cenc_report_source(source_type: str, organization: str = "") -> bool:
        from utils.formatters.cenc import _is_cenc_report_source
        return _is_cenc_report_source(source_type, organization)

    @staticmethod
    def _resolve_cenc_determination(data: Dict[str, Any]) -> str:
        from utils.formatters.cenc import _resolve_cenc_determination
        return _resolve_cenc_determination(data)

    def _format_cenc_ir_message(self, data: Dict[str, Any]) -> str:
        from utils.formatters.cenc import format_cenc_ir_message
        return format_cenc_ir_message(self, data)

    def _format_typhoon_live_message(self, data: Dict[str, Any]) -> str:
        from utils.formatters.typhoon import format_typhoon_live_message
        return format_typhoon_live_message(self, data)

    def _format_report_message(self, data: Dict[str, Any]) -> str:
        from utils.formatters.report import format_report_message
        return format_report_message(self, data)

    def _match_weather_image(self, weather_data: Dict[str, Any]) -> Optional[str]:
        from utils.formatters.weather import _match_weather_image
        return _match_weather_image(self, weather_data)

    def _format_weather_message(self, data: Dict[str, Any]) -> str:
        from utils.formatters.weather import format_weather_message
        return format_weather_message(self, data)

    def get_weather_image_path(self, parsed_data: Dict[str, Any]) -> Optional[str]:
        from utils.formatters.weather import get_weather_image_path
        return get_weather_image_path(self, parsed_data)

    def _format_volcano_message(self, data: Dict[str, Any]) -> str:
        from utils.formatters.weather import format_volcano_message
        return format_volcano_message(self, data)

    def _format_generic_message(self, data: Dict[str, Any]) -> str:
        from utils.formatters.weather import format_generic_message
        return format_generic_message(self, data)

    def _tsunami_overseas_extra_text(self, data: Dict[str, Any]) -> str:
        from utils.formatters.tsunami import _tsunami_overseas_extra_text
        return _tsunami_overseas_extra_text(self, data)

    def _get_tsunami_level_color(self, parsed_data: Dict[str, Any]) -> Optional[str]:
        from utils.formatters.tsunami import _get_tsunami_level_color
        return _get_tsunami_level_color(self, parsed_data)

    def _get_weather_warning_color(self, parsed_data: Dict[str, Any]) -> str:
        from utils.formatters.tsunami import _get_weather_warning_color
        return _get_weather_warning_color(self, parsed_data)


    def get_message_color(self, message_type: str, parsed_data: Optional[Dict[str, Any]] = None) -> str:
        """
        获取消息颜色
        
        Args:
            message_type: 消息类型
            parsed_data: 解析后的数据字典（用于气象预警提取颜色信息）
            
        Returns:
            颜色代码
        """
        # 对于气象预警，根据预警类型返回对应颜色
        if message_type == 'weather' and parsed_data:
            return self._get_weather_warning_color(parsed_data)
        
        # 从配置中读取颜色
        if message_type == 'warning':
            # 预警颜色：从配置中读取（默认红色 #FF0000）
            color = self.config.message_config.warning_color
            logger.debug(f"MessageProcessor.get_message_color: 预警颜色从配置读取: {color}")
            return color
        elif message_type == 'report':
            # 海啸预警中心：按 warningInfo.level 自动着色（信息维持默认速报色）
            if parsed_data and parsed_data.get('is_tsunami'):
                level_color = self._get_tsunami_level_color(parsed_data)
                if level_color:
                    logger.info(f"海啸预警颜色: level={parsed_data.get('tsunami_warning_level')} -> {level_color}")
                    return level_color
            # 速报颜色：从配置中读取（默认青色 #00FFFF）
            color = self.config.message_config.report_color
            logger.debug(f"MessageProcessor.get_message_color: 速报颜色从配置读取: {color}")
            return color
        elif message_type == 'weather':
            # 气象预警默认颜色（如果无法提取预警颜色时使用）
            return '#FFF500'
        elif message_type == 'volcano':
            # 火山情报：与速报同一颜色
            return self.config.message_config.report_color
        else:
            # 默认颜色：绿色
            return '#01FF00'

