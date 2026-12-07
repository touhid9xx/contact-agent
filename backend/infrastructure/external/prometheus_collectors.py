"""Custom Prometheus collectors (default registry, exposed at /metrics).

Collectors are module-level singletons: Python caches the module, so many
Container builds in one process (tests) register exactly once.
"""

from prometheus_client import Counter, Histogram

_EXTRACTIONS_TOTAL = Counter(
    "extractions_total", "Total extracted fields persisted, by method steps"
)
_EXTRACTION_CONFIDENCE_HISTOGRAM = Histogram(
    "extraction_confidence_histogram",
    "Distribution of extraction confidence scores",
    buckets=(0.5, 0.65, 0.7, 0.8, 0.85, 0.9, 0.95, 0.99, 1.0),
)
_NOTIFICATIONS_SENT_TOTAL = Counter(
    "notifications_sent_total",
    "Notifications by channel and terminal status",
    labelnames=("channel", "status"),
)
_ESCALATIONS_TOTAL = Counter("escalations_total", "Escalations triggered (14-day silence)")
_AGENT_DECISIONS_TOTAL = Counter(
    "agent_decisions_total", "Agent channel decisions by outcome", labelnames=("outcome",)
)
_VOICE_CALLS_TOTAL = Counter(
    "voice_calls_total", "Voice calls placed by AMD result", labelnames=("amd_result",)
)


class PrometheusMetrics:
    def record_extraction(self, confidence: float) -> None:
        _EXTRACTIONS_TOTAL.inc()
        _EXTRACTION_CONFIDENCE_HISTOGRAM.observe(confidence)

    def record_notification(self, channel: str, status: str) -> None:
        _NOTIFICATIONS_SENT_TOTAL.labels(channel=channel, status=status).inc()

    def record_escalation(self) -> None:
        _ESCALATIONS_TOTAL.inc()

    def record_agent_decision(self, outcome: str) -> None:
        _AGENT_DECISIONS_TOTAL.labels(outcome=outcome).inc()

    def record_voice_call(self, amd_result: str) -> None:
        _VOICE_CALLS_TOTAL.labels(amd_result=amd_result).inc()
