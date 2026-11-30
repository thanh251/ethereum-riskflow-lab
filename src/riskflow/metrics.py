from __future__ import annotations

from statistics import median

from .models import Alert, Transfer


def behavior_detection(predicted: set[str], labels: dict[str, str], universe: set[str]) -> dict:
    """Binary detection recall by final scenario role, not multiclass accuracy."""
    predicted = predicted & universe
    result = {}
    for role in ("disperse", "consolidate", "relay", "adaptive", "normal"):
        wallets = {address for address in universe if labels.get(address) == role}
        flagged = len(wallets & predicted)
        if role == "normal":
            result[role] = {"total": len(wallets), "false_positives": flagged,
                            "false_positive_rate": round(flagged / len(wallets), 4) if wallets else None}
        else:
            result[role] = {"total": len(wallets), "detected": flagged, "missed": len(wallets) - flagged,
                            "recall": round(flagged / len(wallets), 4) if wallets else None}
    return result


def detection_metrics(alerts: list[Alert], truth: set[str], universe: set[str], threshold: int = 40) -> dict:
    predicted = {alert.address for alert in alerts if alert.score >= threshold}
    return {"threshold": threshold, **classification_metrics(predicted, truth, universe)}


def classification_metrics(predicted: set[str], truth: set[str], universe: set[str]) -> dict:
    truth = truth & universe
    predicted = predicted & universe
    tp = len(predicted & truth)
    fp = len(predicted - truth)
    fn = len(truth - predicted)
    tn = len(universe - truth - predicted)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return {
        "universe_count": len(universe),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
    }


def dataset_metrics(transfers: list[Transfer], node_count: int, edge_count: int) -> dict:
    amounts = [item.amount for item in transfers]
    timestamps = [item.timestamp for item in transfers]
    return {
        "transfer_count": len(transfers),
        "node_count": node_count,
        "edge_count": edge_count,
        "total_amount": round(sum(amounts), 6),
        "median_amount": round(median(amounts), 6) if amounts else 0,
        "first_timestamp": min(timestamps) if timestamps else None,
        "last_timestamp": max(timestamps) if timestamps else None,
    }

