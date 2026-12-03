# -*- coding: utf-8 -*-
"""全局配置：路径、股票池口径、数据口径。"""
from pathlib import Path

# 仓库根目录（本文件在 config/ 下）
BASE_DIR = Path(__file__).resolve().parent.parent
# 本地数据底座根目录（不进仓库，见 data/README.md）
DATA_DIR = Path.home() / "workspace" / "goals" / "muse-ai" / "data"
DAILY_DIR = DATA_DIR / "daily"
DB_PATH = DATA_DIR / "muse_market.duckdb"

# 数据源（已验证）：同花顺 Financial-API 缓存，前复权日 K
# 位置：~/workspace/backtest-p0/data/daily_klines.jsonl（2022-07-01 至 2026-11-30）
SOURCE_JSONL = Path.home() / "workspace" / "backtest-p0" / "data" / "daily_klines.jsonl"
SOURCE_MANIFEST = Path.home() / "workspace" / "backtest-p0" / "data" / "manifest.json"
CODES_FILE = (
    Path.home() / "workspace" / "goals" /
    "daily-after-close-a-share-screening-and-review" / "hidden_files" / "codes_1130.json"
)

# 股票池：只限主板 + 创业板（用户只能买这两类）。688/689 开头科创板排除；
# 30xxxx 全为创业板（含 302132 中航成飞，2025-02-17 由 300114 更名改码）。
UNIVERSE_SIZE = 3855


def board(code: str) -> str:
    if code.startswith(("688", "689")):
        return "科创板"
    if code.startswith("30"):
        return "创业板"
    if code.startswith("6"):
        return "沪主板"
    if code.startswith("0"):
        return "深主板"
    return "其他"


def in_universe(code: str) -> bool:
    return board(code) in ("沪主板", "深主板", "创业板")
