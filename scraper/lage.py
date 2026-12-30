"""Lage für die Karte: Koordinaten aus Trefferliste und Detailseite, sonst Mittelpunkt der Postleitzahl.

Jede Lage ist [Breite, Länge, Genauigkeit]. Genauigkeit:
  "genau"  Haus oder Straße bekannt
  "gegend" vom Portal gerundet oder ohne Straße, meist bis etwa 600 m daneben
  "plz"    nur Postleitzahl bekannt, Mittelpunkt von Bezirk oder Ort
Am 30.12.2026 an echten Seiten getestet. Es wird kein Dienst zum Umrechnen von Adressen befragt.
"""
import json
import math
import re

from bs4 import BeautifulSoup

RANG = {"genau": 0, "gegend": 1, "plz": 2}
MAX_KM = 6                  # weiter weg vom PLZ-Mittelpunkt: Angabe des Portals ist unglaubwürdig

# Ungefähre Mittelpunkte. Wien: Schwerpunkt der Inserate je Bezirk, Vorarlberg: GeoNames (CC BY 4.0).
PLZ_MITTE = {
    "1010": (48.209, 16.370), "1020": (48.217, 16.395), "1030": (48.195, 16.395), "1040": (48.192, 16.368),
    "1050": (48.187, 16.356), "1060": (48.195, 16.349), "1070": (48.202, 16.348), "1080": (48.211, 16.347),
    "1090": (48.225, 16.357), "1100": (48.165, 16.380), "1110": (48.165, 16.435), "1120": (48.175, 16.328),
    "1150": (48.195, 16.325), "1160": (48.213, 16.308), "1170": (48.225, 16.308), "1180": (48.231, 16.328),
    "1190": (48.250, 16.343),
    "6850": (47.414, 9.742), "6854": (47.429, 9.769), "6857": (47.433, 9.750), "6845": (47.361, 9.687),
    "6890": (47.426, 9.659), "6800": (47.233, 9.600), "6805": (47.259, 9.597), "6808": (47.242, 9.599),
    "6811": (47.234, 9.635), "6812": (47.299, 9.579), "6820": (47.217, 9.630), "6822": (47.217, 9.667),
    "6824": (47.200, 9.700), "6830": (47.271, 9.643), "6832": (47.290, 9.653), "6833": (47.309, 9.647),
    "6834": (47.253, 9.671), "6835": (47.283, 9.659), "6836": (47.301, 9.675), "6837": (47.300, 9.650),
    "6840": (47.333, 9.633), "6841": (47.350, 9.617), "6842": (47.333, 9.600), "6844": (47.354, 9.652),
    "6858": (47.449, 9.762), "6900": (47.503, 9.747), "6911": (47.533, 9.750), "6912": (47.550, 9.750),
    "6914": (47.584, 9.780), "6921": (47.483, 9.767), "6922": (47.467, 9.750), "6923": (47.476, 9.729),
    "6932": (47.517, 9.834), "6960": (47.486, 9.821), "6971": (47.483, 9.683), "6972": (47.479, 9.663),
    "6973": (47.459, 9.640), "6974": (47.467, 9.600),
}


def _lage(lat, lng, genau):
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not (46 < lat < 49.5 and 9 < lng < 17.5):        # außerhalb Österreichs oder 0/0
        return None
    # Ungefähre Angaben auf rund 1 km runden, damit sie nicht genauer aussehen, als sie sind
    return [round(lat, 5), round(lng, 5), "genau"] if genau else [round(lat, 2), round(lng, 2), "gegend"]


def _strasse(adresse):
    """Steht vor der Postleitzahl mehr als eine Top-Nummer?"""
    vor = re.split(r"\b\d{4}\b", adresse or "")[0]
    return bool(re.search(r"[A-Za-zÄÖÜäöüß]{4,}", re.sub(r"\bTop\b[^,]*,?|\bWien\b", "", vor)))


def lage_immobilo(c, adresse):
    """Karte aus der Trefferliste. Genau nur, wenn das Portal selbst eine Stecknadel zeigt und eine Straße nennt."""
    lat, _, lng = (c.get("data-lat-lng") or "").partition(",")
    return _lage(lat, lng, c.get("data-show-pin") == "1" and _strasse(adresse))


def lage_dibeo(html):
    m = re.search(r'"GeoCoordinates",\s*"latitude":\s*([\d.]+),\s*"longitude":\s*([\d.]+)', html)
    s = re.search(r'"streetAddress":\s*"([^"]+)"', html)
    return _lage(m[1], m[2], bool(s and s[1].strip())) if m else None


def lage_genossenschaften(html):
    for x in BeautifulSoup(html, "lxml").find_all("script", type="application/ld+json"):
        try:
            d = json.loads(x.string or "")
        except ValueError:
            continue
        for o in _objekte(d):
            if o.get("latitude") and o.get("longitude"):
                a = re.search(r'"streetAddress":\s*"([^"]*)"', html)
                return _lage(o["latitude"], o["longitude"], bool(a and _strasse(a[1])))
    return None


def _objekte(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _objekte(v)
    elif isinstance(o, list):
        for v in o:
            yield from _objekte(v)


LAGE = {"dibeo": lage_dibeo, "genossenschaften": lage_genossenschaften}


def beste(plz, *angaben):
    """Genaueste glaubwürdige Angabe, sonst der Mittelpunkt der Postleitzahl."""
    mitte = PLZ_MITTE.get(plz)
    ok = [a for a in angaben if a and (not mitte or _km(a, mitte) <= MAX_KM)]
    if ok:
        return min(ok, key=lambda a: RANG[a[2]])
    return [*mitte, "plz"] if mitte else None


def _km(a, b):
    return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * math.cos(math.radians(a[0])))
