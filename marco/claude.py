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


def muat_kunci():
    """ANTHROPIC_API_KEY dari env (cloud: secret GitHub) atau rahasia/anthropic.txt (laptop). True kalau ada."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return True
    from .dasar import D_RAHASIA
    f = D_RAHASIA / "anthropic.txt"
    k = f.read_text(encoding="utf-8").strip() if f.exists() else ""
    if k:
        os.environ["ANTHROPIC_API_KEY"] = k
    return bool(k)


def minta_json(system, isi, tools=None, effort="medium", max_tokens=16000, lanjut_maks=6):
    """Satu permintaan (dengan alat server bila ada, menangani pause_turn). Mengembalikan (dict|None, pesan)
    supaya pemanggil bisa meminta perbaikan dengan riwayat yang sama."""
    import json
    import re
    import anthropic

    client = anthropic.Anthropic()
    pesan = isi if isinstance(isi, list) else [{"role": "user", "content": isi}]
    resp = None
    for _ in range(lanjut_maks):
        kw = dict(max_tokens=max_tokens, output_config={"effort": effort}, system=system, messages=pesan)
        if tools:
            kw["tools"] = tools
        resp = buat(client, **kw)
        if resp.stop_reason == "pause_turn":
            pesan = pesan + [{"role": "assistant", "content": resp.content}]
            continue
        break
    if resp is None or resp.stop_reason == "refusal":
        return None, pesan
    pesan = pesan + [{"role": "assistant", "content": resp.content}]
    teks = re.sub(r"```(?:json)?", "", "\n".join(b.text for b in resp.content if getattr(b, "type", "") == "text"))
    m = re.search(r"\{[\s\S]*\}", teks)
    try:
        return (json.loads(m.group(0), strict=False) if m else None), pesan
    except ValueError:
        return None, pesan
