"""Sistem Pengaduan Fasilitas Kampus dengan 2 role: admin dan mahasiswa."""
import math
import os
import secrets
import sqlite3
import time
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)

secret_key = os.environ.get("SECRET_KEY", "").strip()
if not secret_key:
    raise RuntimeError("SECRET_KEY wajib diatur di file .env atau environment variable.")

db_path = Path(os.environ.get("DATABASE_PATH", BASE_DIR / "kampus.db"))
db_path.parent.mkdir(parents=True, exist_ok=True)

app.config["SECRET_KEY"] = secret_key
app.config["DATABASE"] = db_path
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

KATEGORI = ["Ruang Kelas", "Laboratorium", "Toilet", "Listrik & AC", "Internet/WiFi",
            "Perpustakaan", "Parkir", "Lainnya"]
PRIORITAS = ["Rendah", "Sedang", "Tinggi"]
STATUS = ["Menunggu", "Diproses", "Selesai", "Ditolak"]

MAKS_GAGAL_LOGIN = 5
DURASI_BLOKIR_LOGIN = 10  # detik

KERUSAKAN_AWAL = [
    ("AC tidak dingin / mati", "Listrik & AC"),
    ("Lampu mati", "Listrik & AC"),
    ("Proyektor rusak", "Ruang Kelas"),
    ("Kursi atau meja rusak", "Ruang Kelas"),
    ("Komputer laboratorium rusak", "Laboratorium"),
    ("Keran bocor / air mati", "Toilet"),
    ("WiFi bermasalah", "Internet/WiFi"),
    ("Kerusakan lainnya", "Lainnya"),
]


# ---------- Database ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def tutup_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, params=()):
    return get_db().execute(sql, params).fetchall()


def satu(sql, params=()):
    return get_db().execute(sql, params).fetchone()


def jalankan(sql, params=()):
    db = get_db()
    cur = db.execute(sql, params)
    db.commit()
    return cur


def init_db():
    with app.app_context():
        get_db().executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))

        admin_username = os.environ.get("ADMIN_USERNAME", "").strip()
        admin_nama = os.environ.get("ADMIN_NAME", "Administrator").strip() or "Administrator"
        admin_password = os.environ.get("ADMIN_PASSWORD", "")

        admin = satu("SELECT * FROM users WHERE role = 'admin' ORDER BY id LIMIT 1")
        if admin is None:
            if not admin_username or not admin_password:
                raise RuntimeError(
                    "ADMIN_USERNAME dan ADMIN_PASSWORD wajib diatur di file .env "
                    "atau environment variable."
                )
            if len(admin_password) < 6:
                raise RuntimeError("ADMIN_PASSWORD minimal 6 karakter.")
            jalankan(
                "INSERT INTO users (username, nama, password, role) VALUES (?, ?, ?, 'admin')",
                (admin_username, admin_nama, generate_password_hash(admin_password)),
            )
            for nama, kategori in KERUSAKAN_AWAL:
                jalankan(
                    "INSERT OR IGNORE INTO jenis_kerusakan (nama, kategori) VALUES (?, ?)",
                    (nama, kategori),
                )
        elif admin_username and admin_password:
            if (
                admin["username"] != admin_username
                or admin["nama"] != admin_nama
                or not check_password_hash(admin["password"], admin_password)
            ):
                if len(admin_password) < 6:
                    raise RuntimeError("ADMIN_PASSWORD minimal 6 karakter.")
                jalankan(
                    "UPDATE users SET username = ?, nama = ?, password = ? WHERE id = ?",
                    (admin_username, admin_nama, generate_password_hash(admin_password), admin["id"]),
                )

        mhs_username = os.environ.get("MAHASISWA_USERNAME", "").strip()
        mhs_nama = os.environ.get("MAHASISWA_NAME", "").strip()
        mhs_password = os.environ.get("MAHASISWA_PASSWORD", "")
        if (mhs_username or mhs_nama or mhs_password) and not satu(
            "SELECT 1 FROM pengaturan WHERE kunci = 'seed_mahasiswa_done'"
        ):
            if not (mhs_username.isdigit() and mhs_nama and len(mhs_password) >= 6):
                raise RuntimeError(
                    "Jika diatur di .env, MAHASISWA_USERNAME harus berupa NIM (angka), "
                    "MAHASISWA_NAME wajib diisi, dan MAHASISWA_PASSWORD minimal 6 karakter."
                )
            jalankan(
                "INSERT OR IGNORE INTO users (username, nama, password, role) "
                "VALUES (?, ?, ?, 'mahasiswa')",
                (mhs_username, mhs_nama, generate_password_hash(mhs_password)),
            )
            jalankan(
                "INSERT OR REPLACE INTO pengaturan (kunci, nilai) VALUES ('seed_mahasiswa_done', '1')"
            )


# ---------- Login, hak akses, CSRF ----------
KATEGORI_LOG = ["auth", "pengaduan", "website", "akun", "keamanan"]


def catat_log(aksi, kategori="sistem", detail="", aktor=None, role=None):
    if aktor is None:
        aktor = g.user["username"] if getattr(g, "user", None) else "-"
    if role is None:
        role = g.user["role"] if getattr(g, "user", None) else "-"
    ip = (request.remote_addr or "-") if request else "-"
    jalankan(
        "INSERT INTO activity_logs (aktor, role, aksi, kategori, detail, ip) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            str(aktor or "-")[:50],
            str(role or "-")[:20],
            str(aksi)[:80],
            str(kategori)[:30],
            str(detail)[:300],
            str(ip)[:45],
        ),
    )


def token_csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


@app.before_request
def periksa_request():
    g.user = None
    if "user_id" in session:
        g.user = satu("SELECT * FROM users WHERE id = ?", (session["user_id"],))
        if g.user is None:
            session.clear()

    # Semua alamat /admin hanya untuk admin, termasuk yang tidak terdaftar.
    if request.path == "/admin" or request.path.startswith("/admin/"):
        if g.user is None or g.user["role"] != "admin":
            if g.user is not None:
                catat_log("Akses admin ditolak", "keamanan", f"Mencoba mengakses {request.path}")
            return render_template("404.html", ditolak=True), 404

    if request.method == "POST":
        token = session.get("csrf")
        if not token or request.form.get("csrf") != token:
            abort(400)


@app.context_processor
def data_global():
    situs = {b["kunci"]: b["nilai"] for b in query("SELECT * FROM pengaturan")}
    return {"situs": situs, "token_csrf": token_csrf}


def khusus_mahasiswa(fungsi):
    @wraps(fungsi)
    def pembungkus(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        if g.user["role"] != "mahasiswa":
            return redirect(url_for("admin_dashboard"))
        return fungsi(*args, **kwargs)
    return pembungkus


def isian(nama, maks):
    return request.form.get(nama, "").strip()[:maks]


# ---------- Akun ----------
@app.route("/")
def beranda():
    if g.user is None:
        return redirect(url_for("login"))
    tujuan = "admin_dashboard" if g.user["role"] == "admin" else "dashboard"
    return redirect(url_for(tujuan))


def sisa_blokir_login(ip):
    baris = satu("SELECT gagal, blokir_sampai FROM login_attempts WHERE ip = ?", (ip,))
    if baris is None:
        return 0
    sisa = baris["blokir_sampai"] - time.time()
    if sisa > 0:
        return math.ceil(sisa)
    if baris["blokir_sampai"] > 0:
        jalankan("DELETE FROM login_attempts WHERE ip = ?", (ip,))
    return 0


def catat_login_gagal(ip):
    sekarang = time.time()
    baris = satu("SELECT gagal, blokir_sampai FROM login_attempts WHERE ip = ?", (ip,))
    gagal = 0 if (baris is None or (baris["blokir_sampai"] > 0 and baris["blokir_sampai"] <= sekarang)) else baris["gagal"]
    gagal += 1
    if gagal >= MAKS_GAGAL_LOGIN:
        jalankan(
            "INSERT OR REPLACE INTO login_attempts (ip, gagal, blokir_sampai) VALUES (?, 0, ?)",
            (ip, sekarang + DURASI_BLOKIR_LOGIN),
        )
        return True, DURASI_BLOKIR_LOGIN
    jalankan(
        "INSERT OR REPLACE INTO login_attempts (ip, gagal, blokir_sampai) VALUES (?, ?, 0)",
        (ip, gagal),
    )
    return False, MAKS_GAGAL_LOGIN - gagal


def reset_login_gagal(ip):
    jalankan("DELETE FROM login_attempts WHERE ip = ?", (ip,))


@app.route("/login", methods=["GET", "POST"])
def login():
    ip = request.remote_addr or "unknown"
    sisa = sisa_blokir_login(ip)
    if sisa > 0:
        if request.method == "POST":
            percobaan = isian("username", 30) or "-"
            catat_log(
                "Login ditolak (terblokir)",
                "auth",
                f"IP masih diblokir ({sisa} detik tersisa)",
                aktor=percobaan,
                role="-",
            )
            return render_template("login.html", blokir_sisa=sisa), 429
        return render_template("login.html", blokir_sisa=sisa)

    if request.method == "POST":
        username = isian("username", 30)
        user = satu("SELECT * FROM users WHERE username = ?", (username,))
        if user and check_password_hash(user["password"], request.form.get("password", "")):
            reset_login_gagal(ip)
            session.clear()
            session["user_id"] = user["id"]
            catat_log(
                "Login berhasil",
                "auth",
                f"{user['nama']} berhasil masuk",
                aktor=user["username"],
                role=user["role"],
            )
            return redirect(url_for("beranda"))
        diblokir, info = catat_login_gagal(ip)
        if diblokir:
            catat_log(
                "Login gagal (diblokir)",
                "auth",
                f"Salah {MAKS_GAGAL_LOGIN}x berturut-turut, diblokir {info} detik",
                aktor=username or "-",
                role="-",
            )
            return render_template("login.html", blokir_sisa=info), 429
        catat_log(
            "Login gagal",
            "auth",
            f"Username atau password salah (sisa percobaan: {info})",
            aktor=username or "-",
            role="-",
        )
        flash(f"NIM/username atau password salah. Sisa percobaan: {info}.", "gagal")
    return render_template("login.html", blokir_sisa=0)


@app.route("/daftar", methods=["GET", "POST"])
def daftar_akun():
    if request.method == "POST":
        nim, nama = isian("nim", 20), isian("nama", 100)
        password = request.form.get("password", "")
        if not nim.isdigit() or not nama:
            flash("Nama wajib diisi dan NIM harus berupa angka.", "gagal")
        elif len(password) < 6:
            flash("Password minimal 6 karakter.", "gagal")
        else:
            try:
                # Pendaftaran selalu membuat role mahasiswa, tidak pernah admin.
                jalankan("INSERT INTO users (username, nama, password, role)"
                         " VALUES (?, ?, ?, 'mahasiswa')",
                         (nim, nama, generate_password_hash(password)))
                catat_log(
                    "Registrasi mahasiswa",
                    "akun",
                    f"Akun mahasiswa baru: {nama}",
                    aktor=nim,
                    role="mahasiswa",
                )
                flash("Akun berhasil dibuat, silakan login.", "sukses")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("NIM sudah terdaftar.", "gagal")
    return render_template("daftar_akun.html")


@app.route("/logout", methods=["POST"])
def logout():
    if g.user is not None:
        catat_log("Logout", "auth", f"{g.user['nama']} keluar dari sesi")
    session.clear()
    return redirect(url_for("login"))


# ---------- Mahasiswa: hanya melihat dan mengirim pengaduan ----------
@app.route("/dashboard")
@khusus_mahasiswa
def dashboard():
    data = query("SELECT * FROM pengaduan WHERE user_id = ? ORDER BY id DESC", (g.user["id"],))
    return render_template("mahasiswa/dashboard.html", data=data)


@app.route("/lapor", methods=["GET", "POST"])
@khusus_mahasiswa
def lapor():
    if request.method == "POST":
        jenis = satu("SELECT * FROM jenis_kerusakan WHERE id = ?", (isian("kerusakan", 10),))
        lokasi, keterangan = isian("lokasi", 100), isian("keterangan", 1000)
        if jenis is None or not lokasi or not keterangan:
            flash("Pilih jenis kerusakan, lalu isi lokasi dan keterangan.", "gagal")
        else:
            jalankan("INSERT INTO pengaduan (user_id, kerusakan, kategori, lokasi, keterangan)"
                     " VALUES (?, ?, ?, ?, ?)",
                     (g.user["id"], jenis["nama"], jenis["kategori"], lokasi, keterangan))
            catat_log("Buat pengaduan", "pengaduan", f"{jenis['nama']} di {lokasi}")
            flash("Pengaduan berhasil dikirim.", "sukses")
            return redirect(url_for("dashboard"))
    pilihan = query("SELECT * FROM jenis_kerusakan ORDER BY kategori, nama")
    return render_template("mahasiswa/lapor.html", pilihan=pilihan)


# ---------- Admin ----------
SQL_PENGADUAN = ("SELECT p.*, u.nama, u.username AS nim FROM pengaduan p"
                 " JOIN users u ON u.id = p.user_id")


@app.route("/admin")
def admin_dashboard():
    status = request.args.get("status", "")
    cari = request.args.get("q", "").strip()
    sql, params = SQL_PENGADUAN + " WHERE 1=1", []
    if status in STATUS:
        sql += " AND p.status = ?"
        params.append(status)
    if cari:
        sql += " AND (p.kerusakan LIKE ? OR p.lokasi LIKE ? OR u.nama LIKE ?)"
        params += [f"%{cari}%"] * 3
    jumlah = {s: 0 for s in STATUS}
    for b in query("SELECT status, COUNT(*) AS n FROM pengaduan GROUP BY status"):
        jumlah[b["status"]] = b["n"]
    return render_template("admin/dashboard.html", data=query(sql + " ORDER BY p.id DESC", params),
                           jumlah=jumlah, status=status, q=cari, semua_status=STATUS)


@app.route("/admin/pengaduan/<int:id_>", methods=["GET", "POST"])
def admin_detail(id_):
    p = satu(SQL_PENGADUAN + " WHERE p.id = ?", (id_,))
    if p is None:
        abort(404)
    if request.method == "POST":
        lokasi, keterangan = isian("lokasi", 100), isian("keterangan", 1000)
        status, prioritas = request.form.get("status"), request.form.get("prioritas")
        if status not in STATUS or prioritas not in PRIORITAS or not lokasi or not keterangan:
            flash("Data belum lengkap atau tidak valid.", "gagal")
        else:
            jalankan("UPDATE pengaduan SET lokasi=?, keterangan=?, status=?, prioritas=?,"
                     " tanggapan=? WHERE id=?",
                     (lokasi, keterangan, status, prioritas, isian("tanggapan", 1000), id_))
            catat_log(
                "Perbarui pengaduan",
                "pengaduan",
                f"#{id_} ({p['kerusakan']}) -> status: {status}, prioritas: {prioritas}",
            )
            flash("Pengaduan diperbarui.", "sukses")
            return redirect(url_for("admin_detail", id_=id_))
    return render_template("admin/detail.html", p=p, semua_status=STATUS, prioritas=PRIORITAS)


@app.route("/admin/pengaduan/<int:id_>/hapus", methods=["POST"])
def admin_hapus(id_):
    p = satu("SELECT kerusakan FROM pengaduan WHERE id = ?", (id_,))
    jalankan("DELETE FROM pengaduan WHERE id = ?", (id_,))
    if p is not None:
        catat_log("Hapus pengaduan", "pengaduan", f"#{id_} ({p['kerusakan']}) dihapus")
    flash("Pengaduan dihapus.", "sukses")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/website", methods=["GET", "POST"])
def admin_website():
    if request.method == "POST":
        nama, pengumuman = isian("nama_situs", 50), isian("pengumuman", 300)
        if not nama:
            flash("Nama website wajib diisi.", "gagal")
        else:
            jalankan("UPDATE pengaturan SET nilai=? WHERE kunci='nama_situs'", (nama,))
            jalankan("UPDATE pengaturan SET nilai=? WHERE kunci='pengumuman'", (pengumuman,))
            catat_log("Ubah pengaturan website", "website", f"Nama situs: {nama}")
            flash("Tampilan website diperbarui.", "sukses")
            return redirect(url_for("admin_website"))
    return render_template("admin/website.html", kategori=KATEGORI,
                           pilihan=query("SELECT * FROM jenis_kerusakan ORDER BY kategori, nama"))


@app.route("/admin/kerusakan", methods=["POST"])
@app.route("/admin/kerusakan/<int:id_>", methods=["POST"])
def admin_simpan_kerusakan(id_=None):
    nama, kategori = isian("nama", 80), request.form.get("kategori")
    if not nama or kategori not in KATEGORI:
        flash("Nama dan kategori kerusakan wajib diisi.", "gagal")
    else:
        try:
            if id_ is None:
                jalankan("INSERT INTO jenis_kerusakan (nama, kategori) VALUES (?, ?)",
                         (nama, kategori))
                catat_log("Tambah jenis kerusakan", "website", f"{nama} ({kategori})")
            else:
                jalankan("UPDATE jenis_kerusakan SET nama=?, kategori=? WHERE id=?",
                         (nama, kategori, id_))
                catat_log("Ubah jenis kerusakan", "website", f"#{id_} -> {nama} ({kategori})")
            flash("Jenis kerusakan disimpan.", "sukses")
        except sqlite3.IntegrityError:
            flash("Nama kerusakan sudah ada.", "gagal")
    return redirect(url_for("admin_website"))


@app.route("/admin/kerusakan/<int:id_>/hapus", methods=["POST"])
def admin_hapus_kerusakan(id_):
    k = satu("SELECT nama, kategori FROM jenis_kerusakan WHERE id = ?", (id_,))
    jalankan("DELETE FROM jenis_kerusakan WHERE id = ?", (id_,))
    if k is not None:
        catat_log("Hapus jenis kerusakan", "website", f"#{id_} ({k['nama']}) dihapus")
    flash("Jenis kerusakan dihapus.", "sukses")
    return redirect(url_for("admin_website"))


@app.route("/admin/mahasiswa")
def admin_mahasiswa():
    cari = request.args.get("q", "").strip()
    sql = (
        "SELECT u.id, u.username, u.nama, COUNT(p.id) AS jumlah_pengaduan "
        "FROM users u LEFT JOIN pengaduan p ON p.user_id = u.id "
        "WHERE u.role = 'mahasiswa'"
    )
    params = []
    if cari:
        sql += " AND (u.username LIKE ? OR u.nama LIKE ?)"
        params += [f"%{cari}%"] * 2
    sql += " GROUP BY u.id ORDER BY u.id DESC"
    return render_template("admin/mahasiswa.html", data=query(sql, params), q=cari)


@app.route("/admin/mahasiswa/<int:id_>/hapus", methods=["POST"])
def admin_hapus_mahasiswa(id_):
    mhs = satu("SELECT id, username, nama FROM users WHERE id = ? AND role = 'mahasiswa'", (id_,))
    if mhs is None:
        flash("Akun mahasiswa tidak ditemukan.", "gagal")
        return redirect(url_for("admin_mahasiswa"))
    db = get_db()
    jml_pengaduan = db.execute("SELECT COUNT(*) FROM pengaduan WHERE user_id = ?", (id_,)).fetchone()[0]
    db.execute("DELETE FROM pengaduan WHERE user_id = ?", (id_,))
    db.execute("DELETE FROM users WHERE id = ? AND role = 'mahasiswa'", (id_,))
    db.commit()
    catat_log(
        "Hapus akun mahasiswa",
        "akun",
        f"{mhs['nama']} ({mhs['username']}) beserta {jml_pengaduan} pengaduan dihapus",
    )
    flash(
        f"Akun mahasiswa {mhs['nama']} ({mhs['username']}) beserta pengaduannya telah dihapus.",
        "sukses",
    )
    return redirect(url_for("admin_mahasiswa"))


@app.route("/admin/log")
def admin_log():
    kategori = request.args.get("kategori", "")
    tipe = request.args.get("tipe", "")
    cari = request.args.get("q", "").strip()

    sql, params = "SELECT * FROM activity_logs WHERE 1=1", []
    if kategori in KATEGORI_LOG:
        sql += " AND kategori = ?"
        params.append(kategori)
    if tipe == "login_sukses":
        sql += " AND aksi = 'Login berhasil'"
    elif tipe == "login_gagal":
        sql += " AND (aksi LIKE 'Login gagal%' OR aksi LIKE 'Login ditolak%')"
    elif tipe == "perubahan":
        sql += " AND kategori IN ('website', 'pengaduan', 'akun')"
    if cari:
        sql += " AND (aktor LIKE ? OR aksi LIKE ? OR detail LIKE ? OR ip LIKE ?)"
        params += [f"%{cari}%"] * 4

    ringkas = {
        "total": satu("SELECT COUNT(*) AS n FROM activity_logs")["n"],
        "login_sukses": satu("SELECT COUNT(*) AS n FROM activity_logs WHERE aksi = 'Login berhasil'")["n"],
        "login_gagal": satu(
            "SELECT COUNT(*) AS n FROM activity_logs "
            "WHERE aksi LIKE 'Login gagal%' OR aksi LIKE 'Login ditolak%'"
        )["n"],
        "perubahan": satu(
            "SELECT COUNT(*) AS n FROM activity_logs "
            "WHERE kategori IN ('website', 'pengaduan', 'akun')"
        )["n"],
    }
    data = query(sql + " ORDER BY id DESC LIMIT 500", params)
    return render_template(
        "admin/log.html",
        data=data,
        ringkas=ringkas,
        kategori=kategori,
        tipe=tipe,
        q=cari,
        semua_kategori=KATEGORI_LOG,
    )


@app.route("/admin/log/bersihkan", methods=["POST"])
def admin_bersihkan_log():
    db = get_db()
    jumlah = db.execute("SELECT COUNT(*) FROM activity_logs").fetchone()[0]
    db.execute("DELETE FROM activity_logs")
    db.commit()
    catat_log("Bersihkan log aktivitas", "keamanan", f"{jumlah} entri log lama dihapus")
    flash("Log aktivitas berhasil dibersihkan.", "sukses")
    return redirect(url_for("admin_log"))


@app.errorhandler(404)
def tidak_ditemukan(_error):
    return render_template("404.html", ditolak=False), 404


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
