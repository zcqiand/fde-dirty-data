"""ch01 数据源体检：24 项体检表、字段画像与异常密度。"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from . import synthetic, tabular

REFERENCE_NOW = datetime(2026, 12, 31, 23, 59, 59, tzinfo=timezone(timedelta(hours=8)))
_LOCAL_TZ = timezone(timedelta(hours=8))
_ORDER_RE = re.compile(r"^ORD-\d{6}$")
_CUST_RE = re.compile(r"^CUST-\d{4}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^1\d{10}$")


@dataclass(frozen=True)
class Check:
    check_id: str
    name: str
    dimension: str
    sampling_method: str
    description: str


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    name: str
    dimension: str
    sampling_method: str
    anomaly_count: int
    rows_evaluated: int


def _parse_dt(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=_LOCAL_TZ)
    return parsed


def _parse_decimal(value: str) -> Decimal | None:
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        return None
    if not parsed.is_finite():
        return None
    return parsed


def _strip_name(value: str) -> str:
    return value.strip().strip("\u3000").strip()


def _amount_in_range(row: dict[str, str]) -> bool:
    parsed = _parse_decimal(row.get("amount", ""))
    return parsed is not None and Decimal("0.01") <= parsed <= Decimal("100000.00")


def _timestamp_ok(row: dict[str, str], field_name: str) -> bool:
    raw = row.get(field_name, "")
    if not raw:
        return False
    parsed = _parse_dt(raw)
    return parsed is not None


def _timestamp_future(row: dict[str, str]) -> bool:
    parsed = _parse_dt(row.get("updated_at", ""))
    return parsed is not None and parsed > REFERENCE_NOW


def _timestamp_order_bad(row: dict[str, str]) -> bool:
    created = _parse_dt(row.get("created_at", ""))
    updated = _parse_dt(row.get("updated_at", ""))
    return created is not None and updated is not None and updated < created


def _count(rows: Sequence[dict[str, str]], predicate: Callable[[dict[str, str]], bool]) -> int:
    return sum(1 for row in rows if predicate(row))


# @impl M01.F01.I01
CHECKS: tuple[Check, ...] = (
    Check("H01", "主键缺失", "完整性", "全量扫描", "order_id 为空视为主键缺失"),
    Check("H02", "主键重复", "唯一性", "全量扫描", "order_id 出现多次，仅首条有效"),
    Check("H03", "主键格式", "有效性", "全量扫描", "order_id 不符合 ORD-数字六位"),
    Check("H04", "客户主键缺失", "完整性", "全量扫描", "customer_id 为空"),
    Check("H05", "客户主键格式", "有效性", "全量扫描", "customer_id 不符合 CUST-数字四位"),
    Check("H06", "客户姓名空白", "规范性", "字段画像全量", "姓名首尾含空格或全角空格"),
    Check("H07", "客户姓名超长", "有效性", "字段画像全量", "姓名长度超过 20 字符"),
    Check("H08", "邮箱缺失", "完整性", "全量扫描", "email 为空"),
    Check("H09", "邮箱格式", "有效性", "全量扫描", "email 不符合基本邮箱形态"),
    Check("H10", "邮箱规范形态", "规范性", "全量扫描", "email 含首尾空白或大写字母"),
    Check("H11", "手机号缺失", "完整性", "全量扫描", "phone 为空"),
    Check("H12", "手机号格式", "有效性", "全量扫描", "phone 不符合 1 开头 11 位数字"),
    Check("H13", "创建时间缺失", "完整性", "全量扫描", "created_at 为空"),
    Check("H14", "创建时间格式", "有效性", "全量扫描", "created_at 不是 ISO 8601"),
    Check("H15", "更新时间越界", "时效性", "实施时间分层全量", "updated_at 晚于体检基准时刻"),
    Check("H16", "时间顺序颠倒", "一致性", "全量扫描", "updated_at 早于 created_at"),
    Check("H17", "金额缺失", "完整性", "全量扫描", "amount 为空"),
    Check("H18", "金额非数值", "有效性", "全量扫描", "amount 无法解析为十进制数"),
    Check("H19", "金额越界", "有效性", "分位数分桶全量", "amount 不在 [0.01, 100000.00]"),
    Check("H20", "币种非法", "有效性", "全量扫描", "currency 不在允许币种集合"),
    Check("H21", "状态枚举非法", "有效性", "按状态分层全量", "status 不在允许枚举集合"),
    Check("H22", "渠道枚举非法", "有效性", "按渠道分层全量", "channel 不在允许枚举集合"),
    Check("H23", "区域枚举非法", "有效性", "按区域分层全量", "region 不在允许枚举集合"),
    Check("H24", "数量非法", "有效性", "分位数分桶全量", "qty 不是 1 到 100 的整数"),
)


def _has_surrounding_space(row: dict[str, str]) -> bool:
    raw = row.get("customer_name", "")
    return raw != _strip_name(raw) or "\u3000" in raw


def _email_shape_bad(row: dict[str, str]) -> bool:
    raw = row.get("email", "")
    return raw != "" and _EMAIL_RE.fullmatch(raw) is None


def _email_norm_bad(row: dict[str, str]) -> bool:
    raw = row.get("email", "")
    return raw != "" and raw != raw.strip().lower()


def _phone_shape_bad(row: dict[str, str]) -> bool:
    raw = row.get("phone", "")
    return raw != "" and _PHONE_RE.fullmatch(raw) is None


def _qty_bad(row: dict[str, str]) -> bool:
    raw = row.get("qty", "")
    try:
        parsed = int(raw)
    except ValueError:
        return True
    return not 1 <= parsed <= 100


def _check_predicates() -> dict[str, Callable[[Sequence[dict[str, str]]], int]]:
    def order_ids(rows: Sequence[dict[str, str]]) -> list[str]:
        return [row.get("order_id", "") for row in rows]

    def duplicate_order_ids(rows: Sequence[dict[str, str]]) -> int:
        counts = Counter(i for i in order_ids(rows) if i)
        return sum(c - 1 for c in counts.values() if c > 1)

    return {
        "H01": lambda rows: _count(rows, lambda r: r.get("order_id", "") == ""),
        "H02": duplicate_order_ids,
        "H03": lambda rows: _count(
            rows,
            lambda r: (
                r.get("order_id", "") != "" and _ORDER_RE.fullmatch(r.get("order_id", "")) is None
            ),
        ),
        "H04": lambda rows: _count(rows, lambda r: r.get("customer_id", "") == ""),
        "H05": lambda rows: _count(
            rows,
            lambda r: (
                r.get("customer_id", "") != ""
                and _CUST_RE.fullmatch(r.get("customer_id", "")) is None
            ),
        ),
        "H06": lambda rows: _count(rows, _has_surrounding_space),
        "H07": lambda rows: _count(
            rows, lambda r: len(_strip_name(r.get("customer_name", ""))) > 20
        ),
        "H08": lambda rows: _count(rows, lambda r: r.get("email", "") == ""),
        "H09": lambda rows: _count(rows, _email_shape_bad),
        "H10": lambda rows: _count(rows, _email_norm_bad),
        "H11": lambda rows: _count(rows, lambda r: r.get("phone", "") == ""),
        "H12": lambda rows: _count(rows, _phone_shape_bad),
        "H13": lambda rows: _count(rows, lambda r: r.get("created_at", "") == ""),
        "H14": lambda rows: _count(
            rows,
            lambda r: r.get("created_at", "") != "" and not _timestamp_ok(r, "created_at"),
        ),
        "H15": lambda rows: _count(rows, _timestamp_future),
        "H16": lambda rows: _count(rows, _timestamp_order_bad),
        "H17": lambda rows: _count(rows, lambda r: r.get("amount", "") == ""),
        "H18": lambda rows: _count(
            rows,
            lambda r: r.get("amount", "") != "" and _parse_decimal(r.get("amount", "")) is None,
        ),
        "H19": lambda rows: _count(
            rows,
            lambda r: (
                r.get("amount", "") != ""
                and _parse_decimal(r.get("amount", "")) is not None
                and not _amount_in_range(r)
            ),
        ),
        "H20": lambda rows: _count(
            rows, lambda r: r.get("currency", "") not in synthetic.CURRENCIES
        ),
        "H21": lambda rows: _count(rows, lambda r: r.get("status", "") not in synthetic.STATUSES),
        "H22": lambda rows: _count(rows, lambda r: r.get("channel", "") not in synthetic.CHANNELS),
        "H23": lambda rows: _count(rows, lambda r: r.get("region", "") not in synthetic.REGIONS),
        "H24": lambda rows: _count(rows, _qty_bad),
    }


# @impl M01.F01.I02
def run_checks(rows: Sequence[dict[str, str]]) -> list[CheckResult]:
    """逐项执行 24 项体检并返回异常计数。"""
    predicates = _check_predicates()
    return [
        CheckResult(
            check_id=check.check_id,
            name=check.name,
            dimension=check.dimension,
            sampling_method=check.sampling_method,
            anomaly_count=predicates[check.check_id](rows),
            rows_evaluated=len(rows),
        )
        for check in CHECKS
    ]


def field_profiles(rows: Sequence[dict[str, str]]) -> list[dict[str, object]]:
    """用 pandas 生成字段画像：非空数、空值数、去重值数、高频样例值。"""
    frame = tabular.rows_frame(rows, synthetic.FIELDS)
    row_count = int(frame.shape[0])
    profiles: list[dict[str, object]] = []
    for name in synthetic.FIELDS:
        series = frame[name]
        non_null_series = series[series != ""]
        counts = non_null_series.value_counts()
        items = [(str(value), int(count)) for value, count in counts.items()]
        top_values = sorted(items, key=lambda kv: (-kv[1], kv[0]))[:3]
        non_null = int(non_null_series.shape[0])
        profiles.append(
            {
                "field": name,
                "row_count": row_count,
                "non_null": non_null,
                "null_count": row_count - non_null,
                "distinct": int(counts.shape[0]),
                "top_values": [value for value, _ in top_values],
            }
        )
    return profiles


# @impl M01.F01.I03
def anomaly_density(rows: Sequence[dict[str, str]]) -> float:
    """异常密度 = 24 项体检异常总数 / (行数 × 24)。"""
    if not rows:
        return 0.0
    total = sum(result.anomaly_count for result in run_checks(rows))
    return round(total / (len(rows) * len(CHECKS)), 6)


def inspect_dataset(rows: Sequence[dict[str, str]]) -> dict[str, object]:
    """输出一份完整体检报告（24 项表 + 字段画像 + 异常密度）。"""
    results = run_checks(rows)
    total = sum(r.anomaly_count for r in results)
    return {
        "row_count": len(rows),
        "check_count": len(CHECKS),
        "checks": [
            {
                "check_id": r.check_id,
                "name": r.name,
                "dimension": r.dimension,
                "sampling_method": r.sampling_method,
                "anomaly_count": r.anomaly_count,
                "rows_evaluated": r.rows_evaluated,
            }
            for r in results
        ],
        "field_profiles": field_profiles(rows),
        "total_anomalies": total,
        "anomaly_density": round(total / (len(rows) * len(CHECKS)), 6) if rows else 0.0,
    }


def remediate(rows: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    """修复补丁：把 dirty_rows 产生的异常还原为合规数据。"""
    fixed: list[dict[str, str]] = []
    seen_order_ids: set[str] = set()
    used_order_ids = {r.get("order_id", "") for r in rows if r.get("order_id", "")}
    next_free = 900000

    for index, raw in enumerate(rows):
        row = dict(raw)
        order_id = row.get("order_id", "")
        if order_id == "" or _ORDER_RE.fullmatch(order_id) is None or order_id in seen_order_ids:
            while f"ORD-{next_free:06d}" in used_order_ids:
                next_free += 1
            order_id = f"ORD-{next_free:06d}"
            used_order_ids.add(order_id)
            next_free += 1
        seen_order_ids.add(order_id)
        row["order_id"] = order_id

        customer_id = row.get("customer_id", "")
        if _CUST_RE.fullmatch(customer_id) is None:
            row["customer_id"] = "CUST-9999"

        name = _strip_name(row.get("customer_name", ""))
        row["customer_name"] = name[:20]

        email = row.get("email", "").strip().lower()
        if _EMAIL_RE.fullmatch(email) is None:
            email = f"unknown{index:04d}@example.invalid"
        row["email"] = email

        phone = row.get("phone", "").strip()
        if _PHONE_RE.fullmatch(phone) is None:
            phone = "13800009999"
        row["phone"] = phone

        created = _parse_dt(row.get("created_at", ""))
        if created is None:
            created = datetime(2026, 1, 1, tzinfo=_LOCAL_TZ)
        updated = _parse_dt(row.get("updated_at", ""))
        if updated is None or updated < created or updated > REFERENCE_NOW:
            updated = created
        row["created_at"] = created.isoformat()
        row["updated_at"] = updated.isoformat()

        amount = _parse_decimal(row.get("amount", ""))
        if amount is None or not Decimal("0.01") <= amount <= Decimal("100000.00"):
            amount = Decimal("0.01")
        row["amount"] = f"{amount:.2f}"

        if row.get("currency", "") not in synthetic.CURRENCIES:
            row["currency"] = "CNY"
        if row.get("status", "") not in synthetic.STATUSES:
            row["status"] = "pending"
        if row.get("channel", "") not in synthetic.CHANNELS:
            row["channel"] = "web"
        if row.get("region", "") not in synthetic.REGIONS:
            row["region"] = "north"
        if _qty_bad(row):
            row["qty"] = "1"
        fixed.append(row)
    return fixed
