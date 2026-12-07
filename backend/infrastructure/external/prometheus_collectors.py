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


class PrometheusMetrics:
    def record_extraction(self, confidence: float) -> None:
        _EXTRACTIONS_TOTAL.inc()
        _EXTRACTION_CONFIDENCE_HISTOGRAM.observe(confidence)

    def record_notification(self, channel: str, status: str) -> None:
        _NOTIFICATIONS_SENT_TOTAL.labels(channel=channel, status=status).inc()

    def record_escalation(self) -> None:
        _ESCALATIONS_TOTAL.inc()
