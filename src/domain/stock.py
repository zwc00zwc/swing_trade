from dataclasses import dataclass
from datetime import date
import re


@dataclass(frozen=True)
class StockCode:
    exchange: str
    code: str

    def __post_init__(self):
        if self.exchange not in {"SH", "SZ", "BJ"} or not re.fullmatch(r"[0-9]{6}", self.code):
            raise ValueError("Invalid stock code")

    @property
    def symbol(self):
        return f"{self.code}.{self.exchange}"


@dataclass(frozen=True)
class Stock:
    id: int
    code: str
    exchange: str
    listed: date | None
    delisted: date | None

    def __post_init__(self):
        StockCode(self.exchange, self.code)

    @property
    def symbol(self):
        return f"{self.code}.{self.exchange}"

    def active(self, day):
        return (not self.listed or self.listed <= day) and (not self.delisted or day <= self.delisted)
