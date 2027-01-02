# Verifikasi independen dan skala antrean v9

## Protokol CSP-23 ditetapkan sebelum pengukuran

Pada Linux, jalankan satu jurnal sintetis berisi 200 identitas dan 50 duplikat. Dua batch masing-masing 100 entri mengikuti batas CLI. Proses impor, antrean, pengendalian, penyimpanan dan ekspor memakai implementasi kandidat. Hanya jawaban penyedia yang sintetis. Setiap panggilan berhasil melaporkan 12 token input (termasuk 5 cache) dan 3 output. Tiga peninjau per entri, empat slot. Hasil yang diharapkan berselang-seling antara verified dan unsupported.

- Batalkan pada empat worker aktif. Worker yang berjalan boleh selesai. Semua entri tetap menunggu sampai suara lengkap. Syarat maksimal 1,5 detik hingga worker berhenti dan 8 detik hingga jurnal batal tersimpan.
- Lanjutkan batch pertama dengan suara sukses yang sudah ada. Simulasikan satu kegagalan pada batch kedua. Tepat satu temuan tetap menunggu. Ulangi hanya suara yang gagal. Tolak suara ganda dalam satu panel.
- Syarat 600 sesi sukses unik, satu upaya gagal tanpa sesi, tanpa menjalankan ulang suara yang selesai, paralelisme tepat empat pada puncak dan nol perbedaan keputusan di empat format ekspor. Waktu dinding maksimum 180 detik, RSS proses Python maksimum 512 MiB. Hasil tidak mewakili latensi penyedia eksternal.

## Hasil independen LOCAL dan SIMULATED

Kandidat 9.0.0-rc.1 pada `fbc3027f2d6b81fdaac37f6009a54c979b30b913`, Linux 6.18.64 x86_64, Python 3.12.14, Git 2.56.1. Revisi dataset antrean `0ed8f17108416ae55299f41d54cbc0718d92cffb`. Reproduksi dari checkout kandidat yang memuat skrip pengukuran, dengan argumen berupa checkout sumber yang hendak diukur

```bash
python3 -IB tests/qualification/queue_v9.py .
python3 -IB tests/qualification/scale.py .
python3 -IB tests/qualification/scale.py ../base
python3 -B -m unittest discover -s tests -p test_organization.py -v
python3 -B tests/qualification/platforms.py
```

`../base` adalah checkout terpisah tag v8.0.0. Pengukuran antrean menghitung waktu batch dari persiapan argumen hingga ekspor akhir. Awal dan akhir antrean pada tabel berarti waktu mulai worker pertama dan terakhir sejak awal batch.

| Tahap | Panggilan | Awal (detik) | Akhir (detik) | Durasi batch (detik) |
|---|---:|---:|---:|---:|
| Pembatalan | 4 | 0,5407 | 0,5459 | 1,0993 |
| Resume | 296 | 1,3838 | 7,8186 | 9,4298 |
| Satu suara gagal | 300 | 1,5714 | 14,8639 | 17,1066 |
| Pulihkan suara tersebut | 1 | 2,5711 | 2,5711 | 4,8584 |

Empat worker aktif saat pembatalan. Terhitung dari selesainya penulisan perintah batal, worker terakhir selesai 19,3 ms kemudian dan checkpoint tersedia pada 552,8 ms. Ini termasuk pekerjaan sintetis 10 ms yang diizinkan selesai. Proses tidak memutus paksa permintaan aktif.

Semua ambang terpenuhi. Waktu dinding 33,2098 detik, CPU proses Python 30,0117 detik, RSS puncak 44.684 KiB. Sebanyak 601 upaya menghasilkan 600 sesi sukses unik dan satu kegagalan yang dipulihkan. Hanya satu entri menunggu sesudah kegagalan. Pengulangan ID sesi dalam satu panel menghasilkan needs-review. Dua ratus entri tetap utuh dengan tepat 100 verified dan 100 unsupported di JSON, JSONL, Markdown serta SARIF. Sebanyak 9.000 token sintetis mencakup 3.000 token cache. Biaya tidak diketahui. Tidak ada penggunaan model nyata.

## Tinjauan lintas tugas

**CSP-12 dan CSP-16.** Pemeriksaan menunjukkan tautan awal berpotensi membuka revisi terbaru sesudah sinkronisasi berikutnya. Setelah perbaikan, detail memeriksa ID jurnal dan identitas sumber bersama hak akses. Empat tes organisasi lulus. Pemeriksaan tambahan dengan 100 proyek sintetis menampilkan 100 kartu untuk pengelola dan satu untuk pembaca terbatas. Referensi detail revisi lama tetap membuka data yang dipilih. Permintaan langsung untuk proyek lain tidak memberikan hitungan atau revisi. Penghapusan, kedaluwarsa, penonaktifan metrik, status gagal, durasi, token serta sinkronisasi berulang dicakup tes. Server WSGI tepercaya wajib memasok REMOTE_USER. Autentikasi organisasi produksi dan penjadwalan pemeliharaan database tetap tanggung jawab operator.

**CSP-13.** Dokumentasi memisahkan ekspor SARIF lokal, GitHub Code Scanning dan Hosted Claude Security. Impor lokal tidak mengautentikasi sumber. Belum ada bukti konektor Hosted yang disetujui organisasi. Status tetap terblokir.

**CSP-24.** Acuan T1–T7 dan protokol perbandingan tercatat. `compare.py` menolak perbedaan revisi, hash masukan, kasus atau mode. Jumlah putusan yang sama hanya menunjukkan kesepakatan dan tidak mengukur kebenaran. Hitung kesalahan terhadap jawaban manusia yang relevan setelah tersedia dua putaran resmi per produk. Tidak ada klaim akurasi, biaya atau kesetaraan lintas produk.

**CSP-25.** Codex CLI 0.172.0-alpha.2 di Linux menunjukkan plugin installed dan enabled pada empat langkah, v8, upgrade RC, rollback v8 dan RC dalam profil Codex baru. Pengujian mencakup CLI, pembacaan jurnal lama, impor, dashboard menu dan ekspor. Codex memperingatkan bahwa alias PATH tidak dibuat dalam profil sementara. Skrip memanggil CLI plugin terpasang melalui Python. Bukti di sini tidak mencakup alias shell atau desktop native. macOS dan Windows memerlukan hasil job masing-masing.

### CSP-22 · Pemutaran ulang independen skala repositori

Revisi sintetis `bf4eabbb441de37e4be04ea7735a478a44075af2`, SHA-256 gabungan masukan `3de5f9953959a39a0873a84e6b3029fcaa9d96b9dd65967d42c74e43c07a343d`. Ambang yang digunakan adalah [protokol awal](V9-BENCHMARK.md).

| Alat | Startup (detik) | Resume (detik) | Dinding (detik) | CPU anak (detik) | RSS anak maks (KiB) |
|---|---:|---:|---:|---:|---:|
| 7a8f59a v8 | 0,2837 | 4,2370 | 5,4618 | 5,7910 | 23.484 |
| fbc3027 RC | 0,4276 | 4,0155 | 5,3077 | 5,0468 | 23.480 |

Keduanya lulus pada 10.000 berkas tambahan dan menemukan 400/400 lokasi, 100 duplikat serta status needs-review identik di empat ekspor. Perubahan input saat jeda ditolak dan resume berhasil sesudah pemulihan. Tanpa sesi atau token model. Startup RC lebih lambat 0,1439 detik pada putaran ini. Perubahan total kecil dan tidak bisa digeneralisasi dari satu putaran pada mesin yang dipakai bersama.

## CSP-25 · Bukti CI lintas OS

[Workflow 53178611494](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53178611494) pada c2f09f0 melengkapi pemeriksaan lokal. Codex CLI 0.172.0-alpha.2 menjalankan empat langkah instalasi per OS dengan status installed dan enabled. Triase, dashboard menu, ekspor dan pembacaan jurnal lama lulus. Tampilan curses memerlukan terminal yang kompatibel. Windows menggunakan CLI Python dan menu, tanpa launcher POSIX. Bubblewrap dan sealed hanya pada Linux yang memenuhi syarat.

| Runner | Python | Git | Job |
|---|---|---|---|
| Ubuntu 22.04, kernel 6.8.0-1077-azure | 3.10.12 | 2.56.1 | [Lulus](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53178611494/job/164676932598) |
| macOS 26.7.3 arm64 | 3.15.3 | 2.56.1 | [Lulus](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53178611494/job/164676932703) |
| Windows Server 2025 10.0.26100 | 3.12.10 | 2.56.1.windows.2 | [Lulus](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53178611494/job/164676932743) |
