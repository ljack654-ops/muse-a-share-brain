#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phase 1 数据底座构建（《Muse·破甲 AI 交易大脑》蓝图第一阶段）。

口径（按用户已定决定，写死）：
- 数据源：本地已缓存的同花顺 Financial-API 数据，不用 AkShare、不从网上重新拉行情。
- 股票池：主板 + 创业板。源数据 4221 只里去掉科创板 366 只
  （688 开头 365 只 + 689009 九号公司-WD，689xxx 也是科创板代码段）；
  302132 中航成飞经核实是创业板（2025-02-17 由 300114 中航电测更名改码，
  深交所创业板规则），保留。过滤后应为 3855 只
  （沪主板 1516 + 深主板 1322 + 创业板 1017）。
- 价格：缓存已是前复权（GPT V1.3 建议先存不复权是另一口径，记为已知偏差，
  不重新取数）。
- 成交额：源数据无 amount 字段，用 close × volume 估算（元），审计报告注明。

输出：
- data/daily/<code>.parquet：每只票一个文件，列 date/open/high/low/close/
  volume/amount/ma5/ma20/ma100/vol5/vol20（code 为列）。
- data/muse_market.duckdb：stock_list / stock_daily / stock_indicators。
"""
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

GOAL_DIR = Path.home() / "workspace" / "goals" / "muse-ai"
REPO_DIR = GOAL_DIR / "muse-a-share-brain"
DATA_DIR = GOAL_DIR / "data"
DAILY_DIR = DATA_DIR / "daily"
DB_PATH = DATA_DIR / "muse_market.duckdb"

CODES_FILE = Path.home() / "workspace" / "goals" / "daily-after-close-a-share-screening-and-review" / "hidden_files" / "codes_1130.json"
JSONL_FILE = Path.home() / "workspace" / "backtest-p0" / "data" / "daily_klines.jsonl"

VENV_PY = GOAL_DIR / "venv" / "bin" / "python"


def board(code: str) -> str:
    """按代码前缀定板块。30xxxx 全为创业板（含 302132 中航成飞）；
    688/689 开头全为科创板（含 689009 九号公司-WD）。"""
    if code.startswith(("688", "689")):
        return "科创板"
    if code.startswith("30"):
        return "创业板"
    if code.startswith("6"):
        return "沪主板"
    if code.startswith("0"):
        return "深主板"
    return "其他"


def main() -> None:
    import duckdb

    with open(CODES_FILE, encoding="utf-8") as f:
        names = json.load(f)
    print(f"代码表总数: {len(names)}", flush=True)
    print("板块分布:", dict(Counter(board(c) for c in names)), flush=True)

    keep = {c: n for c, n in names.items() if board(c) in ("沪主板", "深主板", "创业板")}
    print(f"主板+创业板保留: {len(keep)} 只", flush=True)
    assert len(keep) == 3855, f"保留数应为 3855，实际 {len(keep)}"

    DAILY_DIR.mkdir(parents=True, exist_ok=True)

    stats = {"written": 0, "missing_in_jsonl": [], "bars_total": 0,
             "dup_dates_dropped": 0, "min_bars": None, "max_bars": None}
    seen_codes = set()

    with open(JSONL_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            code = rec["code"]
            if code not in keep:
                continue
            seen_codes.add(code)
            bars = rec["bars"]
            df = pd.DataFrame(bars, columns=["date", "open", "high", "low", "close", "volume"])
            df["date"] = pd.to_datetime(df["date"].astype(str), format="%Y%m%d")
            before = len(df)
            df = df.drop_duplicates(subset=["date"], keep="first")
            stats["dup_dates_dropped"] += before - len(df)
            df = df.sort_values("date").reset_index(drop=True)
            df["code"] = code
            df["amount"] = (df["close"] * df["volume"]).round(2)
            df["ma5"] = df["close"].rolling(5).mean()
            df["ma20"] = df["close"].rolling(20).mean()
            df["ma100"] = df["close"].rolling(100).mean()
            df["vol5"] = df["volume"].rolling(5).mean()
            df["vol20"] = df["volume"].rolling(20).mean()
            df = df[["code", "date", "open", "high", "low", "close", "volume",
                     "amount", "ma5", "ma20", "ma100", "vol5", "vol20"]]
            df.to_parquet(DAILY_DIR / f"{code}.parquet", index=False)
            stats["written"] += 1
            stats["bars_total"] += len(df)
            n = len(df)
            stats["min_bars"] = n if stats["min_bars"] is None else min(stats["min_bars"], n)
            stats["max_bars"] = n if stats["max_bars"] is None else max(stats["max_bars"], n)

    stats["missing_in_jsonl"] = sorted(set(keep) - seen_codes)
    print("写出 parquet:", stats["written"], "总 bars:", stats["bars_total"], flush=True)
    print("bars 最少/最多:", stats["min_bars"], "/", stats["max_bars"], flush=True)
    print("重复日期剔除:", stats["dup_dates_dropped"], flush=True)
    print("代码表中有、JSONL 中无:", stats["missing_in_jsonl"], flush=True)
    assert stats["written"] == len(keep), "写出数与保留数不一致"
    assert not stats["missing_in_jsonl"], "有保留代码在 JSONL 中缺失"

    # 建 DuckDB：直接读 parquet 通配符
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))
    con.execute(f"""
        CREATE TABLE stock_daily AS
        SELECT code, date, open, high, low, close, volume, amount
        FROM read_parquet('{DAILY_DIR}/*.parquet')
    """)
    con.execute(f"""
        CREATE TABLE stock_indicators AS
        SELECT code, date, ma5, ma20, ma100, vol5, vol20
        FROM read_parquet('{DAILY_DIR}/*.parquet')
    """)
    rows = []
    for code, name in sorted(keep.items()):
        rows.append((code, name, board(code), None, None))
    con.execute("CREATE TABLE stock_list (code VARCHAR PRIMARY KEY, name VARCHAR, "
                "market VARCHAR, industry VARCHAR, list_date DATE)")
    con.executemany("INSERT INTO stock_list VALUES (?, ?, ?, ?, ?)", rows)
    con.execute("CREATE UNIQUE INDEX idx_daily_code_date ON stock_daily (code, date)")
    con.execute("CREATE UNIQUE INDEX idx_ind_code_date ON stock_indicators (code, date)")
    for t in ("stock_list", "stock_daily", "stock_indicators"):
        print(t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0], flush=True)
    print("日期范围:",
          con.execute("SELECT MIN(date), MAX(date) FROM stock_daily").fetchone(), flush=True)
    con.close()
    with open(GOAL_DIR / "hidden_files" / "phase1-build-stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print("BUILD OK", flush=True)


if __name__ == "__main__":
    main()
