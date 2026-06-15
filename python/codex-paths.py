#!/usr/bin/env python3

import os
import sys


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: codex-paths.py <path>", file=sys.stderr)
        return 1

    path = os.path.abspath(os.path.expanduser(sys.argv[1]))
    print(path.rstrip("/") if path != "/" else path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
