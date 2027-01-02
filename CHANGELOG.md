# Riwayat rilis

## 9.0.0 · 2 Januari 2027

- Codex menjadi penyedia utama yang divalidasi untuk triase dan perbaikan. Alur T1 lulus dengan sepuluh sesi terpisah, dua uji sebelum dan sesudah perubahan serta rollback.
- Peta panel dan jurnal, dashboard multi-repositori, persetujuan sumber, pemantauan biaya dan perubahan CI dari RC1 masuk ke rilis stabil.
- Ekspor lokal mempertahankan alasan putusan. Dalam pengujian Code Scanning, GitHub tetap membuka hasil dengan suppression accepted. Panel produksi menyaring penolakan bulat sebelum unggahan.
- Enam tugas eksternal bersifat opsional. Lihat [cakupan](docs/RILIS-V9.md), [instalasi dan rollback](docs/V9-MIGRATION.md) serta [bukti uji](docs/V9-TEST-RESULTS.md).

## 9.0.0-rc.1 · Prarilis untuk pengujian

- Panel MCP menyediakan peta interaktif berdasarkan persetujuan, status agen dari jurnal dan pengingat lokal opsional.
- Dashboard WSGI menyajikan ringkasan per proyek. Metrik lintas proyek memerlukan persetujuan. Izin sumber Git dapat dicabut.
- Panel model mendukung layanan prioritas terbatas, perpindahan dalam penyedia yang disetujui serta batas biaya estimasi. Biaya yang tidak dilaporkan tetap tidak diketahui.
- Ambang manual dan jadwal konsisten. Profil tes patch membatasi variabel. Ekspor SARIF mempertahankan status dan alasan terdahulu.
- Kualifikasi menambahkan pemasangan tiga OS, verifikasi paket setelah pengunduhan, tolok ukur antrean, pemulihan dan skenario patch sintetis.

Lihat [migrasi](docs/V9-MIGRATION.md), [pengujian](docs/V9-TEST-RESULTS.md) dan [batas](docs/V9-BLOCKERS.md). Validasi native, provider nyata dan perbandingan lintas produk masih terbuka.

## 8.0.0 · Stabil

[Hasil pengujian dan catatan rilis](docs/RILIS-V8.md).
