"""Suchvorgaben (Stand 30.12.2026). Hier anpassen, wenn sich etwas ändert."""
from datetime import date

MAX_RENT = 1500            # oberste Grenze pro Monat inkl. Betriebskosten; warm (inkl. Heizung) ist auch ok
MIN_M2 = 40                # ab ca. 40 m², dann am besten ein großer Raum
MIN_ROOMS = 1
MIN_LEASE_YEARS = 3        # kürzer befristet fliegt raus, unbefristet gibt Pluspunkte
# Einzug: zweite Hälfte 2027, relativ flexibel. Kein Ausschluss, nur Punkte.
MOVE_IN_IDEAL = (date(2027, 7, 1), date(2027, 12, 31))
MOVE_IN_OK = (date(2027, 4, 1), date(2028, 3, 31))
# Portale, die nur auf Zeit oder zimmerweise vermieten (kommen über immobilo herein)
MID_TERM_ORIGINS = ("housinganywhere", "wunderflats")
ONE_OFF_SOFT = 10_000      # Ablöse bzw. Finanzierungsbeitrag: darüber Punktabzug, kein Ausschluss

WIEN_BEZIRKE = [*range(1, 13), *range(15, 20)]          # ohne 13, 14, 20-23
WIEN_PLZ = {f"1{b:02d}0": f"{b}. Bezirk" for b in WIEN_BEZIRKE}

# Bezirke Dornbirn, Feldkirch und Bregenz, ohne Bludenz und ohne Bregenzerwald.
# Wert = Name und Lage-Punkte (Dornbirn und Feldkirch bevorzugt).
VBG_PLZ = {
    "6850": ("Dornbirn", 10), "6854": ("Dornbirn", 10), "6857": ("Dornbirn", 10),
    "6845": ("Hohenems", 6), "6890": ("Lustenau", 6),
    "6800": ("Feldkirch", 10), "6805": ("Feldkirch", 10), "6808": ("Feldkirch", 10),
    "6811": ("Göfis", 5), "6812": ("Meiningen", 4), "6820": ("Frastanz", 4), "6822": ("Satteins", 2),
    "6824": ("Schlins", 2), "6830": ("Rankweil", 6), "6832": ("Sulz/Röthis", 4), "6833": ("Klaus", 4),
    "6834": ("Übersaxen", 1), "6835": ("Zwischenwasser", 3), "6836": ("Viktorsberg", 1), "6837": ("Weiler", 4),
    "6840": ("Götzis", 5), "6841": ("Mäder", 4), "6842": ("Koblach", 4), "6844": ("Altach", 4),
    "6858": ("Schwarzach", 4), "6900": ("Bregenz", 5), "6911": ("Lochau", 3), "6912": ("Hörbranz", 3),
    "6914": ("Hohenweiler", 1), "6921": ("Kennelbach", 4), "6922": ("Wolfurt", 4), "6923": ("Lauterach", 4),
    "6932": ("Langen b. Bregenz", 0), "6960": ("Buch", 2), "6971": ("Hard", 4), "6972": ("Fußach", 3),
    "6973": ("Höchst", 3), "6974": ("Gaißau", 2),
}
