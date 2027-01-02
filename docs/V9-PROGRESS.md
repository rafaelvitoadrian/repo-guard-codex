# Repo Guard 9.0.0-rc.1 · 2 Januari 2027 UTC

Kandidat pengujian pada [PR #4](https://github.com/rafaelvitoadrian/repo-guard-codex/pull/4). Versi stabil masih v8.0.0 pada 7a8f59a. Validasi patch CSP-17 lulus setelah pemulihan akses dan persetujuan baru. Jangan menggabungkan atau menerbitkan v9.0.0 selama ada kriteria dan gate terbuka.

| Epic | Selesai | Terblokir | Kriteria terverifikasi | Bukti |
|---|---:|---:|---:|---|
| CSP-1 · Antarmuka | 4 | 2 | 9/12 | [Panel](V9-REVIEW-PANEL-SOURCES.md) |
| CSP-3 · Dashboard | 4 | 1 | 9/10 | [Dashboard](V9-DASHBOARD.md), [sumber](V9-SOURCES.md) |
| CSP-5 · Patch | 1 | 0 | 2/2 | [T1](V9-PATCH.md) |
| CSP-4 · Model | 2 | 2 | 6/8 | [Matriks](V9-MODEL.md) |
| CSP-2 · Benchmark | 3 | 1 | 6/8 | [Pengukuran](V9-REVIEW-SCALE.md) |
| CSP-26 · CI | 5 | 0 | 10/10 | [Kontrak](V9-CI.md), [review](V9-REVIEW-MODEL-CI.md) |
| **Total** | **19** | **6** | **42/50** | [Checklist](V9-CHECKLIST.csv) |

Jira memiliki 19 Task Done dan enam In Progress berlabel blocked. Epic CSP-5 dan CSP-26 selesai, empat Epic masih terbuka. Ke-25 Task memiliki komentar bukti. Tidak ada subtask atau perluasan baseline. Verifikasi melalui kueri proyek dan label tanggal 2 Januari. Kolom Commit di CSV menunjuk revisi implementasi atau bukti yang dapat ditelusuri. Setiap baris mempertahankan kedua kriteria Jira asli.

## Riwayat verifikasi

1. [Acuan 7a8f59a](RILIS-V8.md) dan [protokol 1aec642](V9-BENCHMARK.md). Semua ID v8 dan T1–T7 dipertahankan.
2. Integrasi panel, pengingat, aktivasi eksplisit, dashboard, sumber dan CI. [Kualifikasi c2f09f0](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53178611494) meliputi 154 tes, tiga sistem dan pengunduhan ulang paket.
3. [Kualifikasi f41e167](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53179197799) mencakup 156 tes, perbandingan dengan acuan manusia dan migrasi. Tidak ada perbandingan nyata dua produk.
4. 2601161 memperbaiki pelepasan kunci di Windows. 6160137 menghentikan antrean saat autentikasi, izin atau kuota ditolak. Lihat [hasil tes](V9-TEST-RESULTS.md) dan [instruksi melanjutkan](V9-HANDOFF.md).
5. [Prarilis RC1](https://github.com/rafaelvitoadrian/repo-guard-codex/releases/tag/v9.0.0-rc.1) diterbitkan pada db23c77. [Delapan job](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53242849083) lulus dan [aset terverifikasi](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53243250084).
6. [CSP-17](V9-PATCH.md) berhenti saat triase pada sesi nyata pertama. Pembacaan batas akun mendapat HTTP 401. Pemeriksaan akses sebelum inferensi dan perbaikan pencatatan tersedia pada cabang kandidat sejak a9bd682. Aset RC1 tidak diubah.
7. Percobaan baru yang disetujui pada 504a644 lulus. Sepuluh sesi Codex nyata, 150.558 token, 82,049 detik, dua regresi 1→0 dan rollback. Penolakan terpisah diuji secara sintetis. [Bukti](V9-PATCH.md).
8. [CSP-29](V9-CI.md#csp-29--keterlihatan-triase) lulus pada layanan Code Scanning melalui GitHub Actions. Dua analisis QA menghasilkan lima nomor alert yang sama. Analisis penutup menyisakan nol alert QA terbuka.

[Gate](V9-RELEASE-GATES.md) dengan bukti pada checkpoint ini berjumlah 10/20. Verifikasi ulang semua gate pada calon revisi stabil. Perbedaan yang masih terbuka tidak dikecualikan melalui keputusan teknis tim.
