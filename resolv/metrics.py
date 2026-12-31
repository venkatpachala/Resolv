"""Phase 1 watch metric (build plan section 9): every sign-in event, by kind and outcome.

Served on the existing ``/metrics`` page (token-protected in production) as
``auth_events_total{event="signup|login|lockout|reset|logout|google|password_change|shopify_connect|stripe_connect|bot_check", outcome="..."}``.
Labels are fixed words, never an email, address or brand, so the series stay few.
"""
from __future__ import annotations

from prometheus_client import Counter

EVENTS = {"signup", "login", "lockout", "reset", "logout", "google", "password_change",
          "shopify_connect", "stripe_connect", "bot_check"}

AUTH_EVENTS = Counter("auth_events", "Brand-owner sign-in events", ["event", "outcome"])


def count(event: str, outcome: str) -> None:
    AUTH_EVENTS.labels(event=event if event in EVENTS else "other", outcome=(outcome or "unknown")[:32]).inc()
