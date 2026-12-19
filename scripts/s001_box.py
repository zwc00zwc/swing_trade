"""S001 early alerts. Read chronological THS daily JSON from stdin. No network or writes."""
import json
import sys
from datetime import datetime, timedelta, timezone
from statistics import mean


def scan(bars):
    """Yield close-of-day observations only. Prices must use one adjustment basis."""
    for i in range(21, len(bars)):
        row = bars[i]
        if any(bars[j]["date_ms"] >= bars[j+1]["date_ms"] for j in range(i-21, i)):
            raise ValueError("Expected unique dates in ascending order")
        prior = bars[i-20:i]
        recent = bars[i-2:i+1]
        lo = min(b["low_price"] for b in prior)
        hi = max(b["high_price"] for b in prior)
        c = row["close_price"]
        if not (lo > 0 and 1.10 <= hi/lo <= 1.30 and lo <= c <= (lo+hi)/2):
            continue
        up = [bars[j] for j in range(i-20, i)
              if bars[j]["close_price"] > bars[j-1]["close_price"]]
        if not any(b["close_price"] >= 1.05*bars[j-1]["close_price"]
                   and b["close_price"] > b["open_price"]
                   for j, b in enumerate(prior, i-20)):
            continue
        peak = max(b["volume"] for b in up)
        if peak <= 0 or min(b["volume"] for b in recent) <= 0:
            continue
        ratio = mean(b["volume"] for b in recent)/peak
        if ratio > .65:
            continue
        pause = any(bars[j]["close_price"] <= .93*bars[j-1]["close_price"]
                    and bars[j]["volume"] >= 1.5*mean(b["volume"] for b in bars[j-5:j])
                    for j in range(i-2, i+1))
        prev = prior[-1]
        low = row["low_price"]
        rising = low > prev["low_price"] and c > prev["close_price"]
        rejection = (lo <= low < prev["low_price"] and
                     c > (row["high_price"]+low)/2 and
                     row["volume"] < mean(b["volume"] for b in prior[-5:]))
        confirm = (rising and c > max(b["high_price"] for b in prior[-2:])
                   and row["volume"] >= 1.2*mean(b["volume"] for b in prior[-2:]))
        stage = ("暂停" if pause else "收复" if confirm else "抬高" if rising
                 else "探低回收" if rejection else "观察")
        date = datetime.fromtimestamp(row["date_ms"]/1000, timezone(timedelta(hours=8)))
        yield dict(date=date.date().isoformat(), stage=stage, close=round(c, 3),
                   lower=round(lo, 3), upper=round(hi, 3), volume_ratio=round(ratio, 4),
                   invalidation=round(min(b["low_price"] for b in recent), 3))


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    for alert in scan(payload.get("data", payload)["item"]):
        print(json.dumps(alert, ensure_ascii=False))
