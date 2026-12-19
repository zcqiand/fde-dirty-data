"""ch06 编码/时区/金额精度的验收测试。"""

from __future__ import annotations

import pytest

from fde_dirty_data import precision, synthetic


@pytest.mark.fn("M06.F01.I01")
def test_twelve_trap_cases_cover_three_categories() -> None:
    assert len(precision.TRAP_CASES) == 12
    categories = {c.category for c in precision.TRAP_CASES}
    assert categories == {"encoding", "timezone", "money"}
    for category in categories:
        assert sum(1 for c in precision.TRAP_CASES if c.category == category) == 4


@pytest.mark.fn("M06.F01.I01")
def test_encoding_fixes_recover_synthetic_names() -> None:
    name = "合成客户甲"
    mojibake = name.encode("gbk").decode("latin-1")
    assert precision.fix_encoding(mojibake) == name
    assert precision.fix_encoding("\ufeff" + name) == name
    assert precision.fix_encoding(name + "\u3000 \t") == name


@pytest.mark.fn("M06.F01.I02")
def test_timezone_misalignment_fixed_to_zero() -> None:
    report = precision.precision_report(synthetic.clean_rows())
    assert report["timezone_misalignment_before"] > 0
    assert report["timezone_misalignment_after"] == 0


@pytest.mark.fn("M06.F01.I03", "M06.F01.I04")
def test_money_reconciliation_diff_fixed_to_zero() -> None:
    report = precision.precision_report(synthetic.clean_rows())
    assert report["money_diff_before"] != "0.00"
    assert report["money_diff_after"] == "0.00"
    assert report["encoding_fixed"] == report["encoding_total"]
    assert report["trap_case_count"] == 12
