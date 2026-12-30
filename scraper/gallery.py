"""Fotogalerie je Portal aus der Detailseite und Original-Link bei immobilo. Am 30.12.2026 an echten Seiten getestet.

Gespeichert werden nur Adressen, höchstens 15 je Wohnung. immobilo zeigt auch auf der Detailseite nur ein Foto und
fehlt deshalb hier. Adressen von ohne-makler laufen 12 Stunden nach dem Abruf ab.
"""
import json
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

MAX_BILDER = 15
KEIN_FOTO = re.compile(r"placeholder|platzhalter|no[-_]?image|touch-icon|favicon|[-_/]logo[-_.]|vendor|agency", re.I)


def _sauber(adressen, filtern=True):
    out = []
    for u in adressen:
        u = (u or "").strip()
        if u.startswith("http://"):
            u = "https://" + u[7:]
        if u.startswith("https://") and u not in out and not (filtern and KEIN_FOTO.search(u)):
            out.append(u)
    return out[:MAX_BILDER]


def _dibeo_adressen(bilder, groesse="medium"):
    """small = 462, medium = 915 Pixel breit."""
    return _sauber([f"{b['domain']}/{b['path']}/{groesse}-webp/{b.get('title') or 'bild'}.webp"
                    for b in bilder or [] if b.get("domain") and b.get("path")], filtern=False)


def galerie_dibeo(html):
    st = json.loads(BeautifulSoup(html, "lxml").find(id="ng-state").string)
    for v in st.values():
        if isinstance(v, dict) and re.fullmatch(r"/api/realEstate/\d+", str(v.get("u"))):
            bilder = ((v.get("b") or {}).get("realEstate") or {}).get("images") or []
            return _dibeo_adressen(sorted(bilder, key=lambda b: b.get("sequence") or 0))
    return []


def galerie_wohnnet(html):
    """Bilderliste aus den strukturierten Daten (JSON-LD), 800x600 Pixel."""
    beste = []

    def suche(o):
        nonlocal beste
        if isinstance(o, dict):
            b = o.get("image")
            if isinstance(b, list) and len(b) > len(beste):
                beste = [x if isinstance(x, str) else x.get("url") or x.get("contentUrl") for x in b]
            for v in o.values():
                suche(v)
        elif isinstance(o, list):
            for v in o:
                suche(v)

    s = BeautifulSoup(html, "lxml")
    for x in s.find_all("script", type="application/ld+json"):
        try:
            suche(json.loads(x.string or ""))
        except ValueError:
            pass
    return _sauber(beste)


def galerie_ohnemakler(html):
    return _sauber(a.get("href") for a in BeautifulSoup(html, "lxml").select("a.glightbox[href*='media.ohne-makler.net']"))


def galerie_genossenschaften(html):
    return _sauber(a.get("href") for a in BeautifulSoup(html, "lxml").select(".carousel-item a[href]"))


GALERIE = {"dibeo": galerie_dibeo, "wohnnet": galerie_wohnnet, "ohne-makler": galerie_ohnemakler,
           "genossenschaften": galerie_genossenschaften}


def original_immobilo(c):
    """Adresse beim Ursprungsportal (steht direkt im href, keine Weiterleitung über immobilo)."""
    a = c.select_one("a[itemprop=clickout]")
    u = (a.get("href") or "").strip() if a else ""
    return u if u.startswith("https://") and not urlsplit(u).netloc.endswith("immobilo.at") else None
