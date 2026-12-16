from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class BarError(ValueError):
    """Validation error safe to display without exposing client or connection details."""


def number(value, scale):
    try:
        n = Decimal(str(value))
        if n.is_finite() and n >= 0 and n == n.quantize(Decimal(1).scaleb(-scale)):
            return n
    except InvalidOperation:
        pass
    raise BarError("invalid bar number or precision")


class DailyBar(NamedTuple):
    code: str
    exchange: str
    open_price: Decimal
    high_price: Decimal
    low_price: Decimal
    close_price: Decimal
    volume: int
    amount: Decimal

    def validate(self):
        if not (0 < self.low_price <= self.open_price <= self.high_price
                and self.low_price <= self.close_price <= self.high_price):
            raise BarError("invalid prices")
        if not (0 < self.volume < 2**63 and 0 < self.amount < 10**20 and self.high_price < 10**14):
            raise BarError("invalid bar range")
