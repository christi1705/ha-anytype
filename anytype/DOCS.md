# Anytype

Lässt Anytype ohne Oberfläche laufen ([anytype-cli](https://github.com/anyproto/anytype-cli)). Zusammen mit der Integration „Anytype Bridge“ können KI-Assistenten über Home Assistant auf deine Anytype-Spaces zugreifen.

## Optionen

| Option | Bedeutung |
|---|---|
| `bot_name` | Name des Bot-Kontos, so wie er in deinen Spaces erscheint. Er wird nur beim ersten Start verwendet. |
| `invite_links` | Einladungslinks der Spaces, denen der Bot beitreten soll (in Anytype: *Space → Teilen*). |
| `read_only` | `true` erzeugt einen API-Key, der nur lesen darf. Der vorherige Schreib-Key wird dabei widerrufen. |
| `prefer_tcp` | `true`, wenn die Synchronisierung hängt, weil dein Netz UDP blockiert. |

## Ablauf beim Start

1. Beim ersten Start wird ein Bot-Konto angelegt. Seine Zugangsdaten liegen nur in `/data`.
2. Danach wird ein API-Key erzeugt.
3. Der Bot tritt den Spaces aus `invite_links` bei. Wartet ein Beitritt auf deine Bestätigung, steht das im Log, und das Add-on prüft alle zwei Minuten erneut.
4. Zum Schluss übergibt das Add-on Adresse und API-Key an Home Assistant. Die Integration „Anytype Bridge“ wird dabei automatisch gefunden.

## Sicherheit

- **Einladungslinks entfernen:** Ist der Bot einem Space beigetreten, lösch den Link aus `invite_links` und widerrufe ihn in Anytype. Sonst bleibt er in den Optionen und Backups gespeichert.
- **Nur eigene Spaces:** Lade den Bot nur in Spaces ein, deren Inhalte von dir stammen. Inhalte anderer (geteilte Spaces, Web-Clips) könnten versteckte Anweisungen an die KI enthalten.

- Das Add-on hat keinen offenen Port. Die API ist nur im internen Home-Assistant-Netz erreichbar und verlangt den API-Key.
- Geheimnisse erscheinen nie im Log.
- Wenn du den Bot in Anytype aus einem Space entfernst, verliert er sofort den Zugriff.

## Daten und Backup

Konto, synchronisierte Daten und API-Key liegen in `/data` und sind in den Home-Assistant-Backups enthalten. Speichere Backups deshalb nur verschlüsselt.
