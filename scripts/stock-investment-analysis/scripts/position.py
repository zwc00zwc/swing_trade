"""Long-only lot sizing. All budgets are remaining amounts."""
import json
import sys
from decimal import Decimal

def size(*args):
    p, stop, stress, fee, single, group, cap, lot, first = map(Decimal, map(str, args))
    if not all(Decimal(str(x)).is_finite() for x in args):
        raise ValueError("Finite inputs required")
    if not (p > stop >= stress >= 0 and 0 <= fee < 1 and lot >= 1
            and lot == int(lot) and min(single, group, cap, first) >= 0):
        raise ValueError("Check exits, budgets and lot size")
    risk = p-stress+p*fee
    lots = min(min(single, group)//(lot*risk), cap//(lot*p*(1+fee)))
    def row(n):
        q = n*lot
        return dict(shares=int(q), amount=float(q*p), planned_loss=float(q*(p-stop+p*fee)),
                    stress_loss=float(q*risk))
    return dict(initial=row(min(lots, first//(lot*p*(1+fee)))), maximum=row(lots))

if __name__ == "__main__":
    print(json.dumps(size(*sys.argv[1:])))
