"""合成订单数据集生成器。

所有数据均由固定种子生成，用于教学实验，不来自任何真实客户或真实系统。
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pandas as pd

from . import tabular

SEED = 20261219
ROW_COUNT = 200
FIELDS = (
    "order_id",
    "customer_id",
    "customer_name",
    "email",
    "phone",
    "created_at",
    "updated_at",
    "amount",
    "currency",
    "status",
    "channel",
    "region",
    "qty",
    "unit_price",
)
STATUSES = ("paid", "pending", "shipped", "cancelled", "refunded")
CHANNELS = ("web", "app", "store")
REGIONS = ("north", "south", "east", "west")
CURRENCIES = ("CNY",)
LOCAL_TZ = timezone(timedelta(hours=8))

_SURNAMES = "甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥"
_GIVEN = "合成客户样例数据测试编号记录"


def _synthetic_name(index: int) -> str:
    first = _SURNAMES[(index - 1) % len(_SURNAMES)]
    second = _GIVEN[((index - 1) // len(_SURNAMES)) % len(_GIVEN)]
    return f"合成客户{first}{second}"


def clean_rows(count: int = ROW_COUNT, seed: int = SEED) -> list[dict[str, str]]:
    """生成规范订单行（确定性：同种子同输出）。"""
    rng = random.Random(seed)
    start = datetime(2026, 1, 1, tzinfo=LOCAL_TZ)
    rows: list[dict[str, str]] = []
    for i in range(1, count + 1):
        created = start + timedelta(hours=rng.randrange(0, 24 * 150), minutes=rng.randrange(0, 60))
        updated = created + timedelta(hours=rng.randrange(1, 72), minutes=rng.randrange(0, 60))
        qty = rng.randrange(1, 10)
        unit_price = (Decimal(rng.randrange(100, 50001)) / Decimal(100)).quantize(Decimal("0.01"))
        amount = (unit_price * qty).quantize(Decimal("0.01"))
        rows.append(
            {
                "order_id": f"ORD-{i:06d}",
                "customer_id": f"CUST-{i:04d}",
                "customer_name": _synthetic_name(i),
                "email": f"user{i:04d}@example.invalid",
                "phone": f"1{3800000000 + i:010d}",
                "created_at": created.isoformat(),
                "updated_at": updated.isoformat(),
                "amount": f"{amount:.2f}",
                "currency": "CNY",
                "status": rng.choice(STATUSES),
                "channel": rng.choice(CHANNELS),
                "region": rng.choice(REGIONS),
                "qty": str(qty),
                "unit_price": f"{unit_price:.2f}",
            }
        )
    return rows


def clean_frame(count: int = ROW_COUNT, seed: int = SEED) -> pd.DataFrame:
    """生成规范订单 DataFrame（pandas；列与 FIELDS 一致）。"""
    return tabular.rows_frame(clean_rows(count, seed), FIELDS)


def dirty_rows(count: int = ROW_COUNT, seed: int = SEED) -> list[dict[str, str]]:
    """在规范数据上注入 24 项体检可发现的脏数据。"""
    rows = [dict(r) for r in clean_rows(count, seed)]
    if len(rows) < 30:
        return rows

    for idx in (0, 1, 2, 3):
        rows[idx]["order_id"] = ""
    for idx in (10, 11, 12):
        rows[idx]["order_id"] = rows[0]["order_id"]
    for idx in (20, 21):
        rows[idx]["order_id"] = f"ORDER-{idx}"
    for idx in (30, 31, 32):
        rows[idx]["customer_id"] = ""
    for idx in (35, 36):
        rows[idx]["customer_id"] = "cust-xx"
    for idx in (40, 41, 42, 43, 44, 45):
        rows[idx]["customer_name"] = " \u3000" + rows[idx]["customer_name"] + " "
    for idx in (50, 51):
        rows[idx]["customer_name"] = "合成客户" * 10
    for idx in (55, 56, 57):
        rows[idx]["email"] = ""
    for idx in (60, 61, 62, 63):
        rows[idx]["email"] = "bad-email"
    for idx in (65, 66, 67, 68, 69):
        rows[idx]["email"] = "  " + rows[idx]["email"].upper() + " "
    for idx in (70, 71, 72):
        rows[idx]["phone"] = ""
    for idx in (75, 76, 77):
        rows[idx]["phone"] = "12345"
    for idx in (80, 81):
        rows[idx]["created_at"] = ""
    for idx in (85, 86, 87):
        rows[idx]["created_at"] = "2026/01/01 08:00"
    for idx in (90, 91):
        rows[idx]["updated_at"] = "2099-01-01T00:00:00+08:00"
    for idx in (95, 96, 97):
        rows[idx]["updated_at"] = "2025-01-01T00:00:00+08:00"
    for idx in (100, 101, 102):
        rows[idx]["amount"] = ""
    for idx in (105, 106, 107):
        rows[idx]["amount"] = "abc"
    for idx in (110, 111, 112, 113):
        rows[idx]["amount"] = "-10.00" if idx % 2 == 0 else "999999.99"
    for idx in (115, 116, 117):
        rows[idx]["currency"] = "XYZ" if idx % 2 == 0 else ""
    for idx in (120, 121, 122, 123):
        rows[idx]["status"] = "UNKNOWN"
    for idx in (125, 126, 127):
        rows[idx]["channel"] = "fax"
    for idx in (130, 131, 132):
        rows[idx]["region"] = "mars"
    for idx in (135, 136, 137, 138):
        rows[idx]["qty"] = "many" if idx % 2 == 0 else "0"
    return rows


def dirty_frame(count: int = ROW_COUNT, seed: int = SEED) -> pd.DataFrame:
    """生成注入脏数据后的 DataFrame（pandas；列与 FIELDS 一致）。"""
    return tabular.rows_frame(dirty_rows(count, seed), FIELDS)


def remediate(rows: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    """修复补丁入口：委托给 inspector.remediate（避免模块级循环导入）。"""
    from .inspector import remediate as _remediate

    return _remediate(rows)
