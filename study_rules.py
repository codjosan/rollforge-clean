"""Compare calendar and liquidity roll choices out of sample."""

import argparse
import json

from rollforge.fixtures import generate
from rollforge.study import evaluate_rules, fee_sensitivity, split_markets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=701)
    parser.add_argument("--episodes", type=int, default=3)
    parser.add_argument("--days", type=int, default=65)
    parser.add_argument("--cash", type=int, default=650_000)
    args = parser.parse_args()
    if args.episodes < 1 or args.days < 15:
        parser.error("Need positive episodes and at least 15 sessions")
    training, holdout = [], []
    for index in range(args.episodes):
        market = generate(args.seed + 103*index, args.days)
        first, second = split_markets(market, args.days * 2 // 3)
        training.append(first)
        holdout.append(second)
    targets = {"ENERGY": 5, "RATES": -4, "GRAIN": 3}
    result = evaluate_rules(training, holdout, targets, args.cash)
    result["fee_sensitivity"] = fee_sensitivity(holdout[0], targets, args.cash,
                                                (0, None, 100, 250))
    result["seed"] = args.seed
    result["episodes"] = args.episodes
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
