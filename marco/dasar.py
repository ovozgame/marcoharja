"""Hal dasar untuk semua modul: lokasi folder, pengaturan, log, penyimpanan JSON yang aman, dan waktu WIB."""
import copy
import json
import logging
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
D_DATA = AKAR / "data"
D_RAHASIA = AKAR / "rahasia"
D_LOG = AKAR / "log"
D_KERJA = AKAR / "kerja"
D_WEB = AKAR / "web"
F_PENGATURAN = AKAR / "pengaturan.json"
F_TOKEN = D_RAHASIA / "token.json"          # token akses Threads (jangan dibagikan)
F_APLIKASI = D_RAHASIA / "aplikasi.json"    # App ID / App Secret aplikasi Meta
F_ANTRIAN = D_DATA / "antrian.json"         # semua post: draf, menunggu, terjadwal, terbit, gagal
F_INTERAKSI = D_DATA / "interaksi.json"     # komentar/sebutan yang sudah ditangani (dibalas/diabaikan/disembunyikan)
F_TANGGAPAN = D_DATA / "tanggapan.json"     # utas orang lain yang akan ditanggapi
F_TITIPAN = D_DATA / "titipan.json"         # topik titipan pengguna untuk konten berikutnya
# (keempat file di atas adalah format lama; sekarang disimpan per item lewat Koleksi, lihat bawah)

WIB = timezone(timedelta(hours=7))

BAWAAN = {
    "nama_akun": "Marcoharja",
    "panel_port": 3220,
    # siapa yang menerbitkan post terjadwal: "laptop" (penjadwal Windows) atau "cloud" (GitHub Actions)
    "penerbit_terjadwal": "laptop",
    "konten": {
        # langsung = tulisan otomatis langsung terbit; setujui = menunggu persetujuan di panel
        "mode": "langsung",
        # label resmi Threads "dibuat dengan AI" (dimatikan atas permintaan pemilik akun)
        "label_ai": False,
        "topik_bawaan": "Politik",
        "maks_otomatis_per_hari": 5,
    },
    "balasan": {
        "otomatis": True,
        "jendela_jam": 72,
        "maks_per_putaran": 25,
        "maks_per_orang_per_utas": 2,
        "maks_per_hari": 150,
    },
    "tanggapan": {
        "kata_kunci": [
            "efisiensi anggaran", "pemborosan anggaran", "tunjangan DPR", "gaji pejabat",
            "kunjungan kerja DPR", "APBN", "anggaran daerah", "mobil dinas", "kinerja DPR",
        ],
        # balas otomatis jika ada yang menyebut (mention) akun ini
        "sebutan_otomatis": True,
        # utas orang lain hasil pencarian: draf dulu, terbit setelah disetujui di panel
        "utas_lain_otomatis": False,
        "maks_draf_per_putaran": 6,
        "maks_per_hari": 20,
    },
    "izin": [
        "threads_basic", "threads_content_publish", "threads_read_replies", "threads_manage_replies",
        "threads_manage_insights", "threads_manage_mentions", "threads_keyword_search",
    ],
}


def _gabung(dasar, timpa):
    hasil = copy.deepcopy(dasar)
    for k, v in (timpa or {}).items():
        if isinstance(v, dict) and isinstance(hasil.get(k), dict):
            hasil[k] = _gabung(hasil[k], v)
        else:
            hasil[k] = v
    return hasil


def pengaturan():
    if not F_PENGATURAN.exists():
        tulis_json(F_PENGATURAN, BAWAAN)
    return _gabung(BAWAAN, baca_json(F_PENGATURAN, {}))


# ---------- waktu ----------
def sekarang():
    return datetime.now(WIB)


def iso(dt=None):
    return (dt or sekarang()).isoformat(timespec="seconds")


def dari_iso(teks):
    if not teks:
        return None
    dt = datetime.fromisoformat(teks.replace("Z", "+00:00").replace("+0000", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=WIB)


def baca_jadwal(teks):
    """'2026-11-18 19:00', '19:00' (hari ini/besok), atau ISO -> datetime WIB."""
    teks = (teks or "").strip()
    if not teks:
        return None
    try:
        if len(teks) == 5 and teks[2] == ":":
            j, m = int(teks[:2]), int(teks[3:])
            dt = sekarang().replace(hour=j, minute=m, second=0, microsecond=0)
            return dt if dt > sekarang() else dt + timedelta(days=1)
        return dari_iso(teks.replace(" ", "T"))
    except ValueError:
        raise ValueError(f"Format jadwal tidak dikenal: {teks} (contoh: 2026-11-18 19:00 atau 19:00)")


def id_baru(awalan):
    return f"{awalan}-{sekarang():%m%d%H%M}-{secrets.token_hex(2)}"


# ---------- penyimpanan JSON (aman dipakai panel, CLI, dan penjadwal bersamaan) ----------
def baca_json(f, bawaan=None):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return copy.deepcopy(bawaan)
    except ValueError:
        rusak = Path(f).with_suffix(f".rusak-{int(time.time())}.json")
        Path(f).replace(rusak)
        logging.getLogger("marco").error(f"{Path(f).name} rusak, disimpan sebagai {rusak.name}; mulai baru.")
        return copy.deepcopy(bawaan)


def tulis_json(f, data):
    f = Path(f)
    f.parent.mkdir(parents=True, exist_ok=True)
    sementara = f.with_suffix(f".{os.getpid()}.tmp")
    sementara.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    for i in range(20):
        try:
            os.replace(sementara, f)
            return
        except PermissionError:  # Windows: file sedang dibaca proses lain
            time.sleep(0.05 * (i + 1))
    os.replace(sementara, f)


class Kunci:
    """Kunci antar-proses sederhana untuk baca-ubah-tulis data."""

    def __init__(self, nama="data", batas_detik=30):
        self.f = D_DATA / f".{nama}.kunci"
        self.batas = batas_detik

    def __enter__(self):
        D_DATA.mkdir(exist_ok=True)
        mulai = time.time()
        while True:
            try:
                fd = os.open(self.f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.f.stat().st_mtime > 120:  # sisa proses yang mati
                        self.f.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.time() - mulai > self.batas:
                    raise TimeoutError("Data sedang dipakai proses lain, coba lagi sebentar.")
                time.sleep(0.05)

    def __exit__(self, *a):
        self.f.unlink(missing_ok=True)


class Koleksi:
    """Satu file JSON per item (data/<nama>/<id>.json). Laptop dan cloud (GitHub Actions) bisa menambah/mengubah
    item berbeda bersamaan tanpa bentrok saat sinkron lewat git."""

    def __init__(self, nama, lama=None):
        self.nama, self.d, self.lama = nama, D_DATA / nama, lama

    def _migrasi(self):
        """Pindahkan isi file gabungan versi lama (data/antrian.json dsb.) ke format per item, sekali saja."""
        if not self.lama or not Path(self.lama).exists():
            return
        with Kunci():
            if not Path(self.lama).exists():
                return
            data = baca_json(self.lama, [])
            if isinstance(data, dict):  # interaksi.json lama: {"ditangani": {id: {...}}}
                data = [{"id": k, **v} for k, v in (data.get("ditangani") or {}).items()]
            for it in data:
                tulis_json(self._f(it["id"]), it)
            Path(self.lama).unlink()

    def _f(self, iid):
        aman = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(iid))
        return self.d / f"{aman}.json"

    def semua(self):
        self._migrasi()
        hasil = [baca_json(f, None) for f in self.d.glob("*.json")] if self.d.exists() else []
        hasil = [h for h in hasil if isinstance(h, dict)]
        return sorted(hasil, key=lambda x: x.get("dibuat") or x.get("waktu") or "")

    def ambil(self, iid):
        self._migrasi()
        return baca_json(self._f(iid), None)

    def simpan(self, item):
        with Kunci():
            tulis_json(self._f(item["id"]), item)
        return item

    def ubah(self, iid, fungsi):
        """Jalankan fungsi(item) (boleh mengubah item) lalu simpan. Mengembalikan hasil fungsi."""
        self._migrasi()
        with Kunci():
            it = baca_json(self._f(iid), None)
            if it is None:
                raise KeyError(f"{iid} tidak ada di {self.nama}")
            hasil = fungsi(it)
            tulis_json(self._f(iid), it)
            return hasil

    def hapus(self, iid):
        with Kunci():
            self._f(iid).unlink(missing_ok=True)


def ubah_json(f, fungsi, bawaan):
    """Baca f, jalankan fungsi(data) (boleh mengubah data di tempat), simpan. Mengembalikan hasil fungsi."""
    with Kunci():
        data = baca_json(f, bawaan)
        hasil = fungsi(data)
        tulis_json(f, data)
        return hasil


# ---------- log ----------
def siapkan_log(tampil=True):
    D_LOG.mkdir(exist_ok=True)
    log = logging.getLogger("marco")
    if log.handlers:
        return log
    log.setLevel(logging.INFO)
    fh = logging.FileHandler(D_LOG / f"{sekarang():%Y-%m-%d}.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    log.addHandler(fh)
    if tampil:
        sh = logging.StreamHandler()
        sh.setLevel(logging.WARNING)  # info hanya ke file log; layar cukup hasil perintah + galat
        sh.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(sh)
    return log


log = logging.getLogger("marco")
