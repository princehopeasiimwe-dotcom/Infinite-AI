"""Fetchers for outside job feeds. Each returns plain dicts in one shared shape:
{source, external_id, title, company, location, description, url, posted_at, closing_at}.

A failing feed must never break the app: callers get an empty list and a message instead of an exception.
"""
import hashlib
import logging

import httpx
from django.conf import settings
from django.utils.dateparse import parse_datetime

logger = logging.getLogger(__name__)
MAX_DESCRIPTION = 12000


def _dt(value):
    if not value:
        return None
    try:
        return parse_datetime(str(value).strip())
    except (ValueError, TypeError):
        return None


def _names(items):
    """ReliefWeb returns related items as [{"name": "Uganda"}, ...]."""
    return [i.get("name", "") for i in (items or []) if isinstance(i, dict) and i.get("name")]


def normalise_reliefweb(item):
    f = item.get("fields") or {}
    date = f.get("date") or {}
    url = f.get("url") or item.get("href") or ""
    if not (item.get("id") and f.get("title") and url):
        return None
    return {
        "source": "reliefweb", "external_id": str(item["id"]), "title": str(f["title"])[:255],
        "company": ", ".join(_names(f.get("source")))[:255],
        "location": ", ".join(_names(f.get("city")) + _names(f.get("country")))[:255],
        "description": str(f.get("body") or "")[:MAX_DESCRIPTION], "url": url[:1000],
        "posted_at": _dt(date.get("created")), "closing_at": _dt(date.get("closing")),
    }


def fetch_reliefweb(limit=100):
    """Latest jobs for settings.JOB_COUNTRY from the ReliefWeb v2 API. Needs an approved appname."""
    if not settings.RELIEFWEB_APPNAME:
        return [], "RELIEFWEB_APPNAME is not set"
    body = {
        "filter": {"field": "country", "value": settings.JOB_COUNTRY},
        "fields": {"include": ["title", "body", "url", "date.created", "date.closing",
                               "source.name", "city.name", "country.name"]},
        "sort": ["date.created:desc"], "limit": limit,
    }
    try:
        r = httpx.post("https://api.reliefweb.int/v2/jobs", params={"appname": settings.RELIEFWEB_APPNAME},
                       json=body, timeout=settings.JOB_FETCH_TIMEOUT)
        r.raise_for_status()
        jobs = [j for j in (normalise_reliefweb(i) for i in r.json().get("data", [])) if j]
        return jobs, ""
    except Exception as exc:
        logger.exception("ReliefWeb fetch failed")
        return [], f"ReliefWeb request failed: {type(exc).__name__}"


def normalise_jooble(job):
    link = job.get("link") or ""
    title = job.get("title") or ""
    if not (link and title):
        return None
    ident = str(job.get("id") or "") or hashlib.sha1(link.encode()).hexdigest()
    return {
        "source": "jooble", "external_id": ident[:120], "title": str(title)[:255],
        "company": str(job.get("company") or "")[:255], "location": str(job.get("location") or "")[:255],
        "description": str(job.get("snippet") or "")[:MAX_DESCRIPTION], "url": link[:1000],
        "posted_at": _dt(job.get("updated")), "closing_at": None,
    }


def fetch_jooble(keywords=None, max_queries=None):
    """One search per keyword (capped), restricted to settings.JOB_COUNTRY. Needs a free Jooble key."""
    if not settings.JOOBLE_API_KEY:
        return [], "JOOBLE_API_KEY is not set"
    keywords = list(keywords if keywords is not None else settings.JOOBLE_KEYWORDS)
    keywords = keywords[: (max_queries if max_queries is not None else settings.JOOBLE_MAX_QUERIES)]
    found, errors = {}, []
    for kw in keywords:
        try:
            r = httpx.post(f"https://jooble.org/api/{settings.JOOBLE_API_KEY}",
                           json={"keywords": kw, "location": settings.JOB_COUNTRY},
                           timeout=settings.JOB_FETCH_TIMEOUT)
            r.raise_for_status()
            for item in r.json().get("jobs", []):
                job = normalise_jooble(item)
                if job:
                    found[(job["source"], job["external_id"])] = job
        except Exception as exc:
            # Log the type only: the request URL contains the API key and must not reach the logs.
            logger.warning("Jooble search %r failed: %s", kw, type(exc).__name__)
            errors.append(type(exc).__name__)
    return list(found.values()), (f"{len(errors)} of {len(keywords)} searches failed" if errors else "")