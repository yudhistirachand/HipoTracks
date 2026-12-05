"""
Dashboard Sistem Skrining Dini Hipoksemia (MAX30102 + FIS Sugeno) - Streamlit.

Jalankan lokal :  streamlit run app.py
Online         :  deploy repo di Streamlit Community Cloud (lihat README.md)
"""
import hmac
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from matplotlib.figure import Figure

import fis_sugeno as fis
from firebase_io import Demo, Firebase

WIB = timezone(timedelta(hours=7))
OFFLINE_DETIK = 15          # alat mengirim status tiap 5 detik
STATUS = {"WAITING": "Menunggu jari", "MEASURING": "Sedang mengukur", "DONE": "Selesai",
          "FAILED": "Gagal (data kurang stabil)", "STOPPED": "Dihentikan"}

st.set_page_config(page_title="Skrining Hipoksemia", page_icon="🫁", layout="wide")


# ---------------------------------------------------------------- data

def secret(key, default=""):
    try:
        return st.secrets.get(key, default)
    except Exception:           # berkas secrets belum ada
        return default


@st.cache_resource
def sumber(url, auth):
    return Firebase(url, auth) if url else Demo()


db = sumber(secret("FB_URL"), secret("FB_AUTH"))
DEMO = isinstance(db, Demo)


def baca(path):
    try:
        return db.get(path) or {}
    except Exception as e:
        st.error(str(e))
        return {}


def waktu(ts):
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts / 1000, WIB).strftime("%d-%m-%Y %H:%M:%S")


def riwayat():
    """Riwayat pengukuran, terbaru di atas."""
    data = baca("history")
    rows = [v for v in data.values() if isinstance(v, dict) and {"spo2", "bpm", "z", "idx"} <= v.keys()]
    return sorted(rows, key=lambda r: r.get("ts", 0), reverse=True)


def status_alat():
    dev = baca("device")
    online = bool(dev) and time.time() - dev.get("last_seen", 0) / 1000 < OFFLINE_DETIK
    return dev, online


def nilai(x, satuan, digit=1):
    return f"{x:.{digit}f} {satuan}" if isinstance(x, (int, float)) and x >= 0 else "-"


def kotak_hasil(idx, z):
    st.markdown(
        f"<div style='background:{fis.WARNA[idx]};color:white;padding:18px;border-radius:10px;"
        f"text-align:center;font-size:1.5rem;font-weight:700'>{fis.LABELS[idx]}"
        f"<div style='font-size:0.95rem;font-weight:400'>z* = {z:.2f}</div></div>",
        unsafe_allow_html=True)


# ---------------------------------------------------------------- 1. dashboard

@st.fragment(run_every=3)
def page_dashboard():
    st.subheader("Dashboard")
    dev, online = status_alat()
    hist = riwayat()
    last = hist[0] if hist else None

    c = st.columns(3)
    c[0].metric("SpO₂", nilai(last and last["spo2"], "%"), border=True)
    c[1].metric("BPM", nilai(last and last["bpm"], "denyut/menit"), border=True)
    status = STATUS.get(dev.get("state"), "-") if online else "ESP32 offline"
    c[2].metric("Status pengukuran", status, border=True)

    st.markdown("**Hasil klasifikasi Fuzzy Sugeno (pengukuran terakhir)**")
    if last:
        kotak_hasil(int(last["idx"]), last["z"])
        st.caption(f"Waktu pengukuran terakhir: {waktu(last.get('ts'))} WIB")
    else:
        st.info("Belum ada hasil pengukuran.")


# ---------------------------------------------------------------- 2. monitoring

def grafik(df, kolom, judul, satuan, warna, rentang):
    fig = Figure(figsize=(5.5, 3.2))
    ax = fig.add_subplot(111)
    ax.plot(df["t"], df[kolom], "o-", color=warna, lw=2, ms=3)
    ax.set(title=judul, xlabel="Waktu (detik)", ylabel=satuan, xlim=(0, 30))
    y = df[kolom].dropna()
    lo, hi = rentang
    if len(y):
        lo, hi = min(lo, y.min() - 2), max(hi, y.max() + 2)
    ax.set_ylim(lo, hi)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    return fig


def kirim(perintah):
    try:
        db.send_command(perintah)
        st.toast("Mode demo: perintah tidak dikirim ke alat." if DEMO
                 else "Perintah terkirim. Alat merespons dalam beberapa detik.")
    except Exception as e:
        st.error(str(e))


@st.fragment(run_every=2)
def panel_monitoring():
    dev, online = status_alat()
    live = baca("live")
    if online:
        st.success(f"ESP32 terhubung • {STATUS.get(dev.get('state'), '-')} • "
                   f"RSSI {dev.get('rssi', '-')} dBm • IP {dev.get('ip', '-')}")
    else:
        st.error(f"ESP32 tidak terhubung • terakhir terlihat: {waktu(dev.get('last_seen'))}")

    c = st.columns(3)
    c[0].metric("SpO₂ real-time", nilai(live.get("spo2"), "%"), border=True)
    c[1].metric("BPM real-time", nilai(live.get("bpm"), "bpm"), border=True)
    c[2].metric("Durasi", f"{live.get('elapsed', 0)} / 30 detik", border=True)

    pts = baca("live_points")
    if not pts:
        st.info("Belum ada data grafik. Tempelkan jari pada sensor atau tekan Mulai.")
        return
    df = pd.DataFrame(list(pts.values())).sort_values("t")
    df[["spo2", "bpm"]] = df[["spo2", "bpm"]].astype(float).replace(-1, np.nan)
    kiri, kanan = st.columns(2)
    kiri.pyplot(grafik(df, "spo2", "SpO₂ terhadap waktu", "SpO₂ (%)", "#2563eb", (85, 101)))
    kanan.pyplot(grafik(df, "bpm", "BPM terhadap waktu", "BPM", "#dc2626", (50, 120)))


def page_monitoring():
    st.subheader("Monitoring")
    pin = str(secret("CONTROL_PIN"))
    boleh = True
    if pin:
        masuk = st.text_input("PIN operator (untuk tombol kontrol)", type="password")
        boleh = hmac.compare_digest(masuk.encode(), pin.encode())
    elif not DEMO:
        boleh = False
        st.warning("Tombol dikunci. Isi CONTROL_PIN di Secrets agar hanya operator yang bisa mengendalikan alat.")
    a, b = st.columns(2)
    if a.button("▶ Mulai pengukuran", type="primary", disabled=not boleh, use_container_width=True):
        kirim("start")
    if b.button("■ Berhenti", disabled=not boleh, use_container_width=True):
        kirim("stop")
    panel_monitoring()


# ---------------------------------------------------------------- 3. analisis

def grafik_mf(sets, x, rentang, judul):
    fig = Figure(figsize=(5.5, 3.2))
    ax = fig.add_subplot(111)
    xx = np.linspace(*rentang, 600)
    for (nama, p), c in zip(sets.items(), ["#2e8b57", "#e0a100", "#e06c1f", "#c0392b"]):
        ax.plot(xx, [fis.trapmf(v, *p) for v in xx], label=nama, color=c, lw=2)
    ax.axvline(x, color="#555", ls="--", label=f"input = {x:.1f}")
    ax.set(title=judul, ylabel="μ", xlim=rentang, ylim=(-0.05, 1.1))
    ax.legend(fontsize=7)
    fig.tight_layout()
    return fig


def page_analisis():
    st.subheader("Analisis Fuzzy Sugeno")
    hist = riwayat()
    mode = st.radio("Sumber input", ["Data pengukuran", "Input manual"], horizontal=True)
    alat = None
    if mode == "Data pengukuran":
        if not hist:
            st.info("Belum ada data pengukuran. Gunakan input manual.")
            return
        i = st.selectbox("Pilih pengukuran", range(len(hist)),
                         format_func=lambda i: f"{waktu(hist[i].get('ts'))} • SpO₂ {hist[i]['spo2']:.1f}% "
                                               f"• {hist[i]['bpm']:.1f} bpm")
        alat = hist[i]
        spo2, bpm = float(alat["spo2"]), float(alat["bpm"])
    else:
        a, b = st.columns(2)
        spo2 = a.slider("SpO₂ (%)", 70.0, 100.0, 93.0, 0.1)
        bpm = b.slider("BPM", 30.0, 200.0, 85.0, 0.5)

    h = fis.sugeno(spo2, bpm)

    st.markdown("#### 1. Nilai input")
    a, b = st.columns(2)
    a.metric("SpO₂", f"{spo2:.2f} %", border=True)
    b.metric("BPM", f"{bpm:.1f}", border=True)

    st.markdown("#### 2. Derajat keanggotaan (fuzzifikasi)")
    a, b = st.columns(2)
    a.pyplot(grafik_mf(fis.SPO2_SETS, spo2, (75.0, 100.0), "Keanggotaan SpO₂"))
    a.dataframe(pd.DataFrame({"Himpunan SpO₂": h["mu_spo2"].keys(), "μ": h["mu_spo2"].values()}),
                hide_index=True, use_container_width=True)
    b.pyplot(grafik_mf(fis.HR_SETS, bpm, (30.0, 150.0), "Keanggotaan BPM"))
    b.dataframe(pd.DataFrame({"Himpunan BPM": h["mu_hr"].keys(), "μ": h["mu_hr"].values()}),
                hide_index=True, use_container_width=True)

    st.markdown("#### 3. Rule base, α-predikat (MIN), dan konsekuen")
    semua = pd.DataFrame([{
        "Aturan": f"R{r['no']}",
        "IF SpO₂": r["spo2"], "AND BPM": r["hr"], "THEN": r["output"],
        "α": round(r["alpha"], 4), "z": r["z"], "α × z": round(r["alpha_z"], 3),
        "Aktif": "✔" if r["alpha"] > 0 else ""} for r in h["aturan"]])
    aktif = semua[semua["Aktif"] == "✔"]
    st.markdown(f"**Aturan aktif: {len(aktif)} dari {len(semua)}**")
    st.dataframe(aktif.drop(columns="Aktif"), hide_index=True, use_container_width=True)
    with st.expander("Lihat seluruh rule base"):
        st.dataframe(semua, hide_index=True, use_container_width=True)

    st.markdown("#### 4. Perhitungan output Sugeno (rata-rata terbobot)")
    on = [r for r in h["aturan"] if r["alpha"] > 0]
    atas = " + ".join(f"({r['alpha']:.3f} \\times {r['z']:.0f})" for r in on)
    bawah = " + ".join(f"{r['alpha']:.3f}" for r in on)
    st.latex(r"z^* = \frac{\sum \alpha_i z_i}{\sum \alpha_i}")
    st.latex(rf"z^* = \frac{{{atas}}}{{{bawah}}} = \frac{{{h['num']:.3f}}}{{{h['den']:.3f}}} = {h['z']:.2f}")

    st.markdown("#### 5. Hasil klasifikasi")
    kotak_hasil(h["idx"], h["z"])
    st.caption("Ambang: z* ≥ 95 Normal • 85 ≤ z* < 95 Ringan • 72,5 ≤ z* < 85 Sedang • z* < 72,5 Berat")
    if alat:
        st.caption(f"Hasil yang tercatat dari alat: {fis.LABELS[int(alat['idx'])]} (z* = {alat['z']:.2f}). "
                   "Selisih kecil dapat terjadi karena SpO₂ dan BPM dibulatkan saat dikirim.")


# ---------------------------------------------------------------- 4. riwayat

def page_riwayat():
    st.subheader("Riwayat Pengukuran")
    st.button("↻ Muat ulang")
    hist = riwayat()
    if not hist:
        st.info("Belum ada riwayat pengukuran.")
        return
    df = pd.DataFrame([{
        "Tanggal": waktu(r.get("ts"))[:10], "Waktu (WIB)": waktu(r.get("ts"))[11:],
        "SpO2 (%)": r["spo2"], "BPM": r["bpm"], "Output Sugeno (z*)": r["z"],
        "Klasifikasi": fis.LABELS[int(r["idx"])]} for r in hist])
    st.caption(f"{len(df)} pengukuran, terbaru di atas.")
    st.dataframe(df, hide_index=True, use_container_width=True)
    nama = "riwayat_SIMULASI.csv" if DEMO else f"riwayat_hipoksemia_{datetime.now(WIB):%Y%m%d_%H%M}.csv"
    st.download_button("⬇ Unduh CSV", df.to_csv(index=False).encode("utf-8-sig"), nama, "text/csv")


# ---------------------------------------------------------------- 5. informasi sistem & 6. tentang kami

FOTO = Path(__file__).parent / "assets" / "foto"

ANGGOTA = [("Neng Widia Hamdani", "2402313", "Instrumentasi"),
           ("Rainta Allaia", "2405322", "Instrumentasi"),
           ("Syam Syam Sanjaya", "2404453", "Instrumentasi"),
           ("Yudhistira Aulia Chandra", "2405265", "Material")]
DOSEN = ["Dr. Ahmad Aminudin, M.Si.", "Lathifa Nur Ramdhania, M.Sc."]
MATKUL = [("Sistem Instrumentasi", "Karakteristik sensor", "Penggunaan sensor MAX30102"),
          ("Instrumentasi Cerdas", "Logika fuzzy", "FIS Sugeno orde nol"),
          ("Fisika Medis", "Analisis sinyal PPG", "Skrining hipoksemia")]


def tabel(kolom, baris):
    st.dataframe(pd.DataFrame(baris, columns=kolom), hide_index=True, use_container_width=True)


def himpunan(sets):
    def teks(x):
        return "-∞" if x == fis.NEG else "∞" if x == fis.POS else f"{x:g}"
    return [(n, ", ".join(map(teks, p))) for n, p in sets.items()]


def page_informasi():
    st.subheader("Informasi Sistem")
    t1, t2, t3, t4, t5 = st.tabs(["Deskripsi", "Komponen & Sensor", "PPG & Fuzzy Sugeno",
                                  "Variabel", "Referensi"])
    with t1:
        st.markdown("""
**Hipoksemia** adalah kondisi rendahnya kadar oksigen dalam darah arteri. Sistem ini melakukan **skrining dini**
dengan mengukur saturasi oksigen (SpO₂) dan detak jantung dari ujung jari, lalu mengklasifikasikannya
menggunakan logika fuzzy Sugeno menjadi **Normal, Hipoksemia Ringan, Sedang, atau Berat**.

**Alur kerja:** jari pada MAX30102 → ESP32 mengolah sinyal PPG → FIS Sugeno → hasil di OLED →
data dikirim lewat WiFi ke Firebase → ditampilkan di website.

Satu pengukuran berlangsung **30 detik**; 10 detik pertama dipakai untuk stabilisasi sinyal.
""")
        st.warning("Alat ini untuk skrining dalam proyek kuliah, bukan alat diagnosis medis.")
        st.markdown("**Keterkaitan dengan mata kuliah**")
        tabel(["Mata kuliah", "Syarat proyek", "Penerapan"], MATKUL)
    with t2:
        st.markdown("**Komponen dan perangkat**")
        tabel(["Perangkat", "Fungsi"], [
            ("ESP32", "Pengolah sinyal, menjalankan FIS, koneksi WiFi"),
            ("MAX30102", "Sensor PPG (LED merah, LED inframerah, fotodetektor)"),
            ("OLED SSD1306 0,96\" 128×64", "Menampilkan hasil klasifikasi"),
            ("Firebase Realtime Database", "Penyimpanan data dan perintah"),
            ("Streamlit", "Website pemantauan")])
        st.caption("Wiring I2C bersama: VIN → 3V3, GND → GND, SDA → GPIO21, SCL → GPIO22.")
        st.markdown("**Karakteristik sensor MAX30102** (datasheet)")
        tabel(["Parameter", "Nilai"], [
            ("Panjang gelombang puncak LED", "Merah ±660 nm, inframerah ±880 nm"),
            ("Resolusi ADC", "sampai 18 bit"), ("Laju sampel", "50 – 3200 sampel/detik"),
            ("Lebar pulsa LED", "69 – 411 µs"), ("Arus LED", "dapat diprogram, 0 – ±50 mA"),
            ("Catu daya IC", "1,8 V (inti) dan 3,3 V (LED)"), ("Antarmuka", "I2C, FIFO 32 sampel")])
        st.markdown("**Konfigurasi yang dipakai pada alat**")
        tabel(["Pengaturan", "Nilai"], [
            ("Mode", "Merah + inframerah"), ("Laju sampel", "400 sps, rata-rata 4 → 100 sampel/detik"),
            ("Lebar pulsa / rentang ADC", "411 µs / 4096 nA"), ("Ambang deteksi jari", "IR ≥ 50.000"),
            ("Jendela hitung SpO₂", "4 detik, diperbarui tiap 1 detik")])
    with t3:
        st.markdown("""
**Photoplethysmography (PPG)** mengukur perubahan volume darah secara optik. Sinyalnya terdiri atas komponen
**AC** (berdenyut mengikuti jantung) dan **DC** (jaringan, darah vena, dan volume darah tetap).
Hemoglobin beroksigen dan tidak beroksigen menyerap cahaya merah dan inframerah secara berbeda,
sehingga SpO₂ dapat diperkirakan dari rasio berikut:
""")
        st.latex(r"R = \frac{AC_{merah}/DC_{merah}}{AC_{IR}/DC_{IR}}")
        st.latex(r"SpO_2 = -45{,}060\,R^2 + 30{,}354\,R + 94{,}845")
        st.caption("Koefisien awal dari rancangan referensi Maxim; perlu dibandingkan dengan pulse oximeter komersial.")
        st.markdown("Detak jantung dihitung dari selang antardetak (RR): **BPM = 60000 / RR rata-rata (ms)**.")
        st.markdown("""
**Metode Fuzzy Sugeno orde nol**
1. **Fuzzifikasi:** SpO₂ dan BPM diubah menjadi derajat keanggotaan (fungsi trapesium/segitiga).
2. **Inferensi:** 12 aturan IF–THEN, α-predikat memakai operator MIN.
3. **Konsekuen:** konstanta z (Normal 100, Ringan 90, Sedang 80, Berat 65).
4. **Defuzzifikasi:** rata-rata terbobot.
""")
        st.latex(r"z^* = \frac{\sum \alpha_i z_i}{\sum \alpha_i}")
    with t4:
        st.markdown("**Input 1: SpO₂ (%)** – parameter trapesium (a, b, c, d)")
        tabel(["Himpunan", "Parameter"], himpunan(fis.SPO2_SETS))
        st.markdown("**Input 2: Detak jantung (BPM)**")
        tabel(["Himpunan", "Parameter"], himpunan(fis.HR_SETS))
        st.markdown("**Output: tingkat kondisi (z\\*)**")
        tabel(["Klasifikasi", "Konstanta z", "Rentang z*"],
              list(zip(fis.SHORT, fis.ZK, ["≥ 95", "85 – < 95", "72,5 – < 85", "< 72,5"])))
        st.markdown("**Rule base**")
        tabel(["SpO₂ \\ BPM", *fis.HR_SETS],
              [[s, *[fis.SHORT[i] for i in fis.RULE[n]]] for n, s in enumerate(fis.SPO2_SETS)])
    with t5:
        st.markdown("""
1. Dini, M. Z., Rakhmatsyah, A., & Wardana, A. A. (2022). Detection of oxygen levels (SpO2) and heart rate using a pulse oximeter for classification of hypoxemia based on fuzzy logic. *JITEKI*, 8(1), 17–26. [DOI](https://doi.org/10.26555/jiteki.v8i1.22139)
2. Darmawan, M. N., Syam, R., & Djatmiko, W. (2026). Pengembangan sistem monitoring detak jantung dan saturasi oksigen dalam darah berbasis Internet of Things menggunakan metode fuzzy. *Autocracy*, 9(1), 23–32. [DOI](https://doi.org/10.21009/autocracy.091.03)
3. Jubran, A. (2015). Pulse oximetry. *Critical Care*, 19, 272. [DOI](https://doi.org/10.1186/s13054-015-0984-8)
4. Allen, J. (2007). Photoplethysmography and its application in clinical physiological measurement. *Physiological Measurement*, 28(3), R1–R39. [DOI](https://doi.org/10.1088/0967-3334/28/3/R01)
5. Takagi, T., & Sugeno, M. (1985). Fuzzy identification of systems and its applications to modeling and control. *IEEE Transactions on Systems, Man, and Cybernetics*, SMC-15(1), 116–132.
6. Zadeh, L. A. (1965). Fuzzy sets. *Information and Control*, 8(3), 338–353.
7. Analog Devices. *MAX30102 datasheet*. [PDF](https://wcm-cce.cldnet.analog.com/media/en/technical-documentation/data-sheets/MAX30102.pdf)
""")


def page_tentang():
    st.subheader("Tentang Kami")
    st.markdown("**Kelompok 4 | Fisika 5A**  \nUniversitas Pendidikan Indonesia")

    st.markdown("#### Pembuat")
    for kolom, (nama, nim, bidang) in zip(st.columns(4), ANGGOTA):
        with kolom.container(border=True):
            ada = [FOTO / f"{nim}.{e}" for e in ("jpg", "jpeg", "png") if (FOTO / f"{nim}.{e}").exists()]
            if ada:
                st.image(str(ada[0]), use_container_width=True)
            else:       # template bila foto belum diunggah
                st.markdown("<div style='height:180px;border:2px dashed #999;border-radius:8px;display:flex;"
                            "align-items:center;justify-content:center;color:#999'>Foto</div>",
                            unsafe_allow_html=True)
            st.markdown(f"**{nama}**  \n{nim}  \n{bidang}")

    st.markdown("#### Dosen Pengampu")
    st.markdown("\n".join(f"- {d}" for d in DOSEN))
    st.markdown("#### Mata Kuliah")
    tabel(["Mata kuliah", "Syarat proyek", "Penerapan"], MATKUL)


# ---------------------------------------------------------------- navigasi

PAGES = {"Dashboard": page_dashboard, "Monitoring": page_monitoring,
         "Analisis Fuzzy Sugeno": page_analisis, "Riwayat Pengukuran": page_riwayat,
         "Informasi Sistem": page_informasi, "Tentang Kami": page_tentang}

with st.sidebar:
    st.markdown("## SKRINING HIPOKSEMIA")
    st.caption("MAX30102 · ESP32 · FIS SUGENO")
    page = st.radio("Menu utama", list(PAGES), label_visibility="collapsed")
    st.divider()
    st.caption("Alat skrining, **bukan** diagnosis medis.")
    st.divider()
    st.caption("**KELOMPOK 4 | FISIKA 5A**  \n" + "  \n".join(f"{n} ({i})" for n, i, _ in ANGGOTA)
               + "  \n**Universitas Pendidikan Indonesia**")

st.title("Sistem Skrining Dini Hipoksemia")
st.caption("Berbasis sensor MAX30102 dan Fuzzy Inference System Sugeno orde nol")
if DEMO:
    st.warning("MODE DEMO: semua angka adalah data SIMULASI. Isi FB_URL di Secrets untuk memakai data alat.")

PAGES[page]()
