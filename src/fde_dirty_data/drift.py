"""ch04 语义漂移：检测规则与阈值表、6 种漂移注入、检出率与误报率。"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from statistics import fmean

_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[+-]\d{2}:\d{2}|Z)$")
_WINDOW_SIZE = 20


@dataclass(frozen=True)
class DriftRule:
    rule_id: str
    drift_kind: str
    field: str
    statistic: str
    threshold: float
    description: str


@dataclass(frozen=True)
class BaselineProfile:
    means: dict[str, float]
    vocabs: dict[str, frozenset[str]]
    dominant_shares: dict[str, float]
    dominant_values: dict[str, str]
    iso_ratios: dict[str, float]
    row_count: int


# @impl M04.F01.I01
RULES: tuple[DriftRule, ...] = (
    DriftRule(
        "DR-01",
        "unit_scale",
        "amount",
        "mean_relative_shift",
        0.4,
        "金额单位换算（元/分）导致均值相对偏移超过 40%",
    ),
    DriftRule(
        "DR-02",
        "enum_vocabulary",
        "status",
        "unseen_value_ratio",
        0.02,
        "状态枚举词表出现超过 2% 的基线未见取值",
    ),
    DriftRule(
        "DR-03",
        "date_format_semantic",
        "created_at",
        "format_mismatch_ratio",
        0.05,
        "时间字段脱离 ISO 8601 形态（如切到 epoch 秒）超过 5%",
    ),
    DriftRule(
        "DR-04",
        "currency_switch",
        "currency",
        "dominant_share_change",
        0.4,
        "主币种占比变化超过 40 个百分点",
    ),
    DriftRule(
        "DR-05",
        "distribution_skew",
        "qty",
        "mean_relative_shift",
        0.4,
        "数量分布均值相对偏移超过 40%",
    ),
    DriftRule(
        "DR-06",
        "token_case_rename",
        "region",
        "unseen_value_ratio",
        0.02,
        "区域词表出现超过 2% 的基线未见取值（含大小写改写）",
    ),
)
DRIFT_KINDS: tuple[str, ...] = tuple(rule.drift_kind for rule in RULES)


def _mean(values: Sequence[str]) -> float:
    numeric = [float(Decimal(value)) for value in values]
    return fmean(numeric) if numeric else 0.0


def _dominant_share(values: Sequence[str]) -> float:
    if not values:
        return 0.0
    counts = Counter(values)
    top = max(counts.values())
    return top / len(values)


def _dominant_value(values: Sequence[str]) -> str:
    if not values:
        return ""
    counts = Counter(values)
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def _iso_ratio(values: Sequence[str]) -> float:
    if not values:
        return 1.0
    matched = sum(1 for value in values if _ISO_RE.fullmatch(value) is not None)
    return matched / len(values)


def baseline_profile(rows: Sequence[dict[str, str]]) -> BaselineProfile:
    """从基线窗口提取均值、词表、主值占比与时间格式签名。"""
    currencies = [row.get("currency", "") for row in rows]
    return BaselineProfile(
        means={
            "amount": _mean([row.get("amount", "0") for row in rows]),
            "qty": _mean([row.get("qty", "0") for row in rows]),
        },
        vocabs={
            "status": frozenset(row.get("status", "") for row in rows),
            "region": frozenset(row.get("region", "") for row in rows),
        },
        dominant_shares={"currency": _dominant_share(currencies)},
        dominant_values={"currency": _dominant_value(currencies)},
        iso_ratios={"created_at": _iso_ratio([row.get("created_at", "") for row in rows])},
        row_count=len(rows),
    )


def _statistic(rows: Sequence[dict[str, str]], profile: BaselineProfile, rule: DriftRule) -> float:
    values = [row.get(rule.field, "") for row in rows]
    if rule.statistic == "mean_relative_shift":
        base = profile.means.get(rule.field, 0.0)
        current = _mean(values)
        return abs(current - base) / abs(base) if base else 0.0
    if rule.statistic == "unseen_value_ratio":
        vocab = profile.vocabs.get(rule.field, frozenset())
        if not values:
            return 0.0
        return sum(1 for v in values if v not in vocab) / len(values)
    if rule.statistic == "format_mismatch_ratio":
        matched = sum(1 for v in values if _ISO_RE.fullmatch(v) is not None)
        current_ratio = matched / len(values) if values else 1.0
        base_ratio = profile.iso_ratios.get(rule.field, 1.0)
        return max(0.0, base_ratio - current_ratio)
    if rule.statistic == "dominant_share_change":
        base_share = profile.dominant_shares.get(rule.field, 1.0)
        base_value = profile.dominant_values.get(rule.field, "")
        current_share = sum(1 for v in values if v == base_value) / len(values) if values else 0.0
        return abs(current_share - base_share)
    return 0.0


def evaluate(rows: Sequence[dict[str, str]], profile: BaselineProfile) -> list[dict[str, object]]:
    """对一组行执行 6 条漂移规则，返回逐条读数。"""
    alerts: list[dict[str, object]] = []
    for rule in RULES:
        value = _statistic(rows, profile, rule)
        alerts.append(
            {
                "rule_id": rule.rule_id,
                "drift_kind": rule.drift_kind,
                "field": rule.field,
                "statistic": rule.statistic,
                "value": round(value, 6),
                "threshold": rule.threshold,
                "triggered": value > rule.threshold,
            }
        )
    return alerts


def detect(rows: Sequence[dict[str, str]], profile: BaselineProfile) -> dict[str, object]:
    """对一组行执行漂移检测。"""
    alerts = evaluate(rows, profile)
    triggered_kinds = sorted(
        {str(alert["drift_kind"]) for alert in alerts if bool(alert["triggered"])}
    )
    return {"row_count": len(rows), "alerts": alerts, "triggered_kinds": triggered_kinds}


# @impl M04.F01.I02
def inject_drift(rows: Sequence[dict[str, str]], kind: str) -> list[dict[str, str]]:
    """注入一种语义漂移（不改变行结构，只改变语义/形态/分布）。"""
    if kind not in DRIFT_KINDS:
        raise ValueError(f"未知漂移类型: {kind}")
    drifted: list[dict[str, str]] = []
    for index, raw in enumerate(rows):
        row = dict(raw)
        if kind == "unit_scale":
            row["amount"] = f"{Decimal(row['amount']) * Decimal(100):.2f}"
        elif kind == "enum_vocabulary" and index % 5 == 0:
            row["status"] = "processing"
        elif kind == "date_format_semantic" and index % 5 == 0:
            instant = datetime.fromisoformat(row["created_at"])
            row["created_at"] = str(int(instant.timestamp()))
        elif kind == "currency_switch" and index % 5 < 3:
            row["currency"] = "USD"
        elif kind == "distribution_skew":
            row["qty"] = str(int(row["qty"]) * 2 + 3)
        elif kind == "token_case_rename" and index % 5 == 0:
            row["region"] = row["region"].upper()
        drifted.append(row)
    return drifted


def drift_report(rows: Sequence[dict[str, str]]) -> dict[str, object]:
    """输出阈值表、6 种注入的检出率与基线切窗误报率。"""
    profile = baseline_profile(rows)
    windows = [
        rows[start : start + _WINDOW_SIZE]
        for start in range(0, len(rows) - _WINDOW_SIZE + 1, _WINDOW_SIZE)
    ]
    false_alarm_windows = 0
    for window in windows:
        if any(bool(alert["triggered"]) for alert in evaluate(window, profile)):
            false_alarm_windows += 1

    injected: list[dict[str, object]] = []
    detected_count = 0
    for kind in DRIFT_KINDS:
        drifted = inject_drift(rows, kind)
        alerts = evaluate(drifted, profile)
        triggered = [str(alert["rule_id"]) for alert in alerts if bool(alert["triggered"])]
        expected_rule = next(rule.rule_id for rule in RULES if rule.drift_kind == kind)
        detected = expected_rule in triggered
        if detected:
            detected_count += 1
        injected.append(
            {
                "kind": kind,
                "expected_rule": expected_rule,
                "detected": detected,
                "triggered_rules": triggered,
            }
        )
    return {
        "threshold_table": [
            {
                "rule_id": rule.rule_id,
                "drift_kind": rule.drift_kind,
                "field": rule.field,
                "statistic": rule.statistic,
                "threshold": rule.threshold,
                "description": rule.description,
            }
            for rule in RULES
        ],
        "baseline_rows": len(rows),
        "windows_tested": len(windows),
        "false_alarm_windows": false_alarm_windows,
        "false_positive_rate": (round(false_alarm_windows / len(windows), 6) if windows else 0.0),
        "injected": injected,
        "detection_rate": round(detected_count / len(DRIFT_KINDS), 6),
    }
