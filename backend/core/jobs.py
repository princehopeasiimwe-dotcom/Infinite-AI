"""Refreshing the stored job list from the outside feeds."""
import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .job_sources import fetch_jooble, fetch_reliefweb
from .models import Job

logger = logging.getLogger(__name__)
SOURCES = {"reliefweb": fetch_reliefweb, "jooble": fetch_jooble}


def refresh_jobs(source="all"):
    """Fetch, upsert, then retire expired and stale jobs. Returns a small summary for logs and the scheduler."""
    names = list(SOURCES) if source == "all" else [source]
    summary = {}
    for name in names:
        jobs, error = SOURCES[name]()
        created = 0
        for j in jobs:
            _, was_created = Job.objects.update_or_create(
                source=j["source"], external_id=j["external_id"], defaults={**j, "is_active": True})
            created += was_created
        summary[name] = {"fetched": len(jobs), "new": created, "error": error}
    now = timezone.now()
    closed = Job.objects.filter(is_active=True, closing_at__lt=now).update(is_active=False)
    stale = Job.objects.filter(is_active=True, fetched_at__lt=now - timedelta(days=settings.JOB_KEEP_DAYS)) \
                       .update(is_active=False)
    Job.objects.filter(is_active=False, fetched_at__lt=now - timedelta(days=settings.JOB_KEEP_DAYS * 2)).delete()
    summary["retired"] = closed + stale
    logger.info("Job refresh: %s", summary)
    return summary