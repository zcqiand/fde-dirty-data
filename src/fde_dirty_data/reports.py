"""一键生成 ch01-ch07 读数报告与 reports/summary.json。"""

from __future__ import annotations

import argparse
import json
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from . import (
    contract,
    drift,
    entity,
    incremental,
    injector,
    inspector,
    precision,
    synthetic,
    tabular,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REPORT_FILES = {
    "ch01": "ch01-inspection.json",
    "ch02": "ch02-injection.json",
    "ch03": "ch03-contract.json",
    "ch04": "ch04-drift.json",
    "ch05": "ch05-entity.json",
    "ch06": "ch06-precision.json",
    "ch07": "ch07-incremental.json",
}


def _write(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_all(out_dir: Path | None = None) -> dict[str, object]:
    out = out_dir or (REPO_ROOT / "reports")
    out.mkdir(parents=True, exist_ok=True)
    clean = synthetic.clean_rows()
    dirty = synthetic.dirty_rows()
    remediated = inspector.remediate(dirty)

    before = inspector.inspect_dataset(dirty)
    after = inspector.inspect_dataset(remediated)
    ch01: dict[str, object] = {
        "chapter": "ch01",
        "title": "数据源体检",
        "synthetic_data": True,
        "seed": synthetic.SEED,
        "row_count": len(dirty),
        "check_count": before["check_count"],
        "checks": before["checks"],
        "field_profiles": before["field_profiles"],
        "total_anomalies_before": before["total_anomalies"],
        "anomaly_density_before": before["anomaly_density"],
        "total_anomalies_after": after["total_anomalies"],
        "anomaly_density_after": after["anomaly_density"],
        "parquet_roundtrip": tabular.parquet_roundtrip(dirty, synthetic.FIELDS),
    }
    ch02_metrics = injector.injection_report(clean)
    ch02: dict[str, object] = {
        "chapter": "ch02",
        "title": "异常 schema 注入器",
        "synthetic_data": True,
        "seed": synthetic.SEED,
        **ch02_metrics,
    }
    ch03_metrics = contract.contract_report(clean)
    ch03: dict[str, object] = {
        "chapter": "ch03",
        "title": "契约式接入",
        "synthetic_data": True,
        "seed": synthetic.SEED,
        **ch03_metrics,
    }
    ch04_metrics = drift.drift_report(clean)
    ch04: dict[str, object] = {
        "chapter": "ch04",
        "title": "语义漂移",
        "synthetic_data": True,
        "seed": synthetic.SEED,
        **ch04_metrics,
    }
    ch05_metrics = entity.entity_report()
    ch05: dict[str, object] = {
        "chapter": "ch05",
        "title": "主键与实体对齐",
        "synthetic_data": True,
        "seed": synthetic.SEED,
        **ch05_metrics,
    }
    ch06_metrics = precision.precision_report(clean)
    ch06: dict[str, object] = {
        "chapter": "ch06",
        "title": "编码 / 时区 / 金额精度",
        "synthetic_data": True,
        "seed": synthetic.SEED,
        **ch06_metrics,
    }
    with tempfile.TemporaryDirectory() as tmp:
        inc = incremental.incremental_report(Path(tmp))
    ch07: dict[str, object] = {
        "chapter": "ch07",
        "title": "增量同步与回补",
        "synthetic_data": True,
        "seed": synthetic.SEED,
        **inc,
    }
    reports: dict[str, dict[str, object]] = {
        "ch01": ch01,
        "ch02": ch02,
        "ch03": ch03,
        "ch04": ch04,
        "ch05": ch05,
        "ch06": ch06,
        "ch07": ch07,
    }

    idem = cast(dict[str, object], inc["idempotent"])
    naive = cast(dict[str, object], inc["naive"])
    headlines: dict[str, dict[str, object]] = {
        "ch01": {
            "anomaly_density_before": before["anomaly_density"],
            "anomaly_density_after": after["anomaly_density"],
        },
        "ch02": {
            "parse_failure_rate_before": ch02_metrics["parse_failure_rate_before"],
            "parse_failure_rate_after": ch02_metrics["parse_failure_rate_after"],
        },
        "ch03": {
            "alert_trigger_rate": ch03_metrics["alert_trigger_rate"],
            "false_alarm_rate": ch03_metrics["false_alarm_rate"],
        },
        "ch04": {
            "detection_rate": ch04_metrics["detection_rate"],
            "false_positive_rate": ch04_metrics["false_positive_rate"],
        },
        "ch05": {
            "duplicate_rate_before": ch05_metrics["duplicate_rate_before"],
            "duplicate_rate_after": ch05_metrics["duplicate_rate_after"],
            "mis_merge_rate_after": ch05_metrics["mis_merge_rate_after"],
        },
        "ch06": {
            "money_diff_before": ch06_metrics["money_diff_before"],
            "money_diff_after": ch06_metrics["money_diff_after"],
            "timezone_misalignment_before": ch06_metrics["timezone_misalignment_before"],
            "timezone_misalignment_after": ch06_metrics["timezone_misalignment_after"],
        },
        "ch07": {
            "idempotent_lost_rows": idem["lost_rows"],
            "idempotent_duplicated_rows": idem["duplicated_rows"],
            "naive_duplicated_rows": naive["duplicated_rows"],
        },
    }
    chapters: list[dict[str, object]] = []
    for chapter, filename in REPORT_FILES.items():
        _write(out / filename, reports[chapter])
        chapters.append(
            {
                "chapter": chapter,
                "title": reports[chapter]["title"],
                "report": f"reports/{filename}",
                "headline": headlines[chapter],
            }
        )
    summary: dict[str, object] = {
        "schema": 1,
        "repo": "fde-dirty-data",
        "title": "脏数据与异常 schema 注入实验台",
        "chapters_served": ["第 1-7 章"],
        "synthetic_data": True,
        "seed": synthetic.SEED,
        "generated_by": "python scripts/make_reports.py",
        "chapters": chapters,
    }
    _write(out / "summary.json", summary)
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 fde-dirty-data 全部章节读数")
    parser.add_argument("--out", default=None, help="输出目录（默认 reports/）")
    args = parser.parse_args(list(argv) if argv is not None else None)
    out_dir = Path(args.out) if args.out else None
    summary = build_all(out_dir)
    chapters = cast(list[dict[str, object]], summary["chapters"])
    for item in chapters:
        print(f"{item['chapter']} {item['title']} -> {item['report']}")
    print("summary -> reports/summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
