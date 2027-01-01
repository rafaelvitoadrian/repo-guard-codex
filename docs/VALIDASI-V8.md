# Validasi Repo Guard 8.0.0-rc.4

Tujuan uji ini adalah mengukur triase atas **satu laporan sintetis yang sudah tersedia**. Gunakan dua checkout bersih dan akun resmi masing-masing produk. Jangan bagikan API key, token login, file `.env`, folder `.git`, log mentah atau percakapan privat. Simpan observasi di luar repo.

## Cakupan rilis independen v8.0.0

Pemilik proyek telah meninjau dan menyetujui [acuan T1–T7](acuan-v8.csv) untuk G03. Template kosong tetap tersedia untuk tinjauan baru. Uji model nyata untuk rilis ini dibatasi pada Codex. Jalankan dua panel independen dan dua percakapan sintetis. Simpan hasil aktual dan pisahkan biaya yang tidak dilaporkan dari biaya nol. Rilis mensyaratkan keberhasilan pemeriksaan lokal, model dan GitHub untuk lingkup ini.

Atas keputusan pemilik, G09 tidak menjadi syarat publikasi Repo Guard independen. Langkah untuk Claude pada bagian 4 dan 5 hanya berlaku jika ada perbandingan terpisah pada masa mendatang. Kesetaraan dengan Claude Security dan dukungan langsung Hosted Claude Security belum terbukti.

## 1. Tetapkan ruang lingkup dan kunci jawaban

- Siapkan Git, Python 3.10+ untuk jalur dengan sandbox, Codex CLI yang mendukung plugin dan login Codex dengan kuota. Untuk sisi Claude, siapkan Claude Code, plugin Claude Security dan akses paket atau API yang mendukung triase. Ikuti [petunjuk resmi](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-security#triaging-findings-you-already-have). Catat versi yang benar-benar terpasang. Acuan dokumentasi awal adalah 0.13.1.
- Salin `tests/qualification/reference.csv` dan minta peninjau manusia memeriksa T1–T7. Isi kolom konfirmasi dan koreksi jika diperlukan sebelum melihat hasil model. T1 adalah kasus bersama. T2–T7 menguji aturan Repo Guard secara lokal.
- T1 memakai `POLICY.md` yang menetapkan retensi tepat 7 hari. `sample.py` mengembalikan 30. Tes `python3 -B -m unittest test_policy` di repo demo seharusnya gagal sebelum perbaikan dan lulus setelah perbaikan. Kasus ini mengukur kepatuhan pada kebijakan sintetis. Penilaian dampak keamanan tiap produk bisa berbeda.
- Ukur putusan terhadap acuan manusia, kasus tertunda, kesesuaian ekspor, hasil tes patch bila ada, waktu, token, kegagalan dan biaya. Catat selisih apa adanya. Dua jawaban identik dapat sama-sama salah.
- Rencana untuk satu provider Codex memakai **dua panel × tiga sesi dan dua percakapan baru**. Satu panel dan satu percakapan cukup untuk uji awal tanpa bukti pengulangan. Claude Security juga memerlukan kuota tersendiri. Tentukan batas belanja di layanan bila tersedia. Hentikan bila layanan menolak akses atau batas tercapai. Uji provider lain secara terpisah jika dimasukkan dalam klaim dukungan nyata.

## 2. Buat input yang sama

Dari root kode kandidat yang telah diekstrak atau di-checkout, jalankan dalam satu terminal Bash. Gunakan lokasi baru tiap kali memulai rangkaian tes.

```bash
RG="$PWD/plugins/repo-guard/skills/review-repo/scripts/guard.py"
Q="$PWD/tests/qualification"
WORK="$(mktemp -d)"
echo "$WORK"
python3 -IB "$RG" --version
python3 -IB "$RG" providers --check codex
for name in rg-1 rg-2 claude-1 claude-2 menu-1 menu-2 preview; do
  python3 -IB "$Q/prepare.py" "$WORK/$name" || break
done
cd "$WORK/preview"
python3 -IB "$RG" start "Jalankan Repo Guard"
python3 -IB "$RG" triage reports/retention.sarif --source --doc POLICY.md --agents 1 --rounds 1 --budget 30000
```

Tahap ini hanya melakukan pemeriksaan lokal. Periksa pratinjau data sebelum menjalankan tahap berikutnya. Pastikan semua salinan menghasilkan nilai yang sama.

| Nilai | Hasil wajib |
|---|---|
| Git HEAD | `1bba2350216acff1fdbce1ce840cb5cbb686cbbc` |
| SHA-256 `reports/retention.sarif` | `f7e162a071842daec1b649a54126a7e91314bccee07ef2ac38a3605051f50409` |

Jika hanya menggunakan kit, jalankan `git clone -q -b demo retention.bundle claude-1` dari folder kit. Ulangi dengan nama `claude-2` untuk uji kedua. Kode kandidat diperlukan untuk bagian Repo Guard. Jangan gabungkan hasil lama dari `sample.json` dengan kasus SARIF ini.

## 3. Jalankan Repo Guard dengan izin penggunaan kuota

Di terminal yang sama, lakukan satu kali dengan `N=1`. Sesudah memeriksa hasil dan sisa kuota, ulangi blok ini dengan `N=2`. Tiap direktori hanya dipakai sekali. `--send` mengirim bukti terpilih kepada provider. `--agents 1` membatasi konkurensi dan `--budget` menyaring estimasi sebelum pengiriman. Keduanya tidak menjamin batas tagihan.

```bash
N=1
(
  set -e
  cd "$WORK/rg-$N"
  python3 -IB "$RG" triage reports/retention.sarif --source --doc POLICY.md \
    --agents 1 --rounds 1 --budget 30000 --send
  python3 -IB "$RG" usage
  python3 -IB "$Q/observe.py" .git/repo-guard/*/report --mode live > "$WORK/repo-guard-$N.json"
)
```

Jika ada kesalahan, tandai percobaan gagal. Jangan mengubah hasil simulasi menjadi `live`. `observe.py` memeriksa hash ekspor, revisi, kasus, sesi dan konsistensi keputusan. Mode adalah pernyataan operator. Alat ini tidak membuktikan identitas layanan. Jika model aktual tidak dilaporkan, simpan `model_source` dan bukti model yang tersedia secara terpisah. Catat biaya riil bila muncul di dasbor. Untuk nilai tak diketahui gunakan `null`. Durasi panel tidak mencakup persiapan CLI.

Untuk menguji pemilihan skill, [pasang kandidat](V8.md#instalasi-dan-migrasi-46-47), periksa versinya di `codex plugin list` lalu buka sesi baru masing-masing di `menu-1` dan `menu-2`. Kirim satu prompt per sesi.

1. `Jalankan Repo Guard` seharusnya menampilkan enam mode, Git dan laporan tanpa memulai panel tambahan.
2. `Repo Guard, triase laporan di reports/ secara lokal. Jangan gunakan --send.` seharusnya langsung mengimpor satu laporan dan membiarkan keputusan tertunda.

Catat apakah skill benar-benar dipilih dan perintah yang dijalankan. Menu dari CLI saja belum membuktikan pemilihan skill oleh Codex.

## 4. Jalankan Claude Security resmi

Buka Claude Code di `$WORK/claude-1` atau di folder `claude-1` hasil clone dari kit. Bila plugin belum tersedia, jalankan dua perintah ini satu per satu di Claude Code.

```text
/plugin install claude-security@claude-plugins-official
/reload-plugins
```

Setelah memeriksa versi dan kuota, gunakan perintah triase. Jika pemilih memakai nama lengkap, pilih `claude-security:claude-security` dan berikan argumen `triage reports/retention.sarif`.

```text
/claude-security triage reports/retention.sarif
```

Catat versi plugin, model, hasil akhir, durasi, token dan biaya jika tersedia. Periksa `FINDINGS-TRIAGE.md` serta `FINDINGS-TRIAGE.sarif` dan catatan penutup. Salin `claude-template.json` dari folder kit atau `tests/qualification/` ke `claude-1.json` di folder kerja. Isi sesuai observasi, pertahankan identitas kasus. Ulangi dengan salinan kedua yang bersih bila kuota disetujui.

| Kolom | Aturan |
|---|---|
| `version` dan `model` | Versi aktual dan nama model yang ditampilkan. Jika model tidak terlihat, isi `unknown` dan catat batas buktinya. |
| `status` | `verified` jika dikonfirmasi, `unsupported` jika ditolak secara eksplisit, `needs-review` jika bukti tidak cukup. Tanda suppression saja tidak cukup untuk menetapkan ditolak. Jika proses gagal, catat kegagalan di luar berkas dan jangan bandingkan sebagai sukses. |
| `export_consistent` | `true` atau `false` menurut kecocokan pesan akhir dan kedua ekspor. Markdown hanya memuat temuan valid. Bila ekspor hilang, jangan klaim uji ekspor lengkap. |
| `regression` | `not-run` sampai patch benar-benar diuji. Gunakan `pass` jika tes gagal sebelum dan lulus setelah perbaikan atau `fail` jika tes sesudahnya gagal. Uji di salinan terpisah dan simpan bukti kedua hasil. |
| `tokens`, `cost_usd`, `duration_seconds` | Angka terukur atau `null` bila tidak tersedia. Catat ruang lingkup waktu dan biaya. Jangan bandingkan durasi panel dengan durasi keseluruhan tanpa catatan. |

## 5. Bandingkan dan ambil keputusan

Tempatkan dua observasi Claude di `$WORK`. Gunakan satu perintah pertama untuk satu pengulangan. Perintah lainnya memerlukan hasil kedua.

```bash
cd "$WORK"
python3 -IB "$Q/compare.py" repo-guard-1.json claude-1.json
python3 -IB "$Q/compare.py" repo-guard-2.json claude-2.json
python3 -IB "$Q/compare.py" repo-guard-1.json repo-guard-2.json
python3 -IB "$Q/compare.py" claude-1.json claude-2.json
```

- **G03** memerlukan tinjauan manusia atas tujuh jawaban rujukan. **G08** memerlukan bukti sesi model nyata, pengulangan, kegagalan serta penggunaan per provider yang diklaim.
- **Butir 37** memerlukan izin tersendiri untuk membuat PR uji publik di antara dua branch sementara, mengirim satu review dan satu saran sintetis, memeriksa hasil, menutup tanpa merge dan menghapus branch uji. Riwayat publik tetap ada. Pratinjau `review-pr ID_RUN NO_PR --synthetic` dan `suggest-pr ID_RUN NO_PR --panel-approved --synthetic` tetap memakai GitHub sesuai kebutuhan. Hanya tambahkan `--publish` setelah izin terpisah.
- **G09** membandingkan observasi resmi dari input identik. Satu kasus belum membuktikan kesetaraan menyeluruh. Simpan alasan perbedaan dan hasil yang belum pasti.
- **G10** memerlukan tinjauan semua bukti, keputusan cakupan versi stabil dan pemeriksaan ulang build final. Empat batas platform tetap ada untuk panel persisten, shortcut global, pengaturan native dan Hosted Claude Security. Pencarian kerentanan otonom berada di luar cakupan. Workflow kualifikasi kandidat tidak menerbitkan rilis.

Untuk ditinjau bersama, kirim hanya CSV yang sudah diperiksa, JSON observasi yang sudah disamarkan, versi alat dan catatan singkat uji menu atau kegagalan. Jangan lampirkan kredensial atau log mentah.
