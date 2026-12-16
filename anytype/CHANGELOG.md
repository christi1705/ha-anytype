# Changelog

## 0.2.0

- Beim Wechsel zwischen `read_only: true` und `false` wird der Key des anderen Modus in Anytype widerrufen und gelöscht.
- Fehlgeschlagene Übergaben an Home Assistant werden alle 2 Minuten wiederholt.
- Ein `bot_name`, der mit „-“ beginnt, wird abgelehnt und kann nicht als Option gelesen werden.
- Kein Hinweis auf fehlende Einladungslinks mehr, wenn der Bot schon beigetreten ist und die Links entfernt wurden.

## 0.1.1

- Nach einem Neustart wartet das Add-on, bis das Bot-Konto angemeldet ist, bevor es Spaces beitritt (behebt `account_mismatch`).
- Vorübergehende Fehler beim Beitritt werden alle 2 Minuten wiederholt.

## 0.1.0

- Erste Version: anytype-cli v0.5.4, Bot-Konto, Beitritt per Einladungslink, API-Key, Übergabe an die Integration „Anytype Bridge“.
