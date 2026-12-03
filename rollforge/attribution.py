"""Reconcile futures variation, costs and non-cash roll gaps."""

from collections import defaultdict


def signed_rolls(session, prior, current, terms):
    before, after = defaultdict(list), defaultdict(list)
    for code, lots in prior.items():
        before[terms[code].family].append((code, lots))
    for code, lots in current.items():
        after[terms[code].family].append((code, lots))
    quotes = session.as_dict()
    result = []
    for family in sorted(before.keys() & after.keys()):
        if len(before[family]) != 1 or len(after[family]) != 1:
            continue
        (old, old_lots), = before[family]
        (new, new_lots), = after[family]
        if old == new or old_lots * new_lots <= 0:
            continue
        matched = min(abs(old_lots), abs(new_lots))
        gap = (quotes[new].settle * terms[new].multiplier
               - quotes[old].settle * terms[old].multiplier)
        result.append({"index": session.index, "family": family, "old": old, "new": new,
                       "lots": matched if old_lots > 0 else -matched, "gap_per_lot": gap})
    return result


def analyze(market, entries):
    terms = {item.code: item for item in market.contracts}
    family_pnl = dict.fromkeys(sorted({term.family for term in terms.values()}), 0)
    old_positions, old_quotes = {}, {}
    rolls = []
    variation = interest = friction = 0
    prior_cash = first_cash = None
    peak = None
    drawdown = 0
    deficits = 0
    margin_calls = 0
    path = []
    for session, entry in zip(market.sessions, entries, strict=True):
        if entry.index != session.index or (prior_cash is not None and entry.cash_before != prior_cash):
            raise ValueError("Broken ledger ordering")
        if entry.cash_before + entry.variation + entry.interest - entry.friction != entry.cash_after:
            raise ValueError("Cash reconciliation mismatch")
        if entry.required_margin > max(0, entry.cash_after):
            raise ValueError("Unresolved collateral requirement")
        if first_cash is None:
            first_cash = peak = entry.cash_before
        quotes = session.as_dict()
        computed = 0
        for code, lots in old_positions.items():
            amount = (quotes[code].settle - old_quotes[code].settle) * terms[code].multiplier * lots
            computed += amount
            family_pnl[terms[code].family] += amount
        if entry.variation != computed:
            raise ValueError("Variation does not match held positions")
        positions = dict(entry.positions)
        rolls.extend(signed_rolls(session, old_positions, positions, terms))
        prior_cash = entry.cash_after
        old_positions, old_quotes = positions, quotes
        variation += entry.variation
        interest += entry.interest
        friction += entry.friction
        peak = max(peak, prior_cash)
        drawdown = max(drawdown, peak - prior_cash)
        deficits += prior_cash < 0
        margin_calls += bool(entry.forced)
        path.append(prior_cash)
    return {"cash_start": first_cash, "cash_end": prior_cash, "variation": variation,
            "interest": interest, "friction": friction, "variation_by_family": family_pnl,
            "max_drawdown": drawdown, "negative_cash_days": deficits, "forced_days": margin_calls,
            "rolls": rolls, "cash_path": path}
