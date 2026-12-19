#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WebSocket 管理器共享常量。"""
from __future__ import annotations

from config import (
    P2PQUAKE_HISTORY_AGGREGATE_URL,
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
)

# P2PQuake HTTP 聚合接口：551 地震情报 / 552 津波预报
P2PQUAKE_HISTORY_URL = P2PQUAKE_HISTORY_AGGREGATE_URL
P2PQUAKE_WSS_URL = "wss://api.p2pquake.net/v2/ws"

HEARTBEAT_TIMEOUT_SECONDS = {
    "whews": 90,
    "jian": 90,
    "capqht": 90,
    "wolfx": 90,
    "nowquake": 90,  # 服务端约 60s 发一次 heartbeat
    "p2pquake": 120,
    "eqsc": 45,  # 服务端心跳，客户端需原样回传
    "pancakes": 120,
}

# all_eew 聚合端：建连后查询各子源（不含 CWA；CWA 有独立 wss …/cwa_eew 端点）
# 列表速报 query_cenceqlist / query_jmaeqlist 亦发往 all_eew（见 _wolfx_all_eew_query_commands）
WOLFX_ALL_EEW_QUERY_COMMANDS = (
    "query_sceew",
    "query_jmaeew",
    "query_fjeew",
    "query_cqeew",
    "query_cenceew",
)
# query_cwaeew 仅对应 wss://ws-api.wolfx.jp/cwa_eew，切勿发往 all_eew
WOLFX_CWA_EEW_QUERY_COMMANDS = ("query_cwaeew",)

# Wolfx 建连后错峰查询：发一条 → 等到业务回包（或超时）→ 间隔 1s 再发下一条，避免连发 query 阻塞服务端
WOLFX_QUERY_STAGGER_INTERVAL_SEC = 1.0
WOLFX_QUERY_RESPONSE_DEADLINE_SEC = 20.0
WOLFX_QUERY_RECV_CHUNK_SEC = 2.0
WOLFX_EEW_JSON_TYPES = frozenset(
    {"jma_eew", "sc_eew", "fj_eew", "cenc_eew", "cq_eew", "cwa_eew"}
)
WOLFX_LIST_JSON_TYPES = frozenset(
    {"cenc_eqlist", "jma_eqlist", "jma_tsunami", "jma_special_eq"}
)
WOLFX_DIRECT_SOURCE_TYPES = (
    "wolfx_jma_eew",
    "wolfx_sc_eew",
    "wolfx_fj_eew",
    "wolfx_cenc_eew",
    "wolfx_cq_eew",
    "wolfx_cwa_eew",
    "wolfx_cenc",
    "wolfx_jma_eqlist",
    "wolfx_jma_tsunami",
    "wolfx_jma_special_eq",
)
# cwa_eew 建连后等待 all_eew 首轮错峰 query 完成再发 query_cwaeew，避免两条 Wolfx 线并行抢收/抢发
WOLFX_CWA_WAIT_ALL_EEW_BOOTSTRAP_SEC = 120.0
# 热停连时等待 close / cancel 的上限，避免某路卡死拖住整次重载
RELOAD_STOP_TIMEOUT_SEC = 5.0
# 实际建连的 Wolfx 端点：除 CWA 外一律 all_eew
WOLFX_URLS = frozenset(
    {
        WOLFX_ALL_EEW_URL,
        WOLFX_CWA_EEW_URL,
    }
)
