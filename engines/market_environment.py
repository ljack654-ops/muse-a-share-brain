# -*- coding: utf-8 -*-
"""市场环境引擎：大盘评分 / 空仓解除 / 再防御（可回测版，2026-12-17）。

口径来源：每日复盘现行规则（用户 2026-11-23 定评分框架，
2026-12-09 改定空仓解除条件四与再防御跌停口径）。

重要说明：现行复盘评分五项只有权重与分档成文，逐项打分细则
此前靠复盘临场判断、未成文。本引擎把五项写成可复现的
机械规则（见 score_day），属于对现行口径的近似复现，
不是复盘原分的逐日复刻。回测结论只验证这套机械规则的区分度。

评分 100 分制五项：
- 指数趋势 25：上证、沪深300 各 12.5（站上 MA5/MA20/MA100、
  MA5>MA20、MA20 五日斜率向上）。现行复盘看七大指数，
  历史数据只有上证与沪深300 两只指数，此为数据缺口。
- 成交量能 20：两市成交额（个股 close*volume 估算合计）
  相对 20 日均额 + 绝对水平（1.9 万亿线）。
- 市场广度 20：红盘率 + 涨停家数 + 跌停家数。
- 短线情绪 20：涨停家数 + 晋级率（昨日涨停今日再涨停占比）
  + 非 ST 跌停家数。封板率/炸板历史无数据，未纳入。
- 赚钱效应 15：昨日涨停股今日收益中位数与均值。

分档：80-100 增量主升 / 65-79 强势震荡 / 50-64 缩量轮动 /
35-49 弱势退潮 / 0-34 恐慌空仓。

空仓解除 5 条件（>=3 条解除）：
  1 跌停 <=10 只；2 红盘率 >=50%；3 成交额 >=1.9 万亿；
  4 昨日涨停股今日中位数 >=0 或均值 >=+3%（2026-12-09 改定）；
  5 上证守住 MA20。
再防御（任一触发）：非 ST 跌停 >5 只（2026-12-09 改定）；
  红盘率 <40%；上证收盘跌破 MA5。

涨跌停判定：主板涨幅 >=9.5%（跌幅 <=-9.5%），创业板 >=19.5%
（<=-19.5%），且收盘价等于当日最高/最低价（容差 0.1%）。
ST 按当前股票名称含 ST 判定，历史 ST 状态无数据，为近似。
|日收益|>21% 的异常行（前复权因子异常）剔除。
"""
import numpy as np

BANDS = [(80, "增量主升"), (65, "强势震荡"), (50, "缩量轮动"),
         (35, "弱势退潮"), (0, "恐慌空仓")]


def band_of(score):
    for lo, name in BANDS:
        if score >= lo:
            return name
    return "恐慌空仓"


def _clip01(x):
    return float(min(1.0, max(0.0, x)))


def _index_trend(close, ma5, ma20, ma100, ma20_5d_ago):
    s = 0.0
    if close > ma5:
        s += 3.0
    if close > ma20:
        s += 3.0
    if close > ma100:
        s += 3.0
    if ma5 > ma20:
        s += 2.0
    if ma20 > ma20_5d_ago:
        s += 1.5
    return s  # 满分 12.5


def score_day(f):
    """f: 当日特征 dict，返回 (总分, 五项分 dict)。"""
    trend = (_index_trend(f["sse_close"], f["sse_ma5"], f["sse_ma20"],
                          f["sse_ma100"], f["sse_ma20_5d"])
             + _index_trend(f["csi_close"], f["csi_ma5"], f["csi_ma20"],
                            f["csi_ma100"], f["csi_ma20_5d"]))
    ratio = f["amount"] / f["amount_ma20"] if f["amount_ma20"] else 0
    level = (8 if f["amount"] >= 1.9e12 else 6 if f["amount"] >= 1.5e12
             else 4 if f["amount"] >= 1.2e12 else 3 if f["amount"] >= 1.0e12
             else 2 if f["amount"] >= 0.8e12 else 1)
    volume = _clip01((ratio - 0.6) / 0.8) * 12 + level
    breadth = (f["red_rate"] * 12 + _clip01(f["limit_up"] / 80) * 4
               + (1 - _clip01(f["limit_down"] / 50)) * 4)
    emotion = (_clip01(f["limit_up"] / 100) * 8
               + _clip01(f["promotion_rate"]) * 7
               + (1 - _clip01(f["limit_down_nonst"] / 30)) * 5)
    profit = (_clip01((f["yday_lu_median"] + 0.03) / 0.06) * 9
              + _clip01((f["yday_lu_mean"] + 0.03) / 0.08) * 6)
    parts = {"指数趋势": trend, "成交量能": volume, "市场广度": breadth,
             "短线情绪": emotion, "赚钱效应": profit}
    return sum(parts.values()), parts


def release_conditions(f):
    """空仓解除 5 条件，返回 (满足条数, 明细 list[bool])。"""
    conds = [
        f["limit_down"] <= 10,
        f["red_rate"] >= 0.50,
        f["amount"] >= 1.9e12,
        f["yday_lu_median"] >= 0 or f["yday_lu_mean"] >= 0.03,
        f["sse_close"] >= f["sse_ma20"],
    ]
    return sum(conds), conds


def redefense_triggered(f):
    """再防御任一触发返回 True。"""
    return (f["limit_down_nonst"] > 5
            or f["red_rate"] < 0.40
            or f["sse_close"] < f["sse_ma5"])
