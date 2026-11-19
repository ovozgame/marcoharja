"""Penjadwal Windows (Task Scheduler) \\Marcoharja\\Penjadwal: tiap 10 menit menerbitkan post terjadwal
dan memperpanjang token. Tidak butuh aplikasi Claude terbuka."""
import subprocess
import sys

from .dasar import AKAR

NAMA, FOLDER = "Penjadwal", "\\Marcoharja\\"
TANPA_JENDELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _ps(skrip):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", skrip],
                       capture_output=True, text=True, creationflags=TANPA_JENDELA)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or r.stdout.strip())
    return r.stdout.strip()


def pasang(menit=10):
    pyw = AKAR / ".venv" / "Scripts" / "pythonw.exe"
    if not pyw.exists():
        pyw = sys.executable
    skrip = AKAR / "jalankan.py"
    _ps(
        f"$a = New-ScheduledTaskAction -Execute '{pyw}' -Argument '\"{skrip}\" jalan' -WorkingDirectory '{AKAR}';"
        f"$t = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes {int(menit)});"
        "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew;"
        f"Register-ScheduledTask -TaskName '{NAMA}' -TaskPath '{FOLDER}' -Action $a -Trigger $t -Settings $s "
        "-Description 'Marcoharja Threads: terbitkan post terjadwal & perpanjang token' -Force | Out-Null"
    )


def hapus():
    _ps(f"Unregister-ScheduledTask -TaskName '{NAMA}' -TaskPath '{FOLDER}' -Confirm:$false -ErrorAction SilentlyContinue")


def info():
    try:
        out = _ps(
            f"$t = Get-ScheduledTask -TaskName '{NAMA}' -TaskPath '{FOLDER}' -ErrorAction Stop;"
            "$i = $t | Get-ScheduledTaskInfo;"
            "'berikut=' + $i.NextRunTime; 'terakhir=' + $i.LastRunTime; 'hasil=' + $i.LastTaskResult; 'status=' + $t.State"
        )
    except (RuntimeError, OSError):  # OSError: bukan Windows (mis. rutin cloud Linux)
        return None
    return dict(b.split("=", 1) for b in out.splitlines() if "=" in b)
