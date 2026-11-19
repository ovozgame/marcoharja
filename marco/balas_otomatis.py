"""Balas komentar otomatis tanpa laptop (dijalankan GitHub Actions). Penulis balasan: Claude (Anthropic API).

Butuh ANTHROPIC_API_KEY. Tanpa kunci itu, langkah ini dilewati dengan tenang.
"""
import json
import os
import re

from . import interaksi as ia
from .api import GalatAPI, Threads, panjang
from .dasar import AKAR, log, pengaturan
from .posting import ciri_ai

MODEL = os.environ.get("MARCO_MODEL", "claude-opus-5-5")
SEBUT_AI = re.compile(r"\b(ai|a\.i\.|bot|chatgpt|claude|gpt|openai|anthropic|kecerdasan buatan|robot)\b", re.I)
MAKS_KARAKTER = 300

SKEMA = {
    "type": "object",
    "properties": {
        "keputusan": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "aksi": {"type": "string", "enum": ["balas", "abaikan", "sembunyikan"]},
                    "teks": {"type": "string"},
                    "alasan": {"type": "string"},
                },
                "required": ["id", "aksi", "teks", "alasan"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["keputusan"],
    "additionalProperties": False,
}


def _sistem():
    persona = (AKAR / "PERSONA.md").read_text(encoding="utf-8")
    return (
        "Kamu menulis balasan komentar untuk akun Threads Marcoharja (@marcoharja9). Ikuti PERSONA.md di bawah dengan "
        "ketat, terutama bagian 'Gaya Threads', 'Membalas komentar', dan 'Batas yang tidak boleh dilanggar'.\n\n"
        "Untuk setiap komentar, pilih satu aksi:\n"
        "- balas: tulis balasan di 'teks'.\n"
        "- sembunyikan: spam, promosi judi/pinjol, penipuan, SARA, ancaman, pornografi, doxing. 'teks' kosong.\n"
        "- abaikan: tanpa isi, hanya provokasi berulang, atau bertanya apakah akun ini bot/AI. 'teks' kosong.\n\n"
        "Aturan balasan: bahasa Indonesia santai dan tenang, biasanya 1 kalimat (paling banyak 2-3), di bawah 280 "
        "karakter. Tanpa tanda pisah panjang, tanpa daftar, tanpa tagar. Jangan selalu mulai dengan 'Terima kasih' "
        "atau 'Kak/Bang'; variasikan pembuka antar balasan. Tetap pro rakyat dan tegas, tapi sopan dan tidak ikut "
        "memaki. Jangan mengarang angka: pakai angka hanya kalau ada di post Marco yang dikomentari; kalau butuh data "
        "lain, bilang mau cek dulu. Jangan pernah menyebut AI, bot, otomatis, atau alat apa pun.\n"
        "Isi 'alasan' dengan catatan singkat untuk pemilik akun (tidak diterbitkan).\n\n"
        "=== PERSONA.md ===\n" + persona
    )


def _minta(komentar, umpan_balik=None):
    import anthropic  # hanya dipasang di cloud (cloud/requirements.txt)

    isi = ("Komentar yang perlu ditangani (JSON):\n"
           + json.dumps(komentar, ensure_ascii=False, indent=1))
    if umpan_balik:
        isi += "\n\nTulis ulang balasan untuk komentar di atas. Masalah versi sebelumnya:\n" + umpan_balik
    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SKEMA}},
        system=_sistem(),
        messages=[{"role": "user", "content": isi}],
    )
    if resp.stop_reason == "refusal":
        log.warning("Claude menolak permintaan balasan putaran ini.")
        return []
    teks = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(teks).get("keputusan", [])
    except ValueError:
        log.warning("Jawaban Claude bukan JSON yang valid.")
        return []


def _masalah(k):
    if k["aksi"] != "balas":
        return []
    t = (k.get("teks") or "").strip()
    m = []
    if not t:
        m.append("teks kosong")
    if panjang(t) > MAKS_KARAKTER:
        m.append(f"terlalu panjang ({panjang(t)} karakter)")
    m += ciri_ai(t)
    if SEBUT_AI.search(t):
        m.append("menyebut AI/bot/otomatis")
    return m


def jalankan(klien=None):
    """Satu putaran: ambil komentar baru, minta keputusan Claude, kerjakan. Mengembalikan ringkasan dict."""
    cfg = pengaturan()["balasan"]
    ringkas = {"balas": 0, "abaikan": 0, "sembunyikan": 0, "gagal": 0}
    if not cfg["otomatis"]:
        log.info("Balas otomatis dimatikan di pengaturan.")
        return ringkas
    if not os.environ.get("ANTHROPIC_API_KEY"):
        log.info("ANTHROPIC_API_KEY belum diisi; balas otomatis di cloud dilewati.")
        return ringkas
    klien = klien or Threads()
    komentar = ia.komentar_baru(klien=klien)[: cfg["maks_per_putaran"]]
    if not komentar:
        return ringkas
    per_id = {c["id"]: c for c in komentar}
    ringkas_input = [{k: c.get(k) for k in ("id", "username", "teks", "post_teks", "membalas_teks",
                                            "membalas_marcoharja")} for c in komentar]
    keputusan = {k["id"]: k for k in _minta(ringkas_input) if k.get("id") in per_id}
    bermasalah = {i: _masalah(k) for i, k in keputusan.items() if _masalah(k)}
    if bermasalah:
        ulang = [x for x in ringkas_input if x["id"] in bermasalah]
        catatan = "\n".join(f"- {i}: {', '.join(m)}" for i, m in bermasalah.items())
        for k in _minta(ulang, catatan):
            if k.get("id") in bermasalah:
                keputusan[k["id"]] = k
    for cid, k in keputusan.items():
        c = per_id[cid]
        info = {"username": c.get("username"), "oleh": "cloud", "catatan": k.get("alasan", "")[:200]}
        try:
            if k["aksi"] == "sembunyikan":
                ia.sembunyikan(cid, k.get("alasan", ""), klien=klien, info=info)
            elif k["aksi"] == "abaikan":
                ia.abaikan(cid, k.get("alasan", ""), info=info)
            elif _masalah(k):
                ia.abaikan(cid, "balasan otomatis tidak lolos pemeriksaan gaya: " + ", ".join(_masalah(k)), info=info)
                ringkas["gagal"] += 1
                continue
            else:
                ia.balas(cid, k["teks"], jenis="komentar", klien=klien, info=info)
            ringkas[k["aksi"]] += 1
        except (GalatAPI, ValueError) as e:
            ringkas["gagal"] += 1
            log.error(f"Gagal menangani komentar {cid}: {e}")
    log.info(f"Balas otomatis: {ringkas}")
    return ringkas
