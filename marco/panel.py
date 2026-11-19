"""Panel lokal (http://127.0.0.1:3220): tulis sendiri, setujui konten, balas komentar, tanggapan utas, akun."""
import json
import socket
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import api, interaksi as ia, posting as ps, sinkron
from .api import GalatAPI
from .dasar import (AKAR, D_WEB, F_PENGATURAN, baca_jadwal, baca_json, log, pengaturan, siapkan_log, tulis_json,
                    Kunci)

_cache = {"status": (0, None)}


def _status(segar=False):
    from .cli import status_lengkap
    t, d = _cache["status"]
    if segar or not d or time.time() - t > 60:
        sinkron.tarik()  # ambil perubahan dari cloud (post terbit, balasan otomatis, token baru)
        d = status_lengkap()
        _cache["status"] = (time.time(), d)
    return d


def _ubah_pengaturan(baru):
    """Hanya kunci yang boleh diubah dari panel."""
    boleh = {("konten", "mode"): ("langsung", "setujui"), ("konten", "label_ai"): (True, False),
             ("balasan", "otomatis"): (True, False), ("tanggapan", "sebutan_otomatis"): (True, False)}
    with Kunci("pengaturan"):
        cfg = baca_json(F_PENGATURAN, {}) or {}
        for (bag, kunci), nilai in boleh.items():
            v = (baru.get(bag) or {}).get(kunci)
            if v is not None:
                if v not in nilai:
                    raise ValueError(f"Nilai {bag}.{kunci} tidak valid")
                cfg.setdefault(bag, {})[kunci] = v
        tulis_json(F_PENGATURAN, cfg)
    _cache["status"] = (0, None)
    return pengaturan()


def _tulis(d):
    teks = (d.get("teks") or "").strip()
    if not teks:
        raise ValueError("Teks kosong.")
    aksi = d.get("aksi", "terbit")
    jadwal = baca_jadwal(d.get("jadwal")) if aksi == "jadwal" else None
    if aksi == "jadwal" and not jadwal:
        raise ValueError("Isi waktu jadwal.")
    polling = [o.strip() for o in (d.get("polling") or "").splitlines() if o.strip()] or None
    p = ps.tambah(ps.pecah(teks), asal="manual", status="draf" if aksi == "draf" else "terjadwal", polling=polling,
                  jadwal=jadwal, link=(d.get("link") or "").strip() or None,
                  topik=(d.get("topik") or "").strip() or None, label_ai=False)
    if aksi == "terbit":
        p = ps.terbitkan(p["id"])
    return p


def _ubah_teks(d):
    if not (d.get("teks") or "").strip():
        raise ValueError("Teks kosong.")

    def f(p):
        if p["status"] not in ("draf", "menunggu", "terjadwal", "gagal"):
            raise ValueError("Hanya post yang belum terbit yang bisa diubah.")
        p["bagian"] = ps.pecah(d["teks"])
        return dict(p)
    return ps.ANTRIAN.ubah(d["id"], f)


def _antrian():
    return sorted(ps.semua(), key=lambda p: p.get("terbit") or p.get("jadwal") or p["dibuat"], reverse=True)[:200]


GET = {
    "/api/status": lambda q: _status(segar="segar" in q),
    "/api/antrian": lambda q: _antrian(),
    "/api/komentar": lambda q: ia.komentar_baru(),
    "/api/interaksi": lambda q: ia.riwayat_interaksi(80),
    "/api/tanggapan": lambda q: sorted(ia.tanggapan(), key=lambda t: t["dibuat"], reverse=True),
    "/api/titipan": lambda q: ps.titipan(),
    "/api/pengaturan": lambda q: pengaturan(),
}

POST = {
    "/api/pratinjau": lambda d: {"bagian": (b := ps.pecah(d.get("teks") or "")),
                                 "panjang": [api.panjang(x) for x in b]},
    "/api/tulis": _tulis,
    "/api/post/terbitkan": lambda d: ps.setujui(d["id"], baca_jadwal(d.get("jadwal")) if d.get("jadwal") else None),
    "/api/post/tolak": lambda d: ps.ubah_status(d["id"], "ditolak"),
    "/api/post/hapus": lambda d: ps.hapus(d["id"]) or {"ok": True},
    "/api/post/ubah": _ubah_teks,
    "/api/balas": lambda d: {"id": ia.balas(d["id"], d["teks"], jenis="manual",
                                             info={"username": d.get("username")})},
    "/api/abaikan": lambda d: ia.abaikan(d["id"], d.get("alasan", "diabaikan dari panel"),
                                         info={"username": d.get("username")}) or {"ok": True},
    "/api/sembunyikan": lambda d: ia.sembunyikan(d["id"], d.get("alasan", "disembunyikan dari panel"),
                                                 info={"username": d.get("username")}) or {"ok": True},
    "/api/tanggapan/titip": lambda d: {"jumlah": len(ia.titip_utas(d["url"], d.get("teks", ""), d.get("catatan", "")))},
    "/api/tanggapan/setujui": lambda d: ia.setujui_tanggapan(d["id"], d.get("teks")),
    "/api/tanggapan/tandai": lambda d: ia.tandai_tanggapan(d["id"], d["status"]),
    "/api/titip": lambda d: ps.titip(d["topik"]),
    "/api/titipan/hapus": lambda d: ps.hapus_titipan(d["id"]) or {"ok": True},
    "/api/akun/aplikasi": lambda d: (api.simpan_aplikasi(d["app_id"], d.get("app_secret") or api.aplikasi().get(
        "app_secret", ""), d.get("redirect_uri") or "https://localhost/"),
        {"url_izin": api.url_izin(pengaturan()["izin"])})[1],
    "/api/akun/kode": lambda d: _sesudah_login(api.login_dengan_kode(d["alamat"])),
    "/api/akun/token": lambda d: _sesudah_login(api.login_dengan_token(d["token"])),
    "/api/pengaturan": _ubah_pengaturan,
}


def _sesudah_login(t):
    _cache["status"] = (0, None)
    return {"username": t.get("username"), "sisa_hari": api.sisa_hari_token()}


class Penangan(BaseHTTPRequestHandler):
    server_version = "Marcoharja/1.0"

    def log_message(self, *a):
        pass

    def _host_aman(self):
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _kirim(self, kode, isi, jenis="application/json; charset=utf-8"):
        if not isinstance(isi, bytes):
            isi = json.dumps(isi, ensure_ascii=False).encode("utf-8")
        self.send_response(kode)
        self.send_header("Content-Type", jenis)
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(isi)

    def _jalankan(self, fungsi, arg, simpan=False):
        try:
            hasil = fungsi(arg)
            if simpan:
                sinkron.dorong("panel")
            self._kirim(200, hasil)
        except GalatAPI as e:
            self._kirim(502, {"galat": str(e) + (" Hubungkan ulang akun di tab Akun." if e.token_mati else "")})
        except (ValueError, KeyError, TimeoutError, TypeError) as e:
            self._kirim(400, {"galat": str(e).strip("'")})
        except Exception as e:  # jangan sampai panel mati karena satu permintaan
            log.exception("Galat panel")
            self._kirim(500, {"galat": f"{type(e).__name__}: {e}"})

    def do_GET(self):
        if not self._host_aman():
            return self._kirim(403, {"galat": "host ditolak"})
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            return self._kirim(200, (D_WEB / "panel.html").read_bytes(), "text/html; charset=utf-8")
        if u.path == "/foto-profil.png":
            f = AKAR / "aset" / "foto-profil.png"
            return self._kirim(200, f.read_bytes(), "image/png") if f.exists() else self._kirim(404, {})
        if u.path in GET:
            return self._jalankan(GET[u.path], u.query)
        self._kirim(404, {"galat": "tidak ada"})

    def do_POST(self):
        if not self._host_aman() or self.headers.get("X-Marco") != "1":
            return self._kirim(403, {"galat": "permintaan ditolak"})
        u = urlparse(self.path)
        if u.path not in POST:
            return self._kirim(404, {"galat": "tidak ada"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
        except ValueError:
            return self._kirim(400, {"galat": "JSON tidak valid"})
        self._jalankan(POST[u.path], d, simpan=u.path != "/api/pratinjau")


def _port_terpakai(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def jalankan(buka=True, port=None):
    siapkan_log()
    port = port or pengaturan()["panel_port"]
    url = f"http://127.0.0.1:{port}/"
    if _port_terpakai(port):
        print(f"Panel sudah berjalan: {url}")
        if buka:
            webbrowser.open(url)
        return
    srv = ThreadingHTTPServer(("127.0.0.1", port), Penangan)
    print(f"Panel Marcoharja: {url}  (tutup jendela ini untuk mematikan panel)")
    if buka:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
