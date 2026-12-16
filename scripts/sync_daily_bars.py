"""Sync forward-adjusted A-share daily bars from Financial-API into PostgreSQL."""
import argparse
from pathlib import Path
import re
import sys

from src.common.config import FINANCIAL_API_ROOT
from src.common.log import report_error
from src.service.daily_bar_service import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=FINANCIAL_API_ROOT)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--codes", nargs="+", type=str.upper, metavar="000001.SZ")
    scope.add_argument("--all", action="store_true", help="all eligible stocks in PostgreSQL")
    parser.add_argument("--refresh", action="store_true", help="recheck the entire year for selected symbols")
    parser.add_argument("--apply", action="store_true", help="append forward bars and revisions, prune expired rows")
    args = parser.parse_args()
    if args.codes and any(not re.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ)", c) for c in args.codes):
        parser.error("use full symbols, e.g. 000001.SZ")
    counts = run(args.root, args.codes, args.apply, args.refresh)
    if counts["issues"] or counts["gaps"]:
        sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        report_error("daily_bars sync", exc)
        sys.exit(1)
