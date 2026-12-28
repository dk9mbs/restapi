# Dokumentation

Übersicht über alle Dokumente in `docs/`.

## Entwicklung

| Dokument | Inhalt |
|---|---|
| [fetchxml.md](fetchxml.md) | Datenzugriff mit FetchXML: Endpunkte, Aufbau, Lesen, Filter, Anlegen, Ändern, Löschen, Verwendung in Python, Rechte und Fehler |
| [plugins.md](plugins.md) | Plugins schreiben: Aufbau und Registrierung (`run_as_caller`), Ereignisse und `params`, betroffene Datensätze bei `update`/`delete` (`affected_record_ids`), alte Werte (`old_value`) bei `update` eines Datensatzes, Änderungen verwerfen (`cancel`), Werte von `before` an `after` weitergeben, Datenzugriff, Rechte, Eingaben, Zugangsdaten, Fehler, Laufzeit, Threads, Inline-Code, andere Plugins als Aktion aufrufen (Job-ID `$async` und `api_process_get_result` bei asynchronen Handlern), eigene Endpunkte, Zeitplan mit Cron oder Sonnenaufgang/-untergang (`api_schedule`, `$sunrise`, `$sunset`), Einmal-Zeitplan (`run_once`), Sprachmodell (`api.ai`), KI-Agenten (`api_ai_agent`, Aktionen `api_ai_agent_execute` und `api_ai_agent_ask`), als MCP-Tool freigeben (`api_mcp_tool`, `input_schema`, `output_schema`), Checkliste |
| [solutions.md](solutions.md) | Eigene Lösungen (Zusatzmodule) mit `tools/solution.py` installieren, aus dem Dateisystem (`-p`) oder aus dem Modul-Store (`list`, `update`, `install`, `upgrade`, `add`): Aufbau des Lösungsordners, Regeln für `install.sql` und `plugins/`, Felder im Standardformular (`control_config`: `disabled`, `hidden`, `default`), Auswahllisten über `SELECTVIEW` (`group_name`, `group_…`), Dropdown mit Suche (`SELECTSEARCH`), Checkliste |
| [xml-import.md](xml-import.md) | XML importieren: Upload mit `/v1.0/import/<format>`, generisches Plugin `api_xml_generic_import`, ein Event pro Element (Pfad als Publisher, Format als Event, `before`/`after`), Parameter und `globals`, Beispiel-Plugins, eigener Import mit `api.xml.read` |
| [ui-shell.md](ui-shell.md) | Oberfläche `/ui/home` im Stil eines SAP-Clients: Navigationsbaum links, Liste oder Maske rechts im `iframe`, Suche im Baum, Zustand im `localStorage`, Adresse im Fragment, Tastatur, Startseite `/ui/start`, Handy-Ansicht mit dem Baum als Schublade (Entwurf, 23.12.2026) |
| [mcp-docs.md](mcp-docs.md) | Diese Doku in Claude nutzen: MCP-Server einrichten, Tool `get_doc`, Resources `docs://` anhängen, Tools mit `output_schema` und asynchrone Tools (`api_process_get_result`), Beispiel-Prompts |

## Betrieb

| Dokument | Inhalt |
|---|---|
| [installation.md](installation.md) | Installation Schritt für Schritt: restapi mit `install.sh` neu installieren und aktualisieren, Module aus dem Modul-Store (`list`, `update`, `install`, `upgrade`, `add`) und aus dem Dateisystem (`-p`), Status der Module, Umstieg von Git-Klonen auf den Store, Skripte, Fehlerbehebung |
| [spec_services_hooks.md](spec_services_hooks.md) | Spezifikation und Umsetzung: Hooks für `tools/services.sh` je Unit und Aktion aus `tools/services.d/`, Aufruf, Umgebungsvariablen, Ausgabe nur bei Fehlern, `*.local.sh` je Instanz, Betrieb ohne Terminal (13.11.2026) |
| [spec_services_standalone.md](spec_services_standalone.md) | Spezifikation und Umsetzung: Schalter `instance.standalone` in `config.py`, `tools/services.sh` steuert auf Entwicklungssystemen `restapi-dev` statt `restapi` (13.11.2026) |
| [sensor-data-archive.md](sensor-data-archive.md) | Messwerte aus `iot_sensor_data` archivieren: als gepackte Datei sichern, prüfen, in Blöcken löschen, Platz freigeben (`OPTIMIZE`, `TRUNCATE`), Archiv lesen und Zeilen zurückholen, Archivtabelle ablösen (26.12.2026) |
| [uwsgi-threads.md](uwsgi-threads.md) | uWSGI mit Threads, `lazy-apps`, `harakiri` und `post-buffering`: Konfiguration über den Abschnitt `uwsgi` in `config.py`, Tests, Deployment und Rollback |

## Änderungen

Zusammenfassungen einzelner Änderungen mit Ausgangslage, Tests und Deployment.

| Dokument | Inhalt |
|---|---|
| [db-connection-reuse.md](db-connection-reuse.md) | Eine DB-Verbindung pro Request statt 3 bis 5 (20.11.2026) |
| [uwsgi-threads.md](uwsgi-threads.md) | Umstellung von uWSGI auf Threads und `lazy-apps` (20.11.2026) |
| [core-plugin-record-ids.md](core-plugin-record-ids.md) | Spezifikation, umgesetzt: Primärschlüssel der betroffenen Datensätze (`affected_record_ids`) für `update`- und `delete`-Plugins, `old_value` ohne Audit-Log, Datensatzrechte mit beliebigem PK (28.11. und 13.12.2026) |
| [architecture-test.md](architecture-test.md) | Spezifikation und Umsetzung: Architekturtest für die Schichtung (`core` → `services` → `shared` → Plugins/`api`/`ui`, `tools/architecture.py`, `test/test_architecture.py`), Regeln für Importe und direktes SQL, R5/R6 für Plugins und Hilfsmodule, Plugins importieren nur `shared` und `plugins` (Stufe 5), Prüfung beim Import einer Lösung, Aufruf per CLI, Auflösung der Schleife `services` ↔ `shared` (29.11., 01.12., 02.12. und 05.12.2026) |
| [plugin-api.md](plugin-api.md) | Spezifikation, alle fünf Stufen umgesetzt (Stufe 5: Plugins importieren nur `shared` und `plugins`, alte Form veraltet): Fassade `api` als viertes Argument von `execute()`, Context-Proxy ohne `get_connection()`, Plugins mit drei Argumenten bleiben lauffähig, Hilfsmodule und Regeln R5/R6 im Architekturtest, Endpunkte als Adresse einer Aktion statt `Resource`-Klassen, Tests der Fassade, Variable `api` in Jinja-Templates, Einführung in Stufen (01.12., 02.12. und 05.12.2026) |
| [mcp-output-schema.md](mcp-output-schema.md) | Spezifikation, umgesetzt: Spalte `output_schema` in `api_mcp_tool`, `outputSchema` und `structuredContent` in `mcpservice.py`, eigene Prüfung des Ergebnisses, Regeln für das Schema, Entscheidung „am Tool, nicht an der Aktion“ (04. und 13.12.2026) |
| [mcp-data-tools.md](mcp-data-tools.md) | Spezifikation, umgesetzt: Datentools des MCP-Servers (`list_tables`, `describe_table`, `query_records`, `get_record`, `insert_record`, `update_record`) als Core-Aktionen (`api_data_query`, `api_data_get`, `api_data_insert`, `api_data_update`) mit Einträgen in `api_mcp_tool`, damit MCP und Agenten dieselben Tools nutzen; Rechte des Aufrufers, ID-Feld aus `api_table`, Wegfall von `DK9MBS_TABLES`, `limit` und `truncated` für `query_records`, Hinweise zum Update (15.12.2026) |
| [process-result.md](process-result.md) | Spezifikation, umgesetzt: Job-ID (`$async`) und Ergebnis für asynchrone Aktionen (Warteschlange und Threads), neue Spalten `output_msg`, `user_id`, `public_error_text` in `api_process_log`, Aktion `api_process_get_result` (bei Agenten mit Verlauf `transcript`), Hinweis für asynchrone MCP-Tools über `api_mcp_async_actions` (05. und 13.12.2026) |
| [ai-agent.md](ai-agent.md) | Spezifikation, erste Stufe der Agenten umgesetzt (16.12.2026), `api_ai_agent_ask` (18.12.2026), alle Fragen entschieden, Tabellen und MQTT als Auslöser offen: KI in der restapi: Fassade `api.ai`, Agenten (`api_ai_agent`, Tools, Kontext aus `api_file` und Lösungen), Tool-Schleife, Zeitplan mit Cron (`api_schedule`), erste Stufe im Hintergrund, direkte Antwort mit `api_ai_agent_ask` (synchron, Zeitbudget `ai.sync_budget_sec`, umgesetzt 18.12.2026), KI als Entwickler, Protokoll in `ai_transcript` (Feld `transcript` in `api_process_get_result`), Lauf als Besitzer (`run_as_caller`), Entscheidungen, Stand der Umsetzung (04. bis 18.12.2026) |
| [core-ai-preparation.md](core-ai-preparation.md) | Spezifikation, umgesetzt: Core-Vorbereitung für die KI in fünf Stufen (Job-ID und Ergebnis asynchroner Aktionen, `output_schema` für MCP-Tools, Zeitplan mit Cron, Kontextordner `ai/`, Fassade `api.ai`), Festlegungen, Abnahmekriterien und Stand der Umsetzung (05. bis 14.12.2026) |
| [module-store.md](module-store.md) | Spezifikation, umgesetzt: Modul-Store mit Katalog `api_solution_store` (GitHub-Repository, Branch/Tag, Unterverzeichnis), Download als Archiv eines festen Commits, `tools/solution.py` als Paketmanager für Dateisystem und Store (`install -p`/`-p`, `install <modul>`/`-s`, `list`, `update`, `upgrade`), Einführung in Stufen (06.12.2026) |
| [mqtt-relay.md](mqtt-relay.md) | Umgesetzt (erste Stufe): Remote-Aktionen zwischen restapi-Instanzen über einen Relay-Broker (MQTT, synchron mit Antwort, asynchrone Zielaktionen mit `accepted` und Abholen über `api_process_get_result`, Präsenz), Tabelle `api_mqtt_broker`, ein `MqttWorker` je Broker in `msgservice.py`, Auswahl der Meldungen nach Inhalt (`payload_regex`), `api.mqtt` mit Broker-Profilen, Plugins `remote_action_send`/`remote_action_receive`, Rechte über Tabellenrechte, Einbindung als MCP-Tool (13.12.2026) |
