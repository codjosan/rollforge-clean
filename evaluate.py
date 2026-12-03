"""Exact ledger, no-lookahead, attribution and performance gates."""

import argparse
from dataclasses import replace
import json
from statistics import median
from time import perf_counter

from rollforge import attribution, candidate, ledger, rolls
from rollforge.fixtures import FAMILIES, generate, order_fixture
from rollforge.model import Contract, Market, Order, Quote, Session
from rollforge.stress import shock


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def tiny():
    contracts = (Contract("A", "F", 0, 2, 10, 100),
                 Contract("B", "F", 0, 4, 10, 140))
    days = tuple(Session(i, (Quote("A", value, 10, 0), Quote("B", 102, 20, 0)))
                 for i, value in enumerate((100, 90, 96)))
    return Market(contracts, days), ((Order("A", 1),), (), ())


def ledger_gate(seed):
    work, requests = tiny()
    expected = ledger.replay(work, requests, 500)
    require(candidate.replay(work, iter(requests), 500) == expected, "Handworked tape differs")
    matched = 0
    for days, cash in ((40, 300_000), (65, 1_500_000), (80, 60_000)):
        market = generate(seed + days, days)
        orders = order_fixture(market, seed, 12)
        require(candidate.replay(market, iter(orders), cash) == ledger.replay(market, orders, cash),
                f"Settlement or liquidation mismatch on {days} days")
        matched += days
    return {"sessions": matched + len(work.sessions)}


def replay_gate(seed):
    market = generate(seed, 71)
    targets = dict(zip(FAMILIES, (5, -4, 4, -3), strict=True))
    observed = candidate.simulate(market, targets, 750_000)
    require(observed == rolls.simulate(market, targets, 750_000), "Roll simulation mismatch")
    for cutoff in (9, 27, 40, 62):
        changed = shock(market, cutoff, 70, ticks=-400, volume_bps=1500, margin_bps=33_000)
        actual = candidate.simulate(changed, targets, 750_000)
        require(actual[:cutoff] == observed[:cutoff], "Future input influenced prefix")
    return {"sessions": len(observed), "perturbations": 4}


def attribution_gate(seed):
    market = generate(seed, 82)
    positions = dict(zip(FAMILIES, (3, -4, 0, -2), strict=True))
    entries = rolls.simulate(market, positions, 550_000)
    expected = attribution.analyze(market, entries)
    actual = candidate.analyze(market, iter(entries))
    require(actual == expected, "Attribution differs from independent reporting")
    broken = (replace(entries[0], cash_after=entries[0].cash_after+1),) + entries[1:]
    try:
        candidate.analyze(market, broken)
    except ValueError:
        pass
    else:
        raise AssertionError("Unreconciled ledger was accepted")
    return {"rolls": len(expected["rolls"]), "market_variation": expected["variation"]}


def benchmark(seed, days, reference_only):
    market = generate(seed, days)
    orders = order_fixture(market, seed + 1, 130)
    reference_times, candidate_times = [], []
    for _ in range(3):
        start = perf_counter()
        exact = ledger.replay(market, orders, 1_000_000)
        reference_times.append(perf_counter() - start)
        if not reference_only:
            start = perf_counter()
            received = candidate.replay(market, orders, 1_000_000)
            candidate_times.append(perf_counter() - start)
            require(received == exact, "Exact ledger mismatch in benchmark")
    results = {"seed": seed, "days": days, "reference_seconds": median(reference_times)}
    if not reference_only:
        results.update(candidate_seconds=median(candidate_times),
                       speedup=median(reference_times)/median(candidate_times))
    return results


def main():
    gates = {"ledger": ledger_gate, "rolls": replay_gate, "attribution": attribution_gate}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", choices=("all", *gates), default="all")
    parser.add_argument("--seed", type=int, default=701)
    parser.add_argument("--days", type=int, default=300)
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--reference-only", action="store_true")
    args = parser.parse_args()
    if args.benchmark or args.reference_only:
        print(json.dumps(benchmark(args.seed, args.days, args.reference_only), indent=2))
        return
    names = tuple(gates) if args.gate == "all" else (args.gate,)
    results = {}
    for key in names:
        try:
            results[key] = {"passed": True, "details": gates[key](args.seed)}
        except (ValueError, AssertionError, NotImplementedError) as error:
            results[key] = {"passed": False, "error": str(error)}
    print(json.dumps(results, indent=2))
    raise SystemExit(int(not all(row["passed"] for row in results.values())))


if __name__ == "__main__":
    main()
