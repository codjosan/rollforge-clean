"""Run reproducible futures roll, stress and portfolio risk studies."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from riskforge.scenarios import ScenarioConfig
from rollforge.attribution import analyze
from rollforge.continuous import gap_report, stitch
from rollforge.feed import encode_market, parse_market
from rollforge.fixtures import FAMILIES, generate
from rollforge.risk import compare, walk_forward
from rollforge.rolls import simulate
from rollforge.stress import sequential_comparison, shock


def report(market, seed, cash, include_entries):
    targets = {family: lots for family, lots in zip(FAMILIES, (5, -4, 6, -3), strict=True)
               if family in {item.family for item in market.contracts}}
    entries = simulate(market, targets, cash)
    first = len(entries)//3
    last = first+min(6, len(entries)//3)
    start_index = market.sessions[0].index
    cases = (
        ("margin-surge", shock(market, start_index+first, start_index+last, margin_bps=32_000)),
        ("sudden-selloff", shock(market, start_index+first, start_index+last, ticks=-450)),
    )
    result = {"seed": seed, "sessions": len(entries), "initial_cash": cash,
              "attribution": analyze(market, entries),
              "continuous_gaps": {family: gap_report(stitch(market, family)) for family in targets},
              "stress": sequential_comparison(simulate, market, cases, targets, cash)}
    if len(entries) >= 10:
        result["scenario_risk"] = compare(entries, seed=seed)
    if len(entries) >= 30:
        result["walk_forward"] = walk_forward(entries, 25, ScenarioConfig("block", days=5,
                                                                         count=100, seed=seed))
    if include_entries:
        result["entries"] = [asdict(value) for value in entries]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=701)
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--cash", type=int, default=650_000)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--save-market", type=Path)
    parser.add_argument("--entries", action="store_true")
    args = parser.parse_args()
    if args.input is None:
        market = generate(args.seed, args.days)
    else:
        with args.input.open(encoding="utf-8-sig") as source:
            market = parse_market(source)
    if args.save_market:
        args.save_market.write_text("\n".join(encode_market(market))+"\n", encoding="utf-8")
    print(json.dumps(report(market, args.seed, args.cash, args.entries), indent=2))


if __name__ == "__main__":
    main()
