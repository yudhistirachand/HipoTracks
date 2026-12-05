"""FIS Sugeno orde nol - salinan persis dari sketch Arduino.
Bila fungsi keanggotaan / aturan di .ino diubah, ubah juga berkas ini."""

import numpy as np

NEG, POS = -1000.0, 1000.0

SPO2_SETS = {"Normal": (94, 95, POS, POS), "Ringan": (90, 91, 94, 95),
             "Sedang": (85, 86, 90, 91), "Berat": (NEG, NEG, 85, 86)}
HR_SETS = {"Bradikardia": (NEG, NEG, 60, 80), "Normal": (60, 80, 80, 100),
           "Takikardia": (80, 100, POS, POS)}

ZK = [100.0, 90.0, 80.0, 65.0]          # Normal, Ringan, Sedang, Berat
LABELS = ["NORMAL", "HIPOKSEMIA RINGAN", "HIPOKSEMIA SEDANG", "HIPOKSEMIA BERAT"]
SHORT = ["Normal", "Ringan", "Sedang", "Berat"]
WARNA = ["#2e8b57", "#e0a100", "#e06c1f", "#c0392b"]

# RULE[spo2][hr] -> indeks kategori keluaran
RULE = [[0, 0, 1],
        [1, 1, 2],
        [2, 2, 3],
        [3, 3, 3]]


def trapmf(x, a, b, c, d):
    if x < a or x > d:
        return 0.0
    if b <= x <= c:
        return 1.0
    if x < b:
        return (x - a) / (b - a)
    return (d - x) / (d - c)


def klasifikasi(z):
    z = float(np.float32(z))      # Arduino membandingkan z* dalam presisi float 32-bit
    if z >= 95.0:
        return 0
    if z >= 85.0:
        return 1
    if z >= 72.5:
        return 2
    return 3


def sugeno(spo2, hr):
    mu_s = {k: trapmf(spo2, *p) for k, p in SPO2_SETS.items()}
    mu_h = {k: trapmf(hr, *p) for k, p in HR_SETS.items()}
    aturan, num, den = [], 0.0, 0.0
    for s, (ns, ms) in enumerate(mu_s.items()):
        for h, (nh, mh) in enumerate(mu_h.items()):
            alpha = min(ms, mh)
            out = RULE[s][h]
            z = ZK[out]
            num += alpha * z
            den += alpha
            aturan.append({"no": len(aturan) + 1, "spo2": ns, "hr": nh, "output": SHORT[out],
                           "alpha": alpha, "z": z, "alpha_z": alpha * z})
    z_akhir = num / den if den > 0 else ZK[3]
    return {"mu_spo2": mu_s, "mu_hr": mu_h, "aturan": aturan, "num": num, "den": den,
            "z": z_akhir, "idx": klasifikasi(z_akhir)}
