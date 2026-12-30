import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
from core import decrypt, encrypt
from score import evaluate, lease_years, rooms_from_text

NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)
BASE = {"title": "Helle Altbauwohnung", "zip": "1070", "rent": 1100, "m2": 62, "rooms": 2}


def ev(**kw):
    return evaluate({**BASE, **kw}, NOW)


def test_fits():
    r = ev()
    assert r["excluded"] is None and r["region"] == "Wien" and "Hohe Räume" in r["reasons"]


def test_hard_filters():
    for kw, why in [({"zip": "1130"}, "Ort passt nicht"), ({"zip": "6700"}, "Ort passt nicht"),
                    ({"zip": "6870"}, "Ort passt nicht"), ({"rent": 1501}, "zu teuer"), ({"m2": 39}, "zu klein"),
                    ({"title": "Tauschwohnung 1070"}, "Tauschwohnung"), ({"title": "WG-Zimmer hell"}, "WG"),
                    ({"title": "Suche Wohnung"}, "Gesuch"), ({"description": "befristet auf 2 Jahre"}, "zu kurz befristet")]:
        assert ev(**kw)["excluded"] == why, kw


def test_edges():
    assert ev(rent=1500)["excluded"] is None and ev(zip="6850")["region"] == "Vorarlberg"
    assert ev(title="WG-geeignete helle Wohnung")["excluded"] is None
    assert lease_years("Mietvertrag befristet auf 5 Jahre") == 5
    assert lease_years("36 Monate befristet") == 3


def test_answers_30_12():
    assert ev(title="Heller Bungalow im Erdgeschoss")["score"] > ev(title="Helle Wohnung im Erdgeschoss")["score"]
    r = ev(description="Ablöse 15.000 €")
    assert r["excluded"] is None and r["score"] < ev()["score"]
    assert ev(description="unmöbliert")["score"] > ev()["score"] > ev(description="voll möbliert")["score"]
    assert ev(available="2027-09-01")["score"] > ev(available="2027-01-15")["score"]
    assert ev(available="2027-01-15")["excluded"] is None
    assert ev(description="Nur mit Wohn-Ticket")["excluded"] == "nur mit Wohn-Ticket"
    assert ev(zip="6837")["excluded"] is None and ev(zip="6861")["excluded"] == "Ort passt nicht"


def test_big_rooms_rank_higher():
    assert ev(m2=44, rooms=1)["score"] > ev(m2=44, rooms=2)["score"]


def test_crypto():
    assert decrypt(encrypt({"ä": 1}, "x"), "x") == {"ä": 1}


def test_findings_from_real_run():
    ok = lambda **kw: ev(**kw)["excluded"] is None
    assert ok(description="Umbau auf zeitgemäßes Wohnen") and ev(description="Vermietung auf Zeit")["excluded"] == "Kurzzeitmiete"
    assert ok(description="Kellerabteil im Untergeschoß") and not ok(description="Wohnung im Untergeschoß")
    assert ok(title="2 Zimmer zu vermieten") and ev(title="Zimmer zu vermieten")["excluded"] == "WG"
    assert ok(description="ideal geeignet für Mitbewohner") and not ok(description="Mitbewohnerin gesucht")
    assert ok(origin="ImmobilienScout24.at") and ev(origin="housinganywhere.com")["excluded"] == "Kurzzeitmiete"
    assert not ok(description="Vergabe mit Wohnticket") and ok(description="Kein Wohn-Ticket nötig")
    assert "Erdgeschoss" in ev(description="liegt im Erdgeschoß")["warnings"]
    for t in ("Hochparterre", "Kellerabteil im EG"):
        assert "Erdgeschoss" not in ev(description=t)["warnings"], t


def test_features_from_real_run():
    plain = {"title": "Wohnung"}
    r = lambda t: ev(**plain, description=t)["reasons"]
    assert "Garten" not in r("Balkon, Terrasse oder Garten") and "Garten" in r("Balkon und Garten")
    assert "Hohe Räume" not in r("Raumhöhe 2,50 m") and "Hohe Räume" in r("Raumhöhe: ca. 3,20 m")
    assert "Viele Fenster" in r("große Fenster")
    assert "unmöbliert" not in r("Haben Sie nach einer unmöblierten Miete gesucht?")
    assert "evtl. dunkel" not in ev(description="hell und hofseitig")["warnings"]


def test_lease_and_rooms_text():
    assert lease_years("befristet auf 7 J") == 7 and lease_years("zweijährig befristet") == 2
    assert lease_years("Befristung: drei Jahre") == 3 and lease_years("befristet") is None
    assert "Befristung prüfen" in ev(description="Mietvertrag befristet")["warnings"]
    assert rooms_from_text("Helle 2,5-Zimmer-Wohnung") == 2.5 and rooms_from_text("Nett", "Zweizimmerwohnung") == 2
    assert rooms_from_text("Wohnung 1070 Wien", "2 Schlafzimmer") is None


def test_findings_second_run():
    assert ev(title="RESERVIERT: helle Wohnung")["excluded"] and ev(title="Wiener Wohnen Wohnung ab sofort")["excluded"]
    assert ev(title="Wohnung wird provisionsfrei vermietet von Privat")["excluded"] is None
    assert rooms_from_text("2- bis 4-Zimmer-Einheiten") is None and rooms_from_text("Projekt mit 2-4 Zimmer", "3 Zimmer") == 3
    assert rooms_from_text("4 Zimmer", m2=47) is None and rooms_from_text("3 Zimmer", m2=47) == 3
    assert ev(description="möbliertes Haus für 6 Monate zu vermieten")["excluded"] == "zu kurz befristet"
    assert ev(description="befristetes Mietverhältnis mit einjährigem Kündigungsverzicht")["excluded"] is None
    assert "ganzes Haus" not in ev(title="Wohnung in Dornbirn (Einfamilienhaus) 1. Stock")["reasons"]
    assert "ganzes Haus" in ev(title="Heller Bungalow mit Garten")["reasons"]
    assert not {"Balkon", "Garten"} & set(ev(description="Kein Balkon, kein Garten")["reasons"])
    for text in ("Wohnung 1070, 2 Zimmer", "Top 5 - 2 Zimmer", "Stiege 3, 2 Zimmer", "70 m², 2 Zimmer"):
        assert rooms_from_text(text) == 2, text


def test_shared_titles_from_mails():
    for t in ("Frauen-WG ab Februar", "Zimmer in 3er WG-Wohnung nähe U1"):
        assert ev(title=t)["excluded"] == "WG", t
    for t in ("Ideal für 3er-WG: helle Wohnung", "WG-geeignete Wohnung"):
        assert ev(title=t)["excluded"] is None, t
