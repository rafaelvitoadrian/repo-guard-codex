# Repo Guard untuk Codex

**Versi 3.0.0** · [Instalasi](#1-install-di-codex) · [Contoh prompt](#2-cara-menggunakan) · [CLI dan dashboard](#3-cli-dan-dashboard) · [Review PR](#5-github-actions-dan-review-pr) · [Patch](#6-verifikasi-dan-patch)

Repo Guard membantu kamu memetakan arsitektur, menilai kontrol, memeriksa laporan keamanan yang sudah tersedia, dan meninjau patch tanpa mengubah kode asli. Implementasi ini independen dan tidak terhubung dengan Claude Security. Repo Guard tidak berburu kerentanan baru secara otomatis.

- **Plugin Codex** memandu review desain, koordinasi agen bila tersedia, verifikasi bukti, usulan perbaikan dan pengujian. Sesi ini memakai kuota Codex.
- **CLI Python** mengimpor laporan, memeriksa lokasi di Git, menyimpan riwayat, membandingkan hasil dan memvalidasi patch. Hanya perintah `panel --send` yang memanggil model. Perintah `pr` mengakses GitHub.
- **GitHub Action** membandingkan laporan yang masuk ke Git, memberi ringkasan di halaman run, dan menyediakan artefak bila runner tersedia.

[Baca fitur 3.0](#fitur-30) · Dashboard live, panel agen, ekspor SARIF, peta interaktif, dan kebijakan CI.

## 1. Install di Codex

Gunakan Codex CLI yang mendukung `codex plugin`, Git, dan Python 3.9+. Pastikan Git di terminalmu sudah punya akses baca ke repo privat ini.

**Instalasi pertama**

```bash
codex plugin marketplace add https://github.com/rafaelvitoadrian/repo-guard-codex.git
codex plugin add repo-guard@rafael-tools
```

**Sudah memakai versi lama dari GitHub?** Jalankan perintah ini lalu buka sesi Codex baru.

```bash
codex plugin marketplace upgrade rafael-tools
codex plugin add repo-guard@rafael-tools
codex plugin list
```

Pastikan `repo-guard@rafael-tools` berstatus `installed, enabled` dengan versi 3.0.0. Jika marketplace kamu berasal dari folder lokal, perbarui folder itu dengan `git pull --ff-only` atau ekstrak ZIP terbaru, lalu jalankan kembali `codex plugin add repo-guard@rafael-tools`.

<details>
<summary>Instalasi lokal dari clone atau ZIP</summary>

Buka terminal macOS atau Linux di folder berisi README ini, termasuk folder tersembunyi `.agents`. Pertahankan folder tersebut sebagai sumber marketplace.

```bash
codex plugin marketplace add "$PWD"
codex plugin add repo-guard@rafael-tools
```

</details>

## 2. Cara menggunakan

Buka sesi Codex baru di project kamu, lalu ketik

```text
Jalankan Repo Guard
```

### Pilihan mode

- **Scan Codebase** — review seluruh project yang dapat diakses.
- **Scan Changes** — review branch, PR, commit, atau perubahan lokal.
- **Threat Model** — pemetaan arsitektur, diagram Mermaid dan STRIDE.
- **CI Review** — verifikasi temuan keamanan yang tersedia.

Jika menu tidak muncul, pilih skill `review-repo` dari menu `$`. Nama mode adalah instruksi percakapan. Kamu juga bisa langsung menggunakan satu prompt berikut.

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

### Kedalaman review

| Effort | Pemeriksaan CLI | Tambahan di sesi Codex |
| --- | --- | --- |
| `quick` | Baca metadata dan gabungkan duplikat | Ringkas cakupan, tanpa keputusan final atau patch |
| `standard` | Cek apakah file tercatat pada commit | Review desain dan bukti yang sudah dilaporkan |
| `deep` | Cek juga apakah nomor baris tersedia | Tinjau cakupan, kontrol lain, minta review patch terpisah dan jalankan tes yang tersedia |

Default sesi Codex dan `review` adalah `standard`. Default `ci` dan `pr` adalah `deep`. Lokasi yang cocok hanya berarti file atau baris tersedia.

## 3. CLI dan dashboard

Pemasangan plugin menyediakan skrip di dalam skill. Untuk mendapatkan perintah terminal `repo-guard`, instal CLI secara terpisah. Contoh untuk macOS/Linux dengan Python dan Git yang sudah terhubung ke GitHub.

```bash
python3 -m venv "$HOME/.venvs/repo-guard"
source "$HOME/.venvs/repo-guard/bin/activate"
python3 -m pip install --upgrade git+https://github.com/rafaelvitoadrian/repo-guard-codex.git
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

Di dashboard, tekan `n` untuk impor, pilih nomor untuk detail, `>` atau `<` untuk ganti halaman, `r` untuk melanjutkan, `p` untuk patch, dan `v` untuk melihat diff paket yang sudah divalidasi. Tekan `b` untuk kembali, `d` dari menu utama untuk membandingkan dua review, atau `q` untuk keluar.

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
repo-guard patches latest --mark accepted
```

Pemeriksa menggunakan indeks dan tempat penyimpanan objek Git sementara untuk menguji kesetaraan dan pembalikan patch. Status `accepted`, `rejected`, atau `pending` hanya mencatat keputusan. Jika salinan patch tersimpan berubah, status menjadi `stale`. Mulai review baru untuk revisi paket berikutnya. Selalu jalankan tes aplikasi. Saat menerapkan secara manual, gunakan **salah satu** antara patch gabungan dan seri individual.

## Fitur 3.0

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

Gunakan terminal kedua untuk memantau. Tekan Ctrl+C untuk keluar dari tampilan pemantauan. Dari dashboard, pilih nomor review lalu tekan `a`.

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

Setelah panel patch dimulai, hanya persetujuan bulat yang memungkinkan penandaan `accepted`. Keputusan pengguna tetap terpisah. Panel tidak menjalankan tes atau menerapkan patch. Ia membaca bukti yang disediakan, termasuk hasil tes jika ada.

### Hasil dan privasi

Ekspor menyertakan `findings.jsonl` (satu entri per baris) dan `results.sarif` (SARIF 2.1.0) di samping empat file sebelumnya. Periksa hasil sebelum mengunggahnya. Repo Guard menyamarkan pola kredensial umum seperti token GitHub, JWT, header Authorization, kata sandi dan blok private key pada ekspor serta pratinjau panel. Penyaringan berbasis pola tidak menjamin semua rahasia terdeteksi. Jangan sertakan rahasia di input, fakta, path, atau bukti. Jurnal internal, file asli dan patch mentah harus tetap privat.

### Jadwal, gate dan komentar PR

Workflow berjalan setiap **Senin 03.17 UTC (10.17 WIB)**, selain pemicu pada langkah 5. Jadwal memakai branch default dan membaca laporan yang di-commit. GitHub Actions memerlukan runner dan kuota akun. Konfigurasi opsional di **Settings → Secrets and variables → Actions → Variables** berlaku untuk run berikutnya.

| Variabel | Default | Fungsi |
| --- | --- | --- |
| `REPO_GUARD_FAIL_ON` | `high` | Gagalkan check untuk semua entri di ambang ini atau lebih tinggi. Pilihan `off`, `info`, `low`, `medium`, `high`, `critical`. Saat aktif, level tidak dikenal juga gagal. |
| `REPO_GUARD_REQUIRE_REPORTS` | `false` | Set `true` untuk mewajibkan setidaknya satu laporan. |
| `REPO_GUARD_INLINE` | `false` | Set `true` hanya untuk mengizinkan komentar otomatis di PR dari repo yang sama. Job ini memerlukan izin tulis PR. |

Gate menghasilkan kode 3 untuk pelanggaran kebijakan dan kode 2 untuk kegagalan validasi. CLI lokal memakai ambang `off` secara default. Agar check yang gagal benar-benar mencegah merge, admin harus mewajibkan check **reports** dari workflow Repo Guard di ruleset branch tujuan. Pastikan runner dapat berjalan lebih dulu. Gunakan laporan tepercaya karena pengecekan berasal dari isi laporan, tanpa autentikasi penerbit.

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

Proses pembaca laporan memakai namespace terpisah, tanpa jaringan, dengan lingkungan bersih, objek Git dan paket read-only, serta ruang kerja sementara. Hanya enam hasil yang disalin keluar. Perintah gagal jika isolasi tidak tersedia. Isolasi ini khusus CI lokal dan tidak mencakup sesi Codex, model, atau aplikasi target.

## 7. Pengujian

Dari root repo plugin, jalankan

```bash
python3 -B -m unittest discover -s tests -v
bash tests/smoke.sh
bash tests/action.sh
# Linux dengan bubblewrap
bash tests/isolation.sh
```

Tes pertama menggunakan repo sementara, event Codex simulasi, dan GitHub CLI tiruan untuk publikasi komentar. Tes kedua memerlukan Codex CLI dan menginstal plugin di konfigurasi sementara. Tes ketiga menjalankan langkah shell composite action secara lokal. Tes keempat memeriksa isolasi dan kode keluar kebijakan. Lihat [catatan uji multi-agent](tests/MULTI_AGENT.md) untuk membedakan pengujian dengan agen sungguhan dari simulasi otomatis.
