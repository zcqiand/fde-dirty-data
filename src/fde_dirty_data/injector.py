"""ch02 异常 schema 注入器：12 类异常 + 注入前后解析失败率。"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from . import synthetic

# @impl M02.F01.I01
ANOMALY_KINDS: tuple[str, ...] = (
    "missing_required_column",
    "renamed_column",
    "duplicate_header_column",
    "extra_unknown_column",
    "bom_prefix",
    "delimiter_swap",
    "truncated_rows",
    "type_mismatch_value",
    "null_in_required",
    "bad_date_format",
    "invalid_enum_value",
    "swapped_columns",
)
_ROW_LEVEL_KINDS = {
    "truncated_rows",
    "type_mismatch_value",
    "null_in_required",
    "bad_date_format",
    "invalid_enum_value",
    "swapped_columns",
}
_ORDER_RE = re.compile(r"^ORD-\d{6}$")
_CUST_RE = re.compile(r"^CUST-\d{4}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^1\d{10}$")


@dataclass(frozen=True)
class ParseOutcome:
    records: list[dict[str, str]]
    failed_rows: int
    total_rows: int
    file_error: str | None


def to_csv(rows: Sequence[dict[str, str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(synthetic.FIELDS)
    for row in rows:
        writer.writerow([row.get(name, "") for name in synthetic.FIELDS])
    return buffer.getvalue()


def _index(kind: str) -> int:
    return int(synthetic.FIELDS.index(kind))


def _split_lines(csv_text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(csv_text)))


def inject_csv(csv_text: str, kind: str) -> str:
    """对规范 CSV 注入一类结构或行级异常，返回注入后的文本。"""
    if kind not in ANOMALY_KINDS:
        raise ValueError(f"未知异常类型: {kind}")
    if kind == "bom_prefix":
        return "\ufeff" + csv_text
    if kind == "delimiter_swap":
        return csv_text.replace(",", ";")

    lines = csv_text.splitlines()
    header = lines[0].split(",")
    rows = [line.split(",") for line in lines[1:]]

    if kind == "missing_required_column":
        idx = header.index("amount")
        header = header[:idx] + header[idx + 1 :]
        rows = [r[:idx] + r[idx + 1 :] for r in rows]
    elif kind == "renamed_column":
        header = ["amt" if h == "amount" else h for h in header]
    elif kind == "duplicate_header_column":
        header = [*header, "amount"]
        rows = [[*r, r[_index("amount")]] for r in rows]
    elif kind == "extra_unknown_column":
        header = [*header, "mystery"]
        rows = [[*r, "x"] for r in rows]
    elif kind == "truncated_rows":
        rows = [r[:-3] if 1 <= i <= 5 else r for i, r in enumerate(rows)]
    elif kind == "type_mismatch_value":
        idx = header.index("amount")
        rows_mut = []
        for i, r in enumerate(rows):
            if 1 <= i <= 8:
                r = list(r)
                r[idx] = "not-a-number"
            rows_mut.append(r)
        rows = rows_mut
    elif kind == "null_in_required":
        idx = header.index("order_id")
        rows_mut = []
        for i, r in enumerate(rows):
            if 1 <= i <= 8:
                r = list(r)
                r[idx] = ""
            rows_mut.append(r)
        rows = rows_mut
    elif kind == "bad_date_format":
        idx = header.index("created_at")
        rows_mut = []
        for i, r in enumerate(rows):
            if 1 <= i <= 8:
                r = list(r)
                r[idx] = "08/19/2026"
            rows_mut.append(r)
        rows = rows_mut
    elif kind == "invalid_enum_value":
        idx = header.index("status")
        rows_mut = []
        for i, r in enumerate(rows):
            if 1 <= i <= 8:
                r = list(r)
                r[idx] = "UNKNOWN"
            rows_mut.append(r)
        rows = rows_mut
    elif kind == "swapped_columns":
        amount_idx = header.index("amount")
        qty_idx = header.index("qty")
        rows_mut = []
        for i, r in enumerate(rows):
            if 1 <= i <= 8:
                r = list(r)
                r[amount_idx], r[qty_idx] = r[qty_idx], r[amount_idx]
            rows_mut.append(r)
        rows = rows_mut

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def _row_schema_valid(record: dict[str, str]) -> bool:
    if _ORDER_RE.fullmatch(record.get("order_id", "")) is None:
        return False
    if _CUST_RE.fullmatch(record.get("customer_id", "")) is None:
        return False
    if not record.get("customer_name", ""):
        return False
    if _EMAIL_RE.fullmatch(record.get("email", "")) is None:
        return False
    if _PHONE_RE.fullmatch(record.get("phone", "")) is None:
        return False
    for field_name in ("created_at", "updated_at"):
        try:
            datetime.fromisoformat(record.get(field_name, ""))
        except ValueError:
            return False
    for field_name in ("amount", "unit_price"):
        try:
            parsed = Decimal(record.get(field_name, ""))
        except InvalidOperation:
            return False
        if not parsed.is_finite():
            return False
    if record.get("currency", "") not in synthetic.CURRENCIES:
        return False
    if record.get("status", "") not in synthetic.STATUSES:
        return False
    if record.get("channel", "") not in synthetic.CHANNELS:
        return False
    if record.get("region", "") not in synthetic.REGIONS:
        return False
    try:
        qty = int(record.get("qty", ""))
    except ValueError:
        return False
    return 1 <= qty <= 100


# @impl M02.F01.I02
def parse_csv_strict(csv_text: str) -> ParseOutcome:
    """严格解析：表头必须逐列一致、每行必须通过字段契约校验。"""
    all_rows = _split_lines(csv_text)
    if not all_rows:
        return ParseOutcome([], 0, 0, "empty")
    header, data = all_rows[0], all_rows[1:]

    if csv_text.startswith("\ufeff"):
        total = len(data)
        return ParseOutcome([], total, total, "bom")
    if header != list(synthetic.FIELDS):
        total = len(data)
        return ParseOutcome([], total, total, "header_mismatch")

    records: list[dict[str, str]] = []
    failed = 0
    for row in data:
        if len(row) != len(synthetic.FIELDS):
            failed += 1
            continue
        record = dict(zip(synthetic.FIELDS, row, strict=True))
        if _row_schema_valid(record):
            records.append(record)
        else:
            failed += 1
    return ParseOutcome(records, failed, len(data), None)


def injection_report(rows: Sequence[dict[str, str]]) -> dict[str, object]:
    """注入 12 类异常并输出注入前后解析失败率对照。"""
    clean_csv = to_csv(rows)
    before = parse_csv_strict(clean_csv)
    before_rate = round(before.failed_rows / before.total_rows, 6) if before.total_rows else 0.0
    per_kind: list[dict[str, object]] = []
    injected_failed = 0
    injected_total = 0
    for kind in ANOMALY_KINDS:
        broken = inject_csv(clean_csv, kind)
        outcome = parse_csv_strict(broken)
        injected_failed += outcome.failed_rows
        injected_total += outcome.total_rows
        per_kind.append(
            {
                "kind": kind,
                "row_level": kind in _ROW_LEVEL_KINDS,
                "total_rows": outcome.total_rows,
                "failed_rows": outcome.failed_rows,
                "parse_failure_rate": (
                    round(outcome.failed_rows / outcome.total_rows, 6)
                    if outcome.total_rows
                    else 0.0
                ),
                "file_error": outcome.file_error,
            }
        )
    return {
        "clean_rows": len(rows),
        "kind_count": len(ANOMALY_KINDS),
        "parse_failure_rate_before": before_rate,
        "parse_failure_rate_after": (
            round(injected_failed / injected_total, 6) if injected_total else 0.0
        ),
        "per_kind": per_kind,
    }
