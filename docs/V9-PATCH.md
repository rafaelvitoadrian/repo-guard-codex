# CSP-17 · Validasi patch T1

Gunakan checkout Git kandidat di Linux dengan Git, Python dan bubblewrap yang mendukung namespace. Skrip selalu membuat salinan baru berisi kebijakan retensi tujuh hari, satu laporan SARIF, satu modul dan satu tes. Revisi serta digest harus cocok dengan [acuan v8](VALIDASI-V8.md). Semua perubahan hanya dibuat di direktori pengujian sementara. Direktori itu dibersihkan saat proses berakhir. Simpan bukti JSON di lokasi baru di luar checkout.

## Tanpa penyedia eksternal

```bash
python3 -IB tests/qualification/patch_live.py ../t1-simulasi.json
python3 -IB tests/qualification/patch_live.py ../t1-penolakan.json --simulate-rejection
```

Kedua perintah memakai pelaksana Codex sintetis yang terpisah dari login host. Hitungan token simulasi hanya untuk menguji akuntansi. Git, pemeriksaan integritas, rollback indeks sementara dan tes Python dalam bubblewrap dijalankan secara lokal. Jalur persetujuan memerlukan dua kali perubahan hasil tes dari gagal menjadi lulus, tiga suara independen untuk tiap panel, identitas sesi berbeda dan penolakan paket setelah perubahan satu byte. Jalur penolakan memerlukan putusan reject tanpa publikasi paket.

## Penyedia nyata

**Belum diuji.** Hanya setelah pemilik menyetujui kuota baru secara eksplisit dan login resmi tersedia, gunakan checkout bersih dan berkas keluaran baru. Perintah berikut menunjukkan satu percobaan dengan contoh anggaran maksimum. Turunkan angka bila persetujuan lebih kecil.

```bash
python3 -IB tests/qualification/patch_live.py ../t1-codex.json --live --approve-sessions 10 --budget 250000
```

Profil meminta tiga sesi triase, satu penulis, tiga peninjau perubahan dan tiga peninjau gabungan. Satu agen berjalan pada satu waktu, tanpa revisi atau model cadangan. Estimasi perencanaan 185 ribu token memakai dua panel T1 v8 sebagai titik awal, dengan cadangan untuk diff dan konteks tes. Batas penerimaan berbasis estimasi tidak menjamin batas tagihan. Jika perlu batas biaya mutlak, jangan jalankan profil ini tanpa dukungan pembatasan resmi di akun.

Periksa kode keluar, `passed`, `mode`, revisi sumber, versi CLI, waktu, jumlah sesi dan token. Cache merupakan bagian dari input. Biaya tidak tersedia ditulis `null`. Mode REAL mencatat jalur yang diminta operator, bukan bukti identitas penyedia tersendiri. Cocokkan bukti dengan autentikasi dan riwayat pemakaian resmi. Jika upaya gagal atau terputus, jangan mengulang tanpa persetujuan yang mencakup upaya tambahan. Penolakan sintetis tidak membuktikan bahwa model nyata sudah menolak patch.

## Penghentian pengiriman

Audit terpisah mereproduksi tiga pemanggilan meskipun reviewer pertama menerima penolakan kuota pada satu slot. Setelah koreksi, penulis dan peninjau dalam satu proses draft memakai sinyal berhenti yang sama. Tes test_patch_queue.py menguji respons 401, 403 dan 429 dari broker serta diagnostik Codex sintetis. Dalam konfigurasi satu slot, satu pemanggilan gagal dan dua suara berikutnya dibatalkan tanpa pengiriman. Pada beberapa slot, permintaan yang sudah berjalan dapat selesai. Bila anggaran aktif, penggunaan yang tidak diketahui atau melampaui sisa reservasi menghentikan pengiriman berikutnya. Jangan menjalankan ulang upaya nyata tanpa izin.
