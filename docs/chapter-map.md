# 章节 ↔ fn-ID 分组（fde-dirty-data）

> 供书侧 knowledge-planner 的 L3 分章对账参考；分章决定权在书侧。
> 本仓服务第 1-7 章（xr-know-030）。

| 章 | 主题 | 建议 fn-ID | 读数报告 | 读数类型 |
|---|---|---|---|---|
| ch01 | 数据源体检 | M01.F01.I01, M01.F01.I02, M01.F01.I03 | reports/ch01-inspection.json | 24 项体检表（采样方法/字段画像/异常计数）+ 体检前后异常密度对比 + pandas/pyarrow parquet 往返（200 行） |
| ch02 | 异常 schema 注入器 | M02.F01.I01, M02.F01.I02 | reports/ch02-injection.json | 12 类异常注入 + 注入前后解析失败率对照 |
| ch03 | 契约式接入 | M03.F01.I01, M03.F01.I02 | reports/ch03-contract.json | 字段级契约文件 + 违约报警触发率（与误报率） |
| ch04 | 语义漂移 | M04.F01.I01, M04.F01.I02 | reports/ch04-drift.json | 漂移检测规则与阈值表 + 6 种注入后的检出率与误报率 |
| ch05 | 主键与实体对齐 | M05.F01.I01, M05.F01.I02 | reports/ch05-entity.json | 对齐规则集与冲突裁决表 + 对齐前后重复率与误合并率 |
| ch06 | 编码/时区/金额精度 | M06.F01.I01, M06.F01.I02, M06.F01.I03, M06.F01.I04 | reports/ch06-precision.json | 三类陷阱用例集与修复补丁 + 修复前后金额对账差额、时区错位条数 |
| ch07 | 增量同步与回补 | M07.F01.I01, M07.F01.I02 | reports/ch07-incremental.json | 中断续跑后丢行与重行数（幂等为 0，朴素基线重行 23） |

## 汇总入口（第 27-28 章联合调用）

- 每仓统一提供 `reports/summary.json`（schema=1, repo, chapters[].report, chapters[].headline）。
- 重跑：`python scripts/make_reports.py`（同输入同输出）。
