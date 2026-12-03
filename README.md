# Muse·破甲 AI 交易大脑

规则式、可回测的 A 股研究与交易大脑。按《A股交易认知引擎——破甲版》十步顺序，
把判断变成有证据、可复现、可验证的研究系统，而不是每天给出一堆代码的选股机器。

## 建设路线（蓝图 V1.0–V2.2，股票专用，先设计完整架构再分阶段实施）

| 阶段 | 内容 | 状态 |
|---|---|---|
| 1 | 数据底座：Parquet + DuckDB，全市场日 K、均线均量、数据审计 | ✅ 完成（2026-12-03） |
| 2 | 市场环境引擎：指数趋势、市场广度、成交活跃度、涨跌停结构 | 计划中 |
| 3 | 情绪周期引擎 | 计划中 |
| 4 | 量价承接引擎 | 计划中 |
| 5 | 板块与龙头引擎 | 计划中 |
| 6 | 个股主升浪雷达 | 计划中 |
| 7 | 量化回测与交易复盘 | 计划中 |

## 数据口径（与 GPT 原文不同处，按用户已定决定替换）

- 平台：Kaggle（GPT 原文写 Google Colab，用户定由 Kaggle 取代）。
- 数据源：同花顺 Financial-API 缓存数据，不用 AkShare。AkShare 走东财源，
  Kaggle 出口 IP 已被东财封，大概率跑不通。
- 股票池：只限主板 + 创业板，共 **3855 只**（沪主板 1516、深主板 1322、
  创业板 1017，含 302132 中航成飞；去掉科创板 366 只：688 开头 365 只
  + 689009 九号公司）。
  用户只能买主板和创业板，无科创板、北交所权限。
- 价格：前复权。源数据无成交额字段，`amount` 用 `close × volume` 估算，
  审计报告中注明为估算值。
- 数据不进仓库：`data/`（Parquet、DuckDB）只在本地构建，不提交到 Git。

## 目录结构

```
muse-a-share-brain/
├── config/            # settings.py、strategy_config.py
├── data/              # 数据说明（数据文件本地构建，不进仓库）
├── engines/           # 市场环境、情绪周期、量价承接、风险否决
├── strategies/        # 主升浪、底部反转、买卖规则
├── backtest/          # 回测引擎、绩效、滚动回测
├── memory/            # 知识库、错误数据库、交易复盘、策略版本
├── scripts/           # build_phase1.py、audit_phase1.py
└── docs/              # 阶段报告
```

## 第一阶段使用方法

```bash
python3 -m venv venv && venv/bin/pip install -r requirements.txt
venv/bin/python scripts/build_phase1.py   # 读缓存建 Parquet + DuckDB
venv/bin/python scripts/audit_phase1.py   # 数据审计，输出审计报告
```

## 底线

- 评分只用于排序参考，不当买入指令；仓位只有满仓或空仓。
- 量化回测未盈利前，不拿量化信号直接实盘。
- 任何数据必须记录来源、更新时间、复权方式和缺失情况；没有获得的数据
  不许自行补全。
