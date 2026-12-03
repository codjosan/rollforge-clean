"""Transparent batch valuation and deterministic portfolio-tail allocation."""

from collections import defaultdict
from dataclasses import dataclass
import math

from riskforge import HORIZONS, Report


def validate_tape(tape):
    width = len(tape.horizons)
    if not width or any(horizon not in HORIZONS for horizon in tape.horizons):
        raise ValueError("Unsupported factor horizons")
    if not tape.reduced or any(type(i) is not int or not 0 <= i < width for i in tape.reduced):
        raise ValueError("Invalid reduced factor set")
    for window in (tape.current, tape.stressed):
        if not window:
            raise ValueError("An empty scenario window cannot be valued")
        for row in window:
            if len(row) != width or any(not math.isfinite(value) for value in row):
                raise ValueError("Invalid scenario vector")


def validated_book(trades, width):
    book = {}
    for trade in trades:
        if not isinstance(trade.trade_id, str) or not trade.trade_id.strip():
            raise ValueError("A trade ID is required")
        if not isinstance(trade.desk, str) or not trade.desk.strip():
            raise ValueError("A desk is required")
        if trade.trade_id in book:
            raise ValueError("Repeated trade ID")
        for i, value in trade.delta:
            if type(i) is not int or not 0 <= i < width or not math.isfinite(value):
                raise ValueError("Invalid delta coefficient")
        for i, j, value in trade.gamma:
            if (type(i) is not int or type(j) is not int
                    or not 0 <= i <= j < width or not math.isfinite(value)):
                raise ValueError("Invalid gamma coefficient")
        book[trade.trade_id] = trade
    return book


def tail(losses, confidence):
    """Return ES and original-order probability weights on portfolio scenarios."""
    if not math.isfinite(confidence) or not 0 <= confidence < 1:
        raise ValueError("Confidence must be in [0, 1)")
    if not losses or any(not math.isfinite(loss) for loss in losses):
        raise ValueError("Losses must be nonempty and finite")
    mass = len(losses) * (1 - confidence)
    ordered = sorted(losses, reverse=True)
    cutoff = ordered[math.ceil(mass) - 1]
    above = sum(loss > cutoff for loss in losses)
    tied = losses.count(cutoff)
    boundary = (mass - above) / (tied * mass)
    weights = tuple(1 / mass if loss > cutoff else boundary if loss == cutoff else 0.0
                    for loss in losses)
    return math.fsum(loss * weight for loss, weight in zip(losses, weights)), weights


def trade_pnl(trade, row):
    linear = math.fsum(coefficient * row[i] for i, coefficient in trade.delta)
    quadratic = math.fsum(coefficient * row[i] * row[j]
                          for i, j, coefficient in trade.gamma)
    return linear + quadratic


def by_desk(book):
    desks = defaultdict(list)
    for trade in book.values():
        desks[trade.desk].append(trade)
    return dict(desks)


def desk_pnl(desks, row):
    return {desk: math.fsum(trade_pnl(trade, row) for trade in trades)
            for desk, trades in desks.items()}


@dataclass(frozen=True)
class HorizonResult:
    weight: float
    es: float
    desk_tail: dict[str, float]


def horizon_result(desks, window, mask, confidence, weight, allocate):
    if not mask or not desks:
        return HorizonResult(weight, 0.0, {})
    pnl_by_scenario = []
    losses = []
    for row in window:
        masked = tuple(value if index in mask else 0.0 for index, value in enumerate(row))
        pnls = desk_pnl(desks, masked)
        losses.append(-math.fsum(pnls.values()))
        if allocate:
            pnl_by_scenario.append(pnls)
    es, weights = tail(tuple(losses), confidence)
    desk_tail = {}
    if allocate and es > 0:
        selected = tuple((pnl, probability) for pnl, probability in zip(pnl_by_scenario, weights)
                         if probability)
        desk_tail = {desk: math.fsum(-pnl[desk] * probability for pnl, probability in selected)
                     for desk in desks}
    return HorizonResult(weight, es, desk_tail)


def liquidity_curve(tape, desks, window, universe, confidence, allocate=False):
    curve = []
    previous = 0
    for horizon in HORIZONS:
        mask = frozenset(i for i in universe if tape.horizons[i] >= horizon)
        weight = (horizon - previous) / 10
        curve.append(horizon_result(desks, window, mask, confidence, weight, allocate))
        previous = horizon
    return tuple(curve)


def liquidity_total(curve):
    return math.sqrt(math.fsum(result.weight * max(result.es, 0) ** 2 for result in curve))


def stress_multiplier(current, stressed):
    if current <= 1e-12:
        if stressed <= 1e-12:
            return 1.0
        raise ValueError("Stressed reduced risk is positive with near-zero current risk")
    return max(1.0, stressed / current)


def allocate_desks(desks, current_curve, current_full, multiplier):
    if current_full == 0:
        return dict.fromkeys(desks, 0.0)
    return {
        desk: multiplier * math.fsum(
            result.weight * result.es * result.desk_tail[desk]
            for result in current_curve if result.desk_tail
        ) / current_full
        for desk in desks
    }


def calculate(tape, trades, confidence):
    validate_tape(tape)
    if not math.isfinite(confidence) or not 0 <= confidence < 1:
        raise ValueError("Confidence must be in [0, 1)")
    book = validated_book(trades, len(tape.horizons))
    desks = by_desk(book)
    current_curve = liquidity_curve(tape, desks, tape.current,
                                    range(len(tape.horizons)), confidence, allocate=True)
    current_full = liquidity_total(current_curve)
    current_reduced = liquidity_total(
        liquidity_curve(tape, desks, tape.current, tape.reduced, confidence)
    )
    stressed_reduced = liquidity_total(
        liquidity_curve(tape, desks, tape.stressed, tape.reduced, confidence)
    )
    multiplier = stress_multiplier(current_reduced, stressed_reduced)
    return Report(current_full, current_reduced, stressed_reduced, current_full * multiplier,
                  allocate_desks(desks, current_curve, current_full, multiplier))
