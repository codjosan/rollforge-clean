"""Post-settlement collateral headroom and frozen-book margin shocks."""

from dataclasses import dataclass

from rollforge.ledger import margin_per_lot


@dataclass(frozen=True)
class Headroom:
    session: int
    cash: int
    margin: int
    free_collateral: int
    forced_lots: int
    stressed_margin: int
    stressed_gap: int


def snapshot_headroom(market, entries, multiplier_bps=20_000):
    """Recompute exposure at each close and stress the frozen position vector."""
    if type(multiplier_bps) is not int or multiplier_bps < 1:
        raise ValueError("Margin shock must be a positive integer")
    terms = {contract.code: contract for contract in market.contracts}
    output = []
    for frame, entry in zip(market.sessions, entries, strict=True):
        if frame.index != entry.index:
            raise ValueError("Ledger session mismatch")
        quotes = frame.as_dict()
        positions = dict(entry.positions)
        if len(positions) != len(entry.positions) or any(code not in quotes for code in positions):
            raise ValueError("Invalid position map for collateral report")
        per_lot = {code: margin_per_lot(terms[code], quotes[code]) for code in positions}
        margin = sum(abs(lots) * per_lot[code] for code, lots in positions.items())
        if margin != entry.required_margin:
            raise ValueError("Collateral requirement does not reconcile")
        stressed = sum(abs(lots) * ((per_lot[code]*multiplier_bps+9999)//10_000)
                       for code, lots in positions.items())
        output.append(Headroom(entry.index, entry.cash_after, margin, entry.cash_after-margin,
                               sum(abs(order.lots) for order in entry.forced),
                               stressed, max(0, stressed-entry.cash_after)))
    return tuple(output)


def headroom_report(snapshots):
    snapshots = tuple(snapshots)
    if not snapshots:
        raise ValueError("Collateral report requires snapshots")
    peak = max(snapshots, key=lambda item: item.stressed_gap)
    low = min(snapshots, key=lambda item: item.free_collateral)
    consecutive = maximum = 0
    for item in snapshots:
        consecutive = consecutive + 1 if item.stressed_gap > 0 else 0
        maximum = max(maximum, consecutive)
    return {"worst_stress_gap": peak.stressed_gap, "worst_stress_session": peak.session,
            "minimum_headroom": low.free_collateral, "minimum_headroom_session": low.session,
            "longest_stress_gap_streak": maximum,
            "total_forced_lots": sum(item.forced_lots for item in snapshots)}
