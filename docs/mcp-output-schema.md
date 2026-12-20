# Spezifikation: Output-Schema für MCP-Tools (`api_mcp_tool.output_schema`)

Stand: 13.12.2026 · Status: **umgesetzt** (13.12.2026, siehe 12) · Repository: restapi (Core)

## 1. Problem

Ein MCP-Tool der restapi (`api_mcp_tool`) beschreibt heute nur seine Eingabe (`input_schema`). Was die Aktion in `params['output']` zurückgibt, ist nirgends beschrieben:

- **Das Modell muss das Ergebnis deuten.** `mcpservice.py` gibt das `output` als JSON-Text zurück. Welche Felder es gibt und was sie bedeuten (z. B. dass `id` die ID des neuen Alarms ist), erschließt das Modell aus den Daten.
- **Keine Prüfung des Ergebnisses.** Ändert eine Aktion ihr `output`, fällt das erst auf, wenn ein Client daran scheitert.
- **Kein Vertrag für spätere Aufrufer.** Ein KI-Agent in der restapi (siehe 9), der Aktionen als Werkzeuge nutzt, braucht dieselbe Beschreibung.

MCP sieht dafür das optionale `outputSchema` eines Tools vor. Hat ein Tool ein `outputSchema`, muss der Server das Ergebnis zusätzlich als `structuredContent` liefern, das zum Schema passt. Aus Kompatibilitätsgründen bleibt das JSON auch als Text in `content`.

## 2. Ziel

1. `api_mcp_tool` bekommt die Spalte `output_schema` (JSON Schema, optional).
2. `mcpservice.py` meldet bei Tools mit gefülltem `output_schema` ein `outputSchema` in `tools/list` und liefert bei `tools/call` zusätzlich `structuredContent`.
3. **Tools ohne `output_schema` verhalten sich unverändert.**

## 3. Abgrenzung

- **Keine Pflicht:** `output_schema` bleibt optional. Es wird nach und nach für die Tools gepflegt, bei denen es sich lohnt.
- **Kein Ersatz für Prüfungen im Plugin:** Die Aktion ist auch ohne MCP erreichbar (`/v1.0/action/<action>`, eigene Endpunkte, `api.action.call`). Eingaben prüft sie weiter selbst (siehe [plugins.md](plugins.md), „Eingaben prüfen“).
- **Keine Änderung an Aktionen:** `params['output']` bleibt, wie es ist. Das Schema beschreibt es nur.
- **Kein Output-Schema für Aktionen ohne MCP-Tool.** Das ist ein eigenes Thema (siehe 10.3).

## 4. Datenbank

### 4.1 Spalte

```sql
ALTER TABLE api_mcp_tool
  ADD COLUMN IF NOT EXISTS output_schema LONGTEXT NULL AFTER input_schema;
```

- **Typ wie `input_schema`:** Vor dem Einbau mit `SHOW COLUMNS FROM api_mcp_tool LIKE 'input_schema';` prüfen und denselben Typ verwenden.
- **`NULL` erlaubt:** `NULL` oder leerer Text bedeutet „kein Output-Schema“.
- **Mehrfach ausführbar** dank `ADD COLUMN IF NOT EXISTS`.

### 4.2 Install und Update

- Das `ALTER TABLE` kommt in das Install- bzw. Update-Skript unter `install/db/`, an die Stelle, an der `api_mcp_tool` angelegt wird.
- Danach `tools/metadata.py` (legt das Feld in `api_table_field` an und baut `shared/model.py` neu) und `tools/services.sh restart`.
- Im UI erscheint das Feld wie `input_schema` als mehrzeiliges Feld (`multiline`).

### 4.3 Lösungen

Lösungen, die eigene MCP-Tools in `install.sql` anlegen, können `output_schema` mitliefern. Die Spalte steht erst ab der Core-Version mit dieser Änderung zur Verfügung. Ein `install.sql`, das sie verwendet, setzt diese Version voraus.

## 5. Inhalt von `output_schema`

JSON Schema (Draft 2020-12, wie in MCP vorgesehen) für das `output` der Aktion.

Beispiel für ein Tool auf `api_create_alert`:

```json
{
  "type": "object",
  "properties": {
    "id": {"type": "integer", "description": "ID des angelegten Alarms"}
  },
  "required": ["id"]
}
```

Regeln:

- **Wurzel ist ein Objekt** (`"type": "object"`). `params['output']` ist immer ein Objekt. Ältere MCP-Clients akzeptieren nur Objekte.
- **Typen wie `json_serial`:** Das `output` wird mit `json_serial` serialisiert (siehe [plugin-api.md](plugin-api.md), MCP-Server). Datum und Zeit sind deshalb `"type": "string"` (ISO 8601, optional `"format": "date-time"`), `Decimal` ist ebenfalls `"type": "string"`, nicht `number`.
- **Beschreibungen nutzen:** `description` an den Feldern ist für das Modell gedacht. Kurz sagen, was das Feld bedeutet und in welcher Einheit.
- **Nicht zu eng:** `additionalProperties` nur auf `false` setzen, wenn die Aktion wirklich nichts anderes liefert. Ein späteres zusätzliches Feld würde sonst jeden Aufruf brechen.
- **Ungültiges JSON** in der Spalte ist ein Konfigurationsfehler (siehe 6.3).

## 6. `mcpservice.py`

### 6.1 `tools/list`

- Ist `output_schema` gefüllt, wird es als `outputSchema` des Tools gemeldet.
- Ist es leer oder `NULL`, fehlt `outputSchema` wie bisher.

### 6.2 `tools/call`

Bei einem Tool mit `output_schema` und erfolgreichem Aufruf:

- `structuredContent`: das `output` der Aktion als JSON-Objekt (serialisiert mit `json_serial`, danach wieder geparst, damit Datum und `Decimal` als Text ankommen).
- `content`: wie bisher das `output` als JSON-Text.

Bei Tools ohne `output_schema` ändert sich nichts.

Bei einem Fehler (`isError`) gibt es kein `structuredContent`. Die Fehlermeldung bleibt wie bisher (`_error_text`, nur der Text aus `message`).

### 6.3 Prüfung

- **Schema beim Laden:** Lässt sich `output_schema` nicht als JSON lesen oder ist es kein gültiges JSON Schema, wird das Tool **ohne** `outputSchema` gemeldet, und es gibt eine Warnung im Log. Das Tool bleibt nutzbar.
- **Ergebnis vor dem Senden:** Das `output` wird gegen das Schema geprüft (`jsonschema`, bzw. die Prüfung des MCP-SDK). Passt es nicht, antwortet das Tool mit einem Fehler (`isError`) und einer allgemeinen Meldung. Die Details (Pfad und Grund der Abweichung) stehen im Log. Das Modell bekommt kein Ergebnis, das dem gemeldeten Schema widerspricht.
- **Wer prüft:** Wenn das verwendete MCP-SDK `structuredContent` selbst gegen `outputSchema` prüft, entfällt die eigene Prüfung. Das wird bei der Umsetzung festgestellt (offene Frage 10.1).

### 6.4 Neu laden

Die Tools werden wie bisher geladen. Eine Änderung an `output_schema` wird wirksam, sobald `mcpservice.py` die Tools neu liest (spätestens nach `systemctl reload restapi-mcp.<instance>.service`).

## 7. Tests

In `test/test_mcp_action.py` bzw. einem neuen `test/test_mcp_output_schema.py`:

- Tool ohne `output_schema`: `tools/list` ohne `outputSchema`, `tools/call` ohne `structuredContent`, Antwort unverändert.
- Tool mit `output_schema`: `tools/list` enthält das Schema, `tools/call` liefert `structuredContent` und denselben Inhalt als Text in `content`.
- `output` mit Datum und `Decimal`: in `structuredContent` als Text (ISO 8601 bzw. Zahl als Text), passend zu einem Schema mit `"type": "string"`.
- `output`, das nicht zum Schema passt: Fehler mit allgemeiner Meldung, Details im Log, kein `structuredContent`.
- Ungültiges JSON in `output_schema`: Tool wird ohne `outputSchema` gemeldet, Warnung im Log, Aufruf funktioniert.
- Fehler der Aktion (`BadRequest`, `NotFound`, `NotAllowed`): wie bisher, ohne `structuredContent`.

## 8. Dokumentation

- [mcp-docs.md](mcp-docs.md) bzw. die Doku zu MCP-Tools: Spalte `output_schema`, Regeln aus 5, Beispiel.
- [plugins.md](plugins.md), „Eingaben prüfen“: Hinweis, dass `output_schema` das `output` beschreibt und eine Änderung am `output` einer Aktion mit MCP-Tool auch das Schema betrifft.
- `docs/index.md`: diese Spezifikation unter „Änderungen“.

## 9. Ausblick: KI-Agent in der restapi

Geplant ist ein Plugin `api_ai_agent`, das ein Modell mit einer Freigabeliste von MCP-Tools aufruft (`config["tools"]` in `api_event_handler`, Tool-Namen aus `api_mcp_tool.name`) und die Aufrufe über `api.action.call` ausführt. Es nutzt dieselben Spalten wie `mcpservice.py`:

- `description` und `input_schema`: Was das Modell sendet. Das Plugin prüft `input` vor dem Aufruf gegen das Schema.
- `output_schema`: Was das Modell zurückbekommt.
- `is_read_only`: Mit `"write": false` darf der Agent nur Tools mit `is_read_only` aufrufen.
- `is_enabled`: Ausgeschaltete Tools stehen auch dem Agenten nicht zur Verfügung.

Der Agent ist nicht Teil dieser Spezifikation.

## 10. Offene Fragen

1. ~~**Prüfung durch das SDK**~~ → beantwortet: Das MCP-SDK 2.3 meldet ein von Hand gesetztes `outputSchema`, prüft das Ergebnis aber nicht dagegen (nur bei Schemas aus der Funktionssignatur). `mcpservice.py` prüft deshalb selbst (12).
2. ~~**Reihenfolge der Einführung**~~ → entschieden in [core-ai-preparation.md](core-ai-preparation.md), 4: `outputSchema` und `structuredContent` kommen in einem Schritt.
3. ~~**Output-Schema für alle Aktionen**~~ → entschieden, siehe 11.

## 11. Entscheidungen

### 11.1 Output-Schema am Tool, nicht an der Aktion (04.12.2026)

`output_schema` kommt vorerst in `api_mcp_tool`.

- **Grund:** Eine Aktion hat heute keinen eigenen Datensatz, sie existiert nur als `publisher` in `api_event_handler`. Ein Schema an der Aktion bräuchte eine neue Tabelle. Am Tool ist die Änderung klein und sofort nutzbar.
- **Bekannter Nachteil:** Fachlich gehört der Output zur Aktion: Sie liefert dasselbe `output` über MCP, `/v1.0/action/<action>`, eigene Endpunkte und `api.action.call`, und ein Tool kann es nicht ändern. Zeigen mehrere Tools auf dieselbe Aktion, steht das Schema mehrfach da und muss gleich gehalten werden.
- **Später:** Brauchen eigene Endpunkte (Swagger-Doku, [plugin-api.md](plugin-api.md), 8.6) oder der KI-Agent (9) das Schema auch ohne MCP-Tool, kommt eine Tabelle `api_action` (`name`, `description`, `output_schema`). `output_schema` wandert dann dorthin, und das Tool erbt es. `input_schema` bleibt am Tool, weil ein Tool die Eingabe bewusst enger fassen kann als die Aktion.

## 12. Stand der Umsetzung (13.12.2026)

- **Datenbank:** `install/db/install.sql` legt `output_schema` als `text NULL` an (wie `input_schema`), mit `ADD COLUMN IF NOT EXISTS` direkt nach dem `CREATE TABLE api_mcp_tool`. `basedata.sql` trägt für das Beispiel-Tool `api_mcp_demo` ein Schema ein, nur wenn die Spalte leer ist. Danach `tools/metadata.py`.
- **`mcpservice.py`:** `load_action_tools()` liest `output_schema` mit. `_load_output_schema()` liest das Schema und lässt es weg (Warnung im Log), wenn es kein JSON ist, die Wurzel kein Objekt ist oder `check_schema()` scheitert (Draft 2020-12, wenn das Schema kein `$schema` nennt). `ActionTool` meldet es als `output_schema` und prüft in `run()` das Ergebnis mit `jsonschema` vor dem Senden. Bei einer Abweichung: `ToolError` mit allgemeiner Meldung, Pfad und Grund im Log.
- **`json_serial`:** Das `output` kommt als JSON-Antwort von `/v1.0/action/<action>` an. Datum und `Decimal` sind dort schon Text, ein zweites Serialisieren ist nicht nötig.
- **Abhängigkeit:** `mcpservice.py` liest die Spalte immer mit. Der MCP-Server braucht deshalb eine restapi, deren Datenbank `output_schema` hat (`install.sh` bzw. `install.sql` vor dem Update des MCP-Servers einspielen). Fehlt die Spalte, kann er `api_mcp_tool` nicht lesen und meldet keine Plugin-Tools.
- **Tests:** `test/test_mcp_output_schema.py` (Fälle aus 7), Aufruf mit `venv/mcp/bin/python -m unittest discover -v -s test -p 'test_mcp_output_schema.py'`.
- **Offen:** `output_schema` für `api_process_get_result` kommt mit Stufe 1 aus [core-ai-preparation.md](core-ai-preparation.md) ([process-result.md](process-result.md)).
