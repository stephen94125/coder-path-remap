#!/usr/bin/env python3

from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path


def replace_path(value: str | None, old: str, new: str) -> str | None:
    if value is None:
        return value

    if value == old:
        return new

    if value.startswith(old + os.sep):
        return new + value[len(old):]

    return value


def patch_sqlite(db: Path, old: str, new: str, dry_run: bool) -> int:
    if not db.exists():
        print(f"  missing db: {db}")
        return 0

    conn = sqlite3.connect(db)
    cur = conn.cursor()

    rows = cur.execute(
        """
        SELECT id, cwd, sandbox_policy
        FROM threads
        WHERE cwd = ?
           OR cwd LIKE ?
           OR sandbox_policy LIKE ?
        """,
        (old, old + "/%", "%" + old + "%"),
    ).fetchall()

    cwd_updates = 0
    sandbox_updates = 0
    thread_updates = 0

    for thread_id, cwd, sandbox_policy in rows:
        new_cwd = replace_path(cwd, old, new)

        new_sandbox = sandbox_policy
        if isinstance(sandbox_policy, str) and old in sandbox_policy:
            new_sandbox = sandbox_policy.replace(old, new)

        changed = False

        if new_cwd != cwd:
            cwd_updates += 1
            changed = True

        if new_sandbox != sandbox_policy:
            sandbox_updates += 1
            changed = True

        if changed:
            thread_updates += 1

            if not dry_run:
                cur.execute(
                    """
                    UPDATE threads
                    SET cwd = ?, sandbox_policy = ?
                    WHERE id = ?
                    """,
                    (new_cwd, new_sandbox, thread_id),
                )

    if not dry_run:
        conn.commit()

    conn.close()

    print(f"  threads matched       : {len(rows)}")
    print(f"  cwd updates           : {cwd_updates}")
    print(f"  sandbox_policy updates: {sandbox_updates}")
    print(f"  thread rows updated   : {thread_updates}")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("db")
    parser.add_argument("old")
    parser.add_argument("new")

    args = parser.parse_args()

    return patch_sqlite(
        db=Path(args.db).expanduser(),
        old=args.old,
        new=args.new,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
