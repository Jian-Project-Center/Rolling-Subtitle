#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台风实况字幕句式。"""
from __future__ import annotations

from typing import Any, Dict

from utils.logger import get_logger

logger = get_logger()

def format_typhoon_live_message(proc, data: Dict[str, Any]):
    """格式化台风实况数据"""
    organization = (data.get('organization') or '台风实时与历史数据').strip()
    time_point = (data.get('Time') or data.get('shock_time') or '').strip()
    name = (data.get('Name') or data.get('place_name') or '').strip()
    enname = (data.get('Enname') or data.get('enname') or '').strip()
    ckposition = (data.get('Ckposition') or data.get('ckposition') or '').strip()
    power = (data.get('Power') or data.get('power') or '').strip()
    speed = (data.get('Speed') or data.get('speed') or '').strip()
    strong = (data.get('Strong') or data.get('strong') or '').strip()
    pressure = (data.get('Pressure') or data.get('pressure') or '').strip()
    movespeed = (data.get('Movespeed') or data.get('movespeed') or '').strip()
    movedirection = (data.get('Movedirection') or data.get('movedirection') or '').strip()
    jl = (data.get('Jl') or data.get('jl') or '').strip()

    header = f"【{organization}】"
    bits = []
    if time_point:
        bits.append(time_point)
    title = f"台风“{name}”" if name else "台风"
    if enname:
        title += f"（{enname}）"
    bits.append(f"{title}的中心位于{ckposition}" if ckposition else title)
    if power or speed:
        wind = f"中心附近最大风力{power}级" if power else "中心附近最大风力"
        if speed:
            wind += f"（{speed}米/秒）"
        bits.append(wind)
    if strong:
        bits.append(f"强度为{strong}")
    if pressure:
        bits.append(f"中心气压{pressure} hPa")
    if movespeed or movedirection:
        move = "将以"
        if movespeed:
            move += f"{movespeed}公里/小时的速度"
        if movedirection:
            move += f"向{movedirection}移动" if movespeed else f"向{movedirection}方向移动"
        bits.append(move)
    if jl:
        bits.append(jl)
    message_body = "，".join(bits) + "。"
    message = f"{header}{message_body}"
    return message

