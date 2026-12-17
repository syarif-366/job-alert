# Job Alert pribadi

Mengumpulkan loker baru 3x sehari (08.00, 13.00, 19.00 WIB), memberi skor kecocokan berdasarkan kata kunci di `profile.json`, mengirim ringkasannya ke Telegram, dan menampilkan semuanya di website yang bisa di-install di HP.

| Alert | Mengambil loker yang muncul |
|---|---|
| 08.00 | 19.00 kemarin sampai 08.00 |
| 13.00 | 08.00 sampai 13.00 |
| 19.00 | 13.00 sampai 19.00 |

Kategori: **Tinggi** di atas 70%, **Sedang** 50-70%, **Rendah** 30 sampai di bawah 50%. Di bawah 30% tidak diambil.

## Isi folder

| File | Fungsi |
|---|---|
| `profile.json` | "Ingatan" sistem: posisi incaran, kata kunci, lokasi, pengalaman. Tidak berisi nama, HP, atau email. |
| `config.json` | Sumber loker: domain email job alert dan channel Telegram publik |
| `alert.py`, `scoring.py` | Mesin alert dan penilaian |
| `web/` | Website (bisa di-install sebagai aplikasi) |
| `.github/workflows/job-alert.yml` | Jadwal otomatis di GitHub |
| `tests/test_local.py` | Uji tanpa internet: `python tests/test_local.py` |

## Pemasangan (sekali saja)

### 1. Buat bot Telegram
1. Di Telegram, buka **@BotFather**, kirim `/newbot`, ikuti langkahnya. Simpan **token** yang diberikan.
2. Kirim pesan apa saja ke bot baru kamu.
3. Buka di browser: `https://api.telegram.org/bot<TOKEN>/getUpdates`. Cari angka di `"chat":{"id": ...}`. Itu **chat id** kamu.

### 2. Pasang job alert di setiap portal (pakai akunmu sendiri, langsung di portalnya)
- **LinkedIn**: Jobs, cari misalnya "Sales Supervisor" lokasi Pekanbaru, lalu nyalakan **Set alert** (kirim ke email, harian).
- **JobStreet**: cari, lalu **Simpan pencarian** dan aktifkan email.
- **Glints** dan **Kalibrr**: aktifkan notifikasi email loker.

Kata kunci yang disarankan: Sales Supervisor, Salesman, Sales Canvasser, Sales Taking Order, Sales FMCG, Sales Executive, Account Officer. Lokasi: Pekanbaru dan Riau.

### 3. Buat App Password Gmail
Sistem membaca email job alert lewat App Password, bukan password utama Gmail.
1. Pastikan **Verifikasi 2 Langkah** Google aktif.
2. Buka https://myaccount.google.com/apppasswords, buat dengan nama `job-alert`, salin 16 hurufnya.
3. Jangan kirim App Password ini ke siapa pun. Simpan hanya di GitHub Secrets (langkah 4).

### 4. Pasang di GitHub
1. Buat repository baru, misalnya `job-alert`. Bisa **Public** (gratis untuk website). Isinya tidak memuat data pribadi, tetapi daftar loker di website bisa dilihat siapa pun yang tahu alamatnya.
2. Upload seluruh isi folder ini ke repository tersebut.
3. **Settings, Secrets and variables, Actions, New repository secret**, isi empat secret:
   - `GMAIL_USER`: alamat Gmail kamu
   - `GMAIL_APP_PASSWORD`: App Password dari langkah 3
   - `TELEGRAM_BOT_TOKEN`: token dari langkah 1
   - `TELEGRAM_CHAT_ID`: chat id dari langkah 1
4. **Settings, Pages, Source: GitHub Actions**.
5. Tab **Actions**, pilih **Job Alert**, klik **Run workflow** untuk uji pertama. Alert pertama mengambil 24 jam terakhir.
6. Setelah berhasil, alamat website muncul di Settings, Pages (contoh `https://namakamu.github.io/job-alert/`). Simpan di **Settings, Secrets and variables, Actions, Variables** dengan nama `SITE_URL` agar link-nya ikut di pesan Telegram.

### 5. Install di HP
Buka alamat website di Chrome (Android), lalu ketuk **Install aplikasi** atau menu titik tiga, **Tambahkan ke layar utama**. Di iPhone: Safari, Share, **Add to Home Screen**.

## Perawatan
- **Menambah channel Telegram loker**: isi `telegram_channels` di `config.json`, misalnya `["namachannel"]` (channel harus publik, cek dengan membuka `https://t.me/s/namachannel`).
- **Mengubah posisi incaran atau kata kunci**: edit `profile.json`, lalu jalankan `python tests/test_local.py`.
- **Jam alert kadang telat beberapa menit**: itu wajar untuk jadwal gratis GitHub. Jadwal sengaja dimulai 10 menit lebih awal.
- Jika satu sumber gagal (misalnya App Password salah), pesan Telegram tetap terkirim dengan tanda peringatan.
- GitHub mematikan jadwal otomatis jika repository tidak ada aktivitas 60 hari. Karena setiap alert menyimpan hasil ke repository, hal ini biasanya tidak terjadi.
