from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import random
import math

from .models import Transfer


AGENT_TYPES = ("normal", "payment", "disperse", "consolidate", "relay", "adaptive")


def address_for(seed: int, index: int) -> str:
    digest = sha256(f"riskflow:{seed}:{index}".encode()).hexdigest()
    return "0x" + digest[-40:]


@dataclass
class Agent:
    address: str
    kind: str
    balance: int  # Integer micro-units; never use floating-point ledger arithmetic.


@dataclass(frozen=True)
class SimulationConfig:
    agents: int = 300
    steps: int = 24
    seed: int = 20261021
    start_timestamp: int = 1_770_000_000
    step_seconds: int = 300
    adaptive_intensity: float = 0.55

    def __post_init__(self) -> None:
        for name, minimum in (("agents", 2), ("steps", 1), ("step_seconds", 1), ("start_timestamp", 0)):
            value = getattr(self, name)
            if type(value) is not int or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        if type(self.seed) is not int:
            raise ValueError("seed must be an integer")
        if (isinstance(self.adaptive_intensity, bool)
                or not isinstance(self.adaptive_intensity, (int, float))
                or not math.isfinite(self.adaptive_intensity)
                or not 0 <= self.adaptive_intensity <= 1):
            raise ValueError("adaptive_intensity must be finite and within [0, 1]")


@dataclass(frozen=True)
class TransferIntent:
    source: str
    target: str
    amount_micro: int
    timestamp: int
    label: str


def execute_intents(agents: list[Agent], intents: list[TransferIntent], seed: int) -> list[Transfer]:
    """Settle by (timestamp, insertion sequence), clipping against the current ledger."""
    ledger = {agent.address: agent for agent in agents}
    transfers = []
    for sequence, intent in sorted(enumerate(intents), key=lambda pair: (pair[1].timestamp, pair[0])):
        source, target = ledger[intent.source], ledger[intent.target]
        amount = min(intent.amount_micro, source.balance)
        if amount <= 0 or source.address == target.address:
            continue
        source.balance -= amount
        target.balance += amount
        digest = sha256(f"{seed}:{sequence}:{source.address}:{target.address}".encode()).hexdigest()
        transfers.append(Transfer(
            tx_hash="0x" + digest, log_index=sequence % 8, block_number=sequence // 8,
            timestamp=intent.timestamp, from_address=source.address, to_address=target.address,
            amount=amount / 1_000_000, source="abm", scenario_label=intent.label,
        ))
    return transfers


def labels_from_transfers(transfers: list[Transfer], addresses=()) -> dict[str, str]:
    """Only successful scenario actions label their designated role, never all peers.

    Latest successful risk action wins if a wallet has multiple roles.
    Legitimate fan-out and incidental counterparties do not create positive labels.
    """
    labels = {address: "normal" for address in addresses}
    for tx in sorted(transfers, key=lambda tx: (tx.timestamp, tx.block_number, tx.log_index, tx.tx_hash)):
        labels.setdefault(tx.from_address, "normal")
        labels.setdefault(tx.to_address, "normal")
        if tx.scenario_label == "risk_fanout":
            labels[tx.from_address] = "disperse"
        elif tx.scenario_label == "risk_fanin":
            labels[tx.to_address] = "consolidate"
        elif tx.scenario_label in {"risk_relay", "risk_adaptive"}:
            labels[tx.from_address] = tx.scenario_label.removeprefix("risk_")
        elif tx.scenario_label in {"risk_fast_relay", "risk_fast_adaptive"}:
            labels[tx.from_address] = tx.scenario_label.removeprefix("risk_fast_")
            labels[tx.to_address] = "consolidate"
    return labels


def make_agents(config: SimulationConfig) -> list[Agent]:
    rng = random.Random(config.seed)
    weights = [0.68, 0.12, 0.06, 0.05, 0.05, 0.04]
    kinds = rng.choices(AGENT_TYPES, weights=weights, k=config.agents)
    # Guarantee all scenario types exist in small runs.
    for index, kind in enumerate(AGENT_TYPES):
        if index < len(kinds):
            kinds[index] = kind
    return [
        Agent(address_for(config.seed, index), kind, round(rng.uniform(4_000, 20_000) * 1_000_000))
        for index, kind in enumerate(kinds)
    ]


def simulate(config: SimulationConfig | None = None) -> tuple[list[Transfer], dict[str, str]]:
    cfg = config or SimulationConfig()
    rng = random.Random(cfg.seed)
    agents = make_agents(cfg)
    by_kind: dict[str, list[Agent]] = {kind: [] for kind in AGENT_TYPES}
    for agent in agents:
        by_kind[agent.kind].append(agent)

    intents: list[TransferIntent] = []

    def emit(source: Agent, target: Agent, amount: float, timestamp: int, label: str) -> None:
        intents.append(TransferIntent(source.address, target.address, round(amount * 1_000_000), timestamp, label))

    for step in range(cfg.steps):
        ts = cfg.start_timestamp + step * cfg.step_seconds
        active = rng.sample(agents, k=max(2, int(len(agents) * 0.08)))
        for agent in active:
            if agent.kind == "normal" and rng.random() < 0.35:
                emit(agent, rng.choice(agents), rng.uniform(20, 450), ts + rng.randrange(cfg.step_seconds), "normal")
            elif agent.kind == "payment" and step % 6 == 0:
                for target in rng.sample(agents, k=min(6, len(agents))):
                    emit(agent, target, rng.uniform(15, 120), ts + rng.randrange(90), "legitimate_fanout")
            elif agent.kind == "disperse" and step % 8 == 1:
                for target in rng.sample(agents, k=min(9, len(agents))):
                    emit(agent, target, rng.uniform(90, 260), ts + rng.randrange(120), "risk_fanout")
            elif agent.kind == "consolidate" and step % 8 == 3:
                for source in rng.sample(agents, k=min(9, len(agents))):
                    emit(source, agent, rng.uniform(70, 220), ts + rng.randrange(120), "risk_fanin")
            elif agent.kind in {"relay", "adaptive"} and rng.random() < 0.70:
                target = rng.choice(agents)
                base = rng.uniform(120, 550)
                if agent.kind == "adaptive":
                    base *= max(0.15, 1.0 - cfg.adaptive_intensity)
                    delay = int(cfg.step_seconds * cfg.adaptive_intensity)
                else:
                    delay = rng.randrange(60)
                emit(agent, target, base, ts + delay, f"risk_{agent.kind}")

        # Explicit fan-out -> fast relay -> fan-in patterns create controlled
        # positive examples while legitimate payment fan-out remains a hard negative.
        if step in {4, 12, 20}:
            fallback = [agent for agent in agents if agent.kind != "payment"]
            origins = (by_kind["disperse"] or fallback)[:2]
            relays = (by_kind["relay"] + by_kind["adaptive"] or fallback)[:6]
            sink = (by_kind["consolidate"] or fallback)[step % len(by_kind["consolidate"] or fallback)]
            for origin in origins:
                for relay in relays:
                    amount = rng.uniform(150, 310)
                    emit(origin, relay, amount, ts + rng.randrange(20), "risk_fanout")
                    emit(relay, sink, amount * 0.985, ts + 45 + rng.randrange(20), f"risk_fast_{'adaptive' if relay.kind == 'adaptive' else 'relay'}")

    transfers = execute_intents(agents, intents, cfg.seed)
    return transfers, labels_from_transfers(transfers, (agent.address for agent in agents))


def risk_ground_truth(labels: dict[str, str]) -> set[str]:
    return {address for address, kind in labels.items() if kind in {"disperse", "consolidate", "relay", "adaptive"}}

