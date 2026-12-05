# Sistem Skrining Dini Hipoksemia (MAX30102 + FIS Sugeno)

Alur data: **ESP32 → Firebase Realtime Database → website Streamlit**.
Tombol Mulai/Berhenti berjalan sebaliknya lewat node `/command`.

> Alat skrining untuk proyek kuliah, bukan alat diagnosis medis.

## 1. Siapkan Firebase
1. Buka console.firebase.google.com, buat proyek, lalu buat **Realtime Database**.
2. Di tab **Rules**, tutup akses publik lalu Publish:
   ```json
   { "rules": { ".read": false, ".write": false } }
   ```
3. Salin URL database (tanpa `/` di akhir).
4. Ambil **Database secret**: Project settings → Service accounts → Database secrets.

## 2. Isi sketch Arduino
Isi `WIFI_SSID`, `WIFI_PASS`, `FB_URL`, `FB_AUTH`, lalu upload. ESP32 hanya mendukung WiFi 2,4 GHz.

## 3. Unggah ke GitHub
Buat repository baru, lalu **Add file → Upload files** dan unggah isi folder ini.
**Jangan** unggah `secrets.toml`, atau sketch yang sudah berisi password WiFi dan secret.

## 4. Hosting di Streamlit Community Cloud
1. Buka share.streamlit.io, masuk dengan GitHub, buat app baru.
2. Pilih repository Anda, main file: `app.py`.
3. Di **Advanced settings → Secrets**, tempel (isi dengan milik Anda):
   ```toml
   FB_URL = "https://....firebasedatabase.app"
   FB_AUTH = "database-secret"
   CONTROL_PIN = "pin-pilihan-anda"
   ```
4. Deploy.

Tanpa `FB_URL`, website berjalan dalam **mode demo** (data simulasi).

## Jalankan di laptop (opsional)
```
pip install -r requirements.txt
streamlit run app.py
```
Salin `.streamlit/secrets.toml.example` menjadi `.streamlit/secrets.toml` lalu isi.

## Catatan
- Siapa pun yang punya tautan website dapat melihat data. Jangan simpan identitas orang yang diukur.
- Aturan dan fungsi keanggotaan ada di `fis_sugeno.py`; harus sama dengan sketch.
