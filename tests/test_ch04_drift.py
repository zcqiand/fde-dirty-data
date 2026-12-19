"""ch04 语义漂移检测的验收测试。"""

from __future__ import annotations

import pytest

from fde_dirty_data import drift, synthetic


@pytest.mark.fn("M04.F01.I01")
def test_six_rules_and_threshold_table() -> None:
    assert len(drift.RULES) == 6
    assert len({r.rule_id for r in drift.RULES}) == 6
    for rule in drift.RULES:
        assert rule.threshold > 0
        assert rule.statistic
    assert set(drift.DRIFT_KINDS) == {r.drift_kind for r in drift.RULES}


@pytest.mark.fn("M04.F01.I01")
def test_clean_baseline_has_no_false_alarms() -> None:
    rows = synthetic.clean_rows()
    result = drift.detect(rows, drift.baseline_profile(rows))
    assert not any(r["triggered"] for r in result["alerts"])


@pytest.mark.fn("M04.F01.I02")
def test_six_injected_drifts_detected_with_zero_false_positives() -> None:
    report = drift.drift_report(synthetic.clean_rows())
    assert report["detection_rate"] == 1.0
    assert report["false_positive_rate"] == 0.0
    injected = report["injected"]
    assert isinstance(injected, list)
    assert len(injected) == 6
    for item in injected:
        assert item["detected"] is True
