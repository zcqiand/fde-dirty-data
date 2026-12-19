"""ch05 主键与实体对齐的验收测试。"""

from __future__ import annotations

import pytest

from fde_dirty_data import entity


@pytest.mark.fn("M05.F01.I01")
def test_sources_contain_known_duplicates() -> None:
    records = entity.build_entity_sources()
    assert len(records) == 200
    assert len({r.true_entity for r in records}) == 170
    assert len({r.rec_id for r in records}) == 200
    assert len(entity.ALIGNMENT_RULES) == 4


@pytest.mark.fn("M05.F01.I02")
def test_full_alignment_removes_duplicates_without_false_merges() -> None:
    records = entity.build_entity_sources()
    result = entity.align(records, mode="full")
    assert result.duplicate_rate_after == 0.0
    assert result.mis_merge_rate == 0.0
    assert len(result.clusters) == 170


@pytest.mark.fn("M05.F01.I02")
def test_naive_email_only_alignment_has_false_merge() -> None:
    records = entity.build_entity_sources()
    result = entity.align(records, mode="email_only")
    assert result.mis_merge_rate > 0.0
    assert len(entity.ARBITRATION_TABLE) >= 3


@pytest.mark.fn("M05.F01.I01", "M05.F01.I02")
def test_entity_report_readings() -> None:
    report = entity.entity_report()
    assert report["duplicate_rate_before"] == 0.15
    assert report["duplicate_rate_after"] == 0.0
    assert report["mis_merge_rate_after"] == 0.0
    assert report["naive_mis_merge_rate"] > 0.0
    assert len(report["arbitration_table"]) >= 3
