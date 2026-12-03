# 蓝图第一阶段报告：数据底座（2026-12-03）

## 目标

按《Muse·破甲 AI 交易大脑》蓝图第一阶段，搭建可稳定获取、保存、读取的
A 股历史数据底座。只做第一阶段，未碰第二阶段及以后的引擎。

## 口径（与 GPT 原文不同处，按用户已定决定替换，写死）

- 平台：Kaggle（GPT 原文写 Google Colab，用户定由 Kaggle 取代）。
- 数据源：本地已缓存的同花顺 Financial-API 数据，不用 AkShare、不从网上
  重新拉全市场行情。AkShare 走东财源，Kaggle 出口 IP 已被东财封。
- 股票池：主板 + 创业板 **3855 只**（沪主板 1516、深主板 1322、创业板 1017）。
  含 302132 中航成飞（经公告核实为创业板，2025-02-17 由 300114 更名改码）；
  科创板 366 只已排除（688 开头 365 只 + 689009 九号公司-WD）。
- 价格：前复权（GPT V1.3 建议先存不复权是另一口径，记为已知偏差，不重新取数）。
- 成交额：源数据无 amount 字段，`amount = close × volume` 估算（元）。
  同花顺 API 原始返回含 turnover 字段，本次缓存未存，后续增量取数时可补存。

## 交付清单

| 内容 | 路径 | 规模 |
|---|---|---|
| 仓库骨架（本地待推送） | `~/workspace/goals/muse-ai/muse-a-share-brain/` | 28 个文件，见下 |
| 每只票一个 Parquet | `~/workspace/goals/muse-ai/data/daily/<code>.parquet` | 3855 个文件，344.8 MB |
| DuckDB | `~/workspace/goals/muse-ai/data/muse_market.duckdb` | 701.8 MB |
| 构建脚本 | `muse-a-share-brain/scripts/build_phase1.py` | — |
| 审计脚本 | `muse-a-share-brain/scripts/audit_phase1.py` | — |
| 审计报告 | `~/workspace/goals/muse-ai/hidden_files/phase1-audit-2026-12-03.md` | 全文见该文件 |
| 审计结果 JSON | `~/workspace/goals/muse-ai/hidden_files/phase1-audit.json` | — |
| 构建统计 JSON | `~/workspace/goals/muse-ai/hidden_files/phase1-build-stats.json` | — |
| Python 环境 | `~/workspace/goals/muse-ai/venv/` | pandas 2.1.4、duckdb 2.0.1、pyarrow 17.0.0 |

DuckDB 三张表：`stock_list`（3855 只；code、name、market；industry 与
list_date 为空，源数据无此字段）、`stock_daily`（4,123,997 行；code、date、
open、high、low、close、volume、amount）、`stock_indicators`（4,123,997 行；
code、date、ma5、ma20、ma100、vol5、vol20）。日期范围 2022-07-01 至 2026-11-30。

仓库骨架：README.md、requirements.txt、.gitignore、config/（settings.py、
strategy_config.py）、data/README.md、engines/（市场环境、情绪周期、量价承接、
风险否决占位）、strategies/（主升浪、底部反转、买卖规则占位）、backtest/
（回测引擎、绩效、滚动回测占位）、memory/（知识库、错误数据库、交易复盘、
策略版本占位）、scripts/、docs/。

## 验收（对照蓝图第一阶段验收目标逐项）

| 验收目标 | 结果 |
|---|---|
| 能读全部股票代码 | ✅ 代码表 4221 只，过滤后 3855 只（沪主板 1516、深主板 1322、创业板 1017） |
| 能下载并保存历史日 K 数据 | ✅ 本次未重新下载，用 2026-12-01 已验证缓存；3855 个 Parquet + DuckDB 落盘，4,123,997 行 |
| 能计算 MA5、MA20、MA100 | ✅ stock_indicators；空值数 ma5 15420、ma20 73245、ma100 381645，与预期（每只票前 4/19/99 根窗口未满）完全一致 |
| 能计算 5 日、20 日均量 | ✅ vol5/vol20；空值数与预期完全一致 |
| 能按股票代码查询历史行情 | ✅ 例：平安银行 000001，2026-11-30 收 12.22，MA5 12.32、MA20 12.06、MA100 11.36，VOL5 1.74 亿、VOL20 1.64 亿 |
| 数据缺失和异常能被识别 | ✅ 见审计摘要 |

## 审计摘要

- 总量：stock_list 3855 只，stock_daily 4,123,997 行；每只票 984–1071 根，
  中位 1071 根；无 <200 根的票。
- 唯一性：(code, date) 重复 0 行。
- OHLC 逻辑：high < low、high < max(open, close)、low > min(open, close)、
  非正价格、负成交量、零成交量日，全部 0 行。
- 缺失：按上证 1071 个交易日历，总缺 4682 天；3156 只零缺失，382 只缺 1–5 天，
  303 只缺 6–20 天，14 只缺 21–100 天，0 只缺 100 天以上。最多的是 002656
  缺 87 天（长期停牌）。主因是停牌与上市日晚于 2022-07-01，不认定数据丢失。
- 涨跌幅异常：|日收益| > 21% 共 320 行（146 只，占总行数 0.0078%），
  集中在 2022–2024 年。已验证不是本管道算错（现查同花顺 API，
  600066 在 2022-08-01 至 08-15 的价格与缓存逐值一致），异常在源数据侧，
  疑似前复权因子在除权除息附近步进，以及个别序列（如 600066 在 2022 年
  前复权价 0.45–2.21 元）复权因子异常。回测与 ML 标签用到日收益前，
  必须先剔除或修正这 320 行。
- 成交额估算核对：17362 行与 close×volume 有舍入差，全部 ≤0.05 元，
  最大绝对差 0.005 元，属浮点舍入，无影响。

## 失败与阻塞

1. **GitHub 仓库创建失败（阻塞推送）**：MCP `create_repository` 返回
   `403 Resource not accessible by integration`——Muse GitHub App 无权在用户
   个人账号下新建仓库。本地骨架已就绪，未推送。下一步需用户在 GitHub 网页
   手动新建空公开仓库 `muse-a-share-brain`（不要初始化 README），建好后告
   知，我再按 snapshot-push 流程推送。不建议把代码塞进现有 -AI- 仓库，
   蓝图要求独立仓库。
2. 环境问题已解决：系统 Python 为 PEP 668 外部管理环境，`pip install --user`
   被拒；改用 `~/workspace/goals/muse-ai/venv`（--system-site-packages）。
   最新 pyarrow 要求 NumPy ≥ 2.0，与系统 NumPy 1.26.4 冲突，改装
   pyarrow 17.0.0 后通过。

## 已知偏差（记为已知，不阻塞验收）

- 任务原文写股票池 3855 只，实测确为 3855 只，但构成与原估算不同：
  302132 中航成飞是创业板（应保留），689009 九号公司是科创板（应排除）。
  两处抵消后总数一致，构成已按实测修正。
- 价格为前复权，GPT V1.3 建议的“先存不复权、再单独建复权层”未采用。
- stock_list 的 industry、list_date 为空（源数据无此字段）。
- amount 为估算值。

## 下一步

1. 用户新建空公开仓库 `muse-a-share-brain` → 我推送骨架与第一阶段代码。
2. 第二阶段市场环境引擎：需要指数、涨跌停、成交额数据。注意成交额当前为
   估算值，如需真实成交额，增量取数时补存 API 的 turnover 字段；涨跌停
   数据用同花顺涨停池接口（已验证实时池可用，date 参数无效、不能回查历史）。
3. 320 行超限日收益逐只核对（或回测/训练时先剔除），建议在第二阶段前处理。
