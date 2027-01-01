# Bukti pengujian 9.0.0-rc.1

## Regresi dan integrasi

- **LOCAL**, v8.0.0 di 7a8f59a. 118 dari 120 lulus, dua pengujian Bubblewrap dilewati pada putaran awal tanpa opt-in. Kedua pengujian kemudian lulus dengan RG_BWRAP_TESTS=1. Acuan checklist-v8.csv, acuan-v8.csv dan codex-v8.json dipertahankan.
- **CI**, [c2f09f0](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53178611494). 154 tes lulus tanpa skip pada Ubuntu. Job fixture dan transfer SARIF berhasil. Paket dari 46 modul diperiksa, dipasang, diunduh ulang dan lolos pemeriksaan revisi, integritas ZIP, wheel serta SHA-256. [Matriks tiga OS](V9-REVIEW-SCALE.md) mencatat versi alat dan hasil instalasi. Workflow PR menjalankan kebijakan draft. Tahap yang dilewati tidak dihitung sebagai bukti.
- **LOCAL**, [panel](V9-REVIEW-PANEL-SOURCES.md). Codex app-server, plugin, MCP, Chromium, terminal, privasi dan sumber. Uji ulang lulus sesudah koreksi iframe yang sudah dilepas, label peralihan model dan pemeriksaan izin ekspor. [Dashboard](V9-DASHBOARD.md) dua repositori, keyboard dan kontrol akses lulus. Uji browser membolehkan query kosong setelah reset.
- **LOCAL dan SIMULATED**, [patch T1](V9-PATCH.md). Satu paket sintetis disetujui, dua pasang tes sebelum dan sesudah 1→0, rollback dan perlindungan indeks lulus. Satu skenario penolakan tidak menghasilkan paket. Sampel tidak cukup untuk menyimpulkan tingkat keberhasilan model. [Review model dan CI](V9-REVIEW-MODEL-CI.md) mencatat perbaikan saldo dan respons sintetis.
- **BLOCKED**, [akses eksternal](V9-BLOCKERS.md). Tidak ada inferensi REAL v9. Tidak ada tagihan resmi v9 yang dapat direkonsiliasi. 252.279 token acuan v8 tidak digunakan ulang.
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
