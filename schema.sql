CREATE TABLE IF NOT EXISTS users (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,          -- NIM untuk mahasiswa
    nama     TEXT NOT NULL,
    password TEXT NOT NULL,                 -- disimpan dalam bentuk hash
    role     TEXT NOT NULL CHECK (role IN ('admin', 'mahasiswa'))
);

CREATE TABLE IF NOT EXISTS jenis_kerusakan (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    nama     TEXT NOT NULL UNIQUE,
    kategori TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pengaduan (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kerusakan   TEXT NOT NULL,
    kategori    TEXT NOT NULL,
    lokasi      TEXT NOT NULL,
    keterangan  TEXT NOT NULL,
    prioritas   TEXT NOT NULL DEFAULT 'Sedang',
    status      TEXT NOT NULL DEFAULT 'Menunggu',
    tanggapan   TEXT NOT NULL DEFAULT '',
    dibuat_pada TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS pengaturan (
    kunci TEXT PRIMARY KEY,
    nilai TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS login_attempts (
    ip            TEXT PRIMARY KEY,
    gagal         INTEGER NOT NULL DEFAULT 0,
    blokir_sampai REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    aktor    TEXT NOT NULL DEFAULT '-',
    role     TEXT NOT NULL DEFAULT '-',
    aksi     TEXT NOT NULL,
    kategori TEXT NOT NULL DEFAULT 'sistem',
    detail   TEXT NOT NULL DEFAULT '',
    ip       TEXT NOT NULL DEFAULT '-'
);

INSERT OR IGNORE INTO pengaturan VALUES
    ('nama_situs', 'Lapor Kampus'),
    ('pengumuman', 'Laporkan kerusakan fasilitas kampus di sini.');
