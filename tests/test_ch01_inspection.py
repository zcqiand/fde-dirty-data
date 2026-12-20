"""ch01 数据源体检的验收测试。"""

from __future__ import annotations

import pytest

from fde_dirty_data import inspector, synthetic


@pytest.mark.fn("M01.F01.I01")
def test_check_table_has_24_well_formed_checks() -> None:
    assert len(inspector.CHECKS) == 24
    ids = [c.check_id for c in inspector.CHECKS]
    assert len(set(ids)) == 24
    for check in inspector.CHECKS:
        assert check.name
        assert check.sampling_method
        assert check.dimension


@pytest.mark.fn("M01.F01.I02")
def test_field_profiles_cover_all_fields() -> None:
    rows = synthetic.clean_rows()
    profiles = inspector.field_profiles(rows)
    assert {p["field"] for p in profiles} == set(synthetic.FIELDS)
    order_id = next(p for p in profiles if p["field"] == "order_id")
    assert order_id["distinct"] == len(rows)


@pytest.mark.fn("M01.F01.I01", "M01.F01.I03")
def test_dirty_dataset_anomaly_density_drops_after_remediation() -> None:
    dirty = synthetic.dirty_rows()
    report_before = inspector.inspect_dataset(dirty)
    assert report_before["total_anomalies"] > 0
    assert report_before["anomaly_density"] > 0.0
    assert len(report_before["checks"]) == 24
    cleaned = synthetic.remediate(dirty)
    report_after = inspector.inspect_dataset(cleaned)
    assert report_after["anomaly_density"] == 0.0
    assert report_before["anomaly_density"] > report_after["anomaly_density"]


@pytest.mark.fn("M01.F01.I02")
def test_python_311_and_pandas_pyarrow_roundtrip() -> None:
    import sys

    import pandas as pd

    from fde_dirty_data import tabular

    assert sys.version_info >= (3, 11)
    frame = synthetic.clean_frame()
    assert isinstance(frame, pd.DataFrame)
    assert list(frame.columns) == list(synthetic.FIELDS)
    assert frame.shape == (len(synthetic.clean_rows()), len(synthetic.FIELDS))
    assert frame.to_dict(orient="records") == synthetic.clean_rows()
    dirty_frame = synthetic.dirty_frame()
    assert isinstance(dirty_frame, pd.DataFrame)
    assert dirty_frame.shape[0] == len(synthetic.dirty_rows())
    rt = tabular.parquet_roundtrip(synthetic.dirty_rows(), synthetic.FIELDS)
    assert rt["engine"] == "pyarrow"
    assert rt["format"] == "parquet"
    assert rt["rows"] == len(synthetic.dirty_rows())
    assert rt["columns"] == list(synthetic.FIELDS)
    assert rt["roundtrip_equal"] is True
    assert isinstance(rt["sha256"], str) and len(rt["sha256"]) == 64


@pytest.mark.fn("M01.F01.I02")
def test_report_includes_parquet_roundtrip(tmp_path: object) -> None:
    import json
    from pathlib import Path

    from fde_dirty_data import reports

    out = Path(str(tmp_path))
    reports.build_all(out)
    data = json.loads((out / "ch01-inspection.json").read_text(encoding="utf-8"))
    rt = data["parquet_roundtrip"]
    assert rt["engine"] == "pyarrow"
    assert rt["format"] == "parquet"
    assert rt["rows"] == 200
    assert rt["roundtrip_equal"] is True
