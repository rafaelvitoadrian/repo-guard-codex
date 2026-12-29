# Uji manual dengan tiga agen

Uji ini menggunakan data sintetis, tanpa source pengguna atau layanan produksi. Model memerlukan akses agen independen. Tes Python otomatis menguji pertukaran data dan penolakan keputusan yang salah, tanpa memanggil model.

## Siapkan repo sementara

Jalankan dari folder utama plugin. Aktifkan CLI Repo Guard terlebih dahulu.

```bash
demo=$(mktemp -d)
cp -R tests/fixture/. "$demo/"
cd "$demo"
mv test_policy.py.in test_policy.py
git init -q
git add POLICY.md sample.py test_policy.py reports/sample.json
git -c user.name=Demo -c user.email=demo@example.org commit -qm baseline
repo-guard review reports/sample.json --effort deep
repo-guard show latest
python3 -B -m unittest test_policy
```

Tes terakhir sengaja gagal. File demo mengembalikan 30 hari, sedangkan spesifikasi mensyaratkan 7 hari.

## Jalankan review di sesi Codex

Buka Codex di direktori demo. Gunakan prompt berikut.

```text
Repo Guard, jalankan CI Review deep untuk reports/sample.json pada HEAD.
Kirim laporan dan kebijakan ke agen triase dan verifikator terpisah.
Jangan tunjukkan kesimpulan agen pertama kepada agen kedua.
Catat keputusan mereka, buat patch di salinan sementara jika disepakati,
dan minta agen ketiga meninjau diff dan menjalankan tes sebelum dan sesudah.
Jangan ubah file asli atau commit hasil. Tampilkan ID run yang dipakai.
```

## Hasil uji pengembangan terdahulu

Tiga agen terpisah digunakan untuk menguji tahapan ini. Koordinator memasukkan dua keputusan agen ke CLI, membuat patch satu baris, dan memeriksa hasil reviewer ketiga. Ini menguji koordinasi dan pertukaran data pada satu kasus, bukan pengukuran akurasi pada aplikasi nyata.

| Tahap | Hasil |
| --- | --- |
| Triase | Cocok dengan kebijakan di POLICY.md baris 1 dan nilai di sample.py baris 3 |
| Verifikasi independen | Menemukan ketidaksesuaian yang sama dan memeriksa ekspektasi di test_policy.py baris 7 |
| Review patch | Reviewer ketiga menjalankan tes dalam salinan sementara. Tes gagal pada 30 dan lulus pada 7 |
| Validasi | Seri dan gabungan menghasilkan pohon Git yang sama dan bisa dibalik |
| Dashboard | Paket tetap terpisah dari checkout asli |

Untuk mengulangi, cocokkan ID dari sesi dengan `repo-guard history`, lalu jalankan `repo-guard show ID`, `repo-guard patches ID`, dan `git diff --exit-code`. Jangan menganggap verifikasi independen berhasil jika host tidak tersedia untuk tiga agen berbeda.

Sejak v4, uji tiga agen dalam sesi ini belum mencukupi untuk menerima paket. Perintah `patches --mark accepted` memerlukan panel patch tersendiri dengan tiga suara setuju untuk revisi, file, dan riwayat tes yang sama. Lihat [prosedur persetujuan patch](../README.md#tes-regresi-dan-persetujuan-patch).
