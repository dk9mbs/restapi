# Tabellenaktionen

Tabellenaktionen sind Aktionen, die an einer Tabelle hängen und für einen einzelnen Datensatz aufgerufen werden, zum Beispiel „Rechnung senden“ für einen Datensatz in `bank_item`. Die Verknüpfung liegt auf dem Server in der Tabelle `api_table_action` und nicht in einer Oberfläche. So kann jeder Client die Aktionen über HTTP nutzen: die eigene UI, eine fremde UI, ein Skript oder ein MCP-Client.

Ausgeführt wird immer eine gewöhnliche Aktion (`api_event_handler` mit `event='execute'`), wie bei den Zeitplänen (`api_schedule.action`). Dieselbe Aktion lässt sich also auch aus einem Zeitplan, mit `api.action.call` oder direkt über `/v1.0/action/<action>` aufrufen.

## 1. Tabelle `api_table_action`

| Feld | Bedeutung |
|---|---|
| `table_id` | Tabelle (`api_table.id`), an der die Aktion hängt |
| `name` | Technischer Schlüssel, eindeutig je Tabelle, nur `a-z`, `0-9` und `_`. Clients rufen die Aktion mit diesem Namen auf |
| `label` | Anzeigetext, leer beim Anlegen wird `name` übernommen |
| `description` | Was die Aktion tut, z. B. für einen Tooltip |
| `action` | Name der Aktion (`publisher` in `api_event_handler`) |
| `input` | Statisches JSON-Objekt, das in `params['input']` der Aktion landet |
| `permission` | Recht, das der Aufrufer auf der Tabelle braucht: `read` (Standard) oder `update` |
| `accept_client_data` | `-1`: Die Aktion nimmt Daten des Clients an (`client_data`, siehe Abschnitt 3a). Standard `0` |
| `position` | Reihenfolge in der Liste |
| `is_enabled` | `-1` aktiv, `0` aus |
| `solution_id` | Lösung, zu der die Zeile gehört |

Pflegen dürfen die Tabelle nur Administratoren (Oberfläche: „Tabellenaktionen“). Es gibt keine Gruppenrechte. Clients lesen die Aktionen über `api_table_action_list`.

Beim Anlegen und Ändern prüft das Plugin `api_table_action_validate`:
- `name` hat das richtige Format.
- `action` hat einen aktiven `execute`-Handler.
- `input` ist ein JSON-Objekt und enthält weder `table_alias` noch `id` noch `client_data`.
- `permission` ist `read` oder `update`.

## 2. Aktionen auflisten: `api_table_action_list`

```
POST /api/v1.0/action/api_table_action_list
{"table_alias": "bank_item"}
```

`table_alias` ist der Alias der Tabelle (`api_table.alias`), nicht der physische Tabellenname.

Antwort:

```json
{"table_alias": "bank_item",
 "actions": [{"name": "send_invoice", "label": "Rechnung senden",
              "description": "Schickt die Rechnung per Mail", "permission": "read",
              "accept_client_data": false, "position": 100}]}
```

Die Liste enthält nur Aktionen, die
- aktiv sind und einen aktiven Handler haben,
- der Aufrufer ausführen darf: Leserecht auf die Tabelle, bei `permission=update` zusätzlich das Änderungsrecht.

Sortiert wird nach `position`, dann nach `name`. Ist die Tabelle unbekannt oder fehlt das Leserecht, kommt `404`.

## 3. Aktion ausführen: `api_table_action_execute`

```
POST /api/v1.0/action/api_table_action_execute
{"table_alias": "bank_item", "id": 4711, "name": "send_invoice", "input": {"copy": true}}
```

`input` ist optional und muss ein JSON-Objekt sein. Ablauf:

1. Die Tabelle muss bekannt sein, und der Aufrufer muss sie lesen dürfen, sonst `404`.
2. Die Tabellenaktion muss es für diese Tabelle geben, aktiv und mit aktivem Handler, sonst `404`.
3. Bei `permission=update` braucht der Aufrufer das Änderungsrecht auf die Tabelle, sonst `403`.
4. Der Datensatz wird mit den Rechten des Aufrufers gelesen. Gibt es ihn nicht, kommt `404`.
5. Die Eingabe der Aktion wird zusammengesetzt, spätere Werte überschreiben frühere:
   1. `input` der Zeile in `api_table_action`,
   2. `input` des Aufrufers,
   3. `table_alias` und `id` (Wert des ID-Felds aus dem gelesenen Datensatz). Diese beiden setzt immer der Server.
   4. `client_data`, nur bei `accept_client_data=-1` (Abschnitt 3a).
6. Die Aktion läuft mit den Rechten des Aufrufers. Ihr `output` ist die Antwort. Bei asynchronen Handlern enthält er `$async` mit `process_id`, das Ergebnis holt man dann mit `api_process_get_result` ab ([process-result.md](process-result.md)).

Fehler kommen wie bei jeder Aktion zurück: `400`, `403`, `404` mit dem Text des Plugins, sonst `500` mit einer allgemeinen Meldung.

## 3a. Daten des Clients: `client_data`

Ein Client kann der Aktion Daten mitgeben, die nicht (oder noch nicht) in der Datenbank stehen, zum Beispiel alle Felder seiner Eingabemaske:

```
POST /api/v1.0/action/api_table_action_execute
{"table_alias": "api_user", "id": 1, "name": "echo",
 "client_data": {"username": "noch nicht gespeichert", "__copies": "2"}}
```

- **Nur mit Freigabe:** Die Aktion bekommt `client_data` nur, wenn ihre Zeile `accept_client_data=-1` hat, als `params['input']['client_data']`. Sonst verwirft der Server die Daten, auch wenn sie im `input` des Aufrufers stehen. Ohne `client_data` im Aufruf fehlt der Schlüssel.
- **Format:** `client_data` muss ein JSON-Objekt sein, sonst `400`.
- **Inhalt:** beliebig. Das können gespeicherte Felder sein, geänderte und noch nicht gespeicherte Werte, oder virtuelle Felder, die beim Speichern ignoriert werden (z. B. mit `__` am Anfang) und nur die Aktion auswertet. Die eigene Oberfläche schickt alle Felder der Maske, die Werte als Text (`"0"`, `"-1"`, `""`).
- **Ungeprüft:** Die Daten kommen vom Client. Der Server prüft weder Felder noch Rechte daran. Geprüft wird wie bisher nur der gespeicherte Datensatz (Leserecht, `permission`). Den gespeicherten Stand liest die Aktion bei Bedarf selbst (`api.db.by_alias(table_alias, id=id)`). Will sie etwas speichern, geht das über `api.db` mit den Rechten des Aufrufers, mit den normalen Prüfungen und Plugins.
- **Protokoll:** Wie jede Eingabe einer Aktion steht `client_data` im Prozessprotokoll (`api_process_log`).

## 4. Beispiel `echo` auf `api_user`

`basedata.sql` legt die Aktion `api_table_action_demo` als Inline-Code (Handler mit `api_exec_inline_code`, siehe [plugins.md](plugins.md), „Inline-Code“) und die Tabellenaktion `echo` an der Tabelle `api_user` an (statisches `input`: `{"example": true}`, `permission=read`). Die Aktion gibt ihre Eingabe und den angemeldeten Benutzer zurück. So sieht man, was beim Plugin ankommt:

```
POST /api/v1.0/action/api_table_action_execute
{"table_alias": "api_user", "id": 1, "name": "echo", "input": {"b": 2}}
```

```json
{"message": "Tabellenaktion für api_user 1",
 "input": {"example": true, "b": 2, "table_alias": "api_user", "id": 1},
 "username": "root"}
```

Das Beispiel hat `accept_client_data=-1`: In der Oberfläche siehst du in der Antwort unter `input.client_data` alle Felder der Maske. Den Code findest du in `api_event_handler.inline_code` (Publisher `api_table_action_demo`). Er eignet sich als Vorlage für eigene kleine Tabellenaktionen ohne eigenes Modul. Wer das Beispiel nicht braucht, schaltet die Tabellenaktion mit `is_enabled=0` ab. Ein erneuter Lauf von `basedata.sql` legt Handler und Zeile nicht wieder an und überschreibt weder den Code noch `is_enabled`.

## 5. Eine Tabellenaktion anlegen

1. Die Aktion als Plugin schreiben und registrieren ([plugins.md](plugins.md)). Das Plugin liest `params['input']['table_alias']` und `params['input']['id']`:

   ```python
   def execute(context, plugin_context, params, api):
       input=params['input']
       record=api.db.by_alias(input['table_alias'], id=input['id']).get_result()
       ...
       params['output']['message']="Rechnung gesendet"
   ```

   ```sql
   INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
       VALUES ('bank_send_invoice','bank_send_invoice','execute','before',1);
   ```

2. Eine Zeile in `api_table_action` anlegen:

   ```sql
   INSERT INTO api_table_action(table_id,name,label,action,permission)
       SELECT id,'send_invoice','Rechnung senden','bank_send_invoice','read' FROM api_table WHERE alias='bank_item';
   ```

Die Prüfung durch den Server ersetzt nicht die Prüfung in der Aktion: Die Aktion ist auch direkt über `/v1.0/action/<action>` erreichbar. Was sie fachlich voraussetzt, prüft sie selbst.

## 6. Umstellung

Frühere Versionen der Tabelle hatten statt `action` das Feld `event_handler_id`. `install.sql` übernimmt bei bestehenden Zeilen den `publisher` dieses Handlers als `action` und löscht das Feld danach.

## 7. Menü in der Oberfläche

Die Datensatzmaske (`dataform.htm`, Seitenmodus `dataformupdate` und `dataformupdateclose`) hat in der Menüleiste den Punkt „Aktionen“. In der Liste und beim Anlegen eines neuen Datensatzes gibt es ihn nicht. Die Oberfläche ist dabei nur ein Client wie jeder andere: Das Skript `wwwroot/js/restapi_table_actions.js` (in `api_file`, aus `basedata.sql`) ruft beim Laden `api_table_action_list` auf und füllt das Menü. Ohne Aktionen bleibt der Punkt ausgeblendet.

- **Auswahl:** Ein Klick ruft `api_table_action_execute` mit `table_alias`, `id` und `name` auf. `description` erscheint als Tooltip.
- **Daten der Maske:** Hat die Aktion `accept_client_data`, schickt das Menü alle Felder der Maske als `client_data` mit (Funktion `formToJson()` in `restapi_form.js`, die auch `saveRecord()` nutzt). Dazu gehören auch versteckte Felder wie `__action`.
- **Ungespeicherte Änderungen:** Bei Aktionen ohne `accept_client_data` fragt das Menü nach, wenn die Maske „Changes are not saved!“ zeigt. Die Aktion arbeitet dann mit dem gespeicherten Datensatz, nicht mit den Werten in der Maske.
- **Ergebnis:** Es erscheint als Meldung über der Maske, grün bei Erfolg, rot bei einem Fehler mit dem Text des Plugins. Angezeigt wird `message`, wenn die Aktion ein solches Feld als Text liefert, bei asynchronen Handlern die Job-ID aus `$async`, sonst der ganze `output` als JSON.

## 8. Offen

- Aktionen für mehrere Datensätze (`ids`) und ein Bestätigungstext.
- Eigene REST-Routen je Tabellenaktion gibt es bewusst nicht. Alles läuft über `/v1.0/action/<action>`.
