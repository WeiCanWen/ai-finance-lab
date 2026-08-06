"""AI/automation entry point: portfolio text -> ttskill -> Summary PNG."""
from __future__ import annotations

import argparse
from pathlib import Path

from ttskill_summary import build_ttskill_summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Summary using local ttskill")
    parser.add_argument("holdings", help="例如：007343:10000,017469:6000,007605:12000,014110:8000,011035:9000")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "outputs")
    args = parser.parse_args()
    summary = build_ttskill_summary(args.holdings, args.output, print)
    print(f"summary_png={summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
