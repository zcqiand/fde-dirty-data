# 脏数据与异常 schema 注入实验台（fde-dirty-data）

**合成数据声明：本仓全部数据由固定种子（`20261219`）的程序生成器合成，是合成数据，非真实客户数据；不包含、不模仿任何真实客户、真实事故或真实公司系统。**

本仓是 xr-know-030《FDE实战：从脏数据、翻车事故到 AI Agent 交付》第 1-7 章的教学实验台与唯一实测数字来源：合成数据 + 固定种子 + 可重跑，每章读数由脚本写到固定路径 `reports/`。

## 快速开始

要求：Python 3.11+（3.11.7 实测）、无 Docker、无外网、无 API key。运行期依赖 pandas==2.3.3、numpy==2.4.6、pyarrow==26.0.1，测试需要 pytest==9.2.0。

```bash
# 在仓根（output/fde-dirty-data）执行
python -m pip install -r requirements.txt   # 运行期 pandas/numpy/pyarrow + 测试 pytest==9.2.0
python -m pytest -q                         # 全量测试（27 条，强制 Python 3.11 可经 scripts/run_pytest.py）
python scripts/make_reports.py              # 重跑 ch01-ch07 读数到 reports/ 与 reports/summary.json
```

```bash
# 在 suite 根（xr-code-suite）执行门禁
python scripts/gate.py -p fde-dirty-data    # exit 0 为全绿
```

同输入同输出：报告不含墙钟时间戳，连续两次重跑逐字节一致（可用文件哈希验证）。

## 逐章读数清单（reports/）

| 章 | 主题 | 读数类型（书侧引用口径） | 报告文件 |
|---|---|---|---|
| ch01 | 数据源体检 | 24 项体检表（采样方法、字段画像、异常计数）+ 体检前后同一数据集异常密度对比 + pandas/pyarrow parquet 往返校验（200 行） | reports/ch01-inspection.json |
| ch02 | 异常 schema 注入器 | 12 类异常注入生成器 + 注入前后解析失败率对照 | reports/ch02-injection.json |
| ch03 | 契约式接入 | 字段级契约文件（类型/可空/值域/演进策略）+ 违约报警触发率 | reports/ch03-contract.json |
| ch04 | 语义漂移 | 漂移检测规则与阈值表 + 注入 6 种语义漂移后的检出率与误报率 | reports/ch04-drift.json |
| ch05 | 主键与实体对齐 | 对齐规则集与冲突裁决表 + 对齐前后重复率与误合并率 | reports/ch05-entity.json |
| ch06 | 编码/时区/金额精度 | 三类陷阱用例集与修复补丁 + 修复前后金额对账差额、时区错位条数 | reports/ch06-precision.json |
| ch07 | 增量同步与回补 | 带幂等键与对账脚本的增量同步 + 中断续跑后丢行与重行数（幂等为 0） | reports/ch07-incremental.json |
| 汇总 | 第 27-28 章联合调用入口 | 各章 headline 指标索引 | reports/summary.json |

每份报告内的字段定义见生成源码及测试断言；`reports/summary.json` 采用四仓统一 schema（`schema` / `repo` / `chapters[].report` / `chapters[].headline`）。

## 功能特性

- ch01 体检：24 项 H01-H24 体检表（覆盖完整性/唯一性/有效性/规范性/时效性/一致性）、14 字段画像（pandas 计算）、异常密度 = 异常总数 /（行数 × 24）、200 行 pandas DataFrame 经 pyarrow 写读 parquet 后逐字节回环相等。
- ch02 注入：12 类结构级与行级异常（缺列、改名、重复表头、多余列、BOM、分隔符、截断行、类型错、必填空、日期格式、枚举非法、列交换）；严格解析器同时校验表头与字段契约。
- ch03 契约：`contracts/orders.contract.json` 字段级契约（14 字段，含类型/可空/值域/演进策略）；`check_evolution` 只放行可空新增；42 个注入违例的报警触发率与误报率。
- ch04 漂移：6 条规则与阈值表（金额单位、枚举词表、日期语义、币种切换、分布均值、区域词表）；6 种注入的检出率 + 基线切窗误报率。
- ch05 对齐：R1 主键精确 / R2 邮箱规范化 / R3 手机尾号 / R4 姓名+区域；裁决表（VETO-ID 主键一票否决 / PRIORITY / REVIEW-MULTI）；对齐前后重复率与误合并率 + 朴素 email-only 基线对照。
- ch06 精度：12 个陷阱用例（编码 4 / 时区 4 / 金额 4）；修复补丁 cover GBK-latin1 还原、BOM、全角空白、naive 时区、Decimal 累加与 ROUND_HALF_UP。
- ch07 增量：SQLite 幂等键（`row_id:version`）+ 批级 checkpoint + 第 73 行中断续跑 + 对账脚本（丢行/重行/校验和），并给出无幂等键朴素基线对照。

## 技术栈

| 技术 | 版本 | 说明 |
|---|---|---|
| Python | >=3.11（3.11.7 实测） | 已去掉 3.10 降级；测试经 scripts/run_pytest.py 固定用 3.11 |
| 运行期依赖 | pandas==2.3.3 / numpy==2.4.6 / pyarrow==26.0.1 | 字段画像与聚合使用 pandas，parquet 往返使用 pyarrow；csv/sqlite3/decimal 仍用于注入、契约、增量对账 |
| pytest | 9.2.0 | 测试 + trace 标记采集（requirements.txt 与 version-lock.json 钉版本） |
| ruff / mypy | 0.15.21 / 1.20.2 | suite 门禁 L1/L2/L3（见 .harness/stack.json） |

> 依赖版本与 `version-lock.json` 的 `version_lock` 一致，不引入 lock 外的库。

## 配套书籍及章节映射

| 章 | 主题 | 对应源文件 | 读数报告 |
|---|---|---|---|
| ch01 | 数据源体检 | src/fde_dirty_data/inspector.py, synthetic.py | reports/ch01-inspection.json |
| ch02 | 异常 schema 注入器 | src/fde_dirty_data/injector.py | reports/ch02-injection.json |
| ch03 | 契约式接入 | src/fde_dirty_data/contract.py, contracts/orders.contract.json | reports/ch03-contract.json |
| ch04 | 语义漂移 | src/fde_dirty_data/drift.py | reports/ch04-drift.json |
| ch05 | 主键与实体对齐 | src/fde_dirty_data/entity.py | reports/ch05-entity.json |
| ch06 | 编码/时区/金额精度 | src/fde_dirty_data/precision.py | reports/ch06-precision.json |
| ch07 | 增量同步与回补 | src/fde_dirty_data/incremental.py | reports/ch07-incremental.json |

建议的「章节 ↔ fn-ID」分组见 [docs/chapter-map.md](docs/chapter-map.md)。

## 快速链接

- [CLAUDE.md](CLAUDE.md) — 开发约定与编码规范
- [功能清单](docs/functions/function-tree.md) — 功能名称、ID 与状态
- [章节映射](docs/chapter-map.md) — 章节 ↔ fn-ID ↔ 读数报告
- [需求文档](docs/requirements/REQ-2026-001-fde-dirty-data-lab.md)
- [设计对齐](docs/design/design-function-map.md) / [流程对齐](docs/design/flow-function-map.md)
- [读数汇总](reports/summary.json)
