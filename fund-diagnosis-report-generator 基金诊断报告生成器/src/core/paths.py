# -*- coding: utf-8 -*-
"""项目路径常量单一真相源。

原先每个模块各自 `Path(__file__).resolve().parent` 定义 ROOT, 并各自
`sys.path.insert` 塞路径, 容易不一致。本模块集中定义所有目录常量,
并提供 ensure_on_path() 让调用方按需把目录加入 sys.path。

注意: 项目根目录名是中文, 不能作为包名 import, 因此本项目不采用包 +
相对导入, 仍用 sys.path + 顶层模块导入, 但收敛到这里管理。

结构: paths.py 位于 core/ 子目录, 故 PROJECT_ROOT 取 .parent.parent。
主程序入口(根目录的 fund_report_integrated_gui.py)负责 bootstrap:
把 core/ 加入 sys.path 后才能 import 本模块。
"""
from __future__ import annotations

import sys
from pathlib import Path

# 项目根(core/ 的父目录)。
if getattr(sys, "frozen", False):
    # PyInstaller 发布版把可写输出和 HTML/CSS 模板放在 exe 旁边。
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
H5_REPORT_DIR = PROJECT_ROOT / "h5_report"
H5_BACKEND_DIR = H5_REPORT_DIR / "backend"
H5_FRONTEND_DIR = H5_REPORT_DIR / "frontend"
DB_LAYER_DIR = PROJECT_ROOT / "db_layer"   # 自家 DB 适配层
OUTPUTS_DIR = PROJECT_ROOT / "outputs"


def ensure_on_path(*dirs: Path) -> None:
    """把给定目录加入 sys.path(去重, 不改变顺序优先级问题)。"""
    for d in dirs:
        d = str(d)
        if d and d not in sys.path:
            sys.path.insert(0, d)


def ensure_project_root() -> None:
    """便捷: 把项目根加入 sys.path, 供子目录模块 import 顶层模块。"""
    ensure_on_path(PROJECT_ROOT)


def ensure_core() -> None:
    """便捷: 把 core/ 加入 sys.path(供子目录模块 import core 内模块)。"""
    ensure_on_path(CORE_DIR)
