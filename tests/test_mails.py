"""Nachgebaute Mails im Aufbau der echten (30.12.2026), mit erfundenen Anzeigen."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
from mails import read_mails
from score import evaluate

T = "at_side=demand&at_vertical=c2c_realestate"


def L(ad):
    return f"<https://www.willhaben.at/iad/object?adId={ad}&{T}>"


WH = f"""9 neue Immobilien für dich

Alle 2 Anzeigen ansehen
<https://www.willhaben.at/dl/v1/alertsearch/myprofile/alert?searchId=131&{T}>

{L(11)}

++NEU++ 1-Zimmer-Mietwohnung mit Balkon und
Duschbad
{L(11)}

40,5 m² 1 Zimmer
{L(11)}

€ 1.099,-
{L(11)}

1120 Wien, 12. Bezirk, Meidling
{L(11)}

{L(12)}

Frauen-WG ab Februar
{L(12)}

60 m²
{L(12)}

€ 350,-
{L(12)}

6850 Dornbirn, Dornbirn
{L(12)}

Alle 2 Anzeigen ansehen
"""
LINE = "-------------------------------------------------"
IM = f"""Gute Nachrichten

Wien B

{LINE}

Provisionsfrei
Schöne Wohnung - Terrasse

€ 1.350,-

1090 Wien,Alsergrund / 55,77m² / 2,5 Zimmer

#Balkon #hell

https://www.immmo.at/detail/77?c=3&utm_source=suchagent

.............................................

Alle Ergebnisse auf immmo.at anzeigen:
https://www.immmo.at/suche/X
"""


def test_mails():
    items = read_mails([
        {"subject": "x", "from": "no-reply@agent.willhaben.at", "date": "2026-12-30T05:00:00.000Z", "text": WH.replace("\n", "\r\n"), "images": {"11": "https://c/11.jpg"}},
        {"subject": "x", "from": "mailrobot@immmo.at", "date": "2026-12-29T05:00:00.000Z", "text": IM, "images": {}},
        {"subject": "x", "from": "mailrobot@immmo.at", "date": "2026-12-30T05:00:00.000Z", "text": IM, "images": {}},
        {"subject": "Bitte bestätigen Sie", "from": "info@laendleimmo.at", "date": "2026-12-29T05:00:00.000Z", "text": "", "images": {}}])
    by = {i["id"]: i for i in items}
    assert set(by) == {"willhaben:11", "willhaben:12", "IMMMO:77"}
    a = by["willhaben:11"]
    assert a["title"] == "++NEU++ 1-Zimmer-Mietwohnung mit Balkon und Duschbad" and a["image"] == "https://c/11.jpg"
    assert (a["rent"], a["m2"], a["rooms"], a["zip"], a["city"]) == (1099, 40.5, 1, "1120", "Wien")
    b = by["willhaben:12"]
    assert (b["zip"], b["city"], b["rent"], b["m2"], b["rooms"]) == ("6850", "Dornbirn", 350, 60, None)
    c = by["IMMMO:77"]
    assert (c["title"], c["rent"], c["m2"], c["rooms"], c["zip"]) == ("Schöne Wohnung - Terrasse", 1350, 55.77, 2.5, "1090")
    assert c["tags"] == ["Balkon", "hell"] and c["mailed"].startswith("2026-12-29")
    now = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)
    assert evaluate({**c, "first_seen": c["mailed"]}, now)["excluded"] is None
    assert evaluate(b, now)["excluded"] == "WG"


def LI(ad, title, price, *orte):
    spans = "<span>,&nbsp;</span>".join(f"<span>{o}</span>" for o in orte)
    a = f'<a href="http://url9402.laendleimmo.at/ls/click?upn={ad}"'
    return f"""<table class="row"><tbody><tr><th class="wrapper-image small-12"><table><tr><th>{a}><img
      src="https://www.laendleimmo.at/ad-image/{ad}/m" alt="{title}" class="sa-image"></a></th></tr></table></th>
      <th class="description-right"><table><tr><th><table class="row"><tbody><tr><table><tr><th><h2>{a} class="title"><span><b>{title}</b></span></a></h2></th></tr></table></tr></tbody></table>
      <table class="row"><tbody><tr><h2><p class="title"><b>
         {price}
      </b></p></h2></tr></tbody></table>
      <table><tr><th><h2><p class="title">{spans}</p></h2></th></tr></table></th></tr></table></th></tr></tbody></table>"""


def test_laendleimmo():
    html = (LI(1, "Schöne 2-Zimmer Wohnung", "€1,250", "Vorarlberg", "Bludenz", "Bludenz")
            + LI(2, "Helle 3-Zimmer-Wohnung, 70 m²", "€980", "Vorarlberg", "Feldkirch", "Rankweil")
            + LI(3, "Wohnung in Egg", "€1,099.50", "Vorarlberg", "Bregenz", "Egg"))
    items = read_mails([{"subject": "Neue Ergebnisse", "from": "info@laendleimmo.at", "date": "2026-12-30T16:00:00.000Z",
                         "text": "", "html": "<div>" + html + "</div>", "images": {}}])
    now = datetime(2026, 12, 30, 17, tzinfo=timezone.utc)
    assert [(i["rent"], i["zip"], i["city"], i["m2"]) for i in items] == [
        (1250, "", "Bludenz", None), (980, "6830", "Rankweil", 70), (1099.5, "", "Egg", None)]
    assert items[1]["url"].endswith("upn=2") and items[1]["image"].endswith("/2/m")
    assert [evaluate(i, now)["excluded"] for i in items] == ["Ort unbekannt", None, "Ort unbekannt"]
