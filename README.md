# Dashboard Kependudukan DKI Jakarta

Aplikasi Streamlit menyediakan Dashboard, EDA, Insight, akses VIEWER publik
tanpa login, autentikasi ADMIN, serta manajemen dataset. CSV dan Excel
(`.xlsx`, `.xls`, `.xlsm`) menggunakan pipeline analitik yang sama.

## Menjalankan lokal

Dari folder `dashboard_kependudukan_jakarta`:

```powershell
py -m pip install -r requirements.txt
py -m streamlit run app.py
```

Folder induk juga menyediakan `run.bat`.

## Konfigurasi akun ADMIN

Dashboard dapat dilihat tanpa login dengan hak VIEWER. Untuk mengaktifkan fitur
ADMIN, buat hash password:

```powershell
py auth.py hash-password
```

Masukkan password minimal 12 karakter saat diminta. Simpan hash dan secret
acak minimal 32 karakter di `.streamlit\secrets.toml` (jangan commit file ini):

```toml
AUTH_SECRET = "ganti-dengan-rahasia-acak-minimal-32-karakter"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD_HASH = "pbkdf2_sha256$...hash-admin..."
```

Generate secret dengan `py -c "import secrets; print(secrets.token_urlsafe(32))"`.
Konfigurasi yang sama dapat diberikan melalui environment variables. Jika akun
ADMIN belum dikonfigurasi, dashboard tetap dapat dilihat, tetapi fungsi
administrasi tidak tersedia.

ADMIN dapat login melalui menu di sidebar, lalu mengunggah, mengunduh, dan
menghapus dataset, serta mengekspor laporan PDF. Pengunjung tanpa login mendapat
akses VIEWER: melihat dataset tersimpan dan menggunakan filter, dashboard, EDA,
serta insight. Logout ADMIN mengembalikan aplikasi ke akses publik VIEWER.

## Penyimpanan dataset

Secara default, aplikasi lokal menggunakan SQLite di `data\datasets.sqlite3`
dan file di `data\uploads\`. `DATABASE_PATH` dan `UPLOAD_DIR` dapat diarahkan
ke direktori lain. File diberi nama berdasarkan ID unik, jadi upload dengan nama
asli yang sama tidak menimpa data sebelumnya.

Penyimpanan lokal hanya untuk development atau host dengan disk persisten.
Disk aplikasi Streamlit Community Cloud dapat hilang saat restart/redeploy.
Untuk deployment, siapkan layanan PostgreSQL dan object storage S3-compatible,
lalu konfigurasi secrets:

```toml
DATABASE_URL = "postgresql://user:password@host:5432/database"
STORAGE_BACKEND = "s3"
S3_BUCKET = "bucket-dataset"
AWS_DEFAULT_REGION = "ap-southeast-1"
AWS_ACCESS_KEY_ID = "..."
AWS_SECRET_ACCESS_KEY = "..."
# Opsional untuk layanan S3-compatible non-AWS:
# S3_ENDPOINT_URL = "https://object-storage.example"
```

PostgreSQL dikelola di luar aplikasi; kredensial database/object storage hanya
disimpan di environment variables atau Streamlit Secrets, bukan di repository.
Sebelum deploy, verifikasi bahwa instance database dan bucket dapat diakses.

## Deploy ke Streamlit Community Cloud

1. Push folder aplikasi ke GitHub dan pastikan `requirements.txt` ikut ter-commit.
2. Buat app di Streamlit Community Cloud, pilih repository, branch, dan
   `dashboard_kependudukan_jakarta/app.py` sebagai entry point.
3. Di **App settings → Secrets**, salin seluruh konfigurasi akun, PostgreSQL,
   dan object storage di atas. Buat hash password lokal menggunakan perintah
   `py auth.py hash-password`; jangan memasukkan password plaintext ke Secrets.
4. Deploy lalu uji akses publik VIEWER, login ADMIN, upload, pilih dataset, dan
   akses ulang dataset setelah app restart.

Untuk deployment berbasis Docker:

```powershell
docker build -t kependudukan .
docker run -p 8501:8501 --env-file .env kependudukan
```

Jangan commit `.env` atau `secrets.toml`; gunakan hash password dan kredensial
penyimpanan eksternal pada environment yang aman.
