"""ch06 编码 / 时区 / 金额精度：三类陷阱用例集与修复补丁。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

_LOCAL_TZ = timezone(timedelta(hours=8))
_UTC = timezone.utc
_MOJIBAKE_NAME = "合成客户甲".encode("gbk").decode("latin-1")
_TZ_INSTANT = datetime(2026, 3, 15, 10, 30, tzinfo=_UTC)
_TZ_EXPECTED = "2026-03-15T10:30:00Z"


@dataclass(frozen=True)
class TrapCase:
    case_id: str
    category: str
    description: str
    input_value: str
    expected: str


TRAP_CASES: tuple[TrapCase, ...] = (
    TrapCase(
        "ENC-01",
        "encoding",
        "GBK 字节被误按 latin-1 解码",
        _MOJIBAKE_NAME,
        "合成客户甲",
    ),
    TrapCase("ENC-02", "encoding", "UTF-8 BOM 未剥离", "\ufeff合成客户乙", "合成客户乙"),
    TrapCase("ENC-03", "encoding", "首尾全角/半角空白未清理", "合成客户丙\u3000 \t", "合成客户丙"),
    TrapCase("ENC-04", "encoding", "首尾半角空格未清理", "  合成客户丁  ", "合成客户丁"),
    TrapCase(
        "TZ-01",
        "timezone",
        "+08:00 偏移被忽略，造成为 UTC 的错位",
        _TZ_INSTANT.astimezone(_LOCAL_TZ).isoformat(),
        _TZ_EXPECTED,
    ),
    TrapCase(
        "TZ-02",
        "timezone",
        "UTC Z 标记的正常基线",
        _TZ_INSTANT.strftime("%Y-%m-%dT%H:%M:%SZ"),
        _TZ_EXPECTED,
    ),
    TrapCase(
        "TZ-03",
        "timezone",
        "naive 本地时间需要按 +08:00 解释",
        _TZ_INSTANT.astimezone(_LOCAL_TZ).replace(tzinfo=None).isoformat(),
        _TZ_EXPECTED,
    ),
    TrapCase(
        "TZ-04",
        "timezone",
        "-05:00 偏移被忽略，造成为 UTC 的错位",
        _TZ_INSTANT.astimezone(timezone(timedelta(hours=-5))).isoformat(),
        _TZ_EXPECTED,
    ),
    TrapCase("MON-01", "money", "0.1 + 0.2 的二进制浮点误差", "0.1,0.2", "0.30"),
    TrapCase("MON-02", "money", "四舍五入边界 1.005 + 0.005", "1.005,0.005", "1.01"),
    TrapCase("MON-03", "money", "大额累加精度漂移", "12345678.91,12345678.91", "24691357.82"),
    TrapCase("MON-04", "money", "半值进位 0.105 + 0.105", "0.105,0.105", "0.21"),
)


# @impl M06.F01.I01
def fix_encoding(raw: str) -> str:
    """编码修复补丁：剥离 BOM、尝试 latin-1→GBK 还原、清理首尾空白。"""
    text = raw[1:] if raw.startswith("\ufeff") else raw
    if any(0x80 <= ord(ch) <= 0xFF for ch in text):
        try:
            candidate = text.encode("latin-1").decode("gbk")
        except (UnicodeEncodeError, UnicodeDecodeError):
            candidate = ""
        if any("\u4e00" <= ch <= "\u9fff" for ch in candidate):
            text = candidate
    return text.strip().strip("\u3000").strip()


def _parse_datetime(raw: str) -> datetime:
    cleaned = raw.strip().replace("/", "-")
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=_LOCAL_TZ)
    return parsed


# @impl M06.F01.I02
def normalize_timestamp(raw: str, default_offset_hours: int = 8) -> str:
    """时区修复补丁：naive 时间按默认偏移解释，统一输出 UTC 规范串。"""
    cleaned = raw.strip().replace("/", "-")
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone(timedelta(hours=default_offset_hours)))
    return parsed.astimezone(_UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _broken_timestamp(raw: str) -> str:
    """缺陷实现（修复前）：忽略偏移，直接把墙上时间当 UTC。"""
    cleaned = raw.strip().replace("/", "-")
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = datetime.fromisoformat(cleaned)
    naive = parsed.replace(tzinfo=None)
    return naive.replace(tzinfo=_UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# @impl M06.F01.I03
def solve_money(expr: str) -> str:
    """金额修复补丁：全程 Decimal，统一两位小数、ROUND_HALF_UP。"""
    total = sum((Decimal(part.strip()) for part in expr.split(",")), Decimal("0"))
    return str(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _case_passed(case: TrapCase) -> bool:
    if case.category == "encoding":
        return fix_encoding(case.input_value) == case.expected
    if case.category == "timezone":
        return normalize_timestamp(case.input_value) == case.expected
    return solve_money(case.input_value) == case.expected


def _timezone_dataset(rows: Sequence[dict[str, str]]) -> list[tuple[str, str]]:
    styles = ("plus8", "utc_z", "naive_local", "minus5")
    data: list[tuple[str, str]] = []
    for index, row in enumerate(rows[:40]):
        instant = datetime.fromisoformat(row["created_at"]).astimezone(_UTC)
        canonical = instant.strftime("%Y-%m-%dT%H:%M:%SZ")
        style = styles[index % len(styles)]
        if style == "plus8":
            raw = instant.astimezone(_LOCAL_TZ).isoformat()
        elif style == "utc_z":
            raw = canonical
        elif style == "naive_local":
            raw = instant.astimezone(_LOCAL_TZ).replace(tzinfo=None).isoformat()
        else:
            raw = instant.astimezone(timezone(timedelta(hours=-5))).isoformat()
        data.append((raw, canonical))
    return data


# @impl M06.F01.I04
def precision_report(rows: Sequence[dict[str, str]]) -> dict[str, object]:
    """汇总 12 类陷阱用例、时区错位条数与金额对账差额（修复前后）。"""
    case_results = [
        {
            "case_id": case.case_id,
            "category": case.category,
            "description": case.description,
            "passed": _case_passed(case),
        }
        for case in TRAP_CASES
    ]
    encoding_cases = [r for r in case_results if r["category"] == "encoding"]
    encoding_fixed = sum(1 for r in encoding_cases if r["passed"])

    tz_data = _timezone_dataset(rows)
    misaligned_before = sum(1 for raw, canonical in tz_data if _broken_timestamp(raw) != canonical)
    misaligned_after = sum(1 for raw, canonical in tz_data if normalize_timestamp(raw) != canonical)

    amounts = [row["amount"] for row in rows]
    expected = sum((Decimal(a) for a in amounts), Decimal("0"))
    float_total = 0.0
    for amount in amounts:
        float_total += float(amount)
    diff_before = abs(Decimal(str(float_total)) - expected)
    decimal_total = Decimal("0")
    for amount in amounts:
        decimal_total += Decimal(amount)
    diff_after = abs(decimal_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) - expected)

    return {
        "trap_case_count": len(TRAP_CASES),
        "trap_case_passed": sum(1 for r in case_results if r["passed"]),
        "trap_cases": case_results,
        "encoding_total": len(encoding_cases),
        "encoding_fixed": encoding_fixed,
        "timezone_total": len(tz_data),
        "timezone_misalignment_before": misaligned_before,
        "timezone_misalignment_after": misaligned_after,
        "money_rows": len(amounts),
        "money_expected_total": f"{expected:.2f}",
        "money_diff_before": f"{diff_before:.12f}",
        "money_diff_after": f"{diff_after:.2f}",
    }
