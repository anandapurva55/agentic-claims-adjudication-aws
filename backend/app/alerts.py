"""Alert rules, evaluated after every run. Each alert is stored, shown in the UI, and sent to CloudWatch as a metric.

  cost_spike    a run costs more than 3 times the median of the previous 20 live runs (needs at least 10 to compare)
  daily_budget  the day's model spend passed the budget
  failure_rate  more than 20 percent of the last 20 runs failed

and one more, evaluated after every human review:
  override_spike  more than 25 percent of the last 20 accepted or overridden reviews were overrides
"""
from __future__ import annotations

import logging
import statistics

from app.config import settings
from app.services import stores

log = logging.getLogger("adjudication.alerts")

SPIKE_FACTOR = 3.0
OVERRIDE_WINDOW = 20  # with fewer reviews, one override swings the rate too far to mean anything, so the rule waits
OVERRIDE_LIMIT = 0.25  # the held-out error rate is about 1%, so more than 5 overrides in 20 is far outside normal disagreement


def evaluate(run: dict) -> list[dict]:
    fired: list[dict] = []
    runs = [r for r in stores.metrics() if r.get("mode") == run.get("mode")]
    prior = [r for r in runs if r.get("run_id") != run.get("run_id")][-20:]
    costs = [r["cost_usd"] for r in prior if r.get("ok") and r.get("cost_usd")]
    if len(costs) >= 10 and run.get("cost_usd", 0) > SPIKE_FACTOR * statistics.median(costs):
        fired.append({"rule": "cost_spike", "detail": f"Run cost ${run['cost_usd']:.3f} is over {SPIKE_FACTOR:.0f}x the recent median ${statistics.median(costs):.3f}."})
    today = sum(r.get("cost_usd", 0) for r in runs if r.get("day") == run.get("day"))
    if today > settings.daily_budget_usd:
        fired.append({"rule": "daily_budget", "detail": f"Today's model spend ${today:.2f} passed the ${settings.daily_budget_usd:.2f} budget."})
    recent = runs[-20:]
    if len(recent) >= 10 and sum(1 for r in recent if not r.get("ok")) / len(recent) > 0.2:
        fired.append({"rule": "failure_rate", "detail": "More than 20% of the last 20 runs failed."})
    for a in fired:
        stores.record_alert({"claim_id": run.get("claim_id"), **a})
    return fired


def evaluate_reviews(claim_id: str) -> list[dict]:
    """After a human review: alert when people overrule the AI unusually often. A rise points to a change in a model, a prompt, the rules or the
    claims coming in, or to a lesson in memory that shifted decisions. Escalations are left out, because they pass a claim on without disagreeing."""
    decided = [(cid, r["detail"]["action"]) for cid, r in stores.reviews().items() if r["detail"].get("action") in ("accept", "override")]
    window = decided[-OVERRIDE_WINDOW:]
    if len(window) < OVERRIDE_WINDOW:
        return []
    overridden = [cid for cid, action in window if action == "override"]
    if len(overridden) / len(window) <= OVERRIDE_LIMIT:
        return []
    alert = {"rule": "override_spike", "detail": f"{len(overridden)} of the last {len(window)} reviews overrode the AI, above the "
                                                 f"{OVERRIDE_LIMIT:.0%} limit. Overridden claims: {', '.join(overridden)}."}
    stores.record_alert({"claim_id": claim_id, **alert})
    return [alert]


def publish(run: dict) -> None:
    """Send the run's cost and latency to CloudWatch so the stack's alarms can watch them. Best effort."""
    if settings.mode != "live":
        return
    try:
        import boto3
        boto3.client("cloudwatch", region_name=settings.region).put_metric_data(Namespace="ClaimsAdjudication", MetricData=[
            {"MetricName": "RunCostUSD", "Value": float(run.get("cost_usd", 0)), "Unit": "None"},
            {"MetricName": "RunLatencyMs", "Value": float(run.get("latency_ms", 0)), "Unit": "Milliseconds"},
            {"MetricName": "RunFailed", "Value": 0.0 if run.get("ok") else 1.0, "Unit": "Count"}])
    except Exception:  # metrics are an aid and must never fail a run, but a silent failure is hard to find
        log.warning("publishing run metrics to CloudWatch failed", exc_info=True)
