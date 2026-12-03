"""Portfolio cash shortfall distributions from reconciled daily ledger changes."""

import math
from statistics import fmean

from riskforge import expected_shortfall
from riskforge.scenarios import METHODS, ScenarioConfig, generate


def ledger_returns(entries):
    """Normalize daily cash P&L by fixed initial capital, an additive scale."""
    entries = tuple(entries)
    if len(entries) < 2 or entries[0].cash_before <= 0:
        raise ValueError("Require at least two entries and positive initial capital")
    capital = entries[0].cash_before
    result = []
    prior = capital
    for entry in entries:
        if entry.cash_before != prior:
            raise ValueError("Ledger cash path is inconsistent")
        value = entry.variation + entry.interest - entry.friction
        if prior + value != entry.cash_after:
            raise ValueError("Ledger change is inconsistent")
        result.append((value / capital,))
        prior = entry.cash_after
    return tuple(result)


def compare(entries, days=5, count=500, confidence=0.975, seed=701):
    if not 0 < confidence < 1:
        raise ValueError("Risk confidence must be in (0,1)")
    history = ledger_returns(entries)
    result = []
    for method in METHODS:
        settings = ScenarioConfig(method, count=count, days=days, seed=seed)
        scenarios = generate(history, settings)
        losses = sorted(-row[0] for row in scenarios)
        result.append({"method": method, "observations": len(losses),
                       "mean_loss": fmean(losses),
                       "var": losses[math.ceil(confidence*len(losses))-1],
                       "es": expected_shortfall(losses, confidence)})
    return result


def walk_forward(entries, lookback, config, confidence=0.95):
    """Forecast nonoverlapping cumulative normalized losses with no future input."""
    from dataclasses import replace

    if not 0 < confidence < 1:
        raise ValueError("Risk confidence must be in (0,1)")
    history = ledger_returns(entries)
    if lookback < max(config.days, 2) or len(history) < lookback + config.days:
        raise ValueError("Insufficient walk-forward observations")
    records = []
    for start in range(lookback, len(history)-config.days+1, config.days):
        calibration = history[start-lookback:start]
        samples = generate(calibration, replace(config, seed=config.seed+start))
        losses = sorted(-row[0] for row in samples)
        var = losses[math.ceil(confidence * len(losses))-1]
        observed = -math.fsum(row[0] for row in history[start:start+config.days])
        records.append({"start": start, "end": start+config.days-1, "actual": observed,
                        "var": var, "es": expected_shortfall(losses, confidence),
                        "exception": observed > var})
    return records
