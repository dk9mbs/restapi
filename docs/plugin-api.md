# Spezifikation: Plugin-Fassade (`api`) und Context-Proxy

Stand: 05.12.2026 · Status: alle fünf Stufen umgesetzt (siehe 10) · Repository: restapi (Core)

## 1. Problem

Plugins importieren heute direkt aus `core/` und `services/`. Eine Zählung über alle 64 Dateien in `plugins/` (13 aus diesem Repository, der Rest aus Lösungen) ergibt:

| Import | Anzahl |
|---|---|
| `core.log`, `core.fetchxmlparser.FetchXmlParser`, `services.database.DatabaseServices` | je 48 |
| `services.fetchxml.build_fetchxml_by_alias` | 15 |
| `shared.model` | 13 |
| `services.mqtt_client.MqttClient` | 10 |
| `core.appinfo.AppInfo` (fast nur `get_api()` für eigene Endpunkte) | 8 |
| `core.plugin.ProcessTools` / `core.plugin.Plugin` | 6 / 3 |
| `services.jinjatemplate.JinjaTemplate` / `core.jinjaenv.JinjaEnvironment` | 5 / 5 |
| `core.setting.Setting`, `core.meta.read_table_meta`, `core.file.File`, `core.exceptions.RestApiNotAllowed` | je 4 |
| Rest (`Permission`, `FetchSqlParser`, `XmlReader`, `jsontools`, `config`, ...) | je 1–3 |

Daraus folgt:

- **Lösungen hängen an internen Modulpfaden.** Jeder Umbau in `core/` oder `services/` kann Plugins in fremden Repositories (IoTSensorNet, tuxlog, restapi.bank) brechen.
- **Wiederholter Code:** `FetchXmlParser` und `DatabaseServices.exec` werden 48-mal von Hand zusammengesteckt, jeweils mit eigener Wahl von `run_as_system` und `fetch_mode`.
- **Der `context` erlaubt zu viel:** Plugins bekommen den echten `Context` mit `get_connection()`, `commit()` und `close()`. Die Regeln „kein direktes SQL“ und „kein eigener Commit“ ([plugins.md](plugins.md)) prüft nur der Architekturtest (R3), zur Laufzeit hindert nichts daran.

## 2. Ziel

1. Plugins bekommen als **viertes Argument** von `execute()` ein Fassadenobjekt `api`. Darüber erreichen sie alles, was sie heute aus `core/` und `services/` importieren: `api.db.fetchxml(...)`, `api.setting.get_value(...)`, `api.log.info(...)` usw.
2. Plugins mit dem vierten Argument bekommen als ersten Parameter statt des echten `Context` einen **Context-Proxy** ohne `get_connection()`, `commit()` und andere Verbindungsmethoden.
3. **Plugins mit drei Argumenten laufen unverändert weiter.** Sie bekommen wie bisher den echten `Context` und kein `api`.
4. Langfristig importieren Plugins aus restapi nur noch `shared.model` und eigene Hilfsmodule (`*_lib_*`). Der Architekturtest kann R1 für Plugins dann verschärfen (siehe 10).

## 3. Abgrenzung

- **Keine Sandbox.** Python verhindert `import core.x` zur Laufzeit nicht. Fassade und Proxy machen den vorgesehenen Weg einfach und den falschen auffällig. Durchgesetzt wird die Regel weiterhin über den Architekturtest und die Warnung in `tools/solution.py`.
- **ORM-Modelle bleiben in `shared/`.** Plugins importieren sie weiter mit `from shared.model import ...`. Die Fassade liegt in `services/` und darf `shared` nicht importieren (siehe [architecture-test.md](architecture-test.md), 4.2). Sie bekommt die Modellklassen deshalb vom Plugin übergeben.
- **Eigene Endpunkte** schreiben Plugins nicht mehr als `flask_restx.Resource`-Klassen. Ein Endpunkt ist eine URL, die auf eine Aktion zeigt (siehe 8.6). Wer die volle Kontrolle über Flask braucht, schreibt den Endpunkt im Core unter `api/`.
- **Keine Änderung an `params` und `plugin_context`.** Beide bleiben, wie sie sind.

## 4. Aufruf von `execute()`

### 4.1 Signaturen

```python
# bisher, bleibt gültig
def execute(context, plugin_context, params):
    ...

# neu
def execute(context, plugin_context, params, api):
    ...
```

Bei der neuen Form ist `context` der Context-Proxy (siehe 6), `api` die Fassade (siehe 5). Der Name des vierten Parameters ist frei, `api` ist die Konvention.

### 4.2 Erkennung

`core/plugin.py` ermittelt die Form beim Aufruf mit `inspect.signature(mod.execute)`:

- **Neue Form**, wenn `execute` mit vier positionalen Argumenten aufrufbar ist: mindestens vier positionale Parameter, von denen höchstens die ersten vier keinen Vorgabewert haben, oder `*args`.
- **Alte Form** sonst.

Eine Signatur, die zu keiner der beiden Formen passt (z. B. fünf Pflichtparameter), gilt als alte Form. Der Aufruf mit drei Argumenten scheitert dann wie heute mit `TypeError`, das Plugin endet mit `status_id=20`.

Das Ergebnis ist eine reine Funktion des Moduls. Die Kosten von `inspect.signature` sind gegenüber einem Plugin-Lauf (Protokoll in `api_process_log`) vernachlässigbar, ein Cache ist deshalb nicht nötig. Kommt einer hinzu, dann ohne veränderlichen Zustand auf Modulebene, der zwischen Threads geteilt wird (siehe [plugins.md](plugins.md), „Threads, Prozesse und Modul-Code“), z. B. als Attribut am Plugin-Modul selbst.

### 4.3 Änderungen in `core/plugin.py`

- `SyncWrapper.start()` und `AsyncWrapper.run()` rufen je nach Form `fn(context, plugin_context, params)` oder `fn(proxy, plugin_context, params, api)` auf. Bei der neuen Form erzeugt der Wrapper den Proxy einmal je Lauf (`proxy=ContextProxy(context)`) und gibt ihn an `create_api` weiter. So ist `api.context` derselbe Proxy wie das erste Argument (siehe 6.2).
- **Fassade erst im Wrapper erzeugen** (`Plugin.create_api(...)`, siehe 4.4), **mit dem Context, mit dem das Plugin läuft.** `AsyncWrapper` meldet sich in `__init__` mit einem eigenen System-Context an. Die Fassade muss in `run()` mit genau diesem Context erzeugt werden, nicht mit dem des Aufrufers.
- **Modulname für `create_api`:** Die Wrapper bekommen nur die Funktion (`mod.execute`), nicht das Modul. Den Modulnamen liefert die Funktion selbst: `Plugin.create_api(context, proxy, plugin_context, self._fn.__module__)`. Eine zusätzliche Übergabe an die Wrapper ist nicht nötig.
- Fehler beim Erzeugen der Fassade behandelt der Wrapper wie eine Exception im Plugin: Protokoll mit `status_id=20` und `error_text`, `raise_exception` gilt wie bisher.
- Die Warteschlange des Timer-Dienstes (`run_queue=-1`) und `msgservice.py` laufen über `Plugin.execute()` und brauchen keine eigene Änderung.

### 4.4 Registrierung der Fassade: `Plugin.register_api()`

`core/` darf `services/` nicht importieren, die Fassade liegt aber in `services/` (siehe 7). Deshalb bekommt `core/plugin.py` die Klasse der Fassade beim Start übergeben:

```python
# core/plugin.py (kein Import aus services)
class Plugin:
    _api_class=None

    @classmethod
    def register_api(cls, api_class):
        cls._api_class=api_class

    @classmethod
    def create_api(cls, context, proxy, plugin_context, module_name):
        if cls._api_class==None:
            raise Exception("plugin api not registered, call Plugin.register_api(PluginApi)")
        return cls._api_class(context, proxy, plugin_context, module_name)
```

Jeder Einstiegspunkt, der Plugins ausführt, registriert die Klasse direkt nach `AppInfo.init()` und vor dem ersten Plugin (`$app_start`):

```python
# restapi.py
from core.plugin import Plugin
from services.plugin_api import PluginApi

AppInfo.init(__name__, CONFIG['default'])
Plugin.register_api(PluginApi)
```

Das gilt für `restapi.py`, `timerservice.py`, `msgservice.py`, die Skripte in `tools/`, die über `DatabaseServices` schreiben (dabei laufen Tabellen-Plugins), und die Tests, die Plugins auslösen.

- **Klasse, kein Objekt:** Registriert wird die Klasse `PluginApi`, nicht ein fertiges Objekt. Ein `api`-Objekt gehört zu genau einem Plugin-Lauf: zu dessen `Context` (Benutzer, Rechte, Transaktion), `plugin_context` und Modulnamen. Ein beim Start erzeugtes Objekt hätte keinen Context und würde zwischen Requests und Threads geteilt. Die Wrapper erzeugen deshalb mit `Plugin.create_api(...)` für jeden Lauf ein neues Objekt (siehe 4.3).
- **Name:** `register_api` statt `register`, weil „Plugin registrieren“ in der restapi schon den Eintrag in `api_event_handler` meint.
- **Kein Zustand im Betrieb:** `_api_class` wird einmal beim Start gesetzt und danach nur gelesen. Das ist Konfiguration, kein veränderlicher Zustand.
- **Kein Nachladen:** `core/plugin.py` lädt die Fassade bei fehlender Registrierung nicht selbst nach (etwa mit `importlib.import_module("services.plugin_api")`). Das wäre robuster gegen einen vergessenen Einstiegspunkt, würde aber die Schichtung `core` → `services` auf eine Weise umgehen, die der Architekturtest nicht sieht.
- **Fehlende Registrierung:** Ist keine Klasse registriert und ein Plugin hat die neue Form, schlägt nur dieses Plugin fehl, mit der Meldung aus `create_api` und `status_id=20`. Plugins der alten Form sind nicht betroffen.

## 5. Die Fassade `api`

### 5.1 Aufbau

Klasse `PluginApi` in `services/plugin_api.py`. Eine Instanz gilt für genau einen Plugin-Lauf. Sie hält den echten `Context`, den Context-Proxy des Laufs, den `plugin_context` und den Modulnamen des Plugins. Den echten `Context` gibt sie nicht heraus, den Proxy als `api.context`.

Die Funktionen sind nach Bereichen gruppiert, jeder Bereich ist ein Attribut: `api.db`, `api.setting`, `api.log` usw. Alle Bereiche reichen intern den echten `Context` weiter. Plugins übergeben nirgends einen Context.

### 5.2 Bereiche

**`api.db`: Datenzugriff**

| Aufruf | Bisher |
|---|---|
| `api.db.fetchxml(xml, run_as_system=False, fetch_mode=0, page=0, page_size=0)` → `Recordset` | `DatabaseServices.exec(FetchXmlParser(xml, context, page, page_size), context, run_as_system, fetch_mode)` |
| `api.db.fetchsql(sql, run_as_system=False, fetch_mode=0, page=0, page_size=0)` → `Recordset` | dasselbe mit `FetchSqlParser` |
| `api.db.by_alias(alias, id=None, data=None, type="select", run_as_system=False, fetch_mode=0, **kwargs)` → `Recordset` | `build_fetchxml_by_alias(...)` + Parser + `exec` |
| `api.db.lookup(alias, filter_field_name=None, filter_value=None, fields_select=[], run_as_system=False, fetch_mode=0, **kwargs)` → `Recordset` | `build_fetchxml_lookup(...)` + Parser + `exec` |
| `api.db.build_by_alias(...)` → FetchXML-Text | `build_fetchxml_by_alias(context, ...)`, für Plugins, die das XML vor dem Ausführen ändern |
| `api.db.escape(value)` → `str` | `escape_xml_value(value)` aus `core/fetchxmlparser.py` |
| `api.db.objects(model)` → Manager | `model.objects(context)` |
| `api.db.insert(entity)` → id | `entity.insert(context)` |
| `api.db.update(entity)` | `entity.update(context)` |
| `api.db.commit()` | `context.commit()` (siehe 5.6) |

- `api.db.by_alias` hat keinen Parameter `auto_commit`. In `build_fetchxml_by_alias` ist er wirkungslos. Committet wird ausdrücklich mit `api.db.commit()` (siehe 5.6).
- `run_as_system` ist überall standardmäßig `False`. Systemrechte müssen ausdrücklich angefordert werden (siehe Checkliste in [plugins.md](plugins.md)).
- `fetch_mode` ist überall standardmäßig `0` (alle Zeilen als Liste), `1` liest eine Zeile (Dict oder `None`). Andere Werte lösen vor der Ausführung `WrongFetchMode` aus (`api.errors.WrongFetchMode`). Das gilt bewusst auch für `-1`, den Standard von `DatabaseServices.exec`: Damit wird das Ergebnis nicht gelesen, `get_result()` ist `None` und `after`-Plugins eines `select` bekommen `params['data']=None`, ohne Fehlermeldung. Kein Plugin liest ein solches Recordset später nach. Bei `insert`, `update` und `delete` kostet das Lesen mit `0` nichts, das Ergebnis ist leer.
- `api.db.objects(api_activity)` bekommt die Modellklasse vom Plugin (`from shared.model import api_activity`), siehe 3.
- Das zurückgegebene `Recordset` ist dasselbe wie heute (`get_result()`, `get_eof()`, `get_inserted_id()`).

**`api.setting`: Einstellungen**

| Aufruf | Bisher |
|---|---|
| `api.setting.get_value(name, default_value='')` | `Setting.get_value(context, name, default_value)` |

**`api.log`: Logging**

`api.log` ist ein Logger (`core.log.create_logger(<plugin_module_name>)`) mit `debug`, `info`, `warning`, `error`, `exception`. Plugins brauchen damit keinen Logger auf Modulebene mehr. Hilfsfunktionen bekommen `api` als Parameter.

**`api.meta`: Metadaten**

| Aufruf | Bisher |
|---|---|
| `api.meta.table(alias=None, table_name=None, table_id=None)` | `read_table_meta(context, ...)` |
| `api.meta.fields(table_alias=None, table_id=None)` | `read_table_field_meta(context, ...)` |
| `api.meta.all_tables()` | `read_all_table_meta(context)` |
| `api.meta.table_info(table_name=None, table_alias=None, table_id=None)` | `TableInfo(context, ...)` |

**`api.permission`: Rechte**

| Aufruf | Bisher |
|---|---|
| `api.permission.is_admin(username=None)` | `Permission().is_admin(context, username)` |
| `api.permission.table_permissions(username=None)` | `Permission().read_table_permissions(context, username)` |
| `api.permission.validate(mode, table, username=None)` | `Permission().validate(context, mode, username, table)` |

Ohne `username` gilt der angemeldete Benutzer des Plugin-Laufs.

**`api.action`: andere Plugins aufrufen**

| Aufruf | Bisher |
|---|---|
| `api.action.call(name, input, required=True)` → `output` | `Plugin(context, name, "execute").execute('before', {"input": input, "output": {}})`, künftig `Plugin.execute_action(...)` (siehe 5.5) |
| `api.action.call_on_behalf(name, input, user_id, required=True)` → `output` | `Plugin.execute_action(context, name, input, caller_user_id=user_id)`: wie `call`, aber die Aktion läuft als `user_id` mit dessen Rechten (seit 16.12.2026, [ai-agent.md](ai-agent.md), 4.8.3), und asynchrone Läufe speichern `user_id` als Aufrufer (`api_process_log.user_id`). Fehlt der Benutzer oder ist er gesperrt, `NotAllowed`. Nur für Administratoren, sonst `NotAllowed` (Zeitplan, [core-ai-preparation.md](core-ai-preparation.md), 5) |

- `call` führt erst die `before`- und dann die `after`-Plugins der Aktion aus (siehe 5.5).
- Ist keine Aktion registriert und `required=True`, löst `call` `ActionNotRegistered` aus (`api.errors.ActionNotRegistered`, siehe 5.5). Mit `required=False` gibt es `None` zurück. Damit entfällt die Prüfung, die heute jeder Aufrufer selbst schreibt (siehe [plugins.md](plugins.md), „Andere Plugins aufrufen“).
- Direkte Aufrufe wie `plugins.iot_action_shelly_mqtt.execute(context, plugin_context, params)`, die es in Lösungen gibt, werden durch `api.action.call` ersetzt (siehe 8.2).

**`api.process`: Status des Plugin-Laufs**

| Aufruf | Bisher |
|---|---|
| `api.process.set_status_info(text)` | `ProcessTools.set_process_status_info(context, plugin_context, text)` |
| `api.process.cancel()` | `plugin_context['cancel']=True` |
| `api.process.set_transcript(data)` | `ProcessTools.set_process_transcript(context, plugin_context, data)`: Verlauf eines KI-Agenten in `api_process_log.ai_transcript` (16.12.2026, [ai-agent.md](ai-agent.md), 4.10) |

- **Statustext mit eigener Verbindung:** `ProcessTools.set_process_status_info` schreibt den Text heute über die Verbindung des Plugin-Laufs und committet sie danach. Damit committet ein Plugin, das nur seinen Fortschritt meldet, nebenbei alles, was im selben Request bisher geschrieben wurde. Künftig öffnet die Funktion für den Statustext eine eigene, kurze Verbindung (`AppInfo.create_connection()`), schreibt, committet und schließt sie. Die Transaktion des Plugins bleibt unberührt, der Text ist trotzdem sofort sichtbar. Die Signatur bleibt gleich, die Änderung gilt für Plugins der alten und der neuen Form.
- **Folge für Importe:** Plugins, die während eines Imports immer wieder einen Statustext setzen (`tuxlog_plugin_import-adif`, `tuxlog_plugin_import-cty`, `bank_plugin_import_csvmt940`, `bank_plugin_set_account_balance`), committen danach nicht mehr bei jedem Statustext. Ganz ohne Zwischen-Commit läuft ein Import trotzdem nur, wenn er keine weiteren Plugin-Läufe auslöst: `ProcessTools.create_process` und `ProcessTools.set_process_status` schreiben das Protokoll in `api_process_log` weiterhin über die Verbindung des Plugin-Laufs und committen sie. Das passiert bei jedem Schreiben in eine Tabelle mit registrierten Plugins und bei jedem `api.action.call`. Ein Request ist auch sonst keine Transaktion: `teardown_request` committet auch nach einem Fehler. Beides ist ein eigenes Thema außerhalb dieser Spezifikation (Issue #169).
- **Zwischen-Commits** setzt ein Plugin bei Bedarf ausdrücklich mit `api.db.commit()` (siehe 5.6).

**`api.file`: Dateien in `api_file`**

| Aufruf | Bisher |
|---|---|
| `api.file.read(remote_path)` | `File().read_file(context, remote_path)` |
| `api.file.create(file, remote_path, **args)` | `File().create_file(context, ...)` |
| `api.file.update(file, remote_path, **args)` | `File().update_file(context, ...)` |
| `api.file.exists(remote_path)` | `File().exists_file(context, remote_path)` |
| `api.file.read_upload(file_full_name, binary=False)` | `get_file_content(file_full_name)` (`core/file_system_tools.py`), mit `binary=True` die Bytes ohne Umwandlung |

`api.file.read_upload` liest den Text einer Datei, die `/v1.0/import` im Upload-Ordner abgelegt hat (Einstellung `upload.file.path`), und erkennt dabei die Kodierung. Den Pfad bekommt ein Plugin für `textfileimport2_<format>` in `params['data']['file_full_name']`. Liegt der Pfad außerhalb des Upload-Ordners, löst die Funktion `api.errors.NotAllowed` aus, fehlt die Datei, `api.errors.NotFound`. Beliebige Dateien des Servers liest die Fassade bewusst nicht (Entscheidung zu 12.1, Stufe 4 restapi.bank). Mit `binary=True` liefert sie die Bytes unverändert, z. B. für XML, dessen Kodierung der Parser aus der Kopfzeile liest (05.12.2026, [xml-import.md](xml-import.md)).

**`api.mqtt`: MQTT**

| Aufruf | Bisher |
|---|---|
| `api.mqtt.client(broker="default")` (Context-Manager) | `MqttClient(context, broker=...)` |
| `api.mqtt.publish(topic, payload, retain=False, broker="default", qos=None)` | `with MqttClient(context, broker=...) as c: c.publish(...)` |

`$instance` im Topic wird wie in `api_mqtt_endpoint` durch die Instanz-ID ersetzt. `broker` ist ein Profil aus `api_mqtt_broker` ([mqtt-relay.md](mqtt-relay.md), 7), ein unbekanntes oder inaktives Profil löst `MqttBrokerNotFound` aus. `qos=None` nimmt die Vorgabe des Profils. `publish` wartet höchstens 10 Sekunden, bis die Nachricht übergeben ist (bei `qos>0` bis zur Bestätigung des Brokers). Plugin-Verbindungen haben immer eine zufällige Client-ID.

**`api.xml`: XML lesen** (05.12.2026, Entscheidung zu 12.1)

| Aufruf | Bisher |
|---|---|
| `api.xml.read(xml, event, globals=None, aliases=None, callback=None)` → `globals` | `XmlReader(callback, context, event, globals, xml)`, `add_alias(...)`, `read()` |

Löst für jedes Element des XML ein Event aus: `publisher` ist der Pfad des Elements (z. B. `.ORDER.ITEM`), `event` der Parameter `event`, `type` `before` und `after`. Die Plugins der Elemente bekommen `tag`, `text`, `attrib`, `element`, `stack`, `is_item` und das gemeinsame `globals`. Ablauf, Reihenfolge und Beispiele: [xml-import.md](xml-import.md).

**`api.template`: Jinja**

| Aufruf | Bisher |
|---|---|
| `api.template.from_string(text)` | `JinjaTemplate.create_string_template(context, text)` |
| `api.template.from_file(path)` | `JinjaTemplate.create_file_template(context, path)` |
| `api.template.register_function(alias, fn)` | `JinjaEnvironment.register_template_function(alias, fn)` |
| `api.template.register_filter(alias, fn)` | `JinjaEnvironment.register_filter_function(alias, fn)` |

- **`register_function` und `register_filter` nur in `$app_start`:** Beide ändern die Jinja-Umgebung des Prozesses, nicht nur den Plugin-Lauf. Wie bei `api.endpoint.register` ist das eine Konvention ohne Prüfung. Ein Aufruf während eines Requests gilt nur in dem einen uwsgi-Prozess.
- **Variable `api` in jedem Template** (05.12.2026, Entscheidung zu 12.4): `JinjaTemplate` legt beim Anlegen der Jinja-Umgebung eine Fassade für den Context des Templates als globale Variable `api` an. Das gilt für Portalseiten, UI-Seiten, Fehlerseiten und `api.template.from_string`/`from_file`. Template-Funktionen einer Lösung erwarten `api` als erstes Argument, im Template also `{{ iot_get_sensor_value(api, 'wohnzimmer', 'temperature') }}`. Die Variable `context` bleibt unverändert für die Funktionen der restapi selbst (`dataquery(context, ...)`, `build_query_string(context, ...)`). Übergibt der Aufrufer `api` beim Rendern selbst (z. B. `iot_action_display`), hat diese Vorrang. Ohne registrierte Fassade (`Plugin.register_api`) gibt es die Variable nicht. Die Fassade hat keinen `plugin_context`, `api.process` schreibt also nicht in einen Plugin-Lauf.

**`api.endpoint`: eigene Endpunkte (nur in `$app_start`)**

| Aufruf | Bisher |
|---|---|
| `api.endpoint.register(url, action, methods=['POST'], blueprint="solution")` | `AppInfo.get_api(blueprint).add_resource(<Resource-Klasse>, url, methods=...)` |

Verbindet eine URL mit einer Aktion. Es wird keine `Resource`-Klasse übergeben. Details in 8.6.

- **Nur in `$app_start`:** `api.endpoint.register` wird ausschließlich in `$app_start`-Plugins aufgerufen (`before` oder `after`). `restapi.py` führt beide Phasen beim Start jedes Prozesses aus, bevor der erste Request kommt.
- **Konvention, keine Prüfung:** Die Fassade prüft nicht, wo `register` aufgerufen wird. Für die Einhaltung ist der Entwickler des Plugins verantwortlich. Ein Aufruf an anderer Stelle hat kein festgelegtes Verhalten: Während eines Requests gilt ein neuer Endpunkt höchstens in dem einen uwsgi-Prozess, oder Flask lehnt ihn ab. Im Timer- und im Msg-Dienst gibt es keinen Webserver, der ihn bedient.

**`api.request`: Daten des HTTP-Requests (nur in Aktionen hinter einem Endpunkt)**

| Aufruf | Bisher |
|---|---|
| `api.request.files(name='file')` → Liste von Dateien mit `filename`, `content_type` und `read()` | `request.files.getlist('file')` |

Dateiinhalte stehen bewusst nicht in `params`, denn `params` wird bei jedem Plugin-Lauf als JSON in `api_process_log` gespeichert (siehe 8.6).

**Weg der Dateien:** `ActionEndpoint` legt die hochgeladenen Dateien vor dem Aufruf der Aktion am echten `Context` ab und entfernt sie danach wieder. `api.request.files()` liest sie dort. Die Ablage ist ein Wert im Speicher des `Context`-Objekts (`set_userdata`), sie wird nirgends gespeichert und endet mit dem Request.

```python
# services/action_endpoint.py
files={name: request.files.getlist(name) for name in request.files}
context.set_userdata("$request_files", files)
try:
    output=Plugin.execute_action(context, action, input)
finally:
    context.set_userdata("$request_files", None)

# services/plugin_api.py, Bereich request
def files(self, name='file'):
    files=self._context.get_userdata("$request_files") or {}
    return files.get(name, [])
```

| Aufruf | Dateien sichtbar? | Grund |
|---|---|---|
| Synchrone Aktion hinter einem Endpunkt | ja | |
| Aktion, die von dieser Aktion mit `api.action.call` aufgerufen wird | ja | Sie läuft im selben `Context`. Das ist gewollt. |
| Asynchrones Plugin (`run_async=1`) | nein, leere Liste | `AsyncWrapper` hat einen eigenen System-Context, und der Request ist vielleicht schon beendet. |
| Aufruf über `/v1.0/action/<action>`, Timer, Warteschlange oder MCP | nein, leere Liste | Es gibt keine Dateien. |

Ein Import, der eine große Datei asynchron verarbeiten soll, legt sie im synchronen Teil mit `api.file.create(...)` in `api_file` ab und liest sie im asynchronen Plugin von dort (`api.file.read(...)`).

**`api.json`: JSON**

| Aufruf | Bisher |
|---|---|
| `api.json.serial` | `core.jsontools.json_serial` (für `json.dumps(..., default=...)`) |
| `api.json.dumps(obj)` | `json.dumps(obj, default=json_serial)` |
| `api.json.merge(a, b)` | `core.jsontools.merge(a, b)` |

**`api.ai`: Sprachmodell** ([core-ai-preparation.md](core-ai-preparation.md), 7, umgesetzt 14.12.2026)

| Aufruf | Ergebnis |
|---|---|
| `api.ai.chat(messages, system=None, tools=None, timeout=None)` | `ChatReply` (`services/ai_client.py`): `stop_reason`, `text`, `tool_calls` (`ToolCall` mit `id`, `name`, `input`, `result(text)`, `error(text)`), `usage`, `as_message()` |
| `api.ai.complete(prompt, system=None, schema=None, timeout=None)` | Text, mit `schema` ein nach dem JSON Schema geprüftes Dict |
| `api.ai.context(source)` | Text einer Kontextdatei: `db:<remote_path>` (`api_file`) oder `fs:<pfad>` (unter `ai/`) |

Modell, Schlüssel und Grenzen stehen in `api_setting` (`ai.*`) und werden bei jedem Aufruf gelesen. Ohne `ai.model` oder `ai.api_key` folgt `AiError`. Fehler: `api.errors.AiTimeout`, `AiUnavailable`, `AiError` (Basisklasse der beiden). `api.setting.get_value("ai.api_key")` ist nur für Administratoren erlaubt, sonst `NotAllowed`.

**`api.instance_id`**

Die Instanz-ID (`AppInfo.get_current_config("instance", "id", "_")`). Einen allgemeinen Zugriff auf `config.py` bietet die Fassade bewusst nicht, denn dort stehen Zugangsdaten. Werte für Plugins gehören in `api_setting` (`api.setting`).

**`api.errors`: Exceptions**

`api.errors.NotAllowed` (`RestApiNotAllowed`) und die übrigen Exceptions aus `core/exceptions.py`, die Plugins auslösen oder abfangen. Neu dazu kommen `api.errors.BadRequest`, `api.errors.NotFound` und `api.errors.ActionNotRegistered` (in `core/exceptions.py` als `RestApiBadRequest`, `RestApiNotFound` und `ActionNotRegistered`). Hinter einem Endpunkt bestimmen diese Exceptions den HTTP-Status (siehe 8.6).

**`api.context`**

Derselbe Context-Proxy, den das Plugin als ersten Parameter bekommt (siehe 6). Praktisch für Hilfsfunktionen, die nur `api` übergeben bekommen.

### 5.3 Nicht in der Fassade

- `XmlReader` ist seit 05.12.2026 als `api.xml.read` in der Fassade (5.2). `get_file_content` ist seit Stufe 4 als `api.file.read_upload` in der Fassade, beschränkt auf den Upload-Ordner (5.2).
- Alles, was es heute für Plugins nicht gibt. Die Fassade wächst nur bei Bedarf, damit sie kein Durchreicher für ganz `core/` und `services/` wird.

### 5.4 Beispiel

Vorher (`plugins/iot_plugin_sensor_watchdog.py`, gekürzt):

```python
from core.fetchxmlparser import FetchXmlParser
from core.plugin import Plugin
from core import log
from services.database import DatabaseServices

logger=log.create_logger(__name__)

def execute(context, plugin_context, params):
    fetchparser=FetchXmlParser(fetch, context)
    rs=DatabaseServices.exec(fetchparser, context, run_as_system=True, fetch_mode=0)

    if not rs.get_eof():
        alert={"input": {...}, "output": {}}
        Plugin(context, "api_create_alert", "execute").execute('before', alert)
        if 'id' not in alert['output']:
            logger.warning("kein Alarm angelegt: Aktion api_create_alert ist nicht registriert")
```

Nachher, ohne Import aus restapi:

```python
def execute(context, plugin_context, params, api):
    rs=api.db.fetchxml(fetch, run_as_system=True)

    if not rs.get_eof():
        api.action.call("api_create_alert", {...})
```

### 5.5 Ablauf einer Aktion: `before`, dann `after`

Heute führen Aufrufer einer Aktion nur die `before`-Plugins aus. Ein Eintrag mit `type='after'` (`publisher=<aktion>`, `event=execute`) läuft nie. Künftig läuft eine Aktion auf allen Wegen gleich ab: erst alle `before`-, dann alle `after`-Plugins, mit demselben `params`-Objekt. Ein `after`-Plugin sieht also das `output` der `before`-Plugins und kann es ergänzen.

Damit die Wege nicht auseinanderlaufen, liegt der Ablauf an einer Stelle in `core/plugin.py`:

```python
# core/plugin.py
@staticmethod
def execute_action(context, action, input):
    handler=Plugin(context, action, "execute")
    if not handler.has_plugins():
        raise ActionNotRegistered(action)

    params={"input": input, "output": {}}
    cancelled=handler.execute('before', params)
    if not cancelled:
        handler.execute('after', params)

    return params['output']
```

- **Wer es nutzt:** `POST /v1.0/action/<action>` (`api/action/__init__.py`), `ActionEndpoint` (8.6) und `api.action.call` (5.2).
- **Registriert** ist eine Aktion, wenn es mindestens einen `before`- oder `after`-Eintrag gibt (`Plugin.has_plugins()`). Sonst löst `execute_action` `ActionNotRegistered` aus. Die Exception trägt den Namen der Aktion (`err.action`).
- **Eigene Exception statt `RestApiNotFound`:** `RestApiNotFound` (`api.errors.NotFound`) lösen Plugins selbst aus, z. B. „Gerät nicht gefunden“. Mit derselben Klasse ließe sich eine fehlende Aktion davon nicht unterscheiden.
- **404 nur für die eigene Aktion:** `ActionEndpoint` und `/v1.0/action/<action>` antworten mit 404, wenn `ActionNotRegistered` für ihre eigene Aktion kommt (`err.action==action`). Kommt sie für eine andere Aktion, hat eine Aktion intern über `api.action.call` eine fehlende Aktion aufgerufen. Das ist ein Fehler der Installation, kein unbekannter Pfad, und ergibt 500. Der Vergleich über den Namen reicht: Läuft die eigene Aktion, ist sie registriert, sie kann also nicht selbst die fehlende sein.
- **`required=False`:** `api.action.call` fängt `ActionNotRegistered` nur für die aufgerufene Aktion ab (`err.action==name`) und gibt `None` zurück. Fehlt eine Aktion weiter unten in der Kette, geht die Exception weiter.
- **`after` entfällt** wie bei Tabellenänderungen (siehe [plugins.md](plugins.md)), wenn ein `before`-Plugin `cancel` setzt oder eine Exception weitergibt (`raise_exception: True`). Eine Exception, die der Wrapper abfängt (`raise_exception: False`), hält `after` nicht auf.
- **Asynchrone Plugins** (`run_async=1`) laufen wie bisher in einem eigenen Thread. Sie können `output` nicht mehr beeinflussen und `after` nicht verhindern.
- **Vor der Umstellung** prüfen, ob es in den Instanzen schon `after`-Einträge für Aktionen gibt. Sie liefen bisher nie und laufen danach bei jedem Aufruf.

### 5.6 Commit: `api.db.commit()`

`api.db.commit()` committet die Transaktion des Plugin-Laufs (`context.commit()` am echten `Context`). Es ist in jedem Plugin erlaubt, synchron und asynchron. **Für die Folgen ist der Entwickler des Plugins verantwortlich.** Ohne `commit()` committet wie bisher der Aufrufer: der Request in `teardown_request`, der `AsyncWrapper` am Ende des Threads.

Committet wird nicht nur die Arbeit des Plugins, sondern alles, was auf derselben Verbindung bisher geschrieben wurde:

| Lauf | Was `api.db.commit()` committet | Risiko |
|---|---|---|
| Asynchrones Plugin (`run_async=1`, auch über die Warteschlange) | Nur die Arbeit dieses Plugins. Es hat einen eigenen System-Context. | Gering. Der übliche Fall für Zwischen-Commits bei langen Importen. |
| Synchrones `before`-Plugin einer Tabellenänderung | Alles, was der Request vor dem Plugin geschrieben hat. Die auslösende Anweisung läuft erst danach. | Schlägt die Anweisung fehl oder setzt ein späteres Plugin `cancel`, bleibt der bereits committete Teil stehen. |
| Synchrones `after`-Plugin einer Tabellenänderung | Die auslösende Anweisung und alles davor. | Scheitert der Request danach noch, lässt sich nichts mehr zurückrollen. |
| Synchrone Aktion (`/v1.0/action`, Endpunkt, `api.action.call`) | Alles im Request des Aufrufers, bei `api.action.call` auch die bisherige Arbeit des aufrufenden Plugins. | Der Aufrufer weiß nicht, dass die aufgerufene Aktion committet. |

**Heutiger Stand:** Die Tabelle beschreibt die Folgen für den Fall, dass die Transaktion des Requests bis zum Plugin offen ist. Das ist erst so, wenn Issue #169 gelöst ist. Heute committet `ProcessTools.create_process` die Verbindung vor jedem Plugin-Lauf (siehe 5.2, `api.process`). Was der Request vor dem Plugin geschrieben hat, ist dann schon committet, auch ohne `api.db.commit()`. Die Regeln unten gelten trotzdem schon jetzt, damit Plugins nach #169 nicht angepasst werden müssen.

Regeln für die Dokumentation in [plugins.md](plugins.md):

- **Im Zweifel nicht committen.** Der Normalfall ist ein Plugin ohne `commit()`.
- **Zwischen-Commits** gehören in asynchrone Plugins, z. B. ein Import, der alle 500 Zeilen committet. Bricht er ab, bleiben die committeten Zeilen stehen. Er sollte deshalb wiederholbar sein, also schon importierte Zeilen erkennen.
- **Synchron** nur committen, wenn die Folgen aus der Tabelle oben gewollt sind. Eine Aktion, die committet, sagt das in ihrer Beschreibung (`api_mcp_tool.description`, Kommentar im Modul), damit Aufrufer es wissen.
- **Kein Rollback:** Die Fassade bietet kein `rollback()`. Ein Plugin bricht mit einer Exception ab, den Rest erledigt der Aufrufer.

## 6. Context-Proxy

### 6.1 Zweck

Plugins der neuen Form bekommen statt des echten `Context` einen `ContextProxy`. Er bietet nur, was Plugins über Benutzer, Session und Request lesen dürfen. Alles, was die Datenbankverbindung oder die Transaktion betrifft, fehlt.

### 6.2 Ort

`core/context.py`, Klasse `ContextProxy`. Der Proxy braucht nur den `Context`, also gehört er nach `core/`. Der Wrapper in `core/plugin.py` erzeugt ihn einmal je Lauf und übergibt ihn an `Plugin.create_api()` (siehe 4.3). Die Fassade gibt denselben Proxy als `api.context` heraus, sie erzeugt keinen eigenen.

### 6.3 Methoden

| Erlaubt (reicht an den echten `Context` weiter) | Nicht vorhanden |
|---|---|
| `get_username()`, `get_user_id()`, `get_userinfo()` | `get_connection()`, `set_connection()` |
| `get_session_id()` | `commit()`, `close()` |
| `get_session_value(name, default=None)`, `get_session_values()` | `get_last_inserted_id()` (die ID liefert `Recordset.get_inserted_id()` bzw. `api.db.insert()`) |
| `get_arg(name, default="")`, `get_args()` | `set_auto_commit()`, `get_auto_commit()`, `set_auto_logoff()`, `get_auto_logoff()` |
| `get_userdata(key, default=None)`, `set_userdata(key, data)` | `set_session_id()`, `set_session_values()`, `set_session_value()`, `set_userinfo()`, `set_arg()` |

Die Grundlage sind die Methoden, die Plugins heute am `context` aufrufen (`get_userdata`, `set_userdata`, `get_username`, `get_session_id`), ergänzt um die übrigen lesenden Methoden.

### 6.4 Verhalten

- **Positivliste:** Der Proxy definiert die erlaubten Methoden ausdrücklich. Er leitet nicht per `__getattr__` alles weiter. Neue Methoden am `Context` sind damit für Plugins erst sichtbar, wenn sie bewusst in den Proxy aufgenommen werden.
- **Klare Meldung:** Der Zugriff auf eine der gesperrten Methoden aus 6.3 (rechte Spalte) löst `PluginApiMisuse` aus (neu in `core/exceptions.py`), mit Hinweis auf die Fassade, z. B. `get_connection() is not available in plugins, use api.db` oder `commit() is not available in plugins, use api.db.commit()`. Das trifft auch Plugins der neuen Form, die den Proxy an eine `core`-Funktion weitergeben (z. B. `FetchXmlParser(xml, context)` oder `entity.insert(context)`). Diese Funktionen rufen intern `get_connection()` auf. Der richtige Weg ist dann `api.db`.
- **Programmierfehler, kein Rechteproblem:** `PluginApiMisuse` ist bewusst nicht `RestApiNotAllowed`. Hinter einem Endpunkt würde `NotAllowed` zu 403 mit dem Text der Exception, obwohl der Fehler im Plugin liegt. `PluginApiMisuse` ergibt 500 (siehe 8.6) und steht nicht in `api.errors`, denn Plugins lösen sie weder aus noch fangen sie sie ab.
- **Unbekannte Namen:** Jeder andere Name, der weder erlaubt noch gesperrt ist, löst den normalen `AttributeError` aus. So funktionieren `hasattr(context, name)` und `getattr(context, name, default)` wie erwartet, auch in Bibliotheken wie `copy`, Jinja oder Debuggern, die Attribute auf diese Weise abfragen.
- **Eigenes `__repr__`/`__str__`:** Der Proxy zeigt sich als `<ContextProxy user=<username> session=<session_id>>` und gibt dabei nichts vom echten `Context` preis.
- **Kein Weg zurück:** Der Proxy hat keine öffentliche Methode oder Eigenschaft, die den echten `Context` liefert. Die Fassade bekommt den echten `Context` von `core/plugin.py` direkt, nicht über den Proxy.
- **Kein eigener Zustand:** Der Proxy hält nur die Referenz auf den `Context`. `set_userdata` schreibt in den echten `Context`, damit Daten wie bisher zwischen Plugins desselben Requests geteilt werden.
- **Reservierte Schlüssel:** Schlüssel in den Userdata, die mit `$` beginnen, gehören dem Core (z. B. `$request_files`, siehe 5.2). Plugins lesen und schreiben sie nicht über `get_userdata`/`set_userdata`, sondern über die Fassade (`api.request.files()`). Das ist eine Konvention, der Proxy prüft sie nicht.

## 7. Schichten

| Teil | Ort | Schicht | Importiert |
|---|---|---|---|
| `ContextProxy` | `core/context.py` | core | core |
| `Plugin.register_api()`, `Plugin.create_api()`, Aufruf mit 3 oder 4 Argumenten | `core/plugin.py` | core | core |
| `PluginApi` und Bereiche | `services/plugin_api.py` | services | core, services |
| `ActionEndpoint`: allgemeine `Resource`-Klasse für `api.endpoint.register` (8.6) | `services/action_endpoint.py` | services | core, services |

Die Reihenfolge `core → services → shared → plugins/api/ui` aus [architecture-test.md](architecture-test.md) bleibt unverändert. `PluginApi` importiert nichts aus `shared`. `ActionEndpoint` liegt nicht in `api/`, weil außer `restapi.py` niemand `api/` importieren darf (R2), die Fassade die Klasse aber zum Registrieren braucht. Flask wird in `services/` schon heute genutzt (`services/httpresponse.py`).

## 8. Sonderfälle

### 8.1 Inline-Code (`api_exec_inline_code`)

`api_exec_inline_code` wird in Stufe 2 wie die anderen Plugins auf die neue Form umgestellt. Der Inline-Code bekommt dann `context` als Context-Proxy und zusätzlich die Variable `api`, also dasselbe wie ein Plugin der neuen Form:

```python
def execute(context, plugin_context, params, api):
    code=plugin_context['inline_code']
    globals={'params': params}
    locals={'context': context, 'plugin_context': plugin_context, 'api': api, ...}
    exec(code, globals, locals)
```

- **Bruch:** Inline-Code, der `context` an `core`- oder `services`-Funktionen weitergibt (z. B. `FetchXmlParser(xml, context)` und `DatabaseServices.exec(..., context)`), läuft danach nicht mehr und muss auf `api` umgestellt werden (`api.db.fetchxml(xml, ...)`). Der Proxy meldet das mit `PluginApiMisuse` und dem Hinweis auf `api.db` (siehe 6.4).
- **Vor der Umstellung** in jeder Instanz die Einträge in `api_event_handler` mit gefülltem `inline_code` ansehen und anpassen. Inline-Code steht nur in der Datenbank, der Architekturtest sieht ihn nicht.
- **Keine Ausnahme mehr:** `api_exec_inline_code` ist ein normales Plugin der neuen Form. R5 gilt auch für das Modul selbst.

### 8.2 Plugins, die `execute()` eines anderen Plugins direkt aufrufen

In Lösungen gibt es Aufrufe wie `plugins.iot_action_shelly_mqtt.execute(context, plugin_context, params)`. Wird das aufgerufene Plugin auf die neue Form umgestellt, fehlt beim direkten Aufruf das vierte Argument. Deshalb gilt: **erst die Aufrufer auf `api.action.call` umstellen, dann das aufgerufene Plugin.** Ein Standardwert `api=None` ist kein Ersatz. Das Plugin liefe dann ohne Fassade weiter und schlüge erst beim ersten Zugriff auf `api` fehl. Solche Importe findet R6 (siehe 8.5).

### 8.3 Hilfsmodule

Ein **Hilfsmodul** ist ein Modul in `plugins/` ohne Funktion `execute()` auf oberster Ebene, z. B. `bank_lib_account_tools`, `iot_common` oder `dxcallinfo`. Der Dateiname ist dafür nicht entscheidend (siehe 8.5). Hilfsmodule werden von Plugins direkt importiert.

Hilfsmodule bekommen die Fassade nicht automatisch. Sie bekommen sie vom aufrufenden Plugin als Parameter, z. B. `AccountTools(api)` statt `AccountTools(context)`. Bis ein Hilfsmodul umgestellt ist, darf es weiter aus `core` und `services` importieren (siehe 10).

### 8.4 Asynchrone Plugins

Siehe 4.3: Die Fassade gehört zum Context des Threads, nicht zu dem des Aufrufers. Ein asynchrones Plugin darf die Fassade nicht in Modulvariablen ablegen, wie jeden anderen Zustand auch.

### 8.5 Plugins und Hilfsmodule im Architekturtest

Heute unterscheidet `tools/architecture.py` in `plugins/` nicht zwischen Plugins und Hilfsmodulen. Importe ohne Paketnamen wie `import bank_lib_account_tools` prüft er gar nicht, weil der Name keine Schicht ist.

**Erkennung:** Mit `ast` wird geprüft, ob die Datei auf oberster Ebene eine Funktion `execute` definiert.

- Mit `execute()`: **Plugin**. Erfüllt `execute` die Regel aus 4.2 für die neue Form, ist es ein Plugin der **neuen Form**.
- Ohne `execute()`: **Hilfsmodul**.

Andere Merkmale scheiden aus:

- **Namenskonvention** (`*_lib_*`): Viel genutzte Hilfsmodule halten sich nicht daran, z. B. `iot_common` (8 Nutzer) oder `dxcallinfo`.
- **Eintrag in `api_event_handler`**: Der Architekturtest läuft ohne Datenbank.

**Regeln:**

| Regel | Inhalt |
|---|---|
| **R5** | Ein Plugin der neuen Form importiert nichts aus `core` oder `services`. Hilfsmodule und Plugins der alten Form fallen nicht darunter. |
| **R6** | Kein Modul in `plugins/` importiert ein anderes Modul aus `plugins/`, das `execute()` definiert. Plugins rufen sich über `api.action.call` auf (siehe 5.2 und 8.2), Hilfsmodule dürfen importiert werden. |

**Auflösung der Importe für R6:** Der Test bildet aus allen geprüften Dateien in `plugins/` eine Liste „Modulname → hat `execute()`“. Ein Import wird mit seinem ersten Namensteil dagegen geprüft. `import x`, `from x import y` und `from plugins.x import y` werden gleich behandelt. Ein Name, der nicht in der Liste steht (Standardbibliothek, fremde Pakete, Module aus `plugin.root`), ist kein Treffer.

**Treffer heute:** In den Plugins dieses Repositorys gibt es keine. In den Lösungen (Stand 02.12.2026) trifft R6 genau die direkten Aufrufe aus 8.2:

| Importiertes Plugin | importiert von |
|---|---|
| `iot_action_shelly_mqtt`, `iot_action_dk9mbs_mqtt`, `iot_action_gw` | `api_action_set_record_meta`, `iot_action_device_switch` |
| `iot_action_device_switch` | `iot_endpoint_device` (`Resource`-Klasse, entfällt nach 8.6), `iot_app_start` |

**Einschränkungen:**

- **Lösungen:** Der Test prüft nur Dateien unter Versionskontrolle (siehe [architecture-test.md](architecture-test.md), 7.1). Für Lösungen wendet `tools/solution.py` R5 und R6 als Warnung an, wie R3 und R4. Für R6 baut es die Liste aus den Plugins der Lösung und denen in `<restapi>/plugins/`, sonst lassen sich Importe zwischen beiden nicht auflösen.
- **Endpunkte:** Die heutigen `Resource`-Klassen in Lösungen (z. B. `iot_endpoint_device`) haben kein `execute()` und gelten damit als Hilfsmodule. Nach der Umstellung auf 8.6 gibt es sie nicht mehr. In `plugins/` bleiben dann nur Plugins und Hilfsmodule. Im Architekturtest dieses Repositorys ist R6 wie alle Regeln ein Fehler, ohne Ausnahmeliste (siehe [architecture-test.md](architecture-test.md), 7.3).
- **Plugin mit Hilfsfunktionen:** Importiert ein Modul ein Plugin nur wegen dessen Hilfsfunktionen, ist das ein Treffer. Die Hilfsfunktionen gehören dann in ein eigenes Hilfsmodul. Das ist gewollt.
- **Dynamische Importe** (`importlib.import_module(name)`) erkennt der Test wie bisher nicht (siehe [architecture-test.md](architecture-test.md), 6).

### 8.6 Endpunkte

Plugins schreiben keine `flask_restx.Resource`-Klassen mehr. **Ein Endpunkt ist eine zweite Adresse für eine Aktion.** Er besteht aus zwei Teilen:

1. **Registrierung** in einem `$app_start`-Plugin (Konvention, siehe 5.2):

   ```python
   def execute(context, plugin_context, params, api):
       api.endpoint.register("/iot/v1.0/device/<device>/<value>/<command>", action="iot_device_switch", methods=['POST'])
       api.endpoint.register("/iot/v1.0/device/<device>/<value>/<port>/<command>", action="iot_device_switch", methods=['POST'])
   ```

2. **Aktion**, ein normales Plugin (`api_event_handler`: `publisher=iot_device_switch`, `event=execute`, `type=before`):

   ```python
   def config():
       return {"raise_exception": True}

   def execute(context, plugin_context, params, api):
       device=params['input']['device']
       ...
       params['output']['status']="ok"
   ```

**Allgemeine `Resource`-Klasse `ActionEndpoint`** (`services/action_endpoint.py`, siehe 7): `api.endpoint.register` hängt sie mit der URL und dem Aktionsnamen an den Blueprint.

**Aktionsname und Endpoint-Name:** Es gibt nur eine Klasse `ActionEndpoint` für alle Registrierungen. Die URL enthält den Aktionsnamen nicht. `register` gibt ihn deshalb über `resource_class_kwargs` an die Instanz weiter, flask-restx reicht diese Werte an `__init__` durch. Ohne `endpoint=` leitet flask-restx den Endpoint-Namen aus dem Klassennamen ab, dann bekämen alle Registrierungen denselben Namen. Jede Registrierung bekommt deshalb einen eigenen Namen aus Aktion, URL und Methoden. Der Name darf keinen Punkt enthalten: Flask trennt am Punkt den Blueprint vom Endpoint (`solution.<endpoint>`), und URLs wie `/iot/v1.0/...` enthalten Punkte. Der Name ist deshalb ein Hash. Ein bloßes Ersetzen der Sonderzeichen könnte zwei URLs denselben Namen geben (`/a.b` und `/a_b`):

```python
# services/action_endpoint.py
class ActionEndpoint(Resource):
    def __init__(self, api=None, *args, action=None, **kwargs):
        super().__init__(api, *args, **kwargs)
        self._action=action

    def post(self, **path_args):
        ...
        output=Plugin.execute_action(g.context, self._action, input)

# services/plugin_api.py, Bereich endpoint
def register(self, url, action, methods=['POST'], blueprint="solution"):
    methods=sorted(m.upper() for m in methods)
    key=f"{action}|{url}|{','.join(methods)}"
    endpoint="action_"+hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    AppInfo.get_api(blueprint).add_resource(ActionEndpoint, url, methods=methods,
        endpoint=endpoint, resource_class_kwargs={"action": action})
```

- `ActionEndpoint` definiert `get`, `post`, `put` und `delete`, alle mit demselben Ablauf. Welche Methode erreichbar ist, bestimmt `methods` bei der Registrierung.
- Wird dieselbe Kombination aus Aktion, URL und Methoden in einem Prozess zweimal registriert, lehnt Flask das ab. Das ist ein Fehler im `$app_start`-Plugin.
- Keine Unterklasse je Registrierung (`type(...)`): `resource_class_kwargs` kommt ohne dynamisch erzeugte Klassen aus und lässt sich leichter testen.

Bei einem Request:

- **Anmeldung:** wie bei allen Endpunkten in `before_request`. Die Klasse nutzt den `Context` aus `g.context`. Plugins greifen nie auf `flask.g` oder `flask.request` zu.
- **Eingabe:** `input` setzt sich aus Pfadparametern, Query-Argumenten und Body zusammen. Bei gleichem Namen gewinnt der Pfadparameter vor dem Query-Argument und das Query-Argument vor dem Body. Ein Pfadparameter lässt sich so nicht über Query oder Body verändern. Kommt ein Name in Query oder Formular mehrfach vor, gilt der erste Wert. Der Body hängt vom `Content-Type` ab:

  | Body | Beitrag zu `input` |
  |---|---|
  | leer | nichts (wie ein leeres Objekt) |
  | `application/json` | das JSON-Objekt. Ist es kein Objekt (Array, Zahl, Text), oder ist das JSON ungültig: 400 |
  | `multipart/form-data`, `application/x-www-form-urlencoded` | die Formularfelder (`request.form`). Dateien nicht, siehe unten |
  | jeder andere `Content-Type` | 400 |

  Bei 400 wird die Aktion nicht aufgerufen.
- **Dateien:** Hochgeladene Dateien (`multipart/form-data`) kommen nicht nach `input`, denn `params` wird bei jedem Plugin-Lauf als JSON in `api_process_log` gespeichert. Die Aktion liest sie mit `api.request.files()` (siehe 5.2). Die übrigen Formularfelder desselben Uploads stehen in `input`.
- **Aufruf:** wie `POST /v1.0/action/<action>` über `Plugin.execute_action(context, action, input)`, also erst `before`, dann `after` (siehe 5.5). Ist für die Aktion kein Plugin registriert, antwortet der Endpunkt mit 404. Fehlt eine Aktion, die von dieser Aktion über `api.action.call` aufgerufen wird, antwortet er mit 500 (siehe 5.5).
- **Gleiches Verhalten in `/v1.0/action/<action>`:** Der vorhandene Action-Endpunkt (`api/action/__init__.py`) antwortet heute auch ohne registriertes Plugin mit 200 und leerem `output`. Er wird ebenfalls auf `Plugin.execute_action` und damit auf 404 und den Ablauf `before`/`after` umgestellt. Dabei darf das `except Exception` dort die `HTTPException` aus `abort()` nicht abfangen, sonst wird aus 404 (und aus dem heutigen 400 bei fehlendem JSON) ein 500. Die Fehler werden wie bei `ActionEndpoint` abgebildet (siehe „Fehler“ unten), auch bei 500: Heute gibt `abort(500, f"{err}")` den Text der Exception an den Client, künftig nur eine allgemeine Meldung. Die Details stehen im Log und in `api_process_log`.
- **Antwort:** `params['output']` als JSON mit Status 200.
- **Fehler:** `api.errors.BadRequest` → 400, `api.errors.NotAllowed` → 403, `api.errors.NotFound` → 404, `ActionNotRegistered` für die eigene Aktion → 404 (siehe 5.5), jede andere Exception → 500, ausdrücklich auch `ActionNotRegistered` für eine andere Aktion und `PluginApiMisuse` (siehe 6.4). Bei 400, 403 und 404 geht der Text der Exception an den Client, bei 500 nur eine allgemeine Meldung. Die Details stehen im Log und in `api_process_log` (siehe [plugins.md](plugins.md), „Eigene Endpunkte“).
- **`raise_exception: True`:** Eine Aktion hinter einem Endpunkt muss Fehler weitergeben. Sonst fängt der Wrapper die Exception ab, und der Client bekommt 200 mit leerem `output`. `api.endpoint.register` warnt beim Registrieren im Log, wenn eines der synchronen Plugins der Aktion (`before` oder `after`, `run_async=0`) `raise_exception` nicht auf `True` setzt. Asynchrone Plugins zählen nicht, sie können die Antwort ohnehin nicht beeinflussen. Ist für die Aktion beim Registrieren noch kein Plugin eingetragen, gibt es keine Warnung: Der Endpunkt antwortet dann mit 404, bis eines eingetragen ist.

**Folgen:**

- In `plugins/` gibt es nur noch **Plugins** (mit `execute()`) und **Hilfsmodule** (ohne). Für beide gelten die Regeln aus 8.5 ohne Sonderfall.
- Dieselbe Logik ist über den Endpunkt, über `/v1.0/action/<action>`, als MCP-Tool (`api_mcp_tool`) und über `api.action.call` erreichbar.
- Plugins importieren nichts mehr aus Flask (`Resource`, `g`, `request`, `abort`, `make_response`).

**Was dabei wegfällt:**

| Bisher mit `Resource`-Klasse | Mit `api.endpoint.register` |
|---|---|
| Antworten, die kein JSON sind (Text, Datei-Download, Streaming, HTML) | Nicht vorgesehen. Heute braucht das keiner der vorhandenen Endpunkte (`iot_endpoint_device` antwortet mit `"OK"`). Kommt ein Fall, wird `ActionEndpoint` gezielt erweitert (offene Frage 12.2). |
| Eigene HTTP-Header pro Antwort | Wie oben. Die global konfigurierten Header aus `api_http_header` gelten weiter. |
| Swagger-Doku mit `@api.doc(parser=...)` | Nur eine allgemeine Beschreibung. Parameter könnten später wie bei `api_mcp_tool` als JSON Schema hinterlegt werden. |
| Mehrere HTTP-Methoden in einer Klasse (`get`, `post`, `delete`) | Dieselbe URL einmal je Methode registrieren, mit derselben oder verschiedenen Aktionen. |

Braucht ein Endpunkt wirklich die volle Kontrolle über Flask, gehört er nicht in ein Plugin, sondern als `Resource`-Klasse nach `api/` im Core.

**Übergang:** Vorhandene `Resource`-Endpunkte in Lösungen (`iot_endpoint_device`, `tuxlog_endpoint_adif`, `tuxlog_endpoint_cty`, `tuxlog_adif`) und die Registrierung über `AppInfo.get_api(...).add_resource(...)` in `$app_start`-Plugins der alten Form laufen unverändert weiter. Sie werden in Stufe 4 umgestellt (siehe 10).

**Antwortformat beim Umstellen:** Ein umgestellter Endpunkt antwortet mit `output` als JSON. Bisherige Antworten können anders aussehen, z. B. antwortet `iot_endpoint_device` heute mit `"OK"`. Vor dem Umstellen prüfen, welche Clients (Geräte, Skripte) den Endpunkt aufrufen und ob sie die Antwort auswerten. Wenn ja, entweder die Clients anpassen oder den Endpunkt erst umstellen, wenn 12.2 entschieden ist.

## 9. Tests

### 9.1 Grundsätze

- **Die Fassade ist eine öffentliche Schnittstelle.** Plugins in fremden Repositories hängen von ihr ab. Jede Funktion der Fassade hat deshalb mindestens einen Test, und jede Änderung an Namen oder Parametern fällt in einem Test auf (9.4).
- **Zwei Ebenen:**
  - *Ohne Datenbank* prüfen Tests mit `unittest.mock` (Standardbibliothek), dass jede Funktion an die richtige Funktion in `core`/`services` weiterreicht, mit dem **echten** `Context` (nicht dem Proxy) und den richtigen Parametern und Voreinstellungen (z. B. `run_as_system=False`). Diese Tests laufen schnell und ohne Datenbankverbindung, brauchen aber eine `config.py`: `services/database.py` und `core/appinfo.py` lesen sie schon beim Import. Ein Ersatzmodul für `config` im Test ist bewusst nicht vorgesehen. Anders als der Architekturtest laufen sie deshalb nicht in einer Umgebung ohne `config.py`.
  - *Mit Datenbank* prüfen Tests das Zusammenspiel: Rechte, Transaktion, Protokoll in `api_process_log`. Wie alle Tests der restapi gegen die Test-Datenbank aus `config.py`, ohne Attrappen.
- **Erweitern der Fassade:** Wer eine Funktion ergänzt, ergänzt im selben Commit die Tabelle in 5.2, die Tests aus 9.3 und die Liste aus 9.4. Fehlt einer der Tests, schlägt der Vollständigkeitstest fehl (9.4).
- **Aufräumen:** Tests, die globalen Zustand ändern (`Plugin.register_api()`, Jinja-Funktionen, Datensätze), stellen ihn in `tearDown` wieder her.

### 9.2 Mechanik: Aufruf, Proxy, Registrierung

**Ohne Datenbank** (`test/test_plugin_api_unit.py`):

- Erkennung der Form: drei Parameter → alt; vier Parameter, `*args` → neu; `execute(context, plugin_context, params, api=None)` → neu; fünf Parameter, der fünfte mit Vorgabewert → neu; fünf Pflichtparameter → alt (der Aufruf scheitert mit `TypeError`).
- `ContextProxy`: Erlaubte Methoden reichen an eine Attrappe des `Context` weiter. Alle gesperrten Methoden aus 6.3, z. B. `get_connection()`, `commit()` und `close()`, lösen `PluginApiMisuse` aus, nicht `RestApiNotAllowed`. Ein unbekannter Name löst `AttributeError` aus, `hasattr` liefert dafür `False` und `getattr(..., default)` den Vorgabewert. `repr()` und `str()` zeigen Benutzer und Session, nicht den echten `Context`. Es gibt kein Attribut, das den echten `Context` liefert.
- `Plugin.create_api()` ohne Registrierung löst die Exception aus 4.4 aus, mit Registrierung entsteht bei jedem Aufruf ein neues Objekt. Das Objekt bekommt den echten `Context` und den übergebenen Proxy.

**Mit Datenbank** (`test/test_plugin_api.py`, Plugins als Module in `/tmp` wie in `integrationtest.sh`):

- Ein Plugin der alten Form bekommt den echten `Context` und kein viertes Argument.
- Ein Plugin der neuen Form bekommt einen `ContextProxy` und eine `PluginApi`.
- Asynchrones Plugin der neuen Form: Die Fassade arbeitet mit dem System-Context des Threads, nicht mit dem des Aufrufers.
- Ohne `Plugin.register_api()`: Ein Plugin der neuen Form endet mit `status_id=20`, eines der alten Form läuft.
- Eine Exception in einem Plugin der neuen Form wird wie bisher protokolliert, `raise_exception` gilt unverändert.

### 9.3 Fassade je Bereich

Jede Zeile ist mindestens ein Test. „Unit“ steht für `test/test_plugin_api_unit.py` (ohne Datenbank), „DB“ für `test/test_plugin_api.py`.

| Bereich | Unit (Weiterreichen, Voreinstellungen) | DB (Zusammenspiel) |
|---|---|---|
| `api.db.fetchxml`, `fetchsql` | Parser und `DatabaseServices.exec` mit echtem Context, `run_as_system=False`, `fetch_mode=0`, `page`/`page_size`; `fetch_mode=-1` und `2` → `WrongFetchMode` ohne Aufruf von `exec` | Ergebnis lesen; ohne Recht auf die Tabelle → `RestApiNotAllowed`, mit `run_as_system=True` erlaubt |
| `api.db.by_alias`, `lookup`, `build_by_alias` | Parameter an `build_fetchxml_*` | Datensatz anlegen und lesen über `by_alias` |
| `api.db.escape` | Sonderzeichen (`<`, `&`, `"`) wie `escape_xml_value` | – |
| `api.db.objects`, `insert`, `update` | Modellklasse bekommt den echten Context | Insert liefert die id, Update ändert den Datensatz, Select über `objects` findet ihn; Rechte wie bei `fetchxml` |
| `api.setting.get_value` | Weiterreichen mit Vorgabewert | vorhandene Einstellung und Vorgabewert bei fehlender |
| `api.log` | Logger trägt den Modulnamen des Plugins | – |
| `api.meta.*` | Weiterreichen aller Parameter | Metadaten einer bekannten Tabelle; unbekannte Tabelle → Fehler wie bei `read_table_meta` |
| `api.permission.*` | ohne `username` gilt der angemeldete Benutzer | Admin und Nicht-Admin (wie `test_plugin_api_mcp_schema`) |
| `api.action.call` | – | Rückgabe von `output`; fehlende Aktion mit `required=True` → `ActionNotRegistered` mit `err.action`, mit `required=False` → `None`; fehlt eine Aktion weiter unten in der Kette, gibt auch `required=False` die Exception weiter; `api.errors.NotFound` aus der aufgerufenen Aktion kommt unverändert beim Aufrufer an; Exception der Aktion mit `raise_exception: True` kommt beim Aufrufer an; aufgerufene Aktion der alten und der neuen Form; `after` läuft nach `before` und sieht dessen `output`; `after` entfällt nach `cancel` und nach weitergegebener Exception; Aktion nur mit `after`-Eintrag läuft |
| `api.db.commit` | ruft `commit()` am echten Context auf, nicht am Proxy | eingefügter Datensatz ist nach `commit()` über eine zweite Verbindung sichtbar, vorher nicht; im synchronen und im asynchronen Plugin. Die Testtabelle hat keine registrierten Plugins, sonst committet `ProcessTools.create_process` schon vorher (siehe 5.6) |
| `api.process.set_status_info`, `cancel`, `set_transcript` | `cancel()` setzt `plugin_context['cancel']`, `set_transcript` reicht an `ProcessTools` weiter | Statustext in `api_process_log`, über eine zweite Verbindung sofort lesbar; ein vorher im selben Plugin-Lauf eingefügter, noch nicht committeter Datensatz ist danach über eine zweite Verbindung nicht sichtbar; `cancel()` in einem synchronen `before`-Plugin verwirft ein `insert` |
| `api.file.*` | Weiterreichen an `File` | Datei anlegen, prüfen, lesen, ändern, danach löschen |
| `api.mqtt.client`, `publish` | `MqttClient` als Attrappe: Broker-Profil, Topic mit ersetztem `$instance`, Payload, `qos` (Vorgabe des Profils), `retain`, Warten auf die Übergabe, Verbindung wird geschlossen. Ohne Broker, deshalb nur Unit | – |
| `api.template.*` | `register_function`/`register_filter` registrieren und werden in `tearDown` entfernt | `from_string` rendert mit einer registrierten Funktion |
| `api.endpoint.register`, `api.request.files` | – | siehe 9.5 |
| `api.json.*` | `dumps` mit Datum und `Decimal`, `merge` | – |
| `api.ai.*` | `ClaudeClient` als Attrappe: Einstellungen `ai.*`, Timeout-Vorgabe, Fehler ohne Schlüssel, Modell oder bei unbekanntem Anbieter, `complete` mit und ohne Schema, `context` mit `db:` und `fs:` und unzulässigen Pfaden (`test_plugin_api_unit.py`, SDK-Attrappe in `test_ai_client.py`) | Einstellungen vorhanden, ein kurzer `complete` mit dem echten Modell nur bei gesetztem `ai.api_key` (`test_ai_live.py`) |
| `api.instance_id` | Wert aus `get_current_config("instance", "id", "_")` | – |
| `api.errors.*` | Klassen sind die aus `core/exceptions.py` | – |
| `api.context` | ist derselbe Proxy wie das erste Argument | – |

### 9.4 Vollständigkeit und Schnittstelle

Zwei Tests ohne Datenbank sichern, dass die Fassade nicht still wächst oder sich ändert:

- **Schnittstellentest:** Der Test liest mit `inspect` alle öffentlichen Bereiche und Funktionen von `PluginApi` samt Parametern und vergleicht sie mit einer festen Liste im Test (`EXPECTED_API`). Jede Abweichung (neue, entfernte oder geänderte Funktion, geänderter Parameter oder Vorgabewert) lässt ihn fehlschlagen. Wer die Liste anpasst, ändert bewusst die öffentliche Schnittstelle und passt 5.2 an. Entfernen oder Umbenennen bricht Plugins in Lösungen und braucht eine eigene Entscheidung.
- **Vollständigkeitstest:** Für jede Funktion in `EXPECTED_API` muss es in `test/test_plugin_api_unit.py` oder `test/test_plugin_api.py` eine Testmethode mit dem Namen `test_<bereich>_<funktion>` geben (z. B. `test_db_fetchxml`, `test_setting_get_value`). Der Test prüft das über die Testklassen (`unittest.TestLoader().getTestCaseNames`). Eine neue Funktion ohne Test lässt ihn fehlschlagen.

Nicht jeder Bereich besteht aus Funktionen. Für diese gilt in `EXPECTED_API` und im Vollständigkeitstest:

| Bereich | In `EXPECTED_API` | Testmethode |
|---|---|---|
| `api.log` (ein `logging.Logger`) | nur `debug`, `info`, `warning`, `error`, `exception`. Die übrigen Methoden des Loggers (`addHandler`, `setLevel` usw.) gehören nicht zur Schnittstelle und werden nicht verglichen | `test_log` |
| `api.errors` | die Namen der Exception-Klassen | `test_errors` |
| `api.instance_id` | Attribut ohne Parameter | `test_instance_id` |
| `api.context` | Attribut ohne Parameter | `test_context` |
| `api.json.serial` | Funktion wie die übrigen in `api.json` | `test_json_serial` |

### 9.5 Endpunkte

Über den Flask-Testclient, mit Datenbank:

- Pfad-, Query- und Body-Werte kommen in `input` an. Ein Pfadparameter lässt sich nicht über Query oder Body überschreiben.
- `output` kommt als JSON mit 200 zurück.
- `BadRequest`, `NotAllowed`, `NotFound` und eine andere Exception ergeben 400, 403, 404 und 500, bei 500 ohne Details. Dasselbe über `POST /v1.0/action/<action>`.
- Eine Aktion ohne registriertes Plugin ergibt 404, über `api.endpoint.register` und über `POST /v1.0/action/<action>`.
- Ruft die Aktion hinter dem Endpunkt mit `api.action.call` eine nicht registrierte Aktion auf, ergibt das 500 ohne Details, nicht 404. Löst die aufgerufene Aktion `api.errors.NotFound` aus, ergibt das 404.
- Ein Plugin, das `context.get_connection()` am Proxy aufruft, ergibt 500 ohne Details, nicht 403.
- `POST /v1.0/action/<action>` ohne JSON-Body ergibt weiterhin 400, nicht 500.
- `POST /v1.0/action/<action>` führt `before` und danach `after` aus, `output` enthält die Werte beider.
- Eine Aktion mit einem synchronen Plugin ohne `raise_exception: True` erzeugt beim Registrieren eine Warnung im Log. Ein asynchrones Plugin ohne `raise_exception` und eine Aktion ohne eingetragenes Plugin erzeugen keine.
- Ein JSON-Body, der kein Objekt ist (Array, Zahl), und ungültiges JSON ergeben 400, ohne dass die Aktion läuft. Ein leerer Body ergibt ein leeres `input` bzw. nur Pfad- und Query-Werte.
- Ein Upload (`multipart/form-data`) mit Datei und Formularfeld: Das Formularfeld steht in `input`, die Datei nicht. Sie ist über `api.request.files()` erreichbar. Ein Formular (`application/x-www-form-urlencoded`) liefert seine Felder in `input`. Ein Body mit `text/plain` ergibt 400.
- Pfadparameter gewinnen auch gegen ein gleichnamiges Formularfeld.
- Eine URL mit Punkt (`/test/v1.0/...`) lässt sich registrieren und aufrufen. Der Endpoint-Name enthält keinen Punkt.
- `api.request.files()` liefert hochgeladene Dateien, auch in einer Aktion, die per `api.action.call` aus der Endpunkt-Aktion aufgerufen wird. `files(name)` liefert nur die Dateien dieses Felds. In einem asynchronen Plugin und außerhalb eines Endpunkts liefert es eine leere Liste. Nach dem Request ist `$request_files` am `Context` wieder leer, auch wenn die Aktion eine Exception auslöst. Dateiinhalte stehen nicht in `api_process_log`.
- Dieselbe URL mit zwei Methoden, die auf verschiedene Aktionen zeigen.
- Zwei URLs mit verschiedenen Aktionen: Jede ruft ihre eigene Aktion auf (`ActionEndpoint` bekommt den Aktionsnamen über `resource_class_kwargs`, eigener Endpoint-Name je Registrierung).

### 9.6 Architekturtest

In `test/test_architecture.py`, Schnipsel wie in [architecture-test.md](architecture-test.md), 7.4:

- Datei mit `def execute(context, plugin_context, params, api)` und `from core.x import y` → R5. Dieselbe Datei mit drei Parametern → kein Treffer. Datei ohne `execute()` mit `from core.x import y` → kein Treffer.
- `import p` bzw. `from plugins.p import x`, wenn `p` ein `execute()` hat → R6. Hat `p` kein `execute()` → kein Treffer. Unbekannter Name → kein Treffer.

### 9.7 Bestehende Tests

Alle bestehenden Tests laufen unverändert weiter. Das ist zugleich der Nachweis für Ziel 3.

## 10. Einführung in Stufen

1. **Core:** `ContextProxy`, Erkennung der Form, `register_api()` und `create_api()` in `core/plugin.py`, `services/plugin_api.py`, `Plugin.register_api(PluginApi)` in den Einstiegspunkten, `Plugin.execute_action` (5.5) mit `before`/`after` und 404 in `/v1.0/action/<action>` (8.6), Statustext mit eigener Verbindung (5.2, `api.process`), Tests aus 9.2 bis 9.5 einschließlich Schnittstellen- und Vollständigkeitstest. Es muss kein Plugin geändert werden. **Verhalten ändert sich trotzdem:** `POST /v1.0/action/<action>` antwortet ohne registriertes Plugin mit 404 statt 200, bei 500 nur noch mit einer allgemeinen Meldung statt mit dem Text der Exception (8.6), und vorhandene `after`-Einträge für Aktionen laufen ab jetzt bei jedem Aufruf (5.5). Vorher prüfen: Clients dieses Endpunkts (`mcpservice.py` mit den Einträgen in `api_mcp_tool`, Skripte, Geräte), die sich auf 200 verlassen oder den Fehlertext einer 500-Antwort auswerten, und die `after`-Einträge in `api_event_handler` jeder Instanz.
2. **Eigene Plugins:** die Plugins dieses Repositorys auf die neue Form umstellen, einschließlich `api_exec_inline_code` (8.1). Vorher den Inline-Code in `api_event_handler` jeder Instanz prüfen und auf `api` umstellen.
3. **Neue Regeln R5 und R6 im Architekturtest** (siehe 8.5): Ein Plugin der neuen Form importiert nichts aus `core` oder `services` (R5). Kein Modul importiert ein Plugin mit `execute()` (R6). Für Lösungen warnt `tools/solution.py` wie bei R3 und R4.
4. **Lösungen:** IoTSensorNet, tuxlog, restapi.bank umstellen, zuerst die direkten `execute()`-Aufrufe (8.2), dann die Hilfsmodule (8.3). Die `Resource`-Endpunkte werden zu Aktionen mit `api.endpoint.register` (8.6).
5. **R1 verschärfen:** Wenn alle Plugins und Hilfsmodule umgestellt sind, dürfen Plugins nur noch `shared` und `plugins` importieren (das Folgethema in [architecture-test.md](architecture-test.md), Abschnitt 9). Erst ab dann ist die Form mit drei Argumenten veraltet. Entfernt wird sie nicht ohne eigene Entscheidung. Umgesetzt am 05.12.2026 (10.1).

### 10.1 Stand der Umsetzung

**Stufe 1 ist umgesetzt** (02.12.2026):

| Teil | Ort |
|---|---|
| `ContextProxy` | `core/context.py` |
| Erkennung der Form (`is_new_form`, `call_plugin`), `Plugin.register_api()`, `Plugin.create_api()`, `Plugin.execute_action()`, `Plugin.get_plugins()`, Statustext mit eigener Verbindung | `core/plugin.py` |
| `RestApiBadRequest`, `RestApiNotFound`, `ActionNotRegistered`, `PluginApiMisuse` | `core/exceptions.py` |
| `PluginApi` mit allen Bereichen aus 5.2 | `services/plugin_api.py` |
| `ActionEndpoint`, Aufbau von `input` (`read_input`), Abbildung der Fehler (`run_action`) | `services/action_endpoint.py` |
| `/v1.0/action/<action>` über `run_action` | `api/action/__init__.py` |
| `Plugin.register_api(PluginApi)` | `restapi.py`, `timerservice.py`, `msgservice.py`, `tools/metadata.py`, Tests mit Plugins der neuen Form |
| Tests aus 9.2 bis 9.5 | `test/test_plugin_api_unit.py` (ohne Datenbank, mit `EXPECTED_API`), `test/test_plugin_api.py` (mit Datenbank und Flask-Testclient) |

Festlegungen bei der Umsetzung:

- **Erkennung der Form:** „mit vier positionalen Argumenten aufrufbar“ (4.2) prüft `inspect.signature(fn).bind(None, None, None, None)`. Das deckt alle Fälle aus 4.2 ab, auch `*args`.
- **`api.errors`** enthält `NotAllowed`, `BadRequest`, `NotFound`, `ActionNotRegistered`, `WrongFetchMode`, `FileNotFoundInDatabase` und `TableMetaDataNotFound`, seit 14.12.2026 auch `AiError`, `AiTimeout` und `AiUnavailable` (`api.ai`).
- **`/v1.0/action/<action>`** verlangt ein JSON-Objekt als Body. Ein JSON-Array oder ein Body ohne JSON ergibt 400. `NameError` aus einem Plugin ergab dort bisher 400 mit dem Text der Exception, jetzt wie jede andere Exception 500 mit einer allgemeinen Meldung (8.6).
- **`raise_exception: True`:** Gibt der Wrapper eine Exception weiter, schreibt er wie bisher keinen Endstatus in `api_process_log` (der Eintrag bleibt bei `status_id=0`). Das gilt für beide Formen und ist unverändert.

**Stufe 2 ist umgesetzt** (02.12.2026). Alle Plugins dieses Repositorys haben die neue Form, mit zwei Ausnahmen:

- `api_xml_generic_import` blieb zunächst in der alten Form, weil `XmlReader` nicht in der Fassade war (offene Frage 12.1). Der Aufruf `XmlReader(context, format, xml)` passte außerdem nicht zur Signatur von `XmlReader`. Seit 05.12.2026 hat es die neue Form: Es liest den Upload mit `api.file.read_upload(..., binary=True)` und startet `api.xml.read(xml, format, ...)`, siehe [xml-import.md](xml-import.md). Dabei behoben im `XmlReader`: Die Wurzel hat den Pfad `.<Tag>` statt eines leeren Publishers, das schließende Tag eines Elements mit Kindern sieht in `globals['path']` wieder seinen eigenen Pfad, ein Alias gilt auch für das Element selbst, und gleichnamige Elemente ineinander verlieren den Eintrag des äußeren in `stack` nicht mehr. Neu in den Parametern: `tag`, `text`, `attrib`.
- `api_action_set_record_meta` ruft die Geräte-Aktionen nicht mehr direkt auf, sondern über `api.action.call` (8.2), gesteuert über die Tabelle `VENDOR_ACTIONS` im Modul. Die Aktionen `iot_action_gw`, `iot_action_shelly_mqtt` und `iot_action_dk9mbs_mqtt` müssen deshalb in `api_event_handler` als Aktion eingetragen sein (`publisher=<modulname>`, `event=execute`, `type=before`). Fehlt der Eintrag, endet der Aufruf mit `ActionNotRegistered`. Das betrifft die Lösung IoTSensorNet. Am 01.01.2027 wurde das Plugin entfernt: Es war eine nicht angepasste Kopie von `iot_action_device_switch` und nirgends eingetragen.

Weitere Punkte der Umstellung:

- `api_send_ntfy` hat einen Timeout von 10 Sekunden für den Request bekommen (Checkliste in [plugins.md](plugins.md)).
- `api_mqtt_endpoint` serialisiert die Nutzlast mit `api.json.dumps` (also auch Datum und `Decimal`).
- Alle Tests mit `AppInfo.init` registrieren die Fassade, weil Tabellen-Plugins der neuen Form (z. B. `api_exec_inline_code`, `api_send_ntfy`) auch in Tests laufen, die sie nicht direkt aufrufen.

**MCP-Server** (`mcpservice.py`, ruft Aktionen über `/v1.0/action/<action>` auf):

- Fehler, die das Modell sehen soll, lösen Aktionen hinter einem MCP-Tool mit `api.errors.BadRequest`, `NotAllowed` oder `NotFound` aus. Eine andere Exception kommt dort nur noch als allgemeine Meldung an. `api_mcp_schema` meldet eine unbekannte oder nicht lesbare Tabelle deshalb mit `NotFound` (404).
- `mcpservice.py` gibt bei Fehlern nur noch den Text aus `message` an das Modell weiter (`_error_text`), Tests in `test/test_mcp_action.py`.
- Antworten mit 404 enthalten keine Liste ähnlicher URLs mehr (`ERROR_404_HELP=False` in `AppInfo.init`).
- Das `output` einer Aktion wird mit `json_serial` serialisiert: Datum und Zeit als ISO 8601 (bisher das HTTP-Datumsformat von Flask), `Decimal` als Text (bisher ein Fehler).
- `install/db/basedata.sql` trug die Handler von `api_mcp_schema` und `api_mcp_demo` bei jedem Lauf von `install.sh` erneut ein, weil `api_event_handler` keinen eindeutigen Schlüssel hat. Die Aktionen liefen dadurch mehrfach pro Aufruf. Die Einträge werden jetzt nur angelegt, wenn sie fehlen, und vorhandene Duplikate (samt ihren Einträgen in `api_process_log`) werden beim nächsten Lauf entfernt.

**Stufe 3 ist umgesetzt** (02.12.2026): R5 und R6 in `tools/architecture.py` (`plugin_form()`, `plugin_modules()`, Parameter `plugin_modules` von `check_source`/`check_file`), Tests in `test/test_architecture.py` (9.6), Warnungen in `tools/solution.py`. Das Repository ist ohne Treffer. In den Lösungen trifft R6 die direkten Aufrufe aus 8.5 (`iot_action_device_switch`, `iot_app_start`, `iot_endpoint_device`). `api_action_set_record_meta` ist kein Treffer mehr, es wurde in Stufe 2 umgestellt.

**Produktionstest ohne Befund, Stufen 1 bis 3 in `master` gemergt** (03.12.2026).

**Stufe 4, IoTSensorNet ist umgestellt** (03.12.2026, Branch `features/plugin-api` im Repository der Lösung). Alle Plugins haben die neue Form und importieren nichts aus `core` oder `services`:

- `iot_action_device_switch` ruft die Aktionen der Hersteller mit `api.action.call` auf (8.2), `iot_app_start` und `iot_endpoint_device` importieren kein Plugin mehr. R6 hat in IoTSensorNet keine Treffer mehr.
- Die `Resource`-Klasse `iot_endpoint_device` entfällt. `iot_app_start` registriert `/iot/v1.0/device/<device>/<value>[/<port>]/<command>` mit `api.endpoint.register` für die Aktion `iot_action_device_switch` (8.6). Die Antwort ist jetzt `output` als JSON statt `"OK"`. Fehler: fehlende Eingaben 400, unbekanntes Gerät 404.
- `iot_common` ist ein Hilfsmodul mit `api` als Parameter (8.3). `iot_action_dk9mbs_mqtt` ist im `install.sql` der Lösung als Aktion eingetragen.
- **Ausnahme `iot_jinja`:** Die Jinja-Funktionen `iot_get_sensor_value` und `iot_get_numeric_sensor_value` liegen in einem eigenen Hilfsmodul, das noch aus `core` importiert. Templates rufen sie mit der Variable `context` auf. Im Portal ist das der echte `Context`, für den `iot_jinja` mit `Plugin.create_api()` eine Fassade erzeugt. `iot_action_display` rendert mit `context=api`. Siehe offene Frage 12.4. Seit 05.12.2026 erledigt: `iot_jinja` ist entfernt, `iot_app_start` registriert `iot_common.get_sensor_value` und `iot_common.get_numeric_sensor_value` direkt, Templates übergeben die Variable `api` (12.4). `iot_action_display` rendert nur noch mit `rs` und `api`.

**Stufe 4, tuxlog ist umgestellt** (03.12.2026, Branch `features/plugin-api` im Repository der Lösung). Alle Plugins haben die neue Form und importieren nichts aus `core` oder `services`:

- `dxcallinfo` und `tuxlog_lib_cty` sind Hilfsmodule mit `api` als Parameter (8.3). Werte in FetchXML werden mit `api.db.escape` maskiert.
- Die Aktionen `tuxlog_get_dxcc_info` und `generate_data_combo_source` melden fehlende Eingaben mit 400, `generate_data_combo_source` eine unbekannte Tabelle mit 404. `generate_data_combo_source` liest mit den Rechten des Aufrufers.
- Die Importe (`textfileimport_cty`, `textfileimport_adif`) melden ihren Fortschritt mit `api.process.set_status_info`.
- Die `Resource`-Klassen `tuxlog_endpoint_adif`, `tuxlog_endpoint_cty` und `tuxlog_adif` und das leere Plugin `tuxlog_app_start` entfallen. Sie waren nicht mehr registriert. Das Formular `tuxlog-fileimport` sendet an `/api/v1.0/import/cty` und `/api/v1.0/import/adif`.
- Dabei behoben: FetchXML und FetchSQL lasen die Metadaten einer Tabelle über ihren SQL-Namen als Alias. Bei Tabellen mit abweichendem Alias (z. B. `log_data_exchange_fields`) brach jede Abfrage ab. Jetzt liest der Parser sie über die Id aus `api_table` (`test/test_table_alias.py`).

**Stufe 4, restapi.bank ist umgestellt** (03.12.2026, Branch `features/plugin-api` im Repository der Lösung). Alle Plugins haben die neue Form und importieren nichts aus `core` oder `services`:

- `bank_lib_account_tools`, `bank_lib_categoryrule` und `bank_lib_csvmt940` sind Hilfsmodule mit `api` als Parameter. Werte in FetchXML werden mit `api.db.escape` maskiert, die Abfrage des Kontos per FetchSQL mit eingesetzter Kontonummer ist durch `api.db.by_alias` ersetzt.
- `bank_plugin_import_csvmt940` liest die hochgeladene Datei mit `api.file.read_upload` (neu in der Fassade, 5.2, Entscheidung zu 12.1 für `get_file_content`). Ein Konto, das in `bank_account` fehlt, bricht den Import mit `NotFound` und klarer Meldung ab statt mit `IndexError`.
- Der Timer-Handler heißt `bank_plugin_set_category` statt `plugins.bank_plugin_set_category`.
- Dabei behoben: Eine gruppierte Abfrage ohne Treffer brach in `DatabaseServices.exec` ab, weil die Zählabfrage keine Zeile liefert (`test_database_grouping.py`). Beim Import betraf das jedes Konto ohne Buchungen.

**Stufe 4 ist damit für alle drei Lösungen umgesetzt**, getestet in der Dev-Instanz, noch nicht in Produktion. **Stufe 5** folgt nach dem Produktionstest.

**Vorbereitung Stufe 5** (05.12.2026): `tools/solution.py` prüft beim Import schon R1 in der strengen Form (nur `shared` und `plugins`, Parameter `strict_plugins` in `tools/architecture.py`, CLI `--strict-plugins`), als Warnung. Der einzige Treffer in den Lösungen, `iot_jinja` in IoTSensorNet (12.4), ist am selben Tag entfernt worden. Die drei Lösungen sind damit ohne Treffer. Im Repository selbst traf die strenge Form nur `api_xml_generic_import` (12.1). Seit dessen Umstellung am selben Tag gibt es auch hier keinen Treffer mehr, Stufe 5 hat damit keine Voraussetzung mehr offen.

**Stufe 5 ist umgesetzt** (05.12.2026): In `tools/architecture.py` darf die Schicht `plugins` nur noch `shared` und `plugins` importieren (`ALLOWED_IMPORTS`, R1). Das gilt für Plugins beider Formen und für Hilfsmodule, im Architekturtest dieses Repositorys als Fehler und in `tools/solution.py` als Warnung. Die Option `strict_plugins` bzw. `--strict-plugins` aus der Vorbereitung entfällt, weil die strenge Form jetzt die Regel ist. Für ein Plugin der neuen Form meldet R5 einen Import aus `core` oder `services`, R1 meldet ihn dann nicht noch einmal. Kein Plugin musste dafür geändert werden: Das Repository und die drei Lösungen waren schon ohne Treffer.

Die Form mit drei Argumenten ist damit **veraltet**. Sie läuft weiter, ein solches Plugin bekommt aber nur noch den echten `Context` und darf nichts aus `core` oder `services` importieren. Neue Plugins haben die Form mit vier Argumenten. Ob die alte Form entfernt wird, ist eine eigene Entscheidung (10, Stufe 5).

## 11. Dokumentation

- [plugins.md](plugins.md) (Stufe 5: alte Form als veraltet beschrieben, ohne Importe aus `core`/`services`): Aufbau mit vier Argumenten als Standard, die Regel „kein eigener Commit“ ersetzt durch einen Abschnitt zu `api.db.commit()` mit Tabelle und Regeln aus 5.6, Abschnitt „Eigene Endpunkte“ neu nach 8.6, Abschnitt „Daten lesen und schreiben“ mit `api.db`, „Andere Plugins aufrufen“ mit `api.action.call`, Aktionen mit `before` und `after` (5.5, auch in der Tabelle der Auslöser), Inline-Code mit Context-Proxy und `api`, Checkliste. Die alte Form bleibt beschrieben, als weiterhin gültig.
- [architecture-test.md](architecture-test.md): Begriff Hilfsmodul, R5 und R6 (Stufe 3, siehe 8.5), die Verschärfung von R1 (Stufe 5, 05.12.2026).
- [solutions.md](solutions.md): Hinweis auf die neue Form für Plugins in Lösungen.
- `CLAUDE.md`: Abschnitt „Plugin/event system“.
- `docs/index.md`: diese Spezifikation unter „Änderungen“.

## 12. Offene Fragen

1. **`XmlReader`:** in die Fassade aufnehmen oder die Aufrufer anders lösen (5.3)? `get_file_content` ist entschieden: `api.file.read_upload` (5.2). Entschieden am 05.12.2026: in die Fassade als `api.xml.read` (5.2), der generische XML-Import bleibt erhalten und hat die neue Form ([xml-import.md](xml-import.md)).
2. **Endpunkte mit anderen Antwortarten:** Wie werden Antworten, die kein JSON sind (Datei-Download, Text, HTML), und eigene Header pro Antwort unterstützt, wenn der erste Fall kommt? Zum Beispiel über einen Bereich `api.response` oder einen reservierten Schlüssel in `output`. Bis dahin nur JSON (8.6).
3. **`set_session_value` im Proxy:** Heute nutzt kein Plugin diese Methode. Sie fehlt deshalb im Proxy (6.3). Bei Bedarf wird sie aufgenommen.
4. **Jinja-Funktionen von Lösungen:** Templates übergeben Funktionen wie `iot_get_sensor_value(context, ...)` den echten `Context` (Portal, `ui/core/portal.py`). Eine Funktion, die damit Daten liest, braucht heute `core` (siehe `iot_jinja` in IoTSensorNet, 10.1). Entschieden am 05.12.2026: Jedes Template bekommt die Variable `api` (5.2, `api.template`), Templates übergeben sie den Funktionen der Lösung statt `context`. Eine automatische Umwandlung von `context` in `api` beim Aufruf der Funktion wurde verworfen, weil sie im Template nicht sichtbar ist. Umgesetzt in der restapi und in IoTSensorNet (`iot_jinja` entfernt). Templates einer Instanz, die noch `iot_get_…(context, …)` aufrufen, brechen jetzt mit `AttributeError` ab und müssen auf `api` umgestellt werden.
