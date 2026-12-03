#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phase 1 数据审计：总数、重复、缺失、OHLC 逻辑、异常值、指标完整性。

交易日历取上证指数日 K（本地 index_klines.json，1071 个交易日）。
缺失定义：某只票在其首根至末根 K 线之间，交易日历上有日期但该票无 K 线
（停牌、未上市均计入缺失并单独说明，不直接认定数据丢失）。

输出：
- <goal>/hidden_files/phase1-audit.json（机器可读结果）
- <goal>/hidden_files/phase1-audit-2026-12-03.md（审计报告）
"""
import json
from collections import Counter
from pathlib import Path

import duckdb
import pandas as pd

GOAL_DIR = Path.home() / "workspace" / "goals" / "muse-ai"
DB_PATH = GOAL_DIR / "data" / "muse_market.duckdb"
INDEX_FILE = Path.home() / "workspace" / "backtest-p0" / "data" / "index_klines.json"
OUT_JSON = GOAL_DIR / "hidden_files" / "phase1-audit.json"
OUT_MD = GOAL_DIR / "hidden_files" / "phase1-audit-2026-12-03.md"


def main() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    res = {}

    res["stock_list_count"] = con.execute("SELECT COUNT(*) FROM stock_list").fetchone()[0]
    res["stock_daily_rows"] = con.execute("SELECT COUNT(*) FROM stock_daily").fetchone()[0]
    res["indicators_rows"] = con.execute("SELECT COUNT(*) FROM stock_indicators").fetchone()[0]
    dmin, dmax = con.execute("SELECT MIN(date), MAX(date) FROM stock_daily").fetchone()
    res["date_range"] = [str(dmin), str(dmax)]

    # 唯一性：distinct (code,date) 数应等于总行数
    res["distinct_code_date"] = con.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT code, date FROM stock_daily)").fetchone()[0]
    res["duplicate_code_date"] = res["stock_daily_rows"] - res["distinct_code_date"]

    # OHLC 逻辑与非法值
    checks = {
        "high_lt_low": "high < low",
        "high_lt_open_close": "high < GREATEST(open, close)",
        "low_gt_open_close": "low > LEAST(open, close)",
        "nonpositive_price": "open <= 0 OR high <= 0 OR low <= 0 OR close <= 0",
        "negative_volume": "volume < 0",
        "zero_volume_days": "volume = 0",
    }
    res["ohlc_violations"] = {}
    for k, cond in checks.items():
        res["ohlc_violations"][k] = con.execute(
            f"SELECT COUNT(*) FROM stock_daily WHERE {cond}").fetchone()[0]

    # 指标空值（应为每只票前 4/19/99 根的窗口未满）
    res["indicator_nulls"] = {}
    for col, window in (("ma5", 5), ("ma20", 20), ("ma100", 100),
                        ("vol5", 5), ("vol20", 20)):
        res["indicator_nulls"][col] = con.execute(
            f"SELECT COUNT(*) FROM stock_indicators WHERE {col} IS NULL").fetchone()[0]
    res["expected_nulls_per_col"] = {
        "ma5": res["stock_list_count"] * 4, "ma20": res["stock_list_count"] * 19,
        "ma100": res["stock_list_count"] * 99, "vol5": res["stock_list_count"] * 4,
        "vol20": res["stock_list_count"] * 19}

    # 涨跌幅异常：|日收益| > 21%（主板 ±10%、创业板 ±20% 涨跌幅限制；
    # 超限只可能出现在上市首日、复牌等情形，或为数据错误，逐只列出核查）
    ret = con.execute("""
        SELECT code, date, close,
               close / LAG(close) OVER (PARTITION BY code ORDER BY date) - 1 AS ret
        FROM stock_daily
    """).fetch_df()
    ret = ret.dropna(subset=["ret"])
    out = ret[ret["ret"].abs() > 0.21].copy()
    out["ret"] = out["ret"].round(4)
    res["return_outliers_gt21pct"] = len(out)
    res["return_outlier_examples"] = out.sort_values(
        "ret", key=lambda s: s.abs(), ascending=False).head(20).to_dict("records")
    for r in res["return_outlier_examples"]:
        r["date"] = str(r["date"])
    res["return_range"] = [round(float(ret["ret"].min()), 4), round(float(ret["ret"].max()), 4)]

    # 缺失：以指数交易日历为准
    with open(INDEX_FILE, encoding="utf-8") as f:
        idx = json.load(f)
    cal = sorted({b[0] for b in idx["000001"]["bars"]})
    cal_set = set(cal)
    res["calendar_trading_days"] = len(cal)
    df = con.execute("SELECT code, date FROM stock_daily").fetch_df()
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y%m%d").astype(int)
    missing_counts = {}
    for code, g in df.groupby("code"):
        dates = set(g["date"])
        first, last = min(dates), max(dates)
        expected = {d for d in cal_set if first <= d <= last}
        missing_counts[code] = len(expected - dates)
    mc = pd.Series(missing_counts)
    res["missing_days_total"] = int(mc.sum())
    res["missing_days_distribution"] = {
        "0": int((mc == 0).sum()),
        "1-5": int(((mc >= 1) & (mc <= 5)).sum()),
        "6-20": int(((mc >= 6) & (mc <= 20)).sum()),
        "21-100": int(((mc >= 21) & (mc <= 100)).sum()),
        ">100": int((mc > 100).sum()),
    }
    res["missing_days_worst10"] = [
        {"code": c, "missing_days": int(n)} for c, n in mc.sort_values(ascending=False).head(10).items()
    ]
    bars = df.groupby("code").size()
    res["bars_per_stock"] = {"min": int(bars.min()), "max": int(bars.max()),
                             "median": float(bars.median())}
    res["stocks_lt200_bars"] = int((bars < 200).sum())

    # amount 抽查：amount 应等于 close*volume（四舍五入）
    sample = con.execute("""
        SELECT code, date, close, volume, amount,
               ROUND(close * volume, 2) AS calc
        FROM stock_daily WHERE abs(amount - ROUND(close * volume, 2)) > 0.01
        LIMIT 5
    """).fetchall()
    res["amount_mismatch_rows"] = con.execute("""
        SELECT COUNT(*) FROM stock_daily
        WHERE abs(amount - ROUND(close * volume, 2)) > 0.01
    """).fetchone()[0]

    con.close()
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2, default=str)

    lines = []
    lines.append("# Phase 1 数据审计报告（2026-12-03）\n")
    lines.append("数据来源：同花顺 Financial-API 缓存（前复权），"
                 "`~/workspace/backtest-p0/data/daily_klines.jsonl`，"
                 "2022-07-01 至 2026-11-30。")
    lines.append("股票池：主板 + 创业板 3855 只（沪主板 1516、深主板 1322、"
                 "创业板 1017，含 302132 中航成飞；科创板 366 只已排除）。")
    lines.append("成交额 `amount` 为 `close × volume` 估算值（源数据无成交额字段），"
                 "非交易所公布值。\n")
    lines.append("## 总量")
    lines.append(f"- stock_list：{res['stock_list_count']} 只")
    lines.append(f"- stock_daily：{res['stock_daily_rows']} 行")
    lines.append(f"- stock_indicators：{res['indicators_rows']} 行")
    lines.append(f"- 日期范围：{res['date_range'][0]} 至 {res['date_range'][1]}")
    lines.append(f"- 交易日历（上证指数）：{res['calendar_trading_days']} 个交易日")
    lines.append(f"- 每只票 bars：最少 {res['bars_per_stock']['min']}、"
                 f"最多 {res['bars_per_stock']['max']}、"
                 f"中位 {res['bars_per_stock']['median']}；"
                 f"<200 根的有 {res['stocks_lt200_bars']} 只\n")
    lines.append("## 唯一性")
    lines.append(f"- (code, date) 去重后 {res['distinct_code_date']} 行，"
                 f"重复 {res['duplicate_code_date']} 行\n")
    lines.append("## OHLC 逻辑与非法值")
    for k, v in res["ohlc_violations"].items():
        lines.append(f"- {k}：{v} 行")
    lines.append("")
    lines.append("## 指标空值（窗口未满的正常空值）")
    for col in ("ma5", "ma20", "ma100", "vol5", "vol20"):
        lines.append(f"- {col}：实际空 {res['indicator_nulls'][col]}，"
                     f"预期 {res['expected_nulls_per_col'][col]}")
    lines.append("")
    lines.append("## 涨跌幅异常（|日收益| > 21%）")
    lines.append(f"- 共 {res['return_outliers_gt21pct']} 行，"
                 f"日收益范围 {res['return_range'][0]} 至 {res['return_range'][1]}")
    lines.append("- 前 20 行（按 |收益| 排序，需人工核查是否为上市首日/复牌或数据错误）：")
    for r in res["return_outlier_examples"]:
        lines.append(f"  - {r['code']} {r['date']} 收 {r['close']} 日收益 {r['ret']:.2%}")
    lines.append("")
    lines.append("## 缺失（交易日历口径）")
    lines.append(f"- 缺失总天数：{res['missing_days_total']}")
    lines.append(f"- 分布：{res['missing_days_distribution']}")
    lines.append("- 缺失最多的 10 只：")
    for m in res["missing_days_worst10"]:
        lines.append(f"  - {m['code']}：缺 {m['missing_days']} 天")
    lines.append("\n缺失主因是停牌与上市日晚于 2022-07-01，不直接认定数据丢失。")
    lines.append("")
    lines.append("## 成交额估算核对")
    lines.append(f"- amount 与 close×volume 不一致的行：{res['amount_mismatch_rows']} 行")
    lines.append("")
    lines.append("## 结论")
    lines.append("见 Phase 1 报告。")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("AUDIT OK ->", OUT_JSON, " & ", OUT_MD, flush=True)
    print(json.dumps({k: v for k, v in res.items()
                      if k not in ("return_outlier_examples",)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
