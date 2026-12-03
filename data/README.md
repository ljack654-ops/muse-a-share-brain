# 数据目录说明

本目录只放说明，不放数据文件。数据文件在本地构建，不提交到 Git：

- `daily/<code>.parquet`：每只票一个 Parquet 文件（日 K + MA5/MA20/MA100 + VOL5/VOL20）
- `muse_market.duckdb`：DuckDB，表 `stock_list` / `stock_daily` / `stock_indicators`

本地构建方法（仓库根目录执行）：

```bash
python scripts/build_phase1.py   # 读同花顺缓存，建 Parquet + DuckDB
python scripts/audit_phase1.py   # 数据审计
```

数据源：`~/workspace/backtest-p0/data/daily_klines.jsonl`
（同花顺 Financial-API，前复权，2022-07-01 至 2026-11-30，4221 只）。
股票池过滤为主板 + 创业板 3856 只后建库。
