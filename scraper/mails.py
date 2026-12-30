"""Liest Treffer aus den Suchagenten-Mails (willhaben, IMMMO, Ländleimmo). Die Mails liefert ein kleines Google-Skript
im eigenen Konto (Ordner google/), dessen geheime Adresse im Secret MAIL_URL steht.

Ländleimmo nennt weder Fläche noch PLZ, nur Bezirk und Ort. Die PLZ kommt deshalb aus der Ortsliste.
"""
from __future__ import annotations

import re

import requests
from bs4 import BeautifulSoup

from config import VBG_PLZ
from core import log
from sources import item, num, plz, txt

WH_LINK = re.compile(r"([^<>]*)<https://www\.willhaben\.at/[^>]*?adId=(\d+)[^>]*>")
IMMMO_LINK = re.compile(r"https://www\.immmo\.at/detail/(\d+)")


def _one_line(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def willhaben(text: str) -> list[dict]:
    """Je Anzeige mehrere Links mit derselben adId: (Bild), Titel, Fläche/Zimmer, Preis, Adresse."""
    ads: dict[str, list[str]] = {}
    for before, ad in WH_LINK.findall(text):
        parts = ads.setdefault(ad, [])
        if _one_line(before):
            parts.append(_one_line(before))
    out = []
    for ad, parts in ads.items():
        if len(parts) < 2:
            continue
        rest = parts[1:]
        first = lambda pat: next((p for p in rest if re.search(pat, p)), "")
        zip_, city = plz(first(r"^\d{4}\s+\D"))
        size = re.search(r"([\d.,]+)\s*m²", first(r"m²"))
        rooms = re.search(r"([\d.,]+)\s*Zimmer", first(r"\d\s*Zimmer"))
        out.append(item("willhaben", ad, f"https://www.willhaben.at/iad/object?adId={ad}", parts[0], zip_, city,
                        num(first(r"^€")), num(size and size.group(1)), num(rooms and rooms.group(1))))
    return out


def immmo(text: str) -> list[dict]:
    """Anzeigen sind durch Strichlinien getrennt: Titel, Preis, "PLZ Ort / m² / Zimmer", #Merkmale, Link."""
    out = []
    for block in re.split(r"\n-{10,}\s*\n", text)[1:]:
        m = IMMMO_LINK.search(block)
        lines = [s.strip() for s in block[:m.start()].splitlines() if s.strip()] if m else []
        price = next((i for i, s in enumerate(lines) if s.startswith("€")), None)
        if price is None:
            continue
        title = " ".join(s for s in lines[:price] if s != "Provisionsfrei")
        place = next((s for s in lines[price + 1:] if re.match(r"\d{4}\s", s)), "")
        zip_, city = plz(place)
        cols = [c.strip() for c in place.split(" / ")]
        g = lambda k: next((num(c) for c in cols if k in c), None)
        tags = [t.replace("#", "") for s in lines[price + 1:] if s.startswith("#") for t in s.split(" #")]
        out.append(item("IMMMO", m.group(1), f"https://www.immmo.at/detail/{m.group(1)}", title, zip_, city,
                        num(lines[price]), g("m²"), g("Zimmer"), tags))
    return out


# Ort -> PLZ, z. B. "Sulz/Röthis" gilt für beide Orte; bei mehreren PLZ die erste
VBG_ORT = {name.lower(): z for z, (names, _) in reversed(VBG_PLZ.items()) for name in names.split("/")}
VBG_ORT["langen bei bregenz"] = VBG_ORT.pop("langen b. bregenz")


def _price(t: str) -> float | None:
    """Ländleimmo schreibt "€1,250" (Komma als Tausenderzeichen)."""
    m = re.search(r"€\s*(\d[\d.,]*)", t)
    if not m:
        return None
    n = re.sub(r"[.,](\d{1,2})$", r"_\1", m.group(1).rstrip(".,"))
    return float(re.sub(r"[.,]", "", n).replace("_", "."))


def laendleimmo(html: str) -> list[dict]:
    out, seen = [], set()
    for img in BeautifulSoup(html, "lxml").select("img[src*='/ad-image/']"):
        m = re.search(r"/ad-image/(\d+)/", img["src"])
        link, cell = img.find_parent("a"), img.find_parent("th", class_="wrapper-image")
        if not (m and link and cell) or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        box = cell.parent
        price = next((p for p in (_price(txt(b)) for b in box.select("b")) if p), None)
        place = next((txt(p) for p in box.select("p.title") if txt(p).startswith("Vorarlberg")), "")
        ort = place.split(",")[-1].strip()
        title = img.get("alt") or ""
        size = re.search(r"(\d{2,3}(?:,\d+)?)\s*(?:m²|m2|qm)", title)
        out.append(item("Ländleimmo", m.group(1), link.get("href"), title, VBG_ORT.get(ort.lower()), ort, price,
                        num(size and size.group(1)), None) | {"image": img["src"]})
    return out


PARSERS = {"no-reply@agent.willhaben.at": ("text", willhaben), "mailrobot@immmo.at": ("text", immmo),
           "info@laendleimmo.at": ("html", laendleimmo)}


def read_mails(mails: list[dict]) -> list[dict]:
    found, empty = {}, 0
    for m in sorted(mails, key=lambda m: m["date"]):
        if m["from"] not in PARSERS or m["subject"].startswith("Bitte bestätigen"):
            continue
        field, parser = PARSERS[m["from"]]
        items = parser((m.get(field) or "").replace("\r\n", "\n"))
        empty += not items
        for it in items:
            image = it.get("image") or (m.get("images") or {}).get(it["id"].split(":", 1)[1])
            first = found.get(it["id"], {}).get("mailed", m["date"])
            found[it["id"]] = it | {"origin": "per E-Mail", "image": image, "mailed": first}
    log(f"Suchagenten: {len(mails)} Mails, {len(found)} Inserate"
        + (f", {empty} Mails ohne lesbares Inserat" if empty else ""))
    return list(found.values())


def fetch_mails(url: str) -> list[dict]:
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    return read_mails(r.json())
