import json
from datetime import date

from fastapi import APIRouter, FastAPI, HTTPException, Query

from ..storage import data_dir, rows, snapshot

app = FastAPI(title="Swing Trade", version="0.1.0")
api = APIRouter(prefix="/api/v1")


@app.get("/health/live")
def live():
    return {"status": "ok"}


@app.get("/health/ready")
def ready():
    try:
        with snapshot() as (db, version):
            return {"version_id": version, **rows(db, """
                SELECT (SELECT count(*) FROM stocks) AS stocks,
                       count(*) AS bars, max(trade_date) AS latest_date FROM bars
            """)[0]}
    except (OSError, ValueError):
        raise HTTPException(503, "请先执行 swing-trade sync") from None


def open_version(version):
    if not version and not (data_dir() / "CURRENT").is_file():
        raise HTTPException(503, "请先同步数据")
    return snapshot(version)


@app.exception_handler(FileNotFoundError)
async def missing(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=404, content={"detail": "版本或结果不存在"})


Version = Query(default=None, pattern="^[a-f0-9]{32}$")


@api.get("/stocks")
def stocks(keyword: str = "", exchange_code: str = Query("", pattern="^(SH|SZ|BJ|)$"),
           page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
           version_id: str | None = Version):
    with open_version(version_id) as (db, version):
        where = """FROM stocks WHERE (contains(stock_name, ?) OR
            contains(stock_code || '.' || exchange_code, ?))
            AND (?='' OR exchange_code=?)"""
        args = [keyword, keyword.upper(), exchange_code, exchange_code]
        total = db.execute("SELECT count(*) " + where, args).fetchone()[0]
        items = rows(db, "SELECT * " + where + " ORDER BY stock_id LIMIT ? OFFSET ?",
                     args + [size, (page - 1) * size])
        return dict(version_id=version, total=total, items=items)


def get_stock(db, stock_id):
    found = rows(db, "SELECT * FROM stocks WHERE stock_id=?", [stock_id])
    if not found:
        raise HTTPException(404, "股票不存在")
    return found[0]


@api.get("/stocks/{stock_id}")
def detail(stock_id: int, version_id: str | None = Version):
    with open_version(version_id) as (db, version):
        return {"version_id": version, **get_stock(db, stock_id)}


@api.get("/stocks/{stock_id}/bars")
def bars(stock_id: int, start: date, end: date, version_id: str | None = Version):
    if start > end:
        raise HTTPException(422, "起始日晚于结束日")
    with open_version(version_id) as (db, version):
        get_stock(db, stock_id)
        items = rows(db, """SELECT *, round((close_price-prev_close)*100/prev_close,6)
            AS change_pct FROM bars WHERE stock_id=? AND trade_date BETWEEN ? AND ?
            ORDER BY trade_date""", [stock_id, start, end])
        return dict(version_id=version, items=items)


@api.get("/screenings/{run_id}/results")
def results(run_id: str, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200)):
    import re
    if not re.fullmatch("[a-f0-9]{32}", run_id):
        raise HTTPException(404, "运行不存在")
    result = json.loads((data_dir() / "results" / f"{run_id}.json").read_text(encoding="utf-8"))
    result["items"] = result["items"][(page - 1) * size:page * size]
    return result


app.include_router(api)
