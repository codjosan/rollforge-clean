"""Integer price-tick, lot and cash-cent data model."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Contract:
    code: str
    family: str
    listed: int
    last_trade: int
    multiplier: int
    initial_margin: int

    def __post_init__(self):
        if not self.code or not self.family or self.listed > self.last_trade:
            raise ValueError("Invalid contract identity or life")
        if self.multiplier <= 0 or self.initial_margin <= 0:
            raise ValueError("Invalid monetary terms")


@dataclass(frozen=True)
class Quote:
    code: str
    settle: int
    volume: int
    half_spread: int
    margin_multiplier_bps: int = 10_000

    def __post_init__(self):
        if not self.code or min(self.volume, self.half_spread) < 0:
            raise ValueError("Invalid quote")
        if self.margin_multiplier_bps <= 0:
            raise ValueError("Invalid margin multiplier")


@dataclass(frozen=True)
class Session:
    index: int
    quotes: tuple[Quote, ...]
    collateral_bps: int = 0

    def as_dict(self):
        result = {quote.code: quote for quote in self.quotes}
        if len(result) != len(self.quotes):
            raise ValueError("Duplicate quote")
        return result


@dataclass(frozen=True)
class Market:
    contracts: tuple[Contract, ...]
    sessions: tuple[Session, ...]

    def __post_init__(self):
        metadata = {contract.code: contract for contract in self.contracts}
        if not metadata or len(metadata) != len(self.contracts) or not self.sessions:
            raise ValueError("Invalid contract universe")
        previous = self.sessions[0].index - 1
        for session in self.sessions:
            if session.index != previous + 1:
                raise ValueError("Sessions must be contiguous")
            previous = session.index
            for code in session.as_dict():
                if code not in metadata:
                    raise ValueError("Unknown contract")
                contract = metadata[code]
                if not contract.listed <= session.index <= contract.last_trade:
                    raise ValueError("Quote outside contract life")
            required = {code for code, contract in metadata.items()
                        if contract.listed <= session.index <= contract.last_trade}
            if session.as_dict().keys() != required:
                raise ValueError("Every live contract requires a settlement")


@dataclass(frozen=True)
class Fees:
    per_lot: int = 30
    liquidation_per_lot: int = 100

    def __post_init__(self):
        if min(self.per_lot, self.liquidation_per_lot) < 0:
            raise ValueError("Negative fees")


@dataclass(frozen=True)
class Order:
    code: str
    lots: int


@dataclass(frozen=True)
class Entry:
    index: int
    cash_before: int
    variation: int
    interest: int
    friction: int
    cash_after: int
    required_margin: int
    positions: tuple[tuple[str, int], ...]
    forced: tuple[Order, ...]


@dataclass(frozen=True)
class RollRule:
    buffer: int = 3
    confirmation: int = 2

    def __post_init__(self):
        if self.buffer < 1 or self.confirmation < 1:
            raise ValueError("Roll parameters must be positive")
