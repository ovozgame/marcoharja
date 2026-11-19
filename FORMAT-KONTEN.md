# Format konten otomatis Marcoharja

Konten ditulis oleh Claude (tugas terjadwal "Marcoharja: konten") lalu dimasukkan dengan:

```
marco tambah-konten D:\clawd\marcoharja\kerja\konten-baru.json
```

File berisi satu objek JSON atau array objek:

```json
{
  "jenis": "berita",
  "teks": "Bagian pertama (maks 500 karakter). Ini yang tampil di beranda.",
  "lanjutan": ["Bagian ke-2 (opsional, dibalas berantai sebagai utas)", "Bagian ke-3 (opsional)"],
  "topik": "Efisiensi Anggaran",
  "link": "https://www.kompas.com/....",
  "sumber": [
    {"judul": "Judul berita", "url": "https://...", "media": "Kompas", "tanggal": "2026-11-17"}
  ],
  "catatan": "angka X dari paragraf 4; perbandingan UMP dari situs Kemnaker",
  "jadwal": "2026-11-17 19:00"
}
```

| Kolom | Wajib | Aturan |
|---|---|---|
| `jenis` | ya | `berita`, `hitung`, `apresiasi`, `tanya`, `jelaskan` (lihat PERSONA.md) |
| `teks` | ya | ≤ 500 karakter (emoji dihitung sesuai byte UTF-8). Tanpa `#`. Maks 2 emoji untuk seluruh utas. |
| `lanjutan` | tidak | Daftar teks, masing-masing ≤ 500. Total maks 6 bagian. Pakai hanya jika memang perlu. |
| `topik` | tidak | Topik Threads, ≤ 50 karakter, tanpa titik dan `&`. Bawaan: "Politik". |
| `link` | tidak | Satu URL yang ditampilkan sebagai kartu pratinjau (biasanya sumber utama). |
| `sumber` | ya* | Halaman yang benar-benar dibuka saat riset. *Boleh kosong hanya untuk `tanya`. |
| `catatan` | tidak | Catatan verifikasi untuk pemilik akun (tidak diterbitkan). |
| `polling` | tidak | Daftar 2-4 pilihan polling, masing-masing 1-25 karakter. Hanya di bagian pertama. Kalau ada polling, kartu `link` tidak dipasang (aturan Threads). Cocok untuk `tanya`, sesekali `berita`. |
| `jadwal` | tidak | Waktu WIB `YYYY-MM-DD HH:MM`. Kosong = terbit sekarang (mode langsung). |

Sistem juga menolak teks yang terdengar seperti AI: tanda pisah panjang (— –), frasa template
("mari kita", "tidak hanya", "kesimpulannya", "usul:", dll.), daftar berpoin/bernomor, dan teks tebal.
Lihat PERSONA.md bagian "Gaya Threads". Bagian lanjutan tidak perlu diberi nomor (1/3): Threads menampilkannya sendiri.

Sistem menolak konten yang melanggar aturan di atas, dan membatasi konten otomatis per hari
(`konten.maks_otomatis_per_hari` di `pengaturan.json`, bawaan 4).

Mode (`konten.mode`, bisa diubah di panel): `langsung` = langsung terbit; `setujui` = masuk Antrian dan
menunggu tombol "Setujui & terbitkan". Label AI Threads dimatikan (`konten.label_ai: false`).
Jangan pernah menyebut AI di teks.
