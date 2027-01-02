# Audit rilis 9.0.0

Dua puluh pemeriksaan berikut berlaku untuk [cakupan yang disetujui](V9-DECISIONS.md). RG02 membedakan hasil baseline penuh dari syarat rilis yang disetujui. RG06, RG11 dan RG12 mengikuti batas yang sama. [Checklist](V9-CHECKLIST.csv) menyimpan hasil per kriteria. [Bukti pengujian](V9-TEST-RESULTS.md) memisahkan bukti layanan, lokal dan simulasi.

Hasil yang bergantung pada SHA ditetapkan melalui [kualifikasi GitHub Actions](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/workflows/qualify.yml) dan [catatan rilis final](https://github.com/rafaelvitoadrian/repo-guard-codex/releases/tag/v9.0.0). Periksa REVISION agar hasil kandidat tidak tertukar dengan hasil main.

## RG01 — Seluruh 25 Task telah diperiksa.

Semua tiket Jira dan implementasi dicocokkan dalam checklist.

## RG02 — Seluruh 50 kriteria ditinjau dan 38 kriteria wajib terverifikasi.

38/38 kriteria wajib lulus. Empat kriteria opsional lulus dan delapan ditunda sesuai keputusan pemilik. Total 42/50 terverifikasi.

## RG03 — Regression baseline v8 tetap berfungsi.

47 fitur, sepuluh pemeriksaan, 120 tes dan T1–T7 dari v8 dipertahankan.

## RG04 — Seluruh fitur baru memiliki pengujian.

163 tes wajib tanpa skip. Pengujian API simulasi dicatat terpisah.

## RG05 — Independent review selesai.

Review silang panel, sumber, antrean, bukti T1 dan Code Scanning. Temuan sebelumnya diperbaiki dan diuji ulang.

## RG06 — UI dan dashboard telah diuji.

Chromium, app-server dan terminal diuji. Validasi Desktop native opsional.

## RG07 — MCP dan plugin installation telah diuji.

Periksa plugin installed dan enabled, kanal MCP stdio serta versi CLI pada revisi rilis.

## RG08 — Patch generation dan verification telah diuji.

T1 Codex lulus dengan 10 sesi, dua regresi 1→0 dan rollback. Penolakan terpisah bersifat simulasi.

## RG09 — Privacy dan permission tests lulus.

Kontrol akses, redaksi, izin dan pencabutan serta isolasi lokal diuji.

## RG10 — CI/CD wajib berhasil.

Wajib ada kualifikasi berhasil di kandidat dan main serta pemeriksaan PR. Tahap yang dilewati bukan bukti.

## RG11 — Performance benchmark selesai sesuai cakupan.

Benchmark skala, antrean dan pemulihan tersedia. Perbandingan lintas produk dan tier API opsional.

## RG12 — Provider validation selesai sesuai cakupan.

Codex CLI telah diuji dengan layanan nyata. Adaptor API lain belum diuji dengan akun nyata.

## RG13 — Cross-platform testing selesai sesuai dukungan.

Wajib ada hasil Linux, Windows dan macOS pada SHA yang diperiksa.

## RG14 — Upgrade dan rollback berhasil.

Wajib ada hasil instalasi bersih, migrasi v8 dan rollback dengan jurnal tetap utuh.

## RG15 — Dokumentasi dan migration guide lengkap.

README, CHANGELOG, RILIS-V9 dan V9-MIGRATION menjelaskan instalasi, risiko dan rollback.

## RG16 — Version consistency terverifikasi.

Versi 9.0.0 pada dua manifest, CLI dan wheel diperiksa oleh paket serta tes platform.

## RG17 — Release artifacts terverifikasi.

Periksa ZIP dan wheel dari SHA yang sama, REVISION serta SHA256SUMS setelah unduh ulang.

## RG18 — Tidak ada blocking regression.

Semua tes wajib harus lulus tanpa skip dan tidak ada regresi penghambat terbuka.

## RG19 — Jira sesuai kondisi implementasi aktual.

Jira mencatat 19 Done dan 6 tiket opsional terbuka. Jangan menutup tiket yang belum terbukti.

## RG20 — Final release audit selesai.

Review akhir mencocokkan revisi, tag, paket, laporan CI, Jira dan keputusan cakupan. Publikasi hanya dari SHA main yang diuji.
