# Repo Guard untuk Codex

Plugin independen untuk memetakan arsitektur, meninjau kontrol, memverifikasi temuan dari laporan yang tersedia, dan membuat patch terpisah. Tidak memuat kode atau prompt Anthropic dan tidak terhubung dengan layanan Claude Security. Tidak mencari kerentanan baru secara otomatis.

## 1. Install di Codex

Copy-paste di terminal yang sudah memiliki akses ke repo GitHub privat ini.

```bash
codex plugin marketplace add https://github.com/rafaelvitoadrian/repo-guard-codex.git
codex plugin add repo-guard@rafael-tools
```

## 2. Cara menggunakan

Buka sesi Codex baru di project kamu, lalu ketik

```text
Jalankan Repo Guard
```

### Pilihan mode

- **Scan Codebase** — review seluruh project.
- **Scan Changes** — review branch, PR, commit, atau perubahan lokal.
- **Threat Model** — pemetaan arsitektur dan STRIDE.
- **CI Review** — verifikasi temuan keamanan yang tersedia.

## Contoh prompt

Kamu juga bisa memilih skill `review-repo` dari menu `$` atau langsung menyebutkan mode di prompt.

| Tujuan | Prompt |
| --- | --- |
| Pilih mode | Jalankan Repo Guard dan tampilkan menu. |
| Seluruh proyek | Repo Guard Scan Codebase. Gunakan agen terpisah untuk verifikasi laporan CI yang tersedia. |
| Branch | Repo Guard Scan Changes untuk branch saat ini dibanding main. |
| PR | Repo Guard Scan Changes untuk PR #42 di repo ini. |
| Commit | Repo Guard Scan Changes untuk satu commit HEAD. |
| Lokal | Repo Guard Scan Changes untuk perubahan lokal termasuk file baru. |
| Desain | Repo Guard Threat Model. Buat diagram Mermaid dan daftar kontrol. |
| Laporan | Repo Guard CI Review. Verifikasi laporan di reports/results.sarif dengan agen independen dan buat patch untuk temuan yang disetujui. |

Ganti nomor PR, branch, dan lokasi laporan sesuai proyek. Akses PR membutuhkan izin baca. Pemakaian model mengikuti akun Codex. Mode merupakan instruksi percakapan dan tidak mendaftarkan perintah slash Claude.

## Persyaratan dan alternatif instalasi lokal

Gunakan Codex CLI dengan dukungan `codex plugin`, Git, dan Python 3.9+ untuk pemeriksa patch. Jika sudah menginstal dari GitHub, lewati langkah lokal ini.

Ekstrak ZIP lengkap dengan folder tersembunyi atau gunakan hasil clone. Di terminal macOS atau Linux, dari dalam folder repo-guard-codex yang berisi README ini, jalankan

```sh
codex plugin marketplace add "$PWD"
codex plugin add repo-guard@rafael-tools
```

Untuk instalasi lokal, pertahankan folder ini sebagai sumber marketplace.

## Membaca hasil

Buka `security/review-<waktu UTC>/REPORT.md` untuk cakupan dan batasan. Mode desain menghasilkan peta dan model ancaman saja. Jika tidak ada laporan, tidak ada kesimpulan bahwa proyek aman. Jika verifikator independen tidak tersedia, patch tetap tertunda. Periksa `STATUS.md`, `VERIFICATION.md` dan `TEST_RESULTS.md` sesuai tahap yang dijalankan.

Periksa diff di `patches/` sebelum menerapkan. Gunakan patch gabungan atau seri berurutan, pilih salah satu. Untuk memeriksa kesetaraan dan pembalikan patch, jalankan dari salinan Git terisolasi dengan commit dasar yang sama dengan laporan. Ganti ketiga argumen jalur dan SHA di bawah dengan nilai sebenarnya.

```sh
python3 /lokasi/repo-guard-codex/plugins/repo-guard/skills/review-repo/scripts/check_patches.py /lokasi/patches SHA_LENGKAP
```

Pemeriksa memakai indeks sementara dan menulis objek Git dalam salinan uji. Hasil PASS hanya memastikan kedua bentuk patch setara dan dapat dibalik. Jalankan tes aplikasi juga.

## Uji paket

Dari direktori ini, jalankan `bash tests/smoke.sh`. Tes memakai konfigurasi Codex sementara dan repo Git sintetis. Tidak memanggil model atau menyentuh proyek pengguna.
