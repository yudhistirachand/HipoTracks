"""
Dashboard Sistem Skrining Dini Hipoksemia (MAX30102 + FIS Sugeno) - Streamlit.

Jalankan lokal :  streamlit run app.py
Online         :  deploy repo di Streamlit Community Cloud (lihat README.md)
"""
import hmac
import time
from datetime import datetime, timedelta, timezone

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


# ---------------------------------------------------------------- navigasi

PAGES = {"Dashboard": page_dashboard, "Monitoring": page_monitoring,
         "Analisis Fuzzy Sugeno": page_analisis, "Riwayat Pengukuran": page_riwayat}

with st.sidebar:
    st.markdown("## SKRINING HIPOKSEMIA")
    st.caption("MAX30102 · ESP32 · FIS SUGENO")
    page = st.radio("Menu utama", list(PAGES), label_visibility="collapsed")
    st.divider()
    st.caption("Alat skrining, **bukan** diagnosis medis.")
    st.caption("**KELOMPOK 4**  \nNeng Widia Hamdani (2402313)  \nRainta Allaia (2405322)  \n"
               "Syam Syam Sanjaya (2404453)  \nYudhistira Aulia Chandra (2405265)  \n**FISIKA A | 2024**")

st.title("Sistem Skrining Dini Hipoksemia")
st.caption("Berbasis sensor MAX30102 dan Fuzzy Inference System Sugeno orde nol")
if DEMO:
    st.warning("MODE DEMO: semua angka adalah data SIMULASI. Isi FB_URL di Secrets untuk memakai data alat.")

PAGES[page]()
