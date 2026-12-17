# -*- coding: utf-8 -*-
"""大盘评分区分度回测（2026-12-17）。

数据：同花顺 Financial-API 前复权日K缓存
~/workspace/backtest-p0/data/daily_klines.jsonl（4221 只，
2022-07-01 至 2026-11-30）+ index_klines.json（上证/沪深300）。
股票池过滤主板+创业板（去 688/689 科创板、北交所）。
信号日 t 收盘算分，未来收益从 t 收盘起算 1/3/5/10 日；
策略模拟信号次日生效，防未来函数。
输出 docs/market-score-backtest-results.json。
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from engines.market_environment import (band_of, redefense_triggered,
                                        release_conditions, score_day)

DATA = os.path.expanduser("~/workspace/backtest-p0/data")


def keep(code):
    return code[:2] in ("60", "00", "30")  # 主板+创业板，去科创/北交


def load():
    idx = json.load(open(os.path.join(DATA, "index_klines.json")))
    dates = [b[0] for b in idx["000001"]["bars"]]
    didx = {d: i for i, d in enumerate(dates)}
    n = len(dates)
    sse = np.array([b[4] for b in idx["000001"]["bars"]], float)
    csi = np.array([b[4] for b in idx["000300"]["bars"]], float)
    stocks = []
    with open(os.path.join(DATA, "daily_klines.jsonl")) as fh:
        for line in fh:
            r = json.loads(line)
            if not keep(r["code"]):
                continue
            close = np.full(n, np.nan)
            high = np.full(n, np.nan)
            low = np.full(n, np.nan)
            vol = np.zeros(n)
            for d, o, h, l, c, v in r["bars"]:
                i = didx.get(d)
                if i is not None:
                    close[i], high[i], low[i], vol[i] = c, h, l, v
            stocks.append((r["code"], "ST" in r["name"].upper(),
                           close, high, low, vol))
    return dates, sse, csi, stocks


def ma(x, w):
    out = np.full(len(x), np.nan)
    c = np.nancumsum(np.where(np.isnan(x), 0, x))
    cnt = np.cumsum(~np.isnan(x))
    for i in range(len(x)):
        j = i - w
        s = c[i] - (c[j] if j >= 0 else 0)
        k = cnt[i] - (cnt[j] if j >= 0 else 0)
        if k == w:
            out[i] = s / w
    return out


def main():
    dates, sse, csi, stocks = load()
    n = len(dates)
    print(f"股票 {len(stocks)} 只，交易日 {n}，{dates[0]}~{dates[-1]}")
    C = np.array([s[2] for s in stocks])
    H = np.array([s[3] for s in stocks])
    L = np.array([s[4] for s in stocks])
    V = np.array([s[5] for s in stocks])
    is_st = np.array([s[1] for s in stocks])
    chinext = np.array([s[0].startswith("30") for s in stocks])
    prev = np.roll(C, 1, axis=1)
    prev[:, 0] = np.nan
    ret = C / prev - 1
    ret[np.abs(ret) > 0.21] = np.nan  # 前复权异常行剔除
    valid = ~np.isnan(ret)
    thr = np.where(chinext, 0.195, 0.095)[:, None]
    limit_up = valid & (ret >= thr) & (C >= H * 0.999)
    limit_down = valid & (ret <= -thr) & (C <= L * 1.001)
    amount = np.nansum(np.where(valid, C * V, 0), axis=0)
    red_rate = np.nansum(valid & (ret > 0), axis=0) / np.maximum(valid.sum(0), 1)
    eq_ret = np.nanmean(np.where(valid, ret, np.nan), axis=0)  # 等权日收益

    sse_ma = {w: ma(sse, w) for w in (5, 20, 100)}
    csi_ma = {w: ma(csi, w) for w in (5, 20, 100)}
    amt_ma20 = ma(amount, 20)

    rows = []
    for t in range(105, n - 10):
        ylu = limit_up[:, t - 1]
        yret = ret[ylu, t]
        yret = yret[~np.isnan(yret)]
        if len(yret) == 0:
            continue
        f = {
            "sse_close": sse[t], "sse_ma5": sse_ma[5][t],
            "sse_ma20": sse_ma[20][t], "sse_ma100": sse_ma[100][t],
            "sse_ma20_5d": sse_ma[20][t - 5],
            "csi_close": csi[t], "csi_ma5": csi_ma[5][t],
            "csi_ma20": csi_ma[20][t], "csi_ma100": csi_ma[100][t],
            "csi_ma20_5d": csi_ma[20][t - 5],
            "amount": amount[t], "amount_ma20": amt_ma20[t],
            "red_rate": red_rate[t],
            "limit_up": int(limit_up[:, t].sum()),
            "limit_down": int(limit_down[:, t].sum()),
            "limit_down_nonst": int(limit_down[~is_st, t].sum()),
            "promotion_rate": float(limit_up[ylu, t].mean()),
            "yday_lu_median": float(np.median(yret)),
            "yday_lu_mean": float(np.mean(yret)),
        }
        score, parts = score_day(f)
        rel, _ = release_conditions(f)
        fwd = {h: sse[t + h] / sse[t] - 1 for h in (1, 3, 5, 10)}
        fwd_eq = {h: float(np.prod(1 + eq_ret[t + 1:t + h + 1]) - 1)
                  for h in (1, 3, 5, 10)}
        dd10 = float(np.min(sse[t + 1:t + 11]) / sse[t] - 1)
        rows.append({"date": dates[t], "score": score, "band": band_of(score),
                     "release": rel, "redefense": bool(redefense_triggered(f)),
                     "fwd": fwd, "fwd_eq": fwd_eq, "dd10": dd10,
                     "sse_ret_next": sse[t + 1] / sse[t] - 1})
    print(f"有效信号日 {len(rows)}，{rows[0]['date']}~{rows[-1]['date']}")

    def agg(sel):
        if not sel:
            return {"n": 0}
        out = {"n": len(sel)}
        for h in (1, 3, 5, 10):
            v = np.array([r["fwd"][h] for r in sel])
            out[f"fwd{h}_mean"] = round(float(v.mean()) * 100, 3)
            out[f"fwd{h}_win"] = round(float((v > 0).mean()) * 100, 1)
            out[f"fwd{h}_eq_mean"] = round(
                float(np.mean([r["fwd_eq"][h] for r in sel])) * 100, 3)
        out["dd10_mean"] = round(float(np.mean([r["dd10"] for r in sel])) * 100, 3)
        out["dd10_worst"] = round(float(np.min([r["dd10"] for r in sel])) * 100, 2)
        return out

    bands = ["增量主升", "强势震荡", "缩量轮动", "弱势退潮", "恐慌空仓"]
    result = {
        "coverage": {"stocks": len(stocks), "signal_days": len(rows),
                     "from": rows[0]["date"], "to": rows[-1]["date"],
                     "data_window": [dates[0], dates[-1]]},
        "bands": {b: agg([r for r in rows if r["band"] == b]) for b in bands},
        "release_ge3_no_redef": agg([r for r in rows if r["release"] >= 3
                                     and not r["redefense"]]),
        "release_lt3_or_redef": agg([r for r in rows if r["release"] < 3
                                     or r["redefense"]]),
        "redefense_on": agg([r for r in rows if r["redefense"]]),
        "redefense_off": agg([r for r in rows if not r["redefense"]]),
        "all": agg(rows),
    }
    scores = np.array([r["score"] for r in rows])
    for h in (1, 3, 5, 10):
        v = np.array([r["fwd"][h] for r in rows])
        result[f"corr_score_fwd{h}"] = round(float(np.corrcoef(scores, v)[0, 1]), 4)
    # 策略模拟：信号次日生效，解除且无再防御持有上证，否则空仓
    hold = np.array([r["release"] >= 3 and not r["redefense"] for r in rows])
    nxt = np.array([r["sse_ret_next"] for r in rows])
    strat = np.cumprod(1 + np.where(hold, nxt, 0))
    bench = np.cumprod(1 + nxt)
    def mdd(x):
        peak = np.maximum.accumulate(x)
        return float(np.min(x / peak - 1))
    result["strategy"] = {
        "hold_days_pct": round(float(hold.mean()) * 100, 1),
        "total_return_pct": round(float(strat[-1] - 1) * 100, 2),
        "max_drawdown_pct": round(mdd(strat) * 100, 2),
        "bench_total_return_pct": round(float(bench[-1] - 1) * 100, 2),
        "bench_max_drawdown_pct": round(mdd(bench) * 100, 2),
    }
    # 分数分布
    result["score_dist"] = {b: int(sum(1 for r in rows if r["band"] == b))
                            for b in bands}
    out = os.path.join(os.path.dirname(__file__), "..", "docs",
                       "market-score-backtest-results.json")
    json.dump(result, open(out, "w"), ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
