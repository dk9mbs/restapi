# Zusatzdaten eines Datensatzes

Zu jedem Datensatz einer Tabelle mit `sys_row_id` kann es beliebig viele Einträge in `api_record_meta` geben, zum Beispiel „Gelesen“ oder den „Letzten Stand“ als JSON (etwa die letzten MQTT-Meldungen zu einem Eintrag in `api_mqtt_message_bus`). Die Datensatzmaske zeigt sie rechts neben den Eingabefeldern im Bereich „Eigenschaften“ an, nur lesend. Andere Clients lesen sie über die Aktion `api_record_meta_list` und schreiben sie mit `api_record_meta_set` und `api_record_meta_delete` (Abschnitt 6).

## 1. Tabelle `api_record_meta`

| Feld | Bedeutung |
|---|---|
| `table_id` | Tabelle des Datensatzes (`api_table.id`) |
| `foreign_sys_row_id` | `sys_row_id` des Datensatzes |
| `user_id` | leer: Eintrag für alle Benutzer, sonst Eintrag dieses Benutzers |
| `meta_type_id` | Typ (`api_record_meta_type`), z. B. 1000 „Gelesen“, 2000 „Letzter Stand“ |
| `value_int`, `value_str`, `value_text` | Wert als Zahl, kurzer Text oder langer Text (z. B. JSON) |
| `created_on` | Zeitpunkt des Eintrags |

Je Datensatz, Benutzer und Typ gibt es höchstens einen Eintrag, auch bei den allgemeinen Einträgen. Dafür sorgt der Unique Key `unique_entry` mit der berechneten Spalte `user_key` (`user_id`, 0 für alle Benutzer). `user_key` ist nicht beschreibbar und fehlt deshalb in der Maske.

Die Typen stehen in `api_record_meta_type` (`id`, `name`, `description`, `allow_client_write`). `description` („Beschreibung KI“) sagt, was ein Eintrag dieses Typs enthält, für Menschen und für die KI. Die Aktion liefert sie mit jedem Eintrag als `type_description`, die Maske zeigt sie als Tooltip an der Überschrift. `basedata.sql` füllt sie für die Typen des Cores nur, wenn sie leer ist. Eigene Texte bleiben stehen. Wer einen neuen Typ anlegt, schreibt die Beschreibung gleich dazu.

Welche Struktur ein Wert konkret hat, zum Beispiel das JSON des „Letzten Stands“, hängt vom Erzeuger ab. Das gehört in die Beschreibung des Datensatzes, der die Einträge schreibt (bei `api_mqtt_message_bus` das Feld „Beschreibung KI“), oder in die Beschreibung der Tabelle (`api_table.description`).

## 2. Aktion `api_record_meta_list`

```
POST /api/v1.0/action/api_record_meta_list
{"table_alias": "api_mqtt_message_bus", "id": 12}
```

`table_alias` ist der Alias der Tabelle (`api_table.alias`). Antwort:

```json
{"items": [{"id": 4711, "type_id": 2000, "type": "Letzter Stand",
            "type_description": "Letzter bekannter Stand zum Datensatz als JSON ...", "user_id": null, "user": null,
            "value_int": null, "value_str": null, "value_text": "{\"state\": \"on\"}",
            "created_on": "2026-12-30T17:23:39"}],
 "truncated": false}
```

1. Der Aufrufer muss den Datensatz lesen dürfen. Ist die Tabelle unbekannt, fehlt das Leserecht oder gibt es den Datensatz nicht, kommt `404`.
2. Die Einträge liest der Server als System. Ein Recht auf `api_record_meta` ist nicht nötig: Wer den Datensatz sehen darf, sieht auch seine Zusatzdaten.
3. Geliefert werden die allgemeinen Einträge (`user_id` leer) und die eigenen des Aufrufers, sortiert nach Typ und Zeitpunkt. Einträge anderer Benutzer sind nicht dabei, auch nicht für Administratoren.
4. Höchstens 100 Einträge. Gibt es mehr, ist `truncated` gleich `true`.
5. Leere Werte kommen als `null`. Tabellen ohne `sys_row_id` liefern eine leere Liste.

Ein Datensatz mit einem Eintrag vom Typ 1001 („Lesen Bestätigt“) ist in allen FetchXML-Abfragen ausgeblendet. Für ihn liefert die Aktion deshalb `404`, und die Maske lässt sich gar nicht öffnen.

## 3. Bereich „Eigenschaften“ in der Datensatzmaske

Die Datensatzmaske (`dataform.htm`, Seitenmodus `dataformupdate` und `dataformupdateclose`) hat zwei Spalten: links die Eingabefelder, rechts den Bereich „Eigenschaften“. Auf schmalen Bildschirmen (unter 992 Pixel) steht der Bereich unter den Feldern. In der Liste und beim Anlegen eines Datensatzes gibt es ihn nicht.

- Das Skript `wwwroot/js/restapi_record_meta.js` (in `api_file`, aus `basedata.sql`) ruft beim Laden `api_record_meta_list` auf. Die Oberfläche ist dabei nur ein Client wie jeder andere.
- Ohne Einträge bleibt der Bereich ausgeblendet, und die Felder haben die volle Breite.
- Je Eintrag: der Typ als Überschrift (bei Einträgen je Benutzer mit dem Benutzernamen), der Wert (`value_text`, sonst `value_str`, sonst `value_int`) und darunter der Zeitpunkt.
- JSON erscheint eingerückt. Lange oder mehrzeilige Werte sind aufklappbar.
- Alle Werte werden als Text eingesetzt, nie als HTML.
- Nur lesend, ohne Blättern.

## 4. MCP-Tool `get_record_meta`

`basedata.sql` legt in `api_mcp_tool` das Tool `get_record_meta` an (Aktion `api_record_meta_list`, nur lesend, `is_agent_default=-1`, mit `output_schema`). So finden Claude und die KI-Agenten die Zusatzdaten:

1. **Finden:** Die Beschreibung des Tools nennt die Zusatzdaten und den Typ „Letzter Stand“. Die Tabelle `api_record_meta` selbst muss der MCP-Benutzer nicht sehen.
2. **Datensatz:** Die KI sucht den Datensatz wie gewohnt mit `list_tables`, `query_records` oder `get_record` und ruft dann `get_record_meta` mit `table_alias` (der `table` aus `list_tables`) und `id` auf.
3. **Verstehen:** Jeder Eintrag bringt `type` und `type_description` mit. Den Aufbau eines JSON-Werts erklärt die Beschreibung des Datensatzes oder der Tabelle (Abschnitt 1).

Rechte: Der MCP-Benutzer braucht Leserecht auf die Tabelle des Datensatzes, zum Beispiel `api_mqtt_message_bus` für die Gruppe `mcp` (id 101) in `api_group_permission`. Ohne dieses Recht kommt `404`. Neue Tools lädt der MCP-Dienst beim Start oder mit `systemctl reload restapi-mcp.<instance>.service`.

## 5. Für Plugins

Einträge schreiben Plugins wie bisher mit `api.db` in `api_record_meta` (Tabelle, `foreign_sys_row_id`, Typ, Wert), zum Beispiel die Lösung für OctoPrint. Den Datensatz und die Rechte prüft `api_record_meta_list` mit dem Hilfsmodul `plugins/api_lib_record.py`, das auch die Tabellenaktionen ([table-actions.md](table-actions.md)) nutzen.

## 6. Schreiben: Aktionen `api_record_meta_set` und `api_record_meta_delete`

```
POST /api/v1.0/action/api_record_meta_set
{"table_alias": "api_mqtt_message_bus", "id": 12, "type_id": 1000, "scope": "user", "value_int": 1}
```

| Feld | Bedeutung |
|---|---|
| `table_alias`, `id` | Datensatz, wie bei `api_record_meta_list` |
| `type_id` | Typ (`api_record_meta_type.id`) |
| `scope` | `user` (Vorgabe): Eintrag des Aufrufers, `all`: Eintrag für alle Benutzer |
| `value_int`, `value_str`, `value_text` | Wert, alle optional |

Antwort: `{"id": 4711, "created": true}`. Gibt es den Eintrag schon, wird er ersetzt (`created` ist `false`): Nicht genannte Werte werden `null`, `created_on` ist der Zeitpunkt des letzten Schreibens.

`api_record_meta_delete` nimmt dieselben Felder ohne Werte und antwortet mit `{"deleted": true}`, oder mit `false`, wenn es keinen Eintrag gab.

1. **Rechte:** Der Aufrufer muss den Datensatz lesen dürfen (sonst `404`). `scope` `all` braucht zusätzlich das Änderungsrecht auf die Tabelle des Datensatzes (sonst `403`). Ein Recht auf `api_record_meta` ist nicht nötig, der Server schreibt als System.
2. **Freigabe je Typ:** Clients schreiben nur Typen mit `allow_client_write=-1` (Maske der Typen: „Clients dürfen schreiben“), sonst `403`. Im Core ist nur 1000 („Gelesen“) freigegeben. `basedata.sql` setzt das nur beim ersten Mal, eine eigene Einstellung bleibt stehen. Plugins schreiben mit `api.db` unabhängig davon.
3. **Typ 1001** („Lesen Bestätigt“) blendet den Datensatz für alle Benutzer aus, auch bei einem Eintrag je Benutzer. Danach liefert auch `api_record_meta_delete` `404`. Diesen Typ deshalb nicht freigeben.
4. **Benutzer:** Den setzt immer der Server. Einträge für einen anderen Benutzer sind nicht möglich.
5. **Ungültige Werte** ergeben `400`: `value_int` muss eine ganze Zahl sein (32 Bit), `value_str` hat höchstens 100 Zeichen, `value_text` höchstens 65535 Bytes. JSON kommt als Text in `value_text`. Nicht speicherbar sind Steuerzeichen, Emojis und die Texte `null` und `None` allein. Ein leerer Text wird `null`.

**Update:** Gibt es aus der Zeit vor `unique_entry` mehrere allgemeine Einträge zu einem Datensatz und Typ, bricht `install.sql` mit `Duplicate entry` ab, gelöscht wird nichts. Die doppelten Einträge findet:

```sql
SELECT foreign_sys_row_id, meta_type_id, COUNT(*) FROM api_record_meta
WHERE user_id IS NULL GROUP BY foreign_sys_row_id, meta_type_id HAVING COUNT(*)>1;
```

Tests: `test/test_record_meta.py`, `test/test_record_meta_set.py`.
