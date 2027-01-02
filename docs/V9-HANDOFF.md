# Melanjutkan Repo Guard v9

Branch `release/repo-guard-9-candidate`, [draft PR #4](https://github.com/rafaelvitoadrian/repo-guard-codex/pull/4), kandidat 9.0.0-rc.1. Perubahan terakhir pada alat kualifikasi `a9bd682a367c8a89bac3cdfaaac20b5067eac249`. Gunakan `git rev-parse HEAD` untuk SHA checkpoint dokumentasi. REVISION paket RC1 tetap db23c77. [HEAD branch](https://github.com/rafaelvitoadrian/repo-guard-codex/commits/release/repo-guard-9-candidate) dapat bertambah. main dan tag stabil v8.0.0 masih pada 7a8f59a.

- Selesai 19 Task, CSP-6, 8, 10–12, 14–17, 19, 21–23, 25, 27–31.
- Tersisa enam Task dengan label blocked, CSP-7, 9, 13, 18, 20 dan 24. Baca [tindakan tiap blocker](V9-BLOCKERS.md). CSP-5 dan CSP-26 selesai, empat Epic tetap terbuka.
- Sebanyak 42 dari 50 kriteria sudah terverifikasi. [Checklist](V9-CHECKLIST.csv) mencatat hasil kedua AC per Task. Lihat [gate](V9-RELEASE-GATES.md) dan [keputusan](V9-DECISIONS.md). Dilarang menerbitkan stable atau merge sebelum audit akhir.
- Regresi lokal 163 tes lulus, 0 gagal dan 0 dilewati. Sepuluh tes patch lulus setelah perbaikan. Percobaan awal CSP-17 gagal. Setelah login dan persetujuan baru, [profil penuh pada 504a644](V9-PATCH.md) lulus dalam 82,049 detik. RG08 terpenuhi, total 10/20. Ulangi pemeriksaan status setelah push checkpoint. Gunakan perintah di bawah untuk melihat run yang masih menunggu. Untuk setiap SHA kandidat, periksa job offline, fixture, transfer, paket, unduh ulang dan tiga platform. Workflow PR draft bisa melewati tahap model.

## Tindakan pertama saat melanjutkan

Periksa HEAD dan hasil CI untuk SHA aktual, lalu cocokkan komentar dan riwayat Jira dengan checklist sebelum mengubah status. Ambil seluruh halaman kedua kueri `project = CSP ORDER BY key ASC` dan `labels = "repo-guard" AND labels = "v9" ORDER BY key ASC`. Jangan menulis komentar kedua untuk bukti lama. Pertahankan perubahan lokal.

```bash
git status -sb
git remote -v
git fetch origin --tags
git log -1 --format='%H %s'
git branch -avv
gh pr view 4 --json state,isDraft,headRefOid,statusCheckRollup
gh run list --branch release/repo-guard-9-candidate --limit 12
gh release list
git tag --list 'v9*'
RG_BWRAP_TESTS=1 python3 -B -m unittest discover -s tests -v
python3 -B tests/qualification/platforms.py
```

Lanjutkan hanya tiket yang prasyaratnya baru terpenuhi. Jangan mengulang CSP-17. Kesepuluh sesi yang diizinkan telah digunakan. CSP-29 sudah diverifikasi melalui API Code Scanning pada cabang QA. [Matriks](V9-CI.md) mencatat perbedaan SARIF mentah dan hasil panel. Saat melanjutkan, sinkronkan cabang kandidat dengan git pull --ff-only bila bersih dan tertinggal. Periksa ketersediaan Codex Desktop untuk CSP-7 dan CSP-9. Bila akses tersedia, ikuti V9-BLOCKERS.md. Belum ada izin pemakaian API lain. Jangan meneruskan kode privat, mengulang izin v8 atau menurunkan persyaratan native. Jika tidak tersedia, dokumentasikan keputusan pemilik atas batas klien. Pengujian offline, migrasi dan pembuatan paket ada di [V9-TEST-RESULTS](V9-TEST-RESULTS.md) dan [V9-MIGRATION](V9-MIGRATION.md).
