from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import NamedTuple


class BarError(ValueError):
    """Validation error safe to display without exposing client or connection details."""


def number(value):
    try:
        n = Decimal(str(value))
        if n.is_finite() and n >= 0:
            return n
    except InvalidOperation:
        pass
    raise BarError("invalid bar number")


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
        self._validate_values(self.open_price, self.high_price, self.low_price, self.close_price,
                              self.volume, self.amount)

    @staticmethod
    def _validate_values(opening, high, low, close, volume, amount):
        if not (0 < low <= opening <= high and low <= close <= high):
            raise BarError("invalid prices")
        if not (0 < volume < 2**63 and 0 < amount < 10**20 and high < 10**14):
            raise BarError("invalid bar range")

    @classmethod
    def from_forward(cls, code, exchange, prices, volume, amount):
        """Use the same storage precision for overlap checks and updates."""
        cls._validate_values(*prices, volume, amount)
        rounded = (p.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP) for p in prices)
        row = cls(code, exchange, *rounded,
                  int(volume.to_integral_value(rounding=ROUND_HALF_UP)),
                  amount.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
        row.validate()
        return row
