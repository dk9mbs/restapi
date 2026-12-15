# Spezifikation: Datentools als Core-Aktionen (`api_mcp_tool`)

Stand: 15.12.2026 · Status: **umgesetzt** (15.12.2026, siehe 10) · Repository: restapi (Core)

Voraussetzung für die Agenten aus [ai-agent.md](ai-agent.md) (Baustein 2), aber unabhängig davon umsetzbar.

## 1. Problem

`mcpservice.py` hat sechs fest eingebaute Datentools: `list_tables`, `describe_table`, `query_records`, `get_record`, `insert_record` und `update_record`. Sie bauen FetchXML im MCP-Server und schicken es an `/v1.0/data`.

- **Nur über MCP erreichbar:** Ein Agent in der restapi (`api_ai_agent`) nutzt Tools aus `api_mcp_tool` und ruft deren Aktionen mit `api.action.call` auf. Die Datentools stehen dort nicht. Ein Agent könnte damit keine Tabellen allgemein lesen.
- **Logik am falschen Ort:** Prüfung der Operatoren, Aufbau des FetchXML und Tabellen-Whitelist (`DK9MBS_TABLES`) liegen im MCP-Server statt im Core.
- **ID-Feld fest:** `get_record` und `update_record` filtern immer auf `id`, auch wenn die Tabelle ein anderes ID-Feld hat (`api_table.id_field_name`).

## 2. Ziel

- Die Datentools sind **normale Core-Aktionen mit Einträgen in `api_mcp_tool`**. MCP-Server und Agenten nutzen dieselben Tools.
- **Für MCP-Clients ändert sich wenig:** gleiche Tool-Namen und Parameter. Die Zeilen von `query_records` und `get_record` stecken in einem Objekt (siehe 10), weil eine Aktion immer ein Objekt liefert.
- `mcpservice.py` hat danach keine eigenen Datentools mehr, nur noch `get_doc` und die Doku-Resources (sie lesen Dateien des MCP-Servers).

## 3. Abgrenzung

- Kein Löschen: Ein Tool `delete_record` gibt es heute nicht und kommt nicht dazu.
- Keine Änderung an `/v1.0/data` und am FetchXML-Parser.
- Die Agenten selbst sind nicht Teil dieser Spec.

## 4. Tools und Aktionen

| Tool (`api_mcp_tool.name`) | Aktion | `is_read_only` | `input` |
|---|---|---|---|
| `list_tables` | `api_mcp_schema` (vorhanden) | `-1` | `{}` |
| `describe_table` | `api_mcp_schema` (vorhanden) | `-1` | `{"table"}` |
| `query_records` | `api_data_query` (neu) | `-1` | `{"table", "fields", "conditions", "filter_type"}` |
| `get_record` | `api_data_get` (neu) | `-1` | `{"table", "record_id"}` |
| `insert_record` | `api_data_insert` (neu) | `0` | `{"table", "values"}` |
| `update_record` | `api_data_update` (neu) | `0` | `{"table", "record_id", "values"}` |

- **`list_tables` und `describe_table`** brauchen keine neue Aktion. Sie rufen heute schon `api_mcp_schema` auf. Es werden zwei Zeilen in `api_mcp_tool` mit derselben Aktion und unterschiedlichem `input_schema` (siehe [ai-agent.md](ai-agent.md), 4.3: `name` und `action` sind getrennt).
- **Beschreibungen** der Tools und der Hinweis aus den `instructions` des MCP-Servers (erst `list_tables`, dann `describe_table`, dann `query_records`; `__<feld>@name`) gehen in `api_mcp_tool.description`. Die `instructions` bleiben im MCP-Server, weil sie den Ablauf über alle Tools beschreiben.
- **`input_schema`** bildet die heutigen Parameter nach, einschließlich `Condition` (`field`, `value`, `operator`) und der Liste der erlaubten Operatoren als `enum`.

### 4.1 `api_data_query`

- Baut ein `select` mit `ElementTree` (Werte immer escaped) und führt es mit `api.db.fetchxml(xml)` aus, ohne `run_as_system`.
- `fields` leer: alle Felder. Bedingungen mit `filter_type` `and` oder `or`.
- **Operatoren** nur aus der Liste, die heute in `mcpservice.py` steht (`OPERATORS`). Sonst `BadRequest`.
- **Tabelle** muss in `api_table` stehen (`api.meta.table`), sonst `NotFound`.
- **Ergebnis:** die Zeilen wie heute, mit `__<feld>@formatted_value` und bei Verweisen `__<feld>@name` (liefert der Parser).
- **Zeilenzahl begrenzt** (Entscheidung 15.12.2026):
  - Neuer optionaler Parameter `limit` für den Aufrufer, also das Modell über MCP oder den Agenten.
  - Ohne `limit` gilt `api_setting` `core.data_tools.default_limit` (Vorgabe 100).
  - Höchstens gilt `core.data_tools.max_limit` (Vorgabe 1000). Ein größerer Wert wird auf die Obergrenze gekürzt, nicht abgewiesen.
  - Wurden mehr Zeilen gefunden, als geliefert werden, enthält die Antwort `"truncated": true`, damit das Modell den Filter enger fasst.
  - Blättern gibt es vorerst nicht.
  - Für MCP-Clients ist das eine Ergänzung, ändert aber das Verhalten: Bisher kamen alle Zeilen.

### 4.2 `api_data_get`

- Wie `api_data_query` mit einer Bedingung auf das **ID-Feld der Tabelle** (`api_table.id_field_name`, heute fest `id`).
- Kein Datensatz: `NotFound`.

### 4.3 `api_data_insert`

- Baut ein `insert`. `sys_row_id` wird ignoriert, wie heute. Der Platzhalter `{now}` wirkt wie heute über den Parser.
- **Ergebnis** wie heute über `/v1.0/data` (`rows_affected`, `inserted_id`).

### 4.4 `api_data_update`

- Baut ein `update` mit Bedingung auf das ID-Feld der Tabelle. Das ID-Feld und `sys_row_id` in `values` werden ignoriert, wie heute.
- Kein Datensatz geändert: `NotFound`.

### 4.5 Gemeinsam

- Registriert als `before`, `run_async=0`, `config` mit `raise_exception: True`.
- Fehler, die das Modell sehen soll (Tabelle unbekannt, Operator nicht erlaubt, fehlendes Recht), als `BadRequest`, `NotFound` oder `NotAllowed`. Diese Texte reicht der MCP-Server schon heute als `ToolError` durch.
- Gemeinsamer Code (FetchXML bauen, Operatoren prüfen) in einem Hilfsmodul `api_lib_data_tools` ohne `execute()` (Regel R6 im [Architekturtest](architecture-test.md)).

## 5. Rechte

- Die Aktionen lesen und schreiben **mit den Rechten des Aufrufers**, nie mit `run_as_system`. `DatabaseServices.exec` prüft die Tabellenrechte (`api_group_permission`).
  - MCP-Server: Benutzer `mcp` mit seinen Gruppenrechten.
  - Agent: sein Besitzer (`owner_id`, siehe [ai-agent.md](ai-agent.md), 4.8.3).
- Weil jede angemeldete Person Aktionen über `/v1.0/action` aufrufen kann, sind die Aktionen auch dort erreichbar. Das ist unkritisch: Sie können nichts, was `/v1.0/data` mit denselben Rechten nicht auch kann.
- Neue Rechte für den Benutzer `mcp` braucht es nicht. Er ruft heute schon die Aktion `api_mcp_schema` auf, und Aktionen haben keine eigenen Rechte.

## 6. Änderungen in `mcpservice.py`

- Die sechs Tools und ihre Hilfsfunktionen (`_select_xml`, `_add_filter`, `_check_table`, `_check_write`, `Condition`, `OPERATORS`) entfallen. Die Tools kommen über `load_action_tools()` aus `api_mcp_tool`.
- **`DK9MBS_READ_ONLY`** wirkt weiter über `is_read_only` (wie bei allen Tools aus `api_mcp_tool`).
- **`DK9MBS_TABLES` entfällt.** Welche Tabellen der MCP-Server sieht, regeln die Gruppenrechte des Benutzers `mcp`. Instanzen, die die Variable setzen, bekommen beim Start eine Warnung im Log, dass sie nicht mehr wirkt. Die Zeile verschwindet aus `install.sh`, `CLAUDE.md` und der Doku. Vorhandene env-Dateien bleiben unverändert, die Zeile darin ist wirkungslos. Wer dort eine Liste eingetragen hat, nimmt vor dem Update die übrigen Tabellen aus den Rechten der Gruppe `mcp`.
- **Reihenfolge beim Start:** Ist die restapi nicht erreichbar, fehlen auch die Datentools, bis zum nächsten Reload. Das gilt heute schon für alle Tools aus `api_mcp_tool`.

## 7. Datenbank (`basedata.sql`)

- Handler für `api_data_query`, `api_data_get`, `api_data_insert`, `api_data_update` (nur wenn fehlend, feste Werte).
- Sechs Zeilen in `api_mcp_tool` (`INSERT IGNORE` über den eindeutigen `name`, Beschreibung und Schemas danach per `UPDATE` auf den Stand des Core), mit `is_agent_default=-1` (siehe [ai-agent.md](ai-agent.md), 4.3). Die Spalte `is_agent_default` kommt mit den Agenten. Wird diese Spec zuerst umgesetzt, legt sie die Spalte schon an.
- Einstellungen `core.data_tools.default_limit` (100) und `core.data_tools.max_limit` (1000), nur wenn fehlend.

## 8. Tests

- **Neue DB-Tests** je Aktion:
  - Lesen mit und ohne Felder
  - Bedingungen mit `and`/`or`
  - verbotener Operator
  - unbekannte Tabelle
  - Tabelle mit anderem ID-Feld
  - fehlendes Leserecht
  - `limit`: Vorgabe, eigener Wert, Kürzen auf die Obergrenze, `truncated`
  - Insert und Update mit Ergebnis
  - `sys_row_id` wird ignoriert
  - Update ohne Treffer
  - Schreiben ohne Recht
- **MCP-Tests:** Für die heutigen Datentools in `mcpservice.py` gibt es keine Tests, an bestehenden Tests ändert sich nichts. Neu: ein Test, dass die sechs Tools aus `api_mcp_tool` mit Namen, Parametern und `is_read_only` geladen werden und mit `DK9MBS_READ_ONLY=1` nur die lesenden erscheinen.

## 9. Entscheidungen und offene Punkte

| Nr. | Punkt | Stand |
|---|---|---|
| 1 | Datentools als Core-Aktionen in `api_mcp_tool`, MCP-Server ohne eigene Datentools | **Entschieden (15.12.2026)** |
| 2 | Agenten dürfen mit `insert_record`/`update_record` jede Tabelle schreiben, die ihr Besitzer schreiben darf; keine Eingrenzung je Agent | **Entschieden (15.12.2026)** |
| 3 | `DK9MBS_TABLES` entfällt, Gruppenrechte von `mcp` reichen | **Entschieden (15.12.2026)** |
| 4 | ID-Feld aus `api_table.id_field_name` statt fest `id`. Der Parameter heißt weiter `record_id`. Für Tabellen mit ID-Feld `id` (Stand 15.12.2026 alle in der Testdatenbank) ändert sich nichts | **Entschieden (15.12.2026)** |
| 5 | Begrenzung der Zeilen bei `query_records`: Parameter `limit` des Aufrufers, Vorgabe und Obergrenze in `api_setting`, `truncated` in der Antwort (4.1) | **Entschieden (15.12.2026)** |

## 10. Umsetzung (15.12.2026)

**Dateien**

| Datei | Inhalt |
|---|---|
| `plugins/api_lib_data_tools.py` | Hilfsmodul: Eingaben prüfen, FetchXML mit `ElementTree` bauen, Operatoren, `limit` |
| `plugins/api_data_query.py`, `api_data_get.py`, `api_data_insert.py`, `api_data_update.py` | die vier Aktionen |
| `install/db/install.sql` | Spalte `api_mcp_tool.is_agent_default` (Vorgabe `0`) |
| `install/db/basedata.sql` | Handler, sechs Zeilen in `api_mcp_tool`, Einstellungen `core.data_tools.*`, `is_agent_default=-1` für `api_process_get_result` (nur beim ersten Lauf) |
| `install/db/post_metacache.sql` | Beschriftung „Für Agenten automatisch laden“ |
| `mcpservice.py` | Datentools und ihre Hilfsfunktionen entfernt, Warnung bei gesetztem `DK9MBS_TABLES` |
| `test/test_data_tools.py` | DB-Tests der Aktionen (Tabelle `dummy_alias`, Benutzer `mcp`) |
| `test/test_mcp_data_tools.py` | MCP-Test, liest die Zeilen aus `basedata.sql` und prüft so auch die ausgelieferten Schemas |

**Ergebnis der Tools.** Eine Aktion liefert immer ein Objekt (`output`), deshalb:

| Tool | Ergebnis |
|---|---|
| `query_records` | `{"records": [...], "truncated": true\|false}` (bisher die Liste selbst) |
| `get_record` | `{"record": {...}}` (bisher eine Liste mit einer Zeile) |
| `insert_record` | `{"rows_affected": 1, "inserted_id": ...}` |
| `update_record` | `{"rows_affected": n}` |

**Ergänzungen gegenüber Abschnitt 4**

- **Unbekannte Felder** in `fields`, `conditions` und `values` ergeben `BadRequest` mit den Feldnamen. Ohne diese Prüfung käme ein Datenbankfehler als 500 zurück, und das Modell sähe nur die allgemeine Meldung. Fehlen die Feldmetadaten einer Tabelle (Cache nicht gebaut), entscheidet wie bisher der Parser.
- **Werte** in `conditions` und `values` dürfen Text, Zahl oder Wahrheitswert sein (`true` wird `-1`, `false` wird `0`). `record_id` darf Text oder Zahl sein. Listen und Objekte als Wert ergeben `BadRequest`.
- **`values` ohne schreibbares Feld** (leer oder nur ID-Feld und `sys_row_id`): `BadRequest`.
- **Update ohne Änderung:** MariaDB zählt nur geänderte Zeilen. Hat der Datensatz schon die übergebenen Werte, liefert `update_record` `rows_affected: 0`. `NotFound` kommt nur, wenn es den Datensatz nicht gibt.
- **Falsche Einstellung:** Ist `core.data_tools.default_limit` oder `core.data_tools.max_limit` keine ganze Zahl ab 1, gilt die Vorgabe (100 bzw. 1000) mit einer Warnung im Log.

**Update einer Instanz**

1. `install.sh` laufen lassen (Spalte, Handler, Tools, Einstellungen, Metadaten-Cache).
2. `systemctl reload restapi-mcp.<instance>.service` (oder Neustart): Der MCP-Server lädt die Datentools jetzt aus `api_mcp_tool`.
3. Wer `DK9MBS_TABLES` gesetzt hatte: die Tabellen, die MCP nicht sehen soll, aus den Rechten der Gruppe `mcp` nehmen.

Neue Python-Pakete gibt es nicht.
