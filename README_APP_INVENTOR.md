# Integrasi App Inventor - Absensi SMA MUAD

## 1) Instalasi

```bash
pip install -r requirements.txt
```

Jalankan API:

```bash
uvicorn api_server:app --host 0.0.0.0 --port 8000 --reload
```

Jika HP dan server ada di Wi-Fi yang sama, gunakan:
- `http://IP_KOMPUTER:8000`
- contoh: `http://192.168.1.10:8000`

Catatan `baseUrl` App Inventor:
- Isi `baseUrl` cukup `http://IP_KOMPUTER:8000` (tanpa `/home`).
- Endpoint root `/` sudah kompatibel dan akan mengembalikan data home.

## 1A) Cara paling aman agar UI dan scanner sama dengan base app

Gunakan App Inventor hanya sebagai pembuka aplikasi lewat `WebViewer`.
Jangan gunakan lagi blok `Camera1`, `Spinner`, `ListView`, dan banyak `Web` manual
jika targetnya ingin tampilan serta alur scan sama seperti aplikasi Python.

Penting untuk webcam di App Inventor:
- `WebViewer_App.UsesCamera` harus `true`.
- Izin kamera Android untuk aplikasi harus `Allow`.

Backend sekarang menyediakan halaman:

```text
http://IP_KOMPUTER:8000/mobile
```

Halaman `/mobile` sudah berisi:
- UI pilihan tanggal, cohort, kelas, dan siswa.
- Scanner kamera dengan kotak scan dan garis scanning.
- Verifikasi langsung ke endpoint Python `/attendance/verify-file`.
- Refresh status absen setelah wajah berhasil diverifikasi.

Komponen App Inventor yang dibutuhkan dari awal:
- `Screen1`
- `WebViewer_App`

Atur properti Designer:
- `Screen1.AlignHorizontal` = `Center`
- `Screen1.AlignVertical` = `Center`
- `Screen1.Sizing` = `Responsive`
- `WebViewer_App.Width` = `Fill parent`
- `WebViewer_App.Height` = `Fill parent`
- `WebViewer_App.HomeUrl` = `http://IP_KOMPUTER:8000/mobile`

Blok App Inventor:

```text
initialize global baseUrl to "http://IP_KOMPUTER:8000"

when Screen1.Initialize
do
  set WebViewer_App.HomeUrl to join(get global baseUrl, "/mobile")
  call WebViewer_App.GoHome
```

Jika di HP halaman muncul tapi kamera tidak langsung live, itu batasan Android
WebView/App Inventor pada beberapa perangkat. Halaman `/mobile` otomatis menyediakan
fallback ambil foto dari kamera HP, lalu tetap dikirim ke backend Python untuk verifikasi.

## 1B) Mode akses publik HTTPS

### Opsi A (manual, cepat, dari laptop sendiri)

Jalankan script berikut di folder project:

```powershell
cd absensi_app
powershell -ExecutionPolicy Bypass -File .\start_public_https.ps1
```

Output akan menampilkan:

```text
PUBLIC_URL=https://xxxxx.trycloudflare.com
```

Gunakan `PUBLIC_URL` itu sebagai `baseUrl` App Inventor.

Untuk menghentikan:

```powershell
powershell -ExecutionPolicy Bypass -File .\stop_public_https.ps1
```

Catatan: mode ini tetap butuh laptop/server kamu menyala.

### Opsi B (always-on, tanpa nyalakan laptop)

Deploy backend ke platform cloud (contoh Railway/Render/Fly.io) memakai `Procfile`/`Dockerfile`
yang sudah disiapkan.

Set environment variable berikut agar data persisten:

- `ABSENSI_DATA_DIR=/data`
- `ABSENSI_DATASET_DIR=/data/dataset`

Lalu mount persistent volume ke path `/data`.

Setelah deploy berhasil, pakai URL HTTPS dari platform sebagai `baseUrl`.

## 2) Endpoint Utama

### Cek server
- `GET /health`

### Konfigurasi UI kamera scan (untuk App Inventor)
- `GET /camera-ui-config`
- alias kompatibilitas: `GET /webcam-ui-config` dan `GET /camera-config`
- endpoint ini berisi:
  - mode akses kamera (`camera_access_mode`, default `webcam`)
  - `match_threshold` (nilai threshold backend, jangan diubah sembarang)
  - field legacy untuk blok lama: `scan_box_ratio`, `min_scan_seconds`, `timeout_scan_seconds`
  - field detail scan adaptif terbaru: `scan_delay_seconds_base`, `match_stable_seconds_base`, dll
  - teks status yang bisa ditampilkan di UI HP

### Data home (judul, minggu aktif, cohort)
- `GET /home`

### Daftar kelas per cohort
- `GET /classes/{cohort_name}`
- contoh: `/classes/Kelas 2`

### Daftar siswa + status absen per kelas
- `GET /students/{class_name}?date=YYYY-MM-DD`
- contoh: `/students/XI Umar Khayyam?date=2026-04-20`
- alternatif lebih aman untuk App Inventor:
  `GET /students?class_name=XI Umar Khayyam&date=2026-04-20`

### Realtime sync per kelas (untuk polling)
- `GET /attendance/sync/{class_name}?date=YYYY-MM-DD&since=updated_at_lama`
- balikan `has_changes=true/false` untuk hemat refresh UI.
- alternatif query:
  `GET /attendance/sync?class_name=XI Umar Khayyam&date=2026-04-20&since=...`

### Snapshot semua kelas di satu tanggal
- `GET /attendance/full-state?date=YYYY-MM-DD`

### Verifikasi wajah dari base64 + simpan absen
- `POST /attendance/verify-base64`
- body JSON:

```json
{
  "expected_class": "XI Umar Khayyam",
  "expected_student": "Fahmi",
  "image_base64": "....",
  "date": "2026-04-20"
}
```

### Verifikasi wajah dari file langsung (tanpa extension base64) + simpan absen
- `POST /attendance/verify-file?expected_class=<KELAS>&expected_student=<SISWA>&date=YYYY-MM-DD`
- body request: raw file gambar (gunakan `Web.PostFile` di App Inventor)
- contoh URL:
  - `/attendance/verify-file?expected_class=XI%20Umar%20Khayyam&expected_student=Nawwal&date=2026-05-06`
- header minimal:
  - `Content-Type: image/jpeg` (atau `image/png` sesuai file)

### Reset absensi hari ini
- `POST /attendance/reset-today`

## 3) Alur Realtime di App Inventor (disarankan)

1. Saat buka halaman siswa:
   - panggil `/students/{class_name}`.
   - simpan nilai `updated_at`.
2. Pakai `Clock` interval 2-3 detik:
   - panggil `/attendance/sync/{class_name}?since=<updated_at_terakhir>`.
3. Jika `has_changes=true`:
   - update list status siswa di UI.
   - timpa `updated_at` dengan nilai terbaru dari response.

Dengan pola ini, saat satu siswa sukses absen, device lain langsung ikut update.

## 3b) Alur UI Kamera di App Inventor (disarankan)

1. Ambil `GET /camera-ui-config`.
2. Gambar kotak scan di layar kamera sesuai `scan_box_ratio`.
3. Saat user klik scan, tampilkan teks `texts.scanning`.
4. Beri jeda minimal `min_scan_seconds` sebelum kirim foto ke endpoint verifikasi.
5. Jika webcam ditolak WebView, gunakan fallback foto hanya jika `allow_file_fallback=true`.
6. Jika gagal, tampilkan teks dari response backend agar konsisten dengan server.

## 4) Aturan Harian (1x24 jam)

- Sistem hanya mengizinkan absen untuk tanggal hari ini (`can_absen=true`).
- Tanggal lama tetap bisa dilihat, tapi tombol absen harus disable.
- Saat hari berganti, data absensi harian baru otomatis kosong untuk hari baru.

## 5) Folder Foto Siswa

Taruh foto di folder:
- `dataset/<Nama Kelas>/<Nama Siswa>/`

Wajib persis untuk XI Umar Khayyam:
- Fahmi
- Nawwal
- Raffi
- Azka
- Attila
- Atan

Contoh:
- `dataset/XI Umar Khayyam/Fahmi/1.jpg`
- `dataset/XI Umar Khayyam/Fahmi/2.jpg`
