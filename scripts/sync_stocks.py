"""Sync the current SH/SZ/BJ stock directory via Financial-API's Python toolkit."""
import argparse
from pathlib import Path
import sys

from src.common.config import FINANCIAL_API_ROOT
from src.common.log import report_error
from src.service.stock_service import run


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=FINANCIAL_API_ROOT)
    cli.add_argument("--apply", action="store_true", help="write to PostgreSQL")
    args = cli.parse_args()
    run(args.root, args.apply)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        report_error("stocks sync", exc)
        sys.exit(1)
