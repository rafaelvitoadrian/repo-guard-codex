# Handoff Repo Guard 9.0.0

[PR #4](https://github.com/rafaelvitoadrian/repo-guard-codex/pull/4) dari `release/repo-guard-9-candidate` ke `main`. Acuan v8.0.0 pada 7a8f59a, prarilis v9.0.0-rc.1 pada db23c77, bukti T1 pada 504a644 dan bukti Code Scanning pada 9a119d0. Untuk revisi stabil gunakan commit yang ditunjuk tag `v9.0.0` dan REVISION. Catatan rilis dan log GitHub Actions menyimpan SHA serta hasil final yang baru tersedia setelah merge.

- Selesai 19 Task, CSP-6, 8, 10–12, 14–17, 19, 21–23, 25 dan 27–31. CSP-5 dan CSP-26 selesai.
- Enam Task opsional masih terbuka dan memerlukan akses eksternal. [Prasyarat](V9-BLOCKERS.md) untuk CSP-7, 9, 13, 18, 20, 24. Jangan menjalankan inferensi berbayar tanpa izin baru.
- [Checklist](V9-CHECKLIST.csv) mencatat 38/38 kriteria wajib dan 4/12 opsional. [Audit](V9-RELEASE-GATES.md) berlaku untuk cakupan Codex yang disetujui. Pengujian regresi wajib 163 tes tanpa kegagalan atau skip. Upaya T1 awal gagal, percobaan berikutnya dengan izin baru berhasil. Jangan mengulangnya.

## Pemeriksaan saat melanjutkan

Cocokkan status GitHub dengan Jira melalui `project = CSP ORDER BY key ASC` dan `labels = "repo-guard" AND labels = "v9" ORDER BY key ASC`. Jika tag atau aset belum ada, cek status publikasi dan draf terlebih dahulu. Jangan mengulang rilis atau mengubah tag yang sudah ada. Pertahankan perubahan lokal pengguna.

```bash
git status -sb
git fetch origin --tags
git log -1 --format='%H %s'
gh pr view 4 --json state,headRefOid,mergeCommit,statusCheckRollup
gh run list --branch main --limit 8
gh release view v9.0.0 --json isDraft,isPrerelease,assets,url
git rev-parse 'v9.0.0^{commit}'
```

Periksa [instalasi](V9-MIGRATION.md) dan [hasil tes](V9-TEST-RESULTS.md). Lanjutkan hanya tugas yang prasyaratnya sudah tersedia.
