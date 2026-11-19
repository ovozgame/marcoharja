"""Komentar di post sendiri, sebutan (mention), dan tanggapan ke utas orang lain."""
import re
from datetime import timedelta

from .api import GalatAPI, Threads, panjang, BATAS_TEKS
from .dasar import F_INTERAKSI, F_TANGGAPAN, Koleksi, dari_iso, id_baru, iso, log, pengaturan, sekarang

INTERAKSI = Koleksi("interaksi", F_INTERAKSI)   # komentar/sebutan yang sudah ditangani, id = id komentar
TANGGAPAN = Koleksi("tanggapan", F_TANGGAPAN)


def _potong(t, n=280):
    t = (t or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def ditangani():
    return {it["id"]: it for it in INTERAKSI.semua()}


def _catat(cid, **isi):
    INTERAKSI.simpan({**isi, "id": cid, "waktu": iso()})


def balasan_hari_ini():
    hari = sekarang().date()
    return sum(1 for v in ditangani().values()
               if v.get("aksi") == "balas" and dari_iso(v["waktu"]).date() == hari)


# ---------- komentar di post sendiri ----------
def komentar_baru(klien=None, jam=None):
    """Komentar di post saya (jam terakhir) yang belum dibalas/diabaikan, lengkap dengan konteksnya."""
    cfg = pengaturan()["balasan"]
    klien = klien or Threads()
    sejak = sekarang() - timedelta(hours=jam or cfg["jendela_jam"])
    sudah = ditangani()
    hasil = []
    for post in klien.post_saya(sejak=sejak):
        if post.get("is_reply") or not post.get("has_replies"):
            continue
        percakapan = klien.percakapan(post["id"])
        per_id = {r["id"]: r for r in percakapan}
        per_id[post["id"]] = post
        # komentar yang sudah saya balas (lewat aplikasi Threads juga terhitung)
        sudah_dibalas, jumlah_ke_orang = set(), {}
        for r in percakapan:
            if r.get("is_reply_owned_by_me"):
                induk = (r.get("replied_to") or {}).get("id")
                if induk:
                    sudah_dibalas.add(induk)
                    u = per_id.get(induk, {}).get("username")
                    if u:
                        jumlah_ke_orang[u] = jumlah_ke_orang.get(u, 0) + 1
        for r in percakapan:
            if r.get("is_reply_owned_by_me") or r["id"] in sudah or r["id"] in sudah_dibalas:
                continue
            if r.get("hide_status") not in (None, "NOT_HUSHED", "UNHUSHED"):
                continue
            if not (r.get("text") or "").strip():
                continue
            u = r.get("username") or ""
            if u and u == klien.username:
                continue
            if jumlah_ke_orang.get(u, 0) >= cfg["maks_per_orang_per_utas"]:
                _catat(r["id"], aksi="abaikan", alasan="batas balasan per orang per utas", username=u,
                       teks=_potong(r.get("text")))
                continue
            induk = per_id.get((r.get("replied_to") or {}).get("id"), {})
            hasil.append({
                "id": r["id"], "username": u, "teks": r.get("text", ""), "waktu": r.get("timestamp"),
                "permalink": r.get("permalink"), "post_id": post["id"], "post_teks": _potong(post.get("text"), 500),
                "membalas_teks": _potong(induk.get("text"), 500) if induk.get("id") != post["id"] else None,
                "membalas_marcoharja": bool(induk.get("is_reply_owned_by_me")),
            })
    return hasil[: cfg["maks_per_putaran"] * 2]


def balas(cid, teks, jenis="komentar", paksa=False, klien=None, info=None):
    teks = teks.strip()
    if not teks:
        raise ValueError("Teks balasan kosong.")
    if panjang(teks) > BATAS_TEKS:
        raise ValueError(f"Balasan {panjang(teks)} karakter, batas {BATAS_TEKS}.")
    if jenis != "manual":
        from .posting import ciri_ai
        ai = ciri_ai(teks)
        if ai:
            raise ValueError("Balasan terdengar seperti AI, tulis ulang lebih natural: " + ", ".join(ai))
    if cid in ditangani() and not paksa:
        raise ValueError(f"{cid} sudah ditangani sebelumnya ({ditangani()[cid].get('aksi')}).")
    if balasan_hari_ini() >= pengaturan()["balasan"]["maks_per_hari"] and not paksa:
        raise ValueError("Batas balasan harian tercapai (pengaturan balasan.maks_per_hari).")
    klien = klien or Threads()
    pid = klien.posting(teks, balas_ke=cid)
    _catat(cid, aksi="balas", jenis=jenis, teks=teks, balasan_id=pid, **(info or {}))
    log.info(f"Membalas {jenis} {cid}: {_potong(teks, 80)}")
    return pid


def abaikan(cid, alasan="", info=None):
    _catat(cid, aksi="abaikan", alasan=alasan, **(info or {}))


def sembunyikan(cid, alasan="", klien=None, info=None):
    (klien or Threads()).sembunyikan(cid, True)
    _catat(cid, aksi="sembunyikan", alasan=alasan, **(info or {}))
    log.info(f"Menyembunyikan komentar {cid}: {alasan}")


def riwayat_interaksi(n=50):
    return sorted(INTERAKSI.semua(), key=lambda x: x.get("waktu", ""), reverse=True)[:n]


# ---------- sebutan (mention) ----------
def sebutan_baru(klien=None):
    klien = klien or Threads()
    sudah = ditangani()
    hasil = []
    for m in klien.sebutan():
        if m["id"] in sudah or m.get("username") == klien.username:
            continue
        hasil.append({"id": m["id"], "username": m.get("username"), "teks": m.get("text", ""),
                      "waktu": m.get("timestamp"), "permalink": m.get("permalink")})
    return hasil


# ---------- utas orang lain ----------
def cari_utas(klien=None, kata_kunci=None, per_kata=10):
    """Cari utas publik yang relevan (butuh izin threads_keyword_search yang sudah disetujui Meta)."""
    klien = klien or Threads()
    sudah = ditangani()
    sudah_tanggapan = {t.get("media_id") for t in tanggapan()}
    sejak = sekarang() - timedelta(hours=36)
    hasil, dilihat = [], set()
    for q in kata_kunci or pengaturan()["tanggapan"]["kata_kunci"]:
        try:
            utas = klien.cari(q, tipe="RECENT", batas=per_kata, sejak=sejak)
        except GalatAPI as e:
            log.warning(f"Pencarian '{q}' gagal: {e}")
            if e.tanpa_izin:
                break
            continue
        for u in utas:
            if (u["id"] in dilihat or u["id"] in sudah or u["id"] in sudah_tanggapan
                    or u.get("username") == klien.username or not (u.get("text") or "").strip()):
                continue
            dilihat.add(u["id"])
            hasil.append({"media_id": u["id"], "username": u.get("username"), "teks": u.get("text", ""),
                          "waktu": u.get("timestamp"), "permalink": u.get("permalink"), "kata_kunci": q})
    return hasil


def tanggapan():
    return TANGGAPAN.semua()


def _ubah_tanggapan(tid, fungsi):
    return TANGGAPAN.ubah(tid, fungsi)


def _link_utas(teks):
    """Ambil semua link post Threads dari teks bebas (satu per baris, atau tercampur teks lain)."""
    return list(dict.fromkeys(re.findall(r"https?://(?:www\.)?threads\.(?:com|net)/@[\w.]+/post/[\w-]+", teks or "")))


def titip_utas(url, teks_utas="", catatan=""):
    """Pengguna menitipkan link utas untuk ditanggapi; draf ditulis Claude pada putaran berikutnya.
    `url` boleh berisi banyak link sekaligus (mis. ditempel satu per baris). Mengembalikan daftar item baru."""
    links = _link_utas(url) or ([url.strip()] if url.strip().startswith("http") else [])
    if not links:
        raise ValueError("Tidak ada link utas Threads (contoh: https://www.threads.com/@akun/post/ABC123).")
    sudah = {t.get("url") for t in tanggapan()}
    baru = [{"id": id_baru("u"), "asal": "titipan", "status": "perlu-draf", "url": u, "media_id": None,
             "username": (re.search(r"/@([\w.]+)/", u) or [None, None])[1],
             "teks_utas": teks_utas.strip() if len(links) == 1 else "", "catatan": catatan.strip(),
             "draf": "", "dibuat": iso()} for u in links if u not in sudah]
    if not baru:
        raise ValueError("Semua link itu sudah pernah dititipkan.")
    for b in baru:
        TANGGAPAN.simpan(b)
    return baru


def tambah_tanggapan(media_id, draf, teks_utas="", username="", url="", asal="pencarian"):
    _cek_draf(draf)
    if any(t.get("media_id") == media_id for t in tanggapan()):
        raise ValueError(f"Utas {media_id} sudah ada di daftar tanggapan.")
    item = {"id": id_baru("u"), "asal": asal, "status": "menunggu", "url": url, "media_id": media_id,
            "username": username, "teks_utas": teks_utas, "catatan": "", "draf": draf.strip(), "dibuat": iso()}
    TANGGAPAN.simpan(item)
    if pengaturan()["tanggapan"]["utas_lain_otomatis"] and media_id:
        return setujui_tanggapan(item["id"])
    return item


def _cek_draf(draf):
    from .posting import ciri_ai
    if panjang(draf) > BATAS_TEKS:
        raise ValueError(f"Draf {panjang(draf)} karakter, batas {BATAS_TEKS}.")
    ai = ciri_ai(draf)
    if ai:
        raise ValueError("Draf terdengar seperti AI, tulis ulang lebih natural: " + ", ".join(ai))


def isi_draf(tid, draf):
    _cek_draf(draf)
    return _ubah_tanggapan(tid, lambda t: t.update(draf=draf.strip(), status="menunggu") or dict(t))


def terkirim_hari_ini():
    hari = sekarang().date()
    return sum(1 for t in tanggapan() if t["status"] == "terkirim" and t.get("dikirim")
               and dari_iso(t["dikirim"]).date() == hari)


def setujui_tanggapan(tid, draf=None, klien=None):
    t = TANGGAPAN.ambil(tid)
    if not t:
        raise KeyError(tid)
    if t["status"] in ("terkirim",):
        raise ValueError("Tanggapan ini sudah terkirim.")
    teks = (draf if draf is not None else t["draf"]).strip()
    if not teks:
        raise ValueError("Draf masih kosong.")
    if not t.get("media_id"):
        # tidak ada ID utas: pengguna menyalin & menempel sendiri di aplikasi Threads
        return _ubah_tanggapan(tid, lambda x: x.update(draf=teks, status="manual") or dict(x))
    if terkirim_hari_ini() >= pengaturan()["tanggapan"]["maks_per_hari"]:
        raise ValueError("Batas tanggapan harian tercapai (pengaturan tanggapan.maks_per_hari).")
    pid = balas(t["media_id"], teks, jenis="utas", paksa=True, klien=klien,
                info={"username": t.get("username"), "url": t.get("url")})
    return _ubah_tanggapan(tid, lambda x: x.update(draf=teks, status="terkirim", balasan_id=pid,
                                                   dikirim=iso()) or dict(x))


def tandai_tanggapan(tid, status):
    if status not in ("ditolak", "terkirim", "menunggu"):
        raise ValueError(status)
    extra = {"dikirim": iso()} if status == "terkirim" else {}
    return _ubah_tanggapan(tid, lambda x: x.update(status=status, **extra) or dict(x))
