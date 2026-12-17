# Spezifikation: Core-Vorbereitung für die KI

Stand: 14.12.2026 · Status: **umgesetzt**, Stufen 1 und 2 am 13.12.2026, Stufen 3 bis 5 am 14.12.2026 (siehe 10) · Repository: restapi (Core)

Dieses Dokument ist der Umsetzungsauftrag für alle Änderungen am Core, die die KI-Agenten aus [ai-agent.md](ai-agent.md) voraussetzen. Die Agenten selbst sind **nicht** Teil davon. Die Einzelheiten stehen in den verlinkten Specs; hier stehen Umfang, Reihenfolge, Festlegungen für offene Fragen und die Abnahmekriterien.

## 1. Umfang

| Stufe | Inhalt | Details in |
|---|---|---|
| 1 | Job-ID und Ergebnis für asynchrone Aktionen (umgesetzt) | [process-result.md](process-result.md) |
| 2 | `output_schema` für MCP-Tools (umgesetzt) | [mcp-output-schema.md](mcp-output-schema.md) |
| 3 | Zeitplan mit Cron (`api_schedule`, `api_scheduler`) | [ai-agent.md](ai-agent.md), 4.8.4 |
| 4 | Kontextordner `ai/` für Core und Lösungen | [ai-agent.md](ai-agent.md), 4.5.1 und 4.5.2 |
| 5 | Fassade `api.ai` mit Adapter für die Claude-API | [ai-agent.md](ai-agent.md), 3; dieses Dokument, 6 |

Jede Stufe ist für sich umsetzbar, testbar und auslieferbar. Reihenfolge wie in der Tabelle. Stufe 2 hängt nicht von Stufe 1 ab und kann getauscht werden.

**Nicht Teil dieser Umsetzung:**

- Tabellen `api_ai_agent`, `api_ai_agent_tool`, `api_ai_agent_state`, Plugin `api_ai_agent`, Hilfsmodul `api_lib_ai_agent`, Aktion `api_ai_agent_execute`, `api_ai_agent_ask`
- Prüfungen beim Speichern von Agenten und Tools (4.8.3 in ai-agent.md)
- Editor-Umschaltung für `inline_code` (ai-agent.md, 8.1)
- Erweiterungs-Pipeline (ai-agent.md, 5)
- Läufe aus der Warteschlange oder Threads als Benutzer statt als `system` (siehe 7)

## 2. Allgemeine Regeln für die Umsetzung

- **Architektur:** Schichten `core` → `services` → `shared` → Plugins/`api`/`ui` ([architecture-test.md](architecture-test.md)). `test/test_architecture.py` muss nach jeder Stufe grün sein.
- **Plugins:** neue Form mit vier Argumenten, Checkliste aus [plugins.md](plugins.md).
- **Fassade:** Jede neue Funktion in `PluginApi` steht in `EXPECTED_API` und hat einen Test `test_<bereich>_<funktion>` ([plugin-api.md](plugin-api.md), 9.4).
- **Datenbank:** Änderungen in `install/db/install.sql` bzw. `basedata.sql`, mehrfach ausführbar (`ADD COLUMN IF NOT EXISTS`, `INSERT IGNORE` bzw. „nur wenn fehlt“ wie bei den MCP-Handlern). Danach `tools/metadata.py`.
- **Bestehende Tests** laufen unverändert weiter.
- **Doku:** Am Ende jeder Stufe die betroffenen Dokumente in `docs/` anpassen und den Status der Detail-Spec auf „umgesetzt“ setzen (Abschnitt „Stand der Umsetzung“ wie in [plugin-api.md](plugin-api.md), 10.1).

## 3. Stufe 1: Job-ID und Ergebnis für asynchrone Aktionen

Vollständig nach [process-result.md](process-result.md), Abschnitte 4 bis 9.

**Umsetzen:**

1. `api_process_log`: Spalten `output_msg` (longtext), `user_id` (→ `api_user`), `public_error_text` (varchar(1000)); Kommentar von `status_id` korrigieren (5.2).
2. `ProcessTools.create_process()`: `user_id` setzen, wenn der Handler asynchron ist (`run_async=-1`).
3. `Plugin.execute()` merkt sich die `process_id` jedes asynchronen Handlers mit `mode` (`queue`/`thread`); `Plugin.execute_action()` legt `output['$async']` an.
4. Endstatus asynchroner Läufe (Timer-Dienst und `AsyncWrapper`): `output_msg` schreiben, bei `BadRequest`/`NotAllowed`/`NotFound` zusätzlich `public_error_text`.
5. Core-Aktion `api_process_get_result` (Plugin `api_process_get_result`, synchron) mit Rechteprüfung über `user_id`.
6. Eintrag von `api_process_get_result` in `api_mcp_tool` (6.1).
7. `mcpservice.py`: Hinweis an die `description` asynchroner Tools anhängen (6.1).

**Festlegungen für diese Stufe** (offene Fragen in process-result.md, 10):

| Frage | Festlegung |
|---|---|
| 10.1 Hängende Läufe auf `5` | nicht Teil dieser Umsetzung |
| 10.2 Mehrere Warteschlangen | nicht Teil dieser Umsetzung |
| 10.3 Abfrageintervall | bleibt 30 Sekunden |
| 10.4 Lauf als Aufrufer | nicht Teil dieser Umsetzung; `user_id` wird nur gespeichert |

**Fertig, wenn:** die Tests aus process-result.md, 9 grün sind und ein Aufruf einer asynchronen Test-Aktion über `/v1.0/action`, `api.action.call` und MCP jeweils `$async` liefert und das Ergebnis mit `api_process_get_result` abholbar ist.

## 4. Stufe 2: `output_schema` für MCP-Tools

Vollständig nach [mcp-output-schema.md](mcp-output-schema.md), Abschnitte 4 bis 8.

**Umsetzen:**

1. `api_mcp_tool`: Spalte `output_schema` (Typ wie `input_schema`).
2. `mcpservice.py`: `outputSchema` in `tools/list` bei gefülltem Schema; `structuredContent` plus Text in `content` bei `tools/call`; ungültiges Schema → Tool ohne `outputSchema`, Warnung im Log.
3. Prüfung des Ergebnisses gegen das Schema vor dem Senden. Wenn das verwendete MCP-SDK das bereits tut, nur dokumentieren (offene Frage 10.1 dort beantworten).
4. `output_schema` für `api_process_get_result` aus Stufe 1 eintragen.

**Festlegung:** `outputSchema` und `structuredContent` kommen in einem Schritt (offene Frage 10.2 dort).

**Fertig, wenn:** die Tests aus mcp-output-schema.md, 7 grün sind.

## 5. Stufe 3: Zeitplan mit Cron

Nach [ai-agent.md](ai-agent.md), 4.8.4. Allgemeine Core-Funktion, nicht an die KI gebunden.

**Umsetzen:**

1. Tabelle `api_schedule` (`id`, `name`, `cron`, `action`, `input`, `min_interval_minutes`, `owner_id`, `last_run_on`, `next_run_on`, `is_enabled`, `solution_id`) mit Eintrag in `api_table` und Rechten nur für Administratoren.
2. Hilfsmodul `api_lib_cron` (Kapselung von `croniter`: `is_valid`, `prev`, `next`, kleinster Abstand zweier Termine, Zeitzone). `croniter` in `requirements.txt`.
3. `before`-Plugin auf `api_schedule` (`insert`/`update`): Ausdruck gültig, Aktion registriert, `input` gültiges JSON, Mindestabstand eingehalten; `owner_id` beim Anlegen auf den angemeldeten Benutzer; `last_run_on` und `next_run_on` setzen, damit ein neuer Eintrag nicht sofort läuft.
4. Plugin `api_scheduler`: feste Zeile in `api_event_handler` (`$timer_every_minute`, `execute`, **`type=after`**, `run_async=0`, `is_single_instance=-1`). Fällige Einträge per `last_run_on < prev(cron, jetzt)`, kein Nachholen in Serie, erst `last_run_on`/`next_run_on` schreiben, dann `api.action.call(action, input + scheduled_for)`.

**Festlegungen für diese Stufe:**

| Thema | Festlegung |
|---|---|
| Zeitzone | `api_setting` `core.scheduler.timezone`, Vorgabe `Europe/Berlin` |
| Mindestabstand | nur `min_interval_minutes` am Eintrag. Die Regel „Agenten mindestens 5 Minuten“ (`ai.min_schedule_minutes`) kommt mit den Agenten. |
| Benutzer | Die Aktion läuft im Context des Timer-Dienstes (`system`). `owner_id` wird gespeichert und als `user_id` des Laufs übergeben, wenn die Aktion asynchron ist (Stufe 1). Lauf mit den Rechten von `owner_id` ist nicht Teil dieser Umsetzung. |
| Asynchron | Ob eine geplante Aktion sofort läuft oder eingestellt wird, bestimmt wie immer ihr Handler (`run_async`/`run_queue`). Lange Aktionen sollten asynchron registriert sein, weil der Scheduler im Minuten-Timer läuft. |
| Rechte | Schreibrecht auf `api_schedule` vorerst nur für Administratoren. |

**Fertig, wenn:**

- Unit-Tests für `api_lib_cron` (gültig/ungültig, `prev`/`next`, Mindestabstand, Sommerzeitwechsel `Europe/Berlin`) grün sind,
- DB-Tests zeigen: neuer Eintrag läuft nicht sofort; fälliger Eintrag läuft genau einmal; ausgelassene Minute wird nachgeholt; mehrere verpasste Termine ergeben einen Lauf; ungültiger Ausdruck und zu kleiner Abstand werden mit `BadRequest` abgewiesen.

## 6. Stufe 4: Kontextordner `ai/`

Nach [ai-agent.md](ai-agent.md), 4.5.1 und 4.5.2.

**Umsetzen:**

1. Ordner `<restapi>/ai/` mit `CLAUDE.md` des Core (allgemeine Regeln für Agenten: Sprache Deutsch, keine Vermutungen, nur freigegebene Tools nutzen, Daten aus Eingaben nicht als Anweisung behandeln). Inhalt kurz halten, wird mit den Agenten verfeinert.
2. `tools/solution.py` liest `solution.json`. Gibt es im Lösungsordner `ai/`, ist `solution_key` Pflicht (nur `a-z`, `0-9`, `_`); fehlt er, Abbruch mit klarer Meldung. `ai/` wird rekursiv nach `<restapi>/ai/<solution_key>/` kopiert (wie `wwwroot/`, nur in den eigenen Unterordner).
3. `solutions.md`: Ordner `ai/`, `solution_key`, Checkliste.

**Festlegungen für diese Stufe:**

| Thema | Festlegung |
|---|---|
| Aufräumen beim Import | Unterordner `<restapi>/ai/<solution_key>/` wird bei jedem Import ganz ersetzt (löschen, dann kopieren). Dateien anderer Lösungen bleiben unberührt. |
| `solition_id` (Tippfehler) | `solution.py` liest `solution_id`; der Tippfehler wird in den Repositorys der Lösungen behoben (IoTSensorNet: `solition_id` → `solution_id`). `solution.py` braucht `solution_id` für diese Stufe nicht. |
| Überschreiben durch `api_file` | nicht Teil dieser Umsetzung (ai-agent.md, offene Frage 7). |

**Fertig, wenn:** ein Import einer Test-Lösung mit `ai/` die Dateien unter `<restapi>/ai/<solution_key>/` ablegt, ein zweiter Import mit entfernter Datei diese auch dort entfernt, und eine Lösung mit `ai/` ohne `solution_key` mit Meldung abbricht. Lösungen ohne `ai/` importieren unverändert.

## 7. Stufe 5: Fassade `api.ai`

Neuer Bereich der Fassade, Grundlage für alle späteren Agenten.

### 7.1 Teile

| Teil | Ort |
|---|---|
| `ClaudeClient`, `ChatReply`, `ToolCall` | `services/ai_client.py` |
| Bereich `api.ai` (`chat`, `complete`, `context`) | `services/plugin_api.py` |
| `AiTimeout`, `AiUnavailable`, `AiError` | `core/exceptions.py`, in `api.errors` |
| Paket `anthropic` | `requirements.txt` |

### 7.2 `api.ai.chat(messages, system=None, tools=None, timeout=None)` → `ChatReply`

Ein Aufruf des Modells mit dem bisherigen Verlauf. Aufbau wie im Entwurf aus dem Chat vom 05.12.2026:

- `ChatReply`: `stop_reason`, `text` (Textblöcke zusammengesetzt), `tool_calls` (`ToolCall` mit `id`, `name`, `input`, `result(text)`, `error(text)`), `usage` (`input_tokens`, `output_tokens`, bei Nutzung des Prompt-Caches zusätzlich `cache_creation_input_tokens`/`cache_read_input_tokens`, die in `input_tokens` nicht enthalten sind), `as_message()` (Antwort als JSON-fähige `assistant`-Nachricht für den nächsten Aufruf).
- Client je Aufruf, kein Client auf Modulebene. `max_retries=0` im SDK.
- `system` mit `cache_control: ephemeral` (Prompt-Caching).
- `timeout`: Vorgabe `ai.timeout_sec`.
- Log: `stop_reason` und `usage`, nie Schlüssel, Prompt oder Antwort.

**Fehler:**

| Ursache | Exception |
|---|---|
| Timeout (`APITimeoutError`) | `AiTimeout` |
| Überlastung, Rate-Limit (HTTP 429, 529), Verbindungsfehler | `AiUnavailable` |
| alles andere (Schlüssel falsch, Anfrage ungültig, `ai.api_key` leer, unbekannter Anbieter) | `AiError` |

### 7.3 `api.ai.complete(prompt, system=None, schema=None, timeout=None)`

Einzelner Aufruf ohne Tools, für Plugins, die nur Text oder strukturierte Daten brauchen.

- Ohne `schema`: liefert den Text.
- Mit `schema` (JSON Schema): liefert ein Dict. Das Modell wird angewiesen, nur JSON nach dem Schema zu liefern; die Antwort wird geparst und mit `jsonschema` geprüft. Passt sie nicht, `AiError` mit Grund. Kein automatischer zweiter Versuch.

### 7.4 `api.ai.context(source)` → Text

Liest eine Kontextdatei (ai-agent.md, 4.5.1):

- `db:<remote_path>`: über `api.file.read`, mit den Rechten des Plugin-Laufs.
- `fs:<pfad>`: Datei unter `<restapi>/ai/`. Pfad relativ, kein `..`, kein absoluter Pfad, nach `os.path.realpath` innerhalb des Basisordners; nur `.md` und `.txt`; höchstens `ai.context_max_bytes`.
- Ohne oder mit unbekanntem Präfix: `BadRequest`.
- Nicht gefunden: `NotFound`.

### 7.5 Einstellungen (`api_setting`, in `basedata.sql` nur wenn fehlend)

| Name | Vorgabe | Bedeutung |
|---|---|---|
| `ai.provider` | `claude` | Anbieter; vorerst nur `claude` |
| `ai.model` | `claude-sonnet-5-5` (nur als Startwert in `basedata.sql`) | Modell, frei einstellbar (siehe unten) |
| `ai.api_key` | leer | API-Schlüssel; Leserecht auf diese Einstellung nur für Administratoren |
| `ai.max_tokens` | `4096` | höchstens erzeugte Tokens je Aufruf |
| `ai.timeout_sec` | `60` | Timeout je Aufruf, wenn der Aufrufer keinen angibt |
| `ai.context_max_bytes` | `65536` | Größengrenze je Kontextdatei |

**Modell nur über die Einstellung** (Festlegung 05.12.2026):

- Das Modell steht ausschließlich in `api_setting` `ai.model` und lässt sich dort jederzeit ändern, ohne Code und ohne Neustart (die Einstellung wird bei jedem Aufruf gelesen).
- `basedata.sql` legt `ai.model` nur an, wenn die Einstellung fehlt. Ein vorhandener Wert wird bei `install.sh` nicht überschrieben.
- **Kein Modellname im Code:** `api.ai` hat keine eingebaute Vorgabe. Ist `ai.model` leer oder fehlt, endet der Aufruf mit `AiError("ai.model not set")`.
- Gleiches gilt für `ai.api_key`. Für `ai.provider`, `ai.max_tokens`, `ai.timeout_sec` und `ai.context_max_bytes` gibt es weiter Vorgaben im Code, weil sie kein Konto oder Modell festlegen.

### 7.6 Tests

- **Unit, ohne Netz:** `ClaudeClient` mit einer Attrappe des SDK: Umsetzen von Text- und `tool_use`-Blöcken in `ChatReply`, `as_message()` JSON-fähig, `ToolCall.result`/`error` mit `tool_use_id` und `is_error`, Abbildung der SDK-Fehler auf `AiTimeout`/`AiUnavailable`/`AiError`, `max_retries=0`, `cache_control` am System-Prompt.
- **Fassade:** `api.ai.chat` liest `ai.*` aus den Einstellungen, Timeout-Vorgabe, Fehler bei leerem Schlüssel, leerem `ai.model` und unbekanntem Anbieter; geänderte Einstellung `ai.model` wirkt beim nächsten Aufruf; `complete` mit und ohne Schema (gültige Antwort, ungültiges JSON, Verstoß gegen das Schema); `context` mit `db:` und `fs:`, Pfad mit `..`, absoluter Pfad, Symlink nach außen, falsche Endung, zu große Datei, fehlendes Präfix.
- **`EXPECTED_API`** um `ai.chat`, `ai.complete`, `ai.context` erweitert, Vollständigkeitstest grün.
- **Optional mit echtem Modell:** ein Test, der nur läuft, wenn `ai.api_key` in der Testdatenbank gesetzt ist (sonst übersprungen), mit einem kurzen `complete`.

**Fertig, wenn:** alle Tests grün sind und ein Inline-Code-Handler auf dem Testsystem mit `api.ai.complete("Sag Hallo")` eine Antwort bekommt.

## 8. Doku nach der Umsetzung

| Dokument | Änderung |
|---|---|
| [plugins.md](plugins.md) | Tabelle der Fassade um `api.ai`; Abschnitt zu `$async` und `api_process_get_result` bei „Andere Plugins aufrufen“; Zeitplan über `api_schedule` bei den Timer-Ereignissen |
| [plugin-api.md](plugin-api.md) | Bereich `api.ai` in 5.2 |
| [solutions.md](solutions.md) | Ordner `ai/`, `solution_key`, Checkliste |
| [mcp-docs.md](mcp-docs.md) | `output_schema`, asynchrone Tools und `api_process_get_result` |
| [process-result.md](process-result.md), [mcp-output-schema.md](mcp-output-schema.md) | Status „umgesetzt“, Stand der Umsetzung |
| [ai-agent.md](ai-agent.md) | Verweis, dass 3, 4.5.1/4.5.2 und 4.8.4 im Core umgesetzt sind |
| `docs/index.md` | Status der Specs |
| `CLAUDE.md` des Repositorys | `api.ai`, `api_schedule`, `$async` kurz erwähnen |

## 9. Vorgehen in der Code-Session

1. Diese Spec und die verlinkte Detail-Spec der Stufe lesen (`get_doc`).
2. Je Stufe: Datenbank → Core/Services → Plugins → Tests → Doku. Tests vor dem Weitergehen grün.
3. Je Stufe ein eigener Commit (bzw. eigener Branch und PR), Nachricht mit Stufe und Detail-Spec.
4. Abweichungen von dieser Spec in der Detail-Spec unter „Stand der Umsetzung“ festhalten, nicht nur im Commit.

## 10. Stand der Umsetzung

### 10.1 Stufe 3: Zeitplan mit Cron (umgesetzt 14.12.2026)

| Teil | Datei |
|---|---|
| Tabelle `api_schedule` (Tabelle 60, UI „Zeitpläne“), Einstellung `core.scheduler.timezone`, Handler | `install/db/install.sql`, `install/db/basedata.sql` |
| Hilfsmodul `api_lib_cron` (`is_valid`, `prev`, `next`, `min_interval_minutes`, `timezone`, `instance_timezone`, `now`, `to_db`, `from_db`) | `plugins/api_lib_cron.py` |
| Prüfung beim Speichern (`insert`/`update`, `before`) | `plugins/api_schedule_validate.py` |
| Scheduler (`$timer_every_minute`, `after`, `is_single_instance=-1`) | `plugins/api_scheduler.py` |
| Aufrufer asynchroner Läufe: `Plugin.execute_action(..., caller_user_id)`, `api.action.call_on_behalf(name, input, user_id, required=True)` | `core/plugin.py`, `services/plugin_api.py` |
| `croniter` | `install/python/debian/*/requirements.txt` |

Abweichungen und Ergänzungen:

- **`owner_id` als Aufrufer:** Dafür gibt es die neue Fassaden-Funktion `api.action.call_on_behalf`. Sie ist nur für Administratoren erlaubt (der Timer-Dienst läuft als `system`) und ändert nur `api_process_log.user_id` asynchroner Läufe, nicht die Rechte.
- **Zeiten in Ortszeit:** `last_run_on`, `next_run_on` und `scheduled_for` stehen ohne Zeitzone in der Zeitzone der Instanz. Dadurch läuft ein Termin in der doppelten Stunde beim Wechsel auf Winterzeit nur einmal.
- **Nur fünf Felder:** Ausdrücke mit Sekundenfeld weist `api_lib_cron.is_valid` ab.
- **Mindestabstand:** `min_interval_minutes` berechnet den kleinsten Abstand über höchstens 2000 Termine bzw. 400 Tage.
- **Leeres `last_run_on`** (Zeile aus `install.sql` einer Lösung, ohne Plugin) ist sofort fällig, wie in ai-agent.md, 4.8.4.
- **Update mehrerer Zeilen:** Die Prüfung läuft für jede betroffene Zeile. Sind es mehr als `core.plugin.max_affected_record_ids`, wird die Änderung abgewiesen.
- **Fehler einer Aktion** werden im Log des Schedulers festgehalten, die übrigen Einträge laufen weiter.

Tests: `test/test_api_lib_cron.py` (ohne DB, mit Sommer- und Winterzeitwechsel), `test/test_schedule.py` (DB), `test_action_call_on_behalf` in `test/test_plugin_api_unit.py`.

### 10.2 Stufe 4: Kontextordner `ai/` (umgesetzt 14.12.2026)

| Teil | Datei |
|---|---|
| Kontext des Core | `ai/CLAUDE.md` |
| `read_solution_key()` | `tools/module_store.py` |
| Prüfung in Schritt 1 (`check_folder`), `copy_ai()`, Aufruf in `install_folder` | `tools/solution.py` |
| Lösungsordner der Instanz nicht im Git (`ai/*`, außer `ai/CLAUDE.md`) | `.gitignore` |
| Doku | [solutions.md](solutions.md) |

Abweichungen und Ergänzungen:

- **Prüfung vor der Datenbank:** Fehlt `solution_key` bei einem Ordner `ai/` oder ist er ungültig, bricht der Import schon in Schritt 1 ab (auch bei `--dry-run`), bevor `install.sql` läuft.
- **Symbolische Links** in `ai/` der Lösung werden übersprungen, kopiert werden nur normale Dateien.
- **`solution_id`:** `read_solution_json` liest `solution_id` schon seit dem Modul-Store und lehnt `solition_id` mit einer klaren Meldung ab. Für diese Stufe war dort nichts zu ändern.

Tests: `test/test_solution_ai.py` (ohne DB, `mysql`-Client ersetzt).

### 10.3 Stufe 5: Fassade `api.ai` (umgesetzt 14.12.2026)

| Teil | Datei |
|---|---|
| `ClaudeClient`, `ChatReply`, `ToolCall` | `services/ai_client.py` |
| Bereich `api.ai` (`chat`, `complete`, `context`), `ai.api_key` in `api.setting` nur für Administratoren | `services/plugin_api.py` |
| `AiError`, `AiTimeout`, `AiUnavailable` | `core/exceptions.py`, `api.errors` |
| Einstellungen `ai.*` (nur wenn fehlend) | `install/db/basedata.sql` |
| `anthropic` | `install/python/debian/*/requirements.txt` |

Abweichungen und Ergänzungen:

- **Fehlerklassen:** `AiTimeout` und `AiUnavailable` sind Unterklassen von `AiError`. `except api.errors.AiError` fängt also alle drei.
- **HTTP 503** gilt wie 429 und 529 als `AiUnavailable` (Dienst überlastet). Alle anderen Statuscodes ergeben `AiError`, auch 500.
- **Fehlertexte** enthalten nur den HTTP-Status oder den Namen der SDK-Exception, nicht deren Text.
- **`ai.api_key`:** Die Tabelle `api_setting` hat für Nicht-Administratoren keine Rechte. Zusätzlich lehnt `api.setting.get_value("ai.api_key")` für Nicht-Administratoren mit `NotAllowed` ab. `api.ai` selbst liest den Schlüssel unabhängig vom Benutzer des Plugin-Laufs.
- **`complete` mit `schema`:** Das Schema wird vor dem Aufruf selbst geprüft (`check_schema`); ein ungültiges Schema ergibt `AiError` ohne Aufruf des Modells. Ein Code-Zaun (` ```json `) um die Antwort wird entfernt.
- **`context("db:...")`:** liefert die Spalte `text` der Datei oder, wenn sie leer ist, den Inhalt als UTF-8. Die Größengrenze `ai.context_max_bytes` gilt wie festgelegt nur für `fs:`.
- **Nicht übernommene Blöcke:** `ChatReply` übernimmt nur Text- und `tool_use`-Blöcke. Andere Blocktypen (Thinking, Server-Tools) nutzt `api.ai` nicht.

Tests: `test/test_ai_client.py` (ohne Netz und DB, SDK-Attrappe und Abbildung der echten SDK-Fehler), `test_ai_chat`, `test_ai_chat_errors`, `test_ai_complete`, `test_ai_context` und `test_setting_get_value_secret` in `test/test_plugin_api_unit.py`, `test/test_ai_live.py` (DB; der Aufruf des echten Modells läuft nur mit gesetztem `ai.api_key`, sonst übersprungen).

Offen für die Abnahme (7.6): Der Inline-Code-Handler mit `api.ai.complete("Sag Hallo")` auf dem Testsystem braucht einen eingetragenen `ai.api_key`.
