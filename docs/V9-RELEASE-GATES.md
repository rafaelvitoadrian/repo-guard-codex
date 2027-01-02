# Pemeriksaan akhir v9

10 dari 20 pemeriksaan didukung bukti saat checkpoint kandidat. Gate terbuka tetap wajib. Angka ini tidak mengizinkan rilis stabil.

- [x] RG01 — Seluruh 25 Task telah diperiksa.
  Jira, implementasi dan dua kriteria per tiket telah dicocokkan di V9-CHECKLIST.csv.

- [ ] RG02 — Seluruh 50 acceptance criteria telah diverifikasi.
  42/50. Masih ada 8 kriteria yang memerlukan bukti eksternal.

- [x] RG03 — Regression baseline v8 tetap berfungsi.
  120 nama tes acuan dipertahankan, termasuk T1–T7. Lihat V9-TEST-RESULTS.md.

- [x] RG04 — Seluruh fitur baru memiliki pengujian.
  Jalur baru memiliki uji otomatis. Bukti dengan provider sintetis dipisahkan dari validasi nyata.

- [x] RG05 — Independent review selesai.
  Review silang panel, sumber, model, CI dan skala di V9-REVIEW-*.md. Temuan antrean ditinjau ulang pada 6160137.

- [ ] RG06 — UI dan dashboard telah diuji.
  Chromium dan terminal lulus. Validasi native CSP-7 dan CSP-9 masih diperlukan.

- [x] RG07 — MCP dan plugin installation telah diuji.
  Codex app-server memuat skill dan MCP. Plugin installed dan enabled diuji di tiga OS.

- [x] RG08 — Patch generation dan verification telah diuji.
  [CSP-17 pada 504a644](V9-PATCH.md) lulus dengan sepuluh sesi nyata, dua regresi 1→0, rollback dan deteksi manipulasi. Uji terpisah menahan paket yang ditolak secara sintetis.

- [x] RG09 — Privacy dan permission tests lulus.
  Uji otorisasi dashboard, redaksi, pencabutan, variabel dan isolasi lokal lulus.

- [ ] RG10 — CI/CD wajib berhasil.
  Periksa HEAD persis sebelum rilis, termasuk workflow setelah merge ke main. Kualifikasi RC terdahulu tidak menggantikan bukti itu.

- [ ] RG11 — Performance benchmark selesai sesuai cakupan.
  Uji skala dan antrean lulus. Perbandingan dua produk dan mode layanan nyata masih terbuka.

- [ ] RG12 — Provider validation selesai sesuai cakupan.
  CSP-18 dan CSP-20 belum memiliki bukti provider nyata pada v9.

- [x] RG13 — Cross-platform testing selesai sesuai dukungan.
  Linux, macOS dan Windows lulus pada c2f09f0 dan f41e167. Lihat V9-REVIEW-SCALE.md.

- [x] RG14 — Upgrade dan rollback berhasil.
  Instalasi bersih, pembaruan dan pemulihan profil sementara berhasil. Jurnal v8 tetap utuh.

- [ ] RG15 — Dokumentasi dan migration guide lengkap.
  Panduan migrasi kandidat tersedia. Catatan stable masih menunggu bukti eksternal.

- [ ] RG16 — Version consistency terverifikasi.
  Manifest kandidat sesuai 9.0.0-rc.1 dan 9.0.0rc1. Manifest stable 9.0.0 belum ditetapkan.

- [ ] RG17 — Release artifacts terverifikasi.
  Paket RC diverifikasi terpisah dari aset stable yang belum dibangun.

- [ ] RG18 — Tidak ada blocking regression.
  Belum ada regresi terbuka yang diketahui. Audit ulang pada revisi lengkap setelah uji eksternal.

- [x] RG19 — Jira sesuai kondisi implementasi aktual.
  Seluruh Task memiliki komentar bukti. 19 Done dan 6 In Progress berlabel blocked pada 2 Januari UTC.

- [ ] RG20 — Final release audit selesai.
  Audit stabil menunggu seluruh bukti dan keputusan cakupan resmi.
