# Model, izin dan biaya v9

Berlaku untuk panel lewat `panel`, `batch`, `triage`, `reverify` dan `ci-review`. Pengaturan baru bersifat opsional. Alur v8 tanpa opsi baru tetap memakai satu penyedia dan satu model. Setiap sesi memerlukan `--send`. Preferensi lokal `block_model` dan `budget_limit` tetap berlaku. Opsi tampilan tidak memberikan izin pengiriman.

## Pilihan sebelum mengirim (CSP-18)

`repo-guard providers` menampilkan daftar `fast_models` dan kebijakan cadangan setiap adaptor. Nilai lama `fast_mode: false` berarti mode cepat mati secara bawaan. `repo-guard providers --check openai` hanya memeriksa syarat lokal. Kehadiran kredensial tidak membuktikan akses model atau ketersediaan layanan prioritas.

Opsi `--fast` memilih [Priority Processing](https://developers.openai.com/api/docs/guides/priority-processing/) pada Chat Completions OpenAI untuk `gpt-4.1` dan `gpt-4.1-mini`. Daftar dibatasi pada model tersebut tanpa opsi reasoning. Akun dan layanan bisa membatasi ketersediaan. Sesi prioritas dapat menambah biaya. Periksa [tarif resmi](https://openai.com/api/pricing/) dan tetapkan tarif maksimum untuk semua model yang disetujui, termasuk premi. Angka pada contoh hanya tarif uji, bukan harga layanan.

Pratinjau pada checkout sintetis dapat dijalankan tanpa kuota.

```bash
python3 -IB tests/qualification/prepare.py demo-v9
cd demo-v9
repo-guard triage reports --source --doc POLICY.md --agents 1 --rounds 1 \
  --provider openai --model gpt-4.1 --fast --budget 30000 \
  --fallback openai:gpt-4.1-mini --input-rate 10 --output-rate 40 --budget-usd 1.20
```

Periksa data, tujuan dan harga sebelum mengizinkan pengiriman. Permintaan menggunakan `service_tier=priority`. Pada mode otomatis, parameter ini tidak dikirim. Cek `requested_mode` dan `reported_modes` lewat `repo-guard providers --check openai --last-run latest`. Respons `default` tidak membuktikan pemrosesan prioritas. Bila tingkat layanan tidak dilaporkan, daftar kosong.

## Izin model cadangan (CSP-19)

- Hanya respons HTTP 503 atau 529 yang mengizinkan perpindahan. Maksimal dua opsi `--fallback PENYEDIA:MODEL` unik, dicoba sesuai urutan. Wajib menyebut `--budget`. Pilih penyedia utama OpenAI atau Anthropic. Setiap model cadangan harus memakai penyedia yang sama dan mendukung mode yang dipilih.
- Tidak ada perpindahan lintas tujuan, pergantian kredensial otomatis atau pengurangan isolasi. Mode `--sealed` menolak cadangan karena broker mengunci satu model. Mode `--isolated` tetap menggunakan worker terisolasi untuk setiap percobaan.
- Penolakan autentikasi, izin, kuota, anggaran, respons tidak valid atau gangguan koneksi menghentikan pengiriman selanjutnya. Permintaan yang sudah dikirim bisa selesai. Gunakan `--agents 1` untuk satu permintaan aktif. Tidak ada percobaan ulang otomatis pada HTTP 429.
- Satu peran hanya memberi satu suara. Kolom `requests` memisahkan penyebab kegagalan, model tujuan, nama dan mode yang dilaporkan, durasi dan penggunaan tiap percobaan. Identitas sesi berupa hash pendek. Saat resume, perubahan daftar cadangan atau mode memerlukan panel baru.

## Biaya dan penghentian antrean (CSP-21)

Jalankan `repo-guard usage` di proyek untuk ringkasan per review, panel dan permintaan. Jurnal juga merekam biaya per peran. Kolom `actual_usd` berasal dari [usage.cost](https://openrouter.ai/docs/guides/guides/usage-accounting) hanya bila pengguna memilih gateway HTTPS OpenRouter resmi di `https://openrouter.ai/api/v1`. Ini biaya yang dilaporkan untuk permintaan, bukan rekonsiliasi faktur organisasi. Alamat lain tidak dihubungi untuk mencari harga. Kolom bernilai `null` ketika sumber atau sebagian biaya tidak tersedia. Angka nol hanya sah bila dilaporkan atau diketahui dari tarif yang ditetapkan.

`estimated_usd` menggunakan tarif per satu juta token input dan output. Token cache OpenAI termasuk input. Token cache baca dan tulis Anthropic ditambahkan ke input biasa satu kali. Estimasi menggunakan tarif input yang sama untuk semua jenis cache. Tentukan tarif maksimum yang memperhitungkan perbedaan harga. `known_cached_tokens` adalah subtotal, `unknown_cache` menghitung sesi dengan data cache yang tidak tersedia.

Batas token dan USD merupakan pemeriksaan sebelum menerima permintaan. Sebelum tiap pengiriman, termasuk putaran bukti tambahan dan model cadangan, antrean mencadangkan ukuran JSON dalam byte ditambah 1.024 dan batas output. Pengiriman paralel membagi satu anggaran. Setelah respons, penggunaan aktual menggantikan reservasi. Bila harga aktual hilang, perhitungan memakai estimasi. Permintaan sementara tanpa bukti pemakaian mempertahankan reservasinya. `unconfirmed_requests` menandai percobaan sementara, `estimated_usd` hanya mencakup penggunaan terukur. Suara yang digunakan kembali tidak ditagih ulang.

Batas tersebut tidak menjamin batas tagihan penyedia. Token internal, biaya tetap, selisih tarif dan panggilan yang sudah berjalan bisa menyebabkan biaya lebih besar. Terapkan batas akun di penyedia jika diperlukan. Biaya terdahulu yang tidak dapat ditentukan memblokir penerapan batas USD pada jurnal terkait. Sesi draft otomatis dan pemeriksaan privasi memakai pengaturan v8 terpisah. Opsi baru tidak tersedia untuk perintah tersebut.

## Bukti dan batas pengujian (CSP-18 s.d. CSP-21)

```bash
python3 -B -m unittest discover -s tests -p 'test_model_policy.py' -v
python3 -B -m unittest discover -s tests -p 'test_providers.py' -v
python3 -B -m unittest discover -s tests -p 'test_release_candidate.py' -v
```

**SIMULATED** pada T1, revisi demo `1bba2350216acff1fdbce1ce840cb5cbb686cbbc`, SHA-256 SARIF `f7e162a071842daec1b649a54126a7e91314bccee07ef2ac38a3605051f50409`. Tes `test_priority_and_auto_same_fixture` menguji dua mode pada input identik dengan tiga sesi sintetis per panel. Kriteria uji adalah tepat tiga permintaan, mode sesuai parameter, 45 token termasuk 21 dari cache dan ekspor yang konsisten. Tiga pengulangan lokal pada Linux Python 3.12 menghasilkan data berikut.

| Permintaan | Respons simulasi | Durasi panel lokal (ms) | Token per panel | Biaya aktual | Ekspor konsisten |
|---|---|---|---:|---|---|
| auto | default | 40, 45, 28 | 45 | Tidak tersedia | 3/3 |
| priority | default | 38, 38, 49 | 45 | Tidak tersedia | 3/3 |

Durasi hanya mengukur alur lokal dengan transport pengganti. Tidak ada kesimpulan kecepatan penyedia. Uji 503 lalu sukses menghasilkan empat permintaan dan tiga suara. Uji 401, 403, 429 dan kegagalan konfigurasi membuktikan penghentian. Uji gateway membandingkan biaya simulasi USD 0,005 per sesi dan USD 0,015 per panel dengan estimasi USD 0,000105 untuk input yang sama, serta menolak angka biaya dari alamat lain.

### Matriks pengujian akun (CSP-20)

**BLOCKED** untuk validasi REAL v9. Tidak ada sesi model baru. Kolom model, waktu, penggunaan, biaya dan hasil ekspor nyata masih belum tersedia untuk seluruh baris. Syarat lokal diperiksa tanpa menghubungi API inference.

| Adaptor | Jalur | Autentikasi | Reasoning | Cepat | Keadaan lokal |
|---|---|---|---|---|---|
| Codex | CLI | Login Codex | low, medium, high | Tidak | Menunggu kuota |
| OpenAI | CLI, repo-guard.yml | API key | Sesuai model | Daftar di atas | Kunci belum tersedia |
| Anthropic | CLI, repo-guard.yml | API key atau federasi | Tidak | Tidak | Akses belum tersedia |
| Azure | CLI, azure-review.yml | Azure CLI | Sesuai deployment | Tidak | Resource dan az belum tersedia |
| Bedrock | CLI, cloud-review.yml | AWS | Tidak | Tidak | SDK boto3 belum tersedia |
| Vertex | CLI, cloud-review.yml | ADC | Tidak | Tidak | Proyek, lokasi dan gcloud belum tersedia |
| Foundry | CLI, cloud-review.yml | Azure CLI | Sesuai deployment | Tidak | Resource dan az belum tersedia |
| Gateway | CLI | HTTPS dan kunci | Tidak | Tidak | Alamat dan akses belum tersedia |

Setelah izin dan anggaran diberikan, gunakan checkout demo baru untuk setiap panel T1. Gunakan tiga peran, satu putaran, satu agen, model eksplisit dan batas 30.000 token per panel. Bandingkan OpenAI auto dan priority tanpa cadangan pada model sama. Untuk enam adaptor API lain, siapkan satu panel per adaptor yang diizinkan. Seluruh jalur API memerlukan hingga 24 sesi dengan total batas penerimaan 240.000 token. Hentikan pengujian saat izin atau kuota ditolak. Jangan memicu kegagalan kuota nyata secara sengaja.

Untuk mencatat pengamatan setelah sesi nyata, jalankan `python3 -IB tests/qualification/observe.py DIREKTORI_LAPORAN --mode live` dari checkout Repo Guard. Pakai `--mode simulated` untuk transport uji. Cocokkan revisi, hash input, tiga sesi berbeda, nama model, mode yang dilaporkan, durasi, token dan empat ekspor. Simpan hanya metrik yang sudah diperiksa. Mode observasi adalah deklarasi operator. Catat bukti akun yang sah terpisah dari simulasi tanpa menyimpan kredensial.
