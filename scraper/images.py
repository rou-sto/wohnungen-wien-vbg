"""Adresse des Vorschaubilds je Portal (https) oder None. Gespeichert wird nur die Adresse, nie das Bild:
der Browser lädt es direkt beim Portal. Am 30.12.2026 an echten Listenseiten getestet.
Adressen von ohne-makler laufen etwa 12 Stunden nach dem Abruf ab.
"""
import re
from urllib.parse import urljoin

PLATZHALTER = re.compile(r"placeholder|platzhalter|no[-_]?(?:image|photo|pic)|kein[-_]?bild|dummy|default|spacer|blank|logo|touch-icon", re.I)


def _https(u, basis=None, filtern=True):
    """Prüft und vervollständigt eine Adresse. data:-Bilder, Platzhalter und Logos ergeben None."""
    u = (u or "").strip()
    if not u or u.startswith("data:"):
        return None
    u = urljoin(basis or "", u)
    if u.startswith("http://"):
        u = "https://" + u[7:]
    return None if not u.startswith("https://") or (filtern and PLATZHALTER.search(u)) else u


def bild_immobilo(c):
    img = c.select_one(".col-image img, .item__img-wrap img")
    return _https(img and (img.get("data-src") or img.get("src")), "https://www.immobilo.at")


def bild_dibeo(c, groesse="small"):
    b = next((x for x in c.get("images") or [] if x.get("domain") and x.get("path")), None)
    return _https(f"{b['domain']}/{b['path']}/{groesse}-webp/{b.get('title') or 'bild'}.webp", filtern=False) if b else None


def bild_wohnnet(r):
    img = r.select_one(".realty-image img:not(.agency-logo)")
    return _https(img and (img.get("data-src") or img.get("src")), "https://www.wohnnet.at")


def bild_ohnemakler(a):
    img = a.select_one("img.object-cover")
    return _https(img and (img.get("data-src") or img.get("src")), "https://www.ohne-makler.at")


def bild_genossenschaften(c):
    x = c.select_one("link[itemprop=image]")
    return _https(x and x.get("href"), "https://genossenschaften.immo")
