# -*- coding: utf-8 -*-
"""
日志模块 — 写入 C:/Users/<用户名>/storyboard-ai/app.log
"""
import os
from datetime import datetime


def _get_log_path():
    log_dir = os.path.join(os.path.expanduser("~"), "storyboard-ai")
    os.makedirs(log_dir, exist_ok=True)
    return os.path.join(log_dir, "app.log")


def _write(level: str, msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{ts} [{level}] {msg}\n"
    try:
        with open(_get_log_path(), "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass  # 日志写失败不影响主流程


def info(msg: str):
    _write("INFO", msg)


def warn(msg: str):
    _write("WARN", msg)


def error(msg: str):
    _write("ERROR", msg)
