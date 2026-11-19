"""Klien Threads API resmi (graph.threads.com). Hanya pustaka bawaan Python.

Dokumentasi: https://developers.facebook.com/documentation/threads
"""
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .dasar import F_APLIKASI, F_TOKEN, baca_json, iso, log, tulis_json

BASE = os.environ.get("MARCO_API_BASE", "https://graph.threads.com").rstrip("/")
BASE_IZIN = os.environ.get("MARCO_OAUTH_BASE", "https://threads.com").rstrip("/")
VERSI = "v1.0"
BATAS_TEKS = 500

KOLOM_POST = "id,text,timestamp,permalink,shortcode,has_replies,is_reply,media_type,topic_tag,username"
KOLOM_BALASAN = ("id,text,username,timestamp,permalink,is_reply_owned_by_me,replied_to,root_post,"
                 "hide_status,has_replies,media_type")


class GalatAPI(Exception):
    def __init__(self, pesan, status=None, kode=None, subkode=None):
        super().__init__(pesan)
        self.status, self.kode, self.subkode = status, kode, subkode

    @property
    def token_mati(self):
        return self.kode == 190 or self.status == 401

    @property
    def tanpa_izin(self):
        return self.kode in (10, 200) or (self.kode and 200 <= self.kode < 300) or self.status == 403

    @property
    def sementara(self):
        return self.status in (429, 500, 502, 503, 504) or self.kode in (1, 2, 4, 17, 341)


def _nilai(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def _minta(metode, url, params=None, coba=3, timeout=40):
    params = {k: _nilai(v) for k, v in (params or {}).items() if v is not None and v != ""}
    data = None
    if metode == "GET":
        if params:
            url += ("&" if "?" in url else "?") + urlencode(params)
    else:
        data = urlencode(params).encode()
    for ke in range(coba):
        req = Request(url, data=data, method=metode, headers={
            "User-Agent": "marcoharja-threads/1.0",
            "Content-Type": "application/x-www-form-urlencoded",
        })
        try:
            with urlopen(req, timeout=timeout) as r:
                isi = r.read().decode("utf-8") or "{}"
                return json.loads(isi)
        except HTTPError as e:
            try:
                g = json.loads(e.read().decode("utf-8")).get("error", {})
            except ValueError:
                g = {}
            galat = GalatAPI(g.get("error_user_msg") or g.get("message") or f"HTTP {e.code}",
                             status=e.code, kode=g.get("code"), subkode=g.get("error_subcode"))
            if galat.sementara and ke < coba - 1:
                time.sleep(3 * (ke + 1) ** 2)
                continue
            raise galat from None
        except (URLError, TimeoutError, ConnectionError) as e:
            if ke < coba - 1:
                time.sleep(3 * (ke + 1) ** 2)
                continue
            raise GalatAPI(f"Tidak bisa menghubungi Threads: {getattr(e, 'reason', e)}") from None


def _url(jalur, versi=True):
    return f"{BASE}/{VERSI}/{jalur}" if versi else f"{BASE}/{jalur}"


def panjang(teks):
    """Panjang menurut aturan Threads: emoji/simbol dihitung sebanyak byte UTF-8-nya."""
    n = 0
    for c in teks:
        o = ord(c)
        n += len(c.encode("utf-8")) if (o >= 0x2190 or o in (0x200D, 0xFE0F)) else 1
    return n


# ---------- token & login ----------
def aplikasi():
    return baca_json(F_APLIKASI, {}) or {}


def simpan_aplikasi(app_id, app_secret, redirect_uri):
    tulis_json(F_APLIKASI, {"app_id": str(app_id).strip(), "app_secret": str(app_secret).strip(),
                            "redirect_uri": redirect_uri.strip()})


def token():
    return baca_json(F_TOKEN, None)


def url_izin(izin, state="marcoharja"):
    a = aplikasi()
    if not a.get("app_id"):
        raise GalatAPI("App ID belum diisi. Isi dulu App ID, App Secret, dan Redirect URI.")
    return f"{BASE_IZIN}/oauth/authorize?" + urlencode({
        "client_id": a["app_id"], "redirect_uri": a["redirect_uri"], "scope": ",".join(izin),
        "response_type": "code", "state": state,
    })


def ambil_kode(teks):
    """Terima alamat lengkap hasil redirect (https://localhost/?code=...#_) atau kodenya saja."""
    from urllib.parse import parse_qs, urlparse
    teks = teks.strip()
    if "code=" in teks:
        q = parse_qs(urlparse(teks).query)
        kode = (q.get("code") or [""])[0]
    else:
        kode = teks
    return kode.split("#")[0].strip()


def _simpan_token(akses, berlaku_detik, user_id=None):
    lama = token() or {}
    t = {
        "access_token": akses,
        "user_id": str(user_id or lama.get("user_id") or ""),
        "username": lama.get("username", ""),
        "dibuat": iso(),
        "kedaluwarsa": int(time.time()) + int(berlaku_detik or 60 * 86400),
    }
    tulis_json(F_TOKEN, t)
    return t


def login_dengan_kode(teks_redirect):
    a = aplikasi()
    kode = ambil_kode(teks_redirect)
    if not kode:
        raise GalatAPI("Kode tidak ditemukan. Tempel alamat lengkap dari address bar setelah menekan Izinkan.")
    pendek = _minta("POST", _url("oauth/access_token", versi=False), {
        "client_id": a["app_id"], "client_secret": a["app_secret"], "code": kode,
        "grant_type": "authorization_code", "redirect_uri": a["redirect_uri"],
    }, coba=1)
    panjang_ = _minta("GET", _url("access_token", versi=False), {
        "grant_type": "th_exchange_token", "client_secret": a["app_secret"],
        "access_token": pendek["access_token"],
    })
    _simpan_token(panjang_["access_token"], panjang_.get("expires_in"), pendek.get("user_id"))
    return lengkapi_profil()


def login_dengan_token(akses):
    """Untuk token panjang (60 hari) yang dibuat sendiri di dasbor Meta (User Token Generator)."""
    akses = akses.strip()
    p = _minta("GET", _url("me"), {"fields": "id,username", "access_token": akses}, coba=1)
    t = _simpan_token(akses, 60 * 86400, p["id"])
    t["username"] = p.get("username", "")
    tulis_json(F_TOKEN, t)
    return t


def lengkapi_profil():
    t = token()
    p = _minta("GET", _url("me"), {"fields": "id,username", "access_token": t["access_token"]})
    t["user_id"], t["username"] = str(p["id"]), p.get("username", "")
    tulis_json(F_TOKEN, t)
    return t


def perlu_disegarkan(t, ambang_hari=20):
    if not t:
        return False
    umur = time.time() - (dari_iso_aman(t.get("dibuat")) or 0)
    sisa = t.get("kedaluwarsa", 0) - time.time()
    return umur > 86400 and 0 < sisa < ambang_hari * 86400


def dari_iso_aman(teks):
    from .dasar import dari_iso
    try:
        return dari_iso(teks).timestamp()
    except (TypeError, ValueError, AttributeError):
        return None


def segarkan_token():
    t = token()
    h = _minta("GET", _url("refresh_access_token", versi=False),
               {"grant_type": "th_refresh_token", "access_token": t["access_token"]})
    _simpan_token(h["access_token"], h.get("expires_in"), t.get("user_id"))
    log.info("Token Threads diperpanjang 60 hari.")


def sisa_hari_token():
    t = token()
    if not t:
        return None
    return round((t.get("kedaluwarsa", 0) - time.time()) / 86400, 1)


# ---------- klien ----------
class Threads:
    def __init__(self, t=None):
        t = t or token()
        if not t or not t.get("access_token"):
            raise GalatAPI("Akun Threads belum terhubung. Buka panel (Panel-Marcoharja.bat) > Akun, atau `marco login`.")
        self.akses, self.uid, self.username = t["access_token"], t.get("user_id") or "me", t.get("username", "")

    def _get(self, jalur, **p):
        return _minta("GET", _url(jalur), {**p, "access_token": self.akses})

    def _post(self, jalur, **p):
        return _minta("POST", _url(jalur), {**p, "access_token": self.akses})

    def _semua(self, jalur, batas=200, **p):
        """Ikuti halaman berikutnya (paging.next) sampai batas item."""
        hasil = []
        h = self._get(jalur, **p)
        while True:
            hasil += h.get("data", [])
            nxt = (h.get("paging") or {}).get("next")
            if not nxt or len(hasil) >= batas:
                return hasil[:batas]
            h = _minta("GET", nxt)

    def profil(self):
        return self._get("me", fields="id,username,name,threads_profile_picture_url,threads_biography")

    def batas_terbit(self):
        h = self._get(f"{self.uid}/threads_publishing_limit",
                      fields="quota_usage,config,reply_quota_usage,reply_config")
        return (h.get("data") or [{}])[0]

    # -- menerbitkan --
    def buat_kontainer(self, teks, balas_ke=None, link=None, topik=None, label_ai=False, kutip=None, polling=None):
        if panjang(teks) > BATAS_TEKS:
            raise GalatAPI(f"Teks {panjang(teks)} karakter, batas Threads {BATAS_TEKS}.")
        poll = {f"option_{h}": o for h, o in zip("abcd", polling)} if polling else None
        h = self._post(f"{self.uid}/threads", media_type="TEXT", text=teks, reply_to_id=balas_ke,
                       link_attachment=None if poll else link, topic_tag=topik, quote_post_id=kutip,
                       poll_attachment=poll, is_made_with_ai=True if label_ai else None)
        return h["id"]

    def tunggu_kontainer(self, cid, batas_detik=90):
        mulai = time.time()
        while time.time() - mulai < batas_detik:
            h = self._get(cid, fields="status,error_message")
            st = h.get("status")
            if st in ("FINISHED", None):
                return
            if st in ("ERROR", "EXPIRED"):
                raise GalatAPI(f"Kontainer gagal diproses: {h.get('error_message') or st}")
            if st == "PUBLISHED":
                return
            time.sleep(3)
        raise GalatAPI("Kontainer terlalu lama diproses Threads.")

    def terbitkan(self, cid):
        return self._post(f"{self.uid}/threads_publish", creation_id=cid)["id"]

    def posting(self, teks, **kw):
        cid = self.buat_kontainer(teks, **kw)
        time.sleep(float(os.environ.get("MARCO_JEDA_KONTAINER", "2")))
        self.tunggu_kontainer(cid)
        return self.terbitkan(cid)

    def info_post(self, pid):
        return self._get(pid, fields=KOLOM_POST)

    # -- membaca --
    def post_saya(self, sejak=None, batas=50):
        return self._semua(f"{self.uid}/threads", batas=batas, fields=KOLOM_POST, limit=25,
                           since=int(sejak.timestamp()) if sejak else None)

    def percakapan(self, pid, batas=300):
        return self._semua(f"{pid}/conversation", batas=batas, fields=KOLOM_BALASAN, reverse=False)

    def sembunyikan(self, rid, sembunyi=True):
        return self._post(f"{rid}/manage_reply", hide=sembunyi)

    def sebutan(self, batas=25):
        return self._semua(f"{self.uid}/mentions", batas=batas, limit=batas,
                           fields="id,text,username,timestamp,permalink,is_reply,root_post,has_replies")

    def cari(self, q, tipe="RECENT", batas=15, sejak=None):
        return self._get("keyword_search", q=q, search_type=tipe, limit=batas,
                         since=int(sejak.timestamp()) if sejak else None,
                         fields="id,text,username,timestamp,permalink,has_replies,is_reply,media_type"
                         ).get("data", [])

    def wawasan(self, pid):
        h = self._get(f"{pid}/insights", metric="views,likes,replies,reposts,quotes,shares")
        return {m["name"]: (m.get("values") or [{}])[0].get("value", m.get("total_value", {}).get("value"))
                for m in h.get("data", [])}

