"""Transparent settlement and collateral ledger used as an independent oracle."""

from rollforge.model import Entry, Fees, Order


def margin_per_lot(contract, quote):
    return (contract.initial_margin * quote.margin_multiplier_bps + 9999) // 10_000


def margin_total(positions, terms, quotes):
    return sum(abs(lots) * margin_per_lot(terms[code], quotes[code])
               for code, lots in positions.items())


def trade_cost(order, terms, quotes, fees, forced):
    return abs(order.lots) * (terms[order.code].multiplier * quotes[order.code].half_spread
                              + fees.per_lot + (fees.liquidation_per_lot if forced else 0))


def normalize_orders(orders, quotes):
    amounts = {}
    for order in orders:
        if order.code not in quotes or type(order.lots) is not int:
            raise ValueError("Orders require a live contract and integer lots")
        amounts[order.code] = amounts.get(order.code, 0) + order.lots
    return tuple(Order(code, lots) for code, lots in sorted(amounts.items()) if lots)


def apply(positions, order):
    position = positions.get(order.code, 0) + order.lots
    if position:
        positions[order.code] = position
    else:
        positions.pop(order.code, None)


def choose_liquidation(positions, terms, quotes):
    return min(positions, key=lambda code: (-margin_per_lot(terms[code], quotes[code]), code))


def settle(session, previous, positions, cash, terms, requests, fees):
    """Work on a new position map and force expiry and collateral restoration."""
    quotes = session.as_dict()
    positions = dict(positions)
    originals = cash
    interest = cash * session.collateral_bps // 10_000
    variation = sum((quotes[code].settle - previous[code].settle) * lots
                    * terms[code].multiplier for code, lots in positions.items())
    cash += interest + variation
    friction = 0
    forced = []
    for order in normalize_orders(requests, quotes):
        if terms[order.code].last_trade == session.index:
            old = positions.get(order.code, 0)
            new = old + order.lots
            if new * old < 0 or abs(new) > abs(old):
                raise ValueError("Cannot increase or flip a position at expiry")
        apply(positions, order)
        friction += trade_cost(order, terms, quotes, fees, False)
    for code in sorted(tuple(positions)):
        if terms[code].last_trade != session.index:
            continue
        order = Order(code, -positions[code])
        apply(positions, order)
        friction += trade_cost(order, terms, quotes, fees, True)
        forced.append(order)
    while positions and margin_total(positions, terms, quotes) > max(0, cash - friction):
        code = choose_liquidation(positions, terms, quotes)
        order = Order(code, -1 if positions[code] > 0 else 1)
        apply(positions, order)
        friction += trade_cost(order, terms, quotes, fees, True)
        forced.append(order)
    cash -= friction
    return Entry(session.index, originals, variation, interest, friction, cash,
                 margin_total(positions, terms, quotes), tuple(sorted(positions.items())),
                 tuple(forced))


def replay(market, request_stream, cash, fees=Fees()):
    terms = {contract.code: contract for contract in market.contracts}
    previous = {}
    positions = ()
    result = []
    for session, requests in zip(market.sessions, request_stream, strict=True):
        snapshot = settle(session, previous, positions, cash, terms, requests, fees)
        result.append(snapshot)
        cash = snapshot.cash_after
        positions = snapshot.positions
        previous = session.as_dict()
    return tuple(result)
