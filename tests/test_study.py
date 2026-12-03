import unittest

from rollforge.fixtures import generate
from rollforge.rolls import simulate
from rollforge.study import default_rules, evaluate_rules, fee_sensitivity, rank_rules, split_markets


class StudyTests(unittest.TestCase):
    def test_study_chooses_rule_before_accessing_holdout(self):
        sample = generate(12, 28, families=2)
        development, holdout = split_markets(sample, 16)
        chosen = rank_rules((development,), {"ENERGY": 1}, 650_000)[0].rule
        events = []

        def observe(market, targets, cash, rule):
            events.append((market.sessions[0].index, rule))
            return simulate(market, targets, cash, rule)

        result = evaluate_rules((development,), (holdout,), {"ENERGY": 1}, 650_000, observe)
        training = events[:len(default_rules())]
        self.assertTrue(all(start == 0 for start, _ in training))
        self.assertEqual(events[len(training)], (16, chosen))
        self.assertEqual(len(result["matched_holdout"]), 1)

    def test_split_leaves_metadata_and_date_identity(self):
        market = generate(10, 22)
        train, holdout = split_markets(market, 10)
        self.assertEqual(train.contracts, market.contracts)
        self.assertEqual(train.sessions + holdout.sessions, market.sessions)
        with self.assertRaises(ValueError):
            split_markets(market, len(market.sessions))

    def test_fee_sensitivity_preserves_order_when_margin_is_slack(self):
        market = generate(11, 24)
        rows = fee_sensitivity(market, {"ENERGY": 1}, 10_000_000, (0, 30, 120))
        self.assertEqual([row["fee"] for row in rows], [0, 30, 120])
        self.assertGreater(rows[0]["cash_end"], rows[-1]["cash_end"])
        self.assertEqual([row["forced_days"] for row in rows], [0, 0, 0])
