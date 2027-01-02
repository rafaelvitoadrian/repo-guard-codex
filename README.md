# Repo Guard untuk Codex

**v9.0.0** · [Unduh rilis stabil](https://github.com/rafaelvitoadrian/repo-guard-codex/releases/tag/v9.0.0) · [Upgrade dari v8](docs/V9-MIGRATION.md) · [Contoh prompt](#2-cara-menggunakan) · [CLI dan dashboard](#3-cli-dan-dashboard) · [GitHub Actions](#5-github-actions-dan-review-pr) · [Catatan rilis](docs/RILIS-V9.md)

Pakai Repo Guard di Codex untuk meninjau perubahan Git, memetakan aliran data, memeriksa laporan JSON atau SARIF, dan menyiapkan usulan patch beserta tes regresi. Kamu bisa mulai dari perubahan lokal tanpa menyiapkan laporan. Repo Guard tidak mencari kerentanan baru secara otomatis.

**Sudah terpasang?** Di kolom pesan Codex, ketik `@repo-guard`, pilih **Repo Guard** dari daftar plugin, lalu kirim pesan ini.

```text
Tampilkan menu Repo Guard dan status Git. Jangan ubah file atau mulai sesi model tambahan.
```

Jika `@` hanya menampilkan file, ketik `$` dan pilih skill **review-repo**, atau kirim `Jalankan Repo Guard`. [Lihat cara memilih plugin](#2-cara-menggunakan).

## 1. Install di Codex

Siapkan Git, Python 3.9+ dan Codex CLI yang mendukung `codex plugin`. Untuk memasang dari branch utama GitHub, jalankan langkah berikut sekali di terminal.

```bash
codex plugin marketplace add https://github.com/rafaelvitoadrian/repo-guard-codex.git
codex plugin add repo-guard@rafael-tools
codex plugin list --json
```

Cari `repo-guard` pada daftar plugin. Pastikan `installed` dan `enabled` bernilai `true`. Untuk memasang versi persis **9.0.0** dari ZIP atau memasang perintah terminal `repo-guard` dari wheel, ikuti [panduan pemasangan](docs/V9-MIGRATION.md). Wheel tidak diperlukan untuk memanggil plugin di Codex.

Buka terminal di folder proyek yang ingin ditinjau, lalu mulai sesi baru.

```bash
codex
```

<details>
<summary>Memperbarui plugin dari GitHub</summary>

**Sudah memakai versi lama dari GitHub?** Jalankan perintah ini lalu buka sesi Codex baru.

```bash
codex plugin marketplace upgrade rafael-tools
codex plugin add repo-guard@rafael-tools
codex plugin list --marketplace rafael-tools
```

Pastikan `repo-guard@rafael-tools` berstatus `installed, enabled` dan periksa nomor versinya. Jika marketplace kamu berasal dari folder lokal, perbarui folder itu dengan `git pull --ff-only` atau ekstrak ZIP terbaru, lalu jalankan kembali `codex plugin add repo-guard@rafael-tools`.

</details>

<details>
<summary>Instalasi lokal dari clone atau ZIP</summary>

Buka terminal macOS atau Linux di folder berisi README ini, termasuk folder tersembunyi `.agents`. Pertahankan folder tersebut sebagai sumber marketplace.

```bash
codex plugin marketplace add "$PWD"
codex plugin add repo-guard@rafael-tools
```

</details>

Untuk memeriksa versi ini langsung dari root repo plugin tanpa menginstal, gunakan

```bash
python3 -IB plugins/repo-guard/skills/review-repo/scripts/guard.py --version
python3 -IB plugins/repo-guard/skills/review-repo/scripts/guard.py start
```

## 2. Cara menggunakan

| Tempat | Yang kamu ketik | Langkah berikutnya |
| --- | --- | --- |
| Kolom pesan Codex | `@repo-guard` | Pilih **Repo Guard** di daftar plugin. Nama yang muncul setelah dipilih bisa berbeda dari teks pencarian. |
| Pemilih skill Codex | `$review-repo` | Pilih **review-repo** milik Repo Guard, lalu tulis permintaanmu. |
| Percakapan biasa | `Jalankan Repo Guard` | Minta menu enam mode. Tambahkan nama mode untuk langsung memulai. |
| Terminal | `repo-guard start` | Buka menu CLI setelah memasang wheel. Nama `repo-guard@rafael-tools` adalah ID instalasi plugin. |

**Mengapa `@` hanya mencari file?** Pada [Codex CLI yang diuji untuk v9](https://github.com/openai/codex/blob/rust-v0.172.0-alpha.2/codex-rs/tui/src/bottom_pane/chat_composer.rs), pemilih baru (`mentions_v2`) mendukung plugin melalui `@`. Pada pemilih lama, cari plugin atau skill melalui `$`. Jika hasilnya kosong, cek `codex plugin list --json`, lalu buka sesi baru. Tampilan Codex Desktop native belum diverifikasi.

### Coba di proyekmu

Pilih **Repo Guard** dan kirim salah satu contoh berikut. Ganti lokasi laporan sesuai proyekmu.

**Ada perubahan lokal**

```text
Scan Changes. Ringkas perubahan Git yang belum di-commit, termasuk file baru.
Jelaskan dampaknya dan sarankan tes regresi. Jangan ubah file.
```

**Ada laporan dari CI**

```text
Vulnerability Triage. Baca reports/results.sarif dan cocokkan lokasi dengan revisi saat ini.
Pisahkan bukti yang cukup dari temuan yang masih perlu diperiksa. Jangan terapkan patch.
```

**Ingin mencoba tanpa sesi Codex?** Setelah memasang wheel, jalankan dari root repositori yang berisi folder `reports/`.

```bash
repo-guard triage reports
repo-guard show latest
repo-guard dashboard --menu
```

Triase lokal tanpa `--send` tidak memerlukan login model. Untuk latihan dengan data sintetis, lihat [contoh tanpa laporan sendiri](#coba-tanpa-laporan-sendiri). Percakapan Codex memakai kuota akunmu.

### Pilihan mode

- **Scan Codebase** — review seluruh project yang dapat diakses.
- **Scan Changes** — review branch, PR, commit, atau perubahan lokal.
- **Threat Model** — pemetaan arsitektur, diagram Mermaid dan STRIDE.
- **CI Review** — verifikasi temuan keamanan yang tersedia.
- **Vulnerability Triage** — urutkan dan verifikasi temuan dalam laporan JSON atau SARIF.
- **Suggest Patches** — siapkan usulan dari review terverifikasi di revisi yang sama.

Untuk mencoba alur baru, langsung [tempel prompt v9](#prompt-siap-pakai). Jika menu tidak muncul, pilih skill `review-repo` dari menu `$`. Nama mode adalah instruksi percakapan. Kamu juga bisa langsung menggunakan satu prompt berikut.

| Tujuan | Prompt |
| --- | --- |
| Review lengkap | Repo Guard Scan Codebase dengan effort deep. Petakan arsitektur, gunakan agen terpisah untuk triase dan verifikasi laporan yang ada, lalu siapkan patch dan tes regresi untuk temuan yang disepakati. |
| Branch | Repo Guard Scan Changes untuk branch saat ini dibanding main. |
| PR | Repo Guard CI Review untuk laporan di PR #42. |
| Commit | Repo Guard Scan Changes untuk satu commit HEAD. |
| Lokal | Repo Guard Scan Changes untuk perubahan lokal termasuk file baru. |
| Desain | Repo Guard Threat Model. Buat diagram aliran data dan checklist kontrol. |
| Laporan | Repo Guard CI Review. Verifikasi reports/results.sarif menggunakan dua agen independen. |
| Lanjutkan | Repo Guard, lanjutkan review dari STATUS.md di folder yang saya pilih. Periksa dulu apakah revisi atau input berubah. |

Ganti nomor PR dan lokasi laporan sesuai project. Tanpa laporan, review desain masih dapat berjalan. Jika agen verifikasi independen tidak tersedia, temuan tetap menunggu review dan patch tidak diterbitkan sebagai terverifikasi.

## Panel, biaya, dan integrasi

Codex adalah penyedia utama untuk review dan usulan patch yang diizinkan. Impor dan triase lokal tetap dapat dipakai tanpa akun. Jalur API untuk CI terpisah dari login CLI. Pengujian Codex Desktop native, integrasi Hosted Claude Security, perbandingan lintas produk, mode prioritas dan validasi layanan API lain bersifat opsional. Baca [cakupan dan bukti](docs/RILIS-V9.md) sebelum mengaktifkan integrasi.

Untuk menampilkan peta beralias, gunakan `repo-guard link-panel latest --map` di terminal privat setelah triase. Lihat [panel MCP](docs/V9-PANEL.md), [dashboard organisasi](docs/V9-DASHBOARD.md), [deployment dan inventaris](docs/V9-SOURCES.md), [kebijakan model](docs/V9-MODEL.md), [perubahan CI](docs/V9-CI.md) dan [benchmark](docs/V9-BENCHMARK.md). Fitur pengiriman tetap memerlukan persetujuan eksplisit.

- **Plugin Codex** memandu review desain, koordinasi agen bila tersedia, verifikasi bukti, usulan perbaikan dan pengujian. Sesi ini memakai kuota Codex.
- **CLI Python** mengimpor laporan, memeriksa lokasi di Git, menyimpan riwayat, membandingkan hasil dan memvalidasi patch. Perintah `triage`, `panel`, `batch`, `reverify`, `ci-review`, `private-export` dan `draft` memanggil model ketika memakai `--send`. Perintah `pr`, `hosted` tanpa `--sarif`, `review-pr --publish` dan `suggest-pr` memakai GitHub sesuai operasi.
- **GitHub Action** membandingkan laporan yang masuk ke Git, memberi ringkasan di halaman run, dan menyediakan artefak bila runner tersedia.

### Panel percakapan dan pengaturan

Setelah memasang plugin dan [CLI](docs/V9-MIGRATION.md) dari versi yang sama, buka terminal di proyek. Untuk menghubungkan satu review lokal yang telah kamu pilih, gunakan

```bash
repo-guard triage reports
repo-guard link-panel latest
```

Buka **Repo Guard** di pemilih panel pada klien dengan dukungan [MCP Extensions](https://developers.openai.com/plugins/build/extensions). Satu tautan berlaku untuk semua tab dalam akun lokal yang sama. Panel menampilkan hitungan dari jurnal terpilih dan memperbaruinya setiap tiga detik saat terlihat. `Alt+Shift+G` meringkas atau membuka kembali saat fokus di panel. **Setelan** menyimpan tema, ASCII terminal, pengurangan animasi dan pengingat. Jalankan `repo-guard link-panel --disconnect` untuk memutus tautan. Baca [cakupan data dan pengujian](docs/V8.md#panel-percakapan).

Jika panel belum muncul di klienmu, jalankan `repo-guard dashboard --follow` di terminal proyek. Layar akan menunggu jurnal pertama dan mengikuti review terbaru. `Ctrl+G` menyembunyikan isi atau menampilkannya lagi, `q` keluar. Tidak ada sesi model yang dimulai oleh kedua tampilan.

[Lihat status pengujian dan batas rilis](docs/V9-PROGRESS.md).

### Memakai CLI dan CI tanpa sesi model

Simpan laporan JSON atau SARIF di folder `reports/` yang sudah masuk commit. Jalankan perintah berikut di root proyek dengan CLI terpasang. Git dan Python diperlukan. Jalur ini berjalan tanpa login Codex atau Claude.

```bash
repo-guard ci --head HEAD --reports-dir reports --require-reports --strict --fail-on high
```

Kode keluar `0` berarti tidak ada entri yang memblokir perubahan. Kode `2` berarti pemeriksaan tidak lengkap atau gagal, termasuk saat laporan wajib hilang. Kode `3` berarti kebijakan memblokir perubahan. CI harus menahan merge pada kedua kode nonnol. Laporan kosong yang valid tetap berbeda dari laporan yang hilang. Pemeriksaan ini mengandalkan cakupan dan severity laporan masukan.

**Fitur model bersifat eksperimental.** Gunakan pratinjau sebelum memberi izin `--send`. Jika Codex menolak autentikasi, kuota atau akses dalam panel, Repo Guard menghentikan pengiriman antrean panel tersebut. Sesi yang berjalan bisa selesai. Lihat `stamp.verification` untuk membedakan sesi gagal dan dibatalkan. Jangan memakai panel yang belum lengkap untuk menyetujui patch. Di GitHub, biarkan `REPO_GUARD_AI` kosong atau `false` untuk menjalankan pemeriksaan lokal saja.

### Mencoba v9

Setelah [memasang CLI](docs/V9-MIGRATION.md), coba perintah ini di root proyek.

```bash
repo-guard start "Jalankan Repo Guard"
repo-guard start 5
repo-guard providers --check codex
repo-guard usage
```

- **Menu awal** menampilkan enam mode, kondisi Git dan laporan yang tersedia. Nomor 5 memilih triase. Menu tidak mengirim data atau memulai sesi model.
- **Provider** menampilkan persyaratan lokal. `usage` memisahkan model yang diminta dari model yang dilaporkan layanan, durasi dan estimasi biaya. Login lokal belum membuktikan akses model atau biaya aktual.
- **Review PR** merangkum alasan gate, temuan baru dan lama, komentar yang tidak muat, status patch dan cakupan tes bila tersedia. Untuk run CI sintetis, pratinjau dengan `repo-guard review-pr ID_RUN 42 --synthetic`. Ganti nomor PR dan ID run. Label sintetis tidak mencegah pengiriman jika kamu menambahkan `--publish`.

[Panduan validasi v8](docs/VALIDASI-V8.md) mencakup tes model nyata, perbandingan dengan Claude Security pada SARIF yang sama dan bukti untuk keputusan rilis.

## Alur v8

[Catatan rilis v8](docs/RILIS-V8.md) · [Migrasi dan batas v8](docs/V8.md)

[Panduan v8](docs/V8.md) · [Tes v8](tests/test_v8.py) · [38 sasaran v7](docs/V7.md) · [Tes v7](tests/test_v7.py) · [Riwayat v6](docs/V6.md) · [Pengaturan Actions](#otomatisasi-v8)

### Mulai dari laporan yang sudah tersedia

Sesudah [memasang CLI](#3-cli-dan-dashboard), buka folder proyek. Empat perintah ini berjalan lokal. Periksa daftar dokumen dan ganti `POLICY.md` dengan file terlacak yang sesuai.

```bash
repo-guard start
repo-guard triage reports
repo-guard triage reports --source --doc POLICY.md --rounds 2
repo-guard usage
```

Tanpa Git, gunakan `triage reports` untuk metadata saja. Pilih `--retention results --results-dir hasil-baru` jika tidak membutuhkan resume. Lihat [panduan v8](docs/V8.md) untuk verifikasi, bukti tambahan, patch, migrasi dan izin. Hanya tambahkan `--send` setelah menyetujui data serta biaya.

### Prompt siap pakai

```text
Jalankan Repo Guard v9 di HEAD. Petakan arsitektur dan batas kepercayaan.
Impor laporan JSON atau SARIF dari reports/ dan gunakan POLICY.md sebagai
bukti bila tersedia. Periksa temuan lama yang masih relevan.
Tunjukkan file yang akan dikirim untuk verifikasi lintas file.
Minta reviewer independen menilai setiap temuan, tampilkan progres dan pisahkan hasil
verified dari yang masih perlu ditinjau. Untuk temuan verified saja,
siapkan patch per ID dan paket gabungan di lokasi privat. Uji dengan
perintah tes proyek yang tepercaya di salinan sementara. Minta penilaian
terpisah untuk tiap patch dan paket akhir. Tunjukkan file hasil, status tes
dan alasan jika ada langkah tertunda. Pertahankan working tree saya.
Minta izin sebelum mengirim data ke provider atau menerbitkan komentar.
```

Sesuaikan nama laporan dan dokumen. Tanpa laporan yang sudah tersedia, gunakan **Threat Model** untuk memetakan desain. Ikuti [instalasi CLI](#3-cli-dan-dashboard) jika ingin menjalankan perintah berikut langsung di terminal.

### Dari laporan ke keputusan

```bash
repo-guard doctor
repo-guard discover
repo-guard triage reports --doc POLICY.md --source --radius 8 --effort auto
```

Perintah ketiga menampilkan pratinjau. Periksa data sebelum menggunakan `--send`. Perintah berikut **memulai sesi model berbayar** lewat Codex CLI dan membuat run baru.

```bash
repo-guard triage reports --doc POLICY.md --source --radius 8 --effort auto --agents 3 --budget 200000 --live --send
repo-guard show latest
repo-guard export latest ./hasil-review-v9
```

`--agents` membatasi paralelisme keseluruhan. Panel adaptif meminta tiga sampai lima suara per ID dan hanya mengambil keputusan bulat. `--budget` memakai estimasi token saat menerima pekerjaan, sehingga tagihan sesungguhnya bisa berbeda. Gunakan ID run yang dicetak bila ada beberapa review aktif. Pilih folder ekspor baru setiap kali.

Buka `VERIFIED.md` atau `verified.sarif` untuk hasil terverifikasi. Untuk pemrosesan satu entri per baris gunakan `verified.jsonl`. Bandingkan `severity` hasil review dengan `source_severity` asli. `stamp.verification` di `verified.json` mencatat panel belum lengkap dan sesi gagal. Gunakan `REPORT.md` dan `audit.json` untuk daftar lengkap, termasuk keputusan tertunda dan konflik. `integrity.json` memuat hash laporan dan hasil pemeriksaan pola kredensial. Simpan direktori hasil secara privat.

### Bukti tambahan dan deployment

Perintah pertama berikut menampilkan pratinjau. Gunakan hanya file Git yang boleh dikirim secara penuh. `--read` memperbolehkan masing-masing reviewer meminta bukti tambahan. `--expand` memperluas cuplikan sumber bila bukti belum cukup. Gunakan `--rounds 1` sampai `4`, default dua putaran per peran termasuk putaran awal. Untuk bagian file gunakan `--excerpt docs/policy.md:10-25`. Perintah kedua menggunakan kuota model dan membuka dashboard di terminal interaktif.

```bash
repo-guard triage reports --source --expand --read POLICY.md
repo-guard triage reports --source --expand --read POLICY.md --agents 3 --tui --theme auto --send
```

Untuk memeriksa kondisi deployment, sesuaikan tiga file contoh berikut dengan fakta yang sudah disetujui. Simpan `context.json` dan `wiki.json` secara privat. `deploy.json` harus sudah tersedia pada commit yang ditinjau.

| File | Isi contoh |
|---|---|
| `context.json` | `{"environment":"dev","facts":{},"requires":{"DEMO-RETENTION":{"days":7}}}` |
| `deploy.json` | `{"days":7}` |
| `wiki.json` | `{"owner":"ops","facts":{"days":30}}` |

```bash
repo-guard context --set context.json
repo-guard triage reports --deployment auto --connector-export wiki.json
repo-guard show latest
```

Periksa `PRECONDITIONS.md` dan `citations` dalam `report.json`. Jika penanggung jawab mengonfirmasi bahwa `deploy.json` menjadi acuan, ulangi triase dengan tambahan `--resolve-fact days=deploy.json:0`. Nilai yang bertentangan ditahan sampai sumbernya dipilih. CLI memakai deklarasi Git atau ekspor lokal. Verifikasi konfigurasi produksi secara terpisah.

Untuk pemeriksaan privasi tambahan, jalankan `repo-guard private-export latest --output hasil-privat`. Periksa teks yang akan dikirim. Tambahkan `--send` hanya setelah menyetujui biaya dan isi pratinjau. Salinan baru memakai hasil pemeriksaan untuk menyembunyikan bidang yang ditandai tanpa mengubah isi laporan asli. Penggunaan model dicatat di jurnal. Tetap periksa hasil sebelum membagikannya.

### Memantau review

Buka `live.html` dari lokasi yang dicetak CLI atau jalankan salah satu perintah ini di terminal kedua.

```bash
repo-guard dashboard latest --theme dark
repo-guard dashboard latest --theme light --ascii --reduced-motion
repo-guard session latest --follow --seconds 30
```

Gunakan `session latest --follow --seconds 0` sampai dihentikan, atau `repo-guard remind` untuk memantau perubahan referensi remote setelah push yang terekam di reflog. Fetch biasa tidak memicu pengingat. Dashboard tersedia di terminal dan HTML lokal. Di Codex, minta ringkasan sesi. Peta menunjukkan rentang baris yang dibagikan ke agen.

Tekan `?` untuk bantuan, Enter untuk rincian, Esc untuk kembali, `p` untuk jeda, `r` untuk lanjut dan `x` untuk membatalkan pekerjaan berikutnya. Padanan CLI adalah `repo-guard control latest pause`, `repo-guard control latest resume` dan `repo-guard control latest cancel`. Permintaan yang sudah berjalan dapat selesai dan tetap memakai kuota. Setelah pembatalan, jalankan `control latest resume` lalu `batch latest --source --adaptive --send` untuk sisa entri. Pertahankan opsi model dan bukti yang sama jika menambahkan `--resume-agents`. Impor yang terhenti bisa dilanjutkan dengan `repo-guard resume latest`.

### Menyiapkan patch

Gunakan `--select high` untuk severity high dan critical, `--select all` untuk semua temuan terverifikasi atau `--select ID1,ID2` untuk ID tertentu. `draft` menggunakan **isi penuh file sasaran**, dokumen bukti dan konteks. Tinjau pratinjau lebih dulu. Untuk opsi tanpa sesi model tambahan, gunakan [edit lokal](#membuat-dan-menguji-usulan).

```bash
repo-guard draft latest --select all --evidence POLICY.md
```

Setelah mengizinkan pengiriman, jalankan perintah berikut. `--revise` meminta maksimal satu revisi jika panel menolak. Setiap revisi memerlukan panel baru.

```bash
repo-guard draft latest --select all --evidence POLICY.md --send --verify-patches --revise --budget 200000
repo-guard patches latest --show
repo-guard check-worktree latest
```

Setiap ID dikerjakan dalam salinan Git sementara. Maksimal empat pekerjaan berjalan bersamaan. Panel tiap ID dan panel gabungan selalu aktif untuk `draft --send`. Satu ID dapat memakai tujuh sesi model untuk penulis, tiga penilai per ID, dan tiga penilai gabungan, sebelum revisi. Jangan mengubah file sasaran saat proses berlangsung.

Untuk menjalankan tes otomatis sebelum dan sesudah setiap usulan serta gabungan, tambahkan `--test-json '["python3","-m","unittest","discover"]'` ke perintah `draft` di Linux dengan bubblewrap. Gunakan hanya perintah tes tepercaya. Tanpa opsi itu, status tes tetap `not run`. Untuk `--sealed`, jalankan `regress` secara terpisah lalu ulangi panel.

Jika sebagian usulan gagal, periksa `PATCH_STATUS.md` dan kode keluar 3. Paket yang berhasil melewati panel gabungan tetap dapat diperiksa. Jangan anggap semua ID selesai.

Hasil ada di `patches/SEC-NNN.patch` dan `patches/ALL_SECURITY_FIXES.patch` di direktori run. `report/patches.jsonl` mencatat percobaan. Diff belum diterapkan. Untuk perbaikan lintas file, tambahkan `--allow-file tests/test_policy.py` saat pratinjau dan pengiriman. Untuk edit lokal, simpan daftar berikut sebagai `usulan/ID_TEMUAN.json` lalu jalankan `repo-guard suggest-patches latest --edits usulan`.

```json
[{"path":"sample.py","before":"return 30","after":"return 7"}]
```

Setiap `before` harus muncul tepat sekali. Jika beberapa ID menyentuh file yang sama, gunakan `--select ID1,ID2` sesuai urutan dan sesuaikan konteks edit berikutnya dengan hasil sebelumnya.

Untuk proyek Python di Linux dengan Bubblewrap, sesuaikan contoh ini dengan tes tepercaya milik proyek. `--contract` bersifat opsional dan mengharuskan file keluaran yang identik di kedua versi.

```bash
repo-guard regress --each --isolated latest -- python3 -m unittest discover
repo-guard regress --isolated --contract hasil.json latest -- python3 tes_kontrak.py
```

Tes baru membatalkan persetujuan lama. Ulangi penilaian untuk **setiap ID** lalu paket gabungan. Ganti `ID_TEMUAN`. Kedua perintah panel berikut memakai kuota.

```bash
repo-guard panel latest patch:ID_TEMUAN --evidence POLICY.md --send
repo-guard panel latest patch --evidence POLICY.md --send
repo-guard patches latest --show
```

Tandai `repo-guard patches latest --mark accepted` hanya setelah kamu meninjau dan menyetujui hasilnya. Perintah ini mencatat keputusan lokal. Publikasi PR terpisah.

### Bukti dan isolasi

- `repo-guard interview --save` menyimpan riwayat STRIDE. Di dokumen pilihan, satu baris `RG-FACT days = 7 @ops` memberi fakta bertipe JSON beserta penanggung jawab. Hubungkan nama fakta ke aturan melalui [context](#konteks-deployment-dan-peta-interaktif). Jika bukti bertentangan, periksa `audit.json` dan gunakan misalnya `--resolve-fact days=POLICY.md:1` pada triage berikutnya.
- `repo-guard triage reports --sealed` memisahkan koordinator dan reviewer dalam Bubblewrap di Linux dengan scratch tmpfs. Seluruh object store Git tersedia read-only. Untuk review API sertakan `--provider openai --model NAMA_MODEL --source --send`. Kredensial tetap di broker host. Jurnal final disalin setelah proses selesai. Mode ini menggunakan riwayat baru dan tidak mendukung dashboard lintas proses selama eksekusi.
- `--memory-mib 1024` pada `--sealed` membutuhkan systemd user scope dan cgroup v2. Jika isolasi atau pembatasan gagal, perintah berhenti.
- `repo-guard hosted --onboard`, `hosted --status` dan `hosted --alert 42` membantu koneksi GitHub Code Scanning melalui `gh`.

### Otomatisasi v8

[Workflow](.github/workflows/repo-guard.yml) memisahkan gate laporan dari sesi model. Saat membandingkan dengan `--base`, temuan identik pada baris yang tetap sama masuk `legacy`. Gunakan `--include-legacy` di CLI jika seluruh riwayat harus memengaruhi gate. Perubahan severity dan lokasi yang tidak cocok tetap dinilai. Pada PR, `--prior-head` mempertahankan temuan yang hilang jika baris sumber masih ada.

| Variabel Actions | Perilaku |
|---|---|
| `REPO_GUARD_AI` | Default mati. `true` mengaktifkan job `reviewers` di environment `repo-guard-ai`. Lindungi environment dengan persetujuan dan pembatasan branch. |
| `REPO_GUARD_PROVIDER` dan `REPO_GUARD_MODEL` | Pilih `openai` atau `anthropic` dan isi nama model yang tersedia. Simpan `OPENAI_API_KEY` atau `ANTHROPIC_API_KEY` sebagai secret jika memakai API key. |
| `REPO_GUARD_FIXES` | Default mati. `true` mengaktifkan tahap usulan dan panel patch sesudah review lengkap, tanpa menerapkan diff. |
| `REPO_GUARD_INLINE` dan `REPO_GUARD_SUGGEST` | Default mati. Aktifkan inline untuk komentar PR. Aktifkan juga AI, fixes dan suggest agar saran satu atau beberapa baris yang disetujui panel dapat dipublikasikan secara otomatis. |
| `REPO_GUARD_AGENTS`, `REPO_GUARD_BUDGET`, `REPO_GUARD_REASONING` | Default 3 sesi paralel dan estimasi 200.000 token. Kosongkan reasoning untuk Anthropic. |
| `REPO_GUARD_FORKS` dan `REPO_GUARD_BOTS` | Fork hanya menjalankan pemeriksaan lokal, atau ditolak dengan `deny`. Daftar login bot tepercaya dipisah koma. |
| `REPO_GUARD_DRAFTS` | `true` mengikutkan draft PR. Default menunggu ready for review. |
| `REPO_GUARD_SCHEDULE_FAIL_ON` | Ambang khusus jadwal dan pemicu manual v9, default mengikuti `REPO_GUARD_FAIL_ON`. |

Job `metadata` memeriksa laporan di Git. Ketika review model aktif, job `reviewers` menentukan ambang menggunakan severity efektif. Job `reports` menggabungkan status pemeriksaan. Job `fixes` memeriksa SHA-256 laporan, kelengkapan dan commit sebelum memprosesnya. Kedua job model mewajibkan sandbox Linux. Gunakan `repo-guard review-pr latest 42` untuk melihat komentar dari run `ci-review --base ...` sebelum publikasi. Lihat [keluaran composite action](action.yml) termasuk `verdict`, `skipped`, `report_sha256`, `receipt` dan jumlah per severity.

Atur variabel di tingkat repository. Job `reviewers` memerlukan bukti yang memadai dan menolak putusan yang tidak lengkap. Perbarui [kebijakan review](.github/review-policy.md) pada branch tepercaya sesuai proyek. Tahap usulan menyimpan patch di artefak Actions selama tiga hari. Artefak pada repo publik dapat dibaca pihak lain. Aktifkan hanya jika pihak yang bisa membaca artefak juga diizinkan membaca kode tersebut.

Untuk federasi Anthropic, konfigurasi aturan yang membatasi issuer, repository, environment dan audience GitHub OIDC. Isi `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_FEDERATION_RULE_ID`, `REPO_GUARD_OIDC_AUDIENCE` dan bila diperlukan `ANTHROPIC_SERVICE_ACCOUNT_ID`. Workflow memasang SDK Python resmi. Untuk CLI lokal, pasang `python3 -m pip install '.[federation]'` dari clone dan arahkan `ANTHROPIC_IDENTITY_TOKEN_FILE` ke assertion yang masih berlaku. Jika pertukaran token gagal, review ikut gagal.


### Kedalaman review

| Effort | Pemeriksaan CLI | Tambahan di sesi Codex |
| --- | --- | --- |
| `quick` | Baca metadata dan gabungkan duplikat | Ringkas cakupan, tanpa keputusan final atau patch |
| `standard` | Cek apakah file tercatat pada commit | Review desain dan bukti yang sudah dilaporkan |
| `deep` | Cek juga apakah nomor baris tersedia | Tinjau cakupan, kontrol lain, minta review patch terpisah dan jalankan tes yang tersedia |

Pilihan `auto` pada review dan triage menggunakan deep sampai 2.000 file dan standard di atasnya. Default sesi Codex dan `review` adalah `standard`. Default `ci` dan `pr` adalah `deep`. Lokasi yang cocok hanya berarti file atau baris tersedia.

## 3. CLI dan dashboard

Pemasangan plugin menyediakan skrip di dalam skill. Untuk mendapatkan perintah terminal `repo-guard`, gunakan instalasi pip berikut atau peluncur dari [referensi CLI](#referensi-cli). Contoh untuk macOS/Linux dengan Python dan Git yang sudah terhubung ke GitHub.

```bash
python3 -m venv "$HOME/.venvs/repo-guard"
source "$HOME/.venvs/repo-guard/bin/activate"
python3 -m pip install --upgrade git+https://github.com/rafaelvitoadrian/repo-guard-codex.git@v9.0.0
repo-guard --version
```

Aktifkan kembali virtual environment saat membuka terminal baru. Dari clone Repo Guard, kamu juga bisa memakai `python3 -m pip install --upgrade .` atau langsung `python3 -I -B plugins/repo-guard/skills/review-repo/scripts/guard.py --help`.

### Coba tanpa laporan sendiri

Jalankan dari root clone repo ini. Contoh menggunakan satu laporan sintetis yang berada di dalam commit.

```bash
repo-guard review tests/fixture/reports/sample.json --effort quick
repo-guard history
repo-guard dashboard
```

Gunakan Tab dan panah di dashboard layar penuh. Tekan q untuk keluar. Di menu klasik (`repo-guard dashboard --menu`), tekan `n` untuk impor, pilih nomor untuk detail, `>` atau `<` untuk ganti halaman, `r` untuk melanjutkan, `p` untuk patch, dan `v` untuk melihat diff paket yang sudah divalidasi. Tekan `b` untuk kembali, `d` dari menu utama untuk membandingkan dua review, atau `q` untuk keluar.

### Pakai di project kamu

Jalankan dari root Git project. Gunakan laporan yang sesuai dengan commit yang akan diperiksa. Contoh berikut menunjukkan beberapa perintah terpisah.

```bash
repo-guard review reports/results.sarif --effort deep
repo-guard review reports/a.json reports/b.sarif --ref HEAD --base main
repo-guard show latest
repo-guard history
repo-guard export latest hasil-review
```

`--ref` menentukan commit target dan `--base` menandai file yang berbeda dari commit pembanding. Untuk perbandingan branch sejak titik percabangan, gunakan `--base "$(git merge-base main HEAD)"`. CLI membaca pohon commit, sehingga perubahan yang belum di-commit hanya masuk melalui review lokal di sesi Codex. Tujuan ekspor harus folder baru.

**Format input.** SARIF memakai `runs[].results[]`, `ruleId`, `level` dan lokasi fisik pertama. JSON menerima array seperti contoh ini atau objek dengan kunci `findings`.

```json
[
  {"rule": "DEMO-RETENTION", "path": "sample.py", "line": 3, "severity": "low"}
]
```

Gunakan path relatif terhadap root Git dan nomor baris mulai dari 1. Maksimal 100 laporan, 8 MiB per file, 64 MiB total, dan 10.000 entri. ID memakai fingerprint dari laporan bila didukung. Jika tidak tersedia, standard dan deep menggunakan isi baris yang dirapikan, urutan kemunculannya, aturan dan path. Pergeseran nomor baris saja biasanya tidak mengubah ID. File biner, file besar, baris kosong, batas baca atau mode quick dapat memakai nomor baris sebagai cadangan. Membandingkan dengan versi 2.x bisa menghasilkan ID baru. CLI tidak menyimpan isi pesan mentah dari scanner. Tetap periksa nama file, catatan reviewer dan patch sebelum membagikannya.

## 4. Riwayat, resume, dan ekspor

```bash
repo-guard review reports/results.sarif --pause-after import
repo-guard resume latest
repo-guard history
repo-guard compare ID_LAMA ID_BARU
```

Ganti kedua ID dengan hasil `history`. Gunakan `latest` untuk review terakhir. Pilihan jeda adalah `file`, `import` dan `locations`. CLI menyimpan progres setiap selesai membaca satu file dan pada pergantian tahap. Resume menggunakan commit semula dan menolak input yang berubah. Jika file berubah, kembalikan versi semula atau mulai review baru. Resume tidak memulihkan proses model yang berhenti.

| Sumber | Lokasi hasil |
| --- | --- |
| Sesi Codex | `security/review-<waktu UTC>/` berisi STATUS.md, laporan desain, dan hasil yang relevan untuk mode tersebut |
| CLI | `.git/repo-guard/<ID>/report/` di repo biasa. Gunakan `show` untuk melihat path aktual |
| Ekspor | `index.html` untuk browser, `REPORT.md` untuk dibaca, `report.json` untuk data run dan `findings.json` untuk daftar entri |
| CI lokal | `.repo-guard/ci/` atau folder yang dipilih dengan `--output` |
| PR lokal | `.repo-guard/pr-<nomor>/<base>-<head>/` |

Jika direktori Git tidak dapat ditulis, atur `export REPO_GUARD_HOME="$HOME/.local/state/repo-guard"` secara konsisten untuk riwayat per repo. Simpan folder ini secara privat. Ekspor CLI berisi metadata dan keputusan, sedangkan narasi Codex dan file patch tetap terpisah.

## 5. GitHub Actions dan review PR

[Workflow](.github/workflows/repo-guard.yml) merespons PR yang dibuka, dibuka kembali, diperbarui, atau siap ditinjau. Workflow juga berjalan saat push ke `main` dan melalui **Actions → Repo Guard → Run workflow**. Job membaca implementasi dari commit dasar untuk PR, membandingkan laporan di kedua commit, dan tidak menjalankan kode project dari PR. Tes paket otomatis dijalankan saat push ke main.

Masukkan hanya laporan JSON atau SARIF yang aman dibagikan ke folder `reports/` dalam commit. Gunakan `reports-dir` pada workflow untuk mengganti folder. Metadata dikirim ke ringkasan job dan artefak `repo-guard-report` disimpan selama 7 hari. Secara default workflow tidak mengirim komentar atau memanggil model. Repo lain perlu memasang [composite action](action.yml) dan workflow sendiri. Menginstal plugin di Codex tidak mengubah repo lain.

- Jika laporan tidak ada, hasil mencatat bahwa pemeriksaan tidak memiliki input. Gunakan `require-reports: 'true'` untuk menggagalkan job tersebut.
- Laporan cacat menghasilkan kegagalan. Gunakan `strict: 'true'` bersama `deep` untuk menolak lokasi yang tidak dapat dikonfirmasi.
- Ringkasan membedakan entri baru, berubah, dan yang tidak muncul lagi. Hilangnya entri dari laporan belum membuktikan bahwa masalah sudah diperbaiki.
- Runner GitHub harus tersedia. Jika akun dibatasi oleh billing, gunakan pemeriksaan lokal berikut.

### Periksa PR langsung dari terminal

Gunakan GitHub CLI (`gh`) yang sudah login dan clone dengan remote `origin` yang benar. Ganti 42 dengan nomor PR. Perintah membaca metadata GitHub, mengambil commit yang belum tersedia, lalu memeriksa laporan tanpa mengganti branch.

```bash
repo-guard pr 42 --reports-dir reports --effort deep
repo-guard pr 42 --checks 5
```

Perintah kedua memeriksa hingga lima kali dengan interval 60 detik. Laporan diperbarui jika SHA dasar atau target berubah. Pemantauan berakhir saat PR ditutup, batas pemeriksaan tercapai, atau kamu menekan Ctrl+C.

Untuk membandingkan dua commit lokal yang sudah tersedia tanpa akses GitHub, jalankan

```bash
repo-guard ci --base main --head HEAD --reports-dir reports --strict --require-reports
```

## 6. Verifikasi dan patch

Di Codex, minta agen triase dan verifikator membaca bukti asli secara terpisah. Untuk review manual, gunakan nilai run, SHA lengkap dari `report.json` dan ID temuan dari `repo-guard show latest`. Simpan dua penilaian nyata dalam `decisions.json` dengan struktur berikut.

```json
{
  "run": "ID_REVIEW",
  "revision": "SHA_LENGKAP",
  "decisions": [{
    "id": "ID_TEMUAN",
    "triage": {"actor": "ID_A", "verdict": "needs-review", "evidence": "Bukti dari reviewer A"},
    "verifier": {"actor": "ID_B", "verdict": "needs-review", "evidence": "Bukti dari reviewer B"}
  }]
}
```

Pilihan verdict adalah `verified`, `unsupported` atau `needs-review`. CLI mencocokkan run, revisi, ID, dua nama berbeda dan keputusan. CLI tidak mengautentikasi identitas reviewer. Pendapat berbeda atau lokasi yang belum cocok menahan verifikasi. Jangan memakai data keputusan dari laporan yang belum dipercaya.

```bash
repo-guard decide latest decisions.json
repo-guard show latest
```

Untuk temuan terverifikasi, Codex dapat menyiapkan seri `SEC-001.patch`, `SEC-002.patch`, dan seterusnya beserta `ALL_SECURITY_FIXES.patch` di salinan terisolasi. Perintah berikut memerlukan satu ID terverifikasi per patch individual sesuai urutan nama berkas. Ganti nama direktori dan ID sesuai hasil.

```bash
repo-guard patches latest --check patches --ids ID_TEMUAN
repo-guard patches latest --show
```

Lanjutkan ke [tes regresi dan persetujuan panel](#tes-regresi-dan-persetujuan-patch). Pemeriksa menggunakan indeks dan tempat penyimpanan objek Git sementara untuk menguji kesetaraan dan pembalikan patch. Status `accepted`, `rejected`, atau `pending` hanya mencatat keputusan. Jika salinan patch tersimpan berubah, status menjadi `stale`. Mulai review baru untuk revisi paket berikutnya. Selalu jalankan tes aplikasi. Saat menerapkan secara manual, gunakan **salah satu** antara patch gabungan dan seri individual.

## Referensi CLI

Mulai dengan plugin di sesi Codex baru. Untuk mengikuti contoh terminal, pasang [CLI Python](#3-cli-dan-dashboard) atau minta Codex **“Jalankan Repo Guard install-cli dari plugin yang terpasang, lalu doctor.”** Peluncur macOS/Linux dibuat di `~/.local/bin/repo-guard` dan memakai Python dari sesi instalasi. Pastikan direktori itu ada di PATH. Ulangi setelah memperbarui plugin. Peluncur tidak menimpa executable lain. Instalasi pip menyertakan pustaka CVSS. Peluncur dari plugin memakai pustaka yang tersedia di Python tersebut.

### Dari laporan sampai patch

```text
Jalankan Repo Guard v9 dengan Vulnerability Triage untuk reports/ di HEAD.
Gunakan POLICY.md jika tersedia. Tampilkan lokasi dan prasyarat deployment,
minta penilaian severity terpisah untuk setiap reviewer, dan kelompokkan
bukti yang sama. Tunjukkan progres review di sesi ini.
Untuk temuan yang terverifikasi, lanjutkan ke Suggest Patches.
Buat perubahan minimal di salinan sementara, validasi seri dan gabungan,
lalu jalankan tes tepercaya per bagian di sandbox Linux jika tersedia.
Tampilkan status setiap patch, hasil tes, cakupan, dan lokasi laporan.
Biarkan keputusan pending. Jangan kirim ke layanan eksternal, mengubah
checkout saya, membuat komentar PR, melakukan commit atau push.
```

Jika tidak ada laporan, pilih Threat Model. Jika agen independen tidak tersedia, temuan tetap tertunda. Tidak ada biaya panel tambahan sampai kamu mengizinkan pengiriman.

### Triase, pemilihan cakupan dan konteks

```bash
repo-guard doctor
repo-guard triage reports/ --choose
repo-guard session latest
repo-guard show latest
```

Di menu klasik `repo-guard dashboard --menu`, tekan **t** untuk Vulnerability Triage atau **s** untuk Suggest Patches. Perintah `triage` melakukan impor deep dari JSON, SARIF, atau direktori laporan. Jika direktori berisi `results.sarif`, file itu dipilih agar ekspor yang sama tidak dihitung berkali-kali. Untuk input campuran, sebutkan file satu per satu. Laporan lama dari luar jurnal perlu diverifikasi kembali.

- `--choose` menampilkan komponen tingkat atas dan dokumen yang dapat dipilih dengan nomor. Untuk otomatisasi gunakan misalnya `--scope src/api --scope src/jobs --doc SECURITY.md`. Pilih `/` untuk file langsung di root. Filter diterapkan pada entri laporan. Statistik komponen dikelompokkan di tingkat atas.
- Pilih maksimal sepuluh dokumen teks terlacak per run, masing-masing maksimal 16 KiB. Dokumen terpilih ikut masuk ke pratinjau dan permintaan panel. Seluruh bukti satu panel harus muat dalam 48.000 karakter JSON.
- `session latest --follow --seconds 30` mengirim pembaruan JSON ringkas ke terminal atau sesi agen. Skill Codex dapat menampilkan ringkasannya dalam percakapan. Untuk layar penuh, buka `dashboard latest` di terminal kedua. Tab Map menampilkan peran aktif di samping komponen yang diperiksa. Codex tidak mendapat panel UI permanen dari plugin ini.

### Verifikasi dari revisi Git

```bash
repo-guard panel latest ID_TEMUAN --source --evidence bukti.txt
repo-guard batch latest --source --evidence-dir bukti --input-rate 1 --output-rate 4
```

Ganti ID dengan hasil `show`. Opsi `--source` mengambil baris yang dilaporkan dengan default empat baris di setiap sisi (atur lewat `--radius 0..100`) pada commit tersimpan. Perubahan lokal diabaikan. Jika dipakai tanpa `--evidence-dir`, batch mencakup semua entri tertunda yang terpilih, maksimal 100. Tanpa `--source`, sertakan berkas bukti. Periksa pratinjau untuk setiap pengiriman. Dokumen dan source mungkin mengandung informasi privat meskipun penyaringan kredensial aktif.

Batch menampilkan perkiraan token dan USD untuk semua panel sebelum mulai. Tarif contoh dalam USD per juta token. ETA memakai median durasi panel yang sudah selesai dalam run itu. Tanpa riwayat atau tarif, angka yang belum diketahui ditandai `unknown`. Tanpa `--resume-agents`, anggaran batch diperiksa sebelum permintaan pertama. Pada resume, anggaran diperiksa per panel.

```bash
repo-guard batch latest --source --evidence-dir bukti --budget 50000 --send
```

Jika proses berhenti di tengah jalan, gunakan lagi perintah yang sama dengan `--resume-agents`. Peran yang memberi respons lengkap dapat dipakai kembali bila revisi, bukti, target, provider, model, konfigurasi dan hash paket masih cocok. Dua suara bertentangan tidak dihapus. Panel yang semua perannya sudah selesai perlu penilaian baru jika ingin dipertimbangkan kembali. Anggaran ketat menolak penggunaan yang tidak diketahui.

Untuk memeriksa ulang run lama dalam satu langkah, gunakan ID dari `history`.

```bash
repo-guard reverify ID_LAMA reports/ --ref HEAD --source --doc POLICY.md
```

Perintah ini membuka run baru dan menyiapkan batch khusus temuan lama. Temuan terverifikasi yang hilang dari laporan baru dapat diperiksa ulang jika objek file Git masih identik. Lokasi yang berubah perlu bukti terkini. Gunakan `--scope` lagi untuk membatasi cakupan run baru. Sesudah memeriksa pratinjau, gunakan `repo-guard batch latest --recheck --source --send` bila pengiriman diizinkan. Untuk impor saja tersedia `triage reports/ --revisit ID_LAMA`. Suara lama tidak diwariskan ke revisi baru.

### Cara membaca keputusan

- Reviewer memberikan severity secara terpisah dari keputusan. Gunakan `severity` di tiap objek triage dan verifier pada keputusan manual. Nilai yang didukung adalah `unknown`, `info`, `low`, `medium`, `high` atau `critical`. Jika ada minimal dua rating, prioritas maksimum yang bisa diberikan harus didukung sedikitnya dua reviewer. Jika hasil terverifikasi belum memiliki rating efektif, gate kembali memakai severity sumber.
- Berikan vektor CVSS 4.0 melalui `cvss_vector` pada entri JSON atau `properties.cvss_vector` di SARIF. Repo Guard menghitung skor dan kategori dengan `cvss==3.6`. Jika modul tidak tersedia, vektor disimpan sebagai belum dihitung. Periksa dengan `doctor`. Nilai CVSS tidak dibuat dari label severity.
- Jika produsen tidak memberi `root_cause`, kesamaan aturan dan himpunan alasan independen yang lengkap dapat mengelompokkan entri terverifikasi. Untuk aturan dan komponen yang sama, Repo Guard juga membandingkan konsep serta angka yang disepakati reviewer. Periksa tiap lokasi sebelum menyatukan perbaikan.
- Hasil `unsupported` yang disepakati disimpan dengan suppression eksternal di SARIF. Entri `needs-review` tetap terlihat. Dukungan suppression berbeda antarpenampil.

| Berkas tambahan | Isi |
| --- | --- |
| `TRIAGE.md` | Prioritas perbaikan dan status semua entri |
| `PRECONDITIONS.md` | Syarat tiap aturan, fakta lingkungan yang diberikan, dan ketidakcocokan |
| `COVERAGE.md` | File per komponen, jumlah entri, keputusan dan alasan pengecualian |
| `PATCH_STATUS.md` | Status usulan, hambatan pembuatan, alasan panel dan penolakan pengguna |
| `audit.json` | Revisi, hash input dan dokumen, suara, hash patch, riwayat PR dan hasil gate CI jika tersedia |

### Membuat dan menguji usulan

```bash
repo-guard suggest-patches latest
repo-guard suggest-patches latest --edits usulan
repo-guard patches latest --show
```

Perintah pertama menampilkan ID yang terverifikasi. Skill Codex dapat menulis **isi penuh file sesudah koreksi** ke `usulan/ID_TEMUAN.txt` dalam lokasi privat. Perintah kedua membuat diff dari file itu, memeriksa kesetaraan dan reversibilitas, lalu menyimpan paket pending. Untuk hasil triase, buat perubahan pada HEAD yang sama. Untuk laporan Git biasa, HEAD dapat berupa turunan jika file terkait tetap sama. Pastikan file terpilih bersih saat review dan saat membuat usulan. Untuk perubahan lintas file atau berurutan, gunakan [edit JSON](#menyiapkan-patch). Untuk nama file khusus, gunakan seri manual pada [langkah 6](#6-verifikasi-dan-patch).

```bash
repo-guard doctor --sandbox
repo-guard regress --each --isolated --trace-python latest -- python3 -m unittest discover
```

- Dengan `--each`, tes dijalankan sebelum dan sesudah setiap bagian dalam urutan penerapan, kemudian pada paket lengkap. Periksa catatan masing-masing `SEC-NNN.md`. Tes yang gagal sesudah perubahan menahan penerimaan.
- `--trace-python` mengukur baris tambahan yang dijalankan oleh proses utama `python3 -m MODULE` pada diff satu file Python. Untuk patch lain atau hasil yang tidak tersedia, cakupan tidak diklaim. Pengukuran juga menghitung baris baru yang tidak dapat dieksekusi dalam penyebut.
- Untuk memeriksa perilaku yang **harus tetap sama**, jalankan misalnya `repo-guard regress --behavior --isolated latest -- python3 contoh_output.py` dengan program deterministik milik project. Exit code harus nol pada kedua versi dan hash stdout dan stderr harus cocok. Jangan gunakan pemeriksaan kesamaan untuk keluaran yang memang sengaja diubah.
- `--isolated` pada tes memakai bubblewrap di Linux. Salinan kerja bersifat sementara, tanpa riwayat Git, dengan jaringan dan namespace terpisah. Gunakan dependensi yang tersedia di lingkungan tersebut. Tanpa opsi ini perintah tes memiliki akses host. Isolasi tidak membatasi pemakaian CPU, memori, atau ruang disk secara menyeluruh.

Lanjutkan ke [panel persetujuan](#tes-regresi-dan-persetujuan-patch). Untuk menolak serta menyimpan alasan gunakan `repo-guard patches latest --mark rejected --reason "Tes kontrak belum lulus"`.

### GitHub dan layanan terpusat

```bash
repo-guard hosted
repo-guard hosted --latest-commit HEAD --import-report
repo-guard suggest-pr ID_RUN_PATCH 42
```

`hosted --sarif FILE` hanya membaca ekspor lokal. Mode GitHub dari `hosted` menggunakan `gh` dengan izin baca GitHub Code Scanning. Impor mencocokkan SHA dari instance terbaru tiap alert terbuka dan membuat run baru. Contoh `suggest-pr` berdiri sendiri. Gunakan ID run patch yang sudah diterima saat memanggil `suggest-pr` jika `latest` berubah.

`suggest-pr` membuat pratinjau GitHub suggestion untuk patch yang sudah diterima pada HEAD PR yang sama. Penggantian satu atau beberapa baris harus berada sepenuhnya dalam diff PR. Batasnya 20 saran. Tinjau ringkasan untuk blok yang tidak dapat ditampilkan. Tinjau privasi isinya. Tambahkan `--publish` hanya untuk benar-benar mengirim review. Tidak ada perubahan yang diterapkan otomatis.

Review `pr` menyimpan daftar unresolved per PR secara lokal. Workflow memakai `prior-head` untuk memeriksa push sebelumnya pada event synchronize. Temuan pada baris yang sama dapat tetap memblokir meskipun laporan baru tidak menyebutkannya dan baris lain telah berubah. Perubahan di baris terkait diberi tanda perlu diperiksa lagi. Gunakan `ci --prior-head SHA_LAMA --fail-on high` untuk menguji. Workflow juga menjalankan job reports pada `merge_group` dengan kode pemeriksa dari base SHA. Aktifkan check wajib di ruleset untuk memberlakukan gate.

### Provider tambahan dan OIDC

Gunakan `--provider` dan `--model` pada panel atau batch. Semua provider API bisa memakai `--isolated` di Linux. Setiap proses reviewer mulai dari penyusunan prompt sampai validasi suara dijalankan dalam sandbox. Hanya proses induk memiliki akses kredensial dan mengirim permintaan ke provider. Layanan model tetap berjalan di luar mesin. Isolasi ini tidak membungkus sesi Codex induk.

| Provider | Persiapan |
| --- | --- |
| `bedrock` | Pasang `python3 -m pip install 'boto3>=1.35,<2'` di environment CLI. Siapkan region dan kredensial AWS SDK. Pilih ID model Bedrock Converse. |
| `vertex` | Siapkan gcloud dengan Application Default Credentials, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, dan ID model Gemini. |
| `foundry` | Azure CLI terautentikasi, `AZURE_FOUNDRY_RESOURCE`, dan nama deployment yang mendukung OpenAI v1 Chat Completions. |
| `gateway` | Masukkan base URL HTTPS tepercaya di `REPO_GUARD_GATEWAY` misalnya `https://gateway.example.org/v1`, dan kunci khusus di `REPO_GUARD_GATEWAY_KEY`. Jalur `/chat/completions` ditambahkan otomatis. Tidak mengikuti redirect. |

[Workflow federasi](.github/workflows/cloud-review.yml) hanya berjalan manual dari main saat `REPO_GUARD_FEDERATED=true` dan pengiriman dikonfirmasi. Buat environment terlindungi `repo-guard-ai`, batasi ke repo dan branch main, lalu beri izin pemanggilan model minimum. Siapkan `reports/NAMA.json` dan `review-evidence/ID.txt` yang aman disimpan di Git. Pilih provider, nama laporan dan ID temuan di Actions. Gunakan variabel GitHub berikut sesuai pilihan.

- AWS memakai `RG_AWS_ROLE`, `RG_AWS_REGION`, `RG_BEDROCK_MODEL`. Konfigurasikan trust GitHub OIDC untuk audience `sts.amazonaws.com` dan subject environment tersebut.
- Google Cloud memakai `RG_GCP_POOL_PROVIDER`, `RG_GCP_ACCOUNT`, `RG_GCP_PROJECT`, `RG_GCP_REGION`, `RG_VERTEX_MODEL`. Hubungkan Workload Identity Federation ke service account yang dibatasi berdasarkan identitas repo.
- Foundry memakai identitas Azure dari [panduan OIDC](#gate-code-scanning-dan-oidc), ditambah `AZURE_FOUNDRY_RESOURCE` dan `RG_FOUNDRY_MODEL`.

## Referensi review dan biaya

### Mulai dari satu prompt

Setelah plugin terpasang, buka sesi Codex baru dari project. Tempel ini untuk review defensif dengan laporan yang sudah ada.

```text
Jalankan Repo Guard dengan Scan Codebase dan effort deep di HEAD.
Petakan arsitektur dan batas kepercayaan. Periksa laporan JSON atau SARIF
di reports/ dan cocokkan dengan revisi ini. Kelompokkan penyebab yang sama.
Minta agen independen memeriksa bukti tiap temuan dan verifikasi ulang
temuan lama. Untuk kasus yang disepakati, siapkan patch per temuan dan
gabungan di salinan sementara. Jalankan tes regresi tepercaya sebelum dan
sesudahnya. Tampilkan hasil tes, skor, cakupan, keputusan dan lokasi file.
Biarkan patch pending untuk panel. Jangan kirim data ke API eksternal,
menerapkan patch ke checkout saya, atau melakukan push.
```

Tanpa laporan, kamu tetap bisa meminta peta dan wawancara STRIDE. Untuk menjalankan contoh terminal di bawah, pasang juga [CLI Python](#3-cli-dan-dashboard). Semua contoh dijalankan dari root Git. Ganti nama file dan ID sesuai output. Contoh yang memakai `--send` mengirim data dan dapat menimbulkan biaya.

### Peta, konteks, dan aktivitas

```bash
repo-guard discover
repo-guard interview --save
repo-guard review reports/results.sarif reports/temuan.json --effort deep
repo-guard show latest
repo-guard dashboard latest
```

- `discover` menginventarisasi nama dokumen, direktori dan penanda teknologi pada commit. Impor standard dan deep mencatat hasilnya otomatis. Isinya tidak dibaca sebagai instruksi atau dikirim ke model.
- `interview` menanyakan lingkungan, aset, batas, komponen, dependensi dan enam kategori STRIDE. Tanpa `--save` hasilnya hanya tampil di terminal. Opsi simpan menulis `THREAT_MODEL.md` dan memperbarui lingkungan, catatan serta komponen di `context.json` pada direktori jurnal. Lingkungan dan kebutuhan deployment tetap perlu dikonfirmasi pemilik project.
- Di terminal dengan curses, gunakan **Tab**, **←/→** atau **h/l** untuk berpindah antara Findings, Map, Votes, Activity, dan Patches. Gunakan **↑/↓**, **j/k** atau Page Up/Down untuk menggulir. Di Map, **Enter** membuka direktori dan **Esc** kembali. Tekan **q** untuk keluar. Panel diperbarui setiap setengah detik. Jalankan di terminal kedua selama review. Untuk membuka menu klasik pakai `dashboard --menu`.
- Peta menampilkan struktur commit dan dependensi yang kamu nyatakan. Jumlah temuan mengikuti jurnal. Untuk peta HTML yang bisa dibuka di browser gunakan `repo-guard map latest`.

### Membaca hasil

| Kolom | Arti |
| --- | --- |
| `severity` | Di `report.json`, dampak asli dari laporan. Di ekspor verified, nilai hasil review dengan dampak asli di `source_severity`. |
| `rigor` | Skor kelengkapan bukti 0–100. File cocok bernilai 20, baris cocok menambah 10, setiap reviewer berbeda dengan alasan bernilai 20 sampai tiga reviewer, kesepakatan akhir menambah 10. |
| `confidence` | Keyakinan review lokal. Keputusan yang disepakati dengan lokasi cocok mendapat `medium`, atau `high` saat skor ≥90. Jika suara berbeda, lokasi tidak cocok atau fakta deployment bertentangan, hasilnya `low`. |
| `assessed_severity` | Prioritas tindak lanjut. Untuk `verified` dengan keyakinan tinggi, nilai awal dibatasi oleh dampak asli dan rating yang didukung dua reviewer. Pada keyakinan sedang, critical menjadi high dan high menjadi medium. Kasus lain yang belum cukup terbukti mendapat `unrated`. |
| `coverage` | Jumlah entri unik, lokasi cocok, entri dengan minimal dua reviewer, dan keputusan yang disepakati. Angka ini mengukur laporan yang diberikan. |
| `cause_groups` | Kelompok berdasarkan ID penyebab yang diberikan produsen di `root_cause` (SARIF memakai `properties.root_cause`). ID penyebab diubah menjadi hash. Semua lokasi dan bukti tetap tersedia. |

Skor membantu memilih urutan pemeriksaan. Skor 100 tidak menjamin temuan benar. Semakin lengkap bukti awal, semakin berguna verifikasi independen.

### Batch dan verifikasi ulang

Impor menerima banyak file sekaligus. Pada impor berikutnya dengan lokasi input, base, dan effort yang sama, Repo Guard mencari run lengkap terakhir. Ia memeriksa ulang lokasi serta deployment dan mencocokkan ID, aturan dan path temuan terdahulu. Temuan terverifikasi yang muncul kembali menunggu suara baru. Lihat `reverification` dan `recheck` di `report.json`. Entri yang hilang tetap perlu ditinjau.

Siapkan bukti terkini per ID, misalnya `bukti/0123456789abcdef.txt`. Gunakan persyaratan, cuplikan yang relevan dan hasil tes yang sudah disaring. Hindari rahasia. Direktori ini tidak dipilih otomatis dari project.

```bash
repo-guard batch latest --evidence-dir bukti
repo-guard batch latest --evidence-dir bukti --recheck
```

Perintah pertama menampilkan pratinjau semua ID tertunda yang punya bukti. Perintah kedua membatasi ke antrean verifikasi ulang. Sesudah memeriksa pratinjau, jalankan perintah berikut hanya bila kamu mengizinkan pengiriman. Hapus `--recheck` untuk memproses semua ID tertunda yang punya bukti.

```bash
repo-guard batch latest --evidence-dir bukti --recheck --budget 50000 --send
```

Maksimal 100 ID per batch. Antrean memproses beberapa ID secara paralel dengan batas bersama `--agents`. Entri tanpa bukti tetap menunggu. Batch biasa diperiksa terhadap estimasi total sebelum mengirim. Jika penggunaan aktual melewati estimasi, perintah berikutnya dapat tertahan dan hasil sebelumnya tetap tersimpan. Gunakan ID run spesifik bila beberapa review berjalan.

### Provider, biaya dan isolasi

`panel` dan `batch` memiliki opsi yang sama. Default memakai Codex CLI. Untuk API, gunakan nama model atau deployment yang tersedia di akunmu. Siapkan kredensial di lingkungan terminal, hindari menyimpannya di repo.

| Provider | Konfigurasi |
| --- | --- |
| `codex` | Login Codex CLI. Model opsional. Setiap peran memakai sesi ephemeral di direktori sementara dengan sandbox read-only dan shell dinonaktifkan. |
| `openai` | `OPENAI_API_KEY`, model Chat Completions yang mendukung JSON mode dan `max_completion_tokens`. |
| `anthropic` | `ANTHROPIC_API_KEY` dan model Messages API dengan keluaran JSON. |
| `azure` | Azure CLI sudah login, `AZURE_OPENAI_RESOURCE` berisi nama resource, `--model` berisi nama deployment Azure OpenAI. |

```bash
repo-guard panel latest ID_TEMUAN --evidence bukti.txt \
  --provider openai --model NAMA_MODEL --budget 25000 --max-output 1024 \
  --input-rate 1 --output-rate 4 --isolated
```

Contoh ini hanya pratinjau. Tambahkan `--send` setelah meninjau datanya. Tarif 1 dan 4 hanya ilustrasi dalam USD per sejuta token. Ganti dengan tarif akunmu. Estimasi memakai input dan output yang dilaporkan, tanpa diskon cache atau biaya lain. Jika data penggunaan tidak tersedia, estimasi ikut kosong.

`--budget` memeriksa total token run yang tercatat ditambah perkiraan untuk panel berikutnya. Perkiraan menjumlahkan panjang JSON dalam byte, cadangan 1.024 token dan batas output per sesi yang direncanakan. Proses menolak memulai panel baru bila penggunaan sebelumnya tidak diketahui atau anggaran tidak cukup. Penggunaan aktual bisa berbeda, terutama pada Codex CLI. Ini bukan batas tagihan. `--max-output` membatasi respons API dan hanya digunakan untuk perkiraan pada Codex.

Dengan `--isolated` di Linux, bubblewrap memisahkan setiap proses reviewer API dari direktori project, kredensial serta jaringan. Proses induk mengirim teks lewat HTTPS ke provider pilihan. Model tetap berjalan di layanan provider tanpa akses tool. Mode ini gagal jika isolasi tidak tersedia. Codex CLI menggunakan sandbox bawaannya. Untuk perintah tes, pilih `regress --isolated` secara terpisah.

### Tes regresi dan persetujuan patch

Setelah `patches --check` pada [langkah 6](#6-verifikasi-dan-patch), jalankan tes yang memang kamu percaya. Ganti command contoh sesuai project.

```bash
repo-guard regress --timeout 300 latest -- python3 -B -m unittest discover
repo-guard panel latest patch --evidence hasil-tes.txt
```

`regress` menjalankan perintah pilihanmu dua kali dalam clone sementara yang berbeda, sebelum dan sesudah patch gabungan. Clone dihapus saat proses selesai. Ini menjalankan kode project dengan akses host dan jaringan. Hindari kode yang belum dipercaya. Jurnal menyimpan hash perintah dan patch, durasi serta exit code, tanpa stdout atau stderr. Siapkan ringkasan tes sendiri di `hasil-tes.txt` untuk melengkapi hasil yang dicatat otomatis.

Setelah pratinjau sesuai, izinkan panel menilai paket. Pilih `accepted` hanya jika kamu memang menyetujui hasilnya.

```bash
repo-guard panel latest patch --evidence hasil-tes.txt --send
repo-guard patches latest --mark accepted
repo-guard export latest hasil-review
```

Tiga peran harus menyetujui paket yang sama melalui sesi berbeda. Persetujuan terikat ke run, revisi, urutan, hash semua patch dan riwayat tes. Tes baru mengembalikan keputusan ke pending. Kegagalan pascapatch yang belum diselesaikan mencegah penerimaan. Jika belum ada tes, indeks menandainya secara eksplisit. Persetujuan v3 tanpa bukti panel yang terikat perlu diperiksa ulang. Keputusan tidak menerapkan perubahan ke project.

Buka `PATCH_INDEX.md` dan `SEC-NNN.md` di folder laporan untuk urutan, catatan, hash dan hasil tes. Diff mentah tetap privat di folder patch. Setiap folder laporan baru memiliki `.gitignore` yang mengabaikan isinya. File yang sudah dilacak Git tetap dilacak.

### Gate, Code Scanning dan OIDC

```bash
repo-guard gate latest --fail-on high --min-confidence medium
repo-guard ci --fail-on high --min-confidence high --require-reports
```

`gate` dan `ci-review` memakai keyakinan reviewer, severity efektif dan mengecualikan keputusan `unsupported`. Perintah `ci` dan `pr` tanpa model memakai severity sumber dan keyakinan dari penerbit laporan, melalui `confidence` atau `source_confidence` di JSON dan `properties.source_confidence` di SARIF. Nilai kosong atau tidak dikenal tetap diperiksa terhadap ambang severity. Biarkan default `any` jika input berasal dari pihak yang dapat mengubah laporan. Jangan gunakan laporan PR yang tidak tepercaya sebagai satu-satunya kontrol merge.

- Untuk mengunggah SARIF ke GitHub Code Scanning, aktifkan fitur tersebut di repo dan set `REPO_GUARD_SARIF=true`. Hanya job khusus di main dengan input laporan yang mengunggah hasil. Job ini memerlukan `security-events: write`. Repo privat memerlukan akses GitHub Code Security yang sesuai.
- Untuk OIDC, gunakan [workflow Azure manual](.github/workflows/azure-review.yml). Buat environment GitHub `repo-guard-ai` khusus main dengan persetujuan reviewer. Di Entra ID buat federated credential dengan issuer `https://token.actions.githubusercontent.com`, subject `repo:OWNER/REPO:environment:repo-guard-ai`, audience `api://AzureADTokenExchange`. Beri identitas akses Cognitive Services OpenAI User pada resource tujuan.
- Isi variabel Actions `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_OPENAI_RESOURCE`, `AZURE_OPENAI_DEPLOYMENT`. Aktifkan variabel repo `REPO_GUARD_AZURE=true`. Workflow memakai token sementara dari Azure CLI tanpa menyimpan client secret.
- Siapkan laporan yang aman dibagikan di `reports/` dan bukti yang aman di `review-evidence/ID.txt` pada commit main. Jalankan **Actions → Repo Guard Azure review** dengan nama file laporan, ID hasil deep, dan centang konfirmasi pengiriman. Tiga permintaan berbayar akan dikirim. Artefak disimpan satu hari. Pengaturan ini terpisah dari workflow rutin.

## Referensi operasional

Setelah memperbarui marketplace, **perbarui juga CLI** jika kamu memakai perintah terminal. Aktifkan virtual environment dari langkah 3, kemudian jalankan

```bash
python3 -m pip install --upgrade git+https://github.com/rafaelvitoadrian/repo-guard-codex.git
repo-guard --version
```

### Konteks deployment dan peta interaktif

Simpan fakta yang boleh dibagikan saja. Lihat [contoh JSON](examples/context.json). Di root repo yang ingin diperiksa, sesuaikan file dan jalur laporan berikut.

```bash
repo-guard context --set deployment.json
repo-guard context
repo-guard review reports/results.sarif --effort deep
repo-guard show latest
repo-guard map latest
repo-guard export latest hasil-baru
```

Buka file HTML dari perintah `map`. Klik komponen untuk mengikuti hubungan masuk dan keluar, atau perluas direktori untuk melihat file, ukuran dan jumlah entri. Daftar file berasal dari commit Git. Relasi layanan berasal dari `components` yang kamu deklarasikan.

Konteks disimpan per repo di penyimpanan lokal Repo Guard. Tiap review baru menyimpan salinan konteks. `repo-guard context --clear` menghapus default untuk review berikutnya. Kolom `deployment` membandingkan `facts` dengan `requires` untuk setiap ID aturan. Nilai dan tipe harus cocok. `matches` berarti semua cocok, `mismatch` berarti ada perbedaan dan `unknown` berarti fakta atau syarat belum lengkap. Ini pemeriksaan deklarasi, tanpa koneksi ke produksi atau penghapusan temuan otomatis. CI tidak memakai konteks lokal.

### Panel agen, voting dan token

Masuk ke Codex CLI dengan akun yang aktif. Siapkan file bukti teks yang memuat persyaratan, bukti relevan dan hasil tes. Gunakan ID entri dari `repo-guard show latest`. Mulai dengan pratinjau berikut.

```bash
repo-guard panel latest ID_TEMUAN --evidence bukti.txt
```

Periksa data yang akan dikirim. Untuk menjalankan **tiga sesi Codex berbayar** secara paralel pada satu temuan yang sudah dilaporkan, tambahkan `--send`. Batas waktu default 180 detik per agen. Tiga sesi berarti tiga pemakaian model, mengikuti paketmu.

```bash
repo-guard panel latest ID_TEMUAN --evidence bukti.txt --send
```

Gunakan terminal kedua untuk memantau. Tekan Ctrl+C untuk keluar dari tampilan pemantauan. Di layar penuh pilih Votes atau Activity. Pada `dashboard --menu`, pilih nomor review lalu tekan `a`.

```bash
repo-guard live latest
repo-guard live latest --once
```

Panel menampilkan status, durasi, keputusan dan token dari event Codex. Total menjumlahkan input dan output saat tersedia, tanpa menghitung ulang cache. Tanda `?` berarti tidak ada data. Angka ini hanya mencakup proses panel, bukan seluruh sesi pengguna atau tagihan akun.

Panel memakai tiga ID sesi berbeda dan mensyaratkan kesepakatan penuh. Jika salah satu gagal, ada perbedaan pendapat, atau bukti tidak cukup, keputusan tetap `needs-review`. Mode quick tidak menerbitkan keputusan. Hindari dua penulis aktif pada run yang sama. Panel CLI dan impor manual pada langkah 6 adalah dua jalur berbeda.

Setelah paket patch berhasil divalidasi memakai `patches --check`, gunakan panel khusus untuk menilai cakupan perubahan, regresi, dan kebijakan. Pratinjau memuat **diff gabungan**. Perintah kedua mengirim diff dan bukti ke tiga sesi baru.

```bash
repo-guard panel latest patch --evidence hasil-tes.txt
repo-guard panel latest patch --evidence hasil-tes.txt --send
repo-guard patches latest
```

Panel wajib untuk penerimaan. Hanya persetujuan bulat yang memungkinkan penandaan `accepted`. Keputusan pengguna tetap terpisah. Panel tidak menjalankan tes atau menerapkan patch. Ia membaca bukti yang disediakan, termasuk hasil tes jika ada.

### Hasil dan privasi

Ekspor menyertakan `findings.jsonl` (satu entri per baris) dan `results.sarif` (SARIF 2.1.0) di samping empat file sebelumnya. Periksa hasil sebelum mengunggahnya. Repo Guard menyamarkan pola kredensial umum seperti token GitHub, JWT, header Authorization, kata sandi dan blok private key pada ekspor serta pratinjau panel. Penyaringan berbasis pola tidak menjamin semua rahasia terdeteksi. Jangan sertakan rahasia di input, fakta, path, atau bukti. Jurnal internal, file asli dan patch mentah harus tetap privat.

### Jadwal, gate dan komentar PR

Workflow berjalan setiap **Senin 03.17 UTC (10.17 WIB)**, selain pemicu pada langkah 5. Jadwal memakai branch default dan membaca laporan yang di-commit. GitHub Actions memerlukan runner dan kuota akun. Konfigurasi opsional di **Settings → Secrets and variables → Actions → Variables** berlaku untuk run berikutnya.

| Variabel | Default | Fungsi |
| --- | --- | --- |
| `REPO_GUARD_FAIL_ON` | `high` | Gagalkan check untuk entri yang termasuk cakupan gate di ambang ini atau lebih tinggi. Pilihan `off`, `info`, `low`, `medium`, `high`, `critical`. Saat aktif, level tidak dikenal juga gagal. |
| `REPO_GUARD_MIN_CONFIDENCE` | `any` | Ambang keyakinan reviewer untuk panel dan penerbit untuk metadata. Pilihan any, low, medium, high. |
| `REPO_GUARD_SARIF` | `false` | Unggah SARIF dari main ke Code Scanning. |
| `REPO_GUARD_AZURE` | `false` | Izinkan workflow manual OIDC Azure. |
| `REPO_GUARD_REQUIRE_REPORTS` | `false` | Set `true` untuk mewajibkan setidaknya satu laporan. |
| `REPO_GUARD_INLINE` | `false` | Set `true` hanya untuk mengizinkan komentar otomatis di PR dari repo yang sama. Job ini memerlukan izin tulis PR. |

Gate menghasilkan kode 3 untuk pelanggaran kebijakan dan kode 2 untuk kegagalan validasi. Perintah `ci-review` memakai ambang `high` secara default. Agar check yang gagal benar-benar mencegah merge, admin harus mewajibkan check **reports** dari workflow Repo Guard di ruleset branch tujuan. Pastikan runner dapat berjalan lebih dulu. Gunakan laporan tepercaya karena pengecekan berasal dari isi laporan, tanpa autentikasi penerbit.

```bash
repo-guard ci --fail-on high --require-reports --strict
repo-guard pr 42 --inline
```

Periksa `inline.json` di folder hasil PR. Untuk benar-benar mengirim komentar gunakan `repo-guard pr 42 --publish`. Hanya entri baru dengan lokasi cocok pada baris yang ditambahkan yang dipilih, maksimal 20 per pemeriksaan. Penanda berdasarkan SHA dan ID dipakai untuk menghindari pengulangan. Komentar tidak memuat pesan mentah laporan.

### Isolasi lokal

Pada Linux dengan bubblewrap, user namespace, Git dan Python 3.9+ di /usr/bin, jalankan dari root repo dengan direktori tujuan baru.

```bash
repo-guard ci --isolated --output hasil-isolasi --strict --require-reports
```

Proses pembaca laporan memakai namespace terpisah, tanpa jaringan, dengan lingkungan bersih, objek Git dan paket read-only, serta ruang kerja sementara. Hasil laporan, audit dan .gitignore disalin keluar. Perintah gagal jika isolasi tidak tersedia. Untuk koordinator dengan API, gunakan `--sealed` di Linux dengan tmpfs dan bubblewrap. Contoh berikut mengirim data ke API berbayar. Siapkan `OPENAI_API_KEY` serta `MODEL` di lingkungan tepercaya. Jalankan `draft` hanya jika ada temuan verified dan review sudah lengkap.

```bash
repo-guard ci-review --sealed --source --send --provider openai --model "$MODEL" --evidence POLICY.md --output hasil-panel
repo-guard draft latest --sealed --send --provider openai --model "$MODEL" --evidence POLICY.md
```

Broker HTTPS berjalan di host. Mode sealed tidak mendukung provider Codex CLI, ekspor konektor atau tes kustom di dalam koordinator.

## 7. Pengujian

Dari root repo plugin, jalankan

```bash
python3 -B -m unittest discover -s tests -v
bash tests/smoke.sh
bash tests/action.sh
# Linux dengan bubblewrap
RG_BWRAP_TESTS=1 python3 -B -m unittest discover -s tests -v
bash tests/isolation.sh
```

Tes pertama menggunakan repo sementara, event Codex simulasi, respons API tiruan, dan GitHub CLI tiruan untuk publikasi komentar. Tes kedua memerlukan Codex CLI dan menginstal plugin di konfigurasi sementara. Tes ketiga menjalankan langkah shell composite action secara lokal. Dua perintah terakhir memeriksa isolasi CI, sesi agen dengan transport API tiruan, serta regresi dan cakupan baris per patch di bubblewrap. Pengujian lokal ini tidak memverifikasi autentikasi live atau kuota cloud. Lihat [catatan uji multi-agent](tests/MULTI_AGENT.md) untuk membedakan pengujian dengan agen sungguhan dari simulasi otomatis.
