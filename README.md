# wohnungen-wien-vbg

Private Wohnungssuche für Wien und Vorarlberg. Ein Skript liest dreimal täglich öffentliche Mietinserate,
filtert und bewertet sie nach den Vorgaben in `scraper/config.py` und zeigt sie auf einer kleinen Webseite.

- `scraper/`: Auslesen (`sources.py`), Filter und Punkte (`score.py`), Ablauf (`scrape.py`)
- `docs/`: die Seite. Sie wird mit den Daten in den Branch `gh-pages` gelegt.
- `google/`: Skript für das eigene Google-Konto, das nur Suchagenten-Mails weitergibt (Secret `MAIL_URL`, optional)
- `.github/workflows/`: `update.yml` (täglicher Lauf), `probe.yml` (kurzer Abruftest)

Die Daten sind verschlüsselt, das Passwort steht im Secret `DATA_PASSWORD`. Gespeichert
werden nur Eckdaten, der Link zum Originalinserat und die Adresse des Vorschaubilds, keine Bilder oder Texte.
Das Skript hält sich an robots.txt, fragt langsam ab
und überspringt Seiten, die automatische Abrufe ablehnen.
