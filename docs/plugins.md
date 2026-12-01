# Plugins schreiben

Leitfaden für Plugins in der restapi und in den Zusatzmodulen (IoTSensorNet, tuxlog, restapi.bank, ...). Er beschreibt, wie Plugins aufgerufen werden und worauf du beim Schreiben achten solltest.

## Aufbau

Ein Plugin ist ein Python-Modul mit einer Funktion `execute()` und optional einer Funktion `config()`:

```python
from core import log

logger=log.create_logger(__name__)

def config():
    return {"raise_exception": False}

def execute(context, plugin_context, params):
    ...
```

| Parameter | Inhalt |
|---|---|
| `context` | `Context` mit DB-Verbindung, Benutzer, Session und Request-Argumenten |
| `plugin_context` | Infos zum Aufruf: `publisher`, `trigger`, `type`, `process_id`, `config` (JSON aus `api_event_handler.config`), `cancel` (siehe [Änderungen verwerfen](#änderungen-verwerfen)) und `response` |
| `params` | Die Daten des Ereignisses (siehe unten) |

Registriert wird ein Plugin über eine Zeile in `api_event_handler`:

| Spalte | Bedeutung |
|---|---|
| `plugin_module_name` | Modulname, z. B. `iot_app_start`. Das Modul muss im `PYTHONPATH` liegen (`plugins/` oder `plugin.root` aus `config.py`) |
| `publisher`, `event` | Wann das Plugin läuft (siehe nächster Abschnitt) |
| `type` | `before` oder `after` |
| `run_async` | `0` synchron im Request, `-1` in einem eigenen Thread |
| `run_queue` | `-1`: asynchron über die Warteschlange des Timer-Dienstes statt in einem Thread |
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
| Aktion | `<action>` / `execute` (`type=before`) | `{"input": <JSON-Body>, "output": {}}`. `output` ist die HTTP-Antwort von `POST /api/v1.0/action/<action>` |
| Timer | `$timer_every_minute`, `$timer_every_ten_minutes`, `$timer_every_hour`, `$timer_every_day` / `execute` | `{"input": {}, "output": {}}` |
| MQTT-Nachricht | Topic-Publisher / `mqtt_message` | `{"data": <Payload>, "topic": "<topic>"}` |
| Start der App | `$app_start` / `execute` | leer |

- **Bei Tabellenänderungen mit `before`:** Das Plugin kann Werte in `params['data']` ändern, bevor sie gespeichert werden, oder die Änderung still verwerfen (siehe [Änderungen verwerfen](#änderungen-verwerfen)).
- **Bei Tabellenänderungen mit `after`:** Das Plugin läuft nur, wenn die Anweisung ohne Fehler ausgeführt wurde. `params` ist dasselbe Objekt wie im `before`-Lauf (siehe [Von `before` an `after` weitergeben](#von-before-an-after-weitergeben)).
- **Bei `select` mit `after`:** Das Plugin kann die gelesenen Datensätze ändern oder ergänzen.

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
- **Nur Primärschlüssel**, keine alten Werte. Was das Plugin braucht, liest es selbst (siehe [Daten lesen und schreiben](#daten-lesen-und-schreiben)).
- **Stand vor der Anweisung:** Im `after`-Lauf ist es dieselbe Liste. Nach einem `delete` gibt es die Datensätze nicht mehr.
- **Datensatzrechte:** Die Liste berücksichtigt dieselben Datensatzrechte wie die Anweisung.
- **Nicht `params['data'][<id_field_name>]` verwenden:** Im `after`-Lauf steht dort bei `update` und `delete` meist `0`, gemeint ist die ID eines `insert`.
- **Gleichzeitige Änderungen:** Zwischen dem Ermitteln der Liste und der Anweisung kann ein anderer Request Datensätze ändern. Für Plausibilitätsprüfungen reicht das. Was immer gelten muss, sichert ein Constraint in der Datenbank ab.

### Änderungen verwerfen

Ein `before`-Plugin kann ein `insert`, `update` oder `delete` verhindern, ohne dass der Aufrufer einen Fehler bekommt. Dazu setzt es `plugin_context['cancel']=True`:

```python
def execute(context, plugin_context, params):
    if not _must_store(context, params):
        plugin_context['cancel']=True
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

**Kein SQL direkt im Plugin.** Die Schichten sind `core/` → `services/` → `shared/` → Plugins (siehe [architecture-test.md](architecture-test.md)). Fachlogik gehört in Plugins, nicht nach `services/`. Für Daten nimmst du `DatabaseServices.exec()` mit `FetchXmlParser`, `FetchSqlParser` oder dem ORM. Für Systemfunktionen (Rechte, Metadaten) nimmst du die passenden Funktionen aus `core/`. Fehlt dort eine Funktion, gehört sie zuerst nach `core/`.

Details zu FetchXML stehen in [fetchxml.md](fetchxml.md).

### Werte in FetchXML immer escapen

Jeder Wert, der nicht fest im Code steht, kommt durch `escape_xml_value()` in die FetchXML. Das gilt für Werte aus `params`, aus HTTP-Requests, von Geräten, aus MQTT, aus der Datenbank und aus Variablen:

```python
import datetime
from core.fetchxmlparser import FetchXmlParser, escape_xml_value
from services.database import DatabaseServices

def execute(context, plugin_context, params):
    node_name=params['input'].get('node_name')
    now=datetime.datetime.now()

    xml=f"""
    <restapi type="update">
        <table name="iot_node"/>
        <fields>
            <field name="last_heard_on" value="{escape_xml_value(now)}"/>
        </fields>
        <filter>
            <condition field="name" value="{escape_xml_value(node_name)}"/>
        </filter>
    </restapi>
    """
    DatabaseServices.exec(FetchXmlParser(xml, context), context)
```

Warum das nötig ist: Ein unescapter Wert mit `"` oder `>` verändert die Struktur des XML. Daraus kann eine gültige, aber ganz andere Abfrage werden, zum Beispiel mit einem anderen Filter oder mit zusätzlichen Feldern. Der Parser kann das nicht erkennen, weil nur erlaubte Bausteine vorkommen.

Alternativ baust du die FetchXML mit `xml.etree.ElementTree` auf. Dann übernimmt `ElementTree` das Escaping.

**Feld- und Tabellennamen** dürfen nicht aus Eingaben stammen. Muss das doch sein, prüfe den Namen gegen eine feste Liste erlaubter Namen.

### Rechte

- **`run_as_system=True` umgeht die Tabellenrechte.** Verwende es nur, wenn das Plugin wirklich Daten lesen oder schreiben muss, die der aufrufende Benutzer nicht sehen darf. Prüfe die Eingaben dann besonders sorgfältig.
- **Aktionen:** `POST /api/v1.0/action/<action>` führt das Plugin für jeden Aufrufer aus. Anfragen ohne Anmeldung laufen als Benutzer `guest`. Ob der Aufrufer die Aktion ausführen darf, muss das Plugin selbst entscheiden. Möglich sind die Tabellenrechte (`DatabaseServices.exec` ohne `run_as_system`) oder `core/permission.py`, zum Beispiel `Permission().is_admin(context, context.get_username())`.
- **Asynchrone Plugins** (`run_async=-1`) laufen mit einem eigenen Context als Benutzer `system`, nicht als aufrufender Benutzer.

## Andere Plugins aufrufen

Braucht ein Plugin die Fachlogik eines anderen, ruft es dieses als **Aktion** auf, nicht per Import:

```python
from core.plugin import Plugin

alert={"input": {"subject": "...", "msg_text": "...", "tag": "...", "status_id": 1}, "output": {}}
Plugin(context, "api_create_alert", "execute").execute('before', alert)
id=alert['output'].get('id')
```

Das aufgerufene Plugin ist eine normale Aktion (`api_event_handler`: `publisher=<action>`, `event=execute`, `type=before`). Es gilt derselbe Vertrag wie bei `POST /api/v1.0/action/<action>` und bei den MCP-Tools: `input` rein, `output` raus. Welches Modul die Aktion ausführt, steht in `api_event_handler` und lässt sich ohne Codeänderung austauschen. Jeder Aufruf steht in `api_process_log`.

- **Rückgabewerte nur synchron:** Nur ein Handler mit `run_async=0` füllt `output`, bevor `execute()` zurückkehrt.
- **Fehlender Handler:** Ist die Aktion nicht registriert oder ausgeschaltet, passiert nichts und `output` bleibt leer. Prüfe das Ergebnis, z. B. `if 'id' not in alert['output']`.
- **Fehler:** Beim Aufrufer kommt eine Exception nur an, wenn die Aktion `raise_exception: True` hat.
- **Gleiche Verbindung:** Ein synchroner Handler arbeitet mit dem übergebenen `context`, also in derselben Transaktion wie der Aufrufer.
- **Bibliotheken dürfen importiert werden:** Reine Hilfsmodule ohne `execute()`, z. B. `bank_lib_*` oder `iot_lib_*`, importierst du direkt. Sie sind keine registrierten Plugins.

## Eingaben prüfen

Alles in `params` kommt potenziell von außen: HTTP-Body, Query-Parameter, Geräte, MQTT.

- **Pflichtfelder:** Fehlende Pflichtfelder sofort mit einer klaren Fehlermeldung abweisen.
- **Typen und Wertebereiche:** Prüfen, zum Beispiel mit `int()`, `float()` oder einem regulären Ausdruck. Für Aktionen, die als MCP-Tool freigegeben sind, gibt `input_schema` in `api_mcp_tool` das Format vor. Prüfe trotzdem im Plugin.
- **Längen begrenzen:** besonders bei Texten, die gespeichert oder weitergeschickt werden.
- **Kein `eval()` oder `exec()`** und kein `subprocess` mit Werten aus `params`.
- **Pfade:** Dateipfade aus Eingaben gegen ein festes Basisverzeichnis prüfen (kein `..`).
- **URLs:** Für ausgehende Requests keine frei wählbaren URLs aus Eingaben verwenden. Nimm feste Hosts aus der Konfiguration.

## Zugangsdaten und Konfiguration

- **Keine Passwörter, Tokens oder API-Keys im Code.** Lege sie in `api_setting` ab (`Setting.get_value(context, "<name>", default)`) oder in `api_event_handler.config`.
- **Keine Geheimnisse in `params` und im Log.** Der Inhalt von `params` wird beim Start jedes Plugin-Laufs als `request_msg` in `api_process_log` gespeichert. Auch `logger.info(...)` schreibt ins Journal.
- **HTTPS:** Bei ausgehenden HTTPS-Requests das Zertifikat prüfen (`verify=True`, Vorgabe bei `requests`).

## Fehlerbehandlung und Transaktionen

- **Fehler werden protokolliert:** Eine Exception im Plugin wird geloggt und in `api_process_log` mit `status_id=20` und `error_text` gespeichert.
- **Fehler weitergeben:** Mit `config()` → `{"raise_exception": True}` wird die Exception zusätzlich weitergereicht. Bei synchronen Plugins bricht der Request dann ab. So verhindert zum Beispiel ein `before`-Plugin ein ungültiges `insert`.
- **Verwerfen statt Fehler:** Soll ein `insert`, `update` oder `delete` nur nicht ausgeführt werden, ohne dass der Aufrufer einen Fehler bekommt, setze `plugin_context['cancel']=True` (siehe [Änderungen verwerfen](#änderungen-verwerfen)).
- **Status melden:** Setze `plugin_context['response']['status_code']`, `payload` und `error_text`, wenn das Plugin einen eigenen Status melden soll. Ein `status_code` außer `0` und `200` gilt als Fehler.
- **Kein automatischer Rollback:** Gehe nicht davon aus, dass Änderungen bei einem Fehler zurückgerollt werden. Das Protokoll eines Plugin-Laufs wird sofort committet, und dabei auch alles, was bis dahin auf derselben Verbindung geschrieben wurde. Prüfe deshalb zuerst und schreibe erst danach. Halte Änderungen, die zusammengehören, möglichst in einer Anweisung zusammen.
- **Kein eigener Commit:** Rufe `context.commit()` nicht selbst auf. Das übernehmen der Request (`teardown_request`) bzw. der asynchrone Wrapper.

## Laufzeit

- **Zeitlimit:** uWSGI bricht Requests nach `harakiri` Sekunden ab (Vorgabe 60). Synchrone Plugins müssen deutlich schneller fertig sein.
- **Lange Arbeiten** gehören in ein asynchrones Plugin (`run_async=-1`) oder in die Warteschlange (`run_queue=-1`).
- **Timeouts:** Jeder ausgehende Request braucht einen Timeout, z. B. `requests.get(url, timeout=10)`. Das gilt auch für MQTT und andere Netzwerkzugriffe.
- **Timer-Plugins** laufen regelmäßig. Sie sollten nur die Daten anfassen, die seit dem letzten Lauf neu sind, zum Beispiel über einen Filter mit `lastXminutes`.

## Threads, Prozesse und Modul-Code

Die restapi läuft unter uWSGI mit mehreren Prozessen und Threads (`lazy-apps`). Daraus folgt:

- **Beim Import nichts ausführen:** Code auf Modulebene läuft beim Import einmal pro Worker-Prozess und bei jedem Neustart eines Workers erneut. Dort nur Konstanten, Funktionen, Klassen und Logger anlegen. Keine DB-, MQTT- oder HTTP-Verbindungen öffnen, keine Threads starten.
- **Kein gemeinsamer Zustand:** Kein veränderlicher Zustand auf Modulebene (globale Dicts, Listen, Caches, Verbindungen). Mehrere Threads führen das Plugin gleichzeitig aus. Zustand gehört in die Datenbank oder in den `context`.
- **Kein `flask.g` oder `request`:** Verwende die DB-Verbindung immer über den übergebenen `context`, nie über `flask.g` oder `flask.request`. Asynchrone Plugins und Timer laufen außerhalb eines HTTP-Requests.
- **`$app_start`-Plugins** laufen in jedem Worker. Sie sollen nur registrieren (Endpunkte, Jinja-Funktionen) und müssen mehrfaches Ausführen vertragen. Sie müssen synchron laufen (`run_async=0`), damit die Endpunkte vor dem ersten Request bereitstehen.

## Inline-Code

Kleine Logik kann direkt in `api_event_handler.inline_code` stehen, ohne eigenes Modul. Dafür trägst du als `plugin_module_name` das Plugin `api_exec_inline_code` ein. Es führt den Code aus `inline_code` aus. Alle anderen Spalten (`publisher`, `event`, `type`, `run_async`, ...) gelten wie bei jedem Plugin. Im UI hat das Feld einen Python-Editor.

Im Code verfügbar sind `params`, `context`, `plugin_context`, `print` und `dir`.

Beispiel für `publisher=<tabelle>`, `event=insert`, `type=before`, das ein Rufzeichen vor dem Speichern in Großbuchstaben umwandelt:

```python
if 'call' in params['data'] and params['data']['call']['value']:
    params['data']['call']['value']=params['data']['call']['value'].strip().upper()
```

- **Funktionen:** Eine im Inline-Code definierte Funktion sieht `context` und `plugin_context` nicht. Übergib sie als Parameter, z. B. `def check(context, data): ...` und `check(context, params['data'])`.
- **Fehler:** `api_exec_inline_code` hat `raise_exception: True`. Ein Fehler im Code bricht den auslösenden Vorgang ab, z. B. das Speichern des Datensatzes.
- **Ausgaben:** `print()` schreibt in das Log des Dienstes (`journalctl -u restapi.<instance>.service`).
- **Gleiche Regeln:** Für Inline-Code gilt alles aus diesem Leitfaden, auch kein direktes SQL und das Escapen von Werten in FetchXML.
- **Wann ein Modul besser ist:** Sobald der Code länger als ein paar Zeilen ist, getestet werden soll oder zu einer Lösung gehört. Ein Modul liegt in Git und lässt sich mit der Lösung ausrollen, Inline-Code nur als Datensatz.
- **Rechte:** Inline-Code läuft wie Plugin-Code im Serverprozess. Schreibrecht auf `api_event_handler` gehört deshalb nur Administratoren.

## Eigene Endpunkte

Ein `$app_start`-Plugin kann eigene Endpunkte registrieren (`AppInfo.get_api("solution").add_resource(...)`). Für diese Endpunkte gilt alles oben Gesagte. Zusätzlich:

- **Anmeldung:** Die Anmeldung erledigt `before_request`, der Benutzer steht in `g.context`. Die Rechte prüft der Endpunkt selbst.
- **Werte aus URL und Query:** Pfad- und Query-Parameter sind Eingaben wie alle anderen. Prüfe und escape sie.
- **Fehlermeldungen:** Mit `abort(400, ...)` für falsche Eingaben und `abort(500, ...)` für Fehler antworten. Keine Tracebacks und keine internen Details an den Client geben.

## Plugins in einer eigenen Lösung

Wie Plugins zusammen mit Tabellen, Metadaten und Templates als eigene Lösung (z. B. IoTSensorNet, tuxlog) importiert werden, steht in [solutions.md](solutions.md).

## Checkliste

- [ ] Kein direktes SQL, Datenzugriff über `DatabaseServices.exec()`
- [ ] Kein `get_connection()`, `.cursor()`, `exec_raw_sql()` und kein `pymysql` im Plugin (prüft `test_architecture.py`, beim Import einer Lösung warnt `solution.py`)
- [ ] Fachlogik im Plugin, nicht in `services/`. Andere Plugins als Aktion aufrufen, nur `*_lib_*`-Hilfsmodule importieren
- [ ] Alle variablen Werte in FetchXML mit `escape_xml_value()` (oder `ElementTree`)
- [ ] Keine Tabellen- oder Feldnamen aus Eingaben, sonst gegen eine feste Liste geprüft
- [ ] Eingaben auf Pflichtfelder, Typ, Wertebereich und Länge geprüft
- [ ] `run_as_system=True` nur, wo es nötig ist
- [ ] Aktion bzw. eigener Endpunkt prüft, ob der Benutzer die Aktion ausführen darf
- [ ] Keine Zugangsdaten im Code, in `params` oder im Log
- [ ] Timeouts bei allen Netzwerkzugriffen
- [ ] Synchron deutlich unter dem `harakiri`-Limit, sonst asynchron
- [ ] Kein Code mit Nebenwirkungen auf Modulebene, kein globaler veränderlicher Zustand
- [ ] `raise_exception` bewusst gesetzt
- [ ] `cancel` nur in synchronen `before`-Plugins, `sorting` nach den Plugins, die `params['data']` ändern
- [ ] Werte für den `after`-Lauf unter einem eigenen Schlüssel in `params`, nicht in `params['data']`
- [ ] Inline-Code nur für kurze Logik, Schreibrecht auf `api_event_handler` nur für Administratoren
- [ ] Bei einer eigenen Lösung: die Checkliste in [solutions.md](solutions.md)
