"""Auslesen der einzelnen Portale. Jede Funktion liefert Inserate als dict mit id, source, url, title, zip,
city, rent, m2, rooms, tags, description (Texte nur für die Bewertung, sie werden nicht gespeichert).
Am 30.12.2026 am echten HTML der Portale getestet.
"""
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from config import MAX_RENT as MAX, MIN_M2 as MINM2, WIEN_BEZIRKE
from gallery import original_immobilo
from lage import lage_immobilo
from images import bild_dibeo, bild_genossenschaften, bild_immobilo, bild_ohnemakler, bild_wohnnet



def num(t):
    m = re.search(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?", str(t or ""))
    return float(m.group().replace(".", "").replace(",", ".")) if m else None


def txt(e):
    return re.sub(r"\s+", " ", e.get_text(" ", strip=True)) if e else ""


def item(source, id_, url, title, zip_, city, rent, m2, rooms, tags=(), desc=""):
    rent, m2, rooms = rent or None, m2 or None, rooms or None      # 0 heißt "keine Angabe"
    return {"id": f"{source}:{id_}", "source": source, "url": url, "title": title, "zip": str(zip_ or ""), "city": city,
            "rent": rent, "m2": m2, "rooms": rooms, "tags": list(tags), "description": desc}


def plz(t):
    m = re.search(r"\b(\d{4})\s+([A-Za-zÄÖÜäöüß.\- ]+)", t or "")
    return (m.group(1), m.group(2).strip()) if m else (None, None)


def dibeo(f, land="wie", max_pages=60):
    """land: wie oder vol. Seitenzahl beginnt bei 0 (page=1 ist die zweite Seite). Daten stehen als JSON in ng-state."""
    out, p = [], 0
    while p < max_pages:
        u = f"https://www.dibeo.at/obj/w-wohnung-miete/{land}/cvb" + (f"?page={p}" if p else "")
        st = json.loads(BeautifulSoup(f.get(u).text, "lxml").find(id="ng-state").string)
        b = next(v["b"] for v in st.values() if isinstance(v, dict) and "realEstate/list" in str(v.get("u")))
        for c in b["content"]:
            loc = c.get("location") or {}
            out.append(item("dibeo", c["id"], f"https://www.dibeo.at/expose/{c['id']}", c.get("title"), loc.get("zip"),
                            loc.get("municipality"), c.get("minPrice"), c.get("minArea"), c.get("minRoomsCount"),
                            desc=c.get("description") or "") | {"image": bild_dibeo(c)})
        p += 1
        if b["last"]:
            break
    return out


def wohnnet(f, land="wien", max_pages=60):
    out, p, last = [], 1, 1
    while p <= min(last, max_pages):
        s = BeautifulSoup(f.get(f"https://www.wohnnet.at/immobilien/wohnungen-mieten/{land}/" + (f"?seite={p}" if p > 1 else "")).text, "lxml")
        last = max([last] + [int(m.group(1)) for a in s.find_all("a", href=True) if (m := re.search(r"seite=(\d+)", a["href"]))])
        for r in s.select("div.realty-result"):
            href = r.find_parent("a")["href"]
            z, c = plz(txt(r.select_one(".realty-detail-title-address").find("i").parent).replace(txt(r.select_one("p.h4")), ""))
            cols = [txt(x) for x in r.select(".realty-detail-area-rooms > .col")]
            g = lambda k: next((num(x) for x in cols if k in x), None)
            out.append(item("wohnnet", href.rsplit("-", 1)[-1], "https://www.wohnnet.at" + href, txt(r.select_one("p.h4")), z, c,
                            g("€"), g("m²"), g("Zimmer"), [txt(b) for b in r.select(".detail-page-badge")]) | {"image": bild_wohnnet(r)})
        p += 1
    return out


def immobilo(f, ort="vorarlberg", max_pages=100, typ="wohnung"):
    """ort: vorarlberg oder Bezirk wie wien-neubau. pt = Höchstpreis, sf = Mindestfläche. HTML, nicht der gesperrte Atom-Feed."""
    out, p, total = [], 1, 1
    while (p - 1) * 20 < total and p <= max_pages:
        s = BeautifulSoup(f.get(f"https://www.immobilo.at/mieten/{typ}/{ort}?pt={MAX}&sf={MINM2}" + (f"&page={p}" if p > 1 else "")).text, "lxml")
        m = re.search(r"([\d.]+) Ergebnis", s.get_text(" "))
        total = int(m.group(1).replace(".", "")) if m else 0
        for c in s.select("div.js-serp-item"):
            b = c.select_one("button.js-bookmark-btn")
            if not b:
                continue
            z, city = plz(b.get("data-address"))
            src = c.select_one("a[itemprop=clickout]")
            body = txt(c.select_one(".card-body"))
            out.append(item("immobilo", b["data-id"], original_immobilo(c) or "https://www.immobilo.at" + b["data-url"], b.get("data-title"), z, city,
                            num(b.get("data-price")), num(b.get("data-space")), num((b.get("data-rooms") or "").replace(".", ",")),
                            ["Kaltmiete zzgl. NK"] if "zzgl. NK" in body else [], body) | {"origin": txt(src), "image": bild_immobilo(c),
                            "geo": lage_immobilo(c, b.get("data-address"))})
        p += 1
    return out


def immobilo_haus(f, ort="vorarlberg", max_pages=5):
    return [{**i, "kind": "house"} for i in immobilo(f, ort, max_pages, "haus")]


def genossenschaften(f, land="wien", max_pages=10):
    url = (f"https://genossenschaften.immo/immobilien/regionen/{land}/?has_rent=on&status=available&status=construction"
           f"&status=planned&type=residence&size={MINM2}&cost={MAX}")
    out, seen = [], set()
    for _ in range(max_pages):
        s = BeautifulSoup(f.get(url).text, "lxml")
        for c in s.select(".residence-teaser"):
            href = c.select_one("a.residence-teaser-link")["href"]
            if href in seen:
                continue
            seen.add(href)
            v = {txt(x.small): txt(x.select_one(".fs-5")) for x in c.select(".card-body .text-center") if x.small}
            t = txt(c.select_one("[itemprop=name]"))
            z, city = plz(t)
            out.append(item("genossenschaften", href.strip("/").split("/")[-1], "https://genossenschaften.immo" + href, t, z, city,
                            num(v.get("Miete")), num(v.get("Fläche")), num(v.get("Zimmer")), [txt(b) for b in c.select(".badge")]) | {"image": bild_genossenschaften(c)})
        nxt = next((a for a in s.select("nav a[href]") if "Nächste" in txt(a)), None)
        if not nxt:
            break
        url = urljoin(url, nxt["href"])
    return out


def ohnemakler(f, land="wien", max_pages=6):
    out, seen = [], set()
    for p in range(1, max_pages + 1):
        s = BeautifulSoup(f.get(f"https://www.ohne-makler.at/immobilien/wohnung-mieten/{land}/" + (f"?page={p}" if p > 1 else "")).text, "lxml")
        new = 0
        for a in s.select("a[data-om-id][href^='/immobilie/']"):
            if a["href"] in seen:
                continue
            seen.add(a["href"]); new += 1
            z, city = plz(txt(a.select_one("h4 + div")))
            out.append(item("ohne-makler", a["data-om-id"], "https://www.ohne-makler.at" + a["href"], txt(a.h4), z, city,
                            num(txt(a.select_one("span.text-xl"))), num(txt(a.select_one("[title=Wohnfläche]"))), num(txt(a.select_one("[title=Zimmer]")))) | {"image": bild_ohnemakler(a)})
        if new < 24:
            break
    return out



IMMOBILO_BEZIRKE = {
    1: "innere-stadt", 2: "leopoldstadt", 3: "landstrasse", 4: "wieden", 5: "margareten", 6: "mariahilf",
    7: "neubau", 8: "josefstadt", 9: "alsergrund", 10: "favoriten", 11: "simmering", 12: "meidling",
    15: "rudolfsheim-fuenfhaus", 16: "ottakring", 17: "hernals", 18: "waehring", 19: "doebling"}

# Quelle -> Teilabfragen (Funktion, Ort). Scheitert ein Teil, bleibt das schon Gelesene erhalten.
SOURCES = {
    "immobilo": [(immobilo, "vorarlberg")] + [(immobilo, f"wien-{IMMOBILO_BEZIRKE[b]}") for b in WIEN_BEZIRKE]
    + [(immobilo_haus, "vorarlberg"), (immobilo_haus, "wien")],
    "dibeo": [(dibeo, "wie"), (dibeo, "vol")],
    "wohnnet": [(wohnnet, "wien"), (wohnnet, "vorarlberg")],
    "ohne-makler": [(ohnemakler, "wien"), (ohnemakler, "vorarlberg")],
    "genossenschaften": [(genossenschaften, "wien"), (genossenschaften, "vorarlberg")],
}
