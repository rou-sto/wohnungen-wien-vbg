"""Prüft die Lage-Angaben an kleinen, selbst gebauten Seiten im Aufbau der Portale."""
import sys
from pathlib import Path

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
import scrape
from config import VBG_PLZ, WIEN_PLZ
from lage import PLZ_MITTE, beste, lage_dibeo, lage_genossenschaften, lage_immobilo
from test_sources import Fake


def karte(ll, pin=""):
    return BeautifulSoup(f'<div data-lat-lng="{ll}" data-show-pin="{pin}"></div>', "lxml").div


def test_every_zip_has_a_centre():
    assert set(PLZ_MITTE) == set(WIEN_PLZ) | set(VBG_PLZ)


def test_immobilo():
    assert lage_immobilo(karte("48.19,16.4"), "1030 Wien") == [48.19, 16.4, "gegend"]
    assert lage_immobilo(karte("48.2028912,16.33782", "1"), "Neubaugürtel 44, 1070 Wien") == [48.20289, 16.33782, "genau"]
    # Stecknadel ohne Straße ist nur ein Mittelpunkt
    assert lage_immobilo(karte("48.152808,16.384077", "1"), "1100 Wien") == [48.15, 16.38, "gegend"]
    assert lage_immobilo(karte(""), "1100 Wien") is None and lage_immobilo(karte("0,0"), "") is None


def test_detail_pages():
    d = '{"geo":{"@type":"GeoCoordinates","latitude":48.217216,"longitude":16.308832},"streetAddress":%s}'
    assert lage_dibeo(d % '"Odoakergasse"') == [48.21722, 16.30883, "genau"]
    assert lage_dibeo(d % "null") == [48.22, 16.31, "gegend"] and lage_dibeo("x") is None
    g = '<script type="application/ld+json">{"address":{"streetAddress":"%s"},"geo":{"latitude":"48.1694056","longitude":"16.3129792"}}</script>'
    assert lage_genossenschaften(g % "Top 15, Belghofergasse 43, 1120 Wien")[2] == "genau"
    assert lage_genossenschaften(g % "1120 Wien")[2] == "gegend"


def test_best():
    a, g = [48.2, 16.35, "gegend"], [48.2023, 16.34043, "genau"]
    assert beste("1070", a, None, g) == g and beste("1070", None, []) == [48.202, 16.348, "plz"]
    assert beste("1070", [47.4, 9.7, "genau"])[2] == "plz"      # unglaubwürdig weit weg
    assert beste("9999") is None


def test_place_is_fetched_once():
    html = ('<script id="ng-state" type="application/json">{}</script>{"@type":"GeoCoordinates","latitude":48.2172,"longitude":16.3088}'
            '"streetAddress":"Odoakergasse"')
    page, new = [("wohnnet", "wohnnet:1", "https://w/1"), ("dibeo", "dibeo:1", "https://d/1")], lambda: [{"pages": list(page)}]
    f, r = Fake(html), new()
    scrape.add_galleries(f, r, {"wohnnet:1": ["https://alt/1.jpg"]})      # Fotos bekannt, Lage noch nicht
    assert f.urls == ["https://d/1"] and r[0]["gid"] == "dibeo:1" and r[0]["pgeo"][2] == "genau"
    f2, r2 = Fake(html), new()
    scrape.add_galleries(f2, r2, {"dibeo:1": []}, {"dibeo:1": r[0]["pgeo"]})
    assert f2.urls == [] and r2[0]["pgeo"] == r[0]["pgeo"]
