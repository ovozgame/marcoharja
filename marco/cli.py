"""Perintah baris: marco <perintah>. Jalankan `marco bantuan` untuk daftar lengkap."""
import argparse
import json
import sys
import webbrowser
from pathlib import Path

from . import api, interaksi as ia, jadwal, posting as ps, sinkron
from .api import GalatAPI
from .dasar import iso, log, pengaturan, siapkan_log, baca_jadwal

BANTUAN = """Marcoharja Threads — perintah:
  marco cek [--json]                     status akun, token, antrian, penjadwal
  marco panel                            buka panel lokal (tulis, setujui, komentar) di browser
  marco login                            hubungkan akun Threads (App ID/Secret + halaman izin)
  marco token TOKEN                      hubungkan pakai token panjang dari dasbor Meta

  (teks "-" = baca dari stdin, mis. marco balas ID - <<'AKHIR' ... AKHIR)
  marco tulis "teks" [--jadwal "2026-11-18 19:00"] [--link URL] [--topik Politik] [--draf]
  marco tambah-konten file.json          konten tulisan Claude (FORMAT-KONTEN.md)
  marco periksa-konten file.json         cek format & gaya tanpa menyimpan
  marco antrian [--semua] [--json]       daftar post draf/menunggu/terjadwal
  marco terbitkan ID [--jadwal ...]      setujui & terbitkan post (atau jadwalkan)
  marco hapus ID                         hapus post yang belum terbit
  marco riwayat [--jumlah 10] [--statistik] [--json]
  marco titip "topik"  |  marco titipan [--hapus ID] [--json]

  marco komentar [--jam 72] [--json]     komentar baru di post sendiri yang belum dibalas
  marco tunggu-komentar [--maks-menit 8] [--jeda-detik 60] [--json]   tunggu komentar baru (rutin cloud)
  marco balas ID "teks" [--username u] [--jenis komentar|sebutan]   balas komentar/sebutan
  marco abaikan ID [--alasan ...]        tandai selesai tanpa membalas
  marco sembunyikan ID [--alasan ...]    sembunyikan komentar (spam, SARA, ancaman)
  marco sebutan [--json]                 utas yang menyebut akun ini
  marco cari-utas [--kata "..."] [--json]   utas publik relevan (butuh izin keyword search)
  marco interaksi [--jumlah 30] [--json] riwayat balasan/abaikan/sembunyikan

  marco tanggapan [--json]               daftar tanggapan ke utas orang lain
  marco tanggapan-titip URL [URL ...] [--teks "isi utas"] [--catatan ...]
  marco tanggapan-draf ID "teks"         isi draf tanggapan titipan
  marco tanggapan-tambah MEDIA_ID "draf" [--teks-utas ..] [--username ..] [--url ..]
  marco tanggapan-setujui ID [--teks ..] |  marco tanggapan-tolak ID

  marco jalan                            (dipanggil penjadwal) terbitkan yang terjadwal + perpanjang token
  marco jadwal pasang|hapus|info         penjadwal Windows tiap 10 menit
"""


def _cetak(*a):
    if sys.stdout is not None:
        print(*a)


def _json(d):
    if sys.stdout is not None:
        print(json.dumps(d, ensure_ascii=False, indent=2))


def _ringkas(p):
    teks = p["bagian"][0].replace("\n", " ")
    n = len(p["bagian"])
    waktu = p.get("terbit") or p.get("jadwal") or p["dibuat"]
    return f"{p['id']}  [{p['status']}] {p['asal']}  {waktu[:16].replace('T', ' ')}  " \
           f"{teks[:70]}{'…' if len(teks) > 70 else ''}{f'  (+{n - 1} lanjutan)' if n > 1 else ''}"


def status_lengkap():
    cfg = pengaturan()
    t = api.token()
    d = {"terhubung": False, "username": None, "sisa_hari_token": api.sisa_hari_token(),
         "mode_konten": cfg["konten"]["mode"], "label_ai": cfg["konten"]["label_ai"],
         "balas_otomatis": cfg["balasan"]["otomatis"], "sebutan_otomatis": cfg["tanggapan"]["sebutan_otomatis"],
         "utas_lain_otomatis": cfg["tanggapan"]["utas_lain_otomatis"], "otomatis_hari_ini": ps.otomatis_hari_ini(),
         "maks_otomatis_per_hari": cfg["konten"]["maks_otomatis_per_hari"],
         "antrian": {}, "titipan_topik": len(ps.titipan()),
         "tanggapan_perlu_draf": sum(1 for x in ia.tanggapan() if x["status"] == "perlu-draf"),
         "tanggapan_menunggu": sum(1 for x in ia.tanggapan() if x["status"] in ("menunggu", "manual")),
         "penjadwal_windows": jadwal.info(), "galat": None,
         "app_id": api.aplikasi().get("app_id"), "redirect_uri": api.aplikasi().get("redirect_uri")}
    for p in ps.semua():
        d["antrian"][p["status"]] = d["antrian"].get(p["status"], 0) + 1
    if t and t.get("access_token"):
        try:
            k = api.Threads(t)
            prof = k.profil()
            d.update(terhubung=True, username=prof.get("username"), nama=prof.get("name"),
                     bio=prof.get("threads_biography"))
            try:
                d["batas_terbit"] = k.batas_terbit()
            except GalatAPI:
                pass
        except GalatAPI as e:
            d["galat"] = str(e) + (" — token mati, hubungkan ulang akun." if e.token_mati else "")
    else:
        d["galat"] = "Akun Threads belum terhubung."
    return d


def cmd_cek(a):
    d = status_lengkap()
    if a.json:
        return _json(d)
    _cetak(f"Akun        : {'@' + d['username'] if d['terhubung'] else ('TOKEN BERMASALAH' if api.token() else 'BELUM TERHUBUNG')}"
           + (f" (token sisa {d['sisa_hari_token']} hari)" if d['sisa_hari_token'] is not None else ""))
    if d["galat"]:
        _cetak(f"Masalah     : {d['galat']}")
    _cetak(f"Konten      : mode {d['mode_konten']}, otomatis hari ini {d['otomatis_hari_ini']}/{d['maks_otomatis_per_hari']}")
    _cetak(f"Antrian     : {d['antrian'] or 'kosong'}")
    _cetak(f"Titipan     : {d['titipan_topik']} topik, tanggapan perlu draf {d['tanggapan_perlu_draf']}, "
           f"menunggu {d['tanggapan_menunggu']}")
    pj = d["penjadwal_windows"]
    _cetak(f"Penjadwal   : {'aktif, berikut ' + pj.get('berikut', '?') if pj else 'belum dipasang (marco jadwal pasang)'}")
    if d.get("batas_terbit"):
        b = d["batas_terbit"]
        _cetak(f"Kuota 24 jam: post {b.get('quota_usage')}/{(b.get('config') or {}).get('quota_total')}, "
               f"balasan {b.get('reply_quota_usage')}/{(b.get('reply_config') or {}).get('quota_total')}")


def cmd_login(a):
    import getpass
    app = api.aplikasi()
    _cetak("Hubungkan akun Threads Marcoharja (lihat PANDUAN.md bagian 'Menghubungkan akun').")
    app_id = input(f"App ID Threads [{app.get('app_id', '')}]: ").strip() or app.get("app_id", "")
    rahasia = getpass.getpass("App Secret Threads (tidak terlihat saat diketik, Enter = pakai yang lama): ").strip() \
        or app.get("app_secret", "")
    redirect = input(f"Redirect URI [{app.get('redirect_uri', 'https://localhost/')}]: ").strip() \
        or app.get("redirect_uri", "https://localhost/")
    api.simpan_aplikasi(app_id, rahasia, redirect)
    url = api.url_izin(pengaturan()["izin"])
    _cetak("\nMembuka halaman izin Threads. Login sebagai akun Marcoharja, tekan Izinkan.")
    _cetak("Browser akan pindah ke alamat yang gagal dimuat — itu normal. Salin alamat lengkapnya.\n")
    _cetak(url + "\n")
    webbrowser.open(url)
    alamat = input("Tempel alamat lengkap dari address bar: ")
    t = api.login_dengan_kode(alamat)
    _cetak(f"Terhubung sebagai @{t['username']} (token berlaku {api.sisa_hari_token()} hari, diperpanjang otomatis).")


def cmd_token(a):
    t = api.login_dengan_token(a.token)
    _cetak(f"Terhubung sebagai @{t['username']}.")


def cmd_tulis(a):
    bagian = ps.pecah(_teks(a.teks))
    jadwal_ = baca_jadwal(a.jadwal) if a.jadwal else None
    status = "draf" if a.draf else "terjadwal"
    p = ps.tambah(bagian, asal="manual", status=status, jadwal=jadwal_, link=a.link,
                  topik=a.topik, label_ai=False)
    if status == "terjadwal" and not jadwal_:
        p = ps.terbitkan(p["id"])
        _cetak(f"{'Terbit' if p['status'] == 'terbit' else 'Status: ' + p['status']}: {p.get('permalink') or p.get('galat') or ''}")
    else:
        _cetak(f"Disimpan {p['id']} [{status}]" + (f" untuk {iso(jadwal_)[:16]}" if jadwal_ else ""))


def cmd_tambah_konten(a):
    d = json.loads(Path(a.file).read_text(encoding="utf-8"))
    daftar = d if isinstance(d, list) else [d]
    gagal = 0
    for i, x in enumerate(daftar):
        try:
            p = ps.tambah_konten_otomatis(x)
            _cetak(f"#{i + 1} {p['id']} [{p['status']}] {p.get('permalink') or p.get('galat') or ''}")
        except (ValueError, GalatAPI) as e:
            gagal += 1
            _cetak(f"#{i + 1} DITOLAK: {e}")
    return 1 if gagal else 0


def cmd_periksa_konten(a):
    d = json.loads(Path(a.file).read_text(encoding="utf-8"))
    gagal = 0
    for i, x in enumerate(d if isinstance(d, list) else [d]):
        m = ps.periksa(x, otomatis=True)
        gagal += bool(m)
        _cetak(f"#{i + 1} " + ("OK" if not m else "MASALAH: " + "; ".join(m)))
    return 1 if gagal else 0


def cmd_antrian(a):
    data = [p for p in ps.semua() if a.semua or p["status"] not in ("terbit", "ditolak")]
    if a.json:
        return _json(data)
    _cetak("\n".join(_ringkas(p) for p in data) or "Antrian kosong.")


def cmd_terbitkan(a):
    p = ps.setujui(a.id, baca_jadwal(a.jadwal) if a.jadwal else None)
    _cetak(f"{p['id']} [{p['status']}] {p.get('permalink') or p.get('jadwal') or p.get('galat') or ''}")


def cmd_hapus(a):
    ps.hapus(a.id)
    _cetak(f"{a.id} dihapus.")


def cmd_riwayat(a):
    data = [p for p in ps.semua() if p["status"] == "terbit"]
    data.sort(key=lambda p: p.get("terbit") or "", reverse=True)
    data = data[: a.jumlah]
    if a.statistik and data:
        k = api.Threads()
        for p in data:
            try:
                p["statistik"] = k.wawasan(p["post_ids"][0])
            except GalatAPI as e:
                p["statistik"] = {"galat": str(e)}
    if a.json:
        return _json(data)
    for p in data:
        s = p.get("statistik") or {}
        _cetak(_ringkas(p))
        _cetak(f"    {p.get('permalink') or ''}" + (f"  views {s.get('views')} · likes {s.get('likes')} · "
                                                     f"balasan {s.get('replies')} · repost {s.get('reposts')}" if s and 'galat' not in s else ""))
    if not data:
        _cetak("Belum ada post terbit.")


def cmd_titip(a):
    t = ps.titip(a.topik)
    _cetak(f"Topik dititipkan ({t['id']}). Dipakai pada penulisan konten otomatis berikutnya.")


def cmd_titipan(a):
    if a.hapus:
        ps.hapus_titipan(a.hapus)
        return _cetak(f"{a.hapus} dihapus.")
    data = ps.titipan()
    if a.json:
        return _json(data)
    _cetak("\n".join(f"{t['id']}  {t['topik']}" for t in data) or "Tidak ada titipan topik.")


def cmd_komentar(a):
    data = ia.komentar_baru(jam=a.jam)
    if a.json:
        return _json(data)
    for c in data:
        _cetak(f"{c['id']}  @{c['username']}: {c['teks'][:120]}")
    _cetak(f"{len(data)} komentar belum ditangani.")


def _teks(t):
    """Teks '-' berarti dibaca dari stdin (aman untuk teks berisi tanda kutip)."""
    return sys.stdin.read().strip() if t == "-" else t


def cmd_tunggu_komentar(a):
    """Tunggu sampai ada komentar baru yang belum ditangani (cek tiap --jeda-detik), paling lama --maks-menit.
    Dipakai rutin cloud supaya balasan keluar dalam hitungan menit. Keluaran: daftar komentar (bisa kosong)."""
    import time
    batas = time.time() + a.maks_menit * 60
    data = []
    while True:
        try:
            data = ia.komentar_baru(jam=a.jam)
        except GalatAPI as e:
            log.warning(f"Cek komentar gagal: {e}")
            data = []
        if data or time.time() + a.jeda_detik > batas:
            break
        time.sleep(a.jeda_detik)
    if a.json:
        return _json(data)
    for c in data:
        _cetak(f"{c['id']}  @{c['username']}: {c['teks'][:120]}")
    _cetak(f"{len(data)} komentar menunggu.")


def cmd_balas(a):
    pid = ia.balas(a.id, _teks(a.teks), jenis=a.jenis, paksa=a.paksa, info={"username": a.username} if a.username else None)
    _cetak(f"Terkirim (id {pid}).")


def cmd_abaikan(a):
    ia.abaikan(a.id, a.alasan, info={"username": a.username} if a.username else None)
    _cetak(f"{a.id} ditandai selesai.")


def cmd_sembunyikan(a):
    ia.sembunyikan(a.id, a.alasan, info={"username": a.username} if a.username else None)
    _cetak(f"{a.id} disembunyikan.")


def cmd_sebutan(a):
    data = ia.sebutan_baru()
    if a.json:
        return _json(data)
    for c in data:
        _cetak(f"{c['id']}  @{c['username']}: {c['teks'][:120]}")
    _cetak(f"{len(data)} sebutan belum ditangani.")


def cmd_cari_utas(a):
    data = ia.cari_utas(kata_kunci=[a.kata] if a.kata else None)
    if a.json:
        return _json(data)
    for u in data:
        _cetak(f"{u['media_id']}  @{u['username']} [{u['kata_kunci']}]: {u['teks'][:120]}")
    _cetak(f"{len(data)} utas ditemukan.")


def cmd_interaksi(a):
    data = ia.riwayat_interaksi(a.jumlah)
    if a.json:
        return _json(data)
    for x in data:
        _cetak(f"{x['waktu'][:16]}  {x.get('aksi'):<11} {x['id']}  {(x.get('teks') or x.get('alasan') or '')[:90]}")


def cmd_tanggapan(a):
    data = ia.tanggapan()
    if a.json:
        return _json(data)
    for t in data:
        _cetak(f"{t['id']}  [{t['status']}] {t.get('url') or t.get('media_id')}  {t.get('draf', '')[:80]}")
    if not data:
        _cetak("Belum ada tanggapan.")


def cmd_tanggapan_titip(a):
    baru = ia.titip_utas("\n".join(a.url), a.teks or "", a.catatan or "")
    _cetak(f"{len(baru)} utas dititipkan. Draf tanggapan ditulis pada putaran berikutnya.")


def cmd_tanggapan_draf(a):
    t = ia.isi_draf(a.id, _teks(a.teks))
    _cetak(f"Draf {t['id']} siap disetujui di panel.")


def cmd_tanggapan_tambah(a):
    t = ia.tambah_tanggapan(a.media_id, _teks(a.draf), a.teks_utas or "", a.username or "", a.url or "")
    _cetak(f"{t['id']} [{t['status']}]")


def cmd_tanggapan_setujui(a):
    t = ia.setujui_tanggapan(a.id, a.teks)
    _cetak(f"{t['id']} [{t['status']}]" + ("  (salin draf & tempel sendiri di Threads)" if t["status"] == "manual" else ""))


def cmd_tanggapan_tolak(a):
    ia.tandai_tanggapan(a.id, "ditolak")
    _cetak(f"{a.id} ditolak.")


def cmd_jalan(a):
    """Penjadwal (Windows tiap 10 menit / cloud): perpanjang token + terbitkan post terjadwal yang jatuh tempo.
    Kalau penerbit_terjadwal = "cloud", laptop hanya menyinkronkan data (cloud yang menerbitkan & memperpanjang)."""
    t = api.token()
    if not t:
        return 0
    if not sinkron.di_cloud():
        _interaksi_cepat_laptop()
    laptop_penerbit = pengaturan().get("penerbit_terjadwal", "laptop") == "laptop"
    if not (laptop_penerbit or a.paksa or sinkron.di_cloud()):
        return 0
    if api.perlu_disegarkan(t):
        try:
            api.segarkan_token()
            sinkron.tutup_token()
        except GalatAPI as e:
            log.error(f"Gagal memperpanjang token: {e}")
    for p in ps.jalankan_jatuh_tempo():
        log.info(f"Penjadwal: {p['id']} -> {p['status']}")
    return 0


def _interaksi_cepat_laptop(jeda_menit=30):
    """Saat laptop menyala: tiap ~30 menit balas komentar & draf statement utas titipan pakai Claude Haiku
    (hanya kalau kunci Anthropic ada di rahasia/anthropic.txt). Cloud menangani saat laptop mati."""
    import time
    from .claude import muat_kunci
    from .dasar import D_KERJA
    tanda = D_KERJA / ".interaksi-terakhir"
    try:
        if time.time() - tanda.stat().st_mtime < jeda_menit * 60:
            return
    except FileNotFoundError:
        pass
    if not muat_kunci():
        return
    D_KERJA.mkdir(exist_ok=True)
    tanda.write_text(str(time.time()), encoding="utf-8")
    from . import balas_otomatis, tanggapan_otomatis
    for nama, f in (("balas", balas_otomatis.jalankan), ("tanggapan", tanggapan_otomatis.jalankan)):
        try:
            log.info(f"Laptop {nama}: {f()}")
        except Exception as e:  # jangan hentikan penjadwal
            log.error(f"Laptop {nama} gagal: {type(e).__name__}: {e}")


def cmd_cloud(a):
    """Dijalankan GitHub Actions: buka token, terbitkan yang terjadwal, balas komentar, simpan token bila berubah."""
    if not sinkron.buka_token(paksa=True) and not api.token():
        log.error("Token cloud tidak ada / tidak bisa dibuka (cek secret MARCO_KUNCI).")
        return 1
    try:
        api.lengkapi_profil()
    except GalatAPI as e:
        log.error(f"Token cloud bermasalah: {e}")
        return 1
    konten = a.konten
    a.paksa = True
    cmd_jalan(a)
    if konten:
        from . import penulis_cloud
        try:
            p = penulis_cloud.tulis_dan_terbitkan()
            _cetak(f"penulis cadangan: {p['id'] + ' ' + p['status'] if p else 'dilewati'}")
        except Exception as e:  # jangan sampai balasan komentar ikut gagal
            log.error(f"Penulis cadangan gagal: {type(e).__name__}: {e}")
    from . import balas_otomatis, tanggapan_otomatis
    hasil = balas_otomatis.jalankan()
    _cetak(f"balas otomatis: {hasil}")
    try:
        _cetak(f"tanggapan utas: {tanggapan_otomatis.jalankan()}")
    except Exception as e:
        log.error(f"Tanggapan utas gagal: {type(e).__name__}: {e}")
    if sinkron.tutup_token():
        _cetak("token diperbarui")
    return 0


def cmd_balas_otomatis(a):
    from . import balas_otomatis
    _cetak(balas_otomatis.jalankan())


def cmd_buka_token(a):
    """Rutin cloud Claude: buka cloud/token.enc (butuh env MARCO_KUNCI) lalu pastikan akun tersambung."""
    if not sinkron.buka_token(paksa=True) and not api.token():
        raise RuntimeError("Token cloud tidak bisa dibuka (cek variabel MARCO_KUNCI).")
    t = api.lengkapi_profil()
    _cetak(f"Terhubung sebagai @{t['username']} (token sisa {api.sisa_hari_token()} hari).")


def cmd_tutup_token(a):
    _cetak("cloud/token.enc diperbarui." if sinkron.tutup_token() else "token tidak berubah.")


def cmd_kunci_cloud(a):
    """Sekali saja: buat kunci enkripsi cloud (rahasia/kunci-cloud.txt) lalu enkripsi token ke cloud/token.enc."""
    import secrets as _s
    if not sinkron.F_KUNCI.exists() or a.baru:
        sinkron.F_KUNCI.parent.mkdir(exist_ok=True)
        sinkron.F_KUNCI.write_text(_s.token_urlsafe(32), encoding="utf-8")
        _cetak("Kunci cloud baru dibuat: rahasia/kunci-cloud.txt (isi secret GitHub MARCO_KUNCI dengan isinya).")
    _cetak("cloud/token.enc diperbarui." if sinkron.tutup_token() else "cloud/token.enc sudah sama dengan token.")


def cmd_jadwal(a):
    if a.aksi == "pasang":
        jadwal.pasang(a.menit)
        _cetak(f"Penjadwal Windows dipasang: tiap {a.menit} menit.")
    elif a.aksi == "hapus":
        jadwal.hapus()
        _cetak("Penjadwal Windows dihapus.")
    else:
        _cetak(jadwal.info() or "Penjadwal belum dipasang.")


def cmd_panel(a):
    from .panel import jalankan
    jalankan(buka=not a.tanpa_buka)


# perintah yang mengubah data: setelah selesai, perubahan di-push ke GitHub (supaya cloud tahu)
MUTASI = {"tulis", "tambah-konten", "terbitkan", "hapus", "titip", "balas", "abaikan", "sembunyikan", "token", "login",
          "tanggapan-titip", "tanggapan-draf", "tanggapan-tambah", "tanggapan-setujui", "tanggapan-tolak", "jalan",
          "kunci-cloud", "balas-otomatis"}
TANPA_TARIK = {"panel", "cloud", "jadwal", "periksa-konten", "buka-token", "tutup-token"}


def main(argv=None):
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("bantuan", "-h", "--help", "help"):
        _cetak(BANTUAN)
        return 0
    siapkan_log(tampil=sys.stderr is not None and argv[0] not in ("jalan",))

    p = argparse.ArgumentParser(prog="marco", add_help=False)
    sub = p.add_subparsers(dest="cmd", required=True)

    def s(nama, fungsi, *arg):
        x = sub.add_parser(nama, add_help=False)
        x.set_defaults(fungsi=fungsi)
        for a_ in arg:
            x.add_argument(*a_[0], **a_[1])
        return x

    J = (["--json"], {"action": "store_true"})
    s("cek", cmd_cek, J)
    s("login", cmd_login)
    s("token", cmd_token, (["token"], {}))
    s("tulis", cmd_tulis, (["teks"], {}), (["--jadwal"], {}), (["--link"], {}), (["--topik"], {}),
      (["--draf"], {"action": "store_true"}))
    s("tambah-konten", cmd_tambah_konten, (["file"], {}))
    s("periksa-konten", cmd_periksa_konten, (["file"], {}))
    s("antrian", cmd_antrian, J, (["--semua"], {"action": "store_true"}))
    s("terbitkan", cmd_terbitkan, (["id"], {}), (["--jadwal"], {}))
    s("hapus", cmd_hapus, (["id"], {}))
    s("riwayat", cmd_riwayat, J, (["--jumlah"], {"type": int, "default": 10}),
      (["--statistik"], {"action": "store_true"}))
    s("titip", cmd_titip, (["topik"], {}))
    s("titipan", cmd_titipan, J, (["--hapus"], {}))
    s("komentar", cmd_komentar, J, (["--jam"], {"type": int}))
    s("tunggu-komentar", cmd_tunggu_komentar, J, (["--jam"], {"type": int, "default": 72}),
      (["--maks-menit"], {"type": float, "default": 8}), (["--jeda-detik"], {"type": int, "default": 60}))
    s("balas", cmd_balas, (["id"], {}), (["teks"], {}), (["--jenis"], {"default": "komentar"}),
      (["--paksa"], {"action": "store_true"}), (["--username"], {}))
    s("abaikan", cmd_abaikan, (["id"], {}), (["--alasan"], {"default": ""}), (["--username"], {}))
    s("sembunyikan", cmd_sembunyikan, (["id"], {}), (["--alasan"], {"default": ""}), (["--username"], {}))
    s("sebutan", cmd_sebutan, J)
    s("cari-utas", cmd_cari_utas, J, (["--kata"], {}))
    s("interaksi", cmd_interaksi, J, (["--jumlah"], {"type": int, "default": 30}))
    s("tanggapan", cmd_tanggapan, J)
    s("tanggapan-titip", cmd_tanggapan_titip, (["url"], {"nargs": "+"}), (["--teks"], {}), (["--catatan"], {}))
    s("tanggapan-draf", cmd_tanggapan_draf, (["id"], {}), (["teks"], {}))
    s("tanggapan-tambah", cmd_tanggapan_tambah, (["media_id"], {}), (["draf"], {}), (["--teks-utas"], {}),
      (["--username"], {}), (["--url"], {}))
    s("tanggapan-setujui", cmd_tanggapan_setujui, (["id"], {}), (["--teks"], {}))
    s("tanggapan-tolak", cmd_tanggapan_tolak, (["id"], {}))
    s("jalan", cmd_jalan, (["--paksa"], {"action": "store_true"}))
    s("cloud", cmd_cloud, (["--konten"], {"action": "store_true"}))
    s("balas-otomatis", cmd_balas_otomatis)
    s("kunci-cloud", cmd_kunci_cloud, (["--baru"], {"action": "store_true"}))
    s("buka-token", cmd_buka_token)
    s("tutup-token", cmd_tutup_token)
    s("jadwal", cmd_jadwal, (["aksi"], {"choices": ["pasang", "hapus", "info"]}),
      (["--menit"], {"type": int, "default": 10}))
    s("panel", cmd_panel, (["--tanpa-buka"], {"action": "store_true"}))

    try:
        a = p.parse_args(argv)
    except SystemExit:
        _cetak("Perintah tidak dikenal atau argumen kurang. Lihat: marco bantuan")
        return 2
    if a.cmd not in TANPA_TARIK:
        sinkron.tarik()
    try:
        return a.fungsi(a) or 0
    except GalatAPI as e:
        log.error(f"Threads API: {e}")
        return 1
    except (ValueError, KeyError, TimeoutError, FileNotFoundError, RuntimeError) as e:
        log.error(f"Gagal: {e}")
        return 1
    finally:
        if a.cmd in ("token", "login"):
            sinkron.tutup_token()
        if a.cmd in MUTASI or (a.cmd == "titipan" and getattr(a, "hapus", None)):
            sinkron.dorong(a.cmd)
