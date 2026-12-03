"""Point-in-time roll signal reference and request construction."""

from rollforge.model import Order, RollRule


def eligible(terms, family, next_index):
    return sorted((contract for contract in terms if contract.family == family
                   and contract.listed <= next_index < contract.last_trade),
                  key=lambda contract: (contract.last_trade, contract.code))


def target_code(market, history, family, current, rule=RollRule()):
    """At close t choose the next-session contract from observations through t."""
    if not history:
        return None
    next_index = history[-1].index + 1
    choices = eligible(market.contracts, family, next_index)
    if not choices:
        return None
    by_code = {contract.code: contract for contract in market.contracts}
    old = by_code.get(current)
    if old is None or current not in {item.code for item in choices}:
        return choices[0].code
    later = [contract for contract in choices if contract.last_trade > old.last_trade]
    if not later:
        return old.code
    challenger = later[0]
    if next_index >= old.last_trade - rule.buffer:
        return challenger.code
    if len(history) < rule.confirmation:
        return old.code
    for frame in history[-rule.confirmation:]:
        quotes = frame.as_dict()
        if (old.code not in quotes or challenger.code not in quotes
                or quotes[challenger.code].volume <= quotes[old.code].volume):
            return old.code
    return challenger.code


def requests_for(positions, targets):
    holdings = dict(positions)
    changes = []
    for code in sorted(holdings.keys() | targets.keys()):
        difference = targets.get(code, 0) - holdings.get(code, 0)
        if difference:
            changes.append(Order(code, difference))
    return tuple(changes)


def simulate(market, targets, cash, rule=RollRule(), fees=None):
    from rollforge.ledger import settle
    from rollforge.model import Fees

    fees = Fees() if fees is None else fees
    terms = {contract.code: contract for contract in market.contracts}
    positions = ()
    previous = {}
    history = []
    result = []
    desired_codes = {}
    pending = ()
    for session in market.sessions:
        entry = settle(session, previous, positions, cash, terms, pending, fees)
        result.append(entry)
        cash, positions, previous = entry.cash_after, entry.positions, session.as_dict()
        history.append(session)
        desired = {}
        for family, lot_target in sorted(targets.items()):
            name = target_code(market, history, family, desired_codes.get(family), rule)
            if name is not None and lot_target:
                desired[name] = lot_target
                desired_codes[family] = name
        pending = requests_for(positions, desired)
    return tuple(result)
