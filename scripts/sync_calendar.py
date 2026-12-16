"""Import the A-share calendar for the trailing calendar year."""
import argparse
from pathlib import Path
import sys

from src.common.config import FINANCIAL_API_ROOT
from src.common.log import report_error
from src.service.calendar_service import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=FINANCIAL_API_ROOT)
    parser.add_argument("--apply", action="store_true", help="insert missing dates, update changed states and prune older dates")
    parser.add_argument("--init", action="store_true", help="create calendar table if absent")
    args = parser.parse_args()
    if args.init and not args.apply:
        parser.error("--init requires --apply")
    run(args.root, args.apply, args.init)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        report_error("calendar sync", exc)
        sys.exit(1)
