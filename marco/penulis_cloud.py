"""Penulis post cadangan di cloud (GitHub Actions), dipakai kalau laptop tidak sempat posting di slot 07/12/19.

Claude (Anthropic API) riset isu politik yang lagi ramai lewat web search/web fetch, lalu menulis 1 post sesuai
PERSONA.md + FORMAT-KONTEN.md. Post dicek ps.periksa() (format, sumber, gaya) sebelum terbit. Butuh ANTHROPIC_API_KEY.
"""
import json
import os
import re
from datetime import timedelta

from . import posting as ps
from .dasar import AKAR, dari_iso, log, sekarang

MODEL = os.environ.get("MARCO_MODEL", "claude-opus-5-5")
SLOT = (7, 12, 19)
SARAN_JENIS = {7: "berita atau hitung", 12: "jelaskan, apresiasi, atau tanya", 19: "berita atau hitung"}


def slot_sekarang(now=None):
    now = now or sekarang()
    lewat = [j for j in SLOT if j <= now.hour]
    return lewat[-1] if lewat else None


def slot_sudah_terisi(now=None):
    """True kalau sejak 30 menit sebelum slot ini sudah ada konten otomatis yang terbit / menunggu persetujuan
    (artinya laptop sudah menulis), atau memang belum masuk slot pertama hari ini."""
    now = now or sekarang()
    jam = slot_sekarang(now)
    if jam is None:
        return True
    awal = now.replace(hour=jam, minute=0, second=0, microsecond=0) - timedelta(minutes=30)
    for p in ps.semua():
        if p["asal"] != "otomatis" or p["status"] in ("ditolak", "gagal"):
            continue
        if p["status"] == "terbit" and p.get("terbit"):
            t = dari_iso(p["terbit"])
        elif p["status"] in ("menunggu", "proses", "sebagian") or (p["status"] == "terjadwal" and not p.get("jadwal")):
            t = dari_iso(p["dibuat"])
        else:
            continue
        if awal <= t <= now:
            return True
    return False


def _sistem():
    persona = (AKAR / "PERSONA.md").read_text(encoding="utf-8")
    fmt = (AKAR / "FORMAT-KONTEN.md").read_text(encoding="utf-8")
    return (
        "Kamu menulis satu post Threads untuk akun Marcoharja (@marcoharja9), milik pemilik akun ini. Marco: pro rakyat, "
        "tenang, lembut, cerdas, tegas, penuh statistik. Ia membahas isu politik/kebijakan Indonesia yang paling ramai "
        "dibicarakan hari ini, dengan bahasa sederhana dan sikap yang jelas. Tulisan harus terasa diketik orang di "
        "Threads, bukan AI, dan tidak pernah menyebut AI.\n\n"
        "Langkah:\n"
        "1. Cari isu politik/kebijakan Indonesia yang paling ramai 24-48 jam terakhir dengan web_search (kueri bahasa "
        "Indonesia, mis. 'viral DPR hari ini', 'kebijakan pemerintah terbaru', 'RUU disahkan', 'harga', 'rupiah', "
        "ditambah tanggal hari ini). Utamakan isu yang muncul di beberapa media sekaligus.\n"
        "2. Buka artikel aslinya dengan web_fetch. Setiap angka, nama, tanggal, dan kutipan wajib dari halaman yang "
        "kamu buka, dan cek tanggal artikelnya. Perbandingan yang membuat angka terasa (UMP, gaji guru honorer, harga "
        "beras, cicilan) juga butuh sumber. Ragu, buang.\n"
        "3. Tulis tepat SATU post (satu bagian atau utas 2-5 bagian lewat 'lanjutan'), patuhi PERSONA.md terutama "
        "'Gaya Threads' (tanpa tanda pisah panjang, tanpa frasa template, tanpa poin-poin, tanpa teks tebal) dan "
        "'Batas yang tidak boleh dilanggar' (UU ITE, tanpa SARA, tidak partisan).\n"
        "4. Jawaban akhir HANYA satu objek JSON sesuai FORMAT-KONTEN.md, tanpa teks lain dan tanpa ```. Isi 'sumber' "
        "dengan halaman yang benar-benar dibuka, 'link' dengan artikel utama, 'topik' satu kata (mis. DPR, Pajak), "
        "dan jangan isi 'jadwal'. Kalau memakai titipan topik, tambahkan kolom 'titipan_id'.\n\n"
        "=== PERSONA.md ===\n" + persona + "\n\n=== FORMAT-KONTEN.md ===\n" + fmt
    )


def _pesan_awal(jam):
    now = sekarang()
    terakhir = sorted([p for p in ps.semua() if p["asal"] == "otomatis"],
                      key=lambda p: p.get("terbit") or p.get("jadwal") or p["dibuat"])[-15:]
    sudah = "\n".join(f"- [{p.get('jenis')}] {p['bagian'][0][:140]}" for p in terakhir) or "(belum ada)"
    titip = "\n".join(f"- {t['id']}: {t['topik']}" for t in ps.titipan()) or "(tidak ada)"
    return (f"Sekarang {now:%A %d %B %Y, %H:%M} WIB, slot jam {jam:02d}.00. Jenis yang disarankan: {SARAN_JENIS[jam]} "
            f"(variasikan dengan post terakhir).\n\nPost Marco terakhir (jangan ulang topik/sudut yang sama kecuali ada "
            f"perkembangan baru):\n{sudah}\n\nTitipan topik dari pemilik akun (pakai yang paling lama dulu kalau "
            f"relevan):\n{titip}")


def _ambil_json(konten):
    teks = "\n".join(b.text for b in konten if getattr(b, "type", "") == "text")
    teks = re.sub(r"```(?:json)?", "", teks)
    m = re.search(r"\{[\s\S]*\}", teks)
    if not m:
        return None
    try:
        return json.loads(m.group(0), strict=False)  # toleran baris baru mentah di dalam string
    except ValueError:
        return None


def tulis_dan_terbitkan(paksa=False):
    """Tulis 1 post kalau slot ini belum terisi. Mengembalikan item antrian, atau None kalau dilewati."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        log.info("ANTHROPIC_API_KEY belum diisi; penulis cadangan cloud dilewati.")
        return None
    jam = slot_sekarang()
    if jam is None or (not paksa and slot_sudah_terisi()):
        log.info("Slot konten sudah terisi (laptop) atau belum waktunya; penulis cadangan dilewati.")
        return None

    import anthropic  # hanya dipasang di cloud (cloud/requirements.txt)

    client = anthropic.Anthropic()
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 8},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 10}]
    messages = [{"role": "user", "content": _pesan_awal(jam)}]
    for percobaan in range(3):
        resp = None
        for _ in range(8):  # server tool bisa berhenti di tengah (pause_turn); lanjutkan
            resp = client.beta.messages.create(
                model=MODEL, max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                output_config={"effort": "high"},
                system=_sistem(), tools=tools, messages=messages,
            )
            if resp.stop_reason == "pause_turn":
                messages.append({"role": "assistant", "content": resp.content})
                continue
            break
        if resp is None or resp.stop_reason == "refusal":
            log.warning("Penulis cloud: permintaan ditolak / tidak selesai.")
            return None
        messages.append({"role": "assistant", "content": resp.content})
        d = _ambil_json(resp.content)
        masalah = ["jawaban bukan satu objek JSON"] if not isinstance(d, dict) else ps.periksa(d, otomatis=True)
        if isinstance(d, dict) and not masalah:
            d.pop("jadwal", None)
            tid = d.pop("titipan_id", None)
            item = ps.tambah_konten_otomatis(d)
            if tid:
                ps.hapus_titipan(tid)
            log.info(f"Penulis cloud: {item['id']} [{item['status']}] {item.get('permalink') or ''}")
            return item
        log.warning(f"Penulis cloud percobaan {percobaan + 1}: {'; '.join(masalah)}")
        messages.append({"role": "user", "content": "Perbaiki post tadi. Masalah: " + "; ".join(masalah)
                         + ". Jawab lagi HANYA dengan satu objek JSON."})
    return None
