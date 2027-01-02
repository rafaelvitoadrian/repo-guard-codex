# Migrasi GitHub Actions dan bukti CI v9

Acara, izin dan pengujian mengacu pada [workflow](../.github/workflows/repo-guard.yml), [Action](../action.yml), [kebijakan](../.github/guard_policy.py), serta dokumentasi Claude Security 0.13.1 untuk [CI](https://github.com/anthropics/claude-plugins-official/blob/c9308d8f85c0dd11919e9c9620743e5246980241/plugins/claude-security/CI.md) dan [isolasi serta triase](https://github.com/anthropics/claude-plugins-official/blob/c9308d8f85c0dd11919e9c9620743e5246980241/plugins/claude-security/README.md). Perbandingan produk bersumber dari dokumentasi. Seluruh tes di sini menggunakan laporan sintetis yang sudah ada.

## CSP-27 · Ambang keputusan

Di v8 hanya jadwal yang memakai ambang khusus. Di v9 seperti pada acuan, jadwal **dan** pemicu manual memilih nilai khusus yang tidak kosong, lalu nilai umum, lalu `high`. Nilai `off` disengaja dan tetap berlaku. Nilai terpilih yang tidak valid menggagalkan job kebijakan. Contoh pengaturan pada Variables di Settings → Secrets and variables → Actions

```ini
REPO_GUARD_SCHEDULE_FAIL_ON=low
REPO_GUARD_FAIL_ON=high
```

| Pemicu | Ambang contoh | Hasil pada satu entri baru low | Panel bila AI disetujui |
|---|---|---|---|
| schedule | low | gagal | main |
| workflow_dispatch | low | gagal | main, cabang lain hanya metadata |
| push ke main | high | lolos | mati |
| pull_request | high | lolos | PR internal yang diizinkan |
| merge_group | high | lolos | mati |

Untuk mempertahankan satu kebijakan, kosongkan ambang khusus. Ketika panel aktif atau putusan lama digunakan ulang, metadata tetap diperiksa dengan ambang `off`. Panel menilai hasil reviewer, mengecualikan `unsupported`, dan memblokir bila bukti wajib kurang. Parameter `MIN_CONFIDENCE` merujuk ke produsen pada metadata dan peninjau pada panel. Tingkat yang tidak diketahui tidak dapat melewati gate aktif dengan sendirinya. Job `fixes` memeriksa kecocokan ambang serta keyakinan pada laporan panel sebelum mengusulkan patch. Kegagalan karena tingkat keparahan masih dapat menghasilkan usulan. Usulan tidak mengubah putusan merge.

## CSP-28 · Batas isolasi

| Jalur | Berkas dan data sementara | Proses, jaringan, identitas |
|---|---|---|
| Codex CLI | Direktori sementara untuk skema, JSON via stdin. `--ephemeral --ignore-user-config --sandbox read-only`, shell dinonaktifkan. | Proses host tetap memakai login Codex, HOME, konfigurasi proksi dan kunci Codex/OpenAI bila tersedia. Koneksi penyedia dikelola CLI. Mode baca-saja membatasi perintah shell, tanpa jaminan isolasi seluruh proses. |
| Worker API `--isolated` | Modul dan /usr baca-saja, /tmp privat, tanpa checkout. | Bubblewrap memisahkan PID, mount, jaringan dan lingkungan. Satu permintaan teks melalui stdio. Broker induk memegang akses jaringan dan kredensial. |
| Koordinator `--sealed` | Objek Git dan bukti pilihan baca-saja. Jurnal sementara di tmpfs, hasil sah disalin ke penyimpanan lokal. | Namespace terpisah, lingkungan bersih. Hanya broker induk melakukan pertukaran API terbatas. Tanpa `--send`, triase lokal tidak mengirim permintaan. Perintah tes kustom ditolak dalam koordinator. |
| Tes patch CI | Salinan revisi baru tanpa .git untuk tiap tahap. /work dapat ditulis dan dibuang. | Bubblewrap, tanpa jaringan atau kredensial. Hanya hasil numerik dan nama variabel yang dicatat. |

Uji LOCAL pada Linux memakai Codex CLI 0.172.0-alpha.2 untuk memeriksa `codex exec --help`, tanpa sesi berbayar. Tidak tersedia jaminan setara sandbox seluruh sesi dari opsi CLI yang diuji. Permintaan Codex `--isolated` atau transmisi Codex `--sealed` berhenti sebelum menjalankan model. Jalur API dan tes terisolasi memerlukan Linux, bubblewrap dan izin namespace. Koordinator juga memerlukan /dev/shm berbasis tmpfs. Di macOS dan Windows jalur tersebut berhenti, tanpa perpindahan otomatis ke proses host. Dukungan CLI biasa bergantung pada klien yang dipasang. Tes penolakan OS melalui simulasi tidak membuktikan kompatibilitas native. Acuan mendokumentasikan isolasi sesi penuh pada Linux tertentu. Repo Guard tidak mengklaim jaminan itu untuk Codex CLI.

## CSP-29 · Keterlihatan triase

Acuan menandai sebagian hasil yang tidak tervalidasi sebagai suppressed dan mencatat bahwa GitHub dapat mengabaikan tanda tersebut. Repo Guard mempertahankan temuan yang menunggu keputusan. Setiap lokasi mempunyai entri dan `partialFingerprints.repoGuard/v1`. Alasan ringkas berasal dari status dan suara, tanpa mengirim teks bebas peninjau sebagai alasan. `TRIAGE.md` mencatat putusan lokal. `verified.sarif` hanya berisi hasil terkonfirmasi.

| Kasus | results.sarif 2.1.0 dan lokal | Impor ulang | Berkas yang disiapkan untuk Code Scanning |
|---|---|---|---|
| verified | terlihat, tanpa suppression | needs-review, status lama dicatat | masuk bila panel lengkap |
| unsupported | suppression external accepted hanya untuk penolakan independen yang bulat dan lengkap | riwayat alasan dan penolakan, perlu review baru | dikeluarkan dari hasil panel |
| needs-review | tetap terlihat, termasuk perbedaan suara | tetap menunggu | metadata lengkap dapat dimuat, panel tidak lengkap diblokir |
| suppression historis | was_suppressed dan prior_reasons, tanpa keputusan otomatis | riwayat tetap tersedia | tidak disembunyikan pada metadata |
| bukti tidak lengkap | belum diputuskan, alasan dicatat | perlu review | panel, lokasi hilang dan cakupan parsial ditolak |

Revisi, digest, cakupan dan privasi diperiksa sebelum publikasi di main yang diaktifkan secara eksplisit.

### Observasi GitHub Code Scanning · 2 Januari 2027 UTC

Kedua kriteria CSP-29 lulus. Integrasi awal menerima HTTP 403 saat membaca analisis. GitHub Actions pada cabang `qa/csp-29-sarif-4d65342` memakai izin bawaan job `contents: read` dan `security-events: write` untuk uji terbatas. Tidak ada perubahan izin akun, kebijakan main, atau pengaturan repositori. Observasi dilakukan melalui API Code Scanning, tanpa pemeriksaan visual antarmuka.

[Workflow QA](https://github.com/rafaelvitoadrian/repo-guard-codex/blob/d1ffff439aa9ea9f7b2d87247485ef29c3d423d3/.github/workflows/csp-29-sarif-qa.yml) memakai eksportir pada [4d65342](https://github.com/rafaelvitoadrian/repo-guard-codex/commit/4d6534245bd78b43b6996ac590199ed764e887a1). Data sintetis berasal dari lima aturan berbeda pada `tests/fixture/sample.py:3`. Setiap masukan digandakan, lalu digabung berdasarkan identitas menjadi satu entri per aturan. Suara peninjau disimulasikan. Untuk mengamati perlakuan GitHub tanpa penyaringan panel, hanya nama alat dan kategori analisis yang dikhususkan sebagai `Repo Guard CSP29 QA` dan `csp29-demo/`. Array hasil yang diunggah sama dengan keluaran lokal `results.sarif`. Jalur produksi tidak diubah.

| Kasus | REPORT.md dan TRIAGE.md | Suppression SARIF 2.1.0 | Impor ulang | Alert API pada dua analisis |
|---|---|---|---|---|
| VERIFIED | verified, peninjau sepakat | Tidak | needs-review | 1 · open |
| UNSUPPORTED | unsupported, penolakan bulat | external accepted | needs-review | 2 · open |
| PENDING | needs-review, suara berbeda | Tidak | needs-review | 3 · open |
| HISTORY | needs-review, riwayat dipertahankan | Tidak diberlakukan lagi | needs-review, alasan arsip ada | 4 · open |
| PARTIAL | needs-review, satu suara | Tidak | needs-review | 5 · open |

Semua ID, putusan sebelumnya dan alasan dipertahankan saat impor ulang. Hasil yang belum diputuskan tetap terlihat. GitHub menampilkan alert terbuka bahkan untuk penolakan bulat yang ditandai suppressed. Karena itu gunakan hasil `publishable-sarif --panel` untuk panel produksi. Jalur ini menyaring unsupported serta menolak panel yang belum lengkap. Simpan laporan lokal agar alasan tetap dapat diperiksa.

- [Persiapan awal](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53273351085) berhenti sebelum unggahan karena cabang baru belum memiliki analisis. Workflow berikutnya mengizinkan respons 404 khusus `no analysis found` sebagai daftar awal kosong.
- [Analisis 2530085078](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53273415697/job/164979165704) memproses lima hasil dari lima aturan. Audit independen mengonfirmasi lima status open.
- [Analisis 2530087516](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53273520519/job/164979496088) mengirim ulang data identik pada commit QA berikutnya. Kelima nomor alert tetap sama tanpa duplikasi. Perpindahan baris dan beberapa lokasi diuji terpisah di [tes lokal](https://github.com/rafaelvitoadrian/repo-guard-codex/blob/4d6534245bd78b43b6996ac590199ed764e887a1/tests/test_ci_v9.py).
- [Analisis penutup 2530089100](https://github.com/rafaelvitoadrian/repo-guard-codex/actions/runs/53273598887/job/164979740504) mengirim nol hasil untuk kategori dan cabang QA yang sama. API mencatat nol alert QA terbuka. Langkah akhir memeriksa lima baris laporan lokal beserta alasan dan kesetaraan hasil SARIF.

## CSP-30 · Profil tes pilihan

Alih-alih meneruskan nama variabel runner bebas seperti opsi `scan_variables` pada acuan, administrator dapat mengaktifkan satu profil tes setelah usulan disetujui. Tetapkan variabel repositori berikut hanya bila proyek mendukung `unittest discover` dari root tanpa dependensi tambahan.

```ini
REPO_GUARD_FIXES=true
REPO_GUARD_PATCH_TEST=unittest
REPO_GUARD_TEST_ENV={"NODE_ENV":"test","TZ":"UTC","CI":"true"}
```

Profil dan objek JSON kosong secara default. Tanpa profil tidak ada tes atau variabel tambahan. Dengan profil, setiap pasangan contoh bersifat opsional dan hanya nilai literal tersebut yang diterima. Kunci ganda, nilai lain, nama tidak dikenal, variabel tanpa profil atau JSON rusak menghentikan proses. Jangan gunakan rahasia. Tidak ada pencarian nilai di lingkungan host. Konfigurasi berasal dari variabel Actions dan skrip tepercaya di revisi dasar, bukan berkas PR. Fork dan bot yang tidak disetujui tidak masuk job model atau patch.

Pemeriksaan ini membutuhkan hasil panel lengkap dan izin AI yang sudah ada. Tes berjalan terpisah dari langkah berkredensial. Digest patch terikat ke persetujuan reviewer. Batas 120 detik per tahap, suite kosong, seluruh tes dilewati, galat pemuatan atau kegagalan sesudah patch menghentikan publikasi perbaikan. Laporan terpisah `patch-test.json` hanya tersedia setelah uji berhasil. Tes CI tidak menggantikan persetujuan patch atau validasi model nyata.

## CSP-31 · Kontrak Action dan pemetaan konfigurasi

Action komposit hanya menilai laporan yang ada. Integrasi penyedia, kebijakan acara dan job patch disediakan workflow. Pertahankan checkout penilai dari base tepercaya, target terpisah dan izin minimal.

| Input action.yml | Bawaan | Kegunaan |
|---|---|---|
| repository | . | direktori checkout relatif workspace |
| head | HEAD | revisi target |
| base | kosong | perbandingan PR |
| prior-head | kosong | kepala PR sebelumnya untuk rekonsiliasi |
| reports-dir | reports | laporan JSON atau SARIF di Git |
| effort | deep | quick, standard, deep untuk pemeriksaan metadata |
| require-reports | false | wajib ada laporan |
| strict | false | wajib ada lokasi yang dapat diperiksa |
| min-confidence | any | any, low, medium, high |
| fail-on | off | off, info, low, medium, high, critical |

Keluaran selalu dibaca bersama hasil langkah. Kode 0 memberi `verdict=pass` bila ada laporan valid termasuk daftar kosong. Tanpa laporan opsional, kode 0 memberi `verdict=skipped` dan `skipped=true`. Kode 3 berarti gagal kebijakan, kode 2 kegagalan input, verifikasi atau integritas. Keduanya memberi `fail` bila receipt dapat ditulis. Jika langkah gagal sebelum receipt, output bisa kosong. Jangan anggap hitungan nol sebagai kelulusan.

- `findings`, `critical`, `high`, `medium`, `low`, `info` dan `unknown` menghitung entri yang dipertimbangkan, di luar legacy dan unsupported.
- `directory` menunjuk folder sementara, `receipt` ke bukti keputusan. `withheld` menunjukkan sensitivitas. `report` dan `report_sha256` hanya tersedia untuk laporan sah yang boleh dibagikan. Acuan menggunakan `skipped`, `report`, `receipt` serta berkas verdict terpisah. Pakai output langkah Repo Guard langsung.

Nama variabel berikut memakai awalan `REPO_GUARD_`, kecuali bila disebutkan lain.

| Masukan acuan dan bawaan | Pilihan di workflow Repo Guard |
|---|---|
| fail_on=high, scheduled_fail_on mengikuti fail_on | FAIL_ON=high dan SCHEDULE_FAIL_ON, lihat CSP-27. Pemetaan terdekat never→off, any→info, confident-high→high dengan MIN_CONFIDENCE=high. Kriteria keyakinan berbeda. |
| scan_effort=medium, change_scan_effort=low | Metadata deep, tanpa pencarian otomatis. Tidak ada padanan langsung untuk tingkat pencarian. |
| scan_agents=8, rentang 1–256 | AGENTS=3, rentang 1–16. BUDGET=200000 token untuk penerimaan kerja. |
| model=fable, model_effort=high, fast_mode=false | AI mati, PROVIDER=openai, MODEL wajib dipilih untuk API, REASONING kosong atau low/medium/high bila didukung. Workflow tidak meneruskan fast_mode. |
| default_sonnet_model, default_opus_model, claude_args kosong | Tidak menerima alias atau argumen klien bebas. |
| anthropic_api_key, anthropic_organization_id, anthropic_federation_rule_id, anthropic_service_account_id, anthropic_workspace_id kosong | OPENAI_API_KEY atau ANTHROPIC_API_KEY melalui Secrets. OIDC Anthropic memakai variabel ANTHROPIC_ORGANIZATION_ID, ANTHROPIC_FEDERATION_RULE_ID dan ANTHROPIC_SERVICE_ACCOUNT_ID tanpa awalan. Tidak ada workspace_id pada Action. |
| use_bedrock, use_vertex, use_foundry=false, aws_region mengikuti job, vertex_project_id, vertex_region, foundry_resource kosong | [Workflow federasi](../.github/workflows/cloud-review.yml) untuk bedrock, vertex dan foundry. [Workflow Azure](../.github/workflows/azure-review.yml) terpisah. OIDC perlu persetujuan. |
| model_base_url, model_auth_token kosong | gateway di CLI memerlukan tujuan HTTPS tepercaya. Action tidak menerima host atau kredensial. |
| allowed_bots kosong, scan_drafts dan dangerously_scan_external_branches=false | BOTS berisi nama yang disetujui. Bot lain dan fork dibatasi ke metadata. FORKS=deny menolak fork. DRAFTS=true mengikutsertakan draft yang biasanya dilewati. |
| scan_variables kosong | PATCH_TEST dan TEST_ENV mati, lihat CSP-30. |
| suggest_patches=true, report kosong | FIXES mati. Jika aktif, usulan melalui job kedua seperti later, artefak panel satu hari, patch tiga hari. INLINE dan SUGGEST memerlukan izin terpisah. SARIF mati hingga diaktifkan. |

### Reproduksi

```bash
RG_BWRAP_TESTS=1 python3 -B -m unittest discover -s tests -p 'test_ci_v9.py' -v
bash tests/action.sh
bash tests/isolation.sh
```

Delapan tes baru mencakup pilihan ambang, input dan output Action, panel serta pemindahan antarjob dengan penyedia simulasi, penolakan isolasi, SARIF dan uji variabel dalam bubblewrap nyata. Tes historis melengkapi pemeriksaan perpindahan baris, fork, bot, draft, autentikasi federasi simulasi dan persetujuan independen. Bukti GitHub Actions dilacak terpisah di [hasil uji](V9-TEST-RESULTS.md).
