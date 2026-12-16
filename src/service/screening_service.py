from datetime import date
from uuid import uuid4

from src.repository.local import screenings
from .strategies import STRATEGIES


def screen(strategy: str, day: date, version=None):
    version_id, candidates = screenings.select_candidates(version, day, STRATEGIES[strategy])
    result = dict(run_id=uuid4().hex, version_id=version_id, strategy=strategy,
                  trade_date=day.isoformat(), count=len(candidates), items=candidates)
    screenings.save(result)
    return {k: v for k, v in result.items() if k != "items"}


def results(run_id, page, size):
    result = screenings.load(run_id)
    result["items"] = result["items"][(page - 1) * size:page * size]
    return result
