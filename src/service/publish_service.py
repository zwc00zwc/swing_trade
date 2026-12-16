from src.common.config import ROOT
from src.repository.local.catalog import publish_csv
from src.repository.local.market import summary
from src.repository.postgres.export import export


def sync(symbols=None, bars=None, required_date=None):
    """CSV mode publishes a complete snapshot."""
    catalog = symbols or ROOT / "data" / "沪深北A股_代码简称_2026-12-15.csv"
    return publish_csv(catalog, bars, required_date)


def readiness():
    return summary()
