"""Resolv, the new product. New code lives here; the legacy folders are only imported, never edited.

Run it:  uv run --env-file .env uvicorn resolv.app:app --port 8000
It serves the new brand-owner pages and wraps the legacy app, so the chat widget, the API and the
older console pages keep working on the same address.
"""
