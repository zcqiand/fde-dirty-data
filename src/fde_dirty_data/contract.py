"""ch03 契约式接入：字段级契约文件、违约校验与报警触发率。"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import synthetic

CONTRACT_VERSION = "1.0.0"
_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[+-]\d{2}:\d{2}|Z)$")


@dataclass(frozen=True)
class FieldContract:
    name: str
    type: str
    nullable: bool
    constraints: dict[str, object]
    evolution: str
    description: str

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "type": self.type,
            "nullable": self.nullable,
            "constraints": dict(self.constraints),
            "evolution": self.evolution,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> FieldContract:
        constraints_raw = data.get("constraints")
        constraints: dict[str, object] = (
            dict(constraints_raw) if isinstance(constraints_raw, dict) else {}
        )
        return cls(
            name=str(data.get("name", "")),
            type=str(data.get("type", "")),
            nullable=bool(data.get("nullable", False)),
            constraints=constraints,
            evolution=str(data.get("evolution", "")),
            description=str(data.get("description", "")),
        )


@dataclass(frozen=True)
class Contract:
    fields: tuple[FieldContract, ...]
    version: str = CONTRACT_VERSION

    def by_name(self) -> dict[str, FieldContract]:
        return {field.name: field for field in self.fields}

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "fields": [field.to_dict() for field in self.fields],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Contract:
        raw_fields = data.get("fields")
        fields: list[FieldContract] = []
        if isinstance(raw_fields, list):
            for item in raw_fields:
                if isinstance(item, dict):
                    fields.append(FieldContract.from_dict(item))
        return cls(version=str(data.get("version", "")), fields=tuple(fields))


@dataclass(frozen=True)
class Violation:
    code: str
    field: str
    message: str


# @impl M03.F01.I01
def build_contract() -> Contract:
    """字段级契约：类型 / 可空 / 值域 / 演进策略。"""
    fields: tuple[FieldContract, ...] = (
        FieldContract(
            "order_id",
            "string",
            False,
            {"pattern": r"^ORD-\d{6}$"},
            "breaking-major",
            "订单主键，六位数字编号",
        ),
        FieldContract(
            "customer_id",
            "string",
            False,
            {"pattern": r"^CUST-\d{4}$"},
            "breaking-major",
            "客户主键，四位数字编号",
        ),
        FieldContract(
            "customer_name",
            "string",
            False,
            {"min_length": 2, "max_length": 20},
            "additive-optional",
            "合成客户姓名",
        ),
        FieldContract(
            "email",
            "string",
            False,
            {"pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]+$"},
            "additive-optional",
            "联系邮箱",
        ),
        FieldContract(
            "phone",
            "string",
            False,
            {"pattern": r"^1\d{10}$"},
            "additive-optional",
            "手机号，1 开头 11 位数字",
        ),
        FieldContract(
            "created_at",
            "datetime",
            False,
            {"format": "iso8601"},
            "breaking-major",
            "创建时间，带时区偏移的 ISO 8601",
        ),
        FieldContract(
            "updated_at",
            "datetime",
            False,
            {"format": "iso8601"},
            "breaking-major",
            "更新时间，不得早于创建时间",
        ),
        FieldContract(
            "amount",
            "decimal",
            False,
            {"min": "0.01", "max": "100000.00"},
            "breaking-major",
            "订单金额，十进制两位小数",
        ),
        FieldContract(
            "currency",
            "string",
            False,
            {"enum": list(synthetic.CURRENCIES)},
            "deprecate-two-minor",
            "币种代码，缩窄枚举走破坏性版本，废弃值保留两个次版本",
        ),
        FieldContract(
            "status",
            "string",
            False,
            {"enum": list(synthetic.STATUSES)},
            "deprecate-two-minor",
            "订单状态枚举",
        ),
        FieldContract(
            "channel",
            "string",
            False,
            {"enum": list(synthetic.CHANNELS)},
            "deprecate-two-minor",
            "下单渠道枚举",
        ),
        FieldContract(
            "region",
            "string",
            False,
            {"enum": list(synthetic.REGIONS)},
            "deprecate-two-minor",
            "区域枚举",
        ),
        FieldContract(
            "qty",
            "integer",
            False,
            {"min": 1, "max": 100},
            "breaking-major",
            "购买数量",
        ),
        FieldContract(
            "unit_price",
            "decimal",
            False,
            {"min": "0.01", "max": "10000.00"},
            "breaking-major",
            "单价，十进制两位小数",
        ),
    )
    return Contract(version=CONTRACT_VERSION, fields=fields)


def contract_path() -> Path:
    return Path(__file__).resolve().parents[2] / "contracts" / "orders.contract.json"


def write_contract(path: Path | None = None) -> Path:
    target = path or contract_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(build_contract().to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return target


def load_contract(path: Path) -> Contract:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"契约文件必须是 JSON 对象: {path}")
    return Contract.from_dict(raw)


def _validate_field(value: str, field: FieldContract) -> list[Violation]:
    violations: list[Violation] = []
    constraints = field.constraints
    if value == "":
        if not field.nullable:
            violations.append(Violation(f"{field.name}.required", field.name, "必填字段为空"))
        return violations

    if field.type == "integer":
        try:
            number = int(value)
        except ValueError:
            return [Violation(f"{field.name}.type", field.name, "不是整数")]
        minimum = constraints.get("min")
        maximum = constraints.get("max")
        if isinstance(minimum, int) and number < minimum:
            violations.append(Violation(f"{field.name}.range", field.name, "低于下限"))
        if isinstance(maximum, int) and number > maximum:
            violations.append(Violation(f"{field.name}.range", field.name, "高于上限"))
        return violations

    if field.type == "decimal":
        try:
            amount = Decimal(value)
        except InvalidOperation:
            return [Violation(f"{field.name}.type", field.name, "不是十进制数")]
        if not amount.is_finite():
            return [Violation(f"{field.name}.type", field.name, "不是有限十进制数")]
        minimum_raw = constraints.get("min")
        maximum_raw = constraints.get("max")
        if isinstance(minimum_raw, str) and amount < Decimal(minimum_raw):
            violations.append(Violation(f"{field.name}.range", field.name, "低于下限"))
        if isinstance(maximum_raw, str) and amount > Decimal(maximum_raw):
            violations.append(Violation(f"{field.name}.range", field.name, "高于上限"))
        return violations

    if field.type == "datetime":
        if _DATETIME_RE.fullmatch(value) is None:
            violations.append(Violation(f"{field.name}.format", field.name, "非 ISO 8601"))
            return violations
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            violations.append(Violation(f"{field.name}.format", field.name, "非法日期时间"))
        return violations

    enum_values = constraints.get("enum")
    if isinstance(enum_values, list) and value not in enum_values:
        violations.append(Violation(f"{field.name}.enum", field.name, "不在枚举值域"))
    pattern = constraints.get("pattern")
    if isinstance(pattern, str) and re.fullmatch(pattern, value) is None:
        violations.append(Violation(f"{field.name}.pattern", field.name, "不匹配正则"))
    min_length = constraints.get("min_length")
    max_length = constraints.get("max_length")
    if isinstance(min_length, int) and len(value) < min_length:
        violations.append(Violation(f"{field.name}.length", field.name, "长度过短"))
    if isinstance(max_length, int) and len(value) > max_length:
        violations.append(Violation(f"{field.name}.length", field.name, "长度过长"))
    return violations


# @impl M03.F01.I02
def validate_row(row: Mapping[str, str], contract: Contract) -> list[Violation]:
    """校验单行是否违反字段级契约。"""
    violations: list[Violation] = []
    for field in contract.fields:
        violations.extend(_validate_field(row.get(field.name, ""), field))
    created = row.get("created_at", "")
    updated = row.get("updated_at", "")
    if created and updated and _DATETIME_RE.fullmatch(created) and _DATETIME_RE.fullmatch(updated):
        try:
            created_dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
            updated_dt = datetime.fromisoformat(updated.replace("Z", "+00:00"))
        except ValueError:
            return violations
        if updated_dt < created_dt:
            violations.append(Violation("updated_at.order", "updated_at", "更新时间早于创建时间"))
    return violations


def check_evolution(old: Contract, new: Contract) -> list[str]:
    """演进策略检查：只允许可空新增；破坏性变更必须显式升级主版本策略。"""
    errors: list[str] = []
    old_map = old.by_name()
    new_map = new.by_name()
    for name, old_field in old_map.items():
        if name not in new_map:
            if old_field.evolution != "deprecate-two-minor":
                errors.append(f"字段 {name} 被移除需先走 deprecate-two-minor 策略")
            continue
        new_field = new_map[name]
        if old_field.type != new_field.type:
            errors.append(
                f"字段 {name} 类型变更 {old_field.type} -> {new_field.type}（breaking-major）"
            )
        old_enum = old_field.constraints.get("enum")
        new_enum = new_field.constraints.get("enum")
        if isinstance(old_enum, list) and isinstance(new_enum, list):
            removed = [item for item in old_enum if item not in new_enum]
            if removed and old_field.evolution != "deprecate-two-minor":
                errors.append(f"字段 {name} 枚举值被移除 {removed}，不允许静默缩窄")
    for name, new_field in new_map.items():
        if name in old_map:
            continue
        if not new_field.nullable or new_field.evolution != "additive-optional":
            errors.append(f"新增字段 {name} 必须 nullable=true 且 evolution=additive-optional")
    return errors


def _violation_scenarios() -> list[tuple[str, str]]:
    """每个字段 3 类违约场景，共 42 个注入违例。"""
    bad_values: dict[str, tuple[str, str, str]] = {
        "order_id": ("", "BAD", "ORD-1"),
        "customer_id": ("", "bad", "CUST-1"),
        "customer_name": ("", "x", "合成客户" * 10),
        "email": ("", "not-an-email", "also-bad"),
        "phone": ("", "123", "1380000"),
        "created_at": ("", "2026/01/01 08:00", "2026-13-40T99:99:99+08:00"),
        "updated_at": ("", "not-a-date", "2025-01-01T00:00:00+08:00"),
        "amount": ("", "abc", "-5.00"),
        "currency": ("", "XYZ", "USD"),
        "status": ("", "UNKNOWN", "refund_pending"),
        "channel": ("", "fax", "post"),
        "region": ("", "mars", "polar"),
        "qty": ("", "many", "0"),
        "unit_price": ("", "abc", "0.00"),
    }
    scenarios: list[tuple[str, str]] = []
    for name in synthetic.FIELDS:
        for bad in bad_values[name]:
            scenarios.append((name, bad))
    return scenarios


def contract_report(rows: Sequence[dict[str, str]]) -> dict[str, object]:
    """注入违约并统计报警触发率与误报率。"""
    contract = build_contract()
    base = dict(rows[0]) if rows else {}
    false_alarms = sum(1 for row in rows if validate_row(row, contract))
    scenarios: list[dict[str, object]] = []
    triggered = 0
    injected = 0
    for field_name, bad_value in _violation_scenarios():
        injected += 1
        mutated = dict(base)
        if field_name in ("created_at", "updated_at"):
            pass
        mutated[field_name] = bad_value
        violations = validate_row(mutated, contract)
        hit = len(violations) > 0
        if hit:
            triggered += 1
        scenarios.append(
            {
                "field": field_name,
                "injected": bad_value,
                "detected": hit,
                "codes": sorted({v.code for v in violations}),
            }
        )
    return {
        "contract_version": contract.version,
        "contract_fields": len(contract.fields),
        "evolution_policies": sorted({field.evolution for field in contract.fields}),
        "violations_injected": injected,
        "alerts_triggered": triggered,
        "alert_trigger_rate": round(triggered / injected, 6) if injected else 0.0,
        "false_alarm_rows": false_alarms,
        "false_alarm_rate": round(false_alarms / len(rows), 6) if rows else 0.0,
        "scenarios": scenarios,
    }
