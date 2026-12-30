# Spezifikation: MQTT-Relay zwischen restapi-Instanzen (Remote-Aktionen)

Stand: 13.12.2026 · Status: **umgesetzt** (erste Stufe, `prod` → `home`, siehe 19) · Repository: restapi (Core) und Plugins

Instanz-IDs: `prod` (Server, öffentlich erreichbar) und `home` (zu Hause, aus dem Internet nicht erreichbar).

## 1. Problem

Zwei restapi-Instanzen sollen Informationen austauschen. Die Instanz zu Hause ist aus dem Internet nicht erreichbar.

- **Kein eingehender Zugriff:** Die öffentliche Instanz kann die Heim-Instanz nicht per HTTP aufrufen.
- **Kein Polling:** Ein regelmäßiges Abfragen durch die Heim-Instanz scheidet wegen der Verzögerung aus.
- **Ein Broker pro Instanz:** `msgservice.py` und `services/mqtt_client.py` verbinden sich nur mit dem Broker aus `mqtt.host`, ohne TLS. Zu Hause ist das der lokale Broker der Geräte (Shellys). Er lässt sich nicht einfach auf einen öffentlichen Broker umstellen.
- **Fester Port:** `msgservice.py` liest `mqtt.port`, verbindet sich aber fest mit `1883`.

## 2. Ziel

1. Die öffentliche Instanz kann Aktionen der Heim-Instanz aufrufen und bekommt die Antwort **synchron** zurück (Request/Response über MQTT).
2. Beide Instanzen verbinden sich nur **ausgehend** mit einem gemeinsamen **Relay-Broker** auf dem öffentlichen Server, per TLS.
3. Die restapi kann mit **mehreren Brokern** arbeiten. Die Broker stehen in einer Tabelle `api_mqtt_broker`.
4. Remote-Aktionen sind **einzeln freigegeben**: Ziel, Zielaktion und Rechte stehen in der Konfiguration eines Event-Handlers.
5. Remote-Aktionen lassen sich ohne Code als **MCP-Tool** eintragen.
6. Ist das Ziel offline, erfährt der Aufrufer das **sofort** (Präsenz).

## 3. Abgrenzung

- **Nur Aktionen**, keine Tabellenereignisse oder Events (z. B. Sensorwerte spiegeln). Später möglich, siehe 16.
- **Synchron mit asynchronem Ziel:** Jeder Aufruf wartet auf die Antwort, höchstens 25 Sekunden. Ist die Zielaktion asynchron, kommt sofort `accepted` mit der `process_id` zurück, und das Ergebnis wird später über eine zweite Remote-Aktion abgeholt (9.3, entschieden am 13.12.2026). Fire-and-forget heißt also: Zielaktion asynchron registrieren, nicht ohne Antwort senden.
- **Kein eigenes Protokoll** der Remote-Aufrufe (keine Tabelle `remote_action_call`). Der Aufruf steht auf beiden Seiten in `api_process_log`. Eine Antwort einer synchronen Zielaktion, die nach Ablauf von `wait` kommt, geht verloren. Wer das Ergebnis langer Läufe braucht, macht die Zielaktion asynchron.
- **Kein Schutz gegen doppelte Ausführung** (kein `relay_inbox`, entschieden am 13.12.2026). Eine doppelt zugestellte Anfrage läuft zweimal, das wird hingenommen. Deshalb gilt: Remote-Aktionen nur mit idempotenten Befehlen (siehe 11).
- **Kein eigener Dienst** (`relayservice.py`) und **keine Mosquitto-Bridge**. Der Relay-Broker wird von `msgservice.py` als zweiter Broker bedient.
- **Erste Richtung:** `prod` → `home`. Der Aufbau ist symmetrisch. Die Gegenrichtung braucht nur Einträge in den Tabellen, keinen weiteren Code.

## 4. Überblick

```
prod                                     Relay-Broker (Server)                 home
──────                                   ────────────────────                  ────
POST /v1.0/action/home_device_switch
  └─ Plugin remote_action_send
       1 Rechte prüfen (config.permission)
       2 subscribe status + response/<id> ◄─ retained "online"/"offline"
       3 publish request ────────────────► restapi/relay/home/request ──────► msgservice (Worker "relay")
       4 wait (max. 25 s)                                                        └─ Plugin remote_action_receive
                                                                                      Whitelist, Ablaufzeit
                                                                                      api.action.call(...)
       5 Antwort ◄─────────────────────── restapi/relay/prod/response/<id> ◄─ publish response
```

| Baustein | Ort | Art |
|---|---|---|
| Tabelle `api_mqtt_broker`, Spalte `api_mqtt_message_bus.broker_id` | Core | neu |
| `msgservice.py`: ein `MqttWorker` je Broker, Präsenz | Core | Änderung |
| `services/mqtt_client.py`, Fassade `api.mqtt`: Broker-Profile | Core | Änderung |
| Plugin `remote_action_send` | Plugin (Lösung oder Core-Plugin) | neu |
| Plugin `remote_action_receive` | Plugin | neu |
| Tabelle `remote_action_permission` (Rechteträger) | Core oder Lösung | neu |

## 5. Tabelle `api_mqtt_broker`

```sql
CREATE TABLE IF NOT EXISTS api_mqtt_broker(
    id varchar(20) NOT NULL COMMENT 'Profilname, z. B. default, relay',
    name varchar(50) NOT NULL,
    host varchar(250) NOT NULL,
    port int NOT NULL DEFAULT '1883',
    use_tls smallint NOT NULL DEFAULT '0' COMMENT '-1: TLS mit Prüfung des Zertifikats',
    ca_file varchar(250) NULL COMMENT 'eigene CA, leer: CA-Zertifikate des Systems',
    username varchar(100) NULL,
    password varchar(250) NULL COMMENT 'nur Admin, nicht im Audit-Log, siehe 5.3',
    client_id varchar(100) NULL COMMENT 'für msgservice, leer: zufällig',
    clean_session smallint NOT NULL DEFAULT '-1' COMMENT '0: persistente Session',
    keepalive int NOT NULL DEFAULT '60',
    qos smallint NOT NULL DEFAULT '0' COMMENT 'Vorgabe für Subscriptions und Publish',
    run_as_user_id int NULL COMMENT 'Benutzer für msgservice-Plugins dieses Brokers, leer: system',
    status_topic varchar(250) NULL COMMENT 'Präsenz, z. B. restapi/relay/$instance/status, leer: keine',
    is_enabled smallint NOT NULL DEFAULT '-1',
    solution_id int NOT NULL DEFAULT '1',
    PRIMARY KEY(id),
    FOREIGN KEY(run_as_user_id) REFERENCES api_user(id),
    FOREIGN KEY(solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_mqtt_message_bus ADD COLUMN IF NOT EXISTS broker_id varchar(20) NOT NULL DEFAULT 'default';
ALTER TABLE api_mqtt_message_bus ADD CONSTRAINT FOREIGN KEY IF NOT EXISTS fk_api_mqtt_message_bus_broker
    (broker_id) REFERENCES api_mqtt_broker(id);
```

- **`$instance`** in `status_topic` wird wie bei `api.mqtt.publish` durch die Instanz-ID ersetzt.
- **`qos`** gilt für alle Subscriptions des Brokers in msgservice und als Vorgabe für `api.mqtt.publish`. Empfehlung: `default` 0 (wie heute), `relay` 1.
- **`run_as_user_id`** gilt nur für msgservice. `api.mqtt.client()` und `api.mqtt.publish()` laufen im Context des aufrufenden Plugins.

### 5.1 Übergang

- Das Install-Skript legt die Zeile `default` aus den vorhandenen Einstellungen `mqtt.host`, `mqtt.port`, `mqtt.username`, `mqtt.password` an (`INSERT IGNORE`).
- Fehlt die Zeile `default` (Instanz ohne Update), liest der Core weiter `api_setting`. Bestehende Instanzen laufen ohne Migration.
- Die Einstellungen `mqtt.*` bleiben vorerst bestehen und werden in einer späteren Version entfernt.

### 5.2 Beispiel `relay` (Heim-Instanz)

| Spalte | Wert |
|---|---|
| `id` | `relay` |
| `host` / `port` | `<relay-host>` / `8883` |
| `use_tls` | `-1` |
| `username` | `home` |
| `client_id` | `restapi-home-relay` |
| `clean_session` | `0` |
| `keepalive` | `60` |
| `qos` | `1` |
| `run_as_user_id` | Benutzer `relay` |
| `status_topic` | `restapi/relay/$instance/status` |

### 5.3 Passwort in der Tabelle

Das Passwort steht im Klartext in `password` (Entscheidung 10.12.2026). Dafür gilt:

- **Tabellenrechte nur für Administratoren.** Keine Gruppe bekommt Rechte auf `api_mqtt_broker`. Der Core liest mit `run_as_system`. Der MCP-Benutzer sieht die Tabelle weder über REST noch über die allgemeinen MCP-Tools.
- **Im UI nicht verborgen** (entschieden am 13.12.2026): Das UI kann eine einzelne Spalte nicht gesondert steuern. Administratoren sehen das Passwort deshalb im Klartext in Listen und im Formular. Das wird hingenommen, weil nur Administratoren die Tabelle sehen.
- **Kein Audit-Log:** `api_table.enable_audit_log` bleibt für `api_mqtt_broker` auf `0`. Sonst stünden alte und neue Passwörter in `api_audit_log`.
- **Keine Plugins auf der Tabelle:** `params` wird bei jedem Plugin-Lauf in `api_process_log.request_msg` gespeichert. Ein Plugin auf `insert`/`update` von `api_mqtt_broker` würde das Passwort protokollieren.
- **Backup:** Das Passwort steht im nächtlichen `mysqldump`, wie heute `mqtt.password` in `api_setting`.

## 6. `msgservice.py`: ein Worker je Broker

`main()` startet für jeden aktiven Broker, der mindestens einen aktiven Eintrag in `api_mqtt_message_bus` hat, einen eigenen `MqttWorker`. Ohne Eintrag für `relay` verhält sich msgservice wie heute.

```
msgservice.py
├─ MqttWorker(broker="default")  → lokaler Broker, Geräte (wie heute)
└─ MqttWorker(broker="relay")    → Relay-Broker per TLS
```

Pro Worker:

| Punkt | Umsetzung |
|---|---|
| Verbindung | Host, Port, TLS, CA, Benutzer, Passwort aus `api_mqtt_broker`. Behebt den festen Port `1883` |
| Session | `client_id` (fest, wenn gesetzt), `clean_session`, `keepalive` |
| Subscriptions | nur die Topics mit `broker_id` dieses Brokers, mit `qos` des Brokers |
| Benutzer | Session als `run_as_user_id`, sonst `system`. Anmeldung wie heute für `system` über die Zugangsdaten aus `api_user` (Hilfsfunktion `AppInfo.user_credentials_by_id`, neu) |
| Threads | Jeder Worker hat seinen eigenen paho-Thread (`loop_start`). Eine lange Remote-Aktion blockiert nur den Relay-Worker, nicht die Geräte-Nachrichten |
| Präsenz | siehe 6.1 |

### 6.1 Präsenz

Ist `status_topic` gesetzt:

- **Vor `connect()`:** `client.will_set(status_topic, "offline", qos=qos, retain=True)` (Last Will).
- **In `on_connect`:** `client.publish(status_topic, "online", qos=qos, retain=True)`.
- **Beim sauberen Beenden** (`kill()`): `offline` publizieren, dann trennen.

Bricht die Verbindung ohne sauberes Trennen ab (Stromausfall, DSL), verschickt der Broker den Last Will erst nach dem 1,5-Fachen von `keepalive`, bei 60 Sekunden also nach bis zu 90 Sekunden. `keepalive` darf nicht unter etwa 45 Sekunden sinken: Eine Remote-Aktion läuft bis zu 20 Sekunden im Netzwerk-Thread und blockiert in dieser Zeit die Keepalive-Pings.

### 6.2 Fehler in `on_message` mitbeheben

`topic` wird innerhalb der Schleife über die Einträge überschrieben. Passen zwei Einträge auf dasselbe Topic, bekommt der zweite den Präfix doppelt (`a/b/topic`). Lösung: je Eintrag eine eigene Variable aus `msg.topic` bilden.

### 6.3 Neustart

Wie heute liest msgservice `api_mqtt_broker` und `api_mqtt_message_bus` nur beim Start. Nach Änderungen: msgservice neu starten.

### 6.4 Nach Inhalt auswählen: `payload_regex`

Ein Worker arbeitet seine Nachrichten streng nacheinander ab. Eilige Nachrichten warten deshalb hinter allen, die vorher auf demselben Broker-Profil ankamen. Zwei Mittel dagegen:

- **Eigene Spur:** ein zweites Profil in `api_mqtt_broker` auf denselben Broker, mit eigener `client_id`. Es bekommt einen eigenen Worker. Welche Einträge dort laufen, bestimmt ihre `broker_id`.
- **Auswahl nach Inhalt:** `api_mqtt_message_bus.payload_regex` prüft den Text der Nachricht (`re.search`, `.` passt auch auf Zeilenumbrüche). Leer: alle Nachrichten. Die Prüfung läuft vor dem ersten Datenbankzugriff und vor dem Start eines Plugins, eine aussortierte Nachricht kostet fast nichts.

Zusammen teilen sie ein Topic auf. Beispiel Shelly, zwei Einträge mit Topic `+/events/rpc` und gleichem `alias`:

```
smarthome          "method":\s*"Notify\w*".*"(output|events)":            Schalten und Tastendrücke
smarthome_sensor   ^(?!.*"method":\s*"Notify\w*".*"(output|events)":)     alles andere (Zählerstände, Antworten)
```

Der zweite Ausdruck ist das genaue Gegenteil des ersten, jede Nachricht läuft genau einmal.

**Beschreibung:** `api_mqtt_message_bus.description` („Beschreibung KI“) erklärt in Worten, wofür ein Eintrag da ist und was `regex` und `payload_regex` durchlassen, für Menschen und KI-Agenten. `msgservice` wertet das Feld nicht aus. Lösungen füllen es in ihrem `install.sql` nur, wenn es leer ist.

Ein Eintrag mit ungültigem Ausdruck (`regex` oder `payload_regex`) wird beim Start mit einem Fehler im Log übergangen, die anderen laufen weiter. Die Reihenfolge gilt nur innerhalb eines Profils: Aufgeteilte Nachrichten eines Geräts können sich überholen.

## 7. Fassade `api.mqtt`

```python
api.mqtt.client(broker="default")                                  # Context-Manager, paho-Client
api.mqtt.publish(topic, payload, retain=False, broker="default", qos=None)
```

- **Nur Profile aus `api_mqtt_broker`:** Ein unbekannter oder inaktiver Name löst eine Exception aus. Plugins können keinen Host angeben.
- **`qos=None`:** Vorgabe des Brokers.
- **Client-ID:** Für `client()` und `publish()` immer zufällig, mit `clean_session=True`. Die feste Client-ID aus der Tabelle gehört msgservice. Eine Plugin-Verbindung mit derselben ID würde die persistente Session von msgservice verdrängen.
- **`$instance`** im Topic wird wie bisher ersetzt.
- **Bestehende Aufrufe** ohne `broker` laufen unverändert.
- **Kosten:** Jede Plugin-Verbindung baut Verbindung und TLS-Handshake neu auf, grob 50 bis 150 ms.

`services/mqtt_client.py` (`MqttClient`) bekommt dazu den Parameter `broker` und liest seine Einstellungen aus der Tabelle (Fallback `api_setting`, siehe 5.1).

## 7a. paho-mqtt 1.x und 2.x

paho-mqtt 2.0 hat die Signaturen der Callbacks geändert und den ersten Parameter von `mqtt.Client()` zur Callback-Version gemacht (`CallbackAPIVersion`).

| Aufruf | paho 1.x | paho 2.x |
|---|---|---|
| `mqtt.Client()` | läuft | läuft als `VERSION1`, mit `DeprecationWarning` |
| `mqtt.Client("meine-id")` | Client-ID `meine-id` | `TypeError: Unsupported callback API version` |
| `mqtt.Client(client_id="meine-id")` | läuft | läuft als `VERSION1`, mit `DeprecationWarning` |

Stand der Installation (geprüft am 10.12.2026):

- `install/python/debian/default/requirements.txt`: `paho-mqtt==1.6.1`
- `install/python/debian/bookworm/requirements.txt`: `paho-mqtt` ohne Version, installiert damit 2.x

Festlegungen:

- **Nur benannte Parameter:** Alle neuen und geänderten Clients (msgservice, `MqttClient`) rufen `mqtt.Client(client_id=..., clean_session=...)` nur mit benannten Parametern auf. Das läuft unter 1.x und 2.x gleich.
- **Callbacks in der alten Form** (`on_connect(client, userdata, flags, rc)`, `on_message(client, userdata, msg)`), wie im vorhandenen Code.
- **Version eingrenzen:** Beide requirements-Dateien bekommen `paho-mqtt>=1.6,<3`, damit keine Version unbemerkt installiert wird, die `VERSION1` entfernt.
- **Umstellung auf `VERSION2`** (neue Callback-Signaturen in msgservice, `mqtt_client.py` und Plugins, die `api.mqtt.client()` mit eigenen Callbacks nutzen) ist ein eigener, späterer Schritt.

## 8. Topics und Nachrichten

| Topic | Richtung | Inhalt |
|---|---|---|
| `restapi/relay/<ziel>/request` | Aufrufer → Ziel | Anfrage |
| `restapi/relay/<quelle>/response/<id>` | Ziel → Aufrufer | Antwort |
| `restapi/relay/<instanz>/status` | Instanz → alle, retained | `online` / `offline` |

**Anfrage:**

```json
{"v": 1, "id": "3f2a9c1e...", "source": "prod", "action": "iot_device_switch",
 "input": {"device": "...", "command": "on"}, "expires": 1765400000}
```

**Antwort:**

```json
{"v": 1, "id": "3f2a9c1e...", "status": "done", "output": {...}, "error_text": null}
```

| Feld | Bedeutung |
|---|---|
| `v` | Version des Formats, damit es sich später ändern lässt, ohne beide Instanzen gleichzeitig umzustellen |
| `id` | Correlation-ID, `uuid4().hex` (32 Zeichen `[0-9a-f]`) |
| `source` | Instanz-ID des Aufrufers, daraus baut das Ziel das Antwort-Topic |
| `expires` | Unix-Zeit, nach der das Ziel die Anfrage nicht mehr ausführt |
| `status` | `done`, `accepted` (asynchrone Zielaktion gestartet, 9.3) oder `error` |

- **Die ID steht in der Payload**, nicht in MQTT-v5-Properties (`ResponseTopic`, `CorrelationData`). `api.mqtt` und msgservice arbeiten mit MQTT 3.1.1.
- **Das Antwort-Topic baut das Ziel selbst** aus `source` und `id`. Es wird nicht aus der Nachricht übernommen.
- **Payload immer JSON:** msgservice setzt die Payload in einen JSON-Text ein. Ungültiges JSON führt dort zu einer Exception.

## 9. Senden: Plugin `remote_action_send`

Das Modul wird **nicht** unter seinem eigenen Namen als Aktion registriert, sondern einmal je Remote-Aktion unter deren Namen. Ziel und Zielaktion stehen fest in der Konfiguration.

| plugin_module_name | publisher | event | type | run_async | config |
|---|---|---|---|---|---|
| `remote_action_send` | `home_device_switch` | `execute` | `before` | `0` | siehe unten |

```json
{"target": "home", "action": "iot_device_switch", "wait": 25,
 "permission": {"table": "iot_device", "mode": "update"}}
```

| Schlüssel | Pflicht | Bedeutung |
|---|---|---|
| `target` | ja | Instanz-ID des Ziels |
| `action` | ja | Aktion auf dem Ziel |
| `wait` | nein | Wartezeit in Sekunden, Vorgabe und Höchstwert 25 |
| `permission` | nein | Rechteprüfung mit `api.permission.validate(mode, table)`. Ohne: nur Administratoren |

### 9.1 Ablauf

1. **Konfiguration prüfen:** Fehlt `target` oder `action`, `BadRequest("Remote-Aktion nicht konfiguriert")`. Beide gegen `^[a-z0-9_]{1,50}$` prüfen.
2. **Rechte prüfen:** mit `permission` über `api.permission.validate()`, sonst `api.permission.is_admin()`. Ohne Recht `NotAllowed`.
3. **Eingabe:** Das komplette `params['input']` geht als `input` an die Zielaktion. Es muss ein JSON-Objekt sein.
4. **Nachricht bauen:** `id`, `source=api.instance_id`, `expires=jetzt+wait`.
5. **Verbindung** mit `api.mqtt.client(broker="relay")`, `on_message` setzen, Status-Topic des Ziels und eigenes Antwort-Topic abonnieren, `loop_start()`.
6. **Präsenz:** Eine retained Statusnachricht kommt sofort nach dem Abonnieren. Kommt innerhalb von 1 Sekunde `offline`, Ende mit `status: "offline"`. Kommt keine Statusnachricht, weiter wie bei `online`.
7. **Anfrage publizieren** (QoS des Brokers) und mit einem lokalen `threading.Event` bis `wait` auf die Antwort warten.
8. **`finally`:** `loop_stop()`, Verbindung trennen (Context-Manager).

Event und Antwortpuffer sind lokale Variablen der Funktion, kein Zustand auf Modulebene ([plugins.md](plugins.md), „Threads, Prozesse und Modul-Code“).

### 9.2 Ausgabe

```json
{"id": "3f2a9c1e...", "status": "done", "output": {...}, "error_text": null}
```

| `status` | Bedeutung |
|---|---|
| `done` | Zielaktion ausgeführt, `output` ist ihr `output` |
| `accepted` | asynchrone Zielaktion gestartet. `output` ist ihr `output` mit `$async`, `process_id` steht zusätzlich auf oberster Ebene (9.3) |
| `error` | Fehler auf dem Ziel, Text in `error_text` |
| `offline` | Ziel laut Präsenz offline, nichts gesendet |
| `pending` | keine Antwort innerhalb von `wait`. Die Aktion kann auf dem Ziel trotzdem gelaufen sein |

- **`raise_exception: True`**, damit Konfigurations- und Rechtefehler als 400/403 beim Aufrufer ankommen.
- `error`, `offline` und `pending` sind **keine Exceptions**, sondern normale Ausgaben mit HTTP 200. Der Aufrufer (auch Claude über MCP) wertet `status` aus.
- **Laufzeit:** höchstens etwa 26 Sekunden, deutlich unter `harakiri` (60).

### 9.3 Asynchrone Zielaktionen und Ergebnis abholen

Entschieden am 13.12.2026, gehört zur ersten Stufe. Baut auf [process-result.md](process-result.md) auf.

- **Ziel:** Liefert `api.action.call` ein `output` mit `$async`, antwortet `remote_action_receive` mit `status=accepted` statt `done` (10.1, Schritt 6). Der Lauf steht auf dem Ziel in `api_process_log` mit `user_id` des Benutzers `relay`.
- **Aufrufer:** `remote_action_send` reicht `accepted` durch und setzt `process_id` aus `output['$async']` zusätzlich auf die oberste Ebene der Ausgabe:

```json
{"id": "3f2a9c1e...", "status": "accepted", "process_id": "…",
 "output": {"$async": [{"process_id": "…", "handler": "…", "mode": "queue"}]}, "error_text": null}
```

  `$async` ist eine Liste (ein Eintrag je asynchronem Handler, [process-result.md](process-result.md)). `process_id` ist die des ersten Eintrags.

- **Abholen:** eine zweite Remote-Aktion mit `remote_action_send` und Zielaktion `api_process_get_result`, z. B. `home_process_result`:

| plugin_module_name | publisher | event | type | run_async | config |
|---|---|---|---|---|---|
| `remote_action_send` | `home_process_result` | `execute` | `before` | `0` | `{"target": "home", "action": "api_process_get_result"}` |

  Eingabe `{"process_id": "…"}`. Die Ausgabe ist die normale Ausgabe von `remote_action_send`, in `output` steht die Antwort von `api_process_get_result` (`status` `waiting`, `running`, `done` oder `error`, dazu `output` bzw. `error_text`). Das Abholen ist synchron und schnell, `pending` ist hier selten.
- **Whitelist:** `api_process_get_result` muss auf dem Ziel in `allowed_actions` stehen.
- **Rechte:** `api_process_get_result` gibt auf dem Ziel nur Läufe des Benutzers `relay` heraus. Alle Aufrufer der Quelle teilen sich diesen Benutzer, eine Trennung nach Benutzern der Quelle gibt es nicht. Wer `home_process_result` aufrufen darf, kann jeden über das Relay gestarteten Lauf abfragen, wenn er dessen `process_id` kennt. Deshalb `permission` dieser Remote-Aktion eng setzen, ohne `permission` gilt wie immer: nur Administratoren.
- **Kein Zwischenspeicher** auf der Quelle: Das Ergebnis liegt nur auf dem Ziel und ist so lange abrufbar, wie der Eintrag in `api_process_log` dort existiert.
- **Neustart:** Thread-Handler (`run_queue=0`) laufen auf dem Ziel im Prozess von msgservice und enden bei dessen Neustart, der Lauf bleibt dann auf `running`. Für Remote-Aktionen deshalb die Warteschlange (`run_queue=-1`) des Timer-Dienstes nehmen.

## 10. Empfangen: Plugin `remote_action_receive`

Auf der Zielinstanz ein normales `mqtt_message`-Plugin am Broker `relay`.

| Tabelle | Eintrag |
|---|---|
| `api_mqtt_message_bus` | `topic=restapi/relay/home/request`, `regex=^restapi/relay/home/request$`, `alias=remote_action/`, `broker_id=relay` |
| `api_event_handler` | `plugin_module_name=remote_action_receive`, `publisher=remote_action`, `event=mqtt_message`, `type=after`, `run_async=0` |

`config`:

```json
{"allowed_actions": ["iot_device_switch"]}
```

### 10.1 Ablauf

1. `params['data']` muss ein JSON-Objekt sein. `id` gegen `^[0-9a-f]{32}$`, `source` gegen `^[a-z0-9_]{1,50}$` prüfen, sonst verwerfen (Log, keine Antwort).
2. **Antwort-Topic** bauen: `restapi/relay/<source>/response/<id>`.
3. **Ablaufzeit:** Ist `expires` vorbei, nicht ausführen und nicht antworten (Log). Schützt davor, dass eine Anfrage nach einem Ausfall verspätet ausgeführt wird. Beide Server brauchen eine per NTP gestellte Uhr.
4. **Whitelist:** Steht `action` nicht in `allowed_actions`, Antwort `error` mit „Aktion nicht erlaubt“.
5. **Ausführen:** `output=api.action.call(action, input)`, Laufzeit messen.
6. **Antwort** mit `api.mqtt.publish(reply_topic, ..., broker="relay")`:
   - Erfolg: `status=done`, `output`
   - `output` enthält `$async` (asynchrone Zielaktion): `status=accepted`, `output` unverändert (9.3)
   - `BadRequest`, `NotAllowed`, `NotFound`: `status=error`, Text der Exception
   - andere Exception: `status=error`, allgemeiner Text „Aktion fehlgeschlagen, Details im Protokoll der Zielinstanz“, Details per `api.log.exception`
7. **Laufzeit über 20 Sekunden:** Warnung ins Log. Die Antwort geht trotzdem raus.

- **Benutzer:** Das Plugin läuft als `run_as_user_id` des Brokers `relay` (Benutzer `relay` mit normalen Tabellenrechten). Die Whitelist ist die zweite Absicherung.
- **Fehler der Zielaktion:** Nur Aktionen mit `raise_exception: True` melden Fehler an `api.action.call`. Sonst kommt `done` mit leerem oder unvollständigem `output`.

## 11. Regeln für Remote-Aktionen

1. **In 20 Sekunden fertig.** Längere Läufe gehören auf dem Ziel in eine asynchrone Aktion.
2. **Idempotent:** zweimal ausgeführt gleiches Ergebnis. Also `on`/`off` statt `toggle`, nichts hochzählen, nichts anlegen, keine Benachrichtigungen. Grund: QoS 1 kann eine Anfrage doppelt zustellen, und eine doppelte Ausführung wird bewusst hingenommen (siehe 15, Frage 1).
3. **Asynchrone Zielaktionen** (`run_async=-1`): `api.action.call` kehrt sofort zurück, die Antwort ist `accepted` mit `process_id`, das Ergebnis kommt über die Remote-Aktion auf `api_process_get_result` (9.3). Thread-Handler laufen im Prozess von msgservice und enden bei dessen Neustart. Für lange Läufe deshalb die Warteschlange (`run_queue=-1`) des Timer-Dienstes.
4. **Auf die Whitelist** der Zielinstanz.

Die Regeln 1 und 2 stehen zusätzlich in der `description` jedes MCP-Tools einer Remote-Aktion.

## 12. Rechte

| Ebene | Prüfung |
|---|---|
| Relay-Broker | ACL je Broker-Benutzer, siehe 12.1 |
| Aufrufer (prod) | `permission` aus der Konfiguration der Remote-Aktion, sonst nur Admin |
| Ziel (home) | Whitelist `allowed_actions`, Ausführung als Benutzer `relay` mit Tabellenrechten |

**Rechteträger ohne passende Tabelle:** `validate()` prüft nur Tabellen aus `api_table`. Für Remote-Aktionen ohne fachlich passende Tabelle gibt es die Tabelle `remote_action_permission` (nur `id`, `name`), eingetragen in `api_table`. Rechte darauf vergeben die Gruppen wie gewohnt, z. B. `{"table": "remote_action_permission", "mode": "update"}`.

### 12.1 ACL auf dem Relay-Broker

Ein Broker-Benutzer je Instanz. msgservice und die Plugins (`api.mqtt`, `broker="relay"`) lesen dieselbe Zeile `relay` aus `api_mqtt_broker` und melden sich mit denselben Zugangsdaten an. Der Benutzer bekommt die Rechte, die seine Instanz insgesamt braucht.

```
# prod: sendet Anfragen, liest Antworten und Präsenz
#         (read auf eigene Anfragen erst für die Gegenrichtung nötig)
user prod
topic write restapi/relay/+/request
topic read  restapi/relay/prod/response/+
topic read  restapi/relay/+/status
topic write restapi/relay/prod/status
topic read  restapi/relay/prod/request

# home: empfängt Anfragen, schreibt Antworten und Präsenz
user home
topic read  restapi/relay/home/request
topic write restapi/relay/+/response/+
topic write restapi/relay/home/status
```

- **Getrennt wird zwischen den Instanzen:** `home` kann keine Anfragen an `prod` lesen und umgekehrt.
- **Keine Trennung zwischen Plugins und msgservice einer Instanz:** Beide Zugangsdaten stünden in derselben Datenbank auf demselben Server. Getrennte Benutzer würden nur gegen Programmierfehler schützen, nicht gegen einen Angreifer (Entscheidung 10.12.2026).

- **TLS** am Relay-Broker (`listener 8883` mit Zertifikat), kein unverschlüsselter Listener nach außen.
- Mosquitto-ACLs dürfen kein `#` für Instanz-Benutzer enthalten.

## 13. MCP

Je Remote-Aktion eine Zeile in `api_mcp_tool`, die auf den Aktionsnamen aus 9 zeigt:

```sql
INSERT INTO api_mcp_tool (name, description, action, input_schema, is_read_only)
VALUES ('home_device_switch',
 'Schaltet ein Gerät im Haus über die Heim-Instanz. Ergebnis in status: done, error, offline (Haus nicht erreichbar) oder pending (keine Antwort in 25 Sekunden). Nur on/off, kein toggle.',
 'home_device_switch',
 '{"type":"object","properties":{
    "device":{"type":"string","description":"ID des Geräts"},
    "command":{"type":"string","enum":["on","off"]}},
   "required":["device","command"]}',
 0);
```

- **`input_schema`** von der Zielaktion übernehmen, wenn sie auf dem Ziel schon ein MCP-Tool ist.
- **`is_read_only=0`** für schaltende Aktionen. Ein read-only MCP-Server überspringt das Tool.
- **Rechte:** Der Benutzer des MCP-API-Keys braucht das Recht aus `permission`, kein Admin.
- **Neu laden:** `systemctl reload restapi-mcp.<instance>.service`.
- **Asynchrone Zielaktionen:** Der Hinweis, den `mcpservice.py` an asynchrone Aktionen anhängt, greift hier nicht, denn `remote_action_send` ist auf der Quelle synchron. Die `description` des Tools nennt deshalb selbst `accepted` und das Tool zum Abholen. Für das Abholen ein eigenes Tool `home_process_result` mit `is_read_only=1` und `input_schema` `{"type":"object","properties":{"process_id":{"type":"string"}},"required":["process_id"]}`.

## 14. Einrichtung

**Relay-Broker (öffentlicher Server):** Mosquitto mit TLS-Listener, Benutzer und ACL nach 12.1.

**prod:**

1. Core-Update (5 bis 7), `tools/metadata.py`, Dienste neu starten.
2. Zeile `relay` in `api_mqtt_broker` (TLS, Benutzer, `status_topic`; `client_id`, `clean_session=0` und `run_as_user_id` erst für die Gegenrichtung nötig).
3. Je Remote-Aktion: Zeile in `api_event_handler` (9) und in `api_mcp_tool` (13). Bei asynchronen Zielaktionen zusätzlich die Remote-Aktion zum Abholen (9.3).

**home:**

1. Core-Update, `tools/metadata.py`, Dienste neu starten.
2. Benutzer `relay` mit den Tabellenrechten, die die freigegebenen Aktionen brauchen.
3. Zeile `relay` in `api_mqtt_broker` (5.2).
4. Eintrag in `api_mqtt_message_bus` und `api_event_handler` mit Whitelist (10), bei asynchronen Zielaktionen mit `api_process_get_result` (9.3).
5. msgservice neu starten, Präsenz prüfen: `mosquitto_sub -t 'restapi/relay/+/status' -v` zeigt `home online`.

## 15. Offene Fragen

1. ~~**Doppelte Ausführung (`relay_inbox`)**~~ → entschieden am 13.12.2026: kein Schutz, doppelte Ausführung wird akzeptiert. QoS 1 stellt mindestens einmal zu. paho bestätigt eine Nachricht erst nach `on_message`, also nach der Aktion. Reißt die Verbindung in diesem Fenster ab, liefert der Broker die Anfrage nach dem Reconnect erneut, und die Aktion läuft ein zweites Mal. Eine Tabelle mit bearbeiteten IDs ist nicht geplant. Es gilt Regel 11.2.
2. ~~**Ergebnisse nach `wait` und Fire-and-forget**~~ → entschieden am 13.12.2026: in der ersten Stufe. Asynchrone Zielaktion antwortet `accepted` mit `process_id`, Abholen über eine Remote-Aktion auf `api_process_get_result` (9.3). Antworten synchroner Zielaktionen nach `wait` gehen weiterhin verloren.
3. ~~**Passwortfeld im UI**~~ → entschieden am 13.12.2026: lässt sich nicht gesondert steuern, die Spalte bleibt für Administratoren sichtbar (5.3).
4. ~~**Gegenrichtung (`home` → `prod`)**~~ → entschieden am 13.12.2026: erst bei einem konkreten Anwendungsfall. Gleiche Bausteine, auf `prod` zusätzlich `client_id`, `clean_session=0`, `run_as_user_id` und der Eintrag aus 10. Kein weiterer Code nötig.

## 16. Später denkbar

- Events statt nur Aktionen, z. B. Sensorwerte spiegeln: ein Plugin auf `insert` publiziert über `relay`, das Ziel schreibt per `mqtt_message`-Plugin.
- Die Plugins und `remote_action_permission` als eigene Lösung `restapi.relay`. Die Core-Teile (5 bis 7) bleiben im Core.

## 17. Tests

- `api_mqtt_broker` ohne Zeile `default`: `api.mqtt` und msgservice lesen `api_setting` wie bisher.
- msgservice mit nur `default`: Verhalten wie heute, aber mit `port` aus der Tabelle.
- msgservice mit `default` und `relay`: zwei Worker, jeder abonniert nur seine Topics. Eine Aktion mit 20 Sekunden Laufzeit auf `relay` verzögert keine Geräte-Nachricht auf `default`.
- Zwei Einträge im Message-Bus passen auf dasselbe Topic: beide Plugins bekommen den richtigen Präfix (6.2).
- Präsenz: Start → `online` retained. Sauberes Beenden → `offline`. Netzwerk trennen → `offline` nach spätestens 1,5 × `keepalive`.
- `api.mqtt.publish(..., broker="unbekannt")`: Exception. `broker="relay"` mit TLS: Verbindung mit Zertifikatsprüfung, falsches Zertifikat schlägt fehl.
- Plugin-Verbindung mit `api.mqtt.client(broker="relay")` verdrängt die Session von msgservice nicht (zufällige Client-ID).
- Remote-Aktion: `done` mit `output` der Zielaktion. Zielaktion löst `NotFound` aus: `error` mit Text. Andere Exception: `error` mit allgemeinem Text.
- Aktion nicht auf der Whitelist: `error`, „Aktion nicht erlaubt“.
- Ziel offline (retained `offline`): `offline` innerhalb von etwa 1 Sekunde, keine Anfrage gesendet.
- Ziel online, aber Aktion braucht 30 Sekunden: `pending` nach 25 Sekunden, Warnung im Log des Ziels.
- Asynchrone Zielaktion (Warteschlange): `accepted` mit `process_id` innerhalb weniger Sekunden. `home_process_result` liefert erst `waiting`/`running`, nach dem Lauf `done` mit `output`. Zielaktion löst `NotFound` aus: `error` mit Text. Unbekannte `process_id`: `error` (NotFound).
- `api_process_get_result` nicht auf der Whitelist: `error`, „Aktion nicht erlaubt“.
- Anfrage mit abgelaufenem `expires` (z. B. Ziel war offline, Broker liefert nach): nicht ausgeführt, Log-Eintrag.
- Handler `remote_action_send` ohne `target` in der Konfiguration: 400 „Remote-Aktion nicht konfiguriert“.
- Rechte: Benutzer ohne Recht aus `permission`: 403. Mit Recht, aber kein Admin: erlaubt. Ohne `permission`: nur Admin.
- MCP: Tool `home_device_switch` mit Nicht-Admin-Key mit passendem Recht schaltet. Ohne Recht: Fehler.
- msgservice und `api.mqtt` mit paho 1.6.1 und mit paho 2.x: gleiches Verhalten, feste Client-ID wird übernommen.
- `api_mqtt_broker`: Nicht-Admin sieht die Tabelle nicht (REST, MCP `query_records`). Update eines Passworts erzeugt keinen Eintrag in `api_audit_log`.

## 18. Entscheidungen

| Datum | Entscheidung |
|---|---|
| 10.12.2026 | Kanal über MQTT, kein Polling (Verzögerung). Beide Instanzen verbinden sich ausgehend mit einem Relay-Broker auf dem öffentlichen Server. |
| 10.12.2026 | Keine Mosquitto-Bridge und kein eigener `relayservice.py`. msgservice bedient den Relay-Broker als zweiten Broker (ein `MqttWorker` je Broker). |
| 10.12.2026 | Broker in eigener Tabelle `api_mqtt_broker` statt in `api_setting`. `api_mqtt_message_bus` verweist mit `broker_id` darauf. |
| 10.12.2026 | Broker-Passwort in der Tabelle, abgesichert durch Admin-Rechte, verborgene Spalte, kein Audit-Log (5.3). |
| 10.12.2026 | `qos` am Broker, nicht je Eintrag im Message-Bus. |
| 10.12.2026 | Das Send-Plugin sendet direkt über den Relay-Broker (`api.mqtt.client(broker="relay")`), nicht über den lokalen Broker und msgservice. |
| 10.12.2026 | Antwortweg synchron: Warten im Request mit eigener Subscription und lokalem `threading.Event`, höchstens 25 Sekunden. Kein gemeinsamer Zustand zwischen Prozessen. |
| 10.12.2026 | Remote-Aktionen müssen in 20 Sekunden fertig sein. Kein Worker-Pool, kein Abbruch, kein hartes Zeitlimit. |
| 10.12.2026 | Nur konfigurierte Remote-Aktionen: Ziel und Zielaktion aus `api_event_handler.config`. `remote_action_send` wird nicht unter eigenem Namen registriert. |
| 10.12.2026 | Rechte über Tabellenrechte (`api.permission.validate`), ohne Konfiguration nur Admin. Ersatz-Tabelle `remote_action_permission` als Rechteträger. |
| 10.12.2026 | Schutz gegen doppelte Ausführung (`relay_inbox`) später. Bis dahin nur idempotente Remote-Aktionen. |
| 10.12.2026 | Präsenz über retained Status-Topic und Last Will gleich in der ersten Stufe. |
| 10.12.2026 | Ein Broker-Benutzer je Instanz für msgservice und Plugins (eine Zeile `relay`). Keine getrennten Benutzer für Senden und Empfangen. |
| 10.12.2026 | paho-mqtt: nur benannte Parameter, Callbacks in der alten Form, Version auf `>=1.6,<3` eingegrenzt. Umstellung auf `CallbackAPIVersion.VERSION2` später (7a). |
| 13.12.2026 | Kein Schutz gegen doppelte Ausführung, auch nicht später (kein `relay_inbox`). Eine doppelt zugestellte Anfrage läuft zweimal, das wird akzeptiert. Regel 11.2 (idempotent) bleibt. Ersetzt die Entscheidung vom 10.12.2026 zu `relay_inbox`. |
| 13.12.2026 | Passwortfeld im UI nicht gesondert gesteuert: Administratoren sehen `password` im Klartext in Listen und im Formular. Schutz allein über die Tabellenrechte (nur Administratoren), kein Audit-Log, keine Plugins auf der Tabelle (5.3). |
| 13.12.2026 | Asynchrone Zielaktionen in der ersten Stufe: Antwort `accepted` mit `process_id`, Ergebnis über eine Remote-Aktion auf `api_process_get_result` (9.3). Fire-and-forget nur über asynchrone Zielaktionen, kein Senden ohne Antwort. |
| 13.12.2026 | Gegenrichtung `home` → `prod` erst bei einem konkreten Anwendungsfall. |
| 25.12.2026 | Auswahl nach Inhalt (`payload_regex`) am Eintrag im Message-Bus, nicht am Broker. Getrennte Spuren über mehrere Profile auf denselben Broker, keine Prioritäten innerhalb eines Workers (6.4). |

## 19. Stand der Umsetzung

Umgesetzt am 13.12.2026, erste Stufe (`prod` → `home`).

| Teil | Datei |
|---|---|
| Tabelle `api_mqtt_broker`, Zeile `default` aus `mqtt.*`, `api_mqtt_message_bus.broker_id`, Tabelle `remote_action_permission` (Zeile 1) | `install/db/install.sql`, `install/db/basedata.sql` (Tabellen 58 und 59, Liste unter „MQTT Broker“) |
| Profile lesen, Übergang aus `api_setting` | `core/mqtt_broker.py` (`MqttBroker.read`, `read_enabled`) |
| `AppInfo.user_credentials_by_id` | `core/appinfo.py` |
| paho-Client je Profil, `MqttClient(context, broker)` | `services/mqtt_client.py` (`create_client`) |
| `api.mqtt.client(broker)`, `api.mqtt.publish(..., broker, qos)` | `services/plugin_api.py` |
| ein `MqttWorker` je Broker, Präsenz, Port aus dem Profil, Fehler aus 6.2, Benutzer `run_as_user_id`, sauberes Beenden bei `SIGTERM` | `msgservice.py` |
| Remote-Aktionen | `plugins/remote_action_send.py`, `plugins/remote_action_receive.py` (Core-Plugins) |
| paho-Version `>=1.6,<3` | `install/python/debian/*/requirements.txt` |

Abweichungen und Ergänzungen zur Spezifikation:

- **Zeile `default`:** `install.sql` legt sie mit `INSERT IGNORE` aus `mqtt.*` an und füllt einen leeren `host` bei jedem Lauf von `install.sh` erneut aus den Einstellungen. Der Core nimmt für `default` auch dann `api_setting`, wenn `host` in der Tabelle leer ist.
- **Verbindung von msgservice** mit `connect_async`: Ein nicht erreichbarer Broker hält die anderen Worker nicht auf, paho verbindet sich selbst neu. Broker ohne aktiven Eintrag im Message-Bus bekommen keinen Worker. Einträge mit unbekanntem oder inaktivem `broker_id` werden mit einer Warnung übergangen.
- **`api.mqtt.publish`** wartet jetzt höchstens 10 Sekunden auf die Übergabe der Nachricht. Vorher wurde ohne Netzwerk-Schleife gesendet und sofort getrennt.
- **Präsenz in `remote_action_send`:** Kommt in 1 Sekunde keine Statusnachricht, wird gesendet. Ein Ziel ohne `status_topic` kostet deshalb 1 Sekunde mehr.
- **`wait`** wird auf 1 bis 25 Sekunden begrenzt.
- **Fehlende Zielaktion** (`ActionNotRegistered`) meldet das Ziel wie jede andere Exception mit dem allgemeinen Text.

Tests: `test/test_mqtt_relay.py` (ohne DB und Broker: Senden und Empfangen über einen Broker im Speicher, alle Status, Rechte, Whitelist, Ablaufzeit, `match_topics`) und `test/test_mqtt_broker.py` (DB: Profile, Übergang, inaktive und unbekannte Profile, Message-Bus je Broker). Nicht automatisch getestet, weil ein echter Broker fehlt: Präsenz mit Last Will, TLS, feste Client-ID und `clean_session=0` von msgservice (17, Präsenz und TLS). Das prüft die Einrichtung (14, Schritt 5 auf `home`).

