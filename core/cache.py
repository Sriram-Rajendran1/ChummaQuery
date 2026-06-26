# ============================================================
# ChummaQuery — core/cache.py
# Smart Query Cache with TTL + Realtime Detection
# ============================================================

import hashlib
import json
import time
import re
from typing import Optional

# ── Realtime keywords → skip cache ───────────────────────────
REALTIME_KEYWORDS = [
    "today", "now", "current", "live", "latest", "recent",
    "this hour", "this minute", "right now", "at the moment",
    "currently", "ongoing", "active", "running", "open",
    "this week", "this month", "this year", "yesterday",
    "just now", "real time", "realtime", "last hour",
    "last 24", "last 7 days", "last 30 days"
]

# ── TTL settings (seconds) ────────────────────────────────────
TTL_REALTIME  = 0       # no cache
TTL_SHORT     = 300     # 5 minutes  (slow changing)
TTL_MEDIUM    = 3600    # 1 hour     (historical)
TTL_LONG      = 86400   # 24 hours   (static/schema)

# ── Historical keywords → longer cache ───────────────────────
HISTORICAL_KEYWORDS = [
    "last month", "last year", "last quarter",
    "all time", "total", "overall", "ever",
    "since", "between", "from", "history"
]

# ── Static keywords → longest cache ──────────────────────────
STATIC_KEYWORDS = [
    "schema", "table", "column", "structure",
    "list all", "show all tables", "describe"
]

# ── In-memory cache store ─────────────────────────────────────
_cache = {}


def _get_cache_key(question: str, connection_string: str) -> str:
    """Generate unique cache key from question + DB."""
    # Only use DB host+name, not password!
    db_id = hashlib.md5(connection_string.encode()).hexdigest()[:8]
    q_id = hashlib.md5(question.lower().strip().encode()).hexdigest()[:16]
    return f"{db_id}:{q_id}"


def detect_query_type(question: str) -> tuple[str, int]:
    """
    Detect query type and return (type, ttl_seconds).
    
    Types:
    - realtime: skip cache
    - short: 5 min cache
    - medium: 1 hour cache  
    - long: 24 hour cache
    """
    q_lower = question.lower()

    # Check static first (schema queries)
    for kw in STATIC_KEYWORDS:
        if kw in q_lower:
            return "static", TTL_LONG

    # Check realtime keywords
    for kw in REALTIME_KEYWORDS:
        if kw in q_lower:
            return "realtime", TTL_REALTIME

    # Check historical keywords
    for kw in HISTORICAL_KEYWORDS:
        if kw in q_lower:
            return "historical", TTL_MEDIUM

    # Default → short cache (5 mins)
    return "short", TTL_SHORT


def get_from_cache(question: str, connection_string: str) -> Optional[dict]:
    """
    Check cache for a query.
    Returns cached result if valid, None if miss/expired.
    """
    key = _get_cache_key(question, connection_string)

    if key not in _cache:
        return None

    entry = _cache[key]
    now = time.time()

    # Check if expired
    if now > entry["expires_at"]:
        del _cache[key]
        return None

    # Return with cache metadata
    age_seconds = int(now - entry["cached_at"])
    expires_in = int(entry["expires_at"] - now)

    return {
        **entry["data"],
        "from_cache": True,
        "cache_age_seconds": age_seconds,
        "cache_expires_in": expires_in,
        "query_type": entry["query_type"]
    }


def save_to_cache(question: str, connection_string: str, result: dict, ttl: int):
    """Save query result to cache with TTL."""
    if ttl == 0:
        return  # Don't cache realtime queries

    key = _get_cache_key(question, connection_string)
    now = time.time()

    _cache[key] = {
        "data": result,
        "cached_at": now,
        "expires_at": now + ttl,
        "question": question,
        "query_type": detect_query_type(question)[0]
    }


def invalidate_cache(connection_string: str = None):
    """
    Clear cache.
    If connection_string given → clear only that DB's cache.
    Otherwise clear everything.
    """
    global _cache
    if connection_string:
        db_id = hashlib.md5(connection_string.encode()).hexdigest()[:8]
        _cache = {k: v for k, v in _cache.items() if not k.startswith(db_id)}
    else:
        _cache = {}


def get_cache_stats() -> dict:
    """Return cache statistics."""
    now = time.time()
    total = len(_cache)
    expired = sum(1 for e in _cache.values() if now > e["expires_at"])
    active = total - expired

    return {
        "total_entries": total,
        "active_entries": active,
        "expired_entries": expired,
        "cached_questions": [
            {
                "question": e["question"][:60],
                "type": e["query_type"],
                "expires_in": max(0, int(e["expires_at"] - now))
            }
            for e in _cache.values() if now <= e["expires_at"]
        ]
    }


# ── Runtime configurable settings ────────────────────────────
_settings = {
    "cache_enabled": True,
    "ttl_short": TTL_SHORT,
    "ttl_historical": TTL_MEDIUM,
    "ttl_static": TTL_LONG,
    "realtime_keywords": REALTIME_KEYWORDS.copy()
}


def update_settings(
    cache_enabled: bool = None,
    ttl_short: int = None,
    ttl_historical: int = None,
    ttl_static: int = None,
    realtime_keywords: list = None
):
    """Update cache settings at runtime."""
    global _settings
    if cache_enabled is not None:
        _settings["cache_enabled"] = cache_enabled
    if ttl_short is not None:
        _settings["ttl_short"] = ttl_short
    if ttl_historical is not None:
        _settings["ttl_historical"] = ttl_historical
    if ttl_static is not None:
        _settings["ttl_static"] = ttl_static
    if realtime_keywords is not None:
        _settings["realtime_keywords"] = realtime_keywords


def get_settings() -> dict:
    return _settings.copy()


def is_cache_enabled() -> bool:
    return _settings["cache_enabled"]


def detect_query_type_dynamic(question: str) -> tuple[str, int]:
    """
    Detect query type using current runtime settings.
    """
    q_lower = question.lower()

    # Check static
    for kw in STATIC_KEYWORDS:
        if kw in q_lower:
            return "static", _settings["ttl_static"]

    # Check realtime (use dynamic keywords!)
    for kw in _settings["realtime_keywords"]:
        if kw.lower() in q_lower:
            return "realtime", 0

    # Check historical
    for kw in HISTORICAL_KEYWORDS:
        if kw in q_lower:
            return "historical", _settings["ttl_historical"]

    return "short", _settings["ttl_short"]