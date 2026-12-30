"""Sammelt Inserate, entfernt Doppelte, filtert, bewertet und schreibt docs/data.enc."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from config import MAX_RENT, MIN_M2
from core import Blocked, Fetcher, decrypt, encrypt, log, log_lines
from gallery import GALERIE
from lage import LAGE, beste
from mails import fetch_mails
from score import evaluate, rooms_from_text
from sources import SOURCES

DOCS = Path(__file__).resolve().parent.parent / "docs"
KEEP = ("id", "source", "url", "title", "zip", "city", "rent", "m2", "rooms", "available", "origin", "first_seen",
        "score", "area", "region", "reasons", "warnings", "new", "alt", "image", "images", "gid", "geo", "pgeo")   # Bild nur als Adresse, keine Volltexte
RULES = (f"Filter: höchstens {MAX_RENT:,} € im Monat, ab {MIN_M2} m², Wien 1–12 und 15–19, Vorarlberg im Rheintal "
         "und Raum Feldkirch, mindestens 3 Jahre Mietdauer. Keine Tauschwohnungen, WGs oder Kurzzeitmiete.").replace(",", ".", 1)


def same_flat(it: dict):
    """Gleiche PLZ, gleicher Preis, gleiche Fläche: sehr wahrscheinlich dieselbe Wohnung."""
    if not (it.get("zip") and it.get("rent") and it.get("m2")):
        return it["id"]
    return (it["zip"], round(it["rent"]), round(it["m2"]))


def read_source(f, name: str, parts: list, **kw) -> list[dict]:
    items: dict[str, dict] = {}
    for fn, place in parts:
        try:
            got = fn(f, place, **kw)
            log(f"{name} {place}: {len(got)} Inserate")
            items |= {it["id"]: it for it in got}
        except Blocked as e:
            log(f"{name} {place}: gesperrt ({e}), Rest der Quelle übersprungen")
            break
        except Exception as e:  # ein kaputter Teil soll den Rest nicht stoppen
            log(f"{name} {place}: Fehler ({type(e).__name__}: {str(e)[:120]})")
    return list(items.values())


EXPIRES = {"ohne-makler"}          # Bildadressen laufen ab, deshalb bei jedem Lauf neu holen
GALLERY_SECONDS = float(os.environ.get("GALLERY_SECONDS", "900"))   # der Rest kommt beim nächsten Lauf dran


def add_galleries(f, results: list[dict], known: dict[str, list], places: dict[str, list] | None = None) -> None:
    """Holt Fotoadressen und Lage von den Detailseiten, beste Wohnungen zuerst. Bekannte werden nicht neu abgerufen.

    known: Kennung -> Fotoadressen aus dem letzten Lauf. pages: Seiten derselben Wohnung mit Galerie.
    places: Kennung -> Lage laut Detailseite ([] = Seite nennt keine). Fehlt sie, wird die Seite einmal nachgeholt.
    """
    places = places or {}
    end, blocked, n = time.monotonic() + GALLERY_SECONDS, set(), {"neu": 0, "bekannt": 0, "offen": 0, "Fehler": 0}
    for it in results:
        pages = [p for p in it.get("pages", []) if p[0] in GALERIE]
        if not pages:
            continue
        have = next((p for p in pages if p[1] in known and p[0] not in EXPIRES), None)
        if have:
            it["images"], it["gid"] = known[have[1]], have[1]
        # Seiten mit Koordinaten zuerst, damit ein Abruf für Fotos und Lage reicht
        lacks = next((p for p in pages if p[0] in LAGE), None)
        if lacks and lacks[1] in places:
            it["pgeo"], lacks = places[lacks[1]], None
        if have and not lacks:
            n["bekannt"] += 1
            continue
        source, gid, url = lacks or next((p for p in pages if p[1] in known), pages[0])
        if source in blocked or time.monotonic() > end:
            n["offen"] += 1
            continue
        try:
            html = f.get(url).text
            it["images"], it["gid"] = GALERIE[source](html), gid
            if source in LAGE:
                it["pgeo"] = LAGE[source](html) or []
            n["neu"] += 1
        except Blocked as e:
            blocked.add(source)
            n["offen"] += 1
            log(f"Fotos {source}: gesperrt ({e}), Rest der Quelle übersprungen")
        except Exception as e:  # z. B. Inserat gerade gelöscht
            n["Fehler"] += 1
            print(f"Fotos {source}: {type(e).__name__}", flush=True)
    log(f"Fotogalerien: {n}")


def main() -> int:
    password, now = os.environ.get("DATA_PASSWORD"), datetime.now(timezone.utc)
    prev, enc = {}, DOCS / "data.enc"
    if password and enc.exists():
        try:
            prev = decrypt(json.loads(enc.read_text()), password)
        except Exception as e:
            log(f"Alter Stand nicht lesbar ({type(e).__name__}), beginne neu")
    seen, raw, ok, f = prev.get("seen", {}), [], [], Fetcher()
    for name, parts in SOURCES.items():
        items = read_source(f, name, parts)
        if items:
            ok.append(name)
            raw += items
    if os.environ.get("MAIL_URL"):
        try:
            mailed = fetch_mails(os.environ["MAIL_URL"])
            ok += sorted({f"{it['source']} (E-Mail)" for it in mailed})
            raw += mailed
        except Exception as e:   # Text der Ausnahme nicht ausgeben: er kann die geheime Adresse enthalten
            log(f"Suchagenten-Mails: Fehler ({type(e).__name__})")
    if not raw:
        log("Keine Inserate gelesen, alter Stand bleibt")
        return 1

    results, reasons = {}, {}
    for it in raw:
        it["first_seen"] = seen.setdefault(it["id"], it.get("mailed") or now.isoformat())
        it["rooms"] = it.get("rooms") or rooms_from_text(it.get("title"), it.get("description"), m2=it.get("m2"))
        it.update(evaluate(it, now))
        if it["excluded"]:
            reasons[it["excluded"]] = reasons.get(it["excluded"], 0) + 1
            continue
        it["pages"], it["geos"] = [(it["source"], it["id"], it["url"])], [it.get("geo")]
        k = same_flat(it)
        old = results.get(k)
        best = it if old is None or it["score"] > old["score"] else old
        if old is not None:   # Kennungen der Doppelten merken, damit Merken/Ausblenden erhalten bleibt
            best["alt"] = [*old.get("alt", []), (old if best is it else it)["id"]]
            best["pages"] = old["pages"] + it["pages"]
            best["geos"] = old["geos"] + it["geos"]
            best["image"] = best.get("image") or old.get("image") or it.get("image")
        results[k] = best
    live = {it["id"] for it in raw}
    ranked = sorted(results.values(), key=lambda x: (-x["score"], x["rent"]))
    add_galleries(f, ranked, {r["gid"]: r["images"] for r in prev.get("results", []) if r.get("gid")},
                  {r["gid"]: r["pgeo"] for r in prev.get("results", []) if r.get("gid") and "pgeo" in r})
    for it in ranked:
        it["geo"] = beste(it["zip"], *it["geos"], it.get("pgeo"))
    log(f"Lage: { {k: sum(1 for it in ranked if (it['geo'] or [0, 0, 'keine'])[2] == k) for k in ('genau', 'gegend', 'plz', 'keine')} }")
    out = [{k: it[k] for k in KEEP if it.get(k) is not None} for it in ranked]
    log(f"Gelesen {len(raw)}, passend {len(out)}, aussortiert {reasons}")
    data = {"updated": now.isoformat(), "rules": RULES, "sources": ok, "results": out,
            "seen": {k: v for k, v in seen.items()
                     if k in live or (now - datetime.fromisoformat(v)).days < 60}, "log": log_lines[-60:]}
    if password:
        enc.write_text(json.dumps(encrypt(data, password)))
    else:
        (DOCS / "data.local.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
