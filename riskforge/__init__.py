from dataclasses import dataclass
import math

HORIZONS = (10, 20, 40, 60, 120)


@dataclass(frozen=True)
class Tape:
    horizons: tuple[int, ...]
    reduced: frozenset[int]
    current: tuple[tuple[float, ...], ...]
    stressed: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class Trade:
    trade_id: str
    desk: str
    delta: tuple[tuple[int, float], ...] = ()
    gamma: tuple[tuple[int, int, float], ...] = ()


@dataclass(frozen=True)
class Report:
    current_full: float
    current_reduced: float
    stressed_reduced: float
    stressed_metric: float
    desk_contributions: dict[str, float]


def expected_shortfall(losses, confidence=0.975):
    """Return signed historical ES."""
    from riskforge.valuation import tail
    return tail(tuple(losses), confidence)[0]


def batch_report(tape, trades, confidence=0.975):
    """Revalue the complete book from source inputs."""
    from riskforge.valuation import calculate
    return calculate(tape, trades, confidence)


class Engine:
    """Atomic batch-backed baseline for the incremental exercise."""

    def __init__(self, tape, confidence=0.975):
        from riskforge.valuation import validate_tape

        validate_tape(tape)
        if not math.isfinite(confidence) or not 0 <= confidence < 1:
            raise ValueError("Confidence must be in [0, 1)")
        self.tape = tape
        self.confidence = confidence
        self._book = {}

    def apply(self, upserts=(), removes=()):
        """Validate and publish a single atomic amendment batch."""
        from riskforge.valuation import validated_book

        replacements = validated_book(upserts, len(self.tape.horizons))
        removals = tuple(removes)
        remove_ids = set(removals)
        if len(remove_ids) != len(removals):
            raise ValueError("Duplicate removal")
        if remove_ids & replacements.keys():
            raise ValueError("An ID cannot be removed and replaced together")
        if remove_ids - self._book.keys():
            raise ValueError("Cannot remove an unknown ID")
        candidate = self._book.copy()
        for trade_id in removals:
            del candidate[trade_id]
        candidate.update(replacements)
        self._book = candidate

    def report(self):
        """Return a detached risk snapshot."""
        return batch_report(self.tape, self._book.values(), self.confidence)
