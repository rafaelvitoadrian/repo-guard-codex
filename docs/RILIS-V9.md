# Repo Guard Codex 9.0.0

Codex adalah penyedia utama. Mulai dengan laporan JSON atau SARIF yang sudah tersedia. Triase lokal tidak memerlukan login. Buka pratinjau sebelum memberikan izin pengiriman data ke model. Tidak ada pencarian kerentanan otonom.

[Paket resmi](https://github.com/rafaelvitoadrian/repo-guard-codex/releases/tag/v9.0.0) · [Instalasi, pembaruan dan rollback](V9-MIGRATION.md) · [Riwayat perubahan](../CHANGELOG.md)

## Perubahan dari v8

- Panel MCP menampilkan peta beralias dan progres dari jurnal. Pengingat lokal perlu persetujuan pengguna.
- Dashboard mengelompokkan repositori dengan kontrol akses. Metrik organisasi dan sumber deployment harus diaktifkan secara eksplisit. Tinjau izin sebelum berbagi.
- Anggaran model membedakan biaya estimasi dari biaya aktual. Penolakan autentikasi atau kuota menghentikan antrean baru. Otomatisasi CI yang menggunakan API memerlukan konfigurasi serta izin terpisah.
- Pemicu manual dan terjadwal memakai prioritas ambang yang konsisten. Laporan lokal mempertahankan alasan triase. Gunakan keluaran panel yang sudah disaring untuk Code Scanning.

## Cakupan yang disetujui

Dari 25 tugas, 19 tugas wajib memenuhi 38 dari 38 kriteria. Enam tugas opsional memiliki empat kriteria terverifikasi dan delapan tertunda. Total historis 42/50. [Daftar per tugas](V9-CHECKLIST.csv) mempertahankan setiap kriteria.

| Area | Batas validasi |
|---|---|
| CSP-7 dan CSP-9 | Panel MCP diuji di Chromium dan app-server. Tampilan serta persistensi setelan Codex Desktop native belum diuji. Gunakan `repo-guard dashboard --follow` sebagai alternatif. |
| CSP-13 dan CSP-24 | Impor SARIF lokal tersedia. Konektor Hosted Claude Security dan perbandingan akurasi dua produk belum divalidasi. |
| CSP-18 dan CSP-20 | Layanan prioritas dan adaptor selain Codex diuji dengan simulasi. Kecepatan, biaya dan operasi akun eksternal belum dikonfirmasi. |

## Bukti

- [Patch T1](V9-PATCH.md) menggunakan laporan sintetis dan Codex nyata. Sepuluh sesi, 150.558 token termasuk nol cache, 82,049 detik. Nama model persis dan biaya tidak dilaporkan. Tes gagal sebelum dan lulus sesudah perubahan pada dua tahap. Penolakan diuji terpisah dengan respons simulasi. Upaya terdahulu gagal saat triase tanpa data pemakaian.
- [Pengukuran](V9-BENCHMARK.md) dan [uji antrean](V9-REVIEW-SCALE.md) memakai data sintetis. Hasil satu kasus tidak membuktikan akurasi umum.
- [Code Scanning](V9-CI.md) menghasilkan lima nomor alert yang sama pada dua pengiriman. Analisis penutup menunjukkan nol alert QA terbuka.
- [Kualifikasi](V9-RELEASE-GATES.md) dan [hasil tes](V9-TEST-RESULTS.md) memisahkan pengujian nyata, simulasi, dan validasi per revisi. Gunakan REVISION dan SHA256SUMS.txt dari rilis untuk memeriksa asal paket.
