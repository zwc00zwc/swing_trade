import json
import sys
from datetime import date

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from scripts.cli import main
from src.service.publish_service import sync
from src.repository.local.releases import resolve_version


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.setenv("SWING_DATA_DIR", str(tmp_path / "local"))
    symbols = tmp_path / "stocks.csv"
    symbols.write_text("股票代码,股票简称,同花顺代码\n000001,测试,000001.SZ\n", encoding="utf8")
    bars = tmp_path / "bars.csv"
    bars.write_text(
        "exchange_code,stock_code,trade_date,open_price,high_price,low_price,close_price,prev_close,volume,amount\n"
        + "".join(f"SZ,000001,2026-01-0{i},10,11,9,11,10,100,{i*100}\n" for i in range(1,7)),
        encoding="utf8",
    )
    return symbols, bars


def test_daily(inputs, monkeypatch, capsys):
    symbols, bars = inputs
    monkeypatch.setattr(sys, "argv", ["swing-trade", "daily", "--symbols", str(symbols),
                                     "--bars", str(bars), "--date", "2026-01-06"])
    main()
    result = json.loads(capsys.readouterr().out)
    assert result["count"] == 1
    assert result["version_id"] == resolve_version()
    with TestClient(app) as client:
        assert client.get("/openapi.json").status_code == 200
        assert client.get("/health/ready").json()["bars"] == 6
        stocks = client.get("/api/v1/stocks?keyword=000001.SZ").json()
        stock = stocks["items"][0]
        assert stock["stock_code"] == "000001"
        assert stock["listing_board"] == "主板"
        assert client.get("/api/v1/stocks?listing_board=科创板").json()["total"] == 0
        path = f"/api/v1/stocks/{stock['stock_id']}/bars"
        series = client.get(path + "?start=2026-01-06&end=2026-01-06").json()
        assert float(series["items"][0]["change_pct"]) == 10
        url = "/api/v1/screenings/" + result["run_id"] + "/results"
        assert client.get(url).json()["items"][0]["baseline"] == 300


def test_bad_input_does_not_replace_current(inputs):
    symbols, bars = inputs
    version = sync(symbols, bars)["version_id"]
    with pytest.raises(ValueError):
        sync(symbols, bars, date(2026, 1, 7))
    with pytest.raises(ValueError):
        sync(symbols)
    with bars.open("a") as f:
        f.write("SZ,000001,2026-01-06,10,11,9,11,10,100,600\n")
    with pytest.raises(ValueError):
        sync(symbols, bars)
    assert resolve_version() == version


def test_empty_and_versioned(inputs):
    with TestClient(app) as client:
        assert client.get("/health/ready").status_code == 503
        assert client.get("/api/v1/stocks").status_code == 503
        symbols, bars = inputs
        version = sync(symbols)["version_id"]
        sync(symbols, bars)
        path = "/api/v1/stocks/2000001/bars?start=2026-01-01&end=2026-01-06"
        assert client.get(path + "&version_id=" + version).json()["items"] == []
        assert len(client.get(path).json()["items"]) == 6
        assert client.get("/api/v1/stocks/1").status_code == 404


def test_listing_boards(inputs):
    symbols, _ = inputs
    with symbols.open("a", encoding="utf8") as f:
        for code in ("688001.SH", "689009.SH", "300001.SZ", "301001.SZ",
                     "302132.SZ", "920001.BJ", "603001.SH", "999999.SH"):
            f.write(f"{code[:6]},测试,{code}\n")
    sync(symbols)
    with TestClient(app) as client:
        for board, count in {"科创板": 2, "创业板": 3, "北交所": 1, "主板": 2}.items():
            data = client.get("/api/v1/stocks", params={"listing_board": board}).json()
            assert data["total"] == count
            assert all(row["listing_board"] == board for row in data["items"])
        assert client.get("/api/v1/stocks?keyword=999999").json()["items"][0]["listing_board"] is None
