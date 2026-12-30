# Zusatzdaten eines Datensatzes

Zu jedem Datensatz einer Tabelle mit `sys_row_id` kann es beliebig viele Einträge in `api_record_meta` geben, zum Beispiel „Gelesen“ oder den „Letzten Stand“ als JSON (etwa die letzten MQTT-Meldungen zu einem Eintrag in `api_mqtt_message_bus`). Die Datensatzmaske zeigt sie rechts neben den Eingabefeldern im Bereich „Eigenschaften“ an, nur lesend. Andere Clients lesen sie über die Aktion `api_record_meta_list`.

## 1. Tabelle `api_record_meta`

| Feld | Bedeutung |
|---|---|
| `table_id` | Tabelle des Datensatzes (`api_table.id`) |
| `foreign_sys_row_id` | `sys_row_id` des Datensatzes |
| `user_id` | leer: Eintrag für alle Benutzer, sonst Eintrag dieses Benutzers |
| `meta_type_id` | Typ (`api_record_meta_type`), z. B. 1000 „Gelesen“, 2000 „Letzter Stand“ |
| `value_int`, `value_str`, `value_text` | Wert als Zahl, kurzer Text oder langer Text (z. B. JSON) |
| `created_on` | Zeitpunkt des Eintrags |

Je Datensatz, Benutzer und Typ gibt es höchstens einen Eintrag.

## 2. Aktion `api_record_meta_list`

```
POST /api/v1.0/action/api_record_meta_list
{"table_alias": "api_mqtt_message_bus", "id": 12}
```

`table_alias` ist der Alias der Tabelle (`api_table.alias`). Antwort:

```json
{"items": [{"id": 4711, "type_id": 2000, "type": "Letzter Stand", "user_id": null, "user": null,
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

## 4. Für Plugins

Einträge schreiben Plugins wie bisher mit `api.db` in `api_record_meta` (Tabelle, `foreign_sys_row_id`, Typ, Wert), zum Beispiel die Lösung für OctoPrint. Den Datensatz und die Rechte prüft `api_record_meta_list` mit dem Hilfsmodul `plugins/api_lib_record.py`, das auch die Tabellenaktionen ([table-actions.md](table-actions.md)) nutzen.
