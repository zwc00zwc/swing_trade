"""Three scenarios in ascending order, rates as fractions."""
import json
import math
import sys

def evaluate(entry, bear, base, bull, cost, hurdle, *weights):
    if not all(map(math.isfinite, (entry, bear, base, bull, cost, hurdle, *weights))):
        raise ValueError("Finite inputs required")
    if not (entry > 0 and 0 <= bear <= base <= bull and 0 <= cost < 1 and hurdle >= 0):
        raise ValueError("Check price order and rates")
    if weights and (len(weights) != 3 or min(weights) < 0 or not math.isclose(sum(weights), 1)):
        raise ValueError("Three nonnegative probabilities must sum to one")
    prices = [bear, base, bull]
    value = sum(p*w for p, w in zip(prices, weights or [1/3]*3))
    return dict(mode="weighted" if weights else "sensitivity_only",
                returns=[p/entry-1-cost for p in prices], value=value,
                net=value/entry-1-cost, ceiling=value/(1+cost+hurdle))

if __name__ == "__main__":
    print(json.dumps(evaluate(*map(float, sys.argv[1:]))))
