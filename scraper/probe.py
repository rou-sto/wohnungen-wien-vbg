"""Abruftest: Kommt ein GitHub-Server an die Portale? Liest je Quelle nur die erste Seite und gibt Zahlen aus."""
from core import Fetcher
from scrape import read_source
from sources import SOURCES

if __name__ == "__main__":
    f = Fetcher()
    for name, parts in SOURCES.items():
        items = read_source(f, name, parts[:2], max_pages=1)
        full = sum(1 for i in items if i["zip"] and i["rent"] and i["m2"])
        print(f"{'OK  ' if full else 'LEER'} {name:18} {len(items):>4} gelesen, {full:>4} mit PLZ, Preis und Fläche")
