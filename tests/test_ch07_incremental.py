"""ch07 增量同步与回补的验收测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from fde_dirty_data import incremental


@pytest.mark.fn("M07.F01.I01")
def test_source_rows_have_unique_ids() -> None:
    source = incremental.build_source_rows()
    assert len(source) == 500
    assert len({row["row_id"] for row in source}) == 500


@pytest.mark.fn("M07.F01.I01", "M07.F01.I02")
def test_interrupted_idempotent_resume_loses_and_duplicates_zero(tmp_path: Path) -> None:
    report = incremental.incremental_report(tmp_path)
    idem = report["idempotent"]
    assert idem["lost_rows"] == 0
    assert idem["duplicated_rows"] == 0
    assert idem["checksum_match"] is True
    assert idem["target_rows"] == 500
    naive = report["naive"]
    assert naive["duplicated_rows"] > 0


@pytest.mark.fn("M07.F01.I02")
def test_reconcile_detects_missing_rows(tmp_path: Path) -> None:
    source = incremental.build_source_rows()
    db = tmp_path / "target.sqlite"
    sync = incremental.run_sync(
        source,
        db,
        idempotent=True,
        interrupt_after=73,
        resume=True,
    )
    assert sync["completed"] is True
    rec = incremental.reconcile(source, db)
    assert rec["lost_rows"] == 0
    assert rec["duplicated_rows"] == 0
    partial = tmp_path / "partial.sqlite"
    incremental.run_sync(source, partial, idempotent=True, interrupt_after=73, resume=False)
    partial_rec = incremental.reconcile(source, partial)
    assert partial_rec["lost_rows"] > 0
