# Protokol sebelum pengukuran

Gunakan checkout sintetis 10.000 berkas tambahan dan 400 laporan unik, 100 duplikat pada dua berkas JSON. Git dan Python sama untuk v8.0.0 dan kandidat. Jalankan triase lokal dengan jeda setelah satu berkas, coba resume dengan input berubah, pulihkan dan lanjutkan. Batas per versi pada Linux 120 detik waktu dinding, RSS anak maksimum 512 MiB, pembukaan CLI 3 detik, 400 identitas yang sama pada empat ekspor, 100 duplikat, tanpa suara semua needs-review. Tanpa panggilan model. Laporkan CPU anak, waktu pemulihan dan faktor perubahan. Uji paralelisme agen secara terpisah dengan worker sintetis.

Pembanding lintas produk memakai acuan manusia T1–T7 di acuan-v8.csv dan prosedur VALIDASI-V8.md, dua putaran pada revisi dan laporan identik. Hitung FP dan FN terhadap jawaban rujukan untuk keputusan biner, laporkan penundaan terpisah, termasuk biaya dan versi bila ada. Tanpa pasangan observasi resmi tidak ada angka akurasi lintas produk.

## Pengukuran awal LOCAL

```sh
git worktree add --detach ../baseline-v8 v8.0.0
python3 -IB tests/qualification/scale.py ../baseline-v8
python3 -IB tests/qualification/scale.py .
```

Satu putaran pada Linux 6.18.64 x86_64, Python 3.12.14, revisi data bf4eabbb441de37e4be04ea7735a478a44075af2. Hash gabungan JSON 3de5f9953959a39a0873a84e6b3029fcaa9d96b9dd65967d42c74e43c07a343d.

| Revisi alat | Dinding (d) | CPU anak (d) | RSS maks (KiB) | Startup (d) | Perintah batal (d) | Resume (d) |
|---|---:|---:|---:|---:|---:|---:|
| 7a8f59a | 6,2752 | 6,6921 | 23484 | 0,1908 | 0,1746 | 5,1471 |
| affef6e | 4,2505 | 4,2642 | 23400 | 0,2309 | 0,2569 | 3,0976 |

Rasio waktu total 0,68. Startup dan penulisan perintah batal lebih lambat pada putaran ini. Variasi beban dan cache tidak dikendalikan. Waktu perintah batal mengukur penulisan saat jeda, bukan waktu henti worker. Kedua versi menolak input yang berubah dan memulihkan 400/400 lokasi, 100 duplikat, semua needs-review di JSON, JSONL, SARIF dan Markdown. Tidak ada sesi, token atau token cache. Biaya provider tidak berlaku. RSS adalah maksimum satu proses anak termasuk persiapan Git, bukan jumlah semua proses. Tidak ada klaim kapasitas di atas data uji ini.

## Akurasi dan konsistensi

CSP-24 tetap BLOCKED untuk bukti dua produk. Setelah dua observasi independen per produk tersedia, jalankan `python3 tests/qualification/accuracy.py kunci.json rg1.json rg2.json cs1.json cs2.json` pada ekspor ringkas sesuai format compare.py. Kunci JSON berisi revision, input_sha256 dan answers berupa pemetaan ID ke verified, unsupported atau needs-review. Untuk contoh T1 yang disetujui, gunakan demo-retention → verified dan revisi serta hash dari VALIDASI-V8.md. Jangan mengubah kasus prosedural seperti duplikat dan perpindahan baris menjadi label biner.

Skrip menolak perbedaan ID, mode, revisi dan input serta pergantian versi, model atau penyedia antarputaran produk yang sama. Konsistensi menghitung keputusan sama per produk. Penyebut tingkat FP adalah FP + TN, FN adalah FN + TP. Putusan tertunda dan acuan nonbiner dilaporkan terpisah. Tanpa penyebut, rasio null. Periksa asal berkas dan independensi sesi di layanan sebelum menerima hasil. Uji unit hanya memvalidasi aritmetika dan penolakan input. Lihat pula [hasil antrean dan pengulangan independen](V9-REVIEW-SCALE.md).
