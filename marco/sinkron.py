"""Sinkron data laptop <-> GitHub. GitHub Actions menjalankan Marco saat laptop mati (lihat .github/workflows).

- data/ (antrian, interaksi, tanggapan, titipan) dan pengaturan.json ikut git; satu file per item supaya jarang bentrok.
- Token Threads tidak pernah disimpan polos di git: cloud/token.enc dienkripsi (AES-256, openssl) dengan kunci
  MARCO_KUNCI (secret GitHub) / rahasia/kunci-cloud.txt (laptop).
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from .dasar import AKAR, D_RAHASIA, F_TOKEN, baca_json, log, tulis_json

F_ENC = AKAR / "cloud" / "token.enc"
F_KUNCI = D_RAHASIA / "kunci-cloud.txt"
TANPA_JENDELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DIPANTAU = ["data", "pengaturan.json", "cloud/token.enc"]
_kunci_git = threading.Lock()


def di_cloud():
    return os.environ.get("MARCO_DI_CLOUD") == "1"


def aktif():
    """Sinkron hanya di laptop yang foldernya repo git (di cloud, workflow yang commit)."""
    return not di_cloud() and (AKAR / ".git").exists() and os.environ.get("MARCO_TANPA_GIT") != "1"


def _git(*arg, timeout=90):
    return subprocess.run(["git", "-C", str(AKAR), *arg], capture_output=True, text=True, timeout=timeout,
                          creationflags=TANPA_JENDELA, encoding="utf-8", errors="replace")


def tarik():
    """git pull (diam-diam kalau offline), lalu pakai token terbaru dari cloud bila ada."""
    if not aktif():
        return False
    with _kunci_git:
        try:
            r = _git("pull", "--rebase", "--autostash", "-q")
        except (OSError, subprocess.TimeoutExpired) as e:
            log.warning(f"git pull gagal: {e}")
            return False
        if r.returncode:
            _git("rebase", "--abort")
            log.warning(f"git pull gagal: {(r.stderr or r.stdout).strip()[:200]}")
            return False
    buka_token()
    return True


def dorong(pesan="laptop"):
    """Commit perubahan data lalu push (coba ulang dengan pull --rebase bila ditolak)."""
    if not aktif():
        return False
    with _kunci_git:
        try:
            _git("add", "-A", "--", *[p for p in DIPANTAU if (AKAR / p).exists()])
            if _git("diff", "--cached", "--quiet").returncode == 0:
                return True
            _git("commit", "-q", "-m", f"laptop: {pesan}")
            for _ in range(3):
                if _git("push", "-q").returncode == 0:
                    return True
                p = _git("pull", "--rebase", "--autostash", "-q")
                if p.returncode:
                    _git("rebase", "--abort")
                    break
        except (OSError, subprocess.TimeoutExpired) as e:
            log.warning(f"git push gagal: {e}")
            return False
    log.warning("git push gagal; perubahan tetap tersimpan di laptop dan dicoba lagi nanti.")
    return False


# ---------- token terenkripsi untuk cloud ----------
def _openssl():
    p = shutil.which("openssl")
    if p:
        return p
    g = shutil.which("git")
    if g:
        akar_git = Path(g).resolve().parent.parent
        for c in (akar_git / "usr" / "bin" / "openssl.exe", akar_git / "mingw64" / "bin" / "openssl.exe"):
            if c.exists():
                return str(c)
    return None


def _kunci():
    k = os.environ.get("MARCO_KUNCI", "").strip()
    if not k and F_KUNCI.exists():
        k = F_KUNCI.read_text(encoding="utf-8").strip()
    return k


def _ssl(arah, masuk, keluar):
    exe, k = _openssl(), _kunci()
    if not exe or not k:
        raise RuntimeError("openssl atau kunci cloud tidak tersedia")
    arg = [exe, "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt", "-in", str(masuk), "-out", str(keluar),
           "-pass", "env:MARCO_KUNCI_SSL"]
    if arah == "buka":
        arg.insert(2, "-d")
    r = subprocess.run(arg, capture_output=True, text=True, creationflags=TANPA_JENDELA,
                       env={**os.environ, "MARCO_KUNCI_SSL": k})
    if r.returncode:
        raise RuntimeError(f"openssl gagal: {r.stderr.strip()[:200]}")


def token_cloud():
    """Isi cloud/token.enc yang sudah dibuka (dict), atau None."""
    if not F_ENC.exists() or not _kunci():
        return None
    with tempfile.TemporaryDirectory() as d:
        keluar = Path(d) / "t.json"
        try:
            _ssl("buka", F_ENC, keluar)
            return json.loads(keluar.read_text(encoding="utf-8"))
        except (RuntimeError, ValueError) as e:
            log.warning(f"Token cloud tidak bisa dibuka: {e}")
            return None


def buka_token(paksa=False):
    """Pakai token dari cloud/token.enc bila lebih baru (diperpanjang cloud) atau token lokal belum ada."""
    t = token_cloud()
    if not t:
        return False
    lokal = baca_json(F_TOKEN, None)
    if paksa or not lokal or t.get("kedaluwarsa", 0) > lokal.get("kedaluwarsa", 0) \
            or t.get("access_token") != lokal.get("access_token") and t.get("dibuat", "") > lokal.get("dibuat", ""):
        tulis_json(F_TOKEN, t)
        return True
    return False


def tutup_token():
    """Enkripsi rahasia/token.json ke cloud/token.enc, hanya bila isinya berubah."""
    lokal = baca_json(F_TOKEN, None)
    if not lokal or not _kunci() or not _openssl():
        return False
    if token_cloud() == lokal:
        return False
    F_ENC.parent.mkdir(exist_ok=True)
    _ssl("tutup", F_TOKEN, F_ENC)
    return True
