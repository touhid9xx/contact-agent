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


class PrometheusMetrics:
    def record_extraction(self, confidence: float) -> None:
        _EXTRACTIONS_TOTAL.inc()
        _EXTRACTION_CONFIDENCE_HISTOGRAM.observe(confidence)
