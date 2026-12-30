"""Liest Treffer aus den Suchagenten-Mails (willhaben, IMMMO). Die Mails liefert ein kleines Google-Skript
im eigenen Konto (Ordner google/), dessen geheime Adresse im Secret MAIL_URL steht.

Ländleimmo: Aufbau der Treffer-Mails noch unbekannt, deshalb wird nur gezählt, bis die erste da ist.
"""
from __future__ import annotations

import re

import requests

from core import log
from sources import item, num, plz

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


PARSERS = {"no-reply@agent.willhaben.at": willhaben, "mailrobot@immmo.at": immmo}


def read_mails(mails: list[dict]) -> list[dict]:
    found, unknown, empty = {}, 0, 0
    for m in sorted(mails, key=lambda m: m["date"]):
        parser = PARSERS.get(m["from"])
        if not parser:
            unknown += 1
            continue
        items = parser(m["text"].replace("\r\n", "\n"))
        empty += not items
        for it in items:
            image = (m.get("images") or {}).get(it["id"].split(":", 1)[1])
            first = found.get(it["id"], {}).get("mailed", m["date"])
            found[it["id"]] = it | {"origin": "per E-Mail", "image": image, "mailed": first}
    log(f"Suchagenten: {len(mails)} Mails, {len(found)} Inserate"
        + (f", {empty} Mails ohne lesbares Inserat" if empty else "")
        + (f", {unknown} Ländleimmo-Mails noch nicht auswertbar" if unknown else ""))
    return list(found.values())


def fetch_mails(url: str) -> list[dict]:
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    return read_mails(r.json())
