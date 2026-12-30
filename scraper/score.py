"""Bewertung nach den Vorgaben in config.py: Punkte 0-100, Gründe, Warnungen, harte Ausschlüsse.

Hell und hohe Decken lassen sich nicht sicher erkennen, nur aus Wörtern im Inserat ableiten.
Fehlt so eine Angabe, fliegt die Wohnung nicht raus. Eine Vorauswahl, kein Urteil.
"""
from __future__ import annotations

import re
from datetime import datetime

from config import (MAX_RENT, MID_TERM_ORIGINS, MIN_LEASE_YEARS, MIN_M2, MIN_ROOMS, MOVE_IN_IDEAL, MOVE_IN_OK,
                    ONE_OFF_SOFT, VBG_PLZ, WIEN_PLZ)


def has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.I) is not None


# Alle Muster laufen über normalisierten Text: "ß" ist dort "ss" (siehe normal()).
SWAP = r"tauschwohnung|wohnungstausch|\btausche?\b|tausch gegen"
SHARED = (r"wg-zimmer|zimmer in (?:einer |unserer |netter )?(?:\w+[- ])?wg|mitbewohner(?:in)? gesucht|"
          r"suchen? [^.]{0,30}mitbewohner|untermietzimmer|(?<!\d )(?<!\d-)(?<!\d)\bzimmer zu vermieten|studentenheim|"
          r"gemeinschaftsküche|co-?living")
# nur im Titel: "Frauen-WG ab Februar", "Zimmer in 3er WG-Wohnung", nicht "ideal für 3er-WG"
SHARED_TITLE = r"(?:frauen|männer|studenten|studentinnen|\der)[- ]?wg\b"
SUITS_SHARED = r"geeignet|tauglich|ideal|perfekt|\bfür\b"
SHORT = r"kurzzeit|zwischenmiete|zwischennutzung|ferienwohnung|kurzfristige vermietung|\bauf zeit\b|short[- ]term|serviced apartment"
WANTED = r"^\s*(?:suche|gesucht|wohnung gesucht)\b|wohnung gesucht|suchen? (?:eine )?(?:miet)?wohnung"
BASEMENT = r"souterrain|kellerwohnung|tiefparterre|wohnung im (?:untergeschoss|keller)"
GROUND = r"erdgeschoss|(?<!hoch)parterre|\beg\b"
# "Kellerabteil im EG" sagt nichts über die Lage der Wohnung
GROUND_OTHER = r"(?:abstell|keller|fahrrad|waschküche|müllraum|eingang)\w*[^.,;]{0,20}(?:erdgeschoss|parterre|\beg\b)"
IN_HOUSE = r"\d\. ?(?:stock|og\b|obergeschoss)|dachgeschoss|wohnung"   # Wohnung in einem Haus, kein ganzes Haus
HOUSE = r"bungalow|einfamilienhaus|reihenhaus|doppelhaus|ganzes haus|haus (?:zu mieten|zur miete|zu vermieten)|miethaus"
NO_TICKET = r"(?:ohne|kein(?:en)?) (?:wiener )?wohn-?ticket"
TICKET = r"wohn-?ticket|gemeindewohnung|(?:nur )?(?:an|für) sozialbau|mieter\w* (?:von|bei) wiener wohnen|wiener wohnen wohnung|gemeindebau"
RESERVED = r"\breserviert\b|^\W*vermietet\b|(?:bereits|schon) (?:vermietet|vergeben)"
UNFURNISHED = r"unmöbliert|nicht möbliert"
FURNISHED = r"(?<!un)(?<!nicht )(?:voll|teil)?möbliert"
BRIGHT = r"\bhell(?:e[rsnm]?)?\b|lichtdurchflutet|sonnig|lichtreich|südseitig|westseitig|südbalkon"
DARK = r"\bdunkel\b|innenhoflage|hofseitig"
PLUS = {  # Merkmal: (Muster, Punkte)
    "Balkon": (r"balkon|loggia", 8),
    "Garten": (r"eigengarten|gartenanteil|privatgarten|gartenwohnung|gartenbenützung|gartenbenutzung|\bgarten\b", 7),
    "Terrasse": (r"terrasse", 6),
    "Hohe Räume": (r"\bhohen? (?:räume|decken)|\bstuck\b|stuckdecke|flügeltür|altbau|\bloft\b|loftwohnung", 10),
    "Viele Fenster": (r"grossen? fenster|fensterfront|panoramafenster|raumhohen? fenster|bodentief", 8),
}
HIGH_ROOM = 2.8   # Meter; "Raumhöhe 2,50 m" ist normal, nicht hoch
ROOM_HEIGHT = re.compile(r"raumhöhen?\D{0,25}(\d[.,]\d{1,2})|(\d[.,]\d{1,2})\s*m(?:eter)?\s*(?:hohe|raumhöhe)", re.I)
OUTDOOR = r"(?:balkon|terrasse|loggia|garten)\w*"
OUTDOOR_LIST = re.compile(rf"\b{OUTDOOR}(?:\s*(?:,|/|und/oder|oder|bzw\.?)\s*{OUTDOOR})+", re.I)
NEGATED = re.compile(rf"\bkein(?:e|en)?\s+{OUTDOOR}", re.I)
PORTAL_PHRASE = re.compile(r"haben sie nach [^?]{0,80}\?", re.I)
UNLIMITED = r"unbefristet"
WORDS = {"ein": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "zehn": 10}
NUM = r"(\d{1,2}|" + "|".join(WORDS) + r")"
UNIT = r"[\s-]*(jahr\w*|jährig\w*|monat\w*|j\b)"
WAIVER = re.compile(r"[^.,;]{0,25}kündigungsverzicht", re.I)
FIXED_TERM = re.compile(rf"für (?:die dauer von )?(?:max(?:imal|\.)? )?{NUM}{UNIT} zu (?:ver)?mieten", re.I)
LEASE = re.compile(rf"befrist\w*[^\d.]{{0,25}}?\b{NUM}{UNIT}|\b{NUM}{UNIT}\s*befrist", re.I)
ROOMS = re.compile(r"(?<![\d.,])(\d(?:[.,]5)?)\s*-?\s*(?:zimmer|zi\b|raum\b|räume\b)|\b(ein|zwei|drei|vier|fünf)-?\s?zimmer", re.I)
ONE_OFF = re.compile(r"(?:ablöse|finanzierungsbeitrag|finanzierungskosten|baukostenzuschuss|eigenmittel)"
                     r"[^\d€\n]{0,30}€?\s*(\d{1,3}(?:[. ]\d{3})+|\d{3,6})", re.I)


def normal(text: str) -> str:
    """ß zu ss, Portalfloskeln weg, reine Aufzählungen ("Balkon, Terrasse oder Garten") weg."""
    text = NEGATED.sub(" ", PORTAL_PHRASE.sub(" ", text.replace("ß", "ss")))
    return OUTDOOR_LIST.sub(lambda m: " " if re.search(r"oder|/|bzw", m.group(), re.I) else m.group(), text)


def lease_years(text: str) -> float | None:
    m = FIXED_TERM.search(text)
    if m:
        m_n, m_unit = m.groups()
        return (WORDS.get(m_n.lower()) or int(m_n)) / (12 if m_unit.lower().startswith("monat") else 1)
    m = LEASE.search(WAIVER.sub(" ", text))
    if not m:
        return None
    n, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    n = WORDS.get(n.lower()) or int(n)
    return n / (12 if unit.lower().startswith("monat") else 1)


ROOM_RANGE = re.compile(r"(?<![\d.,])\d(?:[.,]5)?(?:\s*-?\s*(?:zimmer)?\s*(?:bis|und|oder)\s*|[-–])\d(?:[.,]5)?\s*-?\s*zimmer", re.I)
MIN_M2_PER_ROOM = 14   # darunter stimmt die gelesene Zimmerzahl sehr wahrscheinlich nicht


def rooms_from_text(*texts: str, m2: float | None = None) -> float | None:
    """Zimmerzahl aus Titel oder Text, wenn das Portal keine nennt."""
    for t in texts:
        m = ROOMS.search(ROOM_RANGE.sub(" ", t or ""))   # "2- bis 4-Zimmer-Einheiten" beschreibt das ganze Haus
        if m:
            n = float(m.group(1).replace(",", ".")) if m.group(1) else WORDS[m.group(2).lower()]
            if n >= 1 and not (m2 and m2 / n < MIN_M2_PER_ROOM):
                return n
    return None


def high_rooms(text: str) -> bool:
    return any(float((a or b).replace(",", ".")) >= HIGH_ROOM for a, b in ROOM_HEIGHT.findall(text))


def evaluate(it: dict, now: datetime) -> dict:
    title = normal(it.get("title") or "")
    text = normal(" . ".join([it.get("title") or "", it.get("description") or "", " ".join(it.get("tags") or [])]))
    plz, rent, m2, rooms = str(it.get("zip") or ""), it.get("rent"), it.get("m2"), it.get("rooms")
    reasons, warnings, out = [], [], None

    def drop(why):
        nonlocal out
        out = out or why

    if plz in WIEN_PLZ:
        area, region, score = WIEN_PLZ[plz], "Wien", 6
    elif plz in VBG_PLZ:
        (area, score), region = VBG_PLZ[plz], "Vorarlberg"
    else:
        area, region, score = None, None, 0
        drop("Ort passt nicht" if plz else "Ort unbekannt")
    if rent is None:
        drop("Preis fehlt")
    elif rent > MAX_RENT:
        drop("zu teuer")
    if m2 is not None and m2 < MIN_M2:
        drop("zu klein")
    if rooms is not None and rooms < MIN_ROOMS:
        drop("zu wenig Zimmer")
    if any(o in (it.get("origin") or "").lower() for o in MID_TERM_ORIGINS):
        drop("Kurzzeitmiete")
    if has(SHARED_TITLE, title) and not has(SUITS_SHARED, title):
        drop("WG")
    if has(RESERVED, title):
        drop("reserviert oder vergeben")
    if has(WANTED, title):
        drop("Gesuch")
    for pat, why in ((SWAP, "Tauschwohnung"), (SHARED, "WG"), (SHORT, "Kurzzeitmiete"), (BASEMENT, "Souterrain")):
        if has(pat, text):
            drop(why)
    if has(TICKET, re.sub(NO_TICKET, " ", text, flags=re.I)):
        drop("nur mit Wohn-Ticket")
    if has(r"direktvergabe", text):
        warnings.append("Direktvergabe: Voraussetzungen prüfen")

    bright = has(BRIGHT, text)
    if bright:
        score += 14
        reasons.append("Hell (laut Inserat)")
    else:
        warnings.append("Helligkeit prüfen")
    if has(r"zzgl\. NK", " ".join(it.get("tags") or [])):
        score -= 4
        warnings.append("Preis ohne Nebenkosten")
    if not bright and has(DARK, text):
        score -= 8
        warnings.append("evtl. dunkel")
    house = it.get("kind") == "house" or (has(HOUSE, title) and not has(IN_HOUSE, title))
    if house:
        score += 6
        reasons.append("ganzes Haus")
    elif has(GROUND, re.sub(GROUND_OTHER, " ", text, flags=re.I)):
        score -= 10
        warnings.append("Erdgeschoss")
    for name, (pat, pts) in PLUS.items():
        if has(pat, text) or (name == "Hohe Räume" and high_rooms(text)):
            score += pts
            reasons.append(name)

    # Große Räume: Fläche pro Zimmer
    if m2 and rooms:
        per = m2 / rooms
        score += 16 if per >= 35 else 11 if per >= 28 else 5 if per >= 22 else -8
        if per >= 28:
            reasons.append("große Räume")
        elif per < 22:
            warnings.append("eher kleine Räume")
    if m2:
        score += 10 if m2 >= 75 else 7 if m2 >= 60 else 4 if m2 >= 50 else 0
    else:
        warnings.append("Größe fehlt")
    if rent and m2:
        ppm = rent / m2
        score += 6 if ppm < 14 else 3 if ppm < 18 else 0
    if rent:
        score += min(10, int((MAX_RENT - rent) // 60)) if rent <= MAX_RENT else 0

    years = lease_years(text)
    if has(UNLIMITED, text):
        score += 8
        reasons.append("unbefristet")
    elif years is not None:
        if years < MIN_LEASE_YEARS:
            drop("zu kurz befristet")
        warnings.append(f"befristet: {years:g} Jahre")
    elif has(r"befrist", text):
        warnings.append("Befristung prüfen")
    m = ONE_OFF.search(text)
    if m:
        amount = int(re.sub(r"\D", "", m.group(1)))
        if amount > ONE_OFF_SOFT:
            score -= 8
        warnings.append(f"einmalig {amount:,} €".replace(",", "."))
    avail = it.get("available")
    if avail:
        if MOVE_IN_IDEAL[0].isoformat() <= avail <= MOVE_IN_IDEAL[1].isoformat():
            score += 12
            reasons.append("Einzug passt")
        elif MOVE_IN_OK[0].isoformat() <= avail <= MOVE_IN_OK[1].isoformat():
            score += 6
            reasons.append("Einzug passt fast")
    if has(UNFURNISHED, text):
        score += 3
        reasons.append("unmöbliert")
    elif has(FURNISHED, text):
        score -= 3
        warnings.append("möbliert")

    is_new = False
    if it.get("first_seen"):
        is_new = (now - datetime.fromisoformat(it["first_seen"])).total_seconds() < 48 * 3600
    return {"excluded": out, "score": max(0, min(100, score)), "area": area, "region": region,
            "reasons": reasons, "warnings": warnings, "new": is_new}
