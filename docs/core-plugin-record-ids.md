# Spezifikation: Betroffene Datensätze für Plugins bei `update` und `delete` (restapi-Core)

Stand: 28.11.2026 · Status: umgesetzt, 4.5 am 13.12.2026 nachgezogen · Repository: restapi (Core) · Auslöser: IoTSensorNet, `iot-room.md`, Abschnitt 5

## 1. Problem

Ein Plugin auf eine Tabellenänderung bekommt in `params` nur `{"data": command_builder.get_sql_fields()}` (`services/database.py`, `DatabaseServices.exec`). Das sind die Felder, die die Anweisung **setzt**:

| Anweisung | Inhalt von `params['data']` im `before`-Lauf | Welcher Datensatz? |
|---|---|---|
| `insert` | alle gesetzten Felder | bekannt (eigene Werte; die neue ID steht im `after`-Lauf in `params['data'][<id_field>]`) |
| `update` | nur die geänderten Felder | **unbekannt**, die ID steht nur im Filter |
| `delete` | leer | **unbekannt**, die ID steht nur im Filter |

Beispiele:
- `PUT /api/v1.0/data/iot_device/<id>` baut über `build_fetchxml_by_alias` eine FetchXML mit `<filter><condition field="id" value="<id>"/></filter>`. Die ID landet nicht in `get_sql_fields()`.
- `DELETE /api/v1.0/data/iot_room/<id>` erzeugt eine `delete`-Anweisung ohne `<fields>`. `params['data']` ist `{}`.
- Eine FetchXML-`update` mit beliebigem Filter (z. B. `status_id='new'`) kann mehrere Datensätze ändern. Ein Plugin erfährt davon nichts.

Ein `before`-Plugin kann deshalb keine Regel prüfen, die vom **gespeicherten** Zustand des Datensatzes abhängt. Es kann auch nicht auf das Löschen eines bestimmten Datensatzes reagieren. Das `after`-Plugin hat dasselbe Problem.

Das Plugin selbst kann die IDs nicht ermitteln. Es bekommt den Parser nicht, und nach den Regeln aus `docs/plugins.md` darf es kein SQL direkt ausführen.

### Wer das braucht

IoTSensorNet, Spezifikation `iot-room.md`:
- 5.1 `iot_device_room_check` (Update): Ändert ein Request nur `room_id` oder nur `location_id`, muss das Plugin den gespeicherten anderen Wert des Aktors lesen.
- 5.2 `iot_room_location_check`: Prüft beim Standortwechsel eines Raums dessen Aktoren. Dafür braucht es die ID des Raums.
- 5.3 `iot_room_delete_check`: Zählt beim Löschen die Sensoren und Aktoren des Raums. Dafür braucht es die ID des Raums.

Dasselbe Muster ist allgemein nützlich, z. B. für Löschschutz, Konsistenzregeln über Tabellen hinweg und Aufräumen nach dem Löschen.

## 2. Ziel

Bei `update` und `delete` bekommen `before`- und `after`-Plugins die Primärschlüssel der Datensätze, auf die die Anweisung wirkt.

## 3. Abgrenzung

- Bei `insert` und `select` ändert sich nichts.
- Der Inhalt von `params['data']` bleibt unverändert, denn daraus wird das SQL gebaut.
- Es werden keine alten Feldwerte mitgeliefert, nur die IDs. Was ein Plugin braucht, liest es selbst über `DatabaseServices.exec()`. `old_value` wurde damals nur bei aktivem Audit-Log befüllt. Das ist inzwischen umgesetzt (siehe 9).
- Das bestehende Verhalten von `cancel` bleibt unverändert.

## 4. Vorschlag

### 4.1 Neuer Schlüssel `params['affected_record_ids']`

```python
params={"data": command_builder.get_sql_fields()}
# neu, nur bei UPDATE/DELETE und nur wenn Plugins registriert sind:
params["affected_record_ids"]=[<pk>, <pk>, ...]
params["id_field_name"]="<pk-spalte>"
```

- **Primärschlüssel:** Der PK heißt nicht immer `id`. Maßgeblich ist `api_table.id_field_name` der Haupttabelle. `DatabaseServices.exec` liest ihn bereits über `read_table_meta()` und übergibt ihn an den Parser. Im Code darf `id` nirgends fest stehen.
- **Typ:** Liste der Werte dieser Spalte, so wie sie aus der Datenbank kommen. Der Typ folgt `api_table.id_field_type` (`Int` → int, `String` → str). JSON-fähig, denn `params` wird in `api_process_log.request_msg` gespeichert.
- **`params['id_field_name']`:** Name der PK-Spalte, damit das Plugin ihn nicht selbst über `read_table_meta()` nachlesen muss. Er wird zusammen mit `affected_record_ids` gesetzt.
- **Inhalt:** die Datensätze, auf die der `WHERE`-Teil der Anweisung **vor** ihrer Ausführung passt. Das ist derselbe Filter, einschließlich der Datensatzrechte (`_get_record_permission_clause`), wenn sie für die Anweisung gelten.
- **Leere Liste:** Der Filter trifft keinen Datensatz.
- **Fehlt der Schlüssel:** Es gibt keine Plugins für das Ereignis, oder es ist ein `insert` oder `select`. Plugins lesen deshalb immer mit `params.get('affected_record_ids')`.
- **Gleiches Objekt im `after`-Lauf:** Die Liste beschreibt weiterhin die Datensätze vor der Anweisung. Nach einem `delete` gibt es sie nicht mehr.

### 4.2 Wann die IDs ermittelt werden

In `DatabaseServices.exec`, nach dem Rechte-Check und vor `handler.execute('before', params)`:

1. Nur wenn `get_sql_type()` `UPDATE` oder `DELETE` ist.
2. Nur wenn `Plugin` für `(main_alias, sql_type)` mindestens ein aktives Plugin hat, egal ob `before` oder `after`. Dazu bekommt `Plugin` eine Methode wie `has_plugins()`, die auf die schon gelesene Liste `self._plugins` schaut. So entsteht für Tabellen ohne Plugins keine zusätzliche Abfrage. Das ist wichtig für häufige Updates wie `iot_sensor.last_value` bei jedem Messwert.
3. Die IDs werden immer über die eigene Abfrage aus 4.3 ermittelt, auch bei aktivem Audit-Log (`enable_audit_log`). Das `SELECT` des Audit-Logs läuft über `get_select()` und trifft deshalb nicht dieselbe Menge wie die Anweisung (siehe 4.3).

```python
handler=Plugin(context, command_builder.get_main_alias(), command_builder.get_sql_type())

if command_builder.get_sql_type().upper() in ('UPDATE','DELETE') and handler.has_plugins():
    sql_ids, paras_ids=command_builder.get_select_ids(id_field_name, max_affected_record_ids+1)
    if sql_ids!=None:
        rows=exec_raw_sql(context, sql_ids, paras_ids, 0, False)
        # affected_record_ids, id_field_name bzw. affected_record_ids=None und affected_record_ids_truncated=True setzen (4.4)

cancelled=handler.execute('before', params)
```

### 4.3 Wie die IDs ermittelt werden

- Neue Parser-Methode `get_select_ids(id_field_name, limit)`. Sie liefert `(sql, params)` für `SELECT <alias>.<id_field_name> AS <id_field_name> FROM <main_table> <alias> WHERE <derselbe where> LIMIT <limit>`, mit denselben WHERE-Parametern wie die eigentliche Anweisung. `id_field_name` kommt aus `api_table` (4.1).
- **Nicht über `get_select()`:** Nach `parse()` steht in `FetchXmlParser` `_only_unreaded=True`. Deshalb hängt `get_select()` einen Filter auf `api_record_meta` an, den `UPDATE`/`DELETE` nicht haben. Dazu kommen das `LIMIT` des Paging, und bei `*` werden `_sql_select` und `_sql_table_join` für die Lookups umgebaut. Das Ergebnis wäre eine andere Menge. `get_select_ids()` baut die Abfrage deshalb wie `get_delete()` direkt aus dem WHERE-Teil. Der Filter `_only_unreaded` selbst bleibt unverändert.
- **FetchXmlParser** (die Klasse erbt auch `FetchSqlParser`): Vorher `self._sql_where=self._get_record_permission_clause(self._sql_where)`. Das ist dank `_record_permission_applied` idempotent, auch wenn danach `get_sql()` läuft. Parameter: `_sql_parameters_where`.
- **OrmParser:** `SELECT <id_field_name> FROM <main_table> WHERE <_where>` mit `_query_vars`, ohne Alias wie dort beim `DELETE`.
- **BaseParser:** liefert `None`, dann fehlen `params['affected_record_ids']` und `params['id_field_name']`.
- Ausgeführt wird über die Core-Funktion `exec_raw_sql` (`core/sql.py`) auf der Verbindung des `context`. Es gibt keine eigene Verbindung und keinen eigenen Commit.
- **Gleichzeitige Änderungen:** Zwischen dem `SELECT` und dem `UPDATE`/`DELETE` kann ein anderer Request Datensätze ändern. Für die Plausibilitätsprüfungen aus IoTSensorNet reicht das, der FK bleibt die letzte Absicherung. Optional `SELECT ... FOR UPDATE`, siehe offene Frage 8.2.

### 4.4 Große Datenmengen

Ein `delete` oder `update` mit breitem Filter kann sehr viele Datensätze treffen, z. B. das automatische Löschen alter Messwerte. Die Liste würde dann in jedem Plugin-Lauf als JSON in `api_process_log` gespeichert.

Vorschlag:
- Obergrenze über die Einstellung `core.plugin.max_affected_record_ids` (`api_setting`, Vorgabe 1000).
- Die Abfrage läuft mit `LIMIT max_affected_record_ids+1`. Kommen mehr als `max_affected_record_ids` Zeilen zurück, ist die Grenze überschritten. So wird bei einem großen `delete` nicht alles gelesen.
- Passen mehr Datensätze auf den Filter, wird `params['affected_record_ids']=None` gesetzt, zusätzlich `params['affected_record_ids_truncated']=True`.
- Ein Plugin, das die IDs zwingend braucht, entscheidet dann selbst: abbrechen (Exception) oder ignorieren.

### 4.5 Datensatzrechte mit beliebigem PK

`_get_record_permission_clause()` (`core/baseparser.py`) setzte anfangs die Spalte `id` fest ein: `api_fn_rec_permission(..., <alias>.id, 'READ')`. Bei einer Tabelle mit `enable_record_permission` und einem anders benannten PK schlug die Anweisung mit einem SQL-Fehler fehl. `get_select_ids()` verwendet dieselbe Klausel und hatte denselben Fehler.

Entscheidung vom 28.11.2026: Das Feature wird ohne diesen Fix umgesetzt, der Fix folgt später (Issue [#167](https://github.com/dk9mbs/restapi/issues/167)).

**Umgesetzt am 13.12.2026:** Die Klausel nimmt `id_field_name` aus `self._table_aliases[alias]['meta']` (die ganze `api_table`-Zeile), ohne Eintrag weiter `id`. Alias und Spaltenname werden wie in `get_select_ids()` als Bezeichner geprüft. Tests: `test/test_record_permission_pk.py` (`select` über FetchXML und FetchSQL, `update`, `delete` und `get_select_ids()` mit Int-PK, String-PK, unverändertes Verhalten bei `id`).

Die Anweisung läuft damit auch bei einem String-PK. `api_fn_rec_permission` vergleicht den Wert aber nur mit `api_group_rec_permission.record_id_int`. Freigaben für String-PKs (`record_id_str`) werden deshalb noch nicht berücksichtigt, solche Datensätze sind nicht sichtbar. Das ist ein eigenes Folgethema (9).

### 4.6 Eigenheit im `after`-Lauf

Nach der Anweisung setzt `DatabaseServices.exec` `params['data'][<id_field_name>]['value']` auf `context.get_last_inserted_id()`, wenn der Schlüssel fehlt. Das passiert für alle Anweisungen, nicht nur bei `insert`. Bei `update`/`delete` steht dort deshalb meist `0` und nicht die ID des Datensatzes. Plugins nehmen bei `update`/`delete` die IDs aus `params['affected_record_ids']`.

Ob dieser Wert künftig nur bei `insert` gesetzt wird, ist eine eigene Verhaltensänderung (siehe 9).

## 5. Beispiel im Plugin

```python
def execute(context, plugin_context, params):
    ids=params.get('affected_record_ids')
    if ids==None:
        if params.get('affected_record_ids_truncated'):
            raise Exception("Zu viele Datensätze für die Prüfung")
        return

    for room_id in ids:
        _check_room_can_be_deleted(context, room_id)
```

## 6. Kompatibilität

- Bestehende Plugins lesen nur `params['data']` bzw. `params['input']` und sind nicht betroffen.
- `params` wird um einen Schlüssel auf oberster Ebene erweitert. Das entspricht der Regel aus `plugins.md` („Von `before` an `after` weitergeben“). Plugins dürfen `affected_record_ids`, `id_field_name` und `affected_record_ids_truncated` deshalb nicht als eigene Schlüssel verwenden. Ein kurzer `grep` über die Plugins der Lösungen (restapi, IoTSensorNet, tuxlog, restapi.bank, ...) klärt das vor der Umsetzung.
- Zusätzlicher Aufwand entsteht nur bei `update`/`delete` auf Tabellen mit registrierten Plugins: ein `SELECT` über den Primärschlüssel.
- Asynchrone Plugins bekommen dieselbe Liste, weil `params` beim Start übergeben wird.

## 7. Dokumentation

- `docs/plugins.md`, Tabelle „Ereignisse und `params`“, Zeile „Tabellenänderung“: `params['affected_record_ids']` bei `update`/`delete` beschreiben, mit Fehlen, leerer Liste und Obergrenze.
- Hinweis bei „Von `before` an `after` weitergeben“: `affected_record_ids`, `id_field_name` und `affected_record_ids_truncated` sind reservierte Schlüssel.
- Hinweis auf 4.6: Bei `update`/`delete` gilt `params['data'][<id_field_name>]` im `after`-Lauf nicht als ID des Datensatzes.
- `docs/index.md` nur, falls ein neues Dokument entsteht.

## 8. Offene Fragen

1. **Nur IDs oder auch die alten Datensätze?** IDs halten `api_process_log` klein, und das Plugin liest gezielt. Alte Datensätze würden Abfragen in Plugins sparen, wären aber bei breiten Tabellen groß. Vorschlag: nur IDs.
2. **`SELECT ... FOR UPDATE`?** Sperrt die Datensätze bis zum Commit und macht die Prüfung exakt, kann aber bei langen Requests Sperren halten. Vorschlag: zunächst ohne.
3. **Obergrenze:** Ist 1000 als Vorgabe passend, und soll sie über `api_setting` oder fest im Code stehen?
4. **Datensatzrechte:** Soll die Abfrage dieselben Rechte anwenden wie die Anweisung? Vorschlag: ja, damit die Liste genau die Datensätze enthält, die die Anweisung tatsächlich ändert.
5. **Name des Schlüssels (entschieden am 28.11.2026):** `affected_record_ids`, dazu `affected_record_ids_truncated` und `id_field_name`. Der Name ist unabhängig vom Namen der PK-Spalte.

## 9. Folgethemen

- `old_value` in `params['data']` unabhängig vom Audit-Log befüllen. **Umgesetzt (19.12.2026)** für `update` genau eines Datensatzes: `DatabaseServices._set_old_values()` liest ihn über `BaseParser.get_select_record()` anhand von `affected_record_ids`. Bei mehreren Datensätzen bleibt `old_value` `None`. Beschreibung in `plugins.md`, „Alte Werte bei `update`“.
- Das `SELECT` des Audit-Logs läuft über `get_select()`. Es trifft deshalb nicht genau die Datensätze des `UPDATE` (Filter `_only_unreaded`, Paging, Reihenfolge zu den Datensatzrechten, siehe 4.3).
- `params['data'][<id_field_name>]` im `after`-Lauf nur bei `insert` setzen (4.6).
- `api_fn_rec_permission` auch mit `record_id_str` vergleichen, damit Freigaben für String-PKs wirken (4.5).

## 10. Tests (restapi `test/`)

Mit einem Test-Plugin, das `params` in eine Testtabelle oder ein Modul-Attribut für den Test schreibt (wie bei den bestehenden Plugin-Tests in `test/integrationtest.sh`):

1. `update` über die ID: `params['affected_record_ids']==[<id>]` in `before` und `after`.
2. `update` mit Filter auf mehrere Datensätze: alle IDs, Reihenfolge egal.
3. `update` mit Filter ohne Treffer: `params['affected_record_ids']==[]`.
4. `delete` über die ID: `params['affected_record_ids']==[<id>]`, `params['data']=={}` im `before`-Lauf.
5. Tabelle ohne Plugins: `params` hat keinen Schlüssel `affected_record_ids`, und es wird kein zusätzliches `SELECT` ausgeführt.
6. `insert` und `select`: kein Schlüssel `affected_record_ids`.
7. Mehr Treffer als `core.plugin.max_affected_record_ids`: `affected_record_ids is None`, `affected_record_ids_truncated==True`.
8. Mit aktivem Audit-Log: gleiches Ergebnis wie ohne.
9. Alle drei Parser: `FetchXmlParser`, `FetchSqlParser`, ORM.
10. `cancel` in `before`: Die Anweisung entfällt, und `params['affected_record_ids']` war trotzdem gesetzt.
11. Tabelle mit anders benanntem PK (nicht `id`, z. B. String-PK): `params['id_field_name']` ist der Name aus `api_table`, `params['affected_record_ids']` enthält dessen Werte.
12. Dasselbe mit `enable_record_permission` (4.5, `test/test_record_permission_pk.py`).

## 11. Auswirkung auf IoTSensorNet

Sobald die Erweiterung in der restapi verfügbar ist, setzt `iot-room.md` darauf auf:
- 5.1 bei `update`: Für jede ID in `params['affected_record_ids']` fehlende Werte von `room_id` und `location_id` aus dem gespeicherten Aktor lesen.
- 5.2 und 5.3: Für jede ID in `params['affected_record_ids']` prüfen.
- In `iot-room.md` unter Deployment ergänzen: „Benötigt die restapi mit `params['affected_record_ids']`“ (wie beim Throttle der Hinweis auf das Plugin-Cancel).
