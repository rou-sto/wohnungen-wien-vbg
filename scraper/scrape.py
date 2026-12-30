"""Sammelt Inserate, entfernt Doppelte, filtert, bewertet und schreibt docs/data.enc."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from config import MAX_RENT, MIN_M2
from core import Blocked, Fetcher, decrypt, encrypt, log, log_lines
from score import evaluate, rooms_from_text
from sources import SOURCES

DOCS = Path(__file__).resolve().parent.parent / "docs"
KEEP = ("id", "source", "url", "title", "zip", "city", "rent", "m2", "rooms", "available", "origin", "first_seen",
        "score", "area", "region", "reasons", "warnings", "new", "alt", "image")   # Bild nur als Adresse, keine Volltexte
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
    if not raw:
        log("Keine Inserate gelesen, alter Stand bleibt")
        return 1

    results, reasons = {}, {}
    for it in raw:
        it["first_seen"] = seen.setdefault(it["id"], now.isoformat())
        it["rooms"] = it.get("rooms") or rooms_from_text(it.get("title"), it.get("description"), m2=it.get("m2"))
        it.update(evaluate(it, now))
        if it["excluded"]:
            reasons[it["excluded"]] = reasons.get(it["excluded"], 0) + 1
            continue
        k = same_flat(it)
        old = results.get(k)
        best = it if old is None or it["score"] > old["score"] else old
        if old is not None:   # Kennungen der Doppelten merken, damit Merken/Ausblenden erhalten bleibt
            best["alt"] = [*old.get("alt", []), (old if best is it else it)["id"]]
            best["image"] = best.get("image") or old.get("image") or it.get("image")
        results[k] = best
    live = {it["id"] for it in raw}
    out = sorted(({k: it.get(k) for k in KEEP} for it in results.values()), key=lambda x: (-x["score"], x["rent"]))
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
