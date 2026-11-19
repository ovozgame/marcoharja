# Marcoharja — infrastruktur akun Threads

Akun Threads **Marcoharja** (@marcoharja9): warga melek data yang membela kepentingan rakyat. Membahas isu politik
apa pun yang sedang ramai, dengan bahasa sederhana dan sikap tegas. Tenang, lembut, cerdas, penuh statistik,
tidak radikal, tidak partisan. Gaya tulisannya natural seperti orang Threads asli (lihat `PERSONA.md`).
Semua lewat **Threads API resmi Meta** (bukan bot yang meniru klik), jadi aman dari pemblokiran karena otomasi ilegal.
Tidak memakai LLM lokal Anda (Ollama/Voz.AI): tulisan dibuat oleh Claude.

```
 AKTIF 24 JAM, LAPTOP MATI PUN JALAN (GitHub Actions, repo privat ovozgame/marcoharja)
 tiap 3 jam (07:07 10:07 13:07 16:07 19:07 22:07 01:07 04:07)
                                  -> terbitkan post terjadwal (stok harian 10:00), balas komentar pakai Claude,
                                     sembunyikan spam/SARA, perpanjang token 60 hari
 07:40 12:40 19:40               -> penulis cadangan: kalau laptop tidak posting di slot 07/12/19, Claude di cloud
                                     riset isu yang lagi ramai (web search) dan menulis 1 post
 (balasan & penulis cadangan butuh secret ANTHROPIC_API_KEY)

 SAAT LAPTOP & APLIKASI CLAUDE MENYALA
 07:00 12:00 19:00   Tugas Claude "Marcoharja: konten"      -> cari isu politik yang lagi ramai, cek fakta, tulis 1 post
 09:30 12:30 15:30   Tugas Claude "Marcoharja: interaksi"   -> balas komentar, draf statement untuk utas titipan
 18:30 21:30
 tiap 10 menit       Tugas Windows \Marcoharja\Penjadwal    -> sinkron data laptop <-> GitHub (git pull/push)
 kapan saja          Panel-Marcoharja.bat (127.0.0.1:3220)  -> ketik sendiri, setujui, balas manual, titip topik/utas
```

Data (antrian, komentar yang sudah ditangani, titipan) disimpan satu file per item di `data\` dan ikut repo GitHub,
jadi laptop dan cloud saling tahu. Token Threads hanya masuk repo dalam bentuk terenkripsi (`cloud\token.enc`);
kuncinya ada di `rahasia\kunci-cloud.txt` dan di secret GitHub `MARCO_KUNCI`.

### Menyalakan balasan komentar saat laptop mati
1. Buka **console.anthropic.com** → login → **Billing**: isi saldo (mis. $5) → **API Keys** → *Create Key*.
2. Simpan kuncinya ke file `D:\clawd\marcoharja\rahasia\anthropic.txt` (folder ini tidak ikut GitHub),
   lalu bilang ke Claude "pasang kunci anthropic" — atau isi sendiri di GitHub: repo **ovozgame/marcoharja** →
   Settings → Secrets and variables → Actions → *New repository secret* → nama `ANTHROPIC_API_KEY`.
3. Model: **Claude Haiku 5.5** (murah; bisa diganti lewat variabel repo `MARCO_MODEL`, mis. `claude-sonnet-5-5`).
   Biaya hanya saat ada komentar atau saat penulis cadangan bekerja.

## 1. Menyiapkan akun (sekali saja, ±20 menit)

### a. Akun Threads Marcoharja
1. Buat akun Instagram baru (mis. `marcoharja`), lalu buka aplikasi Threads dan masuk dengan akun itu.
2. Profil **publik** (wajib: izin API hanya bisa diperpanjang otomatis untuk profil publik).
3. Foto profil: `aset\foto-profil.png`. Bio: salin dari panel (tab *Akun & pengaturan*) — sudah menyebut
   tanpa menyebut AI (permintaan pemilik akun).

### b. Aplikasi Meta (untuk izin API)
1. Buka **developers.facebook.com**, login Facebook, daftar sebagai developer bila diminta.
2. **My Apps → Create App** → pilih use case **Access the Threads API** → nama mis. "Marcoharja Threads".
3. Menu kiri **Use cases → Access the Threads API → Customize/Permissions**: tekan **Add** pada
   `threads_content_publish`, `threads_read_replies`, `threads_manage_replies`, `threads_manage_insights`,
   `threads_manage_mentions`, `threads_keyword_search` (`threads_basic` sudah otomatis).
4. Masih di use case itu, bagian **Settings**:
   - *Redirect Callback URLs*: `https://localhost/`
   - *Uninstall Callback URL* dan *Delete Callback URL*: `https://localhost/`
   - Simpan, lalu catat **Threads app ID** dan **Threads app secret**.
5. **App roles → Roles → Add People → Threads Tester**: masukkan username Threads `marcoharja`.
   Lalu di aplikasi Threads (login sebagai marcoharja): **Pengaturan → Akun → Izin situs web → Undangan** → Terima.

### c. Hubungkan ke komputer ini
1. Klik dua kali **`Panel-Marcoharja.bat`** → tab **Akun & pengaturan**.
2. Isi App ID dan App Secret → **Buka halaman izin** → login sebagai marcoharja → **Izinkan**.
3. Browser pindah ke `https://localhost/?code=…` dan gagal dimuat — **itu normal**. Salin alamat lengkapnya,
   tempel di kolom "Alamat setelah menekan Izinkan" → **Hubungkan**.
   (Alternatif terminal: `marco login`.)
4. Cek: `marco cek` → harus tampil `Akun: @marcoharja`.

App Secret dan token tersimpan di `rahasia\` — jangan dibagikan. Token berlaku 60 hari dan diperpanjang otomatis.
Kalau suatu saat izin dicabut/kedaluwarsa, ulangi langkah c.

### d. (Opsional, nanti) App Review — supaya bisa menemukan utas orang lain
Selama aplikasi masih tahap pengembangan, semua fitur untuk akun Marcoharja sendiri sudah jalan (posting,
balas komentar, statistik). Dua hal butuh persetujuan Meta (*App Review*, advanced access):
- `threads_keyword_search` — mencari utas publik orang lain berdasarkan kata kunci (tanpa ini, pencarian hanya
  menemukan post Marcoharja sendiri).
- `threads_manage_mentions` — membaca mention dari akun selain tester.

Sebelum disetujui, tanggapan ke utas orang lain tetap bisa lewat **"Titip utas"** di panel: tempel link + isi
utasnya, Claude menulis draf, Anda tekan *Salin & buka utas* lalu tempel di Threads.
App Review butuh: aplikasi di-*publish*, URL kebijakan privasi, video singkat cara pakai, dan biasanya verifikasi
bisnis. Minta Claude membantu menyiapkannya kalau sudah siap.

## 2. Pemakaian sehari-hari
Cukup bilang ke Claude di chat, misalnya:
- "post sekarang soal X" → Claude riset dan menerbitkan
- "titip topik: anggaran pelantikan DPRD" → masuk titipan untuk konten berikutnya
- "tanggapi utas ini: <link>" → draf tanggapan untuk Anda setujui
- "mode setujui dulu" → konten otomatis menunggu persetujuan di panel
- "gimana performa Marcoharja minggu ini?" → `marco riwayat --statistik`

Atau buka **panel** (`Panel-Marcoharja.bat`):
| Tab | Isi |
|---|---|
| Tulis | Ketik sendiri (otomatis dipecah jadi utas bila > 500 karakter), terbitkan / jadwalkan / simpan draf; titip topik |
| Antrian | Konten otomatis yang menunggu persetujuan, draf, terjadwal, riwayat terbit; ubah teks, setujui, tolak |
| Komentar | Komentar yang belum dibalas (balas manual / abaikan / sembunyikan) + riwayat balasan otomatis |
| Tanggapan utas | Titip banyak link utas sekaligus (satu per baris); Claude menulis statement Marco; setujui; salin & tempel untuk utas tanpa izin API |
| Akun & pengaturan | Hubungkan akun, mode konten, label AI, balas otomatis, foto & bio |

## 3. Perintah terminal (`marco.bat` di folder ini)
| Perintah | Fungsi |
|---|---|
| `marco cek` | Status akun, token, antrian, kuota |
| `marco tulis "teks"` | Terbit sekarang (`--jadwal "2026-11-18 19:00"`, `--draf`, `--link URL`, `--topik X`) |
| `marco antrian` / `marco terbitkan ID` / `marco hapus ID` | Kelola antrian |
| `marco riwayat --statistik` | Post terbit + views/likes/balasan |
| `marco komentar` / `marco balas ID "teks"` / `marco sembunyikan ID` | Komentar |
| `marco titip "topik"` / `marco tanggapan-titip URL [URL ...]` | Titipan topik / utas |
| `marco jadwal pasang` / `marco jadwal hapus` | Penjadwal Windows |
| `marco bantuan` | Semua perintah |

## 4. Pengaturan (`pengaturan.json`)
| Kunci | Arti (bawaan) |
|---|---|
| `konten.mode` | `langsung` terbit otomatis, atau `setujui` menunggu tombol di panel |
| `konten.label_ai` | Label resmi Threads "dibuat dengan AI" di konten otomatis (`false`, dimatikan) |
| `konten.maks_otomatis_per_hari` | Batas konten otomatis per hari (4) |
| `konten.topik_bawaan` | Topik Threads bila tidak diisi ("Politik") |
| `balasan.otomatis` | Balas komentar otomatis (`true`) |
| `balasan.maks_per_orang_per_utas` | Supaya tidak terlihat seperti bot debat (2) |
| `balasan.maks_per_hari` | Batas balasan per hari (150) |
| `tanggapan.kata_kunci` | Kata kunci pencarian utas relevan |
| `tanggapan.sebutan_otomatis` | Balas otomatis bila di-mention (`true`) |
| `tanggapan.utas_lain_otomatis` | Kirim tanggapan ke utas orang lain tanpa persetujuan (`false`, disarankan tetap) |
| `tanggapan.maks_per_hari` | Batas tanggapan ke utas orang lain per hari (10) |

Jadwal tugas Claude diubah lewat menu **Scheduled** di aplikasi Claude, atau minta Claude di chat.

## 5. Etika & keamanan akun
- Atas permintaan pemilik akun, post dan bio tidak menyebut AI (label AI Threads dimatikan). Marco tidak pernah
  mengaku manusia atau membantah; pertanyaan "ini bot?" diabaikan.
- Membalas utas orang asing secara massal dan otomatis dianggap spam oleh Threads (akun bisa dibatasi). Karena itu
  tanggapan ke utas orang lain selalu lewat persetujuan Anda dan dibatasi 20/hari.
- Jangan pakai akun lain untuk me-like/me-repost Marcoharja (manipulasi engagement melanggar aturan Meta).
- Kritik kebijakan dengan data dan sumber; tuduhan pidana hanya bila ada status hukum resmi (UU ITE).
  Semua aturan ini ada di `PERSONA.md` dan dipakai Claude setiap kali menulis.
- Mode `setujui` disarankan beberapa hari pertama untuk melihat gaya tulisan sebelum dilepas otomatis penuh.

## 6. Kalau ada masalah
- Log harian: `log\`. Data: `data\antrian.json` (post), `data\interaksi.json` (komentar yang ditangani),
  `data\tanggapan.json`, `data\titipan.json`.
- "Token bermasalah" → ulangi langkah 1c.
- Post berstatus *gagal: proses terputus* → cek di Threads apakah sudah terbit; kalau belum, tekan
  *Setujui & terbitkan* di panel.
- Post yang sudah terbit dihapus/diedit langsung di aplikasi Threads.
