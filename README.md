# Flask Starter Scaffold

Struktur minimal untuk memulai proyek Flask dengan pola app factory, blueprint, template, dan konfigurasi lingkungan.

## Struktur

```
.
├─ app/
│  ├─ __init__.py
│  ├─ config.py
│  ├─ blueprints/
│  │  └─ main/
│  │     ├─ __init__.py
│  │     └─ routes.py
│  ├─ templates/
│  │  ├─ base.html
│  │  └─ index.html
│  └─ static/
│     └─ css/style.css
├─ wsgi.py
├─ requirements.txt
└─ .env.example
```

## Fitur Dataset/Teachable-like

- Dashboard kelas: tambah/hapus kelas.
- Capture kamera berbasis WebRTC (kamera laptop atau virtual camera) per kelas.
- Upload snapshot ke server, opsi simpan wajah saja (deteksi wajah via OpenCV Haar Cascade) atau frame utuh.
- Penyimpanan gambar per kelas di folder `data/classes/<nama_kelas>`.

## Menjalankan (Windows/PowerShell)

1) Buat virtualenv dan install dependensi

```
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2) Salin env contoh dan sesuaikan

```
Copy-Item .env.example .env
```

3) Jalankan server dev

```
flask --app wsgi:app run --debug
```

Lalu buka http://127.0.0.1:5000 dan endpoint kesehatan di `/health`.

Dashboard dataset: buka `http://127.0.0.1:5000/dataset/`.

Halaman capture: klik "Buka Kamera" pada salah satu kelas.

## Catatan

- Ubah `SECRET_KEY` pada produksi.
- Pilih config via env `FLASK_ENV=development|production|testing`.
- Ubah lokasi penyimpanan dataset dengan env `DATA_DIR` (default `./data`).
