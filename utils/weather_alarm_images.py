#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""气象预警信号本地图库：有专用码用 p00 文件名；无专用码用中文名；缺失再官方拉取。"""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from utils.logger import get_logger
from utils.resource_path import get_resource_path

logger = get_logger()

_LOCK = threading.RLock()
_INDEX: Optional[Dict[str, Path]] = None
_DIR: Optional[Path] = None

# 有中央台专用图标的灾种 → 两位类型码
_DEDICATED_HAZARD_TO_TT: Dict[str, str] = {
    "台风": "01",
    "暴雨": "02",
    "强降雨": "02",
    "强降水": "02",
    "高温": "03",
    "寒冷": "04",
    "寒潮": "04",
    "严寒": "04",
    "低温": "04",
    "降温": "04",
    "强降温": "04",
    "持续低温": "04",
    "低温凝冻": "04",
    "冰冻": "04",
    "大雾": "05",
    "浓雾": "05",
    "海区大雾": "05",
    "暴雪": "06",
    "大雪": "06",
    "大风": "07",
    "强季风": "07",
    "海上大风": "07",
    "海区大风": "07",
    "沙尘暴": "08",
    "沙尘": "08",
    "冰雹": "09",
    "干旱": "10",
    "干热风": "10",
    "道路结冰": "11",
    "道路冰雪": "11",
    "电线积冰": "11",
    "雷电": "12",
    "雷暴": "12",
    "霜冻": "13",
    "霾": "14",
    "灰霾": "14",
    "雷雨大风": "15",
    "雷暴大风": "15",
    "雷雨强风": "15",
    "海上雷雨大风": "15",
    "雪灾": "16",
}

# 无专用码：文案灾种 → 本地中文文件主名
_CHINESE_FILE_CANON: Dict[str, str] = {
    "强对流": "强对流",
    "森林火险": "森林火险",
    "森林草原火险": "森林火险",
    "森林(草原)火险": "森林火险",
    "森林（草原）火险": "森林火险",
    "地质灾害": "地质灾害气象风险",
    "地质灾害风险": "地质灾害气象风险",
    "地质灾害气象风险": "地质灾害气象风险",
    "山洪": "山洪灾害气象风险",
    "山洪灾害": "山洪灾害气象风险",
    "山洪灾害事件": "山洪灾害气象风险",
    "山洪灾害风险": "山洪灾害气象风险",
    "山洪灾害气象风险": "山洪灾害气象风险",
    "中小河流洪水和山洪气象风险": "山洪灾害气象风险",
    "洪水": "山洪灾害气象风险",
    "滑坡": "滑坡",
    "海浪": "海浪",
    "风暴潮": "风暴潮",
    "其他预警": "其他",
    "其他": "其他",
}
_CHINESE_ONLY_HAZARDS: Tuple[str, ...] = tuple(
    sorted(_CHINESE_FILE_CANON.keys(), key=len, reverse=True)
)

_COLOR_TO_LL = {
    "红色": "001",
    "红": "001",
    "橙色": "002",
    "橙": "002",
    "黄色": "003",
    "黄": "003",
    "蓝色": "004",
    "蓝": "004",
    "白色": "004",
    "白": "004",
}

_COLOR_LONG = ("红色", "橙色", "黄色", "蓝色", "白色")
_COLOR_SHORT = {"红色": "红", "橙色": "橙", "黄色": "黄", "蓝色": "蓝", "白色": "白"}
_P00_RE = re.compile(r"^p00\d{4,7}$", re.I)
_P00_GENERIC_RE = re.compile(r"^p000000[1-4]$", re.I)


def weather_alarm_images_dir() -> Path:
    return get_resource_path("气象预警信号图片")


def _norm_key(s: str) -> str:
    return re.sub(r"\s+", "", (s or "")).replace("　", "").lower()


def _register(index: Dict[str, Path], key: str, path: Path) -> None:
    k = _norm_key(key)
    if k:
        index.setdefault(k, path)


def _register_one_color(
    index: Dict[str, Path], hazard: str, long_c: str, path: Path, mark: str = ""
) -> None:
    """只为该文件真实颜色登记别名，避免红/黄等互相串图。"""
    short = _COLOR_SHORT.get(long_c, long_c)
    _register(index, f"{hazard}{long_c}预警{mark}", path)
    _register(index, f"{hazard}{long_c}{mark}", path)
    _register(index, f"{hazard}{short}预警{mark}", path)
    _register(index, f"{hazard}{short}{mark}", path)


def _split_hazard_color(stem: str) -> Optional[Tuple[str, str]]:
    """从「强对流黄色预警」解析 (灾种, 长颜色)。"""
    s = stem
    if s.endswith("预警"):
        s = s[:-2]
    for long_c, short in _COLOR_SHORT.items():
        if s.endswith(long_c):
            return s[: -len(long_c)], long_c
        if s.endswith(short):
            return s[: -len(short)], long_c
    return None


def _build_index(directory: Path) -> Dict[str, Path]:
    index: Dict[str, Path] = {}
    if not directory.is_dir():
        return index
    for path in directory.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            continue
        if path.name.startswith("_"):
            continue
        stem = path.stem
        _register(index, stem, path)
        low = stem.lower()
        if low.endswith("_jiechu"):
            _register(index, low, path)
            continue

        is_lifted_file = ("(解除)" in stem) or ("（解除）" in stem)
        if is_lifted_file:
            base = stem.replace("(解除)", "").replace("（解除）", "")
            parsed = _split_hazard_color(base)
            for mark in ("(解除)", "（解除）"):
                _register(index, base + mark, path)
                if parsed:
                    hz, long_c = parsed
                    _register_one_color(index, hz, long_c, path, mark)
            continue

        parsed = _split_hazard_color(stem)
        if parsed:
            hz, long_c = parsed
            _register_one_color(index, hz, long_c, path)
    return index


def refresh_index() -> None:
    global _INDEX, _DIR
    with _LOCK:
        _DIR = weather_alarm_images_dir()
        _INDEX = _build_index(_DIR)
        logger.info("气象预警本地图库已索引: dir=%s entries=%s", _DIR, len(_INDEX or {}))


def _ensure_index() -> Dict[str, Path]:
    global _INDEX, _DIR
    with _LOCK:
        if _INDEX is None:
            _DIR = weather_alarm_images_dir()
            _INDEX = _build_index(_DIR)
            logger.info("气象预警本地图库已索引: dir=%s entries=%s", _DIR, len(_INDEX))
        return _INDEX


def normalize_cma_type_code(value: Any) -> str:
    s = str(value or "").strip().lower()
    if not s:
        return ""
    if s.endswith(".png"):
        s = s[:-4]
    if _P00_RE.match(s):
        return s
    return ""


def is_generic_cma_code(code: str) -> bool:
    """p0000001~4 为无专用灾种的通用图，本地不按该码存文件。"""
    return bool(_P00_GENERIC_RE.match((code or "").strip().lower()))


def _resolve_hazard_tt(hazard: str) -> Tuple[str, str]:
    """返回 (本地主名, tt)；无专用码时 tt 为空，主名为中文文件名前缀。"""
    h = (hazard or "").strip().replace("（", "(").replace("）", ")")
    if not h:
        return "", ""
    if h in _DEDICATED_HAZARD_TO_TT:
        return h, _DEDICATED_HAZARD_TO_TT[h]
    if h in _CHINESE_FILE_CANON:
        return _CHINESE_FILE_CANON[h], ""
    for k, canon in sorted(_CHINESE_FILE_CANON.items(), key=lambda x: -len(x[0])):
        kk = k.replace("（", "(").replace("）", ")")
        if h == kk or kk in h or h in kk:
            return canon, ""
    for k, tt in sorted(_DEDICATED_HAZARD_TO_TT.items(), key=lambda x: -len(x[0])):
        if k in h or h in k:
            return k, tt
    return h, ""


def cma_code_from_hazard_color(hazard: str, color: str) -> str:
    """仅对有专用码的灾种返回 p00…；无专用码返回空。"""
    _hk, tt = _resolve_hazard_tt(hazard)
    ll = _COLOR_TO_LL.get((color or "").strip())
    if not tt or not ll:
        return ""
    return f"p00{tt}{ll}"


def _is_lifted(text: str) -> bool:
    t = text or ""
    return ("解除" in t) or ("取消" in t) or ("撤销" in t)


def _extract_color(text: str) -> Optional[str]:
    t = text or ""
    for c in _COLOR_LONG:
        if c in t:
            return c
    for long_c, short in _COLOR_SHORT.items():
        if short in t:
            return long_c
    return None


def _extract_hazard(text: str, color: str) -> str:
    t = re.sub(r"\s+", "", text or "")
    idx = t.rfind(color)
    head = t[:idx] if idx >= 0 else t
    head = re.sub(r"(发布|升级为|变更为|调整为|改为|继续发布)$", "", head)
    keys = sorted(
        list(_DEDICATED_HAZARD_TO_TT.keys()) + list(_CHINESE_ONLY_HAZARDS),
        key=len,
        reverse=True,
    )
    for k in keys:
        if head.endswith(k) or k in head[-20:]:
            return k
    return head[-12:] if head else ""


def cma_code_from_text(text: str) -> Tuple[str, bool]:
    if not text:
        return "", False
    lifted = _is_lifted(text)
    m = re.search(r"\bp00\d{4,7}\b", text, re.I)
    if m:
        return m.group(0).lower(), lifted
    color = _extract_color(text)
    if not color:
        return "", lifted
    hazard = _extract_hazard(text, color)
    return cma_code_from_hazard_color(hazard, color), lifted


def _chinese_name_candidates(hazard: str, color: str, lifted: bool) -> List[str]:
    hz_key, _tt = _resolve_hazard_tt(hazard)
    hz = hz_key or hazard
    short = _COLOR_SHORT.get(color, color)
    bases = [
        f"{hz}{color}预警",
        f"{hz}{color}",
        f"{hz}{short}预警",
        f"{hz}{short}",
    ]
    out: List[str] = []
    for b in bases:
        if lifted:
            out.append(f"{b}(解除)")
            out.append(f"{b}（解除）")
        out.append(b)
    seen = set()
    uniq: List[str] = []
    for x in out:
        k = _norm_key(x)
        if k and k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq


def _lookup_key(index: Dict[str, Path], key: str) -> Optional[Path]:
    hit = index.get(_norm_key(key))
    if hit and hit.is_file():
        return hit
    return None


def _lookup_code(index: Dict[str, Path], code: str, lifted: bool) -> Optional[Path]:
    code = normalize_cma_type_code(code)
    if not code or is_generic_cma_code(code):
        return None
    if lifted:
        hit = _lookup_key(index, f"{code}_jiechu")
        if hit:
            return hit
    return _lookup_key(index, code)


def _lookup_chinese(index: Dict[str, Path], hazard: str, color: str, lifted: bool) -> Optional[Path]:
    for name in _chinese_name_candidates(hazard, color, lifted):
        hit = _lookup_key(index, name)
        if hit:
            return hit
    return None


def find_local_weather_alarm_image(weather_data: Dict[str, Any]) -> Optional[str]:
    """本地查找：专用码走 p00 文件；无专用码走中文文件名。"""
    if not isinstance(weather_data, dict):
        return None
    index = _ensure_index()
    if not index:
        return None

    lifted = False
    texts: List[str] = []
    for key in ("headline", "title", "description", "eventType", "event_type"):
        v = weather_data.get(key)
        if isinstance(v, str) and v.strip():
            texts.append(v.strip())
            if _is_lifted(v):
                lifted = True

    # 1) 专用 type 码 → p00 文件（跳过通用 p000000x）
    for key in ("type", "warning_type", "alarm_type"):
        code = normalize_cma_type_code(weather_data.get(key))
        if code and not is_generic_cma_code(code):
            hit = _lookup_code(index, code, lifted)
            if hit:
                logger.info("气象预警命中本地图库(type): %s", hit.name)
                return str(hit.resolve())

    # 2) 文案：有专用码 → p00；无专用码 → 中文名
    for text in texts:
        color = _extract_color(text)
        if not color:
            code, lift = cma_code_from_text(text)
            if code and not is_generic_cma_code(code):
                hit = _lookup_code(index, code, lift or lifted)
                if hit:
                    logger.info("气象预警命中本地图库(文案码): %s", hit.name)
                    return str(hit.resolve())
            continue
        hazard = _extract_hazard(text, color)
        code = cma_code_from_hazard_color(hazard, color)
        if code:
            hit = _lookup_code(index, code, lifted or _is_lifted(text))
            if hit:
                logger.info("气象预警命中本地图库(文案p00): %s <- %s", hit.name, code)
                return str(hit.resolve())
        hit = _lookup_chinese(index, hazard, color, lifted or _is_lifted(text))
        if hit:
            logger.info("气象预警命中本地图库(中文): %s", hit.name)
            return str(hit.resolve())
    return None


def resolve_weather_alarm_image(weather_data: Dict[str, Any]) -> Optional[str]:
    """
    气象预警图标解析顺序（硬性）：
    1) 本地图库（p00 专用码文件 / 无专用码中文名）
    2) 官方图床：按 type 拼 NMC，再中央台
    3) 数据源下发的 img/image/icon（仍无本地与 type 时）
    """
    if not isinstance(weather_data, dict):
        return None

    # 1) 本地优先
    local = find_local_weather_alarm_image(weather_data)
    if local:
        return local

    # 2) 官方：type → NMC / 中央台
    alarm_type = weather_data.get("type") or weather_data.get("warning_type")
    if isinstance(alarm_type, str) and alarm_type.strip():
        type_str = alarm_type.strip()
        code = normalize_cma_type_code(type_str)
        if code:
            nmc_url = f"https://image.nmc.cn/assets/img/alarm/{code}.png"
            logger.info("本地无图，回退官方 NMC: %s", nmc_url)
            return nmc_url
        if re.match(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$", type_str):
            cma_url = f"https://weather.cma.cn/assets/img/alarm/{type_str}.png"
            logger.info("本地无图，回退官方中央台: %s", cma_url)
            return cma_url

    # 3) 仍无：数据源完整 URL
    img_url = weather_data.get("img") or weather_data.get("image") or weather_data.get("icon")
    if isinstance(img_url, str):
        img_url = img_url.strip()
        if img_url.startswith("http://"):
            img_url = "https://" + img_url[len("http://") :]
        if img_url.startswith("https://"):
            logger.info("本地与 type 均无可用图，回退数据源 img: %s", img_url)
            return img_url
    return None
