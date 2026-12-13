"""High-level CLI entrypoint for `product-review`: wires `guard.review` with `kp_build.check_ready_to_build`."""
from __future__ import annotations

import sqlite3
import subprocess
import sys

from zhiyi.guard import guard
from zhiyi.pipeline import kp_build


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not args[0].strip():
        sys.exit("usage: python -P zhiyi/cli/review_entry.py <unit_dir>")
    try:
        guard.review(args[0], ready_check=kp_build.check_ready_to_build)
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
