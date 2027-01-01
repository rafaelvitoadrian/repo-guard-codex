# Repo Guard 8.0.0 untuk Codex

Versi ini mendukung pemetaan arsitektur dan kontrol, triase laporan yang tersedia, verifikasi independen dan tinjauan patch. Panel MCP mengikuti satu jurnal lokal pilihan pengguna. Terminal menyediakan `repo-guard dashboard --follow` pada klien yang tidak menampilkan panel. Lihat [instalasi](../README.md#1-install-di-codex) dan [migrasi dari v7](V8.md).

## Validasi Codex

Pemilik proyek menyetujui [acuan T1–T7](acuan-v8.csv). Delapan sesi nyata memakai Codex CLI 0.172.0-alpha.2 pada [kandidat yang diuji](https://github.com/rafaelvitoadrian/repo-guard-codex/tree/f18af3a468e22b767e0f41a40f5dc0b98fe4fd90). Pengujian memakai salinan bersih kasus sintetis T1. Kode plugin dan instruksi skill tetap sama pada versi final, kecuali penanda versi. [Observasi tanpa kredensial](codex-v8.json) memuat revisi demo dan hash laporan.

| Uji | Sesi | Hasil | Token input dan output |
|---|---:|---|---:|
| Panel pertama | 3 | Tiga suara terverifikasi, 20,353 detik | 42.468 |
| Panel kedua | 3 | Tiga suara terverifikasi, 19,230 detik | 46.559 |
| Jalankan Repo Guard | 1 | Skill dipilih, enam mode dan satu berkas terdeteksi | 66.015 |
| Triase lokal langsung | 1 | Satu entri needs-review tanpa panel tambahan | 97.237 |
| Total | 8 | Delapan sesi berhasil | 252.279 |

Token input dari cache termasuk dalam jumlah input dan dihitung satu kali. Nama model aktual dan biaya tidak tersedia pada keluaran CLI. Jangan mengartikan nilai kosong sebagai tagihan nol. Percobaan sebelum autentikasi diperbaiki mengalami HTTP 401 dan tidak menghasilkan putusan. Tabel hanya mencakup validasi setelah login berhasil.

Kedua panel mengonfirmasi bahwa 30 hari melanggar kebijakan tepat 7 hari. Ekspor Markdown, JSON, JSONL dan SARIF konsisten. Tes patch terpisah membuktikan kegagalan sebelum perubahan, kelulusan setelah perubahan menjadi 7 hari dan pemulihan berkas asli. Satu contoh tidak mengukur tingkat akurasi pada proyek lain.

## Batas dan verifikasi rilis

Versi ini berdiri sendiri. Perbandingan dengan Claude Security dikecualikan oleh pemilik proyek. Tidak ada klaim kesetaraan, akses langsung ke Hosted Claude Security atau pencarian kerentanan otonom. Provider selain Codex tidak diuji dengan sesi nyata. Panel diuji melalui Codex app-server dan Chromium lokal. Dukungan antarmuka native tergantung klien dan pintasan hanya aktif saat fokus.

[CI kualifikasi](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/workflows/qualify.yml) memeriksa regresi, isolasi, transfer SARIF dan paket. Periksa juga [workflow utama](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/workflows/repo-guard.yml). Cocokkan REVISION pada aset rilis dengan commit tag. Unduh ZIP plugin, wheel, REVISION dan SHA256SUMS.txt ke folder yang sama lalu jalankan `sha256sum -c SHA256SUMS.txt` di Linux atau `shasum -a 256 -c SHA256SUMS.txt` di macOS.
