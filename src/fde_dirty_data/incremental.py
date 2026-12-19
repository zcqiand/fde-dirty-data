"""ch07 增量同步与回补：幂等键、断点续跑、对账脚本。"""

from __future__ import annotations

import hashlib
import random
import sqlite3
from collections.abc import Sequence
from pathlib import Path

from . import synthetic

BATCH_SIZE = 50
SOURCE_ROWS = 500


def build_source_rows(
    count: int = SOURCE_ROWS, seed: int = synthetic.SEED + 7
) -> list[dict[str, str]]:
    rng = random.Random(seed)
    rows: list[dict[str, str]] = []
    for index in range(count):
        version = 1 + (index * 7) % 5
        payload_sum = rng.randrange(1000, 9999)
        rows.append(
            {
                "row_id": f"ROW-{index:04d}",
                "version": str(version),
                "payload": f"payload-{index:04d}-v{version}-{payload_sum}",
            }
        )
    return rows


def _connect(db_path: Path, idempotent: bool) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    if idempotent:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS records ("
            "idem_key TEXT PRIMARY KEY, row_id TEXT NOT NULL, version INTEGER NOT NULL, "
            "payload TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS checkpoint ("
            "task TEXT PRIMARY KEY, next_offset INTEGER NOT NULL)"
        )
    else:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS naive_records ("
            "seq INTEGER PRIMARY KEY AUTOINCREMENT, row_id TEXT NOT NULL, "
            "version INTEGER NOT NULL, payload TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS naive_checkpoint ("
            "task TEXT PRIMARY KEY, next_offset INTEGER NOT NULL)"
        )
    return conn


def _read_checkpoint(conn: sqlite3.Connection, idempotent: bool) -> int:
    table = "checkpoint" if idempotent else "naive_checkpoint"
    row = conn.execute(f"SELECT next_offset FROM {table} WHERE task = 'orders'").fetchone()
    return int(row[0]) if row is not None else 0


def _write_checkpoint(conn: sqlite3.Connection, idempotent: bool, offset: int) -> None:
    table = "checkpoint" if idempotent else "naive_checkpoint"
    conn.execute(
        f"INSERT INTO {table} (task, next_offset) VALUES ('orders', ?) "
        "ON CONFLICT(task) DO UPDATE SET next_offset = excluded.next_offset",
        (offset,),
    )


def _write_row(conn: sqlite3.Connection, row: dict[str, str], idempotent: bool) -> None:
    row_id = row["row_id"]
    version = int(row["version"])
    payload = row["payload"]
    if idempotent:
        idem_key = f"{row_id}:{version}"
        conn.execute(
            "INSERT OR IGNORE INTO records "
            "(idem_key, row_id, version, payload) VALUES (?, ?, ?, ?)",
            (idem_key, row_id, version, payload),
        )
    else:
        conn.execute(
            "INSERT INTO naive_records (row_id, version, payload) VALUES (?, ?, ?)",
            (row_id, version, payload),
        )


class _SimulatedInterruptError(Exception):
    pass


def _pass_until(
    conn: sqlite3.Connection,
    source: Sequence[dict[str, str]],
    idempotent: bool,
    stop_after_attempts: int | None,
    start_attempt: int = 0,
) -> int:
    next_offset = _read_checkpoint(conn, idempotent)
    attempts = start_attempt
    processed = 0
    while next_offset < len(source):
        batch_end = min(next_offset + BATCH_SIZE, len(source))
        for index in range(next_offset, batch_end):
            if stop_after_attempts is not None and attempts >= stop_after_attempts:
                conn.commit()
                raise _SimulatedInterruptError
            _write_row(conn, source[index], idempotent)
            attempts += 1
            processed += 1
        _write_checkpoint(conn, idempotent, batch_end)
        conn.commit()
        next_offset = batch_end
    return processed


# @impl M07.F01.I01
def run_sync(
    source: Sequence[dict[str, str]],
    db_path: Path,
    *,
    idempotent: bool,
    interrupt_after: int | None = None,
    resume: bool = True,
) -> dict[str, object]:
    """执行增量同步；interrupt_after 模拟写中途中断，resume=True 时续跑。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = _connect(db_path, idempotent)
    try:
        interrupted = False
        attempts = 0
        replayed = 0
        try:
            _ = _pass_until(conn, source, idempotent, interrupt_after)
            if interrupt_after is not None:
                attempts = interrupt_after
        except _SimulatedInterruptError:
            interrupted = True
            attempts = interrupt_after or 0
        completed = not interrupted
        if interrupted and resume:
            replayed = _pass_until(conn, source, idempotent, None, attempts)
            completed = True
        return {
            "interrupted": interrupted,
            "resumed": interrupted and resume,
            "completed": completed,
            "attempts": attempts + replayed,
            "replayed_rows": replayed,
        }
    finally:
        conn.close()


def _target_rows(db_path: Path) -> list[tuple[str, int, str]]:
    conn = sqlite3.connect(db_path)
    try:
        table_row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name IN ('records', 'naive_records')"
        ).fetchone()
        if table_row is None:
            return []
        table = str(table_row[0])
        rows = conn.execute(f"SELECT row_id, version, payload FROM {table}").fetchall()
        return [(str(r[0]), int(r[1]), str(r[2])) for r in rows]
    finally:
        conn.close()


# @impl M07.F01.I02
def reconcile(source: Sequence[dict[str, str]], db_path: Path) -> dict[str, object]:
    """对账脚本：丢行数、重行数、校验和比对。"""
    target = _target_rows(db_path)
    by_row: dict[str, list[tuple[int, str]]] = {}
    for row_id, version, payload in target:
        by_row.setdefault(row_id, []).append((version, payload))

    lost = 0
    source_digest = hashlib.sha256()
    target_digest = hashlib.sha256()
    for row in sorted(source, key=lambda r: r["row_id"]):
        row_id = row["row_id"]
        expected_version = int(row["version"])
        source_digest.update(f"{row_id}:{expected_version}:{row['payload']}\n".encode())
        versions = by_row.get(row_id, [])
        if not versions:
            lost += 1
            continue
        latest_version = max(v for v, _ in versions)
        if latest_version < expected_version:
            lost += 1
        latest = next((p for v, p in versions if v == latest_version), "")
        target_digest.update(f"{row_id}:{latest_version}:{latest}\n".encode())

    duplicated = len(target) - len(by_row)
    return {
        "expected_rows": len(source),
        "target_rows": len(target),
        "target_distinct_rows": len(by_row),
        "lost_rows": lost,
        "duplicated_rows": duplicated,
        "checksum_match": source_digest.hexdigest() == target_digest.hexdigest(),
        "source_checksum": source_digest.hexdigest()[:16],
        "target_checksum": target_digest.hexdigest()[:16],
    }


def incremental_report(tmp_dir: Path) -> dict[str, object]:
    """固定中断点（第 73 行）下，幂等同步 vs 朴素同步的丢行/重行读数。"""
    source = build_source_rows()
    tmp_dir.mkdir(parents=True, exist_ok=True)
    idem_db = tmp_dir / "idempotent.sqlite"
    naive_db = tmp_dir / "naive.sqlite"
    for db in (idem_db, naive_db):
        db.unlink(missing_ok=True)
    idem_sync = run_sync(source, idem_db, idempotent=True, interrupt_after=73, resume=True)
    naive_sync = run_sync(source, naive_db, idempotent=False, interrupt_after=73, resume=True)
    idem_rec = reconcile(source, idem_db)
    naive_rec = reconcile(source, naive_db)
    return {
        "source_rows": len(source),
        "batch_size": BATCH_SIZE,
        "interrupt_after": 73,
        "idempotent": {**idem_rec, "sync": idem_sync},
        "naive": {**naive_rec, "sync": naive_sync},
        "expected_after_resume": {"lost_rows": 0, "duplicated_rows": 0},
    }
