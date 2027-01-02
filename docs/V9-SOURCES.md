# Deklarasi deployment dan inventaris

Gunakan repositori tepercaya dan tinjau perubahan pada berkas yang disetujui. Persetujuan berlaku untuk **jalur** Git per repositori. Setiap triase dengan opsi berikut mengambil blob dari commit yang sedang ditinjau. Tidak ada permintaan jaringan atau pemindaian otomatis.

```sh
repo-guard context --set context.json
repo-guard deployment-sources --approve deploy/staging.json --days 7
repo-guard deployment-sources
repo-guard triage reports --approved-deployment
repo-guard deployment-sources --revoke deploy/staging.json
```

Contoh konteks `{"environment":"staging","requires":{"DEMO-RETENTION":{"enabled":true}}}`. Untuk deklarasi gunakan `{"environment":"staging","observed_at":"2027-01-01T08:00:00Z","owner":"ops","facts":{"enabled":true}}` dengan waktu observasi sebenarnya. Usia maksimum 1–90 hari, bawaan 7. Sumber yang hilang, terlalu tua, tanpa zona waktu atau beda lingkungan menghentikan proses. Izin maksimum 12 berkas JSON, masing-masing 64 KiB. Tidak bisa digabung dengan konektor, hasil sementara atau mode sealed. Daftar lokal berada di direktori jurnal. Setelah interupsi paksa saat mengubah daftar, periksa tidak ada penulis lain sebelum membersihkan sources.lock.

Baca PRECONDITIONS.md dan citations di report.json untuk asal, blob, waktu, revisi, lingkungan dan konflik. Fakta tidak memberi suara reviewer. Pencabutan memblokir kelanjutan jurnal terkait selama izin berbeda. Salinan yang telah diekspor dan riwayat tetap ada. Buat triase baru setelah mencabut izin.

`repo-guard controls inventory.json --evidence declaration.json --strict` menampilkan jumlah pemilik dan batas yang terisi, kontrol wajib yang dideklarasikan dibandingkan dengan kebutuhan, layanan tambahan dan konflik. Kelengkapan deklarasi tidak membuktikan efektivitas kontrol atau keamanan sistem.

## CSP-13 dan CSP-29

[Dokumentasi produk pembanding](https://github.com/anthropics/claude-plugins-official/tree/c9308d8f85c0dd11919e9c9620743e5246980241/plugins/claude-security#findings-from-hosted-claude-security) menjelaskan jalur Hosted. Sesi ini belum memiliki konektor dan izin organisasi untuk membaca proyek, detail dan status. Jangan gunakan akun atau endpoint lain sebagai pengganti. Tanpa itu belum ada pembuktian deduplikasi lintas pembaruan Hosted.

- `repo-guard hosted --sarif export.sarif` membaca salinan lokal. Periksa revisi sebelum menambahkan `--import-report`. Nama tool di berkas tidak mengautentikasi penerbit.
- `repo-guard hosted --status` dan `repo-guard hosted --alert 123` memakai GitHub Code Scanning dengan izin baca security events. GET analyses menghasilkan HTTP 403 pada koneksi ini. Pengujian rekonstruksi SARIF di Actions hanya membuktikan transfer berkas.
