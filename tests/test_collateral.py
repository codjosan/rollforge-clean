from dataclasses import replace
import unittest

from evaluate import tiny
from rollforge.collateral import Headroom, headroom_report, snapshot_headroom
from rollforge.ledger import replay


class CollateralTests(unittest.TestCase):
    def test_worst_frozen_gap_and_expiry(self):
        market, orders = tiny()
        rows = snapshot_headroom(market, replay(market, orders, 500), 50_000)
        self.assertEqual(rows[0], Headroom(0, 470, 100, 370, 0, 500, 30))
        self.assertEqual(rows[-1].forced_lots, 1)
        self.assertEqual(rows[-1].stressed_gap, 0)
        report = headroom_report(rows)
        self.assertEqual(report["worst_stress_gap"], 130)
        self.assertEqual(report["longest_stress_gap_streak"], 2)

    def test_report_detects_corrupt_collateral(self):
        market, orders = tiny()
        ledger = replay(market, orders, 500)
        damaged = (replace(ledger[0], required_margin=0),) + ledger[1:]
        with self.assertRaisesRegex(ValueError, "reconcile"):
            snapshot_headroom(market, damaged)
