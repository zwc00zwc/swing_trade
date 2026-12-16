from fastapi import APIRouter, HTTPException

from src.service.publish_service import readiness

router = APIRouter(prefix="/health")


@router.get("/live")
def live():
    return {"status": "ok"}


@router.get("/ready")
def ready():
    try:
        return readiness()
    except (OSError, ValueError):
        raise HTTPException(503, "请先执行 swing-trade sync") from None
