# Lapor Kampus — Sistem Pengaduan Fasilitas Kampus

Aplikasi web pengaduan fasilitas kampus berbasis **Flask** dan **SQLite** dengan dua role (**admin** dan **mahasiswa**), dilengkapi praktik **Secret Management** (`.env`) dan **Container Security** (Docker non-root, image minimal, read-only filesystem, dan Gunicorn).

---

## Fitur Utama

### Role Mahasiswa
- Registrasi akun mandiri (`/daftar`) dengan validasi NIM (angka) dan password minimal 6 karakter.
- Login dan logout dengan proteksi CSRF dan hash password (`werkzeug.security`).
- Mengirim pengaduan fasilitas kampus berdasarkan pilihan jenis kerusakan, lokasi, dan keterangan.
- Melihat riwayat pengaduan pribadi, status penanganan (`Menunggu`, `Diproses`, `Selesai`, `Ditolak`), dan tanggapan admin.

### Role Admin
- Dashboard ringkasan jumlah pengaduan per status, pencarian, dan filter status.
- Mengelola detail pengaduan (ubah status, prioritas, lokasi, keterangan, tanggapan) serta menghapus pengaduan.
- **Kelola Akun Mahasiswa (`/admin/mahasiswa`)**: melihat daftar seluruh akun mahasiswa terdaftar beserta jumlah pengaduannya, pencarian berdasarkan nama/NIM, serta **menghapus akun mahasiswa beserta seluruh pengaduan miliknya** (`ON DELETE CASCADE` dan transaksi eksplisit).
- **Log Aktivitas (`/admin/log`)**: memantau riwayat login berhasil, login gagal/terblokir, registrasi akun, penambahan/perubahan/penghapusan pengaduan, jenis kerusakan, pengaturan website, penghapusan akun mahasiswa, dan upaya akses tidak sah ke `/admin`.
- Mengelola pengaturan website (nama situs, pengumuman mahasiswa) dan daftar jenis kerusakan.
- Proteksi akses: seluruh route `/admin` dan `/admin/*` ditolak (`404 Access Denied`) bagi pengguna non-admin.

---

## Teknologi

- **Python** 3.13 (`python:3.13-slim`)
- **Flask** `3.1.3`
- **Werkzeug** `3.1.9`
- **python-dotenv** `1.2.4`
- **Gunicorn** `27.0.1`
- **SQLite** (dengan `PRAGMA foreign_keys = ON`)
- **Docker** & **Docker Compose**

---

## Struktur Proyek

```text
Projek_Cloud_Computing/
├── static/
│   └── style.css
├── templates/
│   ├── admin/
│   │   ├── dashboard.html
│   │   ├── detail.html
│   │   ├── mahasiswa.html
│   │   └── website.html
│   ├── mahasiswa/
│   │   ├── dashboard.html
│   │   └── lapor.html
│   ├── 404.html
│   ├── base.html
│   ├── daftar_akun.html
│   └── login.html
├── .dockerignore          # Memblokir .env, *.db, cache, dsb. dari build context
├── .env.example           # Template konfigurasi environment (aman untuk Git)
├── .gitignore             # Mengecualikan .env dan *.db dari Git
├── app.py                 # Aplikasi Flask utama
├── compose.yaml           # Konfigurasi Docker Compose dengan hardening keamanan
├── Dockerfile             # Image minimal, non-root user, Gunicorn, HEALTHCHECK
├── requirements.txt       # Versi dependency terbaru yang dikunci (pinned)
└── schema.sql             # Skema tabel SQLite (termasuk ON DELETE CASCADE)
```

> File `.env` dan `kampus.db` bersifat lokal (rahasia/data runtime) dan **tidak boleh** di-push ke GitHub maupun dimasukkan ke dalam Docker image.

---

## Secret Management (`.env`)

Seluruh kredensial dan secret disimpan di file `.env` (bukan di dalam source code maupun Docker image). Aplikasi **tidak memiliki password default hardcoded** — jika variabel wajib tidak diatur pada database baru, aplikasi akan berhenti dengan `RuntimeError`.

### 1. Salin Template `.env`

**Windows PowerShell:**
```powershell
Copy-Item .env.example .env
```

**Linux / macOS:**
```bash
cp .env.example .env
```

### 2. Generate `SECRET_KEY` Acak

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

### 3. Daftar Variabel Lingkungan

| Variabel | Wajib | Keterangan |
| :--- | :---: | :--- |
| `SECRET_KEY` | Ya | Kunci rahasia Flask untuk session & CSRF token |
| `DATABASE_PATH` | Tidak | Lokasi file SQLite (lokal default: `kampus.db`; di Docker otomatis `/app/data/kampus.db`) |
| `FLASK_DEBUG` | Tidak | `0` untuk produksi (default), `1` hanya untuk debugging lokal |
| `ADMIN_USERNAME` | Ya | Username login akun admin |
| `ADMIN_NAME` | Tidak | Nama tampilan admin (default: `Administrator`) |
| `ADMIN_PASSWORD` | Ya | Password akun admin (minimal 6 karakter). Perubahan di `.env` akan disinkronkan saat restart |
| `MAHASISWA_USERNAME` | Tidak | NIM (angka) akun mahasiswa contoh awal |
| `MAHASISWA_NAME` | Tidak | Nama akun mahasiswa contoh awal |
| `MAHASISWA_PASSWORD` | Tidak | Password akun mahasiswa contoh awal (minimal 6 karakter) |

> **Catatan:**
> - Akun mahasiswa awal dari `MAHASISWA_*` hanya disemai **satu kali** saat database baru (ditandai lewat kunci `seed_mahasiswa_done` di tabel `pengaturan`), sehingga jika dihapus oleh admin, akun tersebut tidak akan muncul kembali saat container restart.
> - Akun mahasiswa yang mendaftar melalui `/daftar` disimpan di tabel `users` SQLite dalam bentuk hash password, bukan di `.env`.

---

## Keamanan Aplikasi & Container

### Keamanan Aplikasi
- Tidak ada username, password, atau `SECRET_KEY` yang ditulis langsung di source code.
- Password disimpan sebagai hash menggunakan `werkzeug.security.generate_password_hash`.
- Proteksi **CSRF** pada seluruh form `POST`.
- Pembatasan percobaan login (rate limiting): salah memasukkan username/password sebanyak **5x** berturut-turut akan memblokir login sementara selama **10 detik** (status HTTP `429`, dicatat per IP di database SQLite agar tidak bisa dilewati dengan menghapus cookie).
- Cookie sesi diperketat: `SESSION_COOKIE_HTTPONLY = True` dan `SESSION_COOKIE_SAMESITE = "Lax"`.
- Akun admin tidak dapat dihapus melalui endpoint hapus mahasiswa (`role = 'mahasiswa'`).
- Sesi milik mahasiswa yang akunnya telah dihapus langsung dibersihkan pada request berikutnya.
- Dialog konfirmasi hapus di halaman admin menggunakan atribut `data-*` agar aman dari karakter kutip / XSS.

### Container Security
1. **Base image minimal**: menggunakan `python:3.13-slim` (~49 MB compressed content size).
2. **Paket sistem & dependency terbaru**: menjalankan `apt-get upgrade` saat build serta mengunci versi terbaru di `requirements.txt`.
3. **Non-root user**: aplikasi berjalan sebagai user sistem `appuser` (`uid=999`, `gid=999`), bukan `root`.
4. **`.dockerignore` & allow-list `COPY`**: file `.env`, `.env.*`, `*.db*`, `*.sqlite*`, `.git/`, dan virtualenv diblokir dari build context; `Dockerfile` juga hanya menyalin file yang diperlukan (`app.py`, `schema.sql`, `static/`, `templates/`).
5. **Tidak ada secret di dalam image**: seluruh kredensial diinjeksi saat runtime melalui `env_file: .env` / `--env-file .env`.
6. **Production WSGI server**: menggunakan **Gunicorn** (`--workers=1 --threads=4 --no-control-socket`) sebagai pengganti Flask dev server, ditambah `HEALTHCHECK` bawaan.
7. **Runtime hardening (`compose.yaml`)**:
   - `read_only: true` (root filesystem read-only)
   - `tmpfs: [/tmp]`
   - `cap_drop: [ALL]`
   - `security_opt: [no-new-privileges:true]`
   - Volume persisten `kampus_data` di `/app/data` untuk penyimpanan SQLite.

---

## Cara Menjalankan

### Opsi 1: Docker Compose (Direkomendasikan)

Pastikan file `.env` sudah dibuat dan diisi terlebih dahulu.

```powershell
docker compose up -d --build
```

Aplikasi dapat diakses di: **http://localhost:8000**

> Port default di `compose.yaml` menggunakan **`8000:5000`** karena pada beberapa sistem Windows port `5000` masuk *excluded port range*. Anda dapat menggantinya melalui variabel `HOST_PORT`, misalnya:
> ```powershell
> $env:HOST_PORT="8080"; docker compose up -d
> ```

Perintah berguna lainnya:
```powershell
# Cek status dan log container
docker compose ps
docker compose logs -f

# Restart setelah mengubah file .env
docker compose up -d

# Hentikan container (data database di volume tetap tersimpan)
docker compose down
```

### Opsi 2: Docker Manual (`docker build` + `docker run`)

```powershell
docker build -t lapor-kampus:secure .

docker run -d `
  --name lapor-kampus `
  --env-file .env `
  -e DATABASE_PATH=/app/data/kampus.db `
  -p 8000:5000 `
  -v kampus_data:/app/data `
  --read-only `
  --tmpfs /tmp `
  --cap-drop ALL `
  --security-opt no-new-privileges:true `
  lapor-kampus:secure
```

### Opsi 3: Lokal Tanpa Docker

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

---

## Vulnerability Scanning

Jika Anda memasang **Trivy** atau **Docker Scout**, jalankan pemindaian pada image hasil build:

```powershell
# Menggunakan Trivy
trivy image lapor-kampus:secure

# Menggunakan Docker Scout
docker scout cves lapor-kampus:secure
```

Verifikasi bahwa aplikasi berjalan sebagai non-root dan tidak mengandung `.env` atau `*.db`:

```powershell
docker run --rm --entrypoint sh lapor-kampus:secure -c "id; ls -la /app"
```

---

## Daftar Route Utama

| Route | Method | Hak Akses | Keterangan |
| :--- | :--- | :--- | :--- |
| `/` | `GET` | Semua | Redirect sesuai role login |
| `/login` | `GET`, `POST` | Publik | Login admin dan mahasiswa |
| `/daftar` | `GET`, `POST` | Publik | Registrasi akun mahasiswa |
| `/logout` | `POST` | Login | Keluar dari sesi |
| `/dashboard` | `GET` | Mahasiswa | Daftar pengaduan milik sendiri |
| `/lapor` | `GET`, `POST` | Mahasiswa | Kirim pengaduan baru |
| `/admin` | `GET` | Admin | Dashboard, statistik, dan filter pengaduan |
| `/admin/pengaduan/<id>` | `GET`, `POST` | Admin | Detail dan pembaruan status pengaduan |
| `/admin/pengaduan/<id>/hapus` | `POST` | Admin | Hapus pengaduan |
| `/admin/mahasiswa` | `GET` | Admin | Daftar dan pencarian akun mahasiswa |
| `/admin/mahasiswa/<id>/hapus` | `POST` | Admin | Hapus akun mahasiswa beserta pengaduannya |
| `/admin/website` | `GET`, `POST` | Admin | Pengaturan website dan daftar jenis kerusakan |
| `/admin/log` | `GET` | Admin | Panel log aktivitas (login, perubahan data/fitur, keamanan) |
| `/admin/log/bersihkan` | `POST` | Admin | Membersihkan log aktivitas lama |

---

## Sebelum Push ke GitHub

Pastikan file rahasia dan database lokal tidak ikut ter-commit:

```powershell
git status
```

Pastikan `.env` dan `kampus.db` **tidak** muncul di daftar file yang akan di-commit (keduanya sudah diabaikan oleh `.gitignore`). Yang ikut di-push cukup `.env.example` sebagai contoh konfigurasi.
