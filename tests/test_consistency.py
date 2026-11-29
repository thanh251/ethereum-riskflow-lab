from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from riskflow.abm import (Agent, SimulationConfig, TransferIntent, execute_intents,
                          labels_from_transfers, make_agents, risk_ground_truth, simulate)
from riskflow.graph import build_graph
from riskflow.metrics import detection_metrics
from riskflow.models import Alert, NodeFeatures
from riskflow.risk import score_node


class ConsistencyTests(unittest.TestCase):
    def test_settlement_orders_before_spending_and_stable_ties(self):
        agents = [Agent("a", "relay", 0), Agent("b", "normal", 10), Agent("c", "normal", 0)]
        intents = [TransferIntent("a", "c", 10, 20, "risk_relay"),
                   TransferIntent("b", "a", 10, 10, "normal"),
                   TransferIntent("a", "b", 10, 20, "risk_relay")]
        transfers = execute_intents(agents, intents, 42)
        self.assertEqual([(t.from_address, t.to_address) for t in transfers], [("b", "a"), ("a", "c")])
        self.assertEqual([a.balance for a in agents], [0, 0, 10])
        self.assertEqual(transfers, sorted(transfers, key=lambda t: (t.timestamp, t.block_number, t.log_index)))

    def test_labels_only_successful_actions(self):
        agents = [Agent("r", "relay", 0), Agent("a", "adaptive", 3), Agent("p", "payment", 7)]
        transfers = execute_intents(agents, [
            TransferIntent("r", "p", 3, 1, "risk_relay"),  # no balance
            TransferIntent("a", "a", 3, 1, "risk_adaptive"),  # self transfer
            TransferIntent("p", "r", 2, 2, "legitimate_fanout"),
            TransferIntent("a", "p", 2, 3, "risk_adaptive"),
            TransferIntent("r", "p", 9, 4, "risk_relay"),  # clips to 2
        ], 1)
        labels = labels_from_transfers(transfers[:1], ["r", "a", "p"])
        self.assertEqual(risk_ground_truth(labels), set())
        labels = labels_from_transfers(transfers, ["r", "a", "p"])
        self.assertEqual(labels, {"r": "relay", "a": "adaptive", "p": "normal"})
        self.assertEqual(transfers[-1].amount, 0.000002)

    def test_balance_conservation_and_reproducibility(self):
        for count in (2, 6, 60):
            for intensity in (0, 0.55, 1):
                cfg = SimulationConfig(agents=count, steps=25, step_seconds=1, seed=7,
                                       adaptive_intensity=intensity)
                transfers, labels = simulate(cfg)
                self.assertEqual((transfers, labels), simulate(cfg))
                balances = {a.address: a.balance for a in make_agents(cfg)}
                total = sum(balances.values())
                for tx in transfers:
                    micro = int(Decimal(str(tx.amount)) * 1_000_000)
                    balances[tx.from_address] -= micro
                    balances[tx.to_address] += micro
                    self.assertGreaterEqual(balances[tx.from_address], 0)
                    self.assertEqual(sum(balances.values()), total)
                self.assertEqual(labels, labels_from_transfers(transfers, balances))

    def test_random_relay_and_adaptive_are_positive_without_injected_pattern(self):
        seen = set()
        for seed in range(10):
            transfers, labels = simulate(SimulationConfig(agents=60, steps=4, seed=seed))
            for tx in transfers:
                if tx.scenario_label in {"risk_relay", "risk_adaptive"}:
                    seen.add(tx.scenario_label)
                    self.assertIn(tx.from_address, risk_ground_truth(labels))
        self.assertEqual(seen, {"risk_relay", "risk_adaptive"})

    def test_payments_remain_hard_negatives(self):
        cfg = SimulationConfig(agents=120, steps=24, seed=7)
        transfers, labels = simulate(cfg)
        payments = {a.address for a in make_agents(cfg) if a.kind == "payment"}
        senders = {tx.from_address for tx in transfers if tx.scenario_label == "legitimate_fanout"}
        self.assertTrue(senders)
        self.assertTrue(senders <= payments)
        self.assertTrue(all(labels[a] == "normal" for a in payments))

    def test_config_validation(self):
        for kwargs in ({"agents": 1}, {"agents": True}, {"steps": 0}, {"steps": 1.5},
                       {"step_seconds": 0}, {"start_timestamp": -1}, {"seed": "42"},
                       {"adaptive_intensity": -0.1}, {"adaptive_intensity": 1.1},
                       {"adaptive_intensity": float("nan")}, {"adaptive_intensity": float("inf")},
                       {"adaptive_intensity": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                SimulationConfig(**kwargs)

    def test_universe_confusion_matrix_empty_and_outside(self):
        alerts = [Alert(a, 40, "medium", (), 0) for a in ("a", "outside")]
        result = detection_metrics(alerts, {"a", "missing"}, {"a", "b"})
        self.assertEqual([result[k] for k in ("tp", "fp", "fn", "tn")], [1, 0, 0, 1])
        self.assertEqual(result["universe_count"], 2)
        empty = detection_metrics(alerts, {"missing"}, set())
        self.assertEqual(sum(empty[k] for k in ("tp", "fp", "fn", "tn")), 0)
        self.assertEqual(empty["f1"], 0)

    def test_observed_burst_score_bounds_and_undirected_seed(self):
        node = NodeFeatures("a", in_count=4, out_count=4, first_seen=1, last_seen=3601,
                            unique_senders=set("bcdef"), unique_receivers=set("bcdef"),
                            fast_forward_ratio=1, relay_ratio=1, seed_hops=0)
        alert = score_node(node)
        self.assertEqual(alert.score, 100)
        codes = {r["code"] for r in alert.reasons}
        self.assertIn("OBSERVED_BURST", codes)
        self.assertNotIn("BURST_NEW", codes)
        self.assertFalse(any(r["code"] == "OBSERVED_BURST" for r in score_node(replace(node, last_seen=3602)).reasons))
        from riskflow.models import Transfer
        tx = Transfer("hash", 0, 0, 1, "b", "a", 1)
        self.assertEqual(build_graph([tx], ["a"]).nodes["b"].seed_hops, 1)



if __name__ == "__main__":
    unittest.main()
