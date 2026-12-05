"""Akses Firebase Realtime Database lewat REST (struktur node mengikuti sketch ESP32)."""
import math
import time

import requests


class Firebase:
    def __init__(self, url, auth=""):
        self.url = url.rstrip("/")
        self.auth = auth
        self.s = requests.Session()

    def _req(self, method, path, **kw):
        params = {"auth": self.auth} if self.auth else None
        try:
            r = self.s.request(method, f"{self.url}/{path}.json", params=params, timeout=8, **kw)
        except requests.RequestException as e:
            # pesan asli memuat URL beserta secret, jadi tidak diteruskan
            raise RuntimeError(f"Tidak dapat menghubungi Firebase ({type(e).__name__})") from None
        if not r.ok:
            raise RuntimeError(f"Firebase menolak permintaan (HTTP {r.status_code})")
        return r.json()

    def get(self, path):
        return self._req("GET", path)

    def send_command(self, action):
        # id harus muat di 'long' 32-bit ESP32 -> pakai detik, bukan milidetik
        self._req("PUT", "command", json={"action": action, "id": int(time.time())})


class Demo:
    """Data SIMULASI untuk mencoba tampilan sebelum Firebase disambungkan."""

    def get(self, path):
        now = int(time.time() * 1000)
        points = {f"p{t:03d}": {"t": t, "spo2": -1 if t < 4 else round(96 + math.sin(t / 3), 1),
                                "bpm": -1 if t < 6 else round(78 + 4 * math.sin(t / 4), 1)}
                  for t in range(1, 30)}
        contoh = [(97.2, 78.0), (93.1, 84.0), (88.4, 104.0), (96.5, 72.0)]
        from fis_sugeno import sugeno
        history = {}
        for i, (s, b) in enumerate(contoh):
            h = sugeno(s, b)
            history[f"demo{i}"] = {"spo2": s, "bpm": b, "z": round(h["z"], 2), "idx": h["idx"],
                                   "n": 20, "ts": now - (len(contoh) - i) * 600_000}
        return {"device": {"state": "DONE", "rssi": -55, "ip": "-", "last_seen": now},
                "live": {"spo2": 96.5, "bpm": 72.0, "elapsed": 30, "state": "DONE"},
                "live_points": points, "history": history}.get(path)

    def send_command(self, action):
        pass
