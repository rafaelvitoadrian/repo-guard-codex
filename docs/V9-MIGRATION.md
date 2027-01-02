# Migrasi v8 ke 9.0.0

Uji v9.0.0 di profil terpisah. Pertahankan instalasi v8, cadangan direktori jurnal dan konfigurasi lokal privat. Jangan memasukkan jurnal ke Git. Jalankan langkah ini pada checkout v9 yang dipercaya.

## Pemasangan bersih

Unduh keempat berkas dari [rilis v9.0.0](https://github.com/rafaelvitoadrian/repo-guard-codex/releases/tag/v9.0.0). Cocokkan SHA dalam REVISION dengan commit tag v9.0.0. Periksa REVISION dan SHA256SUMS.txt sebelum menjalankan berkas unduhan. Pada macOS gunakan `shasum -a 256 -c SHA256SUMS.txt`. Pada Windows gunakan Get-FileHash -Algorithm SHA256 untuk setiap berkas. Contoh POSIX dari direktori berisi empat aset v9.

```bash
sha256sum -c SHA256SUMS.txt
unzip -q repo-guard-codex-v9.0.0.zip
python3 -m venv guard9
. guard9/bin/activate
python -m pip install ./repo_guard_codex-9.0.0-py3-none-any.whl
repo-guard --version
cd repo-guard-codex-9.0.0
codex plugin marketplace add "$PWD"
codex plugin add repo-guard@rafael-tools
codex plugin list --json
codex mcp list --json
```

Pada Windows, aktifkan virtual environment dengan `.\guard9\Scripts\Activate.ps1` dan gunakan jalur absolut ke folder hasil ekstraksi saat menambah marketplace. Periksa installed dan enabled, CLI Repo Guard 9.0.0 dan MCP stdio. Pastikan tidak ada launcher v8 yang mendahului CLI baru di PATH.

## Upgrade dan pemulihan

Bila sudah memakai marketplace lokal, pertahankan direktori yang terdaftar. Simpan salinan v8 dahulu. Letakkan isi ZIP v9 yang telah diperiksa di lokasi itu. Jalankan kembali `codex plugin add repo-guard@rafael-tools`. Untuk wheel dalam virtual environment lama jalankan `python -m pip install --upgrade ./repo_guard_codex-9.0.0-py3-none-any.whl`. Launcher yang dibuat lewat install-cli perlu dibuat ulang dari instalasi aktif. Buka ulang klien. Uji `repo-guard history` dan `repo-guard show ID_V8`. Jangan melanjutkan sesi lama menggunakan kebijakan model berbeda.

Untuk rollback, kembalikan direktori marketplace v8, ulangi plugin add dan aktifkan lingkungan Python v8 atau pasang kembali wheel v8 yang terverifikasi. Nonaktifkan hook v9 opsional yang Anda tambahkan. Gunakan ID jurnal v8 asli. Pengujian memastikan jurnal lama tetap dapat dibaca dan hash-nya tidak berubah. v8 tidak menerapkan kebijakan biaya, ACL dashboard atau pemeriksaan pencabutan baru. Pisahkan jurnal v9 dan jangan mengirim ulang datanya melalui v8.

## Uji penggunaan lokal

```bash
python3 -IB tests/qualification/prepare.py ../demo-guard9
cd ../demo-guard9
repo-guard triage reports
repo-guard show latest
repo-guard dashboard --menu
repo-guard export latest ../hasil-guard9
```

Triase T1 tanpa reviewer menghasilkan satu needs-review. Jangan menambah --send tanpa izin. Pembaruan opsional dijelaskan di [panel dan pengingat](V9-PANEL.md), [sumber deployment](V9-SOURCES.md), [dashboard privat](V9-DASHBOARD.md) dan [model serta biaya](V9-MODEL.md). Tinjau [kebijakan Actions](V9-CI.md) sebelum memperbarui workflow. Pemicu manual kini turut memakai ambang jadwal jika diisi. Bukti dan [batas v9](V9-BLOCKERS.md) harus dibaca sebelum penggunaan.
