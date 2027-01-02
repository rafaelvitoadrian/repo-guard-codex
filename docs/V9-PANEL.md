# Panel lokal, peta dan pengingat v9

## Pilih informasi yang boleh dilihat host

Jalankan satu pilihan berikut di terminal pribadi pada repositori yang sudah memiliki jurnal.

```bash
repo-guard link-panel latest
repo-guard link-panel latest --map
```

Perintah pertama tetap membagikan hitungan saja. Pilihan kedua mengizinkan tambahan berupa relasi beralias, status dan metrik agen. Perintah ini mencetak legenda lokal yang dapat memuat nama internal. Jangan menyalinnya ke percakapan atau log publik. Topologi dan jumlah aktivitas pun dapat bersifat privat. Aktifkan peta hanya pada host tepercaya.

Buka panel Repo Guard dan pilih **Perbarui**. Pilih alias komponen atau telusuri **Memakai** dan **Dipakai oleh**. Arah panah mengikuti deklarasi `context.components`. Akar direktori diberi nama `/` di legenda. Temuan dikaitkan dengan direktori teratas, menggunakan kecocokan nama persis. Simpul tanpa entri tidak membuktikan bahwa komponen sudah ditinjau. Untuk melihat nama dan berkas lokal secara lebih rinci, gunakan `repo-guard map latest`.

Panel mengutamakan aktivitas terbaru dengan batas 120 komponen, 400 relasi dan 100 suara. Jumlah keseluruhan tetap memakai jurnal lengkap. Satu suara dapat mencakup beberapa putaran. Suara yang dipakai ulang saat resume dihitung di sesi asal. Durasi dihitung dari penugasan sampai peristiwa akhir per peran di jurnal. Token adalah input termasuk cache ditambah output. Tanda pisah menunjukkan data tidak tersedia. Tahap dan putusan berasal dari daftar nilai yang diizinkan. Prompt, isi bukti, nama berkas, identitas sesi serta keluaran model tidak masuk ke peta. Tool `guard_panel` yang terlihat oleh model tetap hanya mengembalikan ringkasan. Host mendapat data peta melalui `guard_status` untuk aplikasi.

Setiap penautan membuat alias baru. Saat panel terlihat, pembaruan berlangsung setiap tiga detik. Jika jurnal hilang, sensitif, rusak, melebihi batas pembacaan 8 MiB atau RPC gagal, panel menghapus data dari tampilan dan menghentikan polling. Sambungkan kembali jurnal yang layak lalu pilih **Perbarui**. Putuskan tautan dengan `repo-guard link-panel --disconnect`. Tautan berlaku untuk satu jurnal dalam profil pengguna, termasuk saat beberapa jendela terbuka.

## Fokus dan setelan

- **Ringkas** dan **Perluas** atau **Alt+Shift+G** bekerja dalam panel yang memiliki fokus. Pintasan mengabaikan input, opsi, editor, pengulangan, komposisi teks, AltGraph, Ctrl, Meta dan tindakan yang sudah ditangani host. Pindahkan fokus ke tombol panel bila host memakai pintasan yang sama.
- Di terminal, gunakan `repo-guard dashboard --follow`, **Ctrl+G** untuk menyembunyikan dan memulihkan, lalu **q** untuk keluar. Tidak ada pintasan sistem yang dipasang. Skema lokal dari `codex app-server generate-json-schema` pada versi uji tidak menyediakan pendaftaran pintasan global plugin.
- **Setelan** dan `repo-guard preferences` berbagi preferensi akun. Perubahan CLI tampil pada pembaruan panel berikutnya. Buka ulang formulir bila sedang diedit. Tema, ASCII terminal, pengurangan animasi dan pengingat tersedia melalui ekstensi MCP `openai/settings`. Panel tidak memakai animasi. Perubahan akses model dan anggaran ditolak.

## Pengingat setelah push dan PR

Untuk host Codex yang menyediakan [PostToolUse](https://developers.openai.com/codex/hooks/), gunakan contoh opsional [hooks.json](../integrations/codex/hooks.json) dari checkout atau ZIP. Tinjau [skrip](../integrations/codex/reminder.py) dan ganti direktori contoh dengan jalur absolut checkout tepercaya yang tidak dapat ditulis pihak lain. Gunakan jalur tanpa karakter khusus shell. Gabungkan satu entri ke bagian `hooks.PostToolUse` konfigurasi proyek tepercaya `.codex/hooks.json` tanpa menimpa aturan yang ada. Periksa dengan `/hooks` dan setujui definisi hanya bila sesuai. Untuk menonaktifkan, hapus entri yang ditambahkan atau jalankan perintah berikut.

```bash
repo-guard preferences --set reminders=off
```

Hook menerima input dan keluaran Bash dari Codex. Pemrosesan lokal dibatasi 256 KiB dan waktu tunggu lima detik. Skrip memeriksa bentuk sederhana `git push`, `git push -u origin HEAD` atau cabang aktif dan `gh pr create`. Kode keluar sukses serta bukti perubahan ref atau URL PR GitHub.com diperlukan. Fetch, mode percobaan, kegagalan, perintah gabungan dan keluaran yang tidak dikenali diabaikan. Skrip tidak menjalankan ulang perintah, menyimpan teks dari host, membuka jaringan atau memulai sesi model. Penanda lokal memakai hash dari SHA HEAD saat hook berjalan. Push dan PR untuk revisi sama di jurnal proyek yang sama memicu paling banyak satu pengingat. Gunakan SHA yang sama sebagai ID pada klien yang meneruskan peristiwa secara eksplisit.

```bash
repo-guard remind --event push --event-id "$(git rev-parse HEAD)"
repo-guard remind --event pr --event-id "$(git rev-parse HEAD)"
```

## Bukti dan batas uji

Debian GNU/Linux 13, Python 3.12.14, Codex CLI 0.172.0-alpha.2, Chromium 156.0.8078.79. Pengujian dijalankan di profil sementara, tanpa `turn/start`.

| Jira | Pengujian dan batas |
|---|---|
| CSP-6, CSP-10 | LOCAL dan SIMULATED. Chromium memutar ulang suara sintetis melalui MCP, menelusuri dua arah relasi dan memeriksa persistensi pilihan serta posisi, fase gagal, pemutusan, penghentian polling saat sensitif, pemulihan manual dan kedua tema pada lebar 430 dan 320 piksel. Uji unit mencakup pembatalan, interupsi, batas ukuran, token dan redaksi. |
| CSP-7 | BLOCKED. Aplikasi Desktop tidak terpasang di lingkungan uji. App-server memasang plugin, mengenali skill aktif, membaca resource dan menjalankan tool. Pembukaan ulang iframe mempertahankan satu jurnal identik. Verifikasi panel percakapan, sidebar dan pembukaan ulang pada Desktop asli masih diperlukan. |
| CSP-8 | LOCAL. Uji fokus dalam dan luar iframe, pengubah tambahan, kontrol input, sembunyi dan pemulihan. Terminal diuji pada lebar 120 dan 55 kolom. Pintasan di luar fokus tetap milik host. |
| CSP-9 | LOCAL. Sinkronisasi dua arah empat preferensi, pemuatan ulang dan penolakan nilai yang tidak sah teruji. BLOCKED untuk tampilan native Desktop. |
| CSP-11 | LOCAL dan SIMULATED. App-server menemukan konfigurasi pengguna sementara sebagai `untrusted`, tanpa persetujuan otomatis. Konfigurasi bundel di plugin tidak muncul dalam `hooks/list` pada klien ini. Pengujian memakai push Git ke remote lokal dan data PostToolUse sintetis untuk push, fetch dan PR. Perintah hook diuji terpisah dari sesi Codex. Belum ada bukti eksekusi dari percakapan nyata. |

Untuk uji ulang, gunakan Python dengan Playwright, Chromium, pexpect, Git dan Codex CLI.

```bash
python3 -B -m unittest discover -s tests -p 'test_*panel*.py' -v
python3 -IB tests/qualification/panel_host.py --screenshot panel.png
python3 -IB tests/qualification/terminal_follow.py
```

Untuk menutup validasi native, catat versi aplikasi Desktop dan OS, lalu buka panel percakapan serta sidebar. Uji tautan, pemutusan dan pembukaan ulang sambil membandingkan jumlah jurnal dan sesi. Ubah empat preferensi dari halaman bawaan, buka ulang aplikasi, lalu cocokkan hasil CLI dan panel. Jangan memulai sesi model tanpa izin kuota.
