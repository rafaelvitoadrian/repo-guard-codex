# Review independen panel, pengingat dan sumber deployment

Pemeriksaan 1 Januari 2027 UTC pada Debian 13, Python 3.12.14, Codex CLI 0.172.0-alpha.2 dan Chromium 156.0.8078.79. Reviewer tidak menulis implementasi panel, deklarasi atau sumber deployment. Cakupan mencakup perubahan `7666dcf`, `b8cd762` serta koreksi `799fdc3`. Uji host terakhir memakai kandidat `fbc3027`. Tidak ada permintaan inference.

| Tiket | Bukti terhadap kriteria pertama | Bukti terhadap kriteria kedua |
|---|---|---|
| CSP-6 | LOCAL. Pemilihan komponen anonim, navigasi relasi dua arah dan perubahan hasil dari jurnal berjalan di Chromium. | LOCAL. Pilihan dan posisi bertahan. Jurnal sensitif menghentikan polling dan menghapus elemen privat. Pemutusan mengembalikan panel kosong. |
| CSP-7 | BLOCKED. App-server menemukan skill aktif dan resource panel. Codex Desktop dan sidebar asli belum diuji. | PARTIAL. Memuat ulang iframe mempertahankan jurnal tunggal tanpa perubahan. Alternatif terminal teruji. Pembukaan ulang Desktop asli masih harus dibuktikan. |
| CSP-8 | LOCAL. Alt+Shift+G tidak mengambil alih input, kombinasi dengan Ctrl atau fokus di luar iframe. Pintasan lintas aplikasi tidak terdaftar pada klien yang diuji. | LOCAL. Sembunyi dan pemulihan berhasil lewat panel dan Ctrl+G di terminal 120 dan 55 kolom. |
| CSP-9 | PARTIAL. Tema, ASCII, pengurangan animasi dan pengingat bertahan pada CLI dan panel setelah pemuatan ulang. Halaman native belum diuji. | LOCAL. Nilai tidak sah, pengiriman, model dan anggaran ditolak lewat tool preferensi. |
| CSP-10 | LOCAL dan SIMULATED. Aktivitas berasal dari suara dan waktu tercatat. Antrean, kegagalan, pembatalan, interupsi, penyelesaian dan peralihan model dapat dibedakan. | SIMULATED. Uji ulang 22 input termasuk 5 cache dan 9 output menghasilkan 31 token dalam 2,5 detik. Bukti, nama privat dan detail permintaan model tidak masuk proyeksi. |
| CSP-11 | LOCAL dan SIMULATED. Push aktual ke remote lokal, peristiwa PR sintetis, fetch, pengulangan dan kegagalan diperiksa. Dua belas klaim paralel untuk satu SHA menghasilkan tepat satu penanda. | LOCAL. Pengingat nonaktif tidak membuat jurnal. Hook tidak mengirim data. App-server mendeteksi registrasi berstatus untrusted. Eksekusi dari percakapan Codex asli belum diuji. |
| CSP-14 | LOCAL. Izin jalur Git dapat dilihat dan dicabut. Revisi, sumber, lingkungan, waktu observasi dan pengambilan terdapat pada bukti. | LOCAL. Dua sumber menghasilkan konflik, data usang ditolak, resume setelah pencabutan berhenti dan syarat tanpa bukti tetap tidak diketahui. |
| CSP-15 | LOCAL. Pemilik kosong dan kontrol yang belum dideklarasikan masuk laporan. Perubahan pemilik dan penghilangan kontrol menghasilkan konflik serta kode keluar 3 pada mode ketat. | LOCAL. Inventaris sintetis memperlihatkan batas deklarasi, tanpa pencarian kerentanan otomatis atau jaminan keamanan. |

## Temuan dan pemeriksaan ulang

1. Pada uji awal Chromium terjadi kegagalan sesekali saat iframe ditutup dan tujuan `postMessage` sudah hilang. Kandidat memeriksa keberadaan tujuan pada host dan panel. Pengujian ulang panel terang 430 × 650 serta gelap 320 × 590 berhasil tanpa kesalahan JavaScript.
2. Pemeriksaan izin sumber di tahap penulisan jurnal terlambat untuk `private-export`. Koreksi memeriksa izin sebelum pemrosesan data. Pada uji independen, sumber Git sintetis dicabut setelah triase. Perintah `private-export` dengan pengiriman yang seluruhnya digantikan worker uji berhenti sebelum pemanggilan worker. Jumlah panggilan nol dan direktori ekspor tidak terbentuk.
3. Tahap `fallback` dari integrasi model awalnya tidak dikenali oleh peta. Setelah koreksi proyeksi mempertahankan tahap itu dan menyembunyikan nama model serta teks bukti yang ditanam pada data sintetis.

## Reproduksi

```sh
PYTHONPATH=tests python3 -B -m unittest -v test_sources test_v8.Candidate.test_deployment_declarations_and_conflicts test_panel_app test_v9_panel
python3 -IB tests/qualification/terminal_follow.py
python3 -IB tests/qualification/panel_host.py --screenshot panel.png
```

Hasil gabungan 17 tes terarah lulus, 0 gagal dan 0 dilewati. Skenario terminal serta app-server dan Chromium diperiksa terpisah. Pengulangan tes yang sama tidak menambah jumlah regresi. Bukti LOCAL dan SIMULATED tidak menutup kebutuhan Desktop atau validasi provider nyata.
