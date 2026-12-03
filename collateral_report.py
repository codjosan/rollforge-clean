"""Show frozen-position margin shocks alongside actual forced reductions."""

import argparse
from dataclasses import asdict
import json

from rollforge.collateral import headroom_report, snapshot_headroom
from rollforge.fixtures import generate
from rollforge.rolls import simulate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=701)
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--cash", type=int, default=650_000)
    parser.add_argument("--multiplier-bps", type=int, default=20_000)
    args = parser.parse_args()
    market = generate(args.seed, args.days)
    positions = {"ENERGY": 6, "RATES": -7, "GRAIN": 2}
    entries = simulate(market, positions, args.cash)
    snapshots = snapshot_headroom(market, entries, args.multiplier_bps)
    result = {"summary": headroom_report(snapshots), "snapshots": [asdict(x) for x in snapshots],
              "seed": args.seed, "shock_bps": args.multiplier_bps}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
