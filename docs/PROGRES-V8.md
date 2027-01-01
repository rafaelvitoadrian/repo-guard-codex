# Perubahan sejak 8.0.0-rc.3

Acuan tetap adalah [commit RC3](https://github.com/rafaelvitoadrian/repo-guard-codex/tree/aca5f39e7870f0f7ae2f9ec96afc0b7ff1ed58b6) dan Claude Security 0.13.1. [Checklist](checklist-v8.csv) mempertahankan 47 ID fitur dan 10 pemeriksaan akhir. Kolom bukti tambahan hanya memuat perubahan sejak RC3. Keberhasilan pada satu lingkungan berlaku untuk lingkungan tersebut.

## Yang kini dapat dipakai

| ID | Perubahan teruji | Batas bukti |
|---|---|---|
| 18 | Panel MCP untuk percakapan dan sidebar. Pengguna memilih satu jurnal, panel memperbarui angka setiap tiga detik saat terlihat. | Codex app-server memuat resource HTML dan menjalankan tool. Tampilan diuji melalui host lokal di Chromium. Ketersediaan tombol pada klien desktop tertentu belum diuji. |
| 22 | Pengaturan terstruktur dan formulir panel berbagi empat preferensi dengan CLI. Perubahan batas penggunaan dan akses model ditolak. | Dukungan halaman pengaturan native bergantung pada klien. |
| 21 | `Alt+Shift+G` di dalam panel dan `Ctrl+G` di terminal. `dashboard --follow` dapat dibuka sebelum review pertama. | Pintasan lokal memerlukan fokus. Plugin tidak mengambil alih tombol sistem. |
| 24 | Pemeriksaan inventaris terhadap dokumen terpilih mendeteksi konflik pemilik, batas, kontrol dan layanan tambahan. | Terbatas pada deklarasi yang tersedia. Tidak ada pencarian kerentanan otonom. |
| 35 | Ringkasan ekspor lokal SARIF dan impor bila semua revisi cocok. | Label sumber berkas tidak membuktikan identitas. Hosted Claude Security memerlukan [konektor resmi organisasi](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-security#findings-from-hosted-claude-security). |
| 34 | `providers --check codex --last-run latest` membedakan kegagalan, pembatalan dan respons di jurnal tanpa mencoba ulang. | Status login lokal belum membuktikan izin layanan. |
| 47 | Skill terdeteksi aktif oleh Codex. Enam pilihan di panel dan perintah triase langsung di CLI teruji. | Pemilihan otomatis oleh model memerlukan sesi terautentikasi yang berhasil. |

## Cara membaca laporan berikutnya

Simpan salinan `docs/checklist-v8.csv` sebagai acuan sebelum pembaruan. Pertahankan ID, nama, kriteria dan status RC3. Ubah status sekarang hanya bila hasil uji berubah. Bila ada bukti baru, perbarui kolom perubahan dan bukti di baris terkait. Jika suatu fungsi mengalami regresi, catat kembali pada ID asal. Catat permintaan fitur baru terpisah dari acuan v8.

```bash
python3 -IB tests/qualification/changes.py
python3 -IB tests/qualification/changes.py --since ../checklist-sebelumnya.csv
python3 -IB tests/qualification/changes.py --since ../checklist-sebelumnya.csv --csv
```

Tanpa `--since`, perbandingan dimulai dari RC3. Dengan `--since`, laporan hanya memuat perubahan status atau bukti. Pemeriksaan juga menolak penggantian kriteria atau hilangnya ID. Menjalankan perbandingan terhadap berkas yang identik tidak menghasilkan daftar pekerjaan ulang.

## Kapan harus melanjutkan

- G03 selesai. Pemilik proyek menyetujui [ketujuh acuan](acuan-v8.csv). Tes T1–T7 lulus pada data sintetis.
- G08 memerlukan sesi model nyata yang berhasil. Hentikan percobaan jika autentikasi ditolak. Tinjau anggaran sebelum menjalankan ulang.
- G09 hanya bisa dinilai dengan observasi kedua produk pada input dan revisi yang sama. Pemilik mengecualikan perbandingan ini dari keputusan rilis independen v8. Tidak ada klaim kesetaraan.
- G10 tetap terbuka sampai bukti dan cakupan rilis stabil diputuskan. [Panduan validasi](VALIDASI-V8.md) menjelaskan cara merekam hasil.

## Uji tanpa sesi model

Gunakan profil sementara pada mesin yang memiliki Codex CLI, Git dan Python. Skrip pertama memerlukan Playwright dan Chromium bila memakai `--screenshot`. Skrip kedua memakai pexpect dan terminal POSIX.

```bash
python3 -IB tests/qualification/panel_host.py --screenshot /tmp/repo-guard-panel.png
python3 -IB tests/qualification/terminal_follow.py
```

Skrip pertama memasang plugin lokal, meminta daftar skill serta tool, membaca resource, lalu menguji interaksi antarmuka tanpa mengirim prompt ke model. Skrip kedua memeriksa dua lebar terminal, menunggu jurnal pertama dan memastikan sembunyikan atau tampilkan ulang tidak membuat review kedua.
