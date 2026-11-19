"""Antrian post: tulis sendiri / konten otomatis -> draf, menunggu persetujuan, terjadwal -> terbit di Threads."""
import re
from datetime import timedelta

from .api import BATAS_TEKS, GalatAPI, Threads, panjang
from .dasar import F_ANTRIAN, F_TITIPAN, Koleksi, dari_iso, id_baru, iso, log, pengaturan, sekarang

ANTRIAN = Koleksi("antrian", F_ANTRIAN)
TITIPAN = Koleksi("titipan", F_TITIPAN)

STATUS = ("draf", "menunggu", "terjadwal", "proses", "sebagian", "terbit", "gagal", "ditolak")
JENIS = ("berita", "hitung", "apresiasi", "tanya", "jelaskan", "manual")
MAKS_BAGIAN = 6
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿]")


# ---------- memecah teks panjang jadi utas ----------
def pecah(teks, batas=BATAS_TEKS):
    """Teks > 500 karakter dipecah per paragraf/kalimat jadi beberapa bagian utas.
    Tanpa nomor (1/3): Threads sendiri menampilkan penanda 1/3 pada rantai balasan."""
    teks = teks.strip()
    if panjang(teks) <= batas:
        return [teks]
    target = batas
    potongan = []
    for par in re.split(r"\n\s*\n", teks):
        if panjang(par) <= target:
            potongan.append(par)
            continue
        kalimat = re.split(r"(?<=[.!?])\s+", par)
        buf = ""
        for k in kalimat:
            while panjang(k) > target:  # kalimat super panjang: potong per kata
                kata, k2 = k.split(" "), ""
                while kata and panjang(k2 + " " + kata[0]) <= target:
                    k2 = (k2 + " " + kata.pop(0)).strip()
                if not k2:  # satu "kata" lebih panjang dari batas: potong menurut hitungan Threads
                    n = i = 0
                    while i < len(kata[0]) and n + panjang(kata[0][i]) <= target:
                        n += panjang(kata[0][i])
                        i += 1
                    k2, kata = kata[0][:i], [kata[0][i:]] + kata[1:]
                potongan.append(k2)
                k = " ".join(kata)
            if buf and panjang(buf + " " + k) > target:
                potongan.append(buf)
                buf = k
            else:
                buf = (buf + " " + k).strip()
        if buf:
            potongan.append(buf)
    bagian, buf = [], ""
    for p in potongan:
        if buf and panjang(buf + "\n\n" + p) > target:
            bagian.append(buf)
            buf = p
        else:
            buf = (buf + "\n\n" + p).strip()
    if buf:
        bagian.append(buf)
    return bagian


# ---------- ciri tulisan AI (lihat PERSONA.md "Gaya Threads") ----------
FRASA_AI = ("mari kita", "penting untuk dicatat", "perlu diingat", "tidak hanya", "kesimpulannya",
            "singkatnya,", "menariknya,", "hal ini menunjukkan", "di era ", "pertanyaannya:", "usul:", "fakta:")


def ciri_ai(teks):
    """Daftar ciri tulisan AI yang ditemukan (kosong = aman)."""
    t = teks.lower()
    hasil = [f'tanda pisah "{c}"' for c in ("—", "–") if c in teks]
    hasil += [f'frasa "{f}"' for f in FRASA_AI if f in t]
    if re.search(r"(?m)^\s*([-*•]|\d+[.)])\s", teks):
        hasil.append("daftar berpoin/bernomor")
    if "**" in teks:
        hasil.append("teks tebal **")
    return hasil


# ---------- pemeriksaan konten otomatis ----------
def periksa(d, otomatis=True):
    """Kembalikan daftar masalah (kosong = lolos)."""
    m = []
    if not isinstance(d, dict):
        return ["bukan objek JSON"]
    teks = (d.get("teks") or "").strip()
    if not teks:
        m.append("teks kosong")
    lanjutan = d.get("lanjutan") or []
    if not isinstance(lanjutan, list) or not all(isinstance(x, str) and x.strip() for x in lanjutan):
        m.append("lanjutan harus daftar teks")
        lanjutan = []
    bagian = [teks] + lanjutan
    if len(bagian) > MAKS_BAGIAN:
        m.append(f"maksimal {MAKS_BAGIAN} bagian per utas")
    for i, b in enumerate(bagian):
        if panjang(b) > BATAS_TEKS:
            m.append(f"bagian {i + 1} {panjang(b)} karakter (batas {BATAS_TEKS})")
    semua = "\n".join(bagian)
    if otomatis:
        if d.get("jenis") not in JENIS:
            m.append(f"jenis harus salah satu: {', '.join(JENIS)}")
        sumber = d.get("sumber") or []
        if d.get("jenis") != "tanya" or sumber:
            if not sumber:
                m.append("sumber wajib (minimal 1 halaman yang benar-benar dibuka)")
            for s in sumber:
                if not isinstance(s, dict) or not str(s.get("url", "")).startswith("http"):
                    m.append("setiap sumber butuh 'url' http(s)")
                    break
        if "#" in semua:
            m.append("jangan pakai tagar (#) di teks; pakai kolom 'topik'")
        if len(EMOJI.findall(semua)) > 2:
            m.append("maksimal 2 emoji")
        ai = ciri_ai(semua)
        if ai:
            m.append("terdengar seperti AI, tulis ulang lebih natural (PERSONA.md 'Gaya Threads'): " + ", ".join(ai))
    if _cek_polling(d.get("polling")):
        m.append(_cek_polling(d.get("polling")))
    topik = d.get("topik")
    if topik and (len(topik) > 50 or "." in topik or "&" in topik):
        m.append("topik maks 50 karakter, tanpa titik dan &")
    link = d.get("link")
    if link and not str(link).startswith("http"):
        m.append("link harus diawali http")
    return m


# ---------- antrian ----------
def semua():
    return ANTRIAN.semua()


def cari(pid):
    return ANTRIAN.ambil(pid)


def tambah(bagian, asal="manual", status="draf", jadwal=None, link=None, topik=None, label_ai=False,
           sumber=None, jenis="manual", catatan="", polling=None):
    if status not in STATUS:
        raise ValueError(status)
    if not bagian or not all(isinstance(b, str) and b.strip() for b in bagian):
        raise ValueError("Teks kosong.")
    if any(panjang(b) > BATAS_TEKS for b in bagian):
        raise ValueError(f"Ada bagian lebih dari {BATAS_TEKS} karakter.")
    masalah_poll = _cek_polling(polling)
    if masalah_poll:
        raise ValueError(masalah_poll)
    item = {
        "id": id_baru("p"), "dibuat": iso(), "asal": asal, "jenis": jenis, "status": status,
        "bagian": bagian, "link": link or None, "topik": topik or None, "label_ai": bool(label_ai),
        "sumber": sumber or [], "jadwal": iso(jadwal) if jadwal else None, "catatan": catatan,
        "post_ids": [], "permalink": None, "terbit": None, "galat": None, "percobaan": 0,
        "polling": [o.strip() for o in polling] if polling else None,
    }
    return ANTRIAN.simpan(item)


def _cek_polling(polling):
    """Polling Threads: 2-4 pilihan, masing-masing 1-25 karakter. Kosong = tanpa polling."""
    if not polling:
        return None
    if not isinstance(polling, list) or not 2 <= len(polling) <= 4:
        return "polling harus 2 sampai 4 pilihan"
    for o in polling:
        if not isinstance(o, str) or not 1 <= len(o.strip()) <= 25:
            return f"pilihan polling harus 1-25 karakter: {o!r}"
    return None


def _ubah_item(pid, fungsi):
    return ANTRIAN.ubah(pid, fungsi)


def ubah_status(pid, status, **kw):
    def f(p):
        p["status"] = status
        p.update(kw)
        return dict(p)
    return _ubah_item(pid, f)


def hapus(pid):
    p = cari(pid)
    if not p:
        raise KeyError(f"Post {pid} tidak ada")
    if p["status"] in ("terbit", "proses", "sebagian"):
        raise ValueError("Post yang sudah/sedang terbit tidak dihapus dari riwayat (hapus di aplikasi Threads).")
    ANTRIAN.hapus(pid)


def otomatis_hari_ini(hari=None):
    """Jumlah konten otomatis yang terbit/dijadwalkan pada tanggal itu (bawaan: hari ini)."""
    hari = hari or sekarang().date()
    return sum(1 for p in semua() if p["asal"] == "otomatis" and p["status"] not in ("ditolak", "gagal")
               and dari_iso(p.get("jadwal") or p.get("terbit") or p["dibuat"]).date() == hari)


def terbitkan(pid, klien=None):
    """Terbitkan satu post (beserta lanjutan utasnya). Bisa melanjutkan utas yang terbit sebagian."""
    def klaim(p):
        if p["status"] in ("terbit", "proses"):
            raise ValueError(f"Post {pid} berstatus {p['status']}, tidak diterbitkan ulang.")
        p["status"], p["mulai_proses"] = "proses", iso()
        return dict(p)
    p = _ubah_item(pid, klaim)
    klien = klien or Threads()
    ids = list(p.get("post_ids") or [])
    try:
        for i in range(len(ids), len(p["bagian"])):
            if i == 0:
                baru = klien.posting(p["bagian"][0], link=p.get("link"), topik=p.get("topik"),
                                     label_ai=p.get("label_ai"), polling=p.get("polling"))
            else:
                baru = klien.posting(p["bagian"][i], balas_ke=ids[-1], label_ai=p.get("label_ai"))
            ids.append(baru)
            _ubah_item(pid, lambda x: x.__setitem__("post_ids", list(ids)))
    except GalatAPI as e:
        status = "sebagian" if ids else ("terjadwal" if e.sementara and p["percobaan"] < 3 else "gagal")
        log.error(f"Gagal menerbitkan {pid}: {e}")
        return ubah_status(pid, status, galat=str(e), percobaan=p["percobaan"] + 1)
    try:
        permalink = klien.info_post(ids[0]).get("permalink")
    except GalatAPI:
        permalink = None
    log.info(f"Terbit {pid}: {permalink or ids[0]}")
    return ubah_status(pid, "terbit", terbit=iso(), permalink=permalink, galat=None)


def jalankan_jatuh_tempo():
    """Dipanggil penjadwal Windows tiap 10 menit: terbitkan post terjadwal yang sudah waktunya."""
    hasil = []
    now = sekarang()
    for p in semua():
        if p["status"] == "terjadwal" and (not p.get("jadwal") or dari_iso(p["jadwal"]) <= now):
            hasil.append(terbitkan(p["id"]))
        elif p["status"] == "proses" and dari_iso(p.get("mulai_proses") or p["dibuat"]) < now - timedelta(minutes=30):
            # proses terputus (laptop mati, dsb.). Jangan terbit ulang otomatis: bisa dobel.
            ubah_status(p["id"], "gagal", galat="Proses terputus. Cek di Threads apakah sudah terbit, lalu terbitkan ulang bila belum.")
    return hasil


def tambah_konten_otomatis(d):
    """Konten tulisan Claude (format FORMAT-KONTEN.md). Terbit langsung atau menunggu, sesuai pengaturan."""
    masalah = periksa(d, otomatis=True)
    if masalah:
        raise ValueError("; ".join(masalah))
    cfg = pengaturan()["konten"]
    jadwal = None
    if d.get("jadwal"):
        jadwal = dari_iso(d["jadwal"].replace(" ", "T"))
    hari = (jadwal or sekarang()).date()
    if otomatis_hari_ini(hari) >= cfg["maks_otomatis_per_hari"]:
        raise ValueError(f"Batas {cfg['maks_otomatis_per_hari']} konten otomatis untuk {hari} sudah tercapai.")
    status = "menunggu" if cfg["mode"] == "setujui" else "terjadwal"
    item = tambah([d["teks"].strip()] + [x.strip() for x in d.get("lanjutan") or []], asal="otomatis",
                  status=status, jadwal=jadwal, link=d.get("link"), topik=d.get("topik") or cfg["topik_bawaan"],
                  label_ai=cfg["label_ai"], sumber=d.get("sumber"), jenis=d["jenis"], catatan=d.get("catatan", ""),
                  polling=d.get("polling") or None)
    if status == "terjadwal" and not jadwal:
        item = terbitkan(item["id"])
    return item


def setujui(pid, jadwal=None):
    p = cari(pid)
    if not p:
        raise KeyError(pid)
    if p["status"] not in ("menunggu", "draf", "gagal", "sebagian"):
        raise ValueError(f"Status {p['status']} tidak bisa disetujui.")
    if jadwal and jadwal > sekarang():
        return ubah_status(pid, "terjadwal", jadwal=iso(jadwal))
    if p["status"] != "sebagian":
        ubah_status(pid, "terjadwal", jadwal=None)
    return terbitkan(pid)


# ---------- titipan topik dari pengguna ----------
def titipan():
    return TITIPAN.semua()


def titip(topik):
    return TITIPAN.simpan({"id": id_baru("t"), "topik": topik.strip(), "dibuat": iso()})


def hapus_titipan(tid):
    TITIPAN.hapus(tid)
