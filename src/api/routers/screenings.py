from fastapi import APIRouter

from src.api.schemas.query import Page, Size
from src.service import screening_service

router = APIRouter(prefix="/screenings")


@router.get("/{run_id}/results")
def results(run_id: str, page: int = Page, size: int = Size):
    return screening_service.results(run_id, page, size)
