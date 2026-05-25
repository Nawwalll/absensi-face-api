# Deploy Always-On (HTTPS Tetap)

Dokumen ini untuk mode "guru bisa akses kapan saja" tanpa menyalakan laptop lokal.

## Status saat ini

Kamu sudah punya:

- `Dockerfile` (backend-only, siap cloud)
- `render.yaml` (Blueprint Render + persistent disk)
- `railway.toml` (config Railway)
- dukungan env storage persisten:
  - `ABSENSI_DATA_DIR`
  - `ABSENSI_DATASET_DIR`

## Pilihan platform

### 1) Render (paling mudah lewat UI)

1. Push folder `absensi_app` ke GitHub repo.
2. Login Render.
3. New -> Blueprint -> pilih repo yang berisi `render.yaml`.
4. Deploy.
5. Ambil URL HTTPS `https://<service>.onrender.com`.

Catatan:
- `plan: starter` dipakai karena disk persisten butuh layanan berbayar.
- URL akan tetap (stabil), cocok untuk `baseUrl` APK.

### 2) Railway

1. Push repo ke GitHub.
2. Login Railway, New Project -> Deploy from GitHub.
3. Railway otomatis baca `Dockerfile` dan `railway.toml`.
4. Buat volume dan mount ke `/data`.
5. Tambahkan env var:
   - `ABSENSI_DATA_DIR=/data`
   - `ABSENSI_DATASET_DIR=/data/dataset`
6. Generate domain publik HTTPS.

## Setelah deploy cloud berhasil

Ganti `baseUrl` di App Inventor ke URL HTTPS cloud kamu.

Contoh:

```text
https://absensi-face-api.onrender.com
```

Lalu build ulang APK.

## Jika sementara pakai laptop sendiri

Jalankan:

```powershell
powershell -ExecutionPolicy Bypass -File .\start_public_https.ps1
```

Ini memberi URL HTTPS publik, tapi tetap butuh laptop menyala.
