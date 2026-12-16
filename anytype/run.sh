#!/bin/sh
# Startet Anytype headless und richtet beim ersten Start alles ein:
# Bot-Konto, Beitritt zu den Spaces per Einladungslink, API-Key und die
# Übergabe an die Home-Assistant-Integration 'Anytype Bridge'.
#
# Geheimnisse (Konto-Schlüssel, API-Key, Einladungslinks) werden nie ins Log
# geschrieben und liegen nur mit Rechten 0600 unter /data.
set -u
umask 077

OPTS=/data/options.json
STATE=/data/bridge
PORT=31012
LISTEN="0.0.0.0:${PORT}"
HOST="$(hostname)"

log() { echo "[anytype] $*"; }
opt() { jq -r "$1" "$OPTS"; }

BOT_NAME="$(opt '.bot_name')"
READ_ONLY="$(opt '.read_only')"

export HOME=/data
# Ohne Schlüsselbund im Container: Zugangsdaten als private Dateien speichern.
export ANYTYPE_CLI_CREDENTIAL_BACKEND=private_file
if [ "$(opt '.prefer_tcp')" = "true" ]; then
  export ANYTYPE_PREFER_TCP=true
else
  export ANYTYPE_PREFER_TCP=false
fi
# Die API nimmt nur Anfragen an diesen Hostnamen an (Schutz vor DNS-Rebinding).
export ANYTYPE_API_ALLOWED_HOSTS="${HOST},${HOST}.local.hass.io"

mkdir -p "$STATE"

# --- Server starten ----------------------------------------------------------
anytype serve --quiet --listen-address "$LISTEN" &
SERVE_PID=$!

# shellcheck disable=SC2329  # wird über trap aufgerufen
shutdown() {
  log "Beende Anytype ..."
  rm -f "$STATE/.links"
  kill -TERM "$SERVE_PID" 2>/dev/null
  wait "$SERVE_PID" 2>/dev/null
  exit 0
}
trap shutdown TERM INT

i=0
until nc -z 127.0.0.1 31010 2>/dev/null; do
  i=$((i + 1))
  if ! kill -0 "$SERVE_PID" 2>/dev/null; then
    log "FEHLER: Anytype-Server ist beim Start abgestürzt."
    exit 1
  fi
  if [ "$i" -gt 120 ]; then
    log "FEHLER: Anytype-Server antwortet nach 2 Minuten nicht."
    exit 1
  fi
  sleep 1
done
log "Anytype-Server läuft."

# Führt einen anytype-Befehl im JSON-Modus aus. Ergebnis in OUT, Exit-Code in RC.
run_json() {
  OUT="$("$@" 2>/dev/null)"
  RC=$?
}

# Gibt Fehlercode und Hinweis aus (enthält laut anytype-cli nie Geheimnisse).
report() {
  code="$(printf '%s' "$OUT" | jq -r '.error.code // .state // "unbekannt"' 2>/dev/null)"
  hint="$(printf '%s' "$OUT" | jq -r '.next_action // ""' 2>/dev/null)"
  log "$1 (Code: ${code:-unbekannt}, Exit: $RC) ${hint}"
}

# --- 1. Bot-Konto ------------------------------------------------------------
ACC="$(cat "$STATE/account_id" 2>/dev/null || true)"
if [ -z "$ACC" ]; then
  log "Lege Bot-Konto '${BOT_NAME}' an (nur beim ersten Start) ..."
  # "--" beendet die Optionen: ein Name, der mit "-" beginnt, bleibt ein Name.
  run_json anytype auth create --json --expect-account none \
    --operation-id ha-bridge-account --listen-address "$LISTEN" -- "$BOT_NAME"
  ACC="$(printf '%s' "$OUT" | jq -r '.result.account.id // .result.account_id // empty' 2>/dev/null)"
  if [ "$RC" -ne 0 ] || [ -z "$ACC" ]; then
    report "FEHLER: Bot-Konto konnte nicht angelegt werden."
    sleep 30
    exit 1
  fi
  printf '%s' "$ACC" > "$STATE/account_id"
  log "Bot-Konto angelegt. Konto-ID: ${ACC}"
fi

# Nach einem Neustart meldet der Server das Konto erst nach dem automatischen
# Login an. Vorher lehnt die anytype-cli Befehle mit „account_mismatch“ ab.
i=0
until anytype auth status --json 2>/dev/null \
    | jq -e --arg acc "$ACC" '.result.account.id == $acc and .result.account.observation == "live"' > /dev/null 2>&1; do
  i=$((i + 1))
  if ! kill -0 "$SERVE_PID" 2>/dev/null; then
    log "FEHLER: Anytype-Server wurde beendet."
    exit 1
  fi
  if [ "$i" -gt 90 ]; then
    log "FEHLER: Bot-Konto ist nach 3 Minuten noch nicht angemeldet."
    exit 1
  fi
  sleep 2
done
log "Bot-Konto angemeldet."

# --- 2. API-Key ----------------------------------------------------------------
KEY_NAME="Claude HA Bridge"
if [ "$READ_ONLY" = "true" ]; then
  MODE=ro; PERM=--read-only; OTHER=rw; OTHER_PERMISSION="read_write"
else
  MODE=rw; PERM=--read-write; OTHER=ro; OTHER_PERMISSION="read"
fi
KEYFILE="$STATE/api_key_${MODE}"
if [ ! -s "$KEYFILE" ]; then
  # Eine Operations-ID je erzeugtem Key. Sie wird vor dem Aufruf gespeichert,
  # damit ein abgebrochener Aufruf beim nächsten Start fortgesetzt statt
  # doppelt ausgeführt wird.
  OPFILE="$STATE/key_op_${MODE}"
  [ -s "$OPFILE" ] || printf 'ha-bridge-key-%s-%s' "$MODE" "$(date +%s)" > "$OPFILE"
  log "Erzeuge API-Key (${MODE}) ..."
  run_json anytype auth apikey create --json --expect-account "$ACC" \
    --operation-id "$(cat "$OPFILE")" --all-spaces "$PERM" --include-secret -- "$KEY_NAME"
  if [ "$RC" -ne 0 ] || ! printf '%s' "$OUT" | jq -er '.result.api_key // empty' > "$KEYFILE.tmp" 2>/dev/null; then
    rm -f "$KEYFILE.tmp"
    OUT="$(printf '%s' "$OUT" | jq 'del(.result.api_key)' 2>/dev/null)"
    report "FEHLER: API-Key konnte nicht erzeugt werden."
    sleep 30
    exit 1
  fi
  OUT=""
  # jq hängt einen Zeilenumbruch an, der nicht zum Key gehört.
  tr -d '\n' < "$KEYFILE.tmp" > "$KEYFILE" && rm -f "$KEYFILE.tmp"
  log "API-Key erzeugt."
fi

# Keys des anderen Modus widerrufen, z. B. den Schreib-Key nach dem Wechsel
# auf read_only. Sonst bliebe er gültig und läge weiter im Backup.
run_json anytype auth apikey list --json --expect-account "$ACC"
if [ "$RC" -eq 0 ]; then
  printf '%s' "$OUT" | jq -r --arg name "$KEY_NAME" --arg perm "$OTHER_PERMISSION" \
    '.result.credentials[]? | select(.application_name == $name and .grant.permission == $perm) | .credential_id' \
    > "$STATE/.revoke"
  while IFS= read -r cred; do
    [ -z "$cred" ] && continue
    op="ha-bridge-revoke-$(printf '%s' "$cred" | tr -cd 'A-Za-z0-9' | cut -c1-40)"
    run_json anytype auth apikey revoke --json --expect-account "$ACC" --operation-id "$op" -- "$cred"
    if [ "$RC" -eq 0 ]; then
      log "Alten API-Key (${OTHER}) widerrufen."
    else
      report "WARNUNG: Alter API-Key (${OTHER}) konnte nicht widerrufen werden."
    fi
  done < "$STATE/.revoke"
  rm -f "$STATE/.revoke"
else
  report "WARNUNG: API-Keys konnten nicht geprüft werden."
fi
rm -f "$STATE/api_key_${OTHER}" "$STATE/key_op_${OTHER}"

# --- 3. Spaces beitreten -------------------------------------------------------
# Gibt 0 zurück, wenn noch Beitritte auf Bestätigung warten.
join_spaces() {
  pending=1
  links="$STATE/.links"
  jq -r '.invite_links[]? // empty' "$OPTS" > "$links"
  while IFS= read -r link; do
    [ -z "$link" ] && continue
    op="ha-join-$(printf '%s' "$link" | sha256sum | cut -c1-16)"
    [ -f "$STATE/joined_${op}" ] && continue
    OUT="$(printf '%s' "$link" | anytype space join --json --expect-account "$ACC" \
      --operation-id "$op" --invite-stdin 2>/dev/null)"
    RC=$?
    name="$(printf '%s' "$OUT" | jq -r '.result.space.name // .result.space.space.name // "?"' 2>/dev/null)"
    case "$RC" in
      0)
        touch "$STATE/joined_${op}"
        log "Space '${name}' beigetreten."
        ;;
      3)
        pending=0
        log "Beitritt zu '${name}' wartet auf Bestätigung: Bitte in der Anytype-App die Anfrage von '${BOT_NAME}' annehmen."
        ;;
      4)
        pending=0
        report "Beitritt vorübergehend nicht möglich, neuer Versuch in 2 Minuten."
        ;;
      *)
        report "Beitritt mit Einladungslink ${op} fehlgeschlagen."
        ;;
    esac
  done < "$links"
  rm -f "$links"
  return $pending
}

if [ "$(jq '.invite_links | length' "$OPTS")" -eq 0 ] && ! ls "$STATE"/joined_* > /dev/null 2>&1; then
  log "Noch keine Einladungslinks eingetragen. Erzeuge in Anytype einen Einladungslink für den Space und trage ihn in den Add-on-Optionen ein."
fi
join_spaces
JOIN_PENDING=$?

# --- 4. Übergabe an Home Assistant ---------------------------------------------
# Gibt 0 zurück, wenn die Übergabe geklappt hat.
send_discovery() {
  jq -n --arg host "$HOST" --argjson port "$PORT" --rawfile key "$KEYFILE" \
    --argjson ro "$( [ "$MODE" = ro ] && echo true || echo false )" \
    '{service: "anytype_bridge", config: {host: $host, port: $port, api_key: $key, read_only: $ro}}' \
    | curl -fsS -X POST \
        -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
        -H "Content-Type: application/json" \
        --data @- http://supervisor/discovery > /dev/null
}

if send_discovery; then
  DISCOVERY_DONE=1
  log "Verbindungsdaten an Home Assistant übergeben (Integration 'Anytype Bridge')."
else
  DISCOVERY_DONE=0
  log "WARNUNG: Übergabe an Home Assistant fehlgeschlagen, neuer Versuch in 2 Minuten."
fi

log "Bereit. API intern unter http://${HOST}:${PORT} (nur im Home-Assistant-Netz)."

# --- 5. Laufen lassen, offene Beitritte regelmäßig erneut prüfen ---------------
while kill -0 "$SERVE_PID" 2>/dev/null; do
  sleep 120 &
  wait $!
  if [ "$JOIN_PENDING" -eq 0 ]; then
    join_spaces
    JOIN_PENDING=$?
  fi
  if [ "$DISCOVERY_DONE" -eq 0 ] && send_discovery; then
    DISCOVERY_DONE=1
    log "Verbindungsdaten an Home Assistant übergeben."
  fi
done

log "FEHLER: Anytype-Server wurde beendet."
exit 1
