"""Deterministic synthetic futures strips, liquidity migrations and shocks."""

from math import sin
from random import Random

from rollforge.model import Contract, Market, Order, Quote, Session


FAMILIES = ("ENERGY", "METAL", "RATES", "GRAIN")


def generate(seed=701, days=60, families=4):
    if not 1 <= families <= len(FAMILIES) or days < 1:
        raise ValueError("Invalid fixture dimensions")
    rng = Random(seed)
    terms = []
    for index, family in enumerate(FAMILIES[:families]):
        for ordinal, expiry in enumerate(range(14, days + 36, 11)):
            terms.append(Contract(f"{family}-{ordinal:03}", family, max(0, expiry-32),
                                  expiry, 25 + index * 13, 28_000 + index*6_000))
    levels = dict(zip(FAMILIES, (3_200, 8_500, 9_600, 4_900), strict=True))
    sessions = []
    for day in range(days):
        common = rng.gauss(0, 24)
        stress = day % 29 in (16, 17, 18)
        quotes = []
        for family in FAMILIES[:families]:
            levels[family] += round(common + rng.gauss(0, 18))
        for contract in terms:
            if not contract.listed <= day <= contract.last_trade:
                continue
            distance = contract.last_trade-day
            carry = round((2.9 * sin(day / 13) + 0.8) * distance)
            settle = levels[contract.family] + carry + rng.randrange(-4, 5)
            volume = max(0, round(1200 - abs(distance-8)*53 + rng.gauss(0, 140)))
            quotes.append(Quote(contract.code, settle, volume, 3 if stress else 1,
                                21_000 if stress else 10_000))
        sessions.append(Session(day, tuple(sorted(quotes,key=lambda item:item.code)), 1))
    return Market(tuple(terms), tuple(sessions))


def order_fixture(market, seed=1709, lots=12):
    rng = Random(seed)
    metadata = {term.code: term for term in market.contracts}
    output = []
    for session in market.sessions:
        candidates = tuple(quote.code for quote in session.quotes
                           if metadata[quote.code].last_trade > session.index)
        selected = rng.sample(candidates, min(3, len(candidates)))
        output.append(tuple(Order(code, rng.randint(-lots, lots)) for code in selected))
    return tuple(output)
