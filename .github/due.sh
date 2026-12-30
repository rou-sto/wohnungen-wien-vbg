#!/usr/bin/env bash
# Ist ein Lauf fällig? GitHub startet geplante Läufe oft verspätet oder gar nicht. Deshalb wird alle 20 Minuten
# kurz nachgesehen, und nur der erste Versuch nach 6, 12 und 18 Uhr (Wien) fragt wirklich die Portale ab.
# Aufruf: due.sh <letzter Stand, ISO oder leer> [jetzt]   Ausgabe: due=true|false und slot=<ISO>
set -euo pipefail
last=$(date -u -d "${1:-1970-01-01T00:00:00Z}" +%s)
now=$(date -u -d "${2:-now}" +%s)
export TZ=Europe/Vienna
today=$(date -d "@$now" +%F)
yesterday=$(date -d "$today 1 day ago" +%F)
for slot in "$today 18:00" "$today 12:00" "$today 06:00" "$yesterday 18:00"; do
  s=$(date -d "$slot" +%s)
  if [ "$s" -le "$now" ]; then break; fi
done
if [ "$last" -lt "$s" ]; then echo "due=true"; else echo "due=false"; fi
echo "slot=$(date -u -d "@$s" +%Y-%m-%dT%H:%M:%SZ)"
