"""ch05 主键与实体对齐：规则集、冲突裁决表、重复率与误合并率。"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass

_REGIONS = ("north", "south", "east", "west")
_TOKENS = (
    "甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥天地玄黄宇宙洪荒日月盈昃宿列张寒来暑往秋收冬藏"
)


@dataclass(frozen=True)
class EntityRecord:
    rec_id: str
    source: str
    name: str
    email: str
    phone: str
    customer_id: str
    region: str
    true_entity: str


@dataclass(frozen=True)
class AlignmentRule:
    rule_id: str
    name: str
    key: str
    strength: int
    description: str


@dataclass(frozen=True)
class ConflictRule:
    code: str
    condition: str
    decision: str
    description: str


@dataclass(frozen=True)
class AlignmentResult:
    clusters: list[list[str]]
    merges: int
    duplicate_rate_after: float
    mis_merge_rate: float
    conflicts: list[dict[str, str]]


# @impl M05.F01.I01
ALIGNMENT_RULES: tuple[AlignmentRule, ...] = (
    AlignmentRule(
        "R1", "客户主键精确对齐", "customer_id", 1, "两侧 customer_id 均非空且完全相等，最强规则"
    ),
    AlignmentRule(
        "R2", "邮箱规范化对齐", "email", 2, "trim+小写后的邮箱相等，且双方 customer_id 不冲突"
    ),
    AlignmentRule(
        "R3",
        "手机号尾号对齐",
        "phone",
        3,
        "去分隔符后取后 7 位相等，且双方 customer_id 不冲突",
    ),
    AlignmentRule(
        "R4",
        "姓名+区域对齐",
        "name_region",
        4,
        "规范化姓名与区域同时相等，且双方 customer_id 不冲突",
    ),
)

ARBITRATION_TABLE: tuple[ConflictRule, ...] = (
    ConflictRule(
        "VETO-ID",
        "两侧 customer_id 均非空且不相等",
        "禁止合并",
        "主键冲突一票否决，较弱规则不得跨越主键边界",
    ),
    ConflictRule(
        "PRIORITY",
        "多条规则给出同一候选簇",
        "取最强等级规则结果",
        "规则强度 R1 > R2 > R3 > R4",
    ),
    ConflictRule(
        "REVIEW-MULTI",
        "同一条记录命中多个不同真实候选簇",
        "转人工复核",
        "候选簇超过一个且无最强规则裁决时不自动合并",
    ),
)


def normalize_email(value: str) -> str:
    return value.strip().lower()


def normalize_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    return digits[-7:] if len(digits) >= 7 else ""


def normalize_name(value: str) -> str:
    return re.sub(r"\s+", "", value.replace("\u3000", " "))


def _entity_name(index: int) -> str:
    first = _TOKENS[index % len(_TOKENS)]
    second = _TOKENS[(index // len(_TOKENS)) % len(_TOKENS)]
    return f"合成客户{first}{second}"


def _entity_fields(index: int) -> dict[str, str]:
    return {
        "customer_id": f"CUST-{index + 1:04d}",
        "name": _entity_name(index),
        "email": f"user{index + 1:04d}@example.invalid",
        "phone": f"1{3800000000 + index:010d}",
        "region": _REGIONS[index % len(_REGIONS)],
    }


def build_entity_sources() -> list[EntityRecord]:
    """两个来源共 200 条记录，真实实体 170 个，注入 30 条重复。"""
    records: list[EntityRecord] = []
    # 30 号与 31 号实体共用同一邮箱（合成冲突场景），用于验证主键一票否决。
    for index in range(100):
        fields = _entity_fields(index)
        if index in (30, 31):
            fields["email"] = "shared-mailbox@example.invalid"
        records.append(
            EntityRecord(
                rec_id=f"A-{index + 1:03d}",
                source="A",
                true_entity=f"E{index + 1:03d}",
                customer_id=fields["customer_id"],
                name=fields["name"],
                email=fields["email"],
                phone=fields["phone"],
                region=fields["region"],
            )
        )
    for index in range(30):
        fields = _entity_fields(index)
        canonical = dict(fields)
        canonical["customer_id"] = ""
        if index % 3 == 0:
            canonical["email"] = "  " + fields["email"].upper() + "  "
        elif index % 3 == 1:
            canonical["email"] = ""
            digits = fields["phone"]
            canonical["phone"] = f"{digits[0]}-{digits[1:5]}-{digits[5:]}"
        else:
            canonical["email"] = ""
            canonical["phone"] = ""
            canonical["name"] = " \u3000" + fields["name"] + " "
        records.append(
            EntityRecord(
                rec_id=f"B-{index + 1:03d}",
                source="B",
                true_entity=f"E{index + 1:03d}",
                customer_id=canonical["customer_id"],
                name=canonical["name"],
                email=canonical["email"],
                phone=canonical["phone"],
                region=canonical["region"],
            )
        )
    for index in range(100, 170):
        fields = _entity_fields(index)
        records.append(
            EntityRecord(
                rec_id=f"B-{index - 69:03d}",
                source="B",
                true_entity=f"E{index + 1:03d}",
                customer_id=fields["customer_id"],
                name=fields["name"],
                email=fields["email"],
                phone=fields["phone"],
                region=fields["region"],
            )
        )
    return records


class _UnionFind:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))

    def find(self, item: int) -> int:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, left: int, right: int) -> bool:
        root_left, root_right = self.find(left), self.find(right)
        if root_left == root_right:
            return False
        self.parent[root_right] = root_left
        return True


def _veto(records: Sequence[EntityRecord], left: int, right: int) -> bool:
    a, b = records[left].customer_id, records[right].customer_id
    return bool(a) and bool(b) and a != b


def _key_functions() -> tuple[tuple[str, Callable[[EntityRecord], str]], ...]:
    return (
        ("R1", lambda r: r.customer_id.strip()),
        ("R2", lambda r: normalize_email(r.email)),
        ("R3", lambda r: normalize_phone(r.phone)),
        (
            "R4",
            lambda r: (
                f"{normalize_name(r.name)}|{r.region.strip().lower()}"
                if normalize_name(r.name)
                else ""
            ),
        ),
    )


# @impl M05.F01.I02
def align(records: Sequence[EntityRecord], mode: str = "full") -> AlignmentResult:
    """执行实体对齐。mode=full 走四规则+裁决；mode=email_only 为朴素基线。"""
    uf = _UnionFind(len(records))
    conflicts: list[dict[str, str]] = []
    merges = 0

    if mode == "email_only":
        groups: dict[str, list[int]] = defaultdict(list)
        for index, record in enumerate(records):
            email = normalize_email(record.email)
            if email:
                groups[email].append(index)
        for members in groups.values():
            for member in members[1:]:
                if uf.union(members[0], member):
                    merges += 1
    else:
        for rule_id, key_fn in _key_functions():
            groups_raw: dict[str, list[int]] = defaultdict(list)
            for index, record in enumerate(records):
                key = key_fn(record)
                if key:
                    groups_raw[key].append(index)
            for members in groups_raw.values():
                if len(members) < 2:
                    continue
                eligible: list[int] = []
                for member in members:
                    blockers = [other for other in eligible if _veto(records, member, other)]
                    if blockers:
                        conflicts.append(
                            {
                                "code": "VETO-ID",
                                "rule": rule_id,
                                "records": (
                                    f"{records[blockers[0]].rec_id},{records[member].rec_id}"
                                ),
                                "decision": "禁止合并",
                            }
                        )
                        continue
                    eligible.append(member)
                if rule_id != "R1" and len(eligible) > 2:
                    conflicts.append(
                        {
                            "code": "REVIEW-MULTI",
                            "rule": rule_id,
                            "records": ",".join(records[m].rec_id for m in eligible),
                            "decision": "转人工复核",
                        }
                    )
                if not eligible:
                    continue
                anchor = eligible[0]
                for member in eligible[1:]:
                    if uf.union(anchor, member):
                        merges += 1

    cluster_map: dict[int, list[str]] = defaultdict(list)
    root_by_rec: dict[str, int] = {}
    for index, record in enumerate(records):
        root = uf.find(index)
        cluster_map[root].append(record.rec_id)
        root_by_rec[record.rec_id] = root
    clusters = sorted((sorted(v) for v in cluster_map.values()), key=lambda c: c[0])

    entity_clusters: dict[str, set[int]] = defaultdict(set)
    cluster_entities: dict[int, set[str]] = defaultdict(set)
    for record in records:
        root = root_by_rec[record.rec_id]
        entity_clusters[record.true_entity].add(root)
        cluster_entities[root].add(record.true_entity)

    total = len(records)
    duplicates_remaining = sum(len(roots) - 1 for roots in entity_clusters.values())
    wrongly_assigned = sum(
        1 for record in records if len(cluster_entities[root_by_rec[record.rec_id]]) > 1
    )
    return AlignmentResult(
        clusters=clusters,
        merges=merges,
        duplicate_rate_after=round(duplicates_remaining / total, 6) if total else 0.0,
        mis_merge_rate=round(wrongly_assigned / total, 6) if total else 0.0,
        conflicts=conflicts,
    )


def entity_report() -> dict[str, object]:
    records = build_entity_sources()
    total = len(records)
    true_entities = len({r.true_entity for r in records})
    duplicate_rate_before = round((total - true_entities) / total, 6)
    full = align(records, mode="full")
    naive = align(records, mode="email_only")
    return {
        "records_total": total,
        "true_entities": true_entities,
        "duplicate_rate_before": duplicate_rate_before,
        "duplicate_rate_after": full.duplicate_rate_after,
        "mis_merge_rate_after": full.mis_merge_rate,
        "clusters_after": len(full.clusters),
        "merges": full.merges,
        "naive": {
            "mode": "email_only",
            "clusters": len(naive.clusters),
            "duplicate_rate_after": naive.duplicate_rate_after,
            "mis_merge_rate": naive.mis_merge_rate,
        },
        "naive_mis_merge_rate": naive.mis_merge_rate,
        "alignment_rules": [
            {
                "rule_id": rule.rule_id,
                "name": rule.name,
                "key": rule.key,
                "strength": rule.strength,
                "description": rule.description,
            }
            for rule in ALIGNMENT_RULES
        ],
        "arbitration_table": [
            {
                "code": rule.code,
                "condition": rule.condition,
                "decision": rule.decision,
                "description": rule.description,
            }
            for rule in ARBITRATION_TABLE
        ],
        "conflicts": full.conflicts,
    }
