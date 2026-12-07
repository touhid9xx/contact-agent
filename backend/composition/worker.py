"""Celery worker entry: `celery -A backend.composition.worker.celery_app worker --beat`."""

from backend.core.config import Settings
from backend.infrastructure.external.celery_queue import make_celery_app

settings = Settings()
celery_app = make_celery_app(settings)
