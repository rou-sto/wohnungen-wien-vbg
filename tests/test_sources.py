"""Prüft Sperren-Erkennung, Teilausfälle und Parser an kleinen, selbst gebauten Seiten im Aufbau der Portale."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
import sources
from core import Blocked, blocked_reason
from scrape import read_source
from score import evaluate
from datetime import datetime, timezone

NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)


class Fake:
    def __init__(self, html):
        self.html, self.urls = html, []

    def get(self, url):
        self.urls.append(url)
        return NS(text=self.html)


def test_blocked():
    r = lambda code=200, text="x", **h: NS(status_code=code, text=text, headers={k.replace("_", "-"): v for k, v in h.items()})
    assert blocked_reason(r()) is None
    assert blocked_reason(r(202, "")) and blocked_reason(r(403)) and blocked_reason(r(text="captcha"))
    assert blocked_reason(r(x_amzn_waf_action="challenge")) and blocked_reason(r(cf_mitigated="challenge"))


def test_partial_failure_keeps_items():
    def fn(f, place):
        if place == "kaputt":
            raise ValueError("x")
        if place == "zu":
            raise Blocked("HTTP 403")
        return [{"id": place}]
    got = read_source(None, "t", [(fn, "a"), (fn, "kaputt"), (fn, "b"), (fn, "zu"), (fn, "c")])
    assert [g["id"] for g in got] == ["a", "b"]


def test_immobilo():
    card = """<p>1 Ergebnis</p><div class="js-serp-item"><button class="js-bookmark-btn" data-id="7" data-url="/x/7"
      data-title="Helle Wohnung" data-address="6850 Dornbirn" data-price="1.250,50" data-space="62,5" data-rooms="1.5"></button>
      <div class="col-image"><img src="data:image/gif;base64,x" data-src="//cdn.example.org/7.jpg"></div>
      <a itemprop="clickout" href="https://portal-a.example/7">Portal A</a><div class="card-body">Kaltmiete zzgl. NK</div></div>"""
    f = Fake(card)
    (it,) = sources.immobilo(f, "vorarlberg")
    assert (it["zip"], it["rent"], it["m2"], it["rooms"], it["origin"]) == ("6850", 1250.5, 62.5, 1.5, "Portal A")
    assert it["url"] == "https://portal-a.example/7"
    assert it["image"] == "https://cdn.example.org/7.jpg"
    assert len(f.urls) == 1 and "pt=1500&sf=40" in f.urls[0]
    assert "Preis ohne Nebenkosten" in evaluate(it, NOW)["warnings"]


def test_dibeo_price_zero_means_unknown():
    st = {"a": {"u": "/realEstate/list", "b": {"last": True, "content": [
        {"id": 1, "title": "T", "location": {"zip": 1070, "municipality": "Wien"}, "minPrice": 0, "minArea": 50, "minRoomsCount": 2}]}}}
    (it,) = sources.dibeo(Fake(f'<script id="ng-state" type="application/json">{json.dumps(st)}</script>'), "wie")
    assert it["rent"] is None and it["zip"] == "1070" and evaluate(it, NOW)["excluded"] == "Preis fehlt"


def test_all_districts_covered():
    assert len(sources.SOURCES["immobilo"]) == 1 + 17 + 2


def test_house_kind():
    assert sources.immobilo_haus(Fake("<p>0 Ergebnisse</p>"), "wien") == []


def test_images():
    from bs4 import BeautifulSoup
    from images import bild_dibeo, bild_wohnnet
    assert bild_dibeo({"images": [{"domain": "https://a.example", "path": "p", "title": "t"}]}) == "https://a.example/p/small-webp/t.webp"
    assert bild_dibeo({}) is None
    s = BeautifulSoup('<div class="realty-image"><img src="/img/placeholder.png"></div>', "lxml")
    assert bild_wohnnet(s) is None


def test_galleries(monkeypatch):
    import scrape
    from gallery import galerie_wohnnet
    html = '<script type="application/ld+json">{"a": {"image": ["https://a.example/1.jpg", "http://a.example/2.jpg", "https://a.example/agency-logo.png"]}}</script>'
    assert galerie_wohnnet(html) == ["https://a.example/1.jpg", "https://a.example/2.jpg"]

    class F(Fake):
        def get(self, url):
            if "zu" in url:
                raise Blocked("HTTP 403")
            if "weg" in url:
                raise ValueError("404")
            return super().get(url)
    f = F(html)
    R = lambda *p: {"pages": list(p)}
    rs = [R(("immobilo", "immobilo:1", "u"), ("wohnnet", "wohnnet:1", "https://w/1")), R(("wohnnet", "wohnnet:2", "https://w/2")),
          R(("immobilo", "immobilo:3", "u")), R(("wohnnet", "wohnnet:4", "https://w/weg")), R(("dibeo", "dibeo:5", "https://d/zu")),
          R(("dibeo", "dibeo:6", "https://d/6"))]
    scrape.add_galleries(f, rs, {"wohnnet:2": ["https://alt/2.jpg"]})
    assert len(rs[0]["images"]) == 2 and rs[0]["gid"] == "wohnnet:1"
    assert rs[1]["images"] == ["https://alt/2.jpg"] and f.urls == ["https://w/1"]
    assert all("images" not in r for r in rs[2:])
