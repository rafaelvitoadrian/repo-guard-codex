# Pemeriksaan independen model dan CI

Peninjauan ini mencocokkan dua kriteria per tiket pada [checklist](V9-CHECKLIST.csv) dengan perubahan sejak v8.0.0. Revisi yang ditinjau adalah 592d87a dan 8d5ea65 untuk model, serta 6e2146e untuk CI pada 0649f53. Revisi integrasi dapat memiliki SHA berbeda. Bukti berasal dari Debian 13 dan Python 3.12.14. Tidak ada sesi model atau pengiriman laporan ke penyedia.

## Temuan prioritas tinggi CSP-21

Saya mengulang skenario perluasan bukti dengan transport sintetis, anggaran USD 0,01 dan dua putaran. Putaran pertama mengembalikan `needs-review`, permintaan `READ report`, 10 token input, dua token output dan biaya USD 0,01. Pada 8d5ea65 penolakan putaran kedua sebelum pengiriman mengubah suara menjadi `cancelled`. Jurnal mengabaikan putaran pertama saat menghitung biaya panel dan review. Saat resume, anggaran kembali tersedia dan reservasi tambahan USD 0,005 diterima.

Setelah perbaikan 90e4b51 di `contextual.review`, uji ulang independen menghasilkan satu panggilan. Status akhir `failed` mempertahankan 12 token dan biaya USD 0,01 pada suara, panel, review serta saldo saat resume. Reservasi tambahan ditolak dengan alasan `budget`. Pertahankan regresi ini pada kandidat integrasi.

## Keputusan per kriteria

LOCAL berarti perilaku yang diperiksa langsung di Linux. SIMULATED berarti respons layanan diganti dengan data sintetis. BLOCKED menunjukkan bukti eksternal yang belum ada.

| Tiket | Kriteria 1 | Kriteria 2 |
|---|---|---|
| CSP-18 | LOCAL lulus. Mode prioritas terbatas pada dua model OpenAI yang disebutkan di [matriks](V9-MODEL.md), konfigurasi tanpa tarif atau kombinasi tidak sah ditolak. | SIMULATED lulus pada input sama. Mode permintaan dan respons dapat berbeda. Perbandingan kecepatan layanan nyata belum tersedia. |
| CSP-19 | LOCAL dan SIMULATED lulus. Cadangan memerlukan anggaran serta penyedia sama. Worker terisolasi menerima satu pengiriman pada 401 atau 429 dan dua pada 503 lalu sukses. | SIMULATED lulus. Batas percobaan, ketiadaan cadangan, riwayat tujuan, penggunaan dan satu suara per peran teruji. |
| CSP-20 | BLOCKED. Matriks prasyarat tersedia. Belum ada hasil akun nyata untuk model, durasi dan ekspor. | SIMULATED lulus untuk konfigurasi tidak sah, autentikasi dan kuota. Penyedia tanpa akses diberi keterangan terpisah. |
| CSP-21 | SIMULATED lulus sesudah koreksi. Biaya yang dilaporkan gateway resmi dibedakan dari estimasi dan nilai kosong. Input cache tidak dihitung dua kali. Rekonsiliasi dengan tagihan nyata belum tersedia. | LOCAL dan SIMULATED lulus sesudah koreksi. Batas USD bertahan setelah penghentian antrean dan resume. Lihat temuan di atas. |
| CSP-27 | LOCAL lulus. Jadwal dan manual memilih ambang khusus, umum lalu high. PR dan push memakai ambang umum. | LOCAL dan SIMULATED lulus. Empat acara, status pass, fail, skipped, panel sintetis dan penolakan ambang patch yang berbeda teruji. |
| CSP-28 | LOCAL lulus untuk evaluasi batas. [Matriks](V9-CI.md) memisahkan berkas, identitas, jaringan, proses dan penyimpanan tiap jalur. | LOCAL lulus pada Linux. Permintaan isolasi Codex yang tidak didukung berhenti sebelum subproses, tanpa pelonggaran. Penolakan non-Linux merupakan simulasi. |
| CSP-29 | Pada review awal observasi layanan tertunda. [Verifikasi lanjutan](V9-CI.md) lulus pada API Code Scanning dengan lima kasus sintetis. | LOCAL lulus untuk beberapa lokasi, duplikat, perpindahan baris, alasan historis, penolakan dan bukti tidak lengkap. |
| CSP-30 | LOCAL lulus. Profil eksplisit, nama dan nilai literal terbatas, sumber tidak tepercaya serta input rusak ditolak. | LOCAL lulus. Bubblewrap menjalankan tes dengan NODE_ENV yang disetujui. Kredensial fiktif tidak masuk ke lingkungan tes, log dan artefak yang diperiksa. Tahap ini tidak mengirim prompt atau komentar. |
| CSP-31 | LOCAL lulus. Sepuluh input dan empat belas output diperiksa terhadap Action. Panduan mencatat pilihan penyedia, konkurensi, kebijakan PR dan perbedaan dari acuan. | LOCAL dan SIMULATED lulus. Pengujian mencakup parameter bawaan dan eksplisit, laporan kosong, hilang atau rusak, keputusan dan pemindahan hasil ke tahap patch. |

## Cara mengulang

```bash
python3 -B -m unittest discover -s tests -p 'test_model_policy.py' -v
RG_BWRAP_TESTS=1 python3 -B -m unittest discover -s tests -p 'test_ci_v9.py' -v
bash tests/action.sh
bash tests/isolation.sh
```

Sebelas tes model lulus setelah koreksi termasuk `test_cancelled_second_round_still_counts_first_on_resume`. Delapan tes CI lulus. Satu tes yang semula dilewati tanpa RG_BWRAP_TESTS lulus ketika diulang secara khusus dengan variabel tersebut. Kedua skrip shell lulus. Uji tambahan menggunakan worker API terisolasi asli dan mengganti hanya pertukaran HTTP pada broker. Ketika respons pertama 503, kedua permintaan menyertakan `service_tier=priority`, lalu hasil mencatat tingkat aktual `default`. Respons 401 dan 429 tidak mencoba model cadangan.
