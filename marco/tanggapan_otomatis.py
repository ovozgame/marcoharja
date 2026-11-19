"""Statement Marco untuk utas orang lain, tanpa laptop (cloud) maupun saat laptop menyala.

1. Utas titipan (link dari pemilik akun, status perlu-draf): Claude membaca utasnya lewat web_fetch resmi Anthropic,
   lalu menulis draf statement. Tanpa ID utas dari API, draf disalin-tempel pemilik akun (tombol di panel).
2. Utas hasil pencarian kata kunci (butuh izin threads_keyword_search yang disetujui Meta lewat App Review):
   draf masuk daftar tanggapan; terkirim otomatis hanya kalau pengaturan tanggapan.utas_lain_otomatis = true.
"""
from . import interaksi as ia
from .api import GalatAPI, panjang
from .dasar import AKAR, log, pengaturan
from .posting import ciri_ai

MAKS_KARAKTER = 400


def _sistem():
    persona = (AKAR / "PERSONA.md").read_text(encoding="utf-8")
    return (
        "Kamu menulis statement singkat Marcoharja (@marcoharja9) untuk dibalaskan ke utas Threads milik orang lain. "
        "Ikuti PERSONA.md di bawah, terutama 'Gaya Threads', 'Menanggapi utas orang lain', dan 'Batas yang tidak "
        "boleh dilanggar'. Statement 1-3 kalimat, di bawah 300 karakter, bahasa Indonesia santai, pro rakyat, tegas "
        "tapi sopan, menambah satu data atau sudut pandang. Angka hanya kalau ada di utas itu atau di halaman yang "
        "kamu buka. Tanpa tanda pisah panjang, tanpa daftar, tanpa tagar, jangan promosi akun, jangan pernah menyebut "
        "AI/bot/otomatis.\n"
        "Jawab HANYA dengan satu objek JSON: {\"teks_utas\": \"isi utas yang kamu baca (ringkas)\", \"username\": "
        "\"pemilik utas tanpa @\", \"draf\": \"statement Marco\", \"lewati\": false, \"alasan\": \"catatan singkat\"}. "
        "Isi lewati=true (draf kosong) kalau utas tidak relevan dengan politik/kebijakan, berisi duka/urusan pribadi, "
        "penuh makian, atau tidak bisa dibaca.\n\n=== PERSONA.md ===\n" + persona
    )


def _masalah(draf):
    m = []
    if not draf.strip():
        m.append("draf kosong")
    if panjang(draf) > MAKS_KARAKTER:
        m.append(f"terlalu panjang ({panjang(draf)})")
    m += ciri_ai(draf)
    from .balas_otomatis import SEBUT_AI
    if SEBUT_AI.search(draf):
        m.append("menyebut AI/bot")
    return m


def _draf(isi, perlu_baca):
    from .claude import alat_web, minta_json
    tools = [t for t in alat_web(maks_cari=1, maks_buka=2) if t["name"] == "web_fetch"] if perlu_baca else None
    d, pesan = minta_json(_sistem(), isi, tools=tools)
    if isinstance(d, dict) and not d.get("lewati") and _masalah(d.get("draf", "")):
        d2, _ = minta_json(_sistem(), pesan + [{"role": "user", "content": "Tulis ulang draf. Masalah: "
                                                + ", ".join(_masalah(d.get("draf", ""))) + ". Jawab hanya JSON."}],
                           tools=tools)
        d = d2 if isinstance(d2, dict) else d
    return d if isinstance(d, dict) else None


def draf_titipan(maks=10):
    hasil = {"draf": 0, "lewati": 0, "gagal": 0}
    for t in [x for x in ia.tanggapan() if x["status"] == "perlu-draf"][:maks]:
        perlu_baca = not (t.get("teks_utas") or "").strip()
        isi = (f"Link utas: {t['url']}\n" + ("Buka link itu dengan web_fetch untuk membaca isinya.\n" if perlu_baca
                                             else f"Isi utas: {t['teks_utas']}\n")
               + (f"Catatan pemilik akun: {t['catatan']}\n" if t.get("catatan") else ""))
        try:
            d = _draf(isi, perlu_baca)
        except Exception as e:  # satu utas gagal jangan menghentikan yang lain
            log.error(f"Draf titipan {t['id']} gagal: {type(e).__name__}: {e}")
            hasil["gagal"] += 1
            continue
        if not d:
            hasil["gagal"] += 1
            continue
        if d.get("lewati"):
            ia.tandai_tanggapan(t["id"], "ditolak")
            ia.TANGGAPAN.ubah(t["id"], lambda x: x.update(catatan=(x.get("catatan") or "") + f" [dilewati: {d.get('alasan', '')}]"))
            hasil["lewati"] += 1
            continue
        if _masalah(d.get("draf", "")):
            hasil["gagal"] += 1
            continue
        ia.TANGGAPAN.ubah(t["id"], lambda x: x.update(teks_utas=x.get("teks_utas") or d.get("teks_utas", ""),
                                                       username=x.get("username") or d.get("username")))
        ia.isi_draf(t["id"], d["draf"])
        hasil["draf"] += 1
    return hasil


def cari_dan_draf(klien=None):
    """Utas publik relevan dari pencarian kata kunci. Diam-diam dilewati kalau izin belum disetujui Meta."""
    cfg = pengaturan()["tanggapan"]
    hasil = {"draf": 0, "terkirim": 0}
    if ia.terkirim_hari_ini() >= cfg["maks_per_hari"]:
        return hasil
    try:
        utas = ia.cari_utas(klien=klien)
    except GalatAPI as e:
        log.info(f"Pencarian utas belum bisa: {e}")
        return hasil
    for u in utas[: cfg["maks_draf_per_putaran"]]:
        try:
            d = _draf(f"Isi utas dari @{u.get('username')}: {u['teks']}", perlu_baca=False)
        except Exception as e:
            log.error(f"Draf utas {u['media_id']} gagal: {type(e).__name__}: {e}")
            continue
        if not d or d.get("lewati") or _masalah(d.get("draf", "")):
            ia.abaikan(u["media_id"], "utas dilewati penulis", info={"username": u.get("username")})
            continue
        t = ia.tambah_tanggapan(u["media_id"], d["draf"], teks_utas=u["teks"], username=u.get("username") or "",
                                url=u.get("permalink") or "")
        hasil["terkirim" if t["status"] == "terkirim" else "draf"] += 1
    return hasil


def jalankan(klien=None):
    from .claude import muat_kunci
    if not muat_kunci():
        return {"dilewati": "tanpa ANTHROPIC_API_KEY"}
    return {"titipan": draf_titipan(), "pencarian": cari_dan_draf(klien)}
