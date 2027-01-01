# Dashboard organisasi privat

Aplikasi WSGI `repo_guard.organization:application` membaca SQLite lokal. Gunakan server WSGI yang dikelola organisasi dengan TLS dan autentikasi di server. Hanya identitas terverifikasi yang boleh dipetakan ke variabel WSGI `REMOTE_USER`, misalnya melalui Apache mod_wsgi dan Require valid-user. Header HTTP dari pengguna tidak dipercaya. Ketiadaan identitas menghasilkan HTTP 403. Jangan membuka port backend langsung. Pengujian loopback memakai identitas sintetis dan tidak untuk deployment. Belum ada deployment publik atau uji SSO organisasi.

## Kendali operator

Simpan konfigurasi di luar checkout, dalam direktori khusus mode 0700, hanya dapat diakses akun layanan yang menjalankan sinkronisasi dan WSGI. Pisahkan konfigurasi tiap organisasi dalam direktori sendiri. Backend memakai nama yang sama dengan ekstensi .sqlite3. Jangan bagikan basis data dengan pembaca laporan. Pastikan log akses tidak mencatat query yang berisi nama proyek atau ID jurnal. Batasi ukuran permintaan dan terapkan batas waktu di server.

Contoh /srv/guard-private/projects.json dengan dua repositori pada mesin bersama.

```json
{
  "Pustaka": {"root":"/srv/git/library","readers":["lia","budi"],"days":7,"metrics":true},
  "Katalog": {"root":"/srv/git/catalog","readers":["lia"],"days":14}
}
```

Tetapkan variabel proses WSGI `REPO_GUARD_DASHBOARD=/srv/guard-private/projects.json`. Pada setiap repo jalankan satu sinkronisasi untuk setiap jurnal yang hendak dibagikan. Hanya berikan akses tulis konfigurasi dan basis data kepada operator tepercaya. Perintah berikut dijalankan dari root Pustaka.

```sh
repo-guard organization /srv/guard-private/projects.json Pustaka --sync latest
repo-guard organization /srv/guard-private/projects.json Pustaka --expire
```

Dashboard memeriksa ulang daftar pembaca per permintaan, menyaring proyek sebelum menghitung dan tidak menggunakan cache. Cabut akses dengan menghapus identitas dari readers secara atomik. Halaman yang sudah dibaca tidak bisa ditarik kembali. Pergantian root memisahkan data lama. Kartu menunjukkan jurnal terbaru yang masih berlaku. Tautan membuka ringkasan terikat jurnal itu, tanpa teks temuan. Status menyaring kartu. Metrik menghitung semua jurnal berizin yang tersimpan untuk proyek terpilih. Tidak ada pelacakan pengunjung.

- Maksimum 100 proyek, retensi 1–90 hari sejak jurnal dibuat. Entri lewat batas langsung tidak ditampilkan. Jadwalkan `--expire` setiap hari per proyek untuk menghapus data fisik di SQLite. Tinjau juga kebijakan cadangan organisasi.
- Sinkronisasi menolak salah repositori, jurnal sensitif atau belum lengkap. Pengulangan memperbarui satu record per ID. Tidak ada pengiriman jaringan dari CLI. Tanpa perintah operator tidak ada penyalinan data.
- Bawaan hanya menyimpan identitas teknis, waktu, revisi dan hitungan status. Setelah persetujuan organisasi, aktifkan metrics untuk menambah kegagalan sesi, jumlah token dan durasi panel. Nilai tak tersedia dihitung terpisah. Isi laporan, prompt, token autentikasi, dan kode tidak disalin. Matikan metrics lalu jalankan `--expire` sebelum mengaktifkannya lagi agar nilai lama dihapus.
- Untuk menghapus seluruh ringkasan satu proyek atas izin pemilik, gunakan opsi `--purge` menggantikan `--expire`. Jurnal sumber tidak ikut terhapus.

## Verifikasi

`python3 -B -m unittest discover -s tests -p test_organization.py` menguji izin, pencabutan, retensi, penolakan sumber dan penghapusan pada data sementara. `python3 -B tests/qualification/dashboard.py DIREKTORI_GAMBAR` memerlukan Playwright dan Chromium. Dua checkout Git, satu laporan berisi data dan satu kosong, navigasi keyboard, filter, tautan, tampilan 1200 dan 360 piksel, tema, keadaan kosong dan galat 503 diuji dengan server WSGI lokal. Chromium 156 memuat halaman pertama masing-masing dalam 0,307 dan 0,348 detik pada satu putaran. Halaman dirender langsung oleh server tanpa animasi atau pengambilan data setelah pemuatan.
