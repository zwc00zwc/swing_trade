import argparse
import json
from datetime import date, datetime
from pathlib import Path

import duckdb
import psycopg
import uvicorn

from src.common.clock import TZ
from src.service.publish_service import export, sync
from src.service.screening_service import screen
from src.service.strategies import STRATEGIES


def main():
    parser = argparse.ArgumentParser(prog="swing-trade")
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("sync", "publish", "daily", "screen", "serve"):
        cmd = sub.add_parser(action)
        if action in ("sync", "daily"):
            cmd.add_argument("--symbols", type=Path)
            cmd.add_argument("--bars", type=Path)
        if action in ("screen", "daily"):
            cmd.add_argument("--date", type=date.fromisoformat,
                             default=datetime.now(TZ).date())
            cmd.add_argument("--strategy", choices=STRATEGIES, default="ACTIVITY5")
        if action == "daily":
            cmd.add_argument("--postgres", action="store_true")
        if action == "screen":
            cmd.add_argument("--version-id")
        if action == "serve":
            cmd.add_argument("--port", type=int, default=8000)
            cmd.add_argument("--reload", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "serve":
            uvicorn.run("src.api.main:app", host="127.0.0.1",
                        port=args.port, reload=args.reload)
            return
        if args.action == "sync":
            result = sync(args.symbols, args.bars)
        elif args.action == "publish":
            result = export()
        elif args.action == "daily":
            if args.postgres:
                if args.symbols or args.bars:
                    parser.error("--postgres 不能与 CSV 输入同时使用")
                release = export(args.date)
                if release.get("skipped"):
                    print(json.dumps(release, default=str, ensure_ascii=False))
                    return
            else:
                if not args.bars:
                    parser.error("daily 需要 --bars 或 --postgres")
                release = sync(args.symbols, args.bars, args.date)
            result = screen(args.strategy, args.date, release["version_id"])
        else:
            result = screen(args.strategy, args.date, args.version_id)
    except psycopg.Error:
        parser.error("PostgreSQL 导出失败，请检查连接、表结构和权限")
    except (OSError, ValueError, duckdb.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, default=str, ensure_ascii=False))


if __name__ == "__main__":
    main()
