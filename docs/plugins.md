# Plugins schreiben

Leitfaden für Plugins in der restapi und in den Zusatzmodulen (IoTSensorNet, tuxlog, restapi.bank, ...). Er beschreibt, wie Plugins aufgerufen werden und worauf du beim Schreiben achten solltest.

## Aufbau

Ein Plugin ist ein Python-Modul mit einer Funktion `execute()` und optional einer Funktion `config()`:

```python
def config():
    return {"raise_exception": False}

def execute(context, plugin_context, params, api):
    rs=api.db.fetchxml(xml)
    api.log.info("fertig")
```

| Parameter | Inhalt |
|---|---|
| `context` | Context-Proxy: Benutzer, Session, Request-Argumente und `get_userdata`/`set_userdata`. Ohne `get_connection()`, `commit()` und andere Methoden für Verbindung und Transaktion |
| `plugin_context` | Infos zum Aufruf: `publisher`, `trigger`, `type`, `process_id`, `config` (JSON aus `api_event_handler.config`), `cancel` (siehe [Änderungen verwerfen](#änderungen-verwerfen)) und `response` |
| `params` | Die Daten des Ereignisses (siehe unten) |
| `api` | Die Fassade: alles, was ein Plugin aus der restapi braucht (siehe [Die Fassade `api`](#die-fassade-api)) |

Ein Plugin der neuen Form importiert nichts aus `core/` oder `services/`. Modelle kommen weiter aus `shared.model`, Hilfsmodule (`*_lib_*`) werden direkt importiert.

**Alte Form mit drei Argumenten (veraltet):** `def execute(context, plugin_context, params)` läuft weiter. Ein solches Plugin bekommt wie bisher den echten `Context` und kein `api`. Seit 05.12.2026 (Stufe 5) dürfen aber alle Module in `plugins/`, auch Plugins der alten Form und Hilfsmodule, nur noch aus `shared` und `plugins` importieren. Der Architekturtest meldet einen Import aus `core/` oder `services/` als Fehler, `solution.py` beim Import einer Lösung als Warnung. Neue Plugins haben deshalb immer die Form mit vier Argumenten. Welche Form gilt, erkennt der Core an der Signatur: Lässt sich `execute` mit vier Argumenten aufrufen, ist es die neue Form. Hintergrund und Einzelheiten: [plugin-api.md](plugin-api.md).

### Die Fassade `api`

| Bereich | Inhalt |
|---|---|
| `api.db` | `fetchxml(xml)`, `fetchsql(sql)`, `by_alias(alias, ...)`, `lookup(alias, ...)`, `build_by_alias(...)`, `escape(value)`, ORM mit `objects(model)`, `insert(entity)`, `update(entity)`, und `commit()`. Parameter `run_as_system=False`, `fetch_mode=0` (alle Zeilen) oder `1` (eine Zeile) |
| `api.setting` | `get_value(name, default_value='')` aus `api_setting` (`ai.api_key` nur für Administratoren) |
| `api.log` | Logger mit dem Modulnamen des Plugins (`debug`, `info`, `warning`, `error`, `exception`) |
| `api.meta` | `table(...)`, `fields(...)`, `all_tables()`, `table_info(...)` |
| `api.permission` | `is_admin()`, `table_permissions()`, `validate(mode, table)`, ohne `username` für den angemeldeten Benutzer |
| `api.action` | `call(name, input, required=True)`: andere Plugins aufrufen (siehe [Andere Plugins aufrufen](#andere-plugins-aufrufen)), `call_on_behalf(name, input, user_id)` nur für Administratoren: läuft als `user_id` |
| `api.process` | `set_status_info(text)`, `cancel()` |
| `api.file` | `read`, `create`, `update`, `exists` für Dateien in `api_file`, `read_upload` für den Text einer mit `/v1.0/import` hochgeladenen Datei (`params['data']['file_full_name']`, mit `binary=True` die Bytes) |
| `api.xml` | `read(xml, event, globals=None, aliases=None, callback=None)`: löst für jedes Element ein Event mit seinem Pfad als Publisher aus, siehe [xml-import.md](xml-import.md) |
| `api.mqtt` | `publish(topic, payload, retain=False, broker="default", qos=None)` (`$instance` im Topic wird ersetzt), `client(broker="default")` als Context-Manager. `broker` ist ein Profil aus `api_mqtt_broker` ([mqtt-relay.md](mqtt-relay.md)) |
| `api.template` | `from_string(text)`, `from_file(path)`, `register_function`/`register_filter` (nur in `$app_start`). Jedes Template kennt die Variable `api`: eigene Template-Funktionen bekommen sie als erstes Argument (`{{ meine_funktion(api, ...) }}`) |
| `api.endpoint` | `register(url, action, methods=['POST'])` (nur in `$app_start`, siehe [Eigene Endpunkte](#eigene-endpunkte)) |
| `api.request` | `files(name='file')`: hochgeladene Dateien in einer Aktion hinter einem Endpunkt |
| `api.json` | `dumps(obj)`, `serial` (für `json.dumps(..., default=...)`), `merge(a, b)` |
| `api.ai` | Sprachmodell: `chat(messages, system=None, tools=None, timeout=None)` → `ChatReply`, `complete(prompt, system=None, schema=None, timeout=None)` → Text oder (mit JSON Schema) Dict, `context(source)` liest eine Kontextdatei (`db:<pfad>` aus `api_file`, `fs:<pfad>` unter `ai/`). Siehe [Sprachmodell](#sprachmodell-apiai) |
| `api.errors` | `NotAllowed`, `BadRequest`, `NotFound`, `ActionNotRegistered`, `WrongFetchMode`, `AiError`, `AiTimeout`, `AiUnavailable` und weitere Exceptions |
| `api.instance_id` | ID der Instanz aus `config.py` |
| `api.context` | Derselbe Context-Proxy wie das erste Argument |

Hilfsfunktionen und Hilfsmodule bekommen `api` als Parameter. Die Fassade gehört zu genau einem Plugin-Lauf: nicht in Modulvariablen ablegen.

Ruft ein Plugin der neuen Form am `context` eine gesperrte Methode auf (z. B. `get_connection()`) oder gibt es den `context` an eine Funktion aus `core/` weiter, die das tut (z. B. `FetchXmlParser(xml, context)`), endet es mit `PluginApiMisuse`. Der Weg ist dann `api.db`.

Registriert wird ein Plugin über eine Zeile in `api_event_handler`:

| Spalte | Bedeutung |
|---|---|
| `plugin_module_name` | Modulname, z. B. `iot_app_start`. Das Modul muss im `PYTHONPATH` liegen (`plugins/` oder `plugin.root` aus `config.py`) |
| `publisher`, `event` | Wann das Plugin läuft (siehe nächster Abschnitt) |
| `type` | `before` oder `after` |
| `run_async` | `0` synchron im Request, `-1` in einem eigenen Thread |
| `run_queue` | `-1`: asynchron über die Warteschlange des Timer-Dienstes statt in einem Thread |
| `run_as_caller` | `-1`: ein asynchroner Lauf einer Aktion meldet sich als ihr Aufrufer an statt als `system` (Rechte des Aufrufers). Fehlt der Aufrufer oder ist er gesperrt, endet der Lauf mit einem Fehler |
| `is_single_instance` | `-1`: läuft nicht parallel ein zweites Mal |
| `sorting` | Reihenfolge, wenn mehrere Plugins auf dasselbe Ereignis reagieren |
| `is_enabled` | `-1` aktiv, `0` aus |
| `config` | JSON, das im Plugin als `plugin_context['config']` ankommt |
| `inline_code` | Python-Code für das Plugin `api_exec_inline_code` (siehe [Inline-Code](#inline-code)) |

Präfixe im Dateinamen zeigen die Zugehörigkeit (`api_*`, `iot_*`, `tuxlog_*`, `bank_*`, ...). Wähle eindeutige Modulnamen, denn alle Plugin-Verzeichnisse liegen im selben `PYTHONPATH`.

## Ereignisse und `params`

| Ereignis | `publisher` / `event` | `params` |
|---|---|---|
| Tabellenänderung | Tabellen-Alias / `insert`, `update`, `delete` | `{"data": {"<feld>": {"value": ..., "old_value": ...}}}`, bei `update`/`delete` zusätzlich `affected_record_ids` und `id_field_name` (siehe [Betroffene Datensätze](#betroffene-datensätze-bei-update-und-delete)) |
| Lesen einer Tabelle | Tabellen-Alias / `select` | `before`: leer, `after`: `{"data": [<datensätze>]}` |
| Aktion | `<action>` / `execute` (`type=before` und `after`) | `{"input": <JSON-Body>, "output": {}}`. Erst laufen alle `before`-, dann alle `after`-Plugins mit demselben `params`. `output` ist die HTTP-Antwort von `POST /api/v1.0/action/<action>` und von eigenen Endpunkten |
| Timer | `$timer_every_minute`, `$timer_every_ten_minutes`, `$timer_every_hour`, `$timer_every_day` / `execute` | `{"input": {}, "output": {}}`. Für feste Termine (z. B. werktags 7:00) statt eines eigenen Timer-Plugins einen Eintrag in `api_schedule` anlegen, siehe [Zeitplan mit Cron](#zeitplan-mit-cron) |
| MQTT-Nachricht | Topic-Publisher / `mqtt_message` | `{"data": <Payload>, "topic": "<topic>"}` |
| Start der App | `$app_start` / `execute` | leer |

- **Bei Tabellenänderungen mit `before`:** Das Plugin kann Werte in `params['data']` ändern, bevor sie gespeichert werden, oder die Änderung still verwerfen (siehe [Änderungen verwerfen](#änderungen-verwerfen)).
- **Bei Tabellenänderungen mit `after`:** Das Plugin läuft nur, wenn die Anweisung ohne Fehler ausgeführt wurde. `params` ist dasselbe Objekt wie im `before`-Lauf (siehe [Von `before` an `after` weitergeben](#von-before-an-after-weitergeben)).
- **Bei `select` mit `after`:** Das Plugin kann die gelesenen Datensätze ändern oder ergänzen.
- **Bei Aktionen mit `after`:** Das Plugin sieht das `output` der `before`-Plugins und kann es ergänzen. `after` entfällt, wenn ein `before`-Plugin `cancel` setzt oder eine Exception weitergibt (`raise_exception: True`). Ist für eine Aktion kein Plugin eingetragen, antwortet `POST /api/v1.0/action/<action>` mit 404.

### Betroffene Datensätze bei `update` und `delete`

`params['data']` enthält nur die Felder, die eine Anweisung setzt. Bei `update` und `delete` steht darin also nicht, welche Datensätze betroffen sind, bei `delete` ist `params['data']` sogar leer. Dafür gibt es:

| Schlüssel | Inhalt |
|---|---|
| `affected_record_ids` | Liste der Primärschlüssel der Datensätze, auf die der Filter der Anweisung passt. Ermittelt vor der Anweisung. |
| `id_field_name` | Name der Primärschlüssel-Spalte aus `api_table.id_field_name`. Sie heißt nicht immer `id`. |
| `affected_record_ids_truncated` | `True`, wenn mehr Datensätze passen als die Einstellung `core.plugin.max_affected_record_ids` erlaubt (`api_setting`, Vorgabe 1000). `affected_record_ids` ist dann `None`. Fehlt sonst. |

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

- **Mit `params.get()` lesen:** Die Schlüssel gibt es nur bei `update` und `delete`, nicht bei `insert` und `select`.
- **Leere Liste:** Der Filter trifft keinen Datensatz.
- **Nur Primärschlüssel.** Alte Werte stehen bei einem `update` genau eines Datensatzes in `old_value` (siehe [Alte Werte bei `update`](#alte-werte-bei-update)). Was das Plugin sonst braucht, liest es selbst (siehe [Daten lesen und schreiben](#daten-lesen-und-schreiben)).
- **Stand vor der Anweisung:** Im `after`-Lauf ist es dieselbe Liste. Nach einem `delete` gibt es die Datensätze nicht mehr.
- **Datensatzrechte:** Die Liste berücksichtigt dieselben Datensatzrechte wie die Anweisung.
- **Nicht `params['data'][<id_field_name>]` verwenden:** Im `after`-Lauf steht dort bei `update` und `delete` meist `0`, gemeint ist die ID eines `insert`.
- **Gleichzeitige Änderungen:** Zwischen dem Ermitteln der Liste und der Anweisung kann ein anderer Request Datensätze ändern. Für Plausibilitätsprüfungen reicht das. Was immer gelten muss, sichert ein Constraint in der Datenbank ab.

### Alte Werte bei `update`

Ändert ein `update` genau einen Datensatz, steht in `params['data'][<feld>]['old_value']` der Wert vor der Änderung, für jedes Feld, das die Anweisung setzt. Das gilt in `before` und `after`, für FetchXML, FetchSQL und das ORM, auch ohne Audit-Log.

```python
def execute(context, plugin_context, params, api):
    field=params['data'].get('target_value')
    if field==None:
        return
    if field['old_value']!=field['value']:
        api.log.info(f"Sollwert {field['old_value']} -> {field['value']}")
```

- **Nur bei genau einem Datensatz.** Trifft der Filter mehrere oder keinen Datensatz, ist `old_value` `None`. Ein Wert je Feld wäre bei mehreren Datensätzen nicht eindeutig. Das Plugin liest dann selbst über `affected_record_ids`.
- **Nur bei `update` mit registrierten Plugins.** Die Werte werden mit einem zusätzlichen `SELECT` über den Primärschlüssel aus `affected_record_ids` gelesen. Ohne Plugins entfällt es. Ist `affected_record_ids` `None` (Obergrenze überschritten), gibt es keine alten Werte.
- **Mit Audit-Log** (`api_table.enable_audit_log`) kommen die alten Werte wie bisher aus dem Lesen für das Audit-Log.
- **`None` heißt nicht immer „kein alter Wert“:** Das Feld kann auch vorher leer gewesen sein. Wer das unterscheiden muss, prüft `len(params.get('affected_record_ids') or [])==1`.
- **Gleichzeitige Änderungen:** Wie bei `affected_record_ids` ist es der Stand kurz vor der Anweisung.

### Änderungen verwerfen

Ein `before`-Plugin kann ein `insert`, `update` oder `delete` verhindern, ohne dass der Aufrufer einen Fehler bekommt. Dazu ruft es `api.process.cancel()` auf (in der alten Form `plugin_context['cancel']=True`):

```python
def execute(context, plugin_context, params, api):
    if not _must_store(api, params):
        api.process.cancel()
```

Was dann passiert:

- **Die Anweisung entfällt:** Das SQL wird nicht ausgeführt.
- **Alle `before`-Plugins laufen zu Ende:** Ausgewertet wird `cancel` erst, wenn alle `before`-Plugins des Ereignisses gelaufen sind. Auch Plugins mit größerem `sorting` laufen also noch, zum Beispiel ein Plugin für den „letzten Wert“. Das verwerfende Plugin sollte trotzdem ein großes `sorting` bekommen, damit es die Werte sieht, die vorherige Plugins in `params['data']` geändert haben.
- **Die `after`-Plugins entfallen.** Das betrifft auch Weiterleitungen wie `api_mqtt_endpoint`.
- **Antwort an den Aufrufer:** HTTP 200 mit einem leeren Ergebnis, z. B. `{"rows_affected": 0, "inserted_id": null}` bei `POST /api/v1.0/data/<table>` oder `[]` bei `POST /api/v1.0/data`. Im Code liefert `DatabaseServices.exec()` ein `CancelledRecordset` (`get_inserted_id()` ist `None`, `rowcount` 0).
- **Eigene Änderungen bleiben:** Was `before`-Plugins bis dahin selbst geschrieben haben, bleibt erhalten und wird wie sonst committet.

Grenzen:

- **Nur synchrone Plugins** (`run_async=0`) können verwerfen. Bei asynchronen Plugins und Plugins in der Warteschlange hat `cancel` keine Wirkung.
- **Eine Exception verwirft nicht.** Endet das Plugin mit einer Exception, wird `cancel` ignoriert. Mit `raise_exception: False` läuft die Anweisung dann normal weiter, ein Fehler im Plugin führt also nicht dazu, dass Daten verloren gehen. Wer bei einem Fehler abbrechen will, nimmt `raise_exception: True` (siehe [Fehlerbehandlung](#fehlerbehandlung-und-transaktionen)).
- **Bei `select`** hat `cancel` keine Wirkung.
- **Gleichwertig** ist `plugin_context['response']['cancel']=True`.
- **Audit-Log:** Bei `update` wird das Audit-Log vor den `before`-Plugins geschrieben. Ein verworfenes `update` hinterlässt dort trotzdem Einträge.

Für Core-Code: `Plugin.execute(type, params)` gibt `True` zurück, wenn ein synchrones Plugin dieses Typs verworfen hat, sonst `False`.

### Von `before` an `after` weitergeben

`before`- und `after`-Plugins einer Tabellenänderung bekommen dasselbe `params`-Objekt. Ein `before`-Plugin kann darin Werte für den `after`-Lauf ablegen. Das ist nützlich, wenn etwas nur geschrieben werden darf, wenn die eigentliche Anweisung auch geklappt hat: `after` läuft nur nach einer erfolgreich ausgeführten Anweisung, nicht nach einem Fehler und nicht nach `cancel`.

Beispiel `iot_sensor_throttle` (IoTSensorNet): `before` entscheidet, ob ein Messwert gespeichert wird. `after` merkt sich den gespeicherten Wert erst, wenn das `insert` durchgelaufen ist. Beide Handler zeigen auf dasselbe Modul, `execute()` unterscheidet nach `plugin_context['type']`:

```python
PARAMS_KEY="iot_sensor_throttle"

def execute(context, plugin_context, params):
    if plugin_context['type']=='after':
        stored=params.get(PARAMS_KEY, None)
        if stored!=None:
            _write_last_stored(context, stored['sensor_id'], stored['value'])
        return

    if not _must_store(context, params):
        plugin_context['cancel']=True
        return

    params[PARAMS_KEY]={"sensor_id": ..., "value": ...}
```

- **Eigener Schlüssel auf oberster Ebene:** Lege Werte unter einem eindeutigen Schlüssel direkt in `params` ab, am besten mit dem Modulnamen. **Nicht in `params['data']`**: Daraus wird das SQL gebaut. `affected_record_ids`, `affected_record_ids_truncated` und `id_field_name` sind vom Core belegt (siehe [Betroffene Datensätze](#betroffene-datensätze-bei-update-und-delete)).
- **Nur JSON-fähige Werte** (Zahlen, Texte, Datum): `params` wird bei jedem Plugin-Lauf in `api_process_log` gespeichert. Aus demselben Grund keine Geheimnisse.
- **Nur synchron:** Ein asynchrones `after`-Plugin läuft in einem eigenen Thread und kann später laufen. Für dieses Muster `run_async=0` verwenden.
- **Kein Ersatz für globalen Zustand:** `params` gilt nur für diese eine Anweisung. Was über Requests hinweg gelten soll, gehört in die Datenbank.

## Daten lesen und schreiben

**Kein SQL direkt im Plugin.** Die Schichten sind `core/` → `services/` → `shared/` → Plugins (siehe [architecture-test.md](architecture-test.md)). Fachlogik gehört in Plugins, nicht nach `services/`. Für Daten nimmst du `api.db` (`fetchxml`, `fetchsql`, `by_alias`, `lookup` oder das ORM mit `objects`/`insert`/`update`). Für Systemfunktionen (Rechte, Metadaten) nimmst du `api.permission` und `api.meta`. Fehlt dort etwas, gehört es zuerst nach `core/` und dann in die Fassade.

Die alte Form hat diesen Weg nicht mehr: `DatabaseServices`, die Parser und die Funktionen aus `core/` darf ein Plugin seit Stufe 5 nicht mehr importieren. Ein Plugin, das Daten braucht, wird auf die Form mit vier Argumenten umgestellt.

Details zu FetchXML stehen in [fetchxml.md](fetchxml.md).

### Werte in FetchXML immer escapen

Jeder Wert, der nicht fest im Code steht, kommt durch `api.db.escape()` in die FetchXML. Das gilt für Werte aus `params`, aus HTTP-Requests, von Geräten, aus MQTT, aus der Datenbank und aus Variablen:

```python
import datetime

def execute(context, plugin_context, params, api):
    node_name=params['input'].get('node_name')
    now=datetime.datetime.now()

    xml=f"""
    <restapi type="update">
        <table name="iot_node"/>
        <fields>
            <field name="last_heard_on" value="{api.db.escape(now)}"/>
        </fields>
        <filter>
            <condition field="name" value="{api.db.escape(node_name)}"/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(xml)
```

Warum das nötig ist: Ein unescapter Wert mit `"` oder `>` verändert die Struktur des XML. Daraus kann eine gültige, aber ganz andere Abfrage werden, zum Beispiel mit einem anderen Filter oder mit zusätzlichen Feldern. Der Parser kann das nicht erkennen, weil nur erlaubte Bausteine vorkommen.

Alternativ baust du die FetchXML mit `xml.etree.ElementTree` auf. Dann übernimmt `ElementTree` das Escaping.

**Feld- und Tabellennamen** dürfen nicht aus Eingaben stammen. Muss das doch sein, prüfe den Namen gegen eine feste Liste erlaubter Namen.

### Rechte

- **`run_as_system=True` umgeht die Tabellenrechte.** Verwende es nur, wenn das Plugin wirklich Daten lesen oder schreiben muss, die der aufrufende Benutzer nicht sehen darf. Prüfe die Eingaben dann besonders sorgfältig.
- **Aktionen:** `POST /api/v1.0/action/<action>` und eigene Endpunkte führen das Plugin für jeden Aufrufer aus. Anfragen ohne Anmeldung laufen als Benutzer `guest`. Ob der Aufrufer die Aktion ausführen darf, muss das Plugin selbst entscheiden. Möglich sind die Tabellenrechte (`api.db` ohne `run_as_system`) oder `api.permission`, zum Beispiel `api.permission.is_admin()`. Ohne Recht löst das Plugin `api.errors.NotAllowed` aus.
- **Asynchrone Plugins** (`run_async=-1`) laufen mit einem eigenen Context als Benutzer `system`, nicht als aufrufender Benutzer.

## Andere Plugins aufrufen

Braucht ein Plugin die Fachlogik eines anderen, ruft es dieses als **Aktion** auf, nicht per Import:

```python
output=api.action.call("api_create_alert", {"subject": "...", "msg_text": "...", "tag": "...", "status_id": 1})
id=output.get('id')
```

Das aufgerufene Plugin ist eine normale Aktion (`api_event_handler`: `publisher=<action>`, `event=execute`, `type=before` bzw. `after`). Es gilt derselbe Vertrag wie bei `POST /api/v1.0/action/<action>` und bei den MCP-Tools: `input` rein, `output` raus, erst `before`, dann `after`. Welches Modul die Aktion ausführt, steht in `api_event_handler` und lässt sich ohne Codeänderung austauschen. Jeder Aufruf steht in `api_process_log`.

- **Rückgabewerte nur synchron:** Nur ein Handler mit `run_async=0` füllt `output`, bevor `call()` zurückkehrt.
- **Asynchrone Handler liefern eine Job-ID:** Hat die Aktion Handler mit `run_async=-1` (Warteschlange oder Thread), steht im `output` zusätzlich `$async`, eine Liste mit `process_id`, `handler` und `mode` (`queue` oder `thread`). Das Ergebnis holt der Aufrufer später mit der Aktion `api_process_get_result` ab: `api.action.call("api_process_get_result", {"process_id": ...})` liefert `status` (`waiting`, `running`, `done`, `error`), `output` und `error_text`, bei Agenten-Läufen zusätzlich den Verlauf `transcript`. Abholen darf nur, wer die Aktion aufgerufen hat, oder ein Administrator. Das Core-Plugin `api_clear_log` löscht Einträge in `api_process_log` unabhängig vom Status, sobald sie älter sind als `api_setting` `core.process_log.keep_hours` (Stunden, Vorgabe 1). Nur wartende Aufträge der Warteschlange bleiben. So lange ist ein Ergebnis abrufbar. Der Schlüssel `$async` ist reserviert, Plugins schreiben ihn nicht selbst.
- **Fehlertexte asynchroner Läufe:** Der Aufrufer sieht nur den Text von `api.errors.BadRequest`, `NotAllowed` und `NotFound`, bei jeder anderen Exception eine allgemeine Meldung. Details stehen in `api_process_log` (Spec: [process-result.md](process-result.md)).
- **Fehlender Handler:** Ist die Aktion nicht registriert oder ausgeschaltet, löst `call()` `api.errors.ActionNotRegistered` aus (`err.action` ist der Name). Mit `required=False` gibt `call()` stattdessen `None` zurück, aber nur für die aufgerufene Aktion selbst, nicht für eine, die weiter unten in der Kette fehlt.
- **Fehler:** Beim Aufrufer kommt eine Exception nur an, wenn die Aktion `raise_exception: True` hat. Sie kommt unverändert an, z. B. `api.errors.NotFound`.
- **Gleiche Verbindung:** Ein synchroner Handler arbeitet mit dem Context des Aufrufers, also in derselben Transaktion.
- **Alte Form:** `Plugin.execute_action(context, "<action>", input)` aus `core/plugin.py` läuft genauso ab und gibt `output` zurück.
- **Bibliotheken dürfen importiert werden:** Reine Hilfsmodule ohne `execute()`, z. B. `bank_lib_*` oder `iot_lib_*`, importierst du direkt. Sie sind keine registrierten Plugins.

## Eingaben prüfen

Alles in `params` kommt potenziell von außen: HTTP-Body, Query-Parameter, Geräte, MQTT.

- **Pflichtfelder:** Fehlende Pflichtfelder sofort mit einer klaren Fehlermeldung abweisen.
- **Typen und Wertebereiche:** Prüfen, zum Beispiel mit `int()`, `float()` oder einem regulären Ausdruck. Für Aktionen, die als MCP-Tool freigegeben sind, gibt `input_schema` in `api_mcp_tool` das Format vor. Prüfe trotzdem im Plugin. Das Gegenstück für das Ergebnis ist `output_schema` (siehe [Als MCP-Tool freigeben](#als-mcp-tool-freigeben)): Wer das `output` einer solchen Aktion ändert, passt auch das Schema an.
- **Längen begrenzen:** besonders bei Texten, die gespeichert oder weitergeschickt werden.
- **Kein `eval()` oder `exec()`** und kein `subprocess` mit Werten aus `params`.
- **Pfade:** Dateipfade aus Eingaben gegen ein festes Basisverzeichnis prüfen (kein `..`).
- **URLs:** Für ausgehende Requests keine frei wählbaren URLs aus Eingaben verwenden. Nimm feste Hosts aus der Konfiguration.

## Zugangsdaten und Konfiguration

- **Keine Passwörter, Tokens oder API-Keys im Code.** Lege sie in `api_setting` ab (`api.setting.get_value("<name>", default)`) oder in `api_event_handler.config`. `config.py` ist für Plugins bewusst nicht erreichbar.
- **Keine Geheimnisse in `params` und im Log.** Der Inhalt von `params` wird beim Start jedes Plugin-Laufs als `request_msg` in `api_process_log` gespeichert. Auch `logger.info(...)` schreibt ins Journal.
- **HTTPS:** Bei ausgehenden HTTPS-Requests das Zertifikat prüfen (`verify=True`, Vorgabe bei `requests`).

## Fehlerbehandlung und Transaktionen

- **Fehler werden protokolliert:** Eine Exception im Plugin wird geloggt und in `api_process_log` mit `status_id=20` und `error_text` gespeichert.
- **Fehler weitergeben:** Mit `config()` → `{"raise_exception": True}` wird die Exception zusätzlich weitergereicht. Bei synchronen Plugins bricht der Request dann ab. So verhindert zum Beispiel ein `before`-Plugin ein ungültiges `insert`.
- **Timer und Warteschlange laufen weiter:** Im Timer-Dienst (`timerservice.py`) hält ein fehlerhafter Handler die anderen nicht auf. Das gilt für ein Modul, das sich nicht laden lässt (z. B. Plugin einer Lösung nicht nach `plugins/` kopiert), und für ein synchrones Plugin mit `raise_exception: True`. Der Fehler steht im Log, die übrigen Handler des Takts laufen, und der nächste Takt kommt wie gewohnt. Bei Aktionen und Tabellenereignissen bleibt es beim Abbruch, damit z. B. ein Prüf-Plugin ein `insert` weiter verhindert.
- **`is_single_instance` nach einem Fehler:** Auch bei `raise_exception: True` wird der Status des Handlers wieder auf `WAITING` gesetzt, bevor die Exception weitergeht. Der Handler läuft im nächsten Takt wieder.
- **Verwerfen statt Fehler:** Soll ein `insert`, `update` oder `delete` nur nicht ausgeführt werden, ohne dass der Aufrufer einen Fehler bekommt, setze `plugin_context['cancel']=True` (siehe [Änderungen verwerfen](#änderungen-verwerfen)).
- **Status melden:** Setze `plugin_context['response']['status_code']`, `payload` und `error_text`, wenn das Plugin einen eigenen Status melden soll. Ein `status_code` außer `0` und `200` gilt als Fehler.
- **Statustext:** `api.process.set_status_info(text)` schreibt einen Fortschritt nach `api_process_log`. Der Text ist sofort sichtbar und committet die Arbeit des Plugins nicht mit.
- **Kein automatischer Rollback:** Gehe nicht davon aus, dass Änderungen bei einem Fehler zurückgerollt werden. Das Protokoll eines Plugin-Laufs wird sofort committet, und dabei auch alles, was bis dahin auf derselben Verbindung geschrieben wurde. Prüfe deshalb zuerst und schreibe erst danach. Halte Änderungen, die zusammengehören, möglichst in einer Anweisung zusammen.

### Commit: `api.db.commit()`

Ohne `commit()` committet der Aufrufer: der Request in `teardown_request`, der asynchrone Wrapper am Ende des Threads. `api.db.commit()` committet die Transaktion des Plugin-Laufs sofort. Es ist in jedem Plugin erlaubt, **für die Folgen ist der Entwickler des Plugins verantwortlich.** Committet wird nicht nur die Arbeit des Plugins, sondern alles, was auf derselben Verbindung bisher geschrieben wurde:

| Lauf | Was `api.db.commit()` committet | Risiko |
|---|---|---|
| Asynchrones Plugin (`run_async=-1`, auch über die Warteschlange) | Nur die Arbeit dieses Plugins. Es hat einen eigenen Context. | Gering. Der übliche Fall für Zwischen-Commits bei langen Importen. |
| Synchrones `before`-Plugin einer Tabellenänderung | Alles, was der Request vor dem Plugin geschrieben hat. Die auslösende Anweisung läuft erst danach. | Schlägt die Anweisung fehl oder setzt ein späteres Plugin `cancel`, bleibt der bereits committete Teil stehen. |
| Synchrones `after`-Plugin einer Tabellenänderung | Die auslösende Anweisung und alles davor. | Scheitert der Request danach noch, lässt sich nichts mehr zurückrollen. |
| Synchrone Aktion (`/v1.0/action`, Endpunkt, `api.action.call`) | Alles im Request des Aufrufers, bei `api.action.call` auch die bisherige Arbeit des aufrufenden Plugins. | Der Aufrufer weiß nicht, dass die aufgerufene Aktion committet. |

- **Im Zweifel nicht committen.** Der Normalfall ist ein Plugin ohne `commit()`.
- **Zwischen-Commits** gehören in asynchrone Plugins, z. B. ein Import, der alle 500 Zeilen committet. Bricht er ab, bleiben die committeten Zeilen stehen. Er sollte deshalb wiederholbar sein, also schon importierte Zeilen erkennen.
- **Synchron** nur committen, wenn die Folgen aus der Tabelle gewollt sind. Eine Aktion, die committet, sagt das in ihrer Beschreibung (`api_mcp_tool.description`, Kommentar im Modul), damit Aufrufer es wissen.
- **Kein Rollback:** Die Fassade bietet kein `rollback()`. Ein Plugin bricht mit einer Exception ab, den Rest erledigt der Aufrufer.
- **Alte Form:** Plugins mit drei Argumenten rufen `context.commit()` nicht selbst auf.

## Laufzeit

- **Zeitlimit:** uWSGI bricht Requests nach `harakiri` Sekunden ab (Vorgabe 60). Synchrone Plugins müssen deutlich schneller fertig sein.
- **Lange Arbeiten** gehören in ein asynchrones Plugin (`run_async=-1`) oder in die Warteschlange (`run_queue=-1`).
- **Timeouts:** Jeder ausgehende Request braucht einen Timeout, z. B. `requests.get(url, timeout=10)`. Das gilt auch für MQTT und andere Netzwerkzugriffe.
- **Timer-Plugins** laufen regelmäßig. Sie sollten nur die Daten anfassen, die seit dem letzten Lauf neu sind, zum Beispiel über einen Filter mit `lastXminutes`.

## Threads, Prozesse und Modul-Code

Die restapi läuft unter uWSGI mit mehreren Prozessen und Threads (`lazy-apps`). Daraus folgt:

- **Beim Import nichts ausführen:** Code auf Modulebene läuft beim Import einmal pro Worker-Prozess und bei jedem Neustart eines Workers erneut. Dort nur Konstanten, Funktionen, Klassen und Logger anlegen. Keine DB-, MQTT- oder HTTP-Verbindungen öffnen, keine Threads starten.
- **Kein gemeinsamer Zustand:** Kein veränderlicher Zustand auf Modulebene (globale Dicts, Listen, Caches, Verbindungen, auch nicht die Fassade `api`). Mehrere Threads führen das Plugin gleichzeitig aus. Zustand gehört in die Datenbank oder in den `context`.
- **Kein `flask.g` oder `request`:** Verwende die Datenbank immer über `api` (alte Form: den übergebenen `context`), nie über `flask.g` oder `flask.request`. Dateien eines Uploads liest du mit `api.request.files()`. Asynchrone Plugins und Timer laufen außerhalb eines HTTP-Requests.
- **`$app_start`-Plugins** laufen in jedem Worker. Sie sollen nur registrieren (Endpunkte, Jinja-Funktionen) und müssen mehrfaches Ausführen vertragen. Sie müssen synchron laufen (`run_async=0`), damit die Endpunkte vor dem ersten Request bereitstehen.

## Inline-Code

Kleine Logik kann direkt in `api_event_handler.inline_code` stehen, ohne eigenes Modul. Dafür trägst du als `plugin_module_name` das Plugin `api_exec_inline_code` ein. Es führt den Code aus `inline_code` aus. Alle anderen Spalten (`publisher`, `event`, `type`, `run_async`, ...) gelten wie bei jedem Plugin. Im UI hat das Feld einen Python-Editor.

Im Code verfügbar sind `params`, `context` (der Context-Proxy), `plugin_context`, `api` (die Fassade, siehe [Die Fassade `api`](#die-fassade-api)), `print` und `dir`. Daten liest und schreibt der Code über `api.db`, z. B. `rs=api.db.fetchxml(xml, fetch_mode=1)`. Gibt der Code `context` an Funktionen aus `core/` oder `services/` weiter (z. B. `FetchXmlParser(xml, context)`), endet er mit `PluginApiMisuse`.

Beispiel für `publisher=<tabelle>`, `event=insert`, `type=before`, das ein Rufzeichen vor dem Speichern in Großbuchstaben umwandelt:

```python
if 'call' in params['data'] and params['data']['call']['value']:
    params['data']['call']['value']=params['data']['call']['value'].strip().upper()
```

- **Funktionen:** Eine im Inline-Code definierte Funktion sieht `params`, `context`, `plugin_context`, `api`, Importe und andere Funktionen des Codes, wie in einem normalen Python-Modul. Bis 27.12.2026 sah sie nur `params`; Code, der `api` als Parameter übergibt, läuft unverändert weiter.
- **Fehler:** `api_exec_inline_code` hat `raise_exception: True`. Ein Fehler im Code bricht den auslösenden Vorgang ab, z. B. das Speichern des Datensatzes.
- **Ausgaben:** `print()` schreibt in das Log des Dienstes (`journalctl -u restapi.<instance>.service`).
- **Gleiche Regeln:** Für Inline-Code gilt alles aus diesem Leitfaden, auch kein direktes SQL und das Escapen von Werten in FetchXML.
- **Wann ein Modul besser ist:** Sobald der Code länger als ein paar Zeilen ist, getestet werden soll oder zu einer Lösung gehört. Ein Modul liegt in Git und lässt sich mit der Lösung ausrollen, Inline-Code nur als Datensatz.
- **Rechte:** Inline-Code läuft wie Plugin-Code im Serverprozess. Schreibrecht auf `api_event_handler` gehört deshalb nur Administratoren.

## Eigene Endpunkte

Ein eigener Endpunkt ist **eine zweite Adresse für eine Aktion**. Plugins schreiben dafür keine `flask_restx.Resource`-Klassen. Ein `$app_start`-Plugin verbindet die URL mit der Aktion:

```python
def execute(context, plugin_context, params, api):
    api.endpoint.register("/iot/v1.0/device/<device>/<command>", action="iot_device_switch", methods=['POST'])
```

Die Aktion ist ein normales Plugin (`publisher=iot_device_switch`, `event=execute`) und ist damit auch über `POST /api/v1.0/action/<action>`, als MCP-Tool und über `api.action.call` erreichbar:

```python
def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    device=params['input']['device']
    ...
    params['output']['status']="ok"
```

- **Nur in `$app_start`:** `api.endpoint.register` (und `api.template.register_*`) nur in `$app_start`-Plugins aufrufen. Geprüft wird das nicht.
- **Eingabe:** `input` setzt sich aus Pfadparametern, Query-Argumenten und Body zusammen. Bei gleichem Namen gewinnt der Pfadparameter vor dem Query-Argument und das Query-Argument vor dem Body. Body: JSON-Objekt (`application/json`) oder Formularfelder (`multipart/form-data`, `application/x-www-form-urlencoded`). Jeder andere Body ergibt 400.
- **Dateien** eines Uploads stehen nicht in `input` (denn `params` wird in `api_process_log` gespeichert), sondern über `api.request.files(name='file')`. Sie sind nur in synchronen Plugins sichtbar. Soll ein asynchrones Plugin die Datei verarbeiten, legt der synchrone Teil sie mit `api.file.create(...)` in `api_file` ab.
- **Antwort:** `params['output']` als JSON mit 200.
- **Fehler:** `api.errors.BadRequest` → 400, `api.errors.NotAllowed` → 403, `api.errors.NotFound` → 404 (der Text der Exception geht an den Client), jede andere Exception → 500 mit einer allgemeinen Meldung. Die Details stehen im Log und in `api_process_log`. Ist für die Aktion kein Plugin eingetragen, antwortet der Endpunkt mit 404.
- **`raise_exception: True`:** Synchrone Plugins hinter einem Endpunkt müssen Fehler weitergeben, sonst bekommt der Client 200 mit leerem `output`. `api.endpoint.register` warnt im Log, wenn das fehlt.
- **Anmeldung und Rechte:** Die Anmeldung erledigt `before_request`. Die Rechte prüft die Aktion selbst (siehe [Rechte](#rechte)).
- **Werte aus URL und Query:** Pfad- und Query-Parameter sind Eingaben wie alle anderen. Prüfe und escape sie.
- **Nur JSON:** Antworten, die kein JSON sind (Download, Text, HTML), und eigene Header pro Antwort sind nicht vorgesehen. Wer die volle Kontrolle über Flask braucht, schreibt den Endpunkt im Core unter `api/`.

Vorhandene Endpunkte als `Resource`-Klasse, die ein `$app_start`-Plugin der alten Form mit `AppInfo.get_api("solution").add_resource(...)` registriert, laufen unverändert weiter. Für sie gilt: Anmeldung über `before_request` (`g.context`), Rechte selbst prüfen, mit `abort(400, ...)` bzw. `abort(500, ...)` antworten, keine Tracebacks und internen Details an den Client.

## Als MCP-Tool freigeben

Eine Aktion wird zum MCP-Tool, wenn sie eine aktive Zeile in `api_mcp_tool` hat. `mcpservice.py` liest die Tabelle beim Start und bei `systemctl reload restapi-mcp.<instance>.service` und ruft die Aktion über `/v1.0/action/<action>` auf.

| Spalte | Inhalt |
|---|---|
| `name` | Name des Tools für das Modell |
| `description` | Wann und wofür das Modell das Tool nutzt |
| `action` | Name der Aktion (`api_event_handler.publisher`, `event=execute`) |
| `input_schema` | JSON Schema der Argumente. `mcpservice.py` prüft die Argumente vor dem Aufruf dagegen. |
| `output_schema` | Optional: JSON Schema des `output` der Aktion. Gemeldet als `outputSchema`, das Ergebnis kommt zusätzlich als `structuredContent`. |
| `is_read_only` | `-1` liest nur, `0` schreibt (ein Server mit `DK9MBS_READ_ONLY=1` meldet schreibende Tools nicht) |
| `is_enabled` | `-1` aktiv, `0` aus |

Beispiel: das Tool `api_mcp_demo` in `install/db/basedata.sql`.

Regeln für `output_schema` (Details in [mcp-output-schema.md](mcp-output-schema.md)):

- **Wurzel ist ein Objekt** (`"type": "object"`), wie `params['output']`.
- **Datum, Zeit und `Decimal` sind Text** (`"type": "string"`, bei Zeitpunkten optional `"format": "date-time"`), weil das `output` mit `json_serial` als JSON übertragen wird.
- **`description` an den Feldern** sagt dem Modell, was ein Feld bedeutet und in welcher Einheit.
- **Nicht zu eng:** `additionalProperties: false` nur, wenn die Aktion wirklich nichts anderes liefert.
- **Prüfung:** Ist das Schema kein gültiges JSON oder kein gültiges JSON Schema, wird das Tool ohne `outputSchema` gemeldet (Warnung im Log). Passt ein Ergebnis nicht zum Schema, bekommt das Modell einen Fehler mit allgemeiner Meldung, die Abweichung steht im Log von `mcpservice.py`.
- **Kein Ersatz für Prüfungen im Plugin:** Die Aktion ist auch ohne MCP erreichbar.

**Asynchrone Aktionen:** Hat die Aktion eines Tools einen aktiven Handler mit `run_async=-1`, hängt `mcpservice.py` beim Laden an die Beschreibung einen festen Hinweis an: Das Tool liefert sofort `$async` mit der `process_id`, das Ergebnis holt das Modell mit dem Tool `api_process_get_result` ab. In `description` steht deshalb nur, was das Tool fachlich tut.

## Plugins in einer eigenen Lösung

Wie Plugins zusammen mit Tabellen, Metadaten und Templates als eigene Lösung (z. B. IoTSensorNet, tuxlog) importiert werden, steht in [solutions.md](solutions.md).

## Zeitplan mit Cron

Die Tabelle `api_schedule` (UI: „Zeitpläne“, nur Administratoren) startet eine **Aktion** zu festen Terminen. Ein Eintrag hat `name`, `cron` (fünf Felder, z. B. `0 7 * * 1-5`, oder `$sunrise`/`$sunset`, siehe [Sonnenaufgang und Sonnenuntergang](#sonnenaufgang-und-sonnenuntergang)), `action`, `input` (JSON-Objekt) und optional `min_interval_minutes` und `run_once` (siehe [Einmal-Zeitplan](#einmal-zeitplan)).

- **Scheduler:** Das Core-Plugin `api_scheduler` läuft im Minuten-Timer. Ein Eintrag ist fällig, wenn `last_run_on` leer oder älter als der letzte Termin des Ausdrucks ist. Verpasste Termine ergeben **einen** Lauf, kein Nachholen in Serie. `last_run_on` wird vor dem Start geschrieben, eine fehlerhafte Aktion wird also nicht wiederholt.
- **Eingabe:** Die Aktion bekommt `input` des Eintrags und zusätzlich `scheduled_for` (Termin als ISO-Text, Ortszeit).
- **Zeitzone:** `api_setting` `core.scheduler.timezone`, Vorgabe `Europe/Berlin`. `last_run_on` und `next_run_on` stehen in Ortszeit. Ein Termin in der Stunde, die beim Wechsel auf Sommerzeit ausfällt, läuft einmal um 3:00. Beim Wechsel auf Winterzeit läuft ein Termin in der doppelten Stunde nur einmal.
- **Prüfung beim Speichern** (`api_schedule_validate`): gültiger Ausdruck, registrierte Aktion, `input` als JSON-Objekt, Mindestabstand. Fehler mit `BadRequest`. Ein neuer oder geänderter Ausdruck bekommt `last_run_on` auf den letzten Termin vor jetzt und läuft deshalb nicht sofort. Das gilt auch beim Einschalten (`is_enabled` von aus auf `-1`): ein Zeitplan, der Tage aus war, holt nichts nach. Ändert ein Update mehrere Zeitpläne mit verschiedenen Ausdrücken, bleiben die Zeiten unverändert. Zeilen, die eine Lösung direkt per SQL aktiv anlegt (ohne `last_run_on`), laufen beim nächsten Minuten-Timer; inaktiv angelegte erst nach dem Einschalten zum nächsten Termin.
- **Benutzer:** Die Aktion läuft als `owner_id` (beim Anlegen der angemeldete Benutzer), mit dessen Rechten (`api.action.call_on_behalf`, seit 16.12.2026). Asynchrone Läufe speichern ihn als Aufrufer, er holt das Ergebnis mit `api_process_get_result` ab. Als `owner_id` läuft auch ein asynchroner Lauf nur, wenn sein Handler `run_as_caller=-1` hat, sonst arbeitet die Warteschlange als `system`. Ist der Besitzer gesperrt, schlägt der Lauf fehl. Einträge ohne `owner_id` (z. B. per SQL aus einer Lösung) laufen wie bisher als `system`.
- **KI-Agenten:** Für `action=api_ai_agent_execute` gilt ein Mindestabstand von `ai.min_schedule_minutes` (Vorgabe 5), auch wenn `min_interval_minutes` kleiner oder leer ist.
- **Lange Aktionen** asynchron registrieren (`run_queue=-1`), sonst hält eine Aktion den Minuten-Timer auf.

### Einmal-Zeitplan

Mit `run_once=-1` (UI: „Nur einmal“) läuft ein Zeitplan nur zu seinem **nächsten** Termin. Der Termin steht wie sonst in `cron`:

| `cron` | mit `run_once=-1` |
|---|---|
| `30 14 29 12 *` | einmal am 29.12. um 14:30 (ohne `run_once` jedes Jahr) |
| `0 8 * * 1` | einmal am nächsten Montag um 8:00 |
| `$sunset-30` | einmal 30 Minuten vor dem nächsten Sonnenuntergang |

- **Abschalten statt Löschen:** `api_scheduler` setzt beim Start im selben Update wie `last_run_on` auch `is_enabled=0` und leert `next_run_on`, vor dem Aufruf der Aktion. Eine fehlerhafte Aktion läuft also auch hier nicht noch einmal. Der Eintrag bleibt mit `last_run_on` stehen.
- **Wiederverwenden:** Einschalten (`is_enabled=-1`) setzt die Zeiten wie beim Anlegen neu, der Zeitplan läuft dann wieder einmal zum nächsten Termin.
- **Verpasster Termin:** War der Timerdienst zum Termin aus, läuft die Aktion beim nächsten Minuten-Timer einmal nach und der Zeitplan wird abgeschaltet.
- **Aufräumen:** Erledigte Einmal-Zeitpläne werden nicht automatisch gelöscht.

### Sonnenaufgang und Sonnenuntergang

Statt eines Cron-Ausdrucks darf in `cron` ein Sonnenereignis stehen, auf Wunsch mit einem Versatz in Minuten (höchstens 720, ohne Leerzeichen):

| Wert in `cron` | Bedeutung |
|---|---|
| `$sunrise` | bei Sonnenaufgang |
| `$sunset` | bei Sonnenuntergang |
| `$sunset-30` | 30 Minuten vor Sonnenuntergang |
| `$sunrise+15` | 15 Minuten nach Sonnenaufgang |

- **Standort:** `api_setting` `core.location.latitude` und `core.location.longitude`, Dezimalgrad (Nord und Ost positiv). Vorgabe ist Salzgitter (`52.15`, `10.33`), jede Instanz trägt ihren eigenen Standort ein; vorhandene Werte bleiben bei einem Update erhalten. Sind die Werte leer oder ungültig, lehnt `api_schedule_validate` Sonnenereignisse mit `BadRequest` ab.
- **Berechnung:** lokal mit dem Paket `astral`, gekapselt in `api_lib_sun`, auf die Minute genau (Sekunden abgeschnitten). Fehlt das Paket, weil das venv noch nicht neu gebaut ist, laufen normale Cron-Ausdrücke weiter.
- **Kein Publisher:** `$sunset` ist nur ein Wert im Zeitplan. Ein Eintrag in `api_event_handler` mit `publisher=$sunset` wird nicht ausgelöst.
- **Sonst wie Cron:** Ein verpasster Termin wird einmal nachgeholt, ein neuer oder eingeschalteter Zeitplan läuft erst beim nächsten Ereignis, `scheduled_for` ist die berechnete Zeit mit Versatz. Für `min_interval_minutes` zählt ein Sonnenereignis als einmal am Tag (1440).
- **Geänderter Standort:** gilt ab dem nächsten Minuten-Timer. `next_run_on` wird erst beim nächsten Lauf neu berechnet. Verschiebt sich dadurch das letzte Ereignis nach hinten, kann die Aktion einmal zusätzlich laufen.
- **Polargebiete:** Tage ohne Auf- oder Untergang werden übersprungen.

## Sprachmodell (`api.ai`)

`api.ai` ruft das Sprachmodell auf, das in `api_setting` eingestellt ist. Es gibt keinen Modellnamen im Code.

```python
text=api.ai.complete("Fasse kurz zusammen: ...", system="Antworte auf Deutsch.")

schema={"type": "object", "properties": {"kategorie": {"type": "string"}}, "required": ["kategorie"]}
result=api.ai.complete(f"Ordne die Buchung ein: {text}", schema=schema)   # Dict, nach dem Schema geprüft
```

- **Einstellungen** (bei jedem Aufruf gelesen, eine Änderung wirkt sofort): `ai.provider` (vorerst nur `claude`), `ai.model`, `ai.api_key` (lesbar nur für Administratoren), `ai.max_tokens` (Vorgabe 4096), `ai.timeout_sec` (Vorgabe 60), `ai.context_max_bytes` (Vorgabe 65536). Sind `ai.model` oder `ai.api_key` leer, endet jeder Aufruf mit `api.errors.AiError`.
- **`complete`** ist ein einzelner Aufruf ohne Tools. Mit `schema` wird das Modell angewiesen, nur JSON nach dem Schema zu liefern. Passt die Antwort nicht, folgt `AiError` mit Grund, ohne zweiten Versuch.
- **`chat`** schickt den bisherigen Verlauf (`messages` im Format der Messages-API) und liefert ein `ChatReply` mit `stop_reason`, `text`, `tool_calls` und `usage` (`input_tokens`, `output_tokens`, bei Nutzung des Prompt-Caches zusätzlich `cache_creation_input_tokens` und `cache_read_input_tokens`; `input_tokens` enthält die Tokens aus dem Cache nicht). `reply.as_message()` ist die Antwort als `assistant`-Nachricht für den nächsten Aufruf. Jeder `ToolCall` hat `id`, `name`, `input`, und `result(text)` bzw. `error(text)` liefern den `tool_result`-Block für die nächste `user`-Nachricht. Ausführen muss das Plugin die Tools selbst.
- **`context(source)`** liest eine Kontextdatei: `db:<remote_path>` aus `api_file` mit den Rechten des Plugin-Laufs, `fs:<pfad>` unter dem Ordner `ai/` der restapi (relativer Pfad, nur `.md` und `.txt`, höchstens `ai.context_max_bytes`, siehe [solutions.md](solutions.md)). Ohne Präfix oder bei einem unzulässigen Pfad `BadRequest`, fehlt die Datei, `NotFound`.
- **Fehler:** `AiTimeout` (keine Antwort in der Zeit), `AiUnavailable` (Überlastung, Rate-Limit, keine Verbindung: später noch einmal), `AiError` (alles andere, z. B. falscher Schlüssel). `AiTimeout` und `AiUnavailable` sind Unterklassen von `AiError`. Das SDK wiederholt nichts selbst.
- **Laufzeit und Kosten:** Ein Aufruf kann viele Sekunden dauern und kostet Geld. Aktionen mit `api.ai` asynchron registrieren (`run_queue=-1`), nicht in `before`-Plugins von Tabellen und nicht im Minuten-Timer ohne Zeitplan.
- **Log:** `api.ai` schreibt nur `stop_reason` und `usage` ins Log, nie Schlüssel, Prompt oder Antwort.
- **Verlauf eines Agenten:** `api.process.set_transcript(data)` schreibt den ganzen Verlauf eines Laufs nach `api_process_log.ai_transcript` (JSON, `None` leert ihn). Er ist sofort sichtbar und bleibt bei einem Fehler erhalten. `api_process_get_result` liefert ihn als `transcript`.

## KI-Agenten (`api_ai_agent`)

Ein KI-Agent ist ein Datensatz in `api_ai_agent` (UI: „KI-Agenten“, nur Administratoren), kein Plugin-Code. Er hat einen Auftrag in natürlicher Sprache (`prompt`), den das Sprachmodell mit freigegebenen Tools aus `api_mcp_tool` abarbeitet. Spezifikation: [ai-agent.md](ai-agent.md).

| Spalte | Bedeutung |
|---|---|
| `name` | eindeutiger Name, nur `a-z`, `0-9`, `_` |
| `prompt` | der Auftrag (Markdown) |
| `context` | weitere Kontextdateien mit Präfix `db:` oder `fs:`, eine je Zeile oder als JSON-Liste |
| `max_steps` | Höchstzahl an Runden mit dem Modell (1 bis 100, Vorgabe 10) |
| `allow_write` | `-1`: auch die automatischen schreibenden Tools |
| `is_action` | `0`: nur über einen Zeitplan startbar |
| `owner_id` | Besitzer, beim Anlegen der angemeldete Benutzer. Ändern darf ihn nur ein Administrator |
| `last_status`, `last_answer`, `last_answer_on`, `last_process_id` | Ergebnis des letzten Laufs (`done` mit der Antwort oder `error` mit dem Fehlertext), schreibt der Agent selbst |

- **Starten:** Aktion `api_ai_agent_execute` mit `{"agent": "<name>", "question": "..."}`, über `/v1.0/action`, `api.action.call`, das MCP-Tool `api_ai_agent_execute` oder einen Zeitplan (`api_schedule` mit `input={"agent": "<name>"}`). Starten darf nur der Besitzer oder ein Administrator. Weitere Werte in `input` bekommt das Modell als Daten, nicht als Anweisung.
- **Im Hintergrund:** Die Aktion läuft über die Warteschlange (`run_queue=-1`) und als Aufrufer (`run_as_caller=-1`), also mit den Rechten des Besitzers. Die Antwort holt man mit `api_process_get_result` ab: `output` mit `answer`, `steps`, `tokens_in`, `tokens_out`, dazu der Verlauf `transcript`. `tokens_in` ist die ganze Eingabe einschließlich der Tokens aus dem Prompt-Cache; der Verlauf nennt sie je Runde zusätzlich als `cache_write` und `cache_read`.
- **Direkt fragen:** Aktion bzw. MCP-Tool `api_ai_agent_ask` mit demselben `input` läuft synchron im Request und liefert dasselbe `output` sofort. Wird der Agent nicht innerhalb von `ai.sync_budget_sec` Sekunden (Vorgabe 40) fertig, endet der Aufruf mit `BadRequest`. Der Lauf wird nicht im Hintergrund fortgesetzt, die verbrauchten Tokens sind verloren. Für langsame Agenten deshalb `api_ai_agent_execute` nehmen.
- **Letztes Ergebnis:** Am Ende jedes Laufs schreibt der Agent Status, Antwort (ohne Verlauf), Zeitpunkt und `process_id` in seine eigene Zeile in `api_ai_agent`. Das bleibt bis zum nächsten Lauf stehen, auch wenn `api_process_log` längst aufgeräumt ist. Lesen z. B. mit `GET /v1.0/data/api_ai_agent/<id>` oder über MCP mit `get_record`. Schlägt ein Lauf fehl, steht dort `error` mit dem Fehlertext statt der alten Antwort; dafür wird dieser Stand committet, auch Daten, die schreibende Tools des Laufs schon geändert haben (wie bei einzelnen Aufrufen über MCP). Ein Aufrufer, der den Agenten nicht starten darf, ändert nichts.
- **Tools:** automatisch alle aktiven Tools mit `is_agent_default=-1` (schreibende nur mit `allow_write`), dazu die Tools des Agenten in `api_ai_agent_tool`. Angeboten wird ein Tool nur, wenn seine Aktion einen aktiven Handler hat. Das Plugin prüft jeden Aufruf gegen `input_schema` und ruft die Aktion mit `api.action.call` auf. `BadRequest`, `NotFound` und `NotAllowed` gehen als Fehler ans Modell, jede andere Exception beendet den Lauf.
- **Kontext (System-Prompt):** `ai.context_file` (Vorgabe `fs:CLAUDE.md`), die `CLAUDE.md` der Lösung des Agenten (`fs:<solution_key>/CLAUDE.md`, wenn es sie gibt) und die Einträge in `context`, als Jinja-Template. Zu `fs:<pfad>` gewinnt eine Datei `ai/<pfad>` in `api_file`.
- **Grenzen:** `max_steps`, Gesamtlimit `ai.max_run_sec` (Vorgabe 600), Wiederholungen bei Timeout oder Überlastung `ai.max_retries` (Vorgabe 2), Tool-Ergebnisse ab `ai.max_tool_result_bytes` (Vorgabe 20000) gekürzt, bei `api_ai_agent_ask` zusätzlich das Zeitbudget `ai.sync_budget_sec`.
- **Lösungen** legen Agenten in `install.sql` als Zeilen in `api_ai_agent` an, mit `solution_id` und `owner_id`.
- **Beispiel:** `basedata.sql` legt den Agenten `example_process_errors` (fasst die fehlgeschlagenen Läufe der letzten 24 Stunden aus `api_process_log` zusammen, nur lesend) und den Zeitplan „Beispiel: fehlgeschlagene Läufe täglich“ (6:45 Uhr) an, beide inaktiv und mit `root` als Besitzer. Zum Ausprobieren erst den Agenten, dann den Zeitplan aktivieren; `ai.api_key` muss gesetzt sein. Eigene Änderungen bleiben erhalten (`INSERT IGNORE`).

## Checkliste

- [ ] Neue Form `execute(context, plugin_context, params, api)`, keine Importe aus `core/` und `services/`
- [ ] Kein direktes SQL, Datenzugriff über `api.db`
- [ ] Kein `get_connection()`, `.cursor()`, `exec_raw_sql()` und kein `pymysql` im Plugin (prüft `test_architecture.py`, beim Import einer Lösung warnt `solution.py`)
- [ ] Fachlogik im Plugin, nicht in `services/`. Andere Plugins mit `api.action.call` aufrufen, nur Hilfsmodule ohne `execute()` importieren
- [ ] Alle variablen Werte in FetchXML mit `api.db.escape()` oder `ElementTree`
- [ ] Keine Tabellen- oder Feldnamen aus Eingaben, sonst gegen eine feste Liste geprüft
- [ ] Eingaben auf Pflichtfelder, Typ, Wertebereich und Länge geprüft
- [ ] `run_as_system=True` nur, wo es nötig ist
- [ ] Aktion bzw. eigener Endpunkt prüft, ob der Benutzer die Aktion ausführen darf
- [ ] Keine Zugangsdaten im Code, in `params` oder im Log
- [ ] Timeouts bei allen Netzwerkzugriffen
- [ ] Synchron deutlich unter dem `harakiri`-Limit, sonst asynchron
- [ ] Kein Code mit Nebenwirkungen auf Modulebene, kein globaler veränderlicher Zustand
- [ ] `raise_exception` bewusst gesetzt, bei Aktionen hinter einem Endpunkt `True`
- [ ] `api.db.commit()` nur, wo die Folgen gewollt sind (meist nur in asynchronen Plugins)
- [ ] Eigene Endpunkte mit `api.endpoint.register` statt `Resource`-Klassen
- [ ] `cancel` nur in synchronen `before`-Plugins, `sorting` nach den Plugins, die `params['data']` ändern
- [ ] Werte für den `after`-Lauf unter einem eigenen Schlüssel in `params`, nicht in `params['data']`
- [ ] Inline-Code nur für kurze Logik, Schreibrecht auf `api_event_handler` nur für Administratoren
- [ ] Bei einer eigenen Lösung: die Checkliste in [solutions.md](solutions.md)
