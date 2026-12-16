# Anytype für Home Assistant

Macht deine Anytype-Spaces über Home Assistant für KI-Assistenten nutzbar, zum Beispiel für Claude über den MCP-Server von Home Assistant. Das funktioniert von überall (über Nabu Casa), auch wenn dein Rechner aus ist.

Das Repo enthält zwei Teile:

| Teil | Was es tut |
|---|---|
| **Add-on „Anytype“** (`anytype/`) | Lässt die offizielle [anytype-cli](https://github.com/anyproto/anytype-cli) ohne Oberfläche laufen. Ein eigenes Bot-Konto tritt deinen Spaces bei und synchronisiert sie wie ein weiteres Gerät. |
| **Integration „Anytype Bridge“** (`custom_components/anytype_bridge/`) | Meldet Anytype als LLM-API „Anytype“ in Home Assistant an. Mit der Einstellung „All LLM APIs“ erscheinen die Tools automatisch im MCP-Server von Home Assistant. |

```
Claude ──MCP──► Home Assistant (Nabu Casa, HA-Login)
                  └─ LLM-API „Anytype“ (Benutzerprüfung + Tool-Freigabeliste)
                       └─ internes HA-Netz ──► Add-on „Anytype“ (/mcp/full, API-Key)
                                                  └─ Anytype-Sync (Ende-zu-Ende verschlüsselt)
```

## Einrichtung

1. **Add-on-Quelle hinzufügen:** *Einstellungen → Apps → App-Store → ⋮ → Repositorys*. Dort `https://github.com/christi1705/ha-anytype` eintragen.
2. **Add-on „Anytype“ installieren und starten.** Im Log steht danach „Bot-Konto angelegt“ und „API-Key erzeugt“.
3. **Den Bot in einen Space einladen:** In der Anytype-App den Space öffnen, *Teilen → Einladungslink* wählen und Editor-Rechte vergeben. Den Link in den Add-on-Optionen unter `invite_links` eintragen und das Add-on neu starten. Wenn der Link eine Bestätigung verlangt, nimmst du die Anfrage von „Claude HA Bot“ in der Anytype-App an. Das Add-on prüft alle zwei Minuten, ob der Beitritt geklappt hat.
4. **Integration installieren:** Im Marketplace dieses Repo als benutzerdefiniertes Repository mit der Kategorie *Integration* hinzufügen, „Anytype Bridge“ installieren und Home Assistant neu starten.
5. **Bestätigen:** Unter *Einstellungen → Geräte & Dienste* erscheint „Anytype“ als gefunden. Auf *Konfigurieren* klicken.
6. **Optional, Zugriff festlegen:** In den Optionen der Integration wählst du die Benutzer, die Anytype nutzen dürfen. Ist das Feld leer, gilt der Zugriff für alle Administratoren.

Danach sieht Claude im Home-Assistant-Connector zwei neue Tools: `anytype_search_tools` und `anytype_call_tool`.

## Sicherheit

- **Kein offener Port:** Das Add-on veröffentlicht keinen Port und hat keine Ingress-Seite. Die API ist nur im internen HA-Netz erreichbar, verlangt einen API-Key und nimmt nur Anfragen an den Hostnamen des Add-ons an.
- **Nur freigegebene Benutzer:** Nur die gewählten Benutzer haben Zugriff, ohne Auswahl nur Administratoren. Anfragen ohne Benutzer, etwa von Sprachsatelliten, lehnt die Integration immer ab. Benutzer und Freigabe werden bei jedem Aufruf neu geprüft.
- **Freigabeliste statt Sperrliste:** Lesen ist erlaubt, wenn der Server ein Tool als lesend markiert. Bei den Schreibaktionen sind standardmäßig nur diese erlaubt: Objekte anlegen, bearbeiten und wiederherstellen, Sammlungen und Abfragen anlegen und Chats als gelesen markieren. Schreib-Tools, die spätere Anytype-Versionen neu einführen, bleiben gesperrt, bis sie in `policy.py` stehen.
- **Per Option zuschaltbar:** Änderungen an Typen, Eigenschaften, Vorlagen und Widgets sowie das Löschen. Beides ist standardmäßig aus.
- **Nie verfügbar:**
  - Veröffentlichen im Web (`publish_object`).
  - Dateien von URLs laden (`upload_file`), weil der Server damit Adressen im Heimnetz abrufen könnte.
  - Spaces anlegen oder ändern.
  - API-Keys erzeugen.
  - Chat-Nachrichten und Kommentare schreiben, ändern oder löschen.
- **Nur vom eigenen Add-on:** Verbindungsdaten nimmt die Integration nur von dem Add-on an, mit dem sie eingerichtet wurde. Manuell eingerichtete Einträge ändert eine Übergabe nie.
- **Wechsel auf read_only:** Der vorherige Schreib-Key wird in Anytype widerrufen und gelöscht.
- **Eigene Bot-Rechte:** Der Bot sieht nur Spaces, in die du ihn eingeladen hast. Laut anytype-cli kann ein API-Key nur Objekte löschen, die unter seinem eigenen Namen angelegt wurden. Den Zugriff entziehst du jederzeit, indem du den Bot in Anytype aus dem Space entfernst.
- **Geheimnisse:** Konto-Schlüssel, API-Key und Einladungslinks erscheinen nie im Log. Sie liegen mit Rechten 0600 unter `/data` und sind damit Teil der HA-Backups. Speichere Backups deshalb nur verschlüsselt.
- **Wenig Fremdcode:** Im Add-on läuft nur die anytype-cli, in fester Version und mit Prüfsumme. Die Integration braucht keine zusätzlichen Python-Pakete.

## Restrisiko: Anweisungen in Inhalten

Steht der MCP-Server von Home Assistant auf „All LLM APIs“, landen Anytype-Inhalte im selben Kontext wie die Steuer-Tools von Home Assistant. Ein Text in Anytype, etwa in einem Web-Clip oder einem geteilten Space, könnte versuchen, die KI zu einer Aktion zu verleiten. Die Integration weist die KI ausdrücklich an, Anytype-Inhalte nur als Daten zu behandeln. Eine harte Grenze ist das aber nicht. Deshalb:

- Lade den Bot nur in Spaces ein, deren Inhalte von dir stammen.
- Gib Schlösser, Alarmanlage und ähnliche Entitäten nicht für Assist frei. Alternativ stellst du den MCP-Server so ein, dass er nicht „All LLM APIs“ bereitstellt.
- `patch_object` kann Inhalte überschreiben. Frühere Fassungen holst du über die Versionshistorie von Anytype zurück.

## Tests

```bash
pip install homeassistant==2026.12.2 mcp==2.3.0 aiohttp_sse==2.2.0 hassil==3.13.1 \
  home-assistant-intents==2026.12.1 gazetteer-matcher==1.1.0 pytest pytest-asyncio
pytest tests
```
