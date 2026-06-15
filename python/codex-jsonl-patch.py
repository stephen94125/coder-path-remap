#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


TARGET_TYPES = {"session_meta", "turn_context"}


def replace_path_str(value: str, old: str, new: str) -> str:
    if value == old:
        return new

    if value.startswith(old + os.sep):
        return new + value[len(old):]

    return value


def replace_obj(value: Any, old: str, new: str) -> tuple[Any, bool]:
    if isinstance(value, str):
        replaced = replace_path_str(value, old, new)
        return replaced, replaced != value

    if isinstance(value, list):
        changed = False
        out = []

        for item in value:
            new_item, item_changed = replace_obj(item, old, new)
            out.append(new_item)
            changed = changed or item_changed

        return out, changed

    if isinstance(value, dict):
        changed = False
        out = {}

        for key, item in value.items():
            new_item, item_changed = replace_obj(item, old, new)
            out[key] = new_item
            changed = changed or item_changed

        return out, changed

    return value, False


def patch_record(obj: Any, old: str, new: str) -> tuple[Any, bool]:
    if not isinstance(obj, dict):
        return obj, False

    typ = obj.get("type")

    if typ in TARGET_TYPES:
        return replace_obj(obj, old, new)

    item = obj.get("item")

    if isinstance(item, dict) and item.get("type") in TARGET_TYPES:
        new_item, changed = replace_obj(item, old, new)

        if changed:
            new_obj = dict(obj)
            new_obj["item"] = new_item
            return new_obj, True

    return obj, False


def patch_jsonl_tree(
    root: Path,
    old: str,
    new: str,
    dry_run: bool,
    backup_suffix: str,
) -> int:
    if not root.exists():
        print(f"  missing dir: {root}")
        return 0

    files_scanned = 0
    files_changed = 0
    records_changed = 0

    for path in root.rglob("*.jsonl"):
        files_scanned += 1

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        if old not in text:
            continue

        lines = text.splitlines()
        new_lines = []
        file_changed = False

        for line in lines:
            if old not in line:
                new_lines.append(line)
                continue

            try:
                obj = json.loads(line)
            except Exception:
                new_lines.append(line)
                continue

            new_obj, changed = patch_record(obj, old, new)

            if changed:
                records_changed += 1
                file_changed = True
                new_lines.append(
                    json.dumps(
                        new_obj,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                )
            else:
                new_lines.append(line)

        if file_changed:
            files_changed += 1

            if not dry_run:
                backup = path.with_name(path.name + backup_suffix)
                shutil.copy2(path, backup)
                path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    print(f"  files scanned   : {files_scanned}")
    print(f"  files changed   : {files_changed}")
    print(f"  records changed : {records_changed}")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--backup-suffix", default=None)
    parser.add_argument("root")
    parser.add_argument("old")
    parser.add_argument("new")

    args = parser.parse_args()

    backup_suffix = args.backup_suffix
    if backup_suffix is None:
        backup_suffix = ".bak." + datetime.now().strftime("%Y%m%d-%H%M%S")

    return patch_jsonl_tree(
        root=Path(args.root).expanduser(),
        old=args.old,
        new=args.new,
        dry_run=args.dry_run,
        backup_suffix=backup_suffix,
    )


if __name__ == "__main__":
    raise SystemExit(main())
