#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配置常量与 URL / 主机辅助函数。"""
from __future__ import annotations

from typing import Dict, List, Any, Optional, Tuple

from utils.logger import get_logger

logger = get_logger()

WHEWS_HOST_PRIMARY = "api.beecld.com"

WHEWS_HOST_BACKUP = "api.2v8.cn"

WHEWS_HOSTS = (WHEWS_HOST_PRIMARY, WHEWS_HOST_BACKUP)

WHEWS_CEA_APPLY_URL = "https://api.beecld.com/apply"  # 历史申请页（已不再需要 App 二次鉴权）
WHEWS_ENDPOINT_MODE_AUTO = "auto"

WHEWS_ENDPOINT_MODE_PRIMARY = "primary"

WHEWS_ENDPOINT_MODE_BACKUP = "backup"

WHEWS_HOST_SCHEMA = 2

_WHEWS_LEGACY_PRIMARY_HOST = "api.2v8.cn"

_whews_active_host = WHEWS_HOST_PRIMARY

_whews_fail_streak = 0

def normalize_whews_endpoint_mode(value: Any) -> str:
    """规范化 Whews 服务器选择：auto / primary / backup。"""
    v = str(value or "").strip().lower()
    if v in ("primary", "main", "master"):
        return WHEWS_ENDPOINT_MODE_PRIMARY
    if v in ("backup", "bak", "secondary"):
        return WHEWS_ENDPOINT_MODE_BACKUP
    return WHEWS_ENDPOINT_MODE_AUTO

def whews_active_host(mode: Any = None) -> str:
    """按模式返回当前应连的 Whews 主机。"""
    global _whews_active_host
    m = normalize_whews_endpoint_mode(mode)
    if m == WHEWS_ENDPOINT_MODE_PRIMARY:
        return WHEWS_HOST_PRIMARY
    if m == WHEWS_ENDPOINT_MODE_BACKUP:
        return WHEWS_HOST_BACKUP
    return _whews_active_host if _whews_active_host in WHEWS_HOSTS else WHEWS_HOST_PRIMARY

def set_whews_endpoint_mode(mode: Any) -> None:
    """应用设置中的 Whews 入口模式（热切换时调用）。

    auto 不重置失败计数与当前主机，避免每次重连把自动切换计数清零。
    """
    global _whews_active_host, _whews_fail_streak
    m = normalize_whews_endpoint_mode(mode)
    if m == WHEWS_ENDPOINT_MODE_PRIMARY:
        _whews_fail_streak = 0
        _whews_active_host = WHEWS_HOST_PRIMARY
    elif m == WHEWS_ENDPOINT_MODE_BACKUP:
        _whews_fail_streak = 0
        _whews_active_host = WHEWS_HOST_BACKUP

def note_whews_connect_result(ok: bool, mode: Any = None) -> None:
    """连接结果反馈；仅 auto 连续失败时主↔备翻转。"""
    global _whews_active_host, _whews_fail_streak
    m = normalize_whews_endpoint_mode(mode)
    if m != WHEWS_ENDPOINT_MODE_AUTO:
        if ok:
            _whews_fail_streak = 0
        return
    if ok:
        _whews_fail_streak = 0
        return
    _whews_fail_streak += 1
    if _whews_fail_streak < 3:
        return
    _whews_fail_streak = 0
    _whews_active_host = (
        WHEWS_HOST_BACKUP
        if _whews_active_host == WHEWS_HOST_PRIMARY
        else WHEWS_HOST_PRIMARY
    )

def rewrite_whews_api_url(url: str, host: Any = None) -> str:
    """把已知 Whews 主机改写成目标主机。"""
    u = (url or "").strip()
    if not u:
        return u
    target = normalize_whews_host(host) if host else WHEWS_HOST_PRIMARY
    low = u.lower()
    for h in WHEWS_HOSTS:
        if h in low:
            idx = low.find(h)
            return u[:idx] + target + u[idx + len(h) :]
    return u

DATA_PROVIDER_WHEWS = "whews"

DATA_PROVIDER_JIAN = "jian"

DATA_PROVIDER_CAPQHT = "capqht"

DATA_PROVIDER_EQSC = "eqsc"

DATA_PROVIDERS = (
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDER_JIAN,
    DATA_PROVIDER_CAPQHT,
    DATA_PROVIDER_EQSC,
)

WHEWS_MASTER_KEY = "whews://all"  # 稳定持久化键（勿用带 token 的完整 URL）

def normalize_whews_host(value: Any) -> str:
    """规范化无界科技主机名（主站 / 备用）。"""
    v = str(value or "").strip().lower()
    if v in WHEWS_HOSTS:
        return v
    for host in WHEWS_HOSTS:
        if host in v:
            return host
    return WHEWS_HOST_PRIMARY

def whews_ws_url(path: str, host: Any = None, token: str = "") -> str:
    """构建无界科技 WebSocket URL（公开接入，不再附加 token）。"""
    _ = token  # 兼容旧调用签名
    h = normalize_whews_host(host)
    return f"wss://{h}/ws/{path.lstrip('/')}"

def is_whews_url(url: str) -> bool:
    """判断是否为无界科技 WebSocket URL（主站或备用）。"""
    low = (url or "").lower()
    return any(h in low for h in WHEWS_HOSTS)

def all_whews_ws_urls() -> List[str]:
    """主站+备用全部已知端点（含 cenc/cea 专用线，便于强制启停）。"""
    urls: List[str] = []
    for host in WHEWS_HOSTS:
        urls.append(whews_ws_url("all", host))
        urls.append(whews_ws_url("cenc", host))
        urls.append(whews_ws_url("cea", host))
        urls.append(whews_ws_url("cea-pr", host))
        urls.append(whews_ws_url("cea_all", host))
    return urls

def _whews_url_path(url: str) -> str:
    """去掉 query/fragment 后的 WHEWS URL 路径（小写、无尾斜杠）。"""
    return (url or "").lower().split("#", 1)[0].split("?", 1)[0].rstrip("/")

def is_whews_all_url(url: str) -> bool:
    """判断是否为无界科技 /ws/all 聚合通道（兼容 URL 携带 token 查询参数）。"""
    path = _whews_url_path(url)
    return is_whews_url(path) and path.endswith("/ws/all")

def is_whews_dedicated_endpoint(url: str) -> bool:
    """已废弃的专用线（仅强制关闭 cenc；cea/cea-pr/cea_all 由 App 鉴权路径单独管理）。"""
    path = _whews_url_path(url)
    if not is_whews_url(path):
        return False
    return path.endswith("/ws/cenc")

def is_whews_cea_endpoint(url: str) -> bool:
    """是否为 Whews CEA 专用端点（/ws/cea、/ws/cea-pr、/ws/cea_all）。"""
    path = _whews_url_path(url)
    if not is_whews_url(path):
        return False
    return (
        path.endswith("/ws/cea")
        or path.endswith("/ws/cea-pr")
        or path.endswith("/ws/cea_pr")
        or path.endswith("/ws/cea_all")
    )

def is_whews_cea_all_endpoint(url: str) -> bool:
    """是否为 CEA 合并通道 /ws/cea_all（一次鉴权覆盖 CEA + CEA-PR）。"""
    path = _whews_url_path(url)
    return is_whews_url(path) and path.endswith("/ws/cea_all")

def is_whews_cea_split_endpoint(url: str) -> bool:
    """是否为拆分专用线 /ws/cea 或 /ws/cea-pr（公开版强制关闭，改走 cea_all）。"""
    path = _whews_url_path(url)
    if not is_whews_url(path):
        return False
    if path.endswith("/ws/cea_all"):
        return False
    return (
        path.endswith("/ws/cea")
        or path.endswith("/ws/cea-pr")
        or path.endswith("/ws/cea_pr")
    )

WHEWS_ALL_URL = whews_ws_url("all", WHEWS_HOST_PRIMARY)

WHEWS_CEA_ALL_URL = whews_ws_url("cea_all", WHEWS_HOST_PRIMARY)

WHEWS_CENC_URL = whews_ws_url("cenc", WHEWS_HOST_PRIMARY)

WHEWS_WS_URLS: List[str] = all_whews_ws_urls()

P2PQUAKE_WSS_URL = "wss://api.p2pquake.net/v2/ws"  # P2PQuake 地震情报 WSS 总开关

P2PQUAKE_HISTORY_AGGREGATE_URL = (
    "https://api.p2pquake.net/v2/history?codes=551&codes=552&limit=10"
)

WOLFX_ALL_EEW_URL = "wss://ws-api.wolfx.jp/all_eew"  # Wolfx 聚合（除 CWA 外均走此口）

WOLFX_CWA_EEW_URL = "wss://ws-api.wolfx.jp/cwa_eew"  # Wolfx CWA 单独通道（保险独立建连）

WOLFX_CONNECTABLE_URLS: Tuple[str, ...] = (
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
)

WOLFX_CENC_EQLIST_URL = "wss://ws-api.wolfx.jp/cenc_eqlist"  # Wolfx 中国地震台网地震信息（经 all_eew）

WOLFX_JMA_EQLIST_URL = "wss://ws-api.wolfx.jp/jma_eqlist"  # Wolfx JMA 地震情報（经 all_eew）

WOLFX_VIRTUAL_SOURCE_KEYS: Tuple[str, ...] = (
    WOLFX_CENC_EQLIST_URL,
    WOLFX_JMA_EQLIST_URL,
)

WOLFX_MASTER_KEY = "wolfx://master"  # Wolfx 总开关逻辑键（全局辅助源）

AUX_SOURCES_MASTER_KEY = "aux://master"  # 辅助数据源总开关（Wolfx / P2PQuake / PancakesAPI）

NOWQUAKE_CENCINT_WSS_URL = "wss://api-cencint-public.nowquake.cn/v2/websocket"  # Nowquake CENC 烈度速报 V2

NOWQUAKE_CENCINT_WSS_URL_LEGACY = "wss://api-cencint-public.nowquake.cn/websocket"  # V1（配置迁移用）

PANCAKES_WS_BASE = "wss://api.aloys23.link"

PANCAKES_WS_ALL_URL = f"{PANCAKES_WS_BASE}/api/v1/alert/ws/all"

PANCAKES_WS_ALL_URL_LEGACY = f"{PANCAKES_WS_BASE}/ws/all"

EQSC_WS_URL = "wss://equake.top/v1"

# EQSC 解析开关（与 adapters.eqsc_adapter.EQSC_PARSE_FLAG 值对齐）
EQSC_PARSE_FLAGS: Tuple[str, ...] = (
    "eqsc_parse_jma_eew",
    "eqsc_parse_cea",
    "eqsc_parse_cea_pr",
    "eqsc_parse_cwa_eew",
    "eqsc_parse_jma_report",
    "eqsc_parse_jma_tsunami",
    "eqsc_parse_cenc",
    "eqsc_parse_cenc_ir",
    "eqsc_parse_cwa",
    "eqsc_parse_hko",
    "eqsc_parse_usgs",
    "eqsc_parse_emsc",
    "eqsc_parse_typhoon",
    "eqsc_parse_volcano",
)

def is_eqsc_url(url: str) -> bool:
    """是否为 EQSC（equake.top）地址。"""
    low = (url or "").lower()
    return "equake.top" in low

JIAN_API_HOST_PRIMARY = "api.sismotide.top"

JIAN_API_HOST_BACKUP = "api.jianproject.cloud"

JIAN_API_HOSTS = (JIAN_API_HOST_PRIMARY, JIAN_API_HOST_BACKUP)

JIAN_PROJECT_ALL_URL = f"wss://{JIAN_API_HOST_PRIMARY}/all"

JIAN_ENDPOINT_MODE_AUTO = "auto"

JIAN_ENDPOINT_MODE_PRIMARY = "primary"

JIAN_ENDPOINT_MODE_BACKUP = "backup"

JIAN_LOGICAL_PREFIX = "jian://"

JIAN_MASTER_KEY = f"{JIAN_LOGICAL_PREFIX}master"

_jian_active_host = JIAN_API_HOST_PRIMARY

_jian_fail_streak = 0

def normalize_jian_endpoint_mode(value) -> str:
    v = str(value or "").strip().lower()
    if v in ("primary", "main", "master"):
        return JIAN_ENDPOINT_MODE_PRIMARY
    if v in ("backup", "bak", "secondary"):
        return JIAN_ENDPOINT_MODE_BACKUP
    return JIAN_ENDPOINT_MODE_AUTO

def jian_active_host(mode=None) -> str:
    """按模式返回当前应连的 API 主机。"""
    global _jian_active_host
    m = normalize_jian_endpoint_mode(mode)
    if m == JIAN_ENDPOINT_MODE_PRIMARY:
        return JIAN_API_HOST_PRIMARY
    if m == JIAN_ENDPOINT_MODE_BACKUP:
        return JIAN_API_HOST_BACKUP
    return _jian_active_host if _jian_active_host in JIAN_API_HOSTS else JIAN_API_HOST_PRIMARY

def set_jian_endpoint_mode(mode) -> None:
    """应用设置中的入口模式（热切换时调用）。

    auto 不重置失败计数与当前主机，避免每次重连把自动切换计数清零。
    """
    global _jian_active_host, _jian_fail_streak
    m = normalize_jian_endpoint_mode(mode)
    if m == JIAN_ENDPOINT_MODE_PRIMARY:
        _jian_fail_streak = 0
        _jian_active_host = JIAN_API_HOST_PRIMARY
    elif m == JIAN_ENDPOINT_MODE_BACKUP:
        _jian_fail_streak = 0
        _jian_active_host = JIAN_API_HOST_BACKUP

def note_jian_connect_result(ok: bool, mode=None) -> None:
    """连接结果反馈；仅 auto 连续失败时主↔备翻转。"""
    global _jian_active_host, _jian_fail_streak
    m = normalize_jian_endpoint_mode(mode)
    if m != JIAN_ENDPOINT_MODE_AUTO:
        if ok:
            _jian_fail_streak = 0
        return
    if ok:
        _jian_fail_streak = 0
        return
    _jian_fail_streak += 1
    if _jian_fail_streak < 3:
        return
    _jian_fail_streak = 0
    _jian_active_host = (
        JIAN_API_HOST_BACKUP
        if _jian_active_host == JIAN_API_HOST_PRIMARY
        else JIAN_API_HOST_PRIMARY
    )

def rewrite_jian_api_url(url: str, host: str = None) -> str:
    """把已知 Jian API 主机改写成目标主机。"""
    u = (url or "").strip()
    if not u:
        return u
    target = (host or "").strip() or JIAN_API_HOST_PRIMARY
    low = u.lower()
    for h in JIAN_API_HOSTS:
        if h in low:
            # 仅替换主机名片段
            idx = low.find(h)
            return u[:idx] + target + u[idx + len(h) :]
    return u

JIAN_AUTH_HOST_PRIMARY = "auth.sismotide.top"

JIAN_AUTH_ACCESS_URL_BACKUP = "https://auth.jianproject.cloud/api/access"

JIAN_AUTH_ACCESS_URL_PRIMARY = "https://auth.sismotide.top/api/access"

def jian_auth_host_for_api(api_host=None) -> str:
    """缓存键用的鉴权身份；lk→rt 签发始终走主站。"""
    h = (api_host or "").strip().lower()
    if not h:
        h = (_jian_active_host or JIAN_API_HOST_PRIMARY).lower()
    if h == JIAN_API_HOST_BACKUP or "jianproject.cloud" in h:
        return "auth.jianproject.cloud"
    return JIAN_AUTH_HOST_PRIMARY

def jian_auth_access_url(api_host=None) -> str:
    h = (api_host or "").strip().lower()
    if not h:
        h = (_jian_active_host or JIAN_API_HOST_PRIMARY).lower()
    if h == JIAN_API_HOST_BACKUP or "jianproject.cloud" in h:
        return JIAN_AUTH_ACCESS_URL_BACKUP
    return JIAN_AUTH_ACCESS_URL_PRIMARY

def jian_project_all_url(mode=None) -> str:
    return f"wss://{jian_active_host(mode)}/all"

JIAN_SUB_SOURCE_SPECS: List[Tuple[str, str]] = [
    # 预警
    ("cea", "中国地震预警网"),
    ("cea-pr", "中国地震预警网省级分中心"),
    ("cwa-eew", "台湾中央气象署地震预警"),
    ("jma-eew", "日本气象厅紧急地震速报"),
    ("sa", "美国 ShakeAlert 地震预警"),
    ("kma-eew", "韩国气象厅地震预警"),
    ("early-est", "INGV Early-est 快速定位"),
    # 灾害预警（公开面仍保留）
    ("weather", "中国气象局气象预警"),
    ("nmefc-tsunami", "自然资源部海啸预警"),
    ("jma-tsunami", "日本气象厅津波警报"),
    # 国内速报
    ("cenc", "CENC 中国地震台网中心"),
    ("ningxia", "宁夏地震局"),
    ("yunnan", "云南省地震局"),
    ("shanxi", "山西省地震局"),
    ("beijing", "北京市地震局"),
    ("cwa", "CWA 台湾中央气象署速报"),
    ("jma", "日本气象厅地震情报"),
    ("hko", "HKO 香港天文台"),
    ("kma", "KMA 韩国气象厅速报"),
    # 国际速报（公开 /all 仍保留）
    ("usgs", "USGS 美国地质调查局"),
    ("emsc", "EMSC 欧洲地中海地震中心"),
    ("gfz", "GFZ 德国地学研究中心"),
]

_JIAN_SHORT_TO_INTERNAL_SPECIAL: Dict[str, str] = {
    "early-est": "early_est",
    "jma-eew": "jma",
    "jma": "jma_eq",
    "weather": "weatheralarm",
    "nmefc-tsunami": "tsunami",
    "jma-tsunami": "jma_tsunami",
}

def jian_logical_key(short: str) -> str:
    """Jian 子源逻辑开关键。"""
    return f"{JIAN_LOGICAL_PREFIX}{str(short or '').strip().lower()}"

def jian_short_to_internal(short: str) -> str:
    """Jian 短名 → 内部 source_type（与适配器一致：jma-eew→jma，jma→jma_eq）。"""
    s = str(short or "").strip().lower()
    if s in _JIAN_SHORT_TO_INTERNAL_SPECIAL:
        return _JIAN_SHORT_TO_INTERNAL_SPECIAL[s]
    return s.replace("_", "-")

JIAN_LOGICAL_TO_INTERNAL: Dict[str, str] = {
    jian_logical_key(short): jian_short_to_internal(short)
    for short, _ in JIAN_SUB_SOURCE_SPECS
}

JIAN_INTERNAL_TO_LOGICAL_KEY: Dict[str, str] = {
    internal: key for key, internal in JIAN_LOGICAL_TO_INTERNAL.items()
}

JIAN_SUB_SOURCE_KEYS: List[str] = list(JIAN_LOGICAL_TO_INTERNAL.keys())

JIAN_WARNING_INTERNALS = frozenset(
    {"cea", "cea-pr", "cwa-eew", "jma", "sa", "kma-eew", "early_est"}
)

JIAN_HAZARD_INTERNALS = frozenset(
    {
        "weatheralarm",
        "tsunami",
        "jma_tsunami",
    }
)

JIAN_SHORT_TO_PARSE_FLAG: Dict[str, str] = {
    short: f"jian_parse_{short.replace('-', '_')}"
    for short, _ in JIAN_SUB_SOURCE_SPECS
}

JIAN_INTERNAL_TO_PARSE_FLAG: Dict[str, str] = {
    jian_short_to_internal(short): flag
    for short, flag in JIAN_SHORT_TO_PARSE_FLAG.items()
}

JIAN_ADAPTER_INTERNAL_ALIASES: Dict[str, str] = {
    "jma": "jian_parse_jma_eew",
    "jma_eq": "jian_parse_jma",
}

def jian_parse_flag_for_internal(internal: str) -> Optional[str]:
    """将适配器/报文 source_type 映射到 jian_parse_* 配置字段名。"""
    key = str(internal or "").strip()
    if not key:
        return None
    return JIAN_INTERNAL_TO_PARSE_FLAG.get(key) or JIAN_ADAPTER_INTERNAL_ALIASES.get(key)

P2PQUAKE_HTTP_SOURCE_KEYS: List[str] = [
    P2PQUAKE_HISTORY_AGGREGATE_URL,
]

JIAN_TYPHOON_HTTP = "https://api.sismotide.top/get/typhoon.php"

JIAN_TYPHOON_HTTP_KEYS: List[str] = [JIAN_TYPHOON_HTTP]

def is_jian_project_url(url: str) -> bool:
    """是否为 Jian Project WebSocket URL（主服务器/备服务器）。"""
    low = (url or "").lower().rstrip("/")
    if not low.startswith(("ws://", "wss://")):
        return False
    return any(h in low for h in JIAN_API_HOSTS)

def is_jian_logical_key(key: str) -> bool:
    """是否为 Jian 子源逻辑开关键。"""
    return str(key or "").startswith(JIAN_LOGICAL_PREFIX)

CAPQHT_API_HOST = "api.capquake.top"

CAPQHT_WS_ALL_URL = f"wss://{CAPQHT_API_HOST}/v3/ws/all"

CAPQHT_HTTP_ALL_URL = f"https://{CAPQHT_API_HOST}/v3/all"

CAPQHT_LOGICAL_PREFIX = "capqht://"

CAPQHT_MASTER_KEY = f"{CAPQHT_LOGICAL_PREFIX}all"

CAPQHT_SUB_SOURCE_SPECS: List[Tuple[str, str]] = [
    ("cea", "中国地震预警网"),
    ("cea_pr", "中国地震预警网省级分中心"),
    ("cwa_eew", "台湾中央气象署地震预警"),
    ("jma_eew", "日本气象厅紧急地震速报"),
    ("shakealert", "美国 ShakeAlert 地震预警"),
    ("kma_eew", "韩国气象厅地震预警"),
    ("early_est", "INGV Early-est 快速定位"),
    ("icl", "成都高新减灾研究所预警"),
    ("sasmex_warning", "墨西哥 SASMEX 预警"),
    ("nmefc_tsunami", "自然资源部海啸预警"),
    ("jma_tsunami", "日本气象厅津波警报"),
    ("noaa_tsunami", "NOAA/USGS 海啸预警"),
    ("gdacs_tsunami", "GDACS 海啸预警"),
    ("cenc", "CENC 中国地震台网中心"),
    ("cwa_report", "CWA 台湾中央气象署速报"),
    ("jma_report", "日本气象厅地震情报"),
    ("kma_report", "KMA 韩国气象厅速报"),
    ("hko", "HKO 香港天文台"),
    ("usgs", "USGS 美国地质调查局"),
    ("emsc", "EMSC 欧洲地中海地震中心"),
    ("gfz", "GFZ 德国地学研究中心"),
    ("bcsf", "BCSF 法国中央地震局"),
    ("bmkg", "BMKG 印尼气象气候地球物理局"),
    ("bmkg_intensity", "BMKG 烈度速报"),
    ("geonet", "GeoNet 新西兰地质灾害监测网"),
    ("geonet_dyfi", "GeoNet DYFI"),
    ("geonet_intensity", "GeoNet 烈度"),
    ("tmd", "TMD 泰国气象局"),
    ("phivolcs", "PHIVOLCS 菲律宾火山地震研究所"),
    ("usp", "USP 巴西圣保罗大学"),
    ("funvisis", "FUNVISIS 委内瑞拉"),
    ("cenais", "CENAIS 古巴"),
    ("jma_lpgm", "日本气象厅长周期地震动"),
    ("palert_eq", "P-Alert 地震"),
    ("sasmex_city", "SASMEX 城市烈度"),
    ("sasmex_report", "SASMEX 速报"),
]

_CAPQHT_SHORT_TO_INTERNAL_SPECIAL: Dict[str, str] = {
    "cea_pr": "cea-pr",
    "cwa_eew": "cwa-eew",
    "jma_eew": "jma",
    "shakealert": "sa",
    "kma_eew": "kma-eew",
    "cwa_report": "cwa",
    "jma_report": "jma_eq",
    "kma_report": "kma",
    "nmefc_tsunami": "tsunami",
    "noaa_tsunami": "usgs_tsunami",
}

CAPQHT_TYPE_TO_INTERNAL: Dict[str, str] = {
    short: _CAPQHT_SHORT_TO_INTERNAL_SPECIAL.get(short, short)
    for short, _ in CAPQHT_SUB_SOURCE_SPECS
}

def capqht_short_to_internal(short: str) -> str:
    s = str(short or "").strip().lower().replace("-", "_")
    return _CAPQHT_SHORT_TO_INTERNAL_SPECIAL.get(s, CAPQHT_TYPE_TO_INTERNAL.get(s, s))

CAPQHT_SHORT_TO_PARSE_FLAG: Dict[str, str] = {
    short: f"capqht_parse_{short}" for short, _ in CAPQHT_SUB_SOURCE_SPECS
}

CAPQHT_INTERNAL_TO_PARSE_FLAG: Dict[str, str] = {
    capqht_short_to_internal(short): flag
    for short, flag in CAPQHT_SHORT_TO_PARSE_FLAG.items()
}

def capqht_parse_flag_for_internal(internal: str) -> Optional[str]:
    key = str(internal or "").strip()
    if not key:
        return None
    return CAPQHT_INTERNAL_TO_PARSE_FLAG.get(key)

def is_capqht_url(url: str) -> bool:
    low = (url or "").lower()
    return "api.capquake.top" in low

def is_capqht_all_url(url: str) -> bool:
    path = (url or "").lower().split("#", 1)[0].split("?", 1)[0].rstrip("/")
    return is_capqht_url(path) and path.endswith("/v3/ws/all")

DEFAULT_HTTP_POLL_INTERVALS: Dict[str, int] = {
    P2PQUAKE_HISTORY_AGGREGATE_URL: 2,
    JIAN_TYPHOON_HTTP: 120,  # Jian GET typhoon.php（同 IP 全站 /get 共 1 次/秒限额；默认 120s）
}

ALL_KNOWN_HTTP_SOURCE_KEYS: List[str] = (
    P2PQUAKE_HTTP_SOURCE_KEYS
    + JIAN_TYPHOON_HTTP_KEYS
)

