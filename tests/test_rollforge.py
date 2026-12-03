from dataclasses import replace
import unittest

from evaluate import tiny
from rollforge.attribution import analyze
from rollforge.continuous import gap_report, stitch
from rollforge.feed import encode_market, encode_orders, parse_market, parse_orders
from rollforge.fixtures import generate, order_fixture
from rollforge.ledger import replay
from rollforge.model import Fees, Order
from rollforge.risk import compare
from rollforge.rolls import simulate
from rollforge.stress import shock


class LedgerTests(unittest.TestCase):
    def test_hand_calculated_variation_and_expiry(self):
        market, orders = tiny()
        entries = replay(market, orders, 500)
        self.assertEqual([entry.variation for entry in entries], [0, -100, 60])
        self.assertEqual([entry.cash_after for entry in entries], [470, 370, 300])
        self.assertEqual(entries[-1].forced, (Order("A", -1),))
        self.assertEqual(entries[-1].positions, ())

    def test_margin_liquidation_priority_and_exact_fee(self):
        market, _ = tiny()
        entries = replay(market, ((Order("A", 1), Order("B", -1)), (), ()),
                         245, Fees(0, 1))
        self.assertEqual(entries[0].forced, ())
        self.assertEqual(entries[1].forced, (Order("B", 1),))
        self.assertEqual(entries[1].cash_after, 144)
        self.assertEqual(entries[1].required_margin, 100)

    def test_expiry_rejects_increased_lots(self):
        market, orders = tiny()
        with self.assertRaisesRegex(ValueError, "expiry"):
            replay(market, orders[:-1] + ((Order("A", 1),),), 500)

    def test_offsetting_requests_net_before_fees(self):
        market, _ = tiny()
        result = replay(market, ((Order("A", 5), Order("A", -5)), (), ()), 500)
        self.assertEqual(result[0].friction, 0)
        self.assertEqual(result[0].positions, ())

    def test_negative_prices_are_valid_settlements(self):
        market, orders = tiny()
        stressed = shock(market, 0, 2, ticks=-200)
        self.assertEqual(replay(stressed, orders, 500), replay(market, orders, 500))

    def test_feed_round_trip(self):
        market = generate(19, 21, 2)
        requests = order_fixture(market)
        self.assertEqual(parse_market(encode_market(market)), market)
        self.assertEqual(parse_orders(encode_orders(market, requests), market), requests)


class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = generate(701, 55)
        cls.positions = {"ENERGY": 5, "METAL": -2, "GRAIN": 3}
        cls.result = simulate(cls.market, cls.positions, 620_000)

    def test_perturbation_never_changes_past_orders(self):
        other = shock(self.market, 18, 54, ticks=-2_500, volume_bps=1_000)
        adjusted = simulate(other, self.positions, 620_000)
        self.assertEqual(self.result[:18], adjusted[:18])

    def test_accounting_reconciles(self):
        report = analyze(self.market, self.result)
        self.assertEqual(report["cash_start"] + report["variation"] + report["interest"]
                         - report["friction"], report["cash_end"])
        self.assertEqual(sum(report["variation_by_family"].values()), report["variation"])
        self.assertGreater(len(report["rolls"]), 0)

    def test_invalid_cash_reconciliation_detected(self):
        broken = (replace(self.result[0], friction=1),) + self.result[1:]
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            analyze(self.market, broken)

    def test_continuous_price_gap_is_not_equity(self):
        report = gap_report(stitch(self.market, "ENERGY"))
        self.assertGreater(len(report), 0)
        self.assertTrue(any(item["gap"] != 0 for item in report))
        for item in report:
            self.assertEqual(item["raw_change"] - item["gap"], item["stitched_change"])

    def test_scenario_risk_uses_common_ledger_input(self):
        one = compare(self.result, count=21)
        self.assertEqual(one, compare(self.result, count=21))
        self.assertEqual(len(one), 5)
        self.assertTrue(all(row["observations"] == 21 for row in one))
