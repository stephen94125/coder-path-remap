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


def count_text(path: Path, needle: str) -> int:
    if not path.exists():
        return 0

    try:
        return path.read_text(encoding="utf-8", errors="replace").count(needle)
    except Exception:
        return 0


def count_jsonl_tree(root: Path, needle: str) -> tuple[int, int]:
    if not root.exists():
        return 0, 0

    files = 0
    hits = 0

    for path in root.rglob("*.jsonl"):
        if ".bak." in path.name:
            continue

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        count = text.count(needle)

        if count:
            files += 1
            hits += count

    return files, hits


def count_sqlite_rows(db: Path, old: str) -> int:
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


def count_path_in_value(value: Any, old: str) -> int:
    if isinstance(value, str):
        return int(value == old or value.startswith(old + os.sep))

    if isinstance(value, list):
        return sum(count_path_in_value(item, old) for item in value)

    if isinstance(value, dict):
        return sum(count_path_in_value(item, old) for item in value.values())

    return 0


def count_global_target_hits(value: Any, old: str) -> int:
    if isinstance(value, list):
        return sum(count_global_target_hits(item, old) for item in value)

    if isinstance(value, dict):
        total = 0

        for key, item in value.items():
            if key in GLOBAL_TARGET_KEYS:
                total += count_path_in_value(item, old)
            else:
                total += count_global_target_hits(item, old)

        return total

    return 0


def count_global_functional_hits(path: Path, old: str) -> tuple[int, int]:
    if not path.exists():
        return 0, 0

    text = path.read_text(encoding="utf-8", errors="replace")
    raw_hits = text.count(old)

    try:
        data = json.loads(text)
    except Exception:
        return raw_hits, 0

    functional_hits = count_global_target_hits(data, old)
    return raw_hits, functional_hits


def verify(codex_dir: Path, old: str) -> int:
    sessions = codex_dir / "sessions"
    archived_sessions = codex_dir / "archived_sessions"
    config = codex_dir / "config.toml"
    global_state = codex_dir / ".codex-global-state.json"
    session_index = codex_dir / "session_index.jsonl"

    print("  SQLite DB functional old path rows:")
    state_dbs = discover_thread_state_dbs(codex_dir)

    if not state_dbs:
        print("    <none found>")

    for db in state_dbs:
        count = count_sqlite_rows(db, old)
        print(f"    {db}: {count}")

    sessions_files, sessions_hits = count_jsonl_tree(sessions, old)
    archived_files, archived_hits = count_jsonl_tree(archived_sessions, old)
    config_hits = count_text(config, old)
    global_raw_hits, global_functional_hits = count_global_functional_hits(global_state, old)
    session_index_hits = count_text(session_index, old)

    print(f"  sessions jsonl files with old path         : {sessions_files} files / {sessions_hits} hits")
    print(f"  archived jsonl files with old path         : {archived_files} files / {archived_hits} hits")
    print(f"  config.toml old path hits                  : {config_hits}")
    print(f"  global-state functional old path hits      : {global_functional_hits}")
    print(f"  global-state raw old path hits             : {global_raw_hits}")
    print(f"  session_index old path hits                : {session_index_hits}")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("codex_dir")
    parser.add_argument("old")

    args = parser.parse_args()

    return verify(
        codex_dir=Path(args.codex_dir).expanduser(),
        old=args.old,
    )


if __name__ == "__main__":
    raise SystemExit(main())
