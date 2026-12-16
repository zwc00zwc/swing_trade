from datetime import date

from fastapi import APIRouter, HTTPException

from src.api.schemas.query import Board, Exchange, Page, Size, Version
from src.service import daily_bar_service, stock_service

router = APIRouter(prefix="/stocks")


@router.get("")
def stocks(keyword: str = "", exchange_code: str = Exchange, listing_board: str = Board,
           page: int = Page, size: int = Size, version_id: str | None = Version):
    return stock_service.search(keyword, exchange_code, listing_board, page, size, version_id)


@router.get("/{stock_id}")
def detail(stock_id: int, version_id: str | None = Version):
    return stock_service.detail(stock_id, version_id)


@router.get("/{stock_id}/bars")
def bars(stock_id: int, start: date, end: date, version_id: str | None = Version):
    try:
        return daily_bar_service.history(stock_id, start, end, version_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
