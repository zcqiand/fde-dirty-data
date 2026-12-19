"""ch02 异常 schema 注入器的验收测试。"""

from __future__ import annotations

import pytest

from fde_dirty_data import injector, synthetic


@pytest.mark.fn("M02.F01.I01")
def test_twelve_injection_kinds_registered() -> None:
    assert len(injector.ANOMALY_KINDS) == 12
    assert len(set(injector.ANOMALY_KINDS)) == 12


@pytest.mark.fn("M02.F01.I02")
def test_clean_csv_parses_with_zero_failures() -> None:
    rows = synthetic.clean_rows()
    outcome = injector.parse_csv_strict(injector.to_csv(rows))
    assert outcome.total_rows == len(rows)
    assert outcome.failed_rows == 0
    assert len(outcome.records) == len(rows)


@pytest.mark.fn("M02.F01.I01", "M02.F01.I02")
def test_every_injection_kind_causes_parse_failures() -> None:
    rows = synthetic.clean_rows()
    clean_csv = injector.to_csv(rows)
    for kind in injector.ANOMALY_KINDS:
        broken = injector.inject_csv(clean_csv, kind)
        outcome = injector.parse_csv_strict(broken)
        assert outcome.failed_rows > 0, kind


@pytest.mark.fn("M02.F01.I02")
def test_injection_report_compares_before_and_after_failure_rate() -> None:
    report = injector.injection_report(synthetic.clean_rows())
    assert report["parse_failure_rate_before"] == 0.0
    assert report["parse_failure_rate_after"] > 0.0
    per_kind = report["per_kind"]
    assert isinstance(per_kind, list)
    assert len(per_kind) == 12
    for item in per_kind:
        assert item["parse_failure_rate"] > 0.0
