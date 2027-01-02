# Bukti pengujian 9.0.0

[Hasil kualifikasi](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/workflows/qualify.yml) harus diperiksa sesuai SHA. Rangkaian 163 tes, instalasi di tiga OS, pengujian paket serta verifikasi arsip dijalankan ulang pada cabang kandidat dan main. Tautan run final tersedia pada [rilis GitHub](https://github.com/rafaelvitoadrian/repo-guard-codex/releases/tag/v9.0.0). Enam [tugas opsional](V9-BLOCKERS.md) tetap tercatat terpisah.

## Riwayat bukti kandidat dan prarilis

## Regresi dan integrasi

- **LOCAL**, v8.0.0 di 7a8f59a. 118 dari 120 lulus, dua pengujian Bubblewrap dilewati pada putaran awal tanpa opt-in. Kedua pengujian kemudian lulus dengan RG_BWRAP_TESTS=1. Acuan checklist-v8.csv, acuan-v8.csv dan codex-v8.json dipertahankan.
- **CI**, [c2f09f0](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53178611494). 154 tes lulus tanpa skip pada Ubuntu. Job fixture dan transfer SARIF berhasil. Paket dari 46 modul diperiksa, dipasang, diunduh ulang dan lolos pemeriksaan revisi, integritas ZIP, wheel serta SHA-256. [Matriks tiga OS](V9-REVIEW-SCALE.md) mencatat versi alat dan hasil instalasi. Workflow PR menjalankan kebijakan draft. Tahap yang dilewati tidak dihitung sebagai bukti.
- **LOCAL**, [panel](V9-REVIEW-PANEL-SOURCES.md). Codex app-server, plugin, MCP, Chromium, terminal, privasi dan sumber. Uji ulang lulus sesudah koreksi iframe yang sudah dilepas, label peralihan model dan pemeriksaan izin ekspor. [Dashboard](V9-DASHBOARD.md) dua repositori, keyboard dan kontrol akses lulus. Uji browser membolehkan query kosong setelah reset.
- **LOCAL dan SIMULATED**, [patch T1](V9-PATCH.md). Satu paket sintetis disetujui, dua pasang tes sebelum dan sesudah 1→0, rollback dan perlindungan indeks lulus. Satu skenario penolakan tidak menghasilkan paket. Sampel tidak cukup untuk menyimpulkan tingkat keberhasilan model. [Review model dan CI](V9-REVIEW-MODEL-CI.md) mencatat perbaikan saldo dan respons sintetis.
- **BLOCKED**, [akses eksternal](V9-BLOCKERS.md). Kualifikasi awal dilakukan tanpa inferensi. Lihat hasil CSP-17 di bawah untuk percobaan sesudah publikasi. Tidak ada tagihan resmi v9 yang dapat direkonsiliasi. 252.279 token acuan v8 tidak digunakan ulang.
- [Skala dan konsistensi](V9-BENCHMARK.md) termasuk perbandingan dua revisi serta [uji pembatalan](V9-REVIEW-SCALE.md). Rangkaian yang diulang tidak ditambahkan ke jumlah tes unik.

## Reproduksi Linux

Gunakan Python dengan cvss==3.6 dan anthropic==2.25.0 seperti workflow kualifikasi, Git, bubblewrap, Codex CLI, pexpect, Chromium dan Playwright. Gunakan checkout bersih dengan tag v7.0.0 dan v8.0.0. Semua perintah berikut tanpa kuota inferensi.

```bash
RG_BWRAP_TESTS=1 python3 -B -m unittest discover -s tests -v
bash tests/action.sh
bash tests/isolation.sh
bash tests/smoke.sh
bash tests/upgrade.sh
python3 -B tests/qualification/platforms.py
python3 -B tests/qualification/terminal_follow.py
python3 -B tests/qualification/panel_host.py --screenshot ../panel.png
python3 -B tests/qualification/dashboard.py ..
python3 -IB tests/qualification/scale.py .
python3 -IB tests/qualification/queue_v9.py .
bash tests/qualification/package.sh ../paket-baru
```

## Putaran lanjutan 2 Januari UTC

- Sebelum perbaikan kunci Windows, LOCAL 156/156 dalam 195,258 detik, 0 gagal dan 0 dilewati. [Seluruh delapan job CI f41e167](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53179197799) berhasil. Pemeriksaan AST independen mencocokkan 120 nama tes lama. Dua uji aritmetika CSP-24 tidak membuktikan akurasi produk.
- CSP-14 dan CSP-25 pada 2601161. Kunci ditutup sebelum penghapusan. Dua uji sumber lulus lokal. [CI](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53242271878) menambahkan persetujuan dan pencabutan berkas pada instalasi kandidat.
- CSP-17 pada 6160137. Reviewer terpisah mereproduksi cacat penghentian, lalu memeriksa kembali enam tes patch, 12 skenario penolakan sintetis dan kesamaan 46 modul wheel dengan ZIP. Hasil sesuai untuk kandidat. Semua panggilan provider pada tes ini sintetis. Tiga regresi baru meningkatkan jumlah tes wajib ke 159. Workflow menolak tes gagal dan skip. Lihat [kualifikasi berdasarkan SHA](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/workflows/qualify.yml?query=branch%3Arelease%2Frepo-guard-9-candidate) untuk hasil putaran terbaru.
- **LOCAL 6160137**, 159 lulus dalam 177,253 detik dengan RG_BWRAP_TESTS=1, 0 gagal dan 0 dilewati. Perbandingan nama kelas dan metode melalui AST mengonfirmasi 120 tes v8 masih ada, 39 tes tambahan. Ruff E9 dan F serta git diff --check lulus. Pengulangan lokal dan CI menghitung rangkaian yang sama.

## CSP-17 sesudah prarilis

- **REAL · gagal** pada db23c77. [Jurnal ringkas](V9-CSP-17-REAL.json) berisi satu sesi tanpa respons berhasil, durasi total 2,196 detik. Penulisan patch tidak dimulai. Token, cache dan biaya tidak dilaporkan. Hasil pembacaan batas akun terpisah adalah HTTP 401. Tidak ada retry.
- **SIMULATED · lulus** pada db23c77. [Penolakan](V9-CSP-17-SIMULATED.json) menahan paket, menjaga berkas dan indeks. Lihat [hasil per kriteria](V9-PATCH.md).
- **LOCAL** selama perbaikan. Regresi 163 lulus dalam 137,081 detik dengan RG_BWRAP_TESTS=1 tanpa kegagalan atau skip. Sepuluh tes patch, termasuk empat tes baru, lulus lagi setelah koreksi akhir a9bd682. Ruff dan git diff --check lulus. Validasi CI pada HEAD mencakup seluruh rangkaian.
- **Review independen** mengidentifikasi risiko total nol atau kedaluwarsa jika eksekusi terputus, salah klasifikasi kode HTTP, dan pemakaian persentase tanpa izin eksplisit. Pengujian sekarang mencakup panel belum lengkap, penolakan akun tanpa inferensi, batas individu dan kontrol pengeluaran. Tidak ada identitas akun atau pesan mentah pada hasil.

## CSP-17 setelah autentikasi dipulihkan

- **REAL · lulus** pada [504a644](https://github.com/rafaelvitoadrian/repo-guard-codex/commit/504a64403ccebe058e96e38e72f2aefd3c22279e). Satu persetujuan baru, 10 sesi independen, 150.558 token, 82,049 detik. Tidak ada retry. AC1 dan AC2 serta RG08 terverifikasi. [Rincian per tahap](V9-PATCH.md) dan [jurnal](V9-CSP-17-REAL-2.json).
- **LOCAL**. Penerapan, pengujian sebelum dan sesudah pada dua tahap, pembalikan, integritas indeks dan penolakan berkas yang diubah lulus. **SIMULATED**. Skenario reject terpisah menahan paket pada revisi yang sama. Token sintetis tidak dicampur dengan metrik nyata.
- **CI**. [Kualifikasi 504a644](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53250840522) meluluskan 8 job, 163 tes dalam 96,960 detik, tanpa kegagalan atau skip pada suite regresi. Pengujian model dilakukan terpisah dari CI.

## CSP-29 · GitHub Code Scanning

**REAL / CI** pada cabang QA dengan eksportir 4d65342 dan laporan sintetis. [Analisis awal](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53273415697) dan [pengulangan](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53273520519) menunjukkan lima alert terbuka dengan nomor identik, termasuk satu hasil dengan suppression accepted. [Penutupan kategori QA dan verifikasi laporan](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53273598887) mencatat nol alert QA terbuka dan lima pemeriksaan laporan berhasil. [Matriks](V9-CI.md) memisahkan observasi API, laporan lokal, impor ulang serta penyaringan panel. Tidak ada panggilan model. Pengujian ini tidak menambah jumlah tes regresi.
