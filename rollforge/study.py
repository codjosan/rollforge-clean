"""Matched roll-rule studies with separate historical and evaluation segments."""

from dataclasses import asdict, dataclass, replace
from statistics import fmean

from rollforge.attribution import analyze
from rollforge.model import Market, RollRule
from rollforge.rolls import simulate


@dataclass(frozen=True)
class RuleStudy:
    rule: RollRule
    training_pnl: float
    training_friction: float
    training_forced_days: float
    training_drawdown: float


def default_rules():
    return tuple(RollRule(buffer, confirmation)
                 for buffer in (1, 3, 5, 8) for confirmation in (1, 2, 4))


def split_markets(market, boundary):
    if type(boundary) is not int or not 1 <= boundary < len(market.sessions):
        raise ValueError("Both study segments require at least one session")
    return (Market(market.contracts, market.sessions[:boundary]),
            Market(market.contracts, market.sessions[boundary:]))


def metrics(market, targets, cash, rule, runner):
    report = analyze(market, runner(market, targets, cash, rule))
    return (report["cash_end"] - report["cash_start"], report["friction"],
            report["forced_days"], report["max_drawdown"])


def rank_rules(training, targets, cash, rules=None, runner=simulate):
    """Select the top rule on equally weighted development episodes."""
    training = tuple(training)
    rules = default_rules() if rules is None else tuple(rules)
    if not training or not rules:
        raise ValueError("Training episodes and roll rules are required")
    if len(set(rules)) != len(rules):
        raise ValueError("Duplicate roll rule")
    results = []
    for rule in rules:
        scores = (metrics(market, targets, cash, rule, runner) for market in training)
        columns = tuple(zip(*scores, strict=True))
        results.append(RuleStudy(rule, *(fmean(column) for column in columns)))
    return tuple(sorted(results, key=lambda row: (-row.training_pnl, row.training_drawdown,
                                                  row.rule.buffer, row.rule.confirmation)))


def evaluate_rules(training, holdout, targets, cash, runner=simulate):
    """Freeze the selection before running any held-out episode."""
    ranking = rank_rules(training, targets, cash, runner=runner)
    holdout = tuple(holdout)
    if not holdout:
        raise ValueError("Need held-out episodes")
    chosen = ranking[0].rule
    baseline = RollRule()
    matched = []
    for market in holdout:
        strategy = metrics(market, targets, cash, chosen, runner)
        reference = metrics(market, targets, cash, baseline, runner)
        matched.append({"pnl_delta": strategy[0] - reference[0],
                        "friction_delta": strategy[1] - reference[1],
                        "forced_days_delta": strategy[2] - reference[2],
                        "drawdown_delta": strategy[3] - reference[3]})
    return {"selected_rule": asdict(chosen), "training_ranking": [asdict(item) for item in ranking],
            "matched_holdout": matched,
            "mean_holdout": {key: fmean(row[key] for row in matched) for key in matched[0]}}


def fee_sensitivity(market, targets, cash, fee_levels, runner=simulate):
    """Compare the same tape after changing voluntary and forced fees."""
    from rollforge.model import Fees

    fees = tuple(fee_levels)
    if not fees:
        raise ValueError("Provide fee assumptions")
    rows = []
    for level in fees:
        settings = Fees() if level is None else replace(Fees(), per_lot=level)
        report = analyze(market, runner(market, targets, cash, RollRule(), settings))
        rows.append({"fee": settings.per_lot, "cash_end": report["cash_end"],
                     "friction": report["friction"], "forced_days": report["forced_days"]})
    return rows
