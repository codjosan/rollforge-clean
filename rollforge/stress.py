"""Matched scenario perturbations used in the research phase."""

from dataclasses import replace


def shock(market, first, last, family=None, ticks=0, margin_bps=10_000, volume_bps=10_000):
    if first > last or margin_bps <= 0 or volume_bps < 0:
        raise ValueError("Invalid stress window or scale")
    terms = {term.code: term for term in market.contracts}
    if family is not None and family not in {term.family for term in terms.values()}:
        raise ValueError("Unknown futures family")
    sessions = []
    for session in market.sessions:
        if not first <= session.index <= last:
            sessions.append(session)
            continue
        quotes = []
        for quote in session.quotes:
            if family is None or terms[quote.code].family == family:
                quote = replace(quote, settle=quote.settle+ticks,
                                margin_multiplier_bps=max(1, quote.margin_multiplier_bps*margin_bps//10_000),
                                volume=quote.volume*volume_bps//10_000)
            quotes.append(quote)
        sessions.append(replace(session, quotes=tuple(quotes)))
    return replace(market, sessions=tuple(sessions))


def sequential_comparison(run, market, scenarios, targets, cash):
    from rollforge.attribution import analyze

    base = analyze(market, run(market, targets, cash))
    rows = []
    for label, altered in scenarios:
        stress = analyze(altered, run(altered, targets, cash))
        rows.append({"label": label, "terminal_cash_delta": stress["cash_end"] - base["cash_end"],
                     "additional_friction": stress["friction"] - base["friction"],
                     "forced_days": stress["forced_days"],
                     "max_drawdown": stress["max_drawdown"],
                     "roll_count_change": len(stress["rolls"]) - len(base["rolls"])})
    return rows
