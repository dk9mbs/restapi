# Spezifikation: Job-ID und Ergebnis für asynchrone Aktionen (Warteschlange und Threads)

Stand: 13.12.2026 · Status: **umgesetzt** (13.12.2026, Festlegungen aus [core-ai-preparation.md](core-ai-preparation.md), 3, Abweichungen in 12) · Repository: restapi (Core)

Entstanden aus [ai-agent.md](ai-agent.md) (Agenten im Hintergrund), gilt aber für jede asynchrone Aktion: Warteschlange (`run_async=-1`, `run_queue=-1`) und Thread (`run_async=-1`, `run_queue=0`).

## 1. Problem

Eine Aktion, deren Handler mit `run_async=-1` und `run_queue=-1` registriert ist, läuft über die Warteschlange des Timer-Dienstes:

- `Plugin.execute()` (`core/plugin.py`) legt den Eintrag in `api_process_log` an (`create_process`, `status_id=0`) und startet nichts. Die `process_id` (UUID aus `create_context`) entsteht dabei sofort.
- Der Timer-Dienst (`timerservice.py`, `TaskQueueWorker`) fragt alle 30 Sekunden nach Einträgen mit `status_id=0`, setzt `5` und führt das Plugin aus. Am Ende steht `10` (fertig) oder `20` (Fehler).

Daraus folgt:

- **Der Aufrufer erfährt die `process_id` nicht.** `POST /v1.0/action/<action>` und `api.action.call` liefern bei einem eingestellten Handler ein leeres `output`.
- **Das Ergebnis geht verloren.** Was das Plugin im Timer-Dienst in `params['output']` schreibt, wird nirgends gespeichert.
- **Kein Status für den Aufrufer.** Ob ein Import oder ein Agent wartet, läuft, fertig ist oder fehlgeschlagen ist, lässt sich nur über `api_process_log` von Hand herausfinden.

## 2. Ziel

1. Eine Aktion mit eingestelltem Handler gibt dem Aufrufer die `process_id` zurück (**Job-ID**).
2. Das `output` eines Laufs aus der Warteschlange wird in `api_process_log` gespeichert (neue Spalte `output_msg`), ebenso ein Fehlertext für den Aufrufer (`public_error_text`).
3. Eine allgemeine Aktion `api_process_get_result` liefert Status und Ergebnis zu einer Job-ID.

Das gilt für **jede** Aktion mit Warteschlange: Agenten, Importe (tuxlog, restapi.bank), eigene Jobs.

## 3. Abgrenzung

- **Nur Aktionen** (`publisher=<action>`, `event=execute`). Tabellen-, Timer- und MQTT-Ereignisse haben keinen Aufrufer, der eine ID erwartet.
- **Nur asynchrone Handler** (`run_async=-1`), egal ob Warteschlange (`run_queue=-1`) oder Thread (`run_queue=0`). Synchrone Läufe bekommen weder `$async` noch `output_msg`, ihr Ergebnis geht ohnehin direkt an den Aufrufer. Vorgabe (05.12.2026): Warteschlange und Threads, nicht synchron.
- **Keine eigene Tabelle.** Status, Fehler und Zeiten stehen schon in `api_process_log`. Es kommen nur drei Spalten dazu (Entscheidungen 05.12.2026, siehe 11).

## 4. Rückgabe der Job-ID

`Plugin.execute()` merkt sich die `process_id` jedes asynchronen Handlers, den es einstellt oder als Thread startet. `Plugin.execute_action()` legt sie danach in `output` ab, unter einem reservierten Schlüssel:

```json
{"$async": [
  {"process_id": "3f2a9c1e-...", "handler": "api_ai_agent", "mode": "queue"},
  {"process_id": "8b41d0aa-...", "handler": "iot_notify", "mode": "thread"}
]}
```

- **Liste**, weil eine Aktion mehrere asynchrone Handler haben kann (`before` und `after`, mehrere Plugins).
- **`mode`:** `queue` (Timer-Dienst, Start nach bis zu 30 Sekunden) oder `thread` (sofort im Worker).
- **Reservierter Schlüssel** mit `$` wie bei `$request_files` (siehe [plugin-api.md](plugin-api.md), 6.4). Plugins schreiben ihn nicht selbst.
- **Synchrone Handler derselben Aktion** füllen `output` wie bisher. `$async` kommt nur dazu, wenn mindestens ein Handler asynchron läuft.
- **Gilt auf allen Wegen:** `/v1.0/action/<action>`, eigene Endpunkte, MCP-Tools und `api.action.call`, denn alle laufen über `Plugin.execute_action()`.

## 5. Neue Spalten in `api_process_log`

```sql
ALTER TABLE api_process_log
  ADD COLUMN IF NOT EXISTS output_msg LONGTEXT NULL COMMENT 'params[output] of async runs' AFTER response_msg,
  ADD COLUMN IF NOT EXISTS user_id INT NULL COMMENT 'caller of an async action',
  ADD COLUMN IF NOT EXISTS public_error_text VARCHAR(1000) NULL COMMENT 'error text for the caller' AFTER error_text,
  ADD CONSTRAINT FOREIGN KEY IF NOT EXISTS fk_api_process_log_user (user_id) REFERENCES api_user(id);
```

**Vorhandene Spalten** (`install/db/install.sql`): `api_process_log` hat schon `response_code`, `response_msg` (TEXT) und `response_on`. `ProcessTools.set_process_status()` schreibt dort bei **jedem** Plugin-Lauf `plugin_context['response']` (`status_code`, `payload`, Zeitpunkt). Damit sich das nicht vermischt, bekommt das `output` eine eigene Spalte `output_msg`:

| Spalte | Inhalt | Herkunft |
|---|---|---|
| `response_msg` (vorhanden) | `plugin_context['response']['payload']` | vom Plugin gesetzt, jeder Lauf, unverändert |
| `output_msg` (neu) | `params['output']` als JSON | vom Core, nur asynchrone Aktionen |

| Spalte | Inhalt | gesetzt |
|---|---|---|
| `output_msg` | `params['output']` des Laufs als JSON, serialisiert mit `json_serial`, passend zu `request_msg` | nach dem Lauf, nur bei asynchronen Handlern |
| `user_id` | Benutzer (`api_user.id`), der die Aktion aufgerufen hat. Name wie in den übrigen Tabellen der restapi | beim Anlegen (`create_process`), nur bei asynchronen Handlern |
| `public_error_text` | Fehlertext, den der Aufrufer sehen darf: der Text von `BadRequest`, `NotAllowed` oder `NotFound` | beim Endstatus `20`, nur bei asynchronen Handlern und nur für diese drei Exceptions |

- **Bei allen anderen Einträgen bleiben alle drei `NULL`.** Das betrifft den Großteil der Einträge (synchrone Plugins, Tabellenereignisse).
- **Typen:** `output_msg` wie `request_msg`, `user_id` wie die ID der Benutzertabelle. Vor dem Einbau mit `SHOW COLUMNS` prüfen.
- **`user_id` beim Anlegen:** Der Timer-Dienst arbeitet als `system`, ein Thread (`AsyncWrapper`) meldet sich mit einem eigenen System-Context an. Wer die Aktion aufgerufen hat, ist nur beim Anlegen des Eintrags bekannt.
- **Keine Geheimnisse in `output`:** Für `output_msg` gilt dieselbe Regel wie für `request_msg` (siehe [plugins.md](plugins.md), „Zugangsdaten und Konfiguration“).
- **Status, Fehler, Zeiten** stehen schon in `api_process_log` (`status_id`, `error_text` und die vorhandenen Zeitspalten).
- **Install:** `ALTER TABLE` ins Install- bzw. Update-Skript unter `install/db/`, danach `tools/metadata.py` und `./services.sh restart`.

### 5.1 Wann geschrieben wird

| Zeitpunkt | Wo | Was |
|---|---|---|
| Anlegen | `ProcessTools.create_process()` für einen Handler mit `run_async=-1` | `user_id` (zusammen mit dem vorhandenen `INSERT`) |
| Abschluss Warteschlange | Wrapper im Timer-Dienst, der den Endstatus schreibt | `output_msg`, bei Fehler `public_error_text` |
| Abschluss Thread | `AsyncWrapper.run()`, beim Schreiben des Endstatus | `output_msg`, bei Fehler `public_error_text` |

**Threads:** Der Thread läuft oft noch, wenn die Aktion dem Aufrufer schon geantwortet hat. `output_msg` steht deshalb erst nach dem Ende des Threads da. Der Aufrufer fragt wie bei der Warteschlange mit `api_process_get_result` nach. Ein Thread hängt am uWSGI-Worker: Wird der Worker neu gestartet (z. B. `harakiri`, Deploy), endet der Thread ohne Endstatus und bleibt auf `5` stehen (siehe 10.1).

Beim Abschluss mit Fehler (`status_id=20`) wird `output_msg` trotzdem geschrieben, falls das Plugin vor dem Fehler schon etwas in `output` abgelegt hat.

### 5.2 Alle Spalten von `api_process_log` nach der Änderung

Bestehende Spalten aus `install/db/install.sql` und `core/plugin.py`, neue fett.

| Spalte | Typ | Bedeutung | geschrieben von |
|---|---|---|---|
| `id` | varchar(36) | Job-ID des Plugin-Laufs (UUID), die `process_id` | `create_process` |
| `created_on` | datetime | Anlage des Laufs | Datenbank (Default) |
| `status_id` | int | `0` wartet, `5` läuft (nur Warteschlange), `10` fertig, `20` Fehler, `30` Timeout | Core, Timer-Dienst |
| `status_info` | text | Fortschrittstext des Plugins | `api.process.set_status_info` |
| `error_text` | text | voller Fehlertext bei einer Exception | Wrapper |
| `response_code` | int | Status aus `plugin_context['response']['status_code']`; außer `0`/`200` gilt als Fehler | `set_process_status` |
| `request_msg` | longtext | `params` beim Start als JSON (Eingabe) | `create_process` |
| `response_msg` | text | Payload aus `plugin_context['response']['payload']`, vom Plugin gesetzt | `set_process_status` |
| `response_on` | datetime | Zeitpunkt des Endstatus | `set_process_status` |
| `config` | text | `config` des Event-Handlers zum Zeitpunkt des Laufs | `create_process` |
| `event_handler_id` | int | → `api_event_handler` | `create_process` |
| `run_async` | smallint | `0` synchron, `-1` asynchron (Thread oder Warteschlange) | `create_process` |
| `retries` | int | Anzahl erneuter Ausführungen desselben Eintrags | `create_process` (bei doppelter ID) |
| `last_retry_on` | datetime | letzter Versuch | `set_process_status` |
| **`output_msg`** | longtext | `params['output']` als JSON, Ergebnis für den Aufrufer | Core, nur asynchrone Aktionen |
| **`user_id`** | int | → `api_user`, Aufrufer der Aktion | `create_process`, nur asynchrone Aktionen |
| **`public_error_text`** | varchar(1000) | Fehlertext für den Aufrufer (`BadRequest`, `NotAllowed`, `NotFound`) | Wrapper, nur asynchrone Aktionen |

Dazu `sys_row_id`, falls `api_process_log` in `api_table` steht (angelegt von `api_proc_prepare_api_tables()`).

- **Eingabe und Ergebnis:** `request_msg` ist `params` am Anfang, `output_msg` ist `params['output']` am Ende.
- **Zwei Arten von Antwort:** `response_msg` setzt das Plugin selbst (technisch, jeder Lauf). `output_msg` füllt der Core (das, was auch über HTTP zurückginge, nur asynchrone Aktionen).
- **Größe:** `response_msg` ist `text` (64 KB), `output_msg` `longtext`, weil Agentenantworten und Importergebnisse größer werden können.

**Kommentar von `status_id` korrigieren:** Der Kommentar nennt `0=pending 10=ok 20=Error 30=Timeout`, der Timer-Dienst setzt aber auch `5`. Im selben Update-Skript:

```sql
ALTER TABLE api_process_log
  MODIFY status_id int NOT NULL DEFAULT '0'
  COMMENT '0=Pending 5=Worker (running, queue) 10=Success 20=Error 30=Timeout';
```

Die Statuswerte selbst stehen schon vollständig in `api_process_log_status` (`basedata.sql`: `0` Pending, `5` Worker, `10` Success, `20` Error, `30` Timeout). Nur der Kommentar der Spalte ist unvollständig.

## 6. Aktion `api_process_get_result`

Core-Aktion, synchron (`run_async=0`, `run_queue=0`), `raise_exception: True`.

**Eingabe:** `{"process_id": "3f2a9c1e-..."}`

**Ausgabe:**

```json
{
  "process_id": "3f2a9c1e-...",
  "status": "done",
  "output": {"answer": "Zwei Sensoren ausgefallen (Bad, Keller), Alarme 812 und 813 angelegt."},
  "error_text": null
}
```

| `api_process_log.status_id` | `status` |
|---|---|
| `0` | `waiting` |
| `5` | `running` |
| `10` | `done` |
| `20` | `error` |
| `30` | `error` (Timeout, laut Kommentar in `install.sql`) |

- **Nur asynchrone Einträge:** Einträge ohne `user_id` (synchron gelaufen) gelten als nicht gefunden.
- **Rechte:** Lesen darf nur `user_id` oder ein Administrator (`api.permission.is_admin()`). Sonst `NotFound`, nicht `NotAllowed`, damit fremde IDs nicht erraten werden können. Ein Recht auf `api_process_log` selbst braucht der Aufrufer nicht, die Aktion liest mit `run_as_system`.
- **Unbekannte ID:** `NotFound`.
- **Verlauf eines Agenten:** Ist `api_process_log.ai_transcript` gefüllt, kommt der Verlauf als Feld `transcript` dazu (16.12.2026, [ai-agent.md](ai-agent.md), 4.10). Andere Läufe liefern das Feld nicht.
- **Als MCP-Tool:** siehe 6.1.

### 6.1 Über MCP

Ein MCP-Aufruf ist immer ein synchroner HTTP-Request (`mcpservice.py` → `POST /v1.0/action/<action>`). Bei einer Aktion mit asynchronem Handler bekommt Claude sofort `$async` mit der `process_id` und muss das Ergebnis mit einem zweiten Tool abholen.

**Eintrag für `api_process_get_result` in `api_mcp_tool`** (Core, `install/db/`):

| Spalte | Wert |
|---|---|
| `name` | `api_process_get_result` |
| `description` | `Liefert Status und Ergebnis eines asynchron gestarteten Tools. Eingabe: die process_id aus $async. status waiting oder running: später erneut fragen. done: Ergebnis steht in output. error: Fehlertext in error_text.` |
| `action` | `api_process_get_result` |
| `input_schema` | `{"type": "object", "properties": {"process_id": {"type": "string", "description": "process_id aus $async"}}, "required": ["process_id"]}` |
| `output_schema` | Schema der Ausgabe aus 6 (siehe [mcp-output-schema.md](mcp-output-schema.md)) |
| `is_read_only` | `-1` |
| `is_enabled` | `-1` |

**Automatischer Hinweis in der Beschreibung** (Entscheidung 05.12.2026):

`mcpservice.py` hängt beim Laden der Tools an die `description` jedes Tools, dessen Aktion mindestens einen aktiven asynchronen Handler (`run_async=-1`) hat, einen festen Satz an:

> Hinweis: Dieses Tool läuft asynchron. Es liefert sofort eine process_id in $async, nicht das Ergebnis. Das Ergebnis mit api_process_get_result und dieser process_id abholen.

- **Automatisch statt von Hand:** Wird ein Handler von synchron auf asynchron umgestellt (oder umgekehrt), passt die Beschreibung beim nächsten Laden der Tools, ohne Änderung an `api_mcp_tool`.
- **`description` bleibt fachlich:** Von Hand steht dort, was das Tool tut, und bei Bedarf, wie lange ein Lauf typischerweise dauert. Den technischen Hinweis ergänzt der Server.
- **Nicht doppelt:** Der Satz wird nur angehängt, wenn er nicht schon in der `description` steht.
- **Gemischte Handler:** Hat eine Aktion synchrone und asynchrone Handler, kommt der Hinweis ebenfalls dazu. Das `output` enthält dann das Ergebnis der synchronen Handler und `$async`.
- **Gleicher Text für den KI-Agenten:** `api_ai_agent` lädt die Tools aus derselben Tabelle und hängt denselben Satz an, damit ein Agent asynchrone Tools genauso behandelt. Ein Agent darf allerdings nur synchrone Tools nutzen (siehe [ai-agent.md](ai-agent.md), 4.8.3), dort greift der Satz also nur, falls diese Prüfung später gelockert wird.
- **Neu laden:** wie bei `output_schema` beim nächsten Laden der Tools durch `mcpservice.py` (spätestens nach `systemctl reload restapi-mcp.<instance>.service`).

## 7. Fehler

- **Exception im eingestellten Plugin:** `api_process_log` bekommt wie bisher `status_id=20` und den vollen `error_text`.
- **Erwartete Fehler:** Endet ein asynchrones Plugin mit `BadRequest`, `NotAllowed` oder `NotFound` (`api.errors`), schreibt der Wrapper zusätzlich `public_error_text=str(err)`. Diese Texte sind für den Aufrufer gedacht, z. B. „Agent sensor_watchdog nicht gefunden“. Die Unterscheidung nach Klasse gibt es nur beim Schreiben, deshalb eine eigene Spalte (Entscheidung 05.12.2026).
- **Was der Aufrufer sieht** (`api_process_get_result`):

  | Fall | `error_text` in der Antwort |
  |---|---|
  | Administrator | voller `error_text` aus dem Protokoll |
  | `public_error_text` gesetzt | `public_error_text` |
  | sonst | allgemeine Meldung „Job fehlgeschlagen, Details im Protokoll“ |

  Das entspricht dem Verhalten von Endpunkten (siehe [plugin-api.md](plugin-api.md), 8.6): 400/403/404 mit Text, 500 ohne Details.
- **Länge begrenzen:** `public_error_text` wird auf die Spaltenlänge gekürzt.
- **Abgebrochener Lauf:** Bleibt ein Eintrag auf `5` stehen (Timer-Dienst während des Laufs beendet), steht `status=running` für immer da. Lösung offen (siehe 10).

## 8. Folgen

- **`output` asynchroner Aktionen ist nicht mehr leer.** Aufrufer, die ein leeres `output` erwarten, sehen jetzt `$async`. Vor der Umstellung prüfen (`mcpservice.py`, Skripte, Geräte).
- **MCP-Tools mit asynchronen Aktionen** bekommen eine erweiterte Beschreibung (6.1). Claude sieht den Hinweis ab dem nächsten Laden der Tools.
- **Der Agent braucht keine eigene Start-Aktion** und keine eigene Ergebnis-Tabelle (siehe [ai-agent.md](ai-agent.md), 4.9.0).
- **`api_process_log` wird etwas größer:** nur bei asynchronen Läufen, Aufräumen wie bisher.

## 9. Tests

- Aktion mit einem Handler in der Warteschlange: `output` enthält `$async` mit `mode=queue` und der `process_id` aus `api_process_log`. Eintrag mit `user_id`.
- Aktion mit einem Thread-Handler: `$async` mit `mode=thread`. Nach dem Ende des Threads `output_msg` gesetzt, `api_process_get_result` liefert `done`.
- Aktion mit synchronem und asynchronem Handler: `output` der synchronen Handler bleibt, `$async` kommt dazu.
- Aktion nur mit synchronen Handlern: kein `$async`, `user_id`, `output_msg` und `public_error_text` bleiben `NULL`.
- Lauf im Timer-Dienst: `output_msg` gespeichert (mit Datum und `Decimal` über `json_serial`), `api_process_get_result` liefert `done` und `output`.
- Andere Exception im eingestellten Plugin: `status=error`, `public_error_text` bleibt `NULL`. Aufrufer sieht die allgemeine Meldung, Administrator den vollen Text.
- `BadRequest`, `NotAllowed`, `NotFound` im asynchronen Plugin (Warteschlange und Thread): `public_error_text` gesetzt, Aufrufer sieht genau diesen Text.
- Fehler in einem synchronen Lauf: `public_error_text` bleibt `NULL`.
- `api_process_get_result` als anderer Benutzer: `NotFound`. Als Administrator: Ergebnis. Für einen Eintrag ohne `user_id`: `NotFound`.
- Über `/v1.0/action/<action>`, eigenen Endpunkt und `api.action.call` gleich.
- `mcpservice.py`: Tool mit asynchronem Handler bekommt den Hinweis an die `description` angehängt, Tool mit nur synchronen Handlern nicht. Steht der Satz schon in der `description`, wird er nicht doppelt angehängt.
- `api_process_get_result` als MCP-Tool: liefert für eine `process_id` aus `$async` den Status, als anderer Benutzer `NotFound`.

## 10. Offene Fragen

1. **Hängende Läufe auf `5`:** Soll der Timer-Dienst beim Start Einträge auf `5` als abgebrochen markieren (`20`, „Timer-Dienst neu gestartet“)? Für Threads gilt dasselbe beim Neustart eines uWSGI-Workers, dort ist der Zeitpunkt schwerer zu erkennen (z. B. über ein Höchstalter für Einträge auf `5`).
2. **Eine Warteschlange für alles:** Der Timer-Dienst arbeitet Einträge nacheinander ab. Ein langer Agentenlauf hält Importe auf und umgekehrt. Mehrere Worker oder eine Warteschlange je Art?
3. **Abfrageintervall:** Alle 30 Sekunden. Kürzer (z. B. 5 Sekunden) für schnellere Jobs?
4. **Lauf als Aufrufer:** Der Timer-Dienst arbeitet als `system`. Soll ein eingestellter Lauf als `user_id` laufen? Das betrifft Rechte in allen Plugins mit Warteschlange (siehe [ai-agent.md](ai-agent.md), offene Frage 4).
5. ~~**Erwartete Fehler für den Aufrufer**~~ → entschieden: Spalte `public_error_text` (siehe 7, 11).

## 11. Entscheidungen

| Datum | Entscheidung |
|---|---|
| 05.12.2026 | Job-ID und Ergebnis kommen in den Core, nicht in die Agenten-Plugins. |
| 05.12.2026 | Keine eigene Tabelle (`api_process_result` verworfen). Stattdessen `output_msg` und `user_id` in `api_process_log`. Grund: Status, Fehler und Zeiten stehen dort schon; Rechte prüft `api_process_get_result`, nicht die Tabelle; keine 1:1-Tabelle, die synchron gehalten werden muss. |
| 05.12.2026 | `output_msg`, `user_id` und `public_error_text` bei allen asynchronen Läufen (Warteschlange und Thread), nicht bei synchronen. Schlüssel im `output` heißt deshalb `$async` statt `$queued`. |
| 05.12.2026 | `api_process_get_result` wird vom Core als MCP-Tool eingetragen. `mcpservice.py` hängt an die `description` asynchroner Tools automatisch einen Hinweis zum Abholen an. |
| 05.12.2026 | Aufrufer heißt `user_id` (statt `caller_id`), wie in den übrigen Tabellen mit Verweis auf `api_user`. |
| 05.12.2026 | `output` kommt in die neue Spalte `output_msg`, weil `response_msg` schon existiert und bei jedem Lauf mit `plugin_context['response']['payload']` beschrieben wird. |
| 05.12.2026 | Neue Spalte `public_error_text` in `api_process_log` für Fehlertexte, die der Aufrufer sehen darf (`BadRequest`, `NotAllowed`, `NotFound`). Grund: Die Exception-Klasse ist nur beim Schreiben bekannt; ein Präfix im `error_text` würde das Protokoll verändern. |

## 12. Stand der Umsetzung (13.12.2026)

Umgesetzt als Stufe 1 aus [core-ai-preparation.md](core-ai-preparation.md). Die offenen Fragen 10.1 bis 10.4 sind dort festgelegt (nicht Teil der Umsetzung, Abfrageintervall bleibt 30 Sekunden).

- **Datenbank:** `install/db/install.sql` ergänzt `output_msg` (longtext), `public_error_text` (varchar(1000)) und `user_id` (int) in `api_process_log`, korrigiert den Kommentar von `status_id`. `basedata.sql` legt die Felder in `api_table_field` an, registriert die Aktionen `api_process_get_result` und `api_mcp_async_actions` und trägt das MCP-Tool `api_process_get_result` mit `input_schema` und `output_schema` ein.
- **Abweichung Fremdschlüssel:** `user_id` verweist mit `ON DELETE SET NULL` auf `api_user`. Ein Benutzer mit Einträgen im Protokoll lässt sich damit weiter löschen. Seine Jobs gelten danach als nicht gefunden.
- **`core/plugin.py`:** `ProcessTools.create_process()` setzt `user_id` bei Handlern mit `run_async=-1` und `event=execute` (Aktionen). `Plugin.execute()` sammelt die asynchronen Läufe (`get_async_runs()`), `Plugin.execute_action()` legt sie als `output['$async']` ab. Konstante `ASYNC_KEY`.
- **Ein Ort für den Endstatus:** Der Timer-Dienst führt einen Eintrag der Warteschlange mit `Plugin(..., process_id=...)` aus. `read()` setzt dabei `run_queue=0`, der Lauf geht also über `AsyncWrapper` wie ein Thread. `AsyncWrapper.run()` schreibt deshalb für beide Arten `output_msg` (ohne `$async`) und bei `BadRequest`/`NotAllowed`/`NotFound` `public_error_text` im selben `UPDATE` wie den Endstatus (`ProcessTools.process_result()` und `set_process_status(..., result=...)`), damit niemand den Endstatus ohne Ergebnis sieht.
- **Abweichung `raise_exception` im Thread:** `AsyncWrapper.run()` gab eine Exception bei `raise_exception: True` bisher weiter. Im Thread fängt sie niemand. Der Endstatus wurde dann nicht geschrieben, und der Context wurde nicht abgemeldet. Jetzt schreibt der Thread immer den Endstatus und meldet den Context ab, die Exception steht im Log und in `error_text`.
- **`api_process_get_result`** (`plugins/api_process_get_result.py`): liest mit `run_as_system`. Ohne `user_id` (synchroner Lauf), bei fremder `user_id` ohne Administrator und bei unbekannter ID `NotFound`, ohne `process_id` `BadRequest`.
- **Hinweis für MCP (6.1):** Der MCP-Benutzer darf `api_event_handler` nicht lesen. `mcpservice.py` fragt deshalb die neue Core-Aktion `api_mcp_async_actions` (`plugins/api_mcp_async_actions.py`). Sie liefert die Aktionen aktiver MCP-Tools, die einen aktiven asynchronen Handler haben, nur für Benutzer mit Leserecht auf `api_mcp_tool`. Ist die Aktion nicht erreichbar (ältere restapi), lädt `mcpservice.py` die Tools ohne Hinweis und schreibt eine Warnung ins Log.
- **Tests:** `test/test_process_result.py` (Datenbank, Fälle aus 9 außer MCP), `test/test_mcp_async_hint.py` (Hinweis an der Beschreibung, `venv/mcp`).

**Aufbewahrung (14.12.2026):** `api_clear_log` (alle 10 Minuten) löscht Einträge unabhängig vom Status, sobald sie älter sind als `api_setting` `core.process_log.keep_hours`. Der Wert ist eine ganze Zahl von Stunden ab 1, die Vorgabe ist 1. Fehlt die Einstellung oder ist sie ungültig, gilt 1, und das Plugin schreibt eine Warnung ins Log. Bis dahin löschte es nur erfolgreiche Läufe (`10`), immer nach einer Stunde. Ausgenommen sind Einträge mit `status_id=0` und `run_async=-1`, also Aufträge, die noch auf ihren Start warten. `api_process_get_result` findet einen Lauf so lange, wie er aufbewahrt wird, auch einen fehlgeschlagenen. Danach antwortet es mit `NotFound`.
