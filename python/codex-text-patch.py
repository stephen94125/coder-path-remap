#!/usr/bin/env python3

from __future__ import annotations

import argparse
import shutil
from datetime import datetime
from pathlib import Path


def patch_text_file(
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
    count = text.count(old)

    if count == 0:
        print("  replacements: 0")
        return 0

    print(f"  replacements: {count}")

    if dry_run:
        return 0

    backup = path.with_name(path.name + backup_suffix)
    shutil.copy2(path, backup)

    path.write_text(text.replace(old, new), encoding="utf-8")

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

    return patch_text_file(
        path=Path(args.file).expanduser(),
        old=args.old,
        new=args.new,
        dry_run=args.dry_run,
        backup_suffix=backup_suffix,
    )


if __name__ == "__main__":
    raise SystemExit(main())
