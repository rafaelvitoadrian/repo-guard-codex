# CSP-17 · Validasi patch T1

Gunakan checkout Git kandidat di Linux dengan Git, Python dan bubblewrap yang mendukung namespace. Skrip selalu membuat salinan baru berisi kebijakan retensi tujuh hari, satu laporan SARIF, satu modul dan satu tes. Revisi serta digest harus cocok dengan [acuan v8](VALIDASI-V8.md). Semua perubahan hanya dibuat di direktori pengujian sementara. Direktori itu dibersihkan saat proses berakhir. Simpan bukti JSON di lokasi baru di luar checkout.

## Tanpa penyedia eksternal

```bash
python3 -IB tests/qualification/patch_live.py ../t1-simulasi.json
python3 -IB tests/qualification/patch_live.py ../t1-penolakan.json --simulate-rejection
```

Kedua perintah memakai pelaksana Codex sintetis yang terpisah dari login host. Hitungan token simulasi hanya untuk menguji akuntansi. Git, pemeriksaan integritas, rollback indeks sementara dan tes Python dalam bubblewrap dijalankan secara lokal. Jalur persetujuan memerlukan dua kali perubahan hasil tes dari gagal menjadi lulus, tiga suara independen untuk tiap panel, identitas sesi berbeda dan penolakan paket setelah perubahan satu byte. Jalur penolakan memerlukan putusan reject tanpa publikasi paket.

## Hasil akhir CSP-17 · 2 Januari 2027 UTC

**Lulus 2/2 kriteria pada [504a644](https://github.com/rafaelvitoadrian/repo-guard-codex/commit/504a64403ccebe058e96e38e72f2aefd3c22279e).** Setelah pemilik memperbarui autentikasi dan memberi persetujuan baru, pemeriksaan akun melaporkan ready. Profil T1 selesai dalam 82,049 detik menggunakan Codex CLI 0.172.0-alpha.2. Sepuluh sesi nyata terpisah dijalankan berurutan, tanpa cadangan, kegagalan, pembatalan atau pengulangan otomatis. Data terbatas pada contoh retensi tujuh hari. Tidak ada perubahan pada proyek pengguna.

| Tahap | Sesi | Token | Keputusan |
|---|---:|---:|---|
| Triase dan pemeriksaan bukti | 1–3 | 44.882 | 3 verified |
| Penulis di salinan sementara | 4 | 14.323 | 1 propose |
| Review lingkup, regresi dan kebijakan | 5–7 | 48.219 | 3 approve |
| Review gabungan dengan tiga sesi baru | 8–10 | 43.134 | 3 approve |
| Total | 10 | 150.558 | Lulus |

[Rekaman REAL](V9-CSP-17-REAL-2.json) dan [metrik tiap sesi tanpa identitas](V9-CSP-17-SESI.json) menunjukkan 149.986 token masukan, 0 dari cache dan 572 keluaran. Jumlahnya di bawah batas penerimaan 250.000 token. Model persis dan biaya tidak dilaporkan. Angka ini hanya untuk percobaan kedua. Penggunaan total kedua percobaan tidak diketahui.

1. **AC1 lulus.** Temuan T1 terverifikasi dengan empat ekspor konsisten. Satu usulan diterapkan pada salinan Git sementara. Tes kebijakan di Bubblewrap gagal sebelum dan lulus setelah perubahan, kode 1→0 untuk patch tunggal dan 1→0 untuk gabungan. Kedua panel menyetujui perubahan secara independen.
2. **AC2 lulus.** Penerapan dan pembalikan berhasil, digest berkas sumber, tes, kebijakan, laporan dan indeks Git tetap sama. Pemeriksaan integritas menolak paket setelah perubahan satu byte dengan kode 2. Uji negatif terpisah dengan [suara SIMULATED](V9-CSP-17-SIMULATED-2.json) menghasilkan reject dan tidak menerbitkan paket, 7 sesi tiruan selama 1,563 detik. Sebanyak 161 token tiruan tidak dihitung sebagai penggunaan nyata. Tidak ada klaim bahwa peninjau nyata memberikan suara reject.

SHA-256 patch gabungan adalah `585874c3d7a4a7fee3440195539764626d8fffbd9885927f1f69e70aeb7c2ab7`. Direktori demo dan patch sementara dibersihkan oleh profil. Audit offline mencocokkan sepuluh sesi unik, token, waktu, revisi dan hash laporan. Satu contoh sukses tidak cukup untuk menyimpulkan tingkat keberhasilan umum.

## Riwayat percobaan pertama

**Upaya nyata 2 Januari 2027 UTC gagal pada triase. Jangan ulang otomatis.** Pemilik mengizinkan satu percobaan pada data sintetis, maksimum 10 sesi dan batas penerimaan 250.000 token. [Hasil asli](V9-CSP-17-REAL.json) dicatat pada [revisi RC1](https://github.com/rafaelvitoadrian/repo-guard-codex/commit/db23c774f9e42aa6c3a46fe45cbcb825fe23fb2a). Pengawas lokal membatasi pemanggilan berurutan, menonaktifkan multiagen di dalam tiap proses CLI dan menghentikan pengiriman setelah kegagalan pertama.

| Bukti | Hasil |
|---|---|
| REAL · Codex CLI 0.172.0-alpha.2 | Satu sesi triase tercatat, nol respons berhasil. Proses Codex berakhir dengan kode 1 setelah 1,582 detik. Durasi profil 2,196 detik, kode 2. |
| AC1 · Belum terbukti | Panel menghasilkan needs-review. Ekspor konsisten. Penulis, peninjau patch, pemeriksaan gabungan serta regresi sebelum dan sesudah belum berjalan pada model nyata. |
| AC2 · Belum terbukti | Tidak ada paket nyata yang dapat diuji. Model, token, cache, biaya dan sisa anggaran tidak diketahui. Sesi yang tercatat tidak membuktikan inferensi berhasil. |
| SIMULATED · [Uji penolakan](V9-CSP-17-SIMULATED.json) | Tujuh sesi tiruan selama 1,446 detik, 161 token simulasi. Ditolak, paket ditahan, sumber dan indeks tetap utuh. Angka ini terpisah dari pemakaian nyata. |

Login lokal terdeteksi aktif. Pada pemeriksaan terpisah setelah kegagalan, `account/rateLimits/read` dari app-server mengembalikan HTTP 401. Codex Doctor mendeteksi masalah WebSocket, sementara HTTP dapat dijangkau. Penyebab spesifik kegagalan inferensi belum terkonfirmasi. Tidak ada dasar menyimpulkan kuota habis. Review independen mengonfirmasi revisi dan digest T1, pemisahan simulasi serta status 0/2. Tidak ada percobaan kedua.

### Reproduksi opsional dengan izin terpisah

Izin kedua sudah digunakan seluruhnya. Bila reproduksi baru diperlukan, gunakan login resmi di lingkungan pengujian. Periksa akses tanpa menjalankan inferensi dengan `python3 -IB tests/qualification/codex_access.py`. Pemeriksaan di a9bd682 meminta status akun melalui app-server, tanpa memulai thread atau mengirim laporan. Hanya `ready` mengizinkan tahap berikut. Respons harus mengizinkan penggunaan biasa secara eksplisit dan tidak menunjukkan batas yang tercapai. Profil ini memakai login ChatGPT dan mengabaikan kunci API dari lingkungan. Keluaran hanya mencatat kategori, tahap dan metrik. Bila data tidak lengkap, total yang belum diketahui tetap null.

**Hanya untuk persetujuan baru yang mencakup satu percobaan penuh**. Contoh berikut menggunakan berkas keluaran baru pada checkout bersih. Jangan menggunakan kembali persetujuan sebelumnya.

```bash
python3 -IB tests/qualification/patch_live.py ../t1-codex-baru.json --live --approve-sessions 10 --budget 250000
```

Profil meminta tiga sesi triase, satu penulis, tiga peninjau perubahan dan tiga peninjau gabungan. Satu agen berjalan pada satu waktu, tanpa revisi atau model cadangan. Estimasi perencanaan 185 ribu token memakai dua panel T1 v8 sebagai titik awal, dengan cadangan untuk diff dan konteks tes. Batas penerimaan berbasis estimasi tidak menjamin batas tagihan. Jika perlu batas biaya mutlak, jangan jalankan profil ini tanpa dukungan pembatasan resmi di akun.

Periksa kode keluar, `passed`, `mode`, revisi sumber, versi CLI, waktu, jumlah sesi dan token. Cache merupakan bagian dari input. Biaya tidak tersedia ditulis `null`. Mode REAL mencatat jalur yang diminta operator, bukan bukti identitas penyedia tersendiri. Cocokkan bukti dengan autentikasi dan riwayat pemakaian resmi. Jika upaya gagal atau terputus, jangan mengulang tanpa persetujuan yang mencakup upaya tambahan. Penolakan sintetis tidak membuktikan bahwa model nyata sudah menolak patch.

## Penghentian pengiriman

Audit terpisah mereproduksi tiga pemanggilan meskipun reviewer pertama menerima penolakan kuota pada satu slot. Setelah koreksi, penulis dan peninjau dalam satu proses draft memakai sinyal berhenti yang sama. Tes test_patch_queue.py menguji respons 401, 403 dan 429 dari broker serta diagnostik Codex sintetis. Dalam konfigurasi satu slot, satu pemanggilan gagal dan dua suara berikutnya dibatalkan tanpa pengiriman. Pada beberapa slot, permintaan yang sudah berjalan dapat selesai. Bila anggaran aktif, penggunaan yang tidak diketahui atau melampaui sisa reservasi menghentikan pengiriman berikutnya. Jangan menjalankan ulang upaya nyata tanpa izin.
