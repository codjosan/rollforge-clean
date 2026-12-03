"""Causal continuous futures diagnostics. These series are not cash ledgers."""

from dataclasses import dataclass

from rollforge.model import RollRule
from rollforge.rolls import target_code


@dataclass(frozen=True)
class Observation:
    index: int
    code: str | None
    raw: int | None
    stitched: int | None
    adjustment: int | None
    switch_gap: int | None


def stitch(market, family, rule=RollRule()):
    """Forward-adjust integer settlements with a same-day overlap at each switch."""
    if family not in {item.family for item in market.contracts}:
        raise ValueError("Unknown family")
    history = []
    prior = None
    pending = None
    adjustment = 0
    result = []
    for frame in market.sessions:
        quotes = frame.as_dict()
        gap = None
        if pending is None:
            result.append(Observation(frame.index, None, None, None, None, None))
            prior = None
            adjustment = 0
        else:
            current = quotes[pending].settle
            if prior is not None and pending != prior:
                if prior not in quotes:
                    raise ValueError("Cannot stitch a switch without a contemporaneous overlap")
                gap = current - quotes[prior].settle
                adjustment -= gap
            result.append(Observation(frame.index, pending, current, current + adjustment,
                                      adjustment, gap))
            prior = pending
        history.append(frame)
        pending = target_code(market, history, family, pending, rule)
    return tuple(result)


def daily_changes(series):
    """Rows without a mark break the change sequence."""
    output = []
    last = None
    for row in series:
        if last is not None and row.stitched is not None:
            output.append((row.index, row.stitched - last))
        last = row.stitched
    return tuple(output)


def raw_changes(series):
    previous = None
    result = []
    for row in series:
        if previous is not None and row.raw is not None:
            result.append((row.index, row.raw - previous))
        previous = row.raw
    return tuple(result)


def gap_report(series):
    raw = dict(raw_changes(series))
    stitched = dict(daily_changes(series))
    result = []
    for row in series:
        if row.switch_gap is None:
            continue
        observed = raw[row.index] - stitched[row.index]
        if observed != row.switch_gap:
            raise ValueError("Continuous series did not reconcile at roll")
        result.append({"session": row.index, "code": row.code, "raw_change": raw[row.index],
                       "stitched_change": stitched[row.index], "gap": observed})
    return result
