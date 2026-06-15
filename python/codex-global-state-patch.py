#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


TARGET_KEYS = {
    "electron-saved-workspace-roots",
    "project-order",
    "active-workspace-roots",
}


def replace_path_str(value: str, old: str, new: str) -> str:
    if value == old:
        return new

    if value.startswith(old + os.sep):
        return new + value[len(old):]

    return value


def replace_paths_in_value(value: Any, old: str, new: str) -> tuple[Any, int]:
    if isinstance(value, str):
        replaced = replace_path_str(value, old, new)
        return replaced, int(replaced != value)

    if isinstance(value, list):
        total = 0
        out = []

        for item in value:
            new_item, count = replace_paths_in_value(item, old, new)
            out.append(new_item)
            total += count

        return out, total

    if isinstance(value, dict):
        total = 0
        out = {}

        for key, item in value.items():
            new_item, count = replace_paths_in_value(item, old, new)
            out[key] = new_item
            total += count

        return out, total

    return value, 0


def patch_target_keys(value: Any, old: str, new: str, counts: Counter[str]) -> tuple[Any, int]:
    if isinstance(value, list):
        total = 0
        out = []

        for item in value:
            new_item, count = patch_target_keys(item, old, new, counts)
            out.append(new_item)
            total += count

        return out, total

    if isinstance(value, dict):
        total = 0
        out = {}

        for key, item in value.items():
            if key in TARGET_KEYS:
                new_item, count = replace_paths_in_value(item, old, new)
                counts[key] += count
            else:
                new_item, count = patch_target_keys(item, old, new, counts)

            out[key] = new_item
            total += count

        return out, total

    return value, 0


def patch_global_state(
    path: Path,
    old: str,
    new: str,
    dry_run: bool,
    backup_suffix: str,
) -> int:
    if not path.exists():
        print(f"  missing file: {path}")
        return 0

    text = path.read_text(encoding="utf-8", errors="replace")

    if old not in text:
        print("  old path raw hits: 0")
        return 0

    data = json.loads(text)

    counts: Counter[str] = Counter()
    new_data, total = patch_target_keys(data, old, new, counts)

    raw_hits = text.count(old)

    print(f"  raw old path hits       : {raw_hits}")
    print(f"  functional replacements : {total}")

    for key in sorted(TARGET_KEYS):
        print(f"  {key:31s}: {counts[key]}")

    if total and not dry_run:
        backup = path.with_name(path.name + backup_suffix)
        shutil.copy2(path, backup)
        path.write_text(
            json.dumps(new_data, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )

    if raw_hits and not total:
        print("  note: old path exists, but not in target global-state keys.")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--backup-suffix", default=None)
    parser.add_argument("file")
    parser.add_argument("old")
    parser.add_argument("new")

    args = parser.parse_args()

    backup_suffix = args.backup_suffix
    if backup_suffix is None:
        backup_suffix = ".bak." + datetime.now().strftime("%Y%m%d-%H%M%S")

    return patch_global_state(
        path=Path(args.file).expanduser(),
        old=args.old,
        new=args.new,
        dry_run=args.dry_run,
        backup_suffix=backup_suffix,
    )


if __name__ == "__main__":
    raise SystemExit(main())
