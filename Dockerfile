# Base image minimal dan ringan
FROM python:3.13-slim

# Environment non-secret untuk keamanan & efisiensi Python
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DATABASE_PATH=/app/data/kampus.db

# Perbarui paket sistem untuk menambal celah keamanan terbaru
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# Buat non-root user dan group khusus untuk menjalankan aplikasi
RUN groupadd --system appgroup \
    && useradd --system --gid appgroup --create-home appuser

WORKDIR /app

# Install dependency lebih dulu agar layer bisa di-cache
COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Salin source code (file .env & *.db diblokir oleh .dockerignore)
COPY --chown=appuser:appgroup app.py schema.sql ./
COPY --chown=appuser:appgroup static ./static
COPY --chown=appuser:appgroup templates ./templates

# Folder khusus penyimpanan database SQLite yang bisa ditulis oleh non-root user
RUN mkdir -p /app/data && chown -R appuser:appgroup /app/data

# Jalankan aplikasi sebagai non-root user
USER appuser

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/login', timeout=3)" || exit 1

# Gunakan Gunicorn (production WSGI server), bukan Flask dev server
# 1 worker dengan threads agar penulisan SQLite tetap aman dari lock
CMD ["gunicorn", "--workers=1", "--threads=4", "--no-control-socket", "--bind=0.0.0.0:5000", "app:app"]
