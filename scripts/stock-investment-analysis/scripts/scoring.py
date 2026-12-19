"""Score two checks per node, preserving unknowns."""
import json
import sys

def score(values):
    weights = [10, 15, 10, 15, 25, 15, 5, 5]
    if len(values) != 16:
        raise ValueError("Expected 16 checks")
    nodes = []
    for i, weight in enumerate(weights):
        known = [float(x) for x in values[2*i:2*i+2] if x != "?"]
        if any(x not in (0, .5, 1) for x in known):
            raise ValueError("Allowed: 0 0.5 1 ?")
        nodes.append(dict(earned=sum(known)*weight/2, available=len(known)*weight/2))
    low = sum(n["earned"] for n in nodes)
    coverage = sum(n["available"] for n in nodes)
    return dict(version="2.0", nodes=nodes, coverage_pct=coverage, interval=[low, low+100-coverage])

if __name__ == "__main__":
    print(json.dumps(score(sys.argv[1:])))
