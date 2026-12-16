import json
import re

from src.common.config import data_dir
from .releases import rows, snapshot


def select_candidates(version, day, sql):
    with snapshot(version) as (db, version_id):
        if not db.execute("SELECT 1 FROM bars WHERE trade_date=? LIMIT 1", [day]).fetchone():
            raise ValueError("该版本缺少目标日行情")
        return version_id, rows(db, sql, [day, day])


def save(result):
    directory = data_dir() / "results"
    directory.mkdir(parents=True, exist_ok=True)
    temp = directory / (result["run_id"] + ".tmp")
    temp.write_text(json.dumps(result, default=str, ensure_ascii=False), encoding="utf-8")
    temp.replace(temp.with_suffix(".json"))


def load(run_id):
    if not re.fullmatch("[a-f0-9]{32}", run_id):
        raise FileNotFoundError("运行不存在")
    path = data_dir() / "results" / f"{run_id}.json"
    return json.loads(path.read_text(encoding="utf-8"))
