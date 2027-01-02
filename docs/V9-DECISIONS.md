# Keputusan v9

- Acuan v8 tetap utuh. Versi stabil plugin dan distribusi Python 9.0.0. Riwayat RC1 dipertahankan.
- Periksa hanya laporan tersedia, dokumen pilihan dan data sintetis. Tidak ada pencarian kerentanan otomatis.
- Bukti LOCAL, CI, SIMULATED dan REAL dicatat terpisah. Tidak memakai kembali persetujuan delapan sesi v8.

- CSP-14 memakai daftar izin jalur per proyek dan opsi --approved-deployment. Izin dibaca kembali sebelum penulisan dan ekspor privat. Kunci sementara ditutup sebelum dihapus agar kompatibel dengan Windows.
- CSP-16 memisahkan hitungan laporan dari metrik yang memerlukan persetujuan. Tidak ada pengiriman jaringan oleh CLI. Layanan WSGI memerlukan autentikasi di server.
- CSP-17 menerapkan sinyal berhenti bersama untuk penulis dan peninjau patch. Upaya pertama gagal. Setelah login pulih dan izin baru diterima, [percobaan kedua](V9-PATCH.md) lulus. Kedua izin telah dipakai. Tidak ada retry otomatis. Persentase penggunaan saja tidak membuktikan izin.
- CSP-29 mempertahankan visibilitas needs-review. GitHub membuka kelima hasil SARIF mentah dalam uji QA, termasuk unsupported dengan suppression accepted. Pertahankan penyaringan hasil panel sebelum pengunggahan serta alasan lengkap pada laporan lokal. Lihat [bukti](V9-CI.md).
- Status blocked direpresentasikan oleh label. Angka selesai hanya mencakup tiket dengan dua kriteria terverifikasi, pengujian dan tinjauan silang. Bukti implementasi kandidat tidak meluluskan tahap rilis stabil secara otomatis.

## Keputusan cakupan 9.0.0

Pada 2 Januari 2027 UTC pemilik menetapkan Codex sebagai penyedia utama dan menyetujui penundaan CSP-7, CSP-9, CSP-13, CSP-18, CSP-20 serta CSP-24. Keputusan hanya mengubah kewajiban rilis ini. Baseline 25 tugas, 50 kriteria, seluruh hasil dan 20 pemeriksaan tetap tersedia. [Batas pengujian](V9-BLOCKERS.md) tetap berlaku. Penundaan tidak dihitung sebagai kelulusan pengujian eksternal.
