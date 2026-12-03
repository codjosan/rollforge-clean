"""Implement the evaluated entry points independently from the reference."""

from rollforge.model import Fees, RollRule


def replay(market, request_stream, cash, fees=Fees()):
    raise NotImplementedError("Implement indexed settlement and accelerated liquidation")


def simulate(market, targets, cash, rule=RollRule(), fees=Fees()):
    raise NotImplementedError("Implement causal rolls and ledger integration")


def analyze(market, entries):
    raise NotImplementedError("Implement reconciled attribution and roll diagnostics")
