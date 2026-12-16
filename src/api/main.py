from fastapi import FastAPI
from fastapi.responses import JSONResponse

from src.common.errors import SnapshotUnavailable
from .routers import health, screenings, stocks

app = FastAPI(title="Swing Trade", version="0.1.0")
app.include_router(health.router)
app.include_router(stocks.router, prefix="/api/v1")
app.include_router(screenings.router, prefix="/api/v1")


@app.exception_handler(SnapshotUnavailable)
async def unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "请先同步数据"})


@app.exception_handler(FileNotFoundError)
async def missing(request, exc):
    message = str(exc) if str(exc) in {"股票不存在", "运行不存在"} else "版本或结果不存在"
    return JSONResponse(status_code=404, content={"detail": message})
