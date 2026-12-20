# 设计与功能对齐 — 脏数据与异常 schema 注入实验台

> 人填、人评审。机器只检查功能 ID 存在性。
> 回答一个问题：**这个功能子项，落到哪段代码、哪份读数上？**

## 映射表

| 功能子项 ID | 页面/组件 | 接口 | 数据表 | 权限码 | 设计稿 | 状态 |
|---|---|---|---|---|---|---|
| M01.F01.I01 | — | inspector.CHECKS | 内存合成行 | — | src/fde_dirty_data/inspector.py | 已上线 |
| M01.F01.I02 | — | inspector.run_checks / field_profiles（pandas） / tabular.parquet_roundtrip | 内存合成行 + parquet 字节 | — | src/fde_dirty_data/inspector.py, tabular.py | 已上线 |
| M01.F01.I03 | — | inspector.anomaly_density / inspect_dataset | 内存合成行 | — | src/fde_dirty_data/inspector.py | 已上线 |
| M02.F01.I01 | — | injector.ANOMALY_KINDS / inject_csv | 内存 CSV 文本 | — | src/fde_dirty_data/injector.py | 已上线 |
| M02.F01.I02 | — | injector.parse_csv_strict / injection_report | 内存 CSV 文本 | — | src/fde_dirty_data/injector.py | 已上线 |
| M03.F01.I01 | — | contract.build_contract / load_contract / check_evolution | contracts/orders.contract.json | — | src/fde_dirty_data/contract.py | 已上线 |
| M03.F01.I02 | — | contract.validate_row / contract_report | 内存合成行 | — | src/fde_dirty_data/contract.py | 已上线 |
| M04.F01.I01 | — | drift.RULES / baseline_profile / evaluate | 内存合成行 | — | src/fde_dirty_data/drift.py | 已上线 |
| M04.F01.I02 | — | drift.inject_drift / drift_report | 内存合成行 | — | src/fde_dirty_data/drift.py | 已上线 |
| M05.F01.I01 | — | entity.ALIGNMENT_RULES / build_entity_sources | 内存记录集 | — | src/fde_dirty_data/entity.py | 已上线 |
| M05.F01.I02 | — | entity.ARBITRATION_TABLE / align / entity_report | 内存记录集 | — | src/fde_dirty_data/entity.py | 已上线 |
| M06.F01.I01 | — | precision.fix_encoding | 内存字符串 | — | src/fde_dirty_data/precision.py | 已上线 |
| M06.F01.I02 | — | precision.normalize_timestamp | 内存字符串 | — | src/fde_dirty_data/precision.py | 已上线 |
| M06.F01.I03 | — | precision.solve_money | 内存 Decimal 串 | — | src/fde_dirty_data/precision.py | 已上线 |
| M06.F01.I04 | — | precision.precision_report | 内存合成行 | — | src/fde_dirty_data/precision.py | 已上线 |
| M07.F01.I01 | — | incremental.run_sync | SQLite（临时目录，每次重建） | — | src/fde_dirty_data/incremental.py | 已上线 |
| M07.F01.I02 | — | incremental.reconcile / incremental_report | SQLite（临时目录，每次重建） | — | src/fde_dirty_data/incremental.py | 已上线 |

## 约定

1. 本仓为纯库 + CLI 读数生成器，无页面与权限码，接口列填 Python 入口符号。
2. 状态列必须与功能清单一致，不一致以功能清单为准。
