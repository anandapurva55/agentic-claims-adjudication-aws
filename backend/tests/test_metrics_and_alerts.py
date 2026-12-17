"""Cost, latency and alerting: per call records roll up correctly, and the alert rules fire when they should."""
import time

from app import alerts, pricing
from app.api.main import app
from app.services import stores
from fastapi.testclient import TestClient

client = TestClient(app)
HAIKU = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
NOVA = "global.amazon.nova-2-lite-v1:0"


def _call(agent, model, i, o, ms, cost, run="r1", claim="CLM-1", error="", cache_read=0):
    stores.record_call({"call_id": f"{run}-{agent}-{ms}", "run_id": run, "claim_id": claim, "agent": agent, "model": model, "input_tokens": i,
                        "output_tokens": o, "cache_read": cache_read, "cache_write": 0, "latency_ms": ms, "cost_usd": cost, "error": error})


def _run(cost, ok=True, claim="CLM-1", run="r1", ms=5000):
    row = {"run_id": run, "claim_id": claim, "mode": "live", "latency_ms": ms, "cost_usd": cost, "ok": ok, "decision": "approve",
           "day": time.strftime("%Y-%m-%d"), "input_tokens": 1000, "output_tokens": 100}
    stores.record_metric(row)
    return row


def test_call_cost_uses_per_model_prices_and_cache_discount():
    assert round(pricing.call_cost(HAIKU, 1_000_000, 0), 4) == 1.0
    assert round(pricing.call_cost(HAIKU, 0, 1_000_000), 4) == 5.0
    assert pricing.call_cost(HAIKU, 0, 0, cache_read=1_000_000) == 0.10, "cache reads cost a tenth of input"
    assert pricing.call_cost("unknown-model", 1000, 1000) == 0.0


def test_dashboard_attributes_cost_and_latency_to_agents():
    _call("policy", HAIKU, 12000, 900, 4200, 0.0166)
    _call("policy", HAIKU, 8000, 300, 1800, 0.0095, run="r2")
    _call("intake", NOVA, 2000, 40, 450, 0.0008)
    _run(0.027)
    m = client.get("/api/metrics").json()
    by = {a["name"]: a for a in m["by_agent"]}
    assert by["policy"]["calls"] == 2 and by["policy"]["input_tokens"] == 20000
    assert m["by_agent"][0]["name"] == "policy", "the costliest agent is listed first"
    assert round(sum(a["share"] for a in m["by_agent"]), 2) == 1.0
    assert m["slowest_calls"][0]["latency_ms"] == 4200
    assert m["cost"]["total_usd"] > 0 and m["by_day"][0]["cost_usd"] == 0.027


def test_cost_spike_alert_needs_history_then_fires():
    for i in range(10):
        _run(0.03, run=f"h{i}")
    assert alerts.evaluate(_run(0.05, run="normal")) == [], "under 3x the median is fine"
    fired = alerts.evaluate(_run(0.20, run="spike"))
    assert [a["rule"] for a in fired] == ["cost_spike"]
    assert client.get("/api/metrics").json()["alerts"][0]["rule"] == "cost_spike"


def test_no_spike_alert_without_enough_history():
    for i in range(3):
        _run(0.03, run=f"h{i}")
    assert alerts.evaluate(_run(0.9, run="big")) == []


def test_daily_budget_alert(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "daily_budget_usd", 0.10)
    _run(0.08, run="a")
    fired = alerts.evaluate(_run(0.08, run="b"))
    assert "daily_budget" in [a["rule"] for a in fired]


def test_failure_rate_alert():
    for i in range(12):
        _run(0.03, ok=i % 2 == 0, run=f"f{i}")
    fired = alerts.evaluate(_run(0.03, ok=False, run="last"))
    assert "failure_rate" in [a["rule"] for a in fired]


def test_publishing_metrics_is_skipped_offline_sent_live_and_a_failure_is_logged_not_raised(monkeypatch, caplog):
    import boto3
    from app.config import settings
    sent = []

    class Cw:
        def put_metric_data(self, **kw):
            sent.append(kw)
    monkeypatch.setattr(boto3, "client", lambda *a, **k: Cw())
    run = {"cost_usd": 0.04, "latency_ms": 9000, "ok": True}
    monkeypatch.setattr(settings, "mode", "replay")
    alerts.publish(run)
    assert sent == []  # nothing is sent from a replay run
    monkeypatch.setattr(settings, "mode", "live")
    alerts.publish(run)
    assert {m["MetricName"] for m in sent[0]["MetricData"]} == {"RunCostUSD", "RunLatencyMs", "RunFailed"} and sent[0]["Namespace"] == "ClaimsAdjudication"

    def broken(*a, **k):
        raise RuntimeError("throttled")
    monkeypatch.setattr(boto3, "client", broken)
    alerts.publish(run)  # must not raise
    assert "publishing run metrics to CloudWatch failed" in caplog.text


def _reviews(actions: list[str]) -> None:
    """Human reviews written straight to the audit log, one claim each, oldest first."""
    for i, action in enumerate(actions):
        stores.audit(f"CLM-R{i:03d}", "adjuster:tester", "human_review", {"action": action})


def test_before_twenty_reviews_two_overrides_stay_quiet():
    _reviews(["accept"] * 10 + ["override"] * 2)
    assert alerts.evaluate_reviews("CLM-R011") == [], "with fewer than 20 reviews a rate means little, and 2 overrides is below the warning"


def test_before_twenty_reviews_three_overrides_warn_without_the_spike_alert():
    _reviews(["override", "accept", "accept", "override", "accept", "override"])
    fired = alerts.evaluate_reviews("CLM-R005")
    assert [a["rule"] for a in fired] == ["override_warning"], "3 of 6 is a warning, never the spike alert, which needs 20 reviews"
    assert "3 of the first 6" in fired[0]["detail"] and all(c in fired[0]["detail"] for c in ("CLM-R000", "CLM-R003", "CLM-R005"))


def test_from_twenty_reviews_the_spike_rule_replaces_the_warning():
    _reviews(["override"] * 3 + ["accept"] * 17)
    assert alerts.evaluate_reviews("CLM-R019") == [], "3 of 20 is under the spike limit, and the warning no longer applies"


def test_override_alert_fires_above_a_quarter_of_the_last_twenty_and_names_the_claims():
    _reviews(["accept"] * 15 + ["override"] * 5)
    assert alerts.evaluate_reviews("CLM-R019") == [], "5 of 20 is exactly the limit, not above it"
    stores.audit("CLM-R020", "adjuster:tester", "human_review", {"action": "override"})
    fired = alerts.evaluate_reviews("CLM-R020")
    assert [a["rule"] for a in fired] == ["override_spike"]
    assert "6 of the last 20" in fired[0]["detail"] and "CLM-R020" in fired[0]["detail"] and "CLM-R014" not in fired[0]["detail"]
    assert client.get("/api/metrics").json()["alerts"][0]["rule"] == "override_spike"


def test_override_alert_looks_only_at_the_latest_twenty_and_ignores_escalations():
    _reviews(["override"] * 10 + ["accept"] * 20 + ["escalate"] * 10)
    assert alerts.evaluate_reviews("CLM-R039") == [], "old overrides fall out of the window, and escalations are not disagreements"
