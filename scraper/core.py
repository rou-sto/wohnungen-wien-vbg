"""Gemeinsame Teile: höfliches Abrufen (robots.txt, Tempo) und Verschlüsselung."""
from __future__ import annotations

import base64
import gzip
import json
import os
import re
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests

UA = "wohnungen-privat/1.0 (private Wohnungssuche, wenige Abrufe pro Tag)"
DELAY = float(os.environ.get("SCRAPE_DELAY", "1.5"))
BLOCK_CODES = {202, 401, 403, 407, 429, 451, 503}
CAPTCHA = re.compile(r"captcha|cf-challenge|datadome|are you a human", re.I)

log_lines: list[str] = []


def log(msg: str) -> None:
    print(msg, flush=True)
    log_lines.append(msg)


class Blocked(Exception):
    """Die Seite will keine automatischen Abrufe. Nicht umgehen, Quelle überspringen."""


def blocked_reason(r) -> str | None:
    """Woran man eine Sperre erkennt, auch wenn sie als normale Antwort getarnt ist (z. B. HTTP 202)."""
    if r.status_code in BLOCK_CODES:
        return f"HTTP {r.status_code}"
    for h in ("x-amzn-waf-action", "cf-mitigated"):
        if r.headers.get(h):
            return f"Bot-Prüfung ({h})"
    if len(r.text) < 20_000 and CAPTCHA.search(r.text):
        return "Captcha-Seite"
    return None


class Fetcher:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "de-AT,de;q=0.9"})
        self.robots: dict[str, RobotFileParser] = {}
        self.last: dict[str, float] = {}

    def _wait(self, host: str) -> None:
        pause = DELAY - (time.monotonic() - self.last.get(host, -1e9))
        if pause > 0:
            time.sleep(pause)
        self.last[host] = time.monotonic()

    def allowed(self, url: str) -> bool:
        u = urlsplit(url)
        if u.netloc not in self.robots:
            rp = RobotFileParser()
            self._wait(u.netloc)
            r = self.s.get(f"{u.scheme}://{u.netloc}/robots.txt", timeout=30)
            why = blocked_reason(r) or (f"HTTP {r.status_code}" if r.status_code >= 500 else None)
            if why:
                raise Blocked(f"robots.txt: {why}")
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            self.robots[u.netloc] = rp
        return self.robots[u.netloc].can_fetch(UA, url)

    def get(self, url: str) -> requests.Response:
        if not self.allowed(url):
            raise Blocked("laut robots.txt nicht erlaubt")
        host = urlsplit(url).netloc
        self._wait(host)
        r = self.s.get(url, timeout=30)
        why = blocked_reason(r)
        if why:
            raise Blocked(why)
        r.raise_for_status()
        return r


ITER = 600_000


def _key(password: str, salt: bytes, iterations: int) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt,
                      iterations=iterations).derive(password.encode())


def encrypt(obj, password: str) -> dict:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(_key(password, salt, ITER)).encrypt(iv, gzip.compress(json.dumps(obj, ensure_ascii=False).encode()), None)
    b = lambda x: base64.b64encode(x).decode()
    return {"v": 2, "gz": True, "iter": ITER, "salt": b(salt), "iv": b(iv), "ct": b(ct)}


def decrypt(blob: dict, password: str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    d = base64.b64decode
    pt = AESGCM(_key(password, d(blob["salt"]), blob["iter"])).decrypt(d(blob["iv"]), d(blob["ct"]), None)
    return json.loads(gzip.decompress(pt) if blob.get("gz") else pt)
