"""Pemanggil Claude (Anthropic API) untuk cloud: model, alat web, dan fallback sesuai kemampuan model.

Bawaan Claude Haiku 5.5 (murah). Bisa diganti lewat env/variabel GitHub MARCO_MODEL, mis. claude-sonnet-5-5.
"""
import os

MODEL = os.environ.get("MARCO_MODEL") or "claude-haiku-5-5"


def haiku():
    return MODEL.startswith("claude-haiku")


def alat_web(maks_cari=8, maks_buka=10):
    """Web search + web fetch (server Anthropic). Haiku memakai varian dasar; model besar varian dinamis."""
    if haiku():
        return [{"type": "web_search_20250305", "name": "web_search", "max_uses": maks_cari},
                {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": maks_buka}]
    return [{"type": "web_search_20260209", "name": "web_search", "max_uses": maks_cari},
            {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": maks_buka}]


def buat(client, **kw):
    """messages.create. Untuk model yang mendukung, aktifkan fallback server-side bila permintaan ditolak
    (Haiku tidak punya fallback server-side; penolakan cukup dilewati di putaran itu)."""
    kw["model"] = MODEL
    if haiku():
        return client.messages.create(**kw)
    return client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
