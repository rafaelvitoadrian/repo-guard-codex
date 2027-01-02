# Batas dukungan v9.0.0 dan validasi opsional

Pemilik menetapkan enam tiket berikut sebagai opsional untuk 9.0.0. Label blocked menjelaskan prasyarat eksternal, sedangkan optional-v9.0.0 menandai pengecualian rilis. Status tetap In Progress. Empat Epic masih terbuka. Tidak ada izin tambahan untuk memakai penyedia atau melakukan pengujian berbayar.

| Tiket | Bukti yang belum tersedia | Langkah berikut |
|---|---|---|
| CSP-7 dan CSP-9 | Codex Desktop native. Host MCP lokal dan Chromium sudah diuji. | Pada mesin berklien resmi catat versi dan OS, uji percakapan, sidebar, taut/putus, empat preferensi dan buka ulang tanpa sesi baru. Bila API tidak mendukungnya, minta keputusan cakupan. |
| CSP-13 | Konektor resmi Hosted Claude Security dan izin baca organisasi tidak terhubung. | Pakai jalur resmi baca-saja untuk daftar proyek, detail, perubahan status dan deduplikasi. Lihat V9-SOURCES.md untuk alternatif impor. |
| CSP-18 dan CSP-20 | Layanan prioritas dan akun API nyata belum diuji. | Dapatkan persetujuan akun dan biaya resmi per tujuan sebelum memakai V9-MODEL.md. Maksimal 24 sesi API untuk semua adaptor, batas penerimaan 240.000 token. Batas estimasi bukan jaminan tagihan. |
| CSP-24 | Tidak ada pasangan observasi resmi kedua produk. | Ikuti V9-BENCHMARK.md dengan data dan versi tetap, izin khusus dan dua putaran. Jangan menyimpulkan akurasi dari simulasi. |

Pengingat PostToolUse memerlukan persetujuan host. Pemetaan hanya memakai jurnal yang dipilih. Uji dashboard memakai WSGI loopback tanpa deployment atau autentikasi organisasi nyata. Operator mengatur TLS, identitas, retensi dan pencadangan. Tidak ada permintaan perubahan billing, rahasia atau OTP melalui chat.
