#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path
from typing import Any


GLOBAL_TARGET_KEYS = {
    "electron-saved-workspace-roots",
    "project-order",
    "active-workspace-roots",
}

JSONL_TARGET_TYPES = {
    "session_meta",
    "turn_context",
}


def path_matches(value: str, old: str) -> bool:
    return value == old or value.startswith(old + os.sep)


def count_paths_in_value(value: Any, old: str) -> int:
    if isinstance(value, str):
        return int(path_matches(value, old))

    if isinstance(value, list):
        return sum(count_paths_in_value(item, old) for item in value)

    if isinstance(value, dict):
        return sum(count_paths_in_value(item, old) for item in value.values())

    return 0


def discover_sqlite_files(codex_dir: Path) -> list[Path]:
    candidates: list[Path] = []

    patterns = [
        "*.sqlite",
        "*.db",
        "sqlite/*.sqlite",
        "sqlite/*.db",
    ]

    for pattern in patterns:
        candidates.extend(codex_dir.glob(pattern))

    # Also catch one extra nested level without walking huge backup forests.
    candidates.extend(codex_dir.glob("*/*.sqlite"))
    candidates.extend(codex_dir.glob("*/*.db"))

    out = []
    seen = set()

    for path in candidates:
        if not path.is_file():
            continue

        name = path.name

        if ".bak." in name or name.endswith("-shm") or name.endswith("-wal"):
            continue

        resolved = str(path.resolve())

        if resolved in seen:
            continue

        seen.add(resolved)
        out.append(path)

    return sorted(out)


def sqlite_has_threads_table(db: Path) -> bool:
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='threads' LIMIT 1"
            ).fetchone()
            return row is not None
        finally:
            conn.close()
    except Exception:
        return False


def discover_thread_state_dbs(codex_dir: Path) -> list[Path]:
    return [db for db in discover_sqlite_files(codex_dir) if sqlite_has_threads_table(db)]


def count_sqlite_db(db: Path, old: str) -> int:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        count = conn.execute(
            """
            SELECT COUNT(*)
            FROM threads
            WHERE cwd = ?
               OR cwd LIKE ?
               OR sandbox_policy LIKE ?
            """,
            (old, old + "/%", "%" + old + "%"),
        ).fetchone()[0]
    finally:
        conn.close()

    return int(count)


def count_sqlite_all(codex_dir: Path, old: str) -> tuple[int, list[tuple[Path, int]]]:
    db_counts: list[tuple[Path, int]] = []

    for db in discover_thread_state_dbs(codex_dir):
        count = count_sqlite_db(db, old)
        db_counts.append((db, count))

    return sum(count for _, count in db_counts), db_counts


def iter_record_candidates(record: Any):
    if isinstance(record, dict):
        yield record

        item = record.get("item")
        if isinstance(item, dict):
            yield item


def count_jsonl_record(record: Any, old: str) -> int:
    for candidate in iter_record_candidates(record):
        if candidate.get("type") not in JSONL_TARGET_TYPES:
            continue

        payload = candidate.get("payload")
        if count_paths_in_value(payload, old):
            return 1

    return 0


def count_jsonl_tree(root: Path, old: str) -> int:
    if not root.exists():
        return 0

    total = 0

    for path in root.rglob("*.jsonl"):
        if ".bak." in path.name:
            continue

        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue

        for line in lines:
            if old not in line:
                continue

            try:
                record = json.loads(line)
            except Exception:
                continue

            total += count_jsonl_record(record, old)

    return total


def count_text_file(path: Path, old: str) -> int:
    if not path.exists():
        return 0

    try:
        return path.read_text(encoding="utf-8", errors="replace").count(old)
    except Exception:
        return 0


def count_global_targets_in_value(value: Any, old: str) -> int:
    if isinstance(value, list):
        return sum(count_global_targets_in_value(item, old) for item in value)

    if isinstance(value, dict):
        total = 0

        for key, item in value.items():
            if key in GLOBAL_TARGET_KEYS:
                total += count_paths_in_value(item, old)
            else:
                total += count_global_targets_in_value(item, old)

        return total

    return 0


def count_global_state(path: Path, old: str) -> int:
    if not path.exists():
        return 0

    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return 0

    return count_global_targets_in_value(data, old)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite-dbs-with-old", action="store_true")
    parser.add_argument("codex_dir")
    parser.add_argument("old")

    args = parser.parse_args()

    codex_dir = Path(args.codex_dir).expanduser()
    old = args.old

    sqlite_total, sqlite_dbs = count_sqlite_all(codex_dir, old)

    if args.sqlite_dbs_with_old:
        for db, count in sqlite_dbs:
            if count:
                print(f"{count}\t{db}")
        return 0

    counts = {
        "sqlite": sqlite_total,
        "sessions": count_jsonl_tree(codex_dir / "sessions", old),
        "archived_sessions": count_jsonl_tree(codex_dir / "archived_sessions", old),
        "config": count_text_file(codex_dir / "config.toml", old),
        "global_state": count_global_state(codex_dir / ".codex-global-state.json", old),
    }

    total = sum(counts.values())

    for key, value in counts.items():
        print(f"{key}={value}")

    for db, count in sqlite_dbs:
        print(f"sqlite_db:{db}={count}")

    print(f"total={total}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
