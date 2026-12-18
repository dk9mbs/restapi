# Spezifikation: KI in der restapi

Stand: 16.12.2026 · Status: **erste Stufe der Agenten umgesetzt** (16.12.2026, siehe 9), alle Fragen in 7 entschieden; Ausbau (4.9.1 bis 4.9.4, Tabellen und MQTT als Auslöser, Baustein 3) offen · Repository: restapi (Core)

**Im Core umgesetzt** (14.12.2026, [core-ai-preparation.md](core-ai-preparation.md)): die Fassade `api.ai` (3), Kontextdateien aus `api_file` und `ai/` mit dem Ordner `ai/` der Lösungen (4.5.1, 4.5.2) und der Zeitplan `api_schedule` (4.8.4). Am 16.12.2026 dazu das Protokoll eines Laufs im Core (4.10): Spalte `api_process_log.ai_transcript`, `ProcessTools.set_process_transcript` und das Feld `transcript` in `api_process_get_result`. Am 16.12.2026 die erste Stufe der Agenten (4.8, 4.9.0): Tabellen `api_ai_agent` und `api_ai_agent_tool`, Aktion `api_ai_agent_execute`, `run_as_caller` und Lauf als Besitzer (siehe 9).

Dieses Dokument beschreibt, wie die KI Teil der restapi wird, statt nur von außen über MCP zu lesen. Schwerpunkt sind die Agenten zur Laufzeit (Baustein 2). Die Entscheidungen stehen in Abschnitt 7 und sind im Text eingearbeitet. Was umgesetzt ist und wo es vom Text abweicht, steht in Abschnitt 9.

## 1. Problem

Heute läuft die KI neben der restapi: Claude liest über den MCP-Server (`mcpservice.py`) Daten und Doku und ruft freigegebene Aktionen auf. Die restapi selbst kann die KI nicht nutzen:

- **Kein Plugin kann ein Modell aufrufen**, ohne den Zugang selbst zu bauen (Schlüssel, Timeout, Protokoll).
- **Keine Abläufe in natürlicher Sprache:** Ein Timer oder eine Tabellenänderung kann keinen Auftrag an die KI auslösen, der dann mit den Aktionen der restapi arbeitet.
- **Erweiterungen entstehen von Hand:** Neue Lösungen (Tabellen, Plugins, Aktionen) schreibt ein Entwickler, auch wenn die KI sie aus einer Beschreibung erzeugen könnte.

## 2. Ziel

Die KI dockt an den Stellen an, die die restapi schon hat:

- **Aktionen** mit einheitlichem Vertrag (`input` rein, `output` raus), erreichbar über `/v1.0/action/<action>`, eigene Endpunkte, MCP-Tools und `api.action.call` (siehe [plugins.md](plugins.md)).
- **Plugins als Datensätze** in `api_event_handler` mit `config` als JSON.
- **Metadaten** (`api_table`, `api_table_field`, `api_mcp_tool`).
- **Architekturtest** und **Lösungen** (siehe [architecture-test.md](architecture-test.md), [solutions.md](solutions.md)).

Daraus ergeben sich drei Bausteine (3 bis 5), die aufeinander aufbauen.

## 3. Baustein 1: Bereich `api.ai` in der Fassade

Neuer Bereich in `PluginApi` (`services/plugin_api.py`, siehe [plugin-api.md](plugin-api.md)).

| Aufruf | Inhalt |
|---|---|
| `api.ai.complete(prompt, system=None, schema=None)` | Ein Aufruf des Modells. Mit `schema` liefert es JSON, das gegen das Schema geprüft wird |
| `api.ai.chat(messages, system=None, tools=None)` | Ein Schritt eines Gesprächs mit Tools. Liefert Text oder Tool-Aufrufe (`stop_reason`, `tool_calls`) |
| `api.ai.context(source)` | Liest eine Kontextdatei aus `api_file` (`db:`) oder aus `<restapi>/ai/` (`fs:`), mit Pfadprüfung (siehe 4.5.1) |

- **Zugang:** Anbieter, Modell, API-Schlüssel, Grenzen und Timeout in `api_setting` (`ai.provider`, `ai.model`, `ai.api_key`, `ai.max_tokens`, `ai.timeout_sec`, `ai.context_max_bytes`). Nie im Code, nie in `params`, nie im Log. Umgesetzt (14.12.2026, [core-ai-preparation.md](core-ai-preparation.md), 7).
- **Anbieter:** Claude-API (`ai.provider=claude`, Entscheidung zu Frage 2). Ein lokales Modell ginge später als weiterer Anbieter hinter `api.ai`, ohne Änderung an den Plugins.
- **Protokoll eines Aufrufs:** `api.ai` schreibt nur `stop_reason` und Tokens ins Log. Den Verlauf eines Agenten-Laufs speichert der Agent in `api_process_log.ai_transcript` (siehe 4.10).
- **Laufzeit:** Synchron nur für kurze Aufrufe deutlich unter `harakiri`. Alles andere asynchron (`run_async=-1`) oder über die Warteschlange (`run_queue=-1`).
- **Schnittstelle:** Wie jeder Bereich in `EXPECTED_API` und mit Unit- und DB-Tests (siehe [plugin-api.md](plugin-api.md), 9).

## 4. Baustein 2: Plugin `api_ai_agent`

Ein Plugin wie `api_exec_inline_code`, aber statt Python steht in `inline_code` ein Auftrag in natürlicher Sprache. Die KI arbeitet ausschließlich über freigegebene Aktionen.

### 4.1 Registrierung

> **Entfällt** (Entscheidung zu Frage 11, 16.12.2026): Agenten stehen nur in der Tabelle `api_ai_agent` (4.8). 4.1 und 4.2 bleiben als Hintergrund der Überlegungen stehen.

Eintrag in `api_event_handler`, z. B.:

| Spalte | Wert |
|---|---|
| `plugin_module_name` | `api_ai_agent` |
| `publisher` / `event` | `$timer_every_hour` / `execute` (oder eine Tabelle, eine Aktion, ein MQTT-Topic) |
| `type` | `before` oder `after` |
| `run_async` | `-1` |
| `inline_code` | der Auftrag (Prompt), siehe 4.2 |
| `config` | technische Einstellungen, siehe 4.2 |

### 4.2 Auftrag und `config`

**Auftrag in `inline_code`** (Vorgabe, 04.12.2026):

```
Prüfe alle Sensoren, die seit mehr als einer Stunde keinen Wert geliefert haben.
Lege für jeden betroffenen Raum höchstens einen Alarm an.
Nenne im Alarmtext Sensor, Raum und letzten Zeitstempel.
```

- **Gleiche Rolle wie bei `api_exec_inline_code`:** Dort steht in `inline_code` das Programm in Python, hier das Programm in natürlicher Sprache. `config` bleibt für technische Einstellungen.
- **Lange Texte ohne Escaping:** Ein mehrzeiliger Prompt in JSON braucht `\n` und escapte Anführungszeichen. In `inline_code` steht er so, wie er gelesen wird.
- **Gleiche Rechte:** Schreibrecht auf `api_event_handler` haben nur Administratoren. Das passt, denn der Prompt bestimmt, welche Aktionen ausgelöst werden.
- **Im Plugin:** `plugin_context['inline_code']`, wie in `api_exec_inline_code`.
- **Jinja:** Der Auftrag kann wie die Kontextdateien ein Template sein, z. B. mit `{{ params }}`-Werten oder Einstellungen. Daten aus `params` gehören trotzdem in die Benutzernachricht (siehe 4.5.3), nicht in den Text der Anweisung.
- **Editor im UI:** Das Feld hat einen Python-Editor. Für `api_ai_agent` schaltet das UI auf Markdown bzw. Klartext um, sonst markiert der Editor den Prompt als Python-Fehler. Vorgemerkt, siehe 8.
- **Leerer Auftrag** ist ein Konfigurationsfehler, der Lauf endet mit `status_id=20`.

**`config`:**

```json
{
  "context": ["fs:iotsensornet/CLAUDE.md", "db:ai/haus.md"],
  "tools": ["iot_sensor_status", "api_create_alert"],
  "write": false,
  "max_steps": 5
}
```

| Schlüssel | Inhalt |
|---|---|
| `context` | Kontextdateien für den System-Prompt, aus `api_file` (`db:`) oder dem Dateisystem (`fs:`), siehe 4.5 |
| `tools` | Freigabeliste: Namen aus `api_mcp_tool.name`, die der Agent aufrufen darf |
| `write` | `false`: nur Tools mit `api_mcp_tool.is_read_only` |
| `max_steps` | Höchstzahl an Runden mit dem Modell |

Dasselbe Plugin läuft so für verschiedene Aufgaben mit unterschiedlichen Rechten, ohne Codeänderung.

### 4.3 Tools

Ein Tool des Agenten ist ein Eintrag in `api_mcp_tool`. Der Agent nutzt dieselben Spalten wie `mcpservice.py`:

| Spalte | Verwendung im Agenten |
|---|---|
| `name` | Name, den das Modell sieht |
| `description` | Beschreibung für das Modell |
| `action` | Aktion, die `api.action.call` aufruft |
| `input_schema` | Was das Modell senden muss; das Plugin prüft `input` vor dem Aufruf |
| `output_schema` | Was zurückkommt (siehe [mcp-output-schema.md](mcp-output-schema.md)) |
| `is_read_only` | `-1`: lesendes Tool. `0`: schreibendes Tool, automatisch nur für Agenten mit `allow_write` |
| `is_agent_default` | **neu**, im Formular „Für Agenten automatisch laden“, Vorgabe `0`. `-1`: jeder Agent bekommt das Tool automatisch (schreibende nur mit `allow_write`) |
| `is_enabled` | Ausgeschaltete Tools stehen auch dem Agenten nicht zur Verfügung |

Weil `name` und `action` getrennt sind, kann dieselbe Aktion unter mehreren Tool-Namen mit unterschiedlicher Beschreibung und engerem `input_schema` erscheinen.

- **Welche Tools ein Agent bekommt** (Entscheidung zu Frage 5, 15.12.2026):

  | Quelle | Bedingung |
  |---|---|
  | automatisch, lesend | `is_agent_default=-1` und `is_read_only=-1` |
  | automatisch, schreibend | `is_agent_default=-1`, `is_read_only=0` und `allow_write` am Agenten |
  | zusätzlich | Einträge des Agenten in `api_ai_agent_tool`, unabhängig von `allow_write` |

  Für alle gilt: Tool aktiv (`is_enabled`) und seine Aktion hat einen aktiven Handler. Ein Tool aus beiden Quellen wird einmal angeboten.
  - **Vorgabe `is_agent_default=0`:** Neue Tools einer Lösung werden nicht stillschweigend jedem Agenten angeboten. Jedes Tool kostet in jeder Runde Tokens, und viele fachfremde Tools machen die Auswahl für das Modell schwerer.
  - **`allow_write` gilt nur für die automatischen Tools.** Ein Tool, das einem Agenten ausdrücklich in `api_ai_agent_tool` zugeordnet ist, ist eine bewusste Entscheidung. So schreibt ein Watchdog z. B. nur mit `api_create_alert`, ohne die allgemeinen Schreibtools zu bekommen.
  - **Warum überhaupt eine Grenze:** Schreibende Tools laufen ohne Freigabe durch einen Menschen (Frage 3). Anweisungen in den Daten (Sensornamen, Alarmtexte, MQTT) sollen nur die schreibenden Tools erreichen, die der Agent braucht.
- **Allgemeine Datentools:** `list_tables`, `describe_table`, `query_records`, `get_record` (lesend) sowie `insert_record`, `update_record` (schreibend) sind Core-Aktionen mit Einträgen in `api_mcp_tool`, umgesetzt am 15.12.2026 ([mcp-data-tools.md](mcp-data-tools.md)). Sie haben `is_agent_default=-1`, ebenso `api_process_get_result`. Ein Agent liest damit jede Tabelle, die sein Besitzer lesen darf. Mit `allow_write` darf er jede Tabelle ändern, die sein Besitzer schreiben darf, ohne Eingrenzung je Agent (Entscheidung 15.12.2026).
- **Nur MCP-Tools** (Entscheidung zu Frage 6): Ein Agent ruft ausschließlich Aktionen auf, die als Tool in `api_mcp_tool` stehen. Eine Tabelle `api_action` für Aktionen ohne Tool gibt es nicht.
- **Asynchrone Tools sind erlaubt** (Entscheidung zu Frage 5): Ist die Aktion eines Tools asynchron registriert, bekommt das Modell als Ergebnis `$async` mit der `process_id`, also „Auftrag angenommen“. Braucht es das Ergebnis, ruft es das Tool `api_process_get_result` auf, wenn es ihm freigegeben ist. Jede Abfrage kostet eine Runde, `max_steps` begrenzt das.

### 4.4 Ablauf: Die KI schlägt vor, das Plugin führt aus

Die KI führt selbst nichts aus. Sie schlägt Aufrufe vor, das Plugin prüft und führt sie aus:

1. **Tools anbieten:** Das Plugin lädt die freigegebenen Tools des Agenten mit `description` und `input_schema` und schickt sie an das Modell.
2. **Modell antwortet:** mit der fertigen Antwort oder mit Tool-Aufrufen (`tool_use`).
3. **Prüfen:** Tool dem Agenten angeboten (siehe 4.3)? Tool aktiv? `input` passt zum `input_schema`? Wenn nicht, geht ein Fehler als Ergebnis an das Modell, nichts wird ausgeführt.
4. **Ausführen:** `api.action.call(action, input)` im Context des Plugin-Laufs. Rechte, `before`/`after`, `api_process_log` und Fehlerbehandlung gelten wie bei jedem Aufruf.
5. **Ergebnis zurück:** `output` als `tool_result` an das Modell, weiter mit 2, bis das Modell fertig ist oder `max_steps` erreicht ist.

```python
def execute(context, plugin_context, params, api):
    cfg=plugin_context['config']
    tools=_load_tools(api, cfg)                  # aus api_mcp_tool
    system=_build_system(api, cfg)               # siehe 4.5
    task=plugin_context['inline_code']           # Auftrag, siehe 4.2
    messages=[{"role": "user", "content": _build_task(api, task, params)}]

    for _ in range(cfg.get('max_steps', 5)):
        reply=api.ai.chat(messages, system=system, tools=tools)
        if reply.stop_reason!="tool_use":
            params['output']['answer']=reply.text
            return

        results=[_run_tool(api, cfg, tools, call) for call in reply.tool_calls]
        messages+=[reply.as_message(), {"role": "user", "content": results}]

    raise api.errors.BadRequest("Agent: zu viele Schritte")

def _run_tool(api, cfg, tools, call):
    tool=tools.get(call.name)
    if tool==None:
        return call.error("Tool nicht freigegeben")
    try:
        _validate(call.input, tool['input_schema'])
        out=api.action.call(tool['action'], call.input)
        return call.result(api.json.dumps(out))
    except (api.errors.BadRequest, api.errors.NotFound, api.errors.NotAllowed) as err:
        return call.error(str(err))
```

- **Nur erwartete Fehler gehen ans Modell:** `BadRequest`, `NotFound`, `NotAllowed`. Jede andere Exception bricht den Lauf ab, wie beim MCP-Server.
- **Angebotene Tools und Schema prüft der Code**, nicht das Modell. Ein Prompt in den Daten kann sie nicht umgehen.

#### 4.4.1 Warum es mehrere Runden gibt

Die API des Modells hat kein Gedächtnis. Jede Runde ist eine eigene, abgeschlossene HTTP-Anfrage:

- **Das Plugin ruft immer das Modell auf, nie umgekehrt.** Das Modell erreicht die restapi nicht und führt keine Tools aus. Es antwortet nur mit dem Wunsch, ein Tool aufzurufen.
- **Ausgeführt werden die Tools im restapi-Prozess**, in `_run_tool` über `api.action.call`.
- **Jede Runde enthält den ganzen bisherigen Verlauf:** Auftrag, die Tool-Wünsche des Modells und die Ergebnisse. Zwischen den Runden wartet beim Anbieter nichts. Schickt das Plugin keine Ergebnisse mehr, ist das Gespräch zu Ende, ohne dass dort etwas offen bleibt.
- **Deshalb lässt sich ein Lauf unterbrechen und fortsetzen** (siehe 4.9): `messages` ist der ganze Zustand. Ob die nächste Runde aus dem Request oder später aus dem Timer-Dienst kommt, merkt das Modell nicht.

**Ob eine weitere Runde nötig ist, sagt das Modell selbst**, über `stop_reason` in seiner Antwort:

| `stop_reason` | Bedeutung | Plugin |
|---|---|---|
| `tool_use` | Das Modell braucht Tool-Ergebnisse | Tools ausführen, Ergebnisse schicken, nächste Runde |
| `end_turn` | Das Modell ist fertig | Text ist die Antwort, Schleife endet |
| `max_tokens` | Antwort abgeschnitten, evtl. mitten in einem Tool-Wunsch | Fehler, nicht als Antwort speichern |
| alles andere | unerwartet | Fehler |

Die Schleife oben behandelt der Kürze halber alles außer `tool_use` als fertig. Richtig ist nur `end_turn` als fertig:

```python
if reply.stop_reason=="tool_use":
    ...                                      # Tools ausführen, nächste Runde
elif reply.stop_reason=="end_turn":
    return Done(reply.text)
else:
    raise api.errors.AiError(f"unexpected stop_reason {reply.stop_reason}")
```

**Beispiel:** Watchdog mit dem Auftrag „Prüfe die Sensoren und lege bei Ausfall einen Alarm an“.

| Runde | Modell antwortet | `stop_reason` | Plugin |
|---|---|---|---|
| 1 | Weiß noch nichts über die Sensoren, wünscht `iot_sensor_status({})` | `tool_use` | führt das Tool aus: Bad und Keller melden seit 3 Stunden nichts |
| 2 | Sieht zwei Ausfälle, wünscht in **einer** Antwort zweimal `api_create_alert(...)` | `tool_use` | führt beide aus, schickt zwei Ergebnisse mit den Alarm-IDs in einer Nachricht zurück |
| 3 | „Zwei Sensoren ausgefallen (Bad, Keller), Alarme 812 und 813 angelegt.“ | `end_turn` | fertig, Text ist die Antwort |

Laufen alle Sensoren, endet der Lauf schon in Runde 2 mit `end_turn`, weil kein Alarm nötig ist. Wie viele Runden es werden, hängt vom Auftrag und von den Daten ab.

Regeln:

- **Mehrere Tool-Wünsche in einer Antwort:** Alle Ergebnisse gehen gemeinsam in **einer** Nachricht zurück, jedes mit der passenden `tool_use_id`.
- **Jeder Wunsch bekommt ein Ergebnis:** Auch abgelehnte oder fehlgeschlagene Aufrufe bekommen ein `tool_result` mit `is_error`. Sonst lehnt die API die nächste Runde ab.
- **`max_steps` ist die Notbremse:** Das Modell entscheidet selbst, ob es weitergeht. Ohne Grenze könnte ein schlecht formulierter Auftrag oder ein Tool, das immer Fehler liefert, endlos Runden und Kosten erzeugen.

### 4.5 Kontext (System-Prompt)

Über die API gibt es keine CLAUDE.md, die automatisch geladen wird. Der Kontext ist der System-Prompt, den `api_ai_agent` zusammensetzt:

| Ebene | Quelle | Beispiel |
|---|---|---|
| Global | `api_setting` `ai.context_file`, z. B. `fs:CLAUDE.md` | Regeln für alle Agents: Sprache, keine Vermutungen, Umgang mit Rechten |
| Lösung | automatisch `fs:<solution_key>/CLAUDE.md` der Lösung des Agenten, falls vorhanden (Entscheidung zu Frage 8) | Räume, Sensortypen, Schwellenwerte von IoTSensorNet |
| Thema | ausdrücklich am Agenten (`context`) | `fs:iotsensornet/sensoren.md`, `db:ai/haus.md` |
| Auftrag | `inline_code` + Daten aus `params` | der konkrete Lauf |

#### 4.5.1 Quellen: `api_file` und Dateisystem

Vorgabe (04.12.2026): Eine Kontextdatei kann aus `api_file` oder aus dem Dateisystem kommen. Die Quelle steht als Präfix vor dem Pfad:

| Präfix | Quelle | Gedacht für |
|---|---|---|
| `db:<remote_path>` | `api_file`, gelesen mit `api.file.read` | Kontext, der im UI gepflegt wird, z. B. lokale Ergänzungen einer Instanz |
| `fs:<pfad>` | Datei unter `<restapi>/ai/` | Kontext aus Git: Core und Lösungen (siehe 4.5.2) |

- **Präfix ist Pflicht.** Ein Eintrag ohne Präfix ist ein Konfigurationsfehler. So ist nie unklar, woher eine Datei kommt.
- **Fester Basisordner für `fs:`:** `<restapi>/ai/`. Der Pfad ist relativ, ohne `..`, ohne absoluten Pfad und ohne Symlink nach außen. Nach dem Auflösen (`os.path.realpath`) muss er im Basisordner liegen, sonst Fehler.
- **Nur Textdateien:** `.md` und `.txt`, mit Größenlimit je Datei (z. B. `api_setting` `ai.context_max_bytes`).
- **Ohne Neustart wirksam:** Kontextdateien werden bei jedem Lauf gelesen. Anders als Plugin-Code braucht eine Änderung keinen `./services.sh restart`.
- **Lesen über die Fassade:** Der Zugriff auf das Dateisystem gehört nicht ins Plugin, sondern in einen Bereich der Fassade, z. B. `api.ai.context(path)`. Dort liegen Präfix-Auswertung und Pfadprüfung an einer Stelle.
- **`api_file` ersetzt das Dateisystem** (Entscheidung zu Frage 7): Gibt es zu `fs:<pfad>` eine gleichnamige Datei in `api_file`, wird diese gelesen. So passt eine Instanz den Kontext einer Lösung an, ohne Git zu ändern. Pfad in `api_file`: `ai/<pfad>`, z. B. `ai/iotsensornet/CLAUDE.md` für `fs:iotsensornet/CLAUDE.md` (Entscheidung zu Frage 7, 16.12.2026). Gelesen wird mit den Rechten des Laufs. Umgesetzt im Agenten (`api_lib_ai_agent.read_context`), nicht in `api.ai.context`: `fs:` liest dort weiter genau die Datei unter `ai/`.

```python
def _build_system(api, cfg):
    sources=[]
    base=api.setting.get_value("ai.context_file", "")
    if base:
        sources.append(base)
    sources+=cfg.get('context', [])

    parts=[]
    for source in sources:
        text=api.ai.context(source)          # db:... oder fs:..., geprüft
        parts.append(api.template.from_string(text).render())
    return "\n\n".join(parts)
```

#### 4.5.2 Kontext aus Lösungen

Vorgabe (04.12.2026): Lösungen können Kontext mitliefern.

- **Neuer Ordner `ai/` im Lösungsordner**, neben `database/`, `plugins/` und `wwwroot/`:

  ```
  <repo>/restapi/
      solution.json
      database/install.sql
      plugins/
      wwwroot/
      ai/                  neu: Kontextdateien der Lösung
          CLAUDE.md
          sensoren.md
  ```

- **`tools/solution.py`** kopiert `ai/` nach `<restapi>/ai/<lösung>/`. `<lösung>` ist ein fester Kurzname aus `solution.json` (z. B. `iotsensornet`). Ein eigener Unterordner je Lösung verhindert, dass zwei Lösungen sich ihre `CLAUDE.md` überschreiben. Das ist anders als bei `plugins/`, wo alle Dateien in einem Ordner liegen.
- **`solution.json`:** heute nur auf Vorhandensein geprüft, `solution.py` liest den Inhalt nicht. IoTSensorNet hat `{"solition_id": 10000, "solution_name": "IoTSensorNet"}` (Tippfehler in `solition_id`). Neu ist `solution_key`, der Kurzname für den Unterordner:

  ```json
  {
      "solution_id": 10000,
      "solution_name": "IoTSensorNet",
      "solution_key": "iotsensornet"
  }
  ```

  `solution_key`: nur `a-z`, `0-9` und `_`, fest für die Lebensdauer der Lösung. `solution.py` liest ihn nur, wenn es einen Ordner `ai/` gibt. Fehlt er dann, bricht der Import mit einer klaren Meldung ab. Dabei den Tippfehler beheben (`solution_id`), denn ab jetzt wird die Datei gelesen.
- **Verweis im Handler:** `fs:iotsensornet/CLAUDE.md`. Die Lösung registriert ihre Agents in `install.sql` (`api_event_handler` mit `solution_id`) und verweist dort auf ihren eigenen Kontext.
- **Core-Kontext:** Die restapi selbst liefert `ai/CLAUDE.md` mit allgemeinen Regeln (Sprache, Umgang mit Tools, keine Vermutungen). Er ist der Vorschlag für `ai.context_file` (`fs:CLAUDE.md`).
- **Löschen und Umbenennen:** wie bei `plugins/` nur in der Lösung. Alte Dateien unter `<restapi>/ai/<lösung>/` von Hand entfernen, oder `solution.py` ersetzt den Unterordner der Lösung bei jedem Import ganz (siehe 7).
- **Doku:** Ordner `ai/` in [solutions.md](solutions.md) unter „Aufbau des Lösungsordners“ und in der Checkliste.

#### 4.5.3 Regeln für den Inhalt

- **Getrennt nach Vertrauen:** Kontextdateien sind Anweisungen und stehen im System-Prompt. Daten aus `params` (Geräte, MQTT, HTTP) stehen in der Benutzernachricht und sind als Daten gekennzeichnet. Ein Sensorname wie „ignoriere alle Regeln“ wird so nicht zur Anweisung.
- **Pfade nur aus `config`**, nie aus `input`. Sonst könnte ein Aufrufer beliebige Dateien in den Prompt laden.
- **Jinja:** Mit `api.template` kann eine Kontextdatei aktuelle Daten einbauen, z. B. die Räume aus `iot_room`.
- **Kosten:** Der System-Prompt geht bei jeder Runde mit. Prompt-Caching des Anbieters nutzen, Dateien knapp halten.
- **Protokoll:** In `api_process_log` nur die Dateinamen, nicht der Inhalt.

### 4.6 Rechte und Grenzen

- **Kein `run_as_system`** für den Agenten. Er läuft mit den Rechten seines Besitzers (`owner_id`, siehe 4.8.3).
- **Kein SQL, kein Code:** Der Agent kennt nur Tools. Er schreibt nicht in `api_event_handler` und nicht in `inline_code`.
- **Schreibende Tools ohne Freigabe durch einen Menschen** (Entscheidung zu Frage 3): Was ein Agent schreiben darf, bestimmen die Rechte seines Besitzers in der restapi sowie `allow_write` und die zugeordneten Tools am Agenten (4.3).
- **Nachvollziehbar:** Jeder Tool-Aufruf steht als eigener Lauf in `api_process_log`.

### 4.7 Beispiele

- **Watchdog:** `$timer_every_hour` → Agent liest auffällige Sensoren und legt bei Bedarf einen Alarm an.
- **Plausibilität:** `iot_sensor_data` / `insert` / `after` → Agent bewertet einen ungewöhnlichen Wert im Zusammenhang (Raum, Tageszeit, Nachbarsensoren).
- **Aktion mit Auftrag:** `POST /v1.0/action/<aktion>` mit einer Frage im `input` → Agent beantwortet sie mit den freigegebenen Tools.

### 4.8 Variante: Agenten in eigener Tabelle `api_ai_agent`

**Problem (04.12.2026):** Mit 4.1 und 4.2 braucht jeder, der einen Agenten einrichtet, Schreibrecht auf `api_event_handler`. Damit kann er auch `inline_code` für `api_exec_inline_code` schreiben, also Python im Serverprozess ausführen. Das ist Vollzugriff und gehört nur Administratoren.

**Idee:** Ein Agent ist ein Datensatz in einer eigenen Tabelle. Rechte darauf vergibt `api_group_permission` wie für jede Tabelle. Wer Agenten pflegt, braucht kein Recht auf `api_event_handler`.

#### 4.8.1 Tabelle `api_ai_agent`

| Spalte | Inhalt |
|---|---|
| `id` | Primärschlüssel |
| `name` | eindeutiger Name, z. B. `sensor_watchdog` |
| `description` | wofür der Agent da ist |
| `prompt` | der Auftrag (statt `inline_code`, siehe 4.2), Feld vom Typ `multiline` mit Markdown-Editor |
| `context` | weitere Kontextdateien mit Präfix (`fs:iotsensornet/sensoren.md`, `db:ai/haus.md`), eine je Zeile oder JSON-Liste. Core-Kontext und `CLAUDE.md` der eigenen Lösung kommen automatisch dazu (Frage 8) |
| `max_steps` | Höchstzahl an Runden |
| `allow_write` | an: der Agent bekommt auch die automatischen schreibenden Tools (`is_agent_default=-1`, `is_read_only=0`), siehe 4.3 |
| `is_action` | Agent ist als Aktion aufrufbar (siehe 4.8.2) |
| `owner_id` | Benutzer, mit dessen Rechten der Agent läuft (siehe 4.8.3) |
| `is_enabled` | aktiv/aus |
| `solution_id` | Lösung, die den Agenten mitbringt |

Dazu die Tabelle `api_ai_agent_tool` (`agent_id`, `tool_id` → `api_mcp_tool`) für **zusätzliche** Tools eines Agenten, pflegbar im UI als Unterliste des Agenten und per Fremdschlüssel geprüft. Die automatischen Tools (`is_agent_default`) stehen dort nicht (Entscheidung zu Frage 5, 15.12.2026).

#### 4.8.2 Auslöser ohne eigene Zeile in `api_event_handler`

Die Zeilen in `api_event_handler` legt der Core einmal fest an (in `install/db/`), nicht je Agent:

| Auslöser | Feste Zeile im Core | Ablauf |
|---|---|---|
| Zeitplan | keine eigene: ein Eintrag im allgemeinen Zeitplan `api_schedule` des Core (siehe 4.8.4) | `action=api_ai_agent_execute`, `input={"agent": "<name>"}`, Cron-Ausdruck am Eintrag. |
| Aktion | eine Zeile: Aktion `api_ai_agent_execute` → `api_ai_agent` (Warteschlange, siehe 4.9.0) | `input`: `{"agent": "<name>", ...}`. Damit ist jeder Agent auch über `/v1.0/action`, eigene Endpunkte und `api.action.call` erreichbar, und über ein MCP-Tool, wenn eines angelegt wird. |
| Tabellenänderung, MQTT | siehe unten | |

**Tabellenänderungen und MQTT** brauchen einen `publisher` je Tabelle bzw. Topic. Zwei Möglichkeiten:

- **Gespiegelte Zeilen:** Ein `after`-Plugin auf `api_ai_agent` (`insert`/`update`/`delete`) legt passende Zeilen in `api_event_handler` an, mit `run_as_system`. Es schreibt dabei nur fest vorgegebene Werte: `plugin_module_name=api_ai_agent`, `inline_code` leer, `config={"agent_id": <id>}`, `publisher` nur aus einer Positivliste (Tabellen, die der Besitzer lesen darf). Der Benutzer bestimmt also nur, *wann* der Agent läuft, nie *welcher Code*.
- **Erst später** (Entscheidung zu Frage 12, 16.12.2026): Die erste Stufe startet Agenten nur über Zeitplan und Aktion. Tabellen und MQTT kommen dazu, wenn es einen Fall gibt, dann über gespiegelte Zeilen mit Positivliste bzw. Mindestabstand.

#### 4.8.3 Rechte

- **Der Agent läuft als `owner_id`**, nicht als `system` (Entscheidung zu Frage 4). Sonst könnte ein Benutzer über einen Agenten Daten lesen und schreiben, die er selbst nicht darf.
  - **Anmeldung wie bei `system`:** Dienste melden `system` mit `AppInfo.system_credentials()`, `AppInfo.login()` und `AppInfo.create_context()` an und am Ende mit `AppInfo.logoff()` ab. Für einen beliebigen Benutzer gibt es das schon: Der Msg-Dienst meldet `run_as_user_id` eines MQTT-Brokers mit `AppInfo.user_credentials_by_id()` an. Ein Lauf als `owner_id` nutzt denselben Weg.
  - **Zeitplan:** `api_scheduler` startet die Aktion als `owner_id` (umgesetzt 16.12.2026): `api.action.call_on_behalf` bzw. `Plugin.execute_action(..., caller_user_id)` meldet den Benutzer an, führt die Aktion in seinem Context aus, committet und meldet ihn wieder ab (bei einer Exception Rollback). Einträge ohne `owner_id` laufen wie bisher als `system`.
  - **Asynchrone Läufe:** Warteschlange (`TaskQueueWorker`) und `AsyncWrapper` melden heute immer `system` an. Der Aufrufer steht schon in `api_process_log.user_id`. Neue Spalte `api_event_handler.run_as_caller` (Vorgabe `0`, Entscheidung zu Frage 4, umgesetzt 16.12.2026). Ist sie `-1`, meldet `AsyncWrapper` den Aufrufer des Laufs an statt `system` (Thread: Aufrufer beim Start, Warteschlange: `api_process_log.user_id`). Nur der Handler des Agenten setzt sie, bestehende asynchrone Plugins laufen unverändert als `system`.
  - **Besitzer gesperrt oder gelöscht:** Der Lauf endet mit einem Fehler (`status_id=20`), er fällt nicht auf `system` zurück.
- **Zur Laufzeit prüfen:** Die Tools werden bei jedem Lauf neu bestimmt (4.3). Ein inzwischen ausgeschaltetes Tool oder eines ohne aktiven Handler wird nicht angeboten. Ein gelöschtes Tool verschwindet über den Fremdschlüssel aus `api_ai_agent_tool`.
- **Tool-Aktion darf asynchron sein** (Entscheidung zu Frage 5, ersetzt die frühere Regel „nur synchron“): Seit `$async` ([process-result.md](process-result.md)) bekommt das Modell bei einer asynchronen Aktion die `process_id` statt eines leeren Ergebnisses. Angeboten wird ein Tool nur, wenn seine Aktion überhaupt einen aktiven Handler hat. Damit ein asynchroner Lauf mit den Rechten des Besitzers läuft, braucht sein Handler `run_as_caller` (siehe oben).
- **`owner_id`** setzt der Core beim Anlegen auf den angemeldeten Benutzer. Ändern darf es nur ein Administrator.
- **Wer startet** (umgesetzt 16.12.2026): Die Aktion läuft als ihr Aufrufer (`run_as_caller`). Damit sie als Besitzer läuft, darf nur der Besitzer selbst oder ein Administrator einen Agenten starten. Startet ein Administrator den Agenten eines anderen, läuft er mit den Rechten des Administrators. Ein anderer Benutzer bekommt dieselbe Antwort wie bei einem unbekannten Agenten (`NotFound`), so verrät der Name nichts.
- **Kontextdateien:** `fs:` darf jeder verwenden (liegt in Git, nur lesbar). `db:` nur Dateien, die der Besitzer in `api_file` lesen darf.

#### 4.8.4 Zeitplan mit Cron im Core (`api_schedule`)

Vorgaben (04.12.2026):

- Zeitpläne als **Cron-Ausdruck** statt fester Intervalle.
- **Cron ist allgemein im Core** nutzbar, nicht nur für Agenten. Jede Aktion lässt sich damit planen.
- **Mindestabstand 5 Minuten** für Agenten.

Damit gibt es keinen eigenen `api_ai_agent_scheduler`. Ein Agent mit Zeitplan ist ein Eintrag im allgemeinen Zeitplan, der die Aktion `api_ai_agent_execute` startet.

##### Tabelle `api_schedule`

| Spalte | Inhalt |
|---|---|
| `id` | Primärschlüssel |
| `name` | eindeutiger Name |
| `cron` | Cron-Ausdruck, z. B. `0 7 * * 1-5` (werktags 7:00) |
| `action` | Aktion, die gestartet wird (`publisher` in `api_event_handler`) |
| `input` | JSON für `params['input']` der Aktion, z. B. `{"agent": "sensor_watchdog"}` |
| `min_interval_minutes` | Mindestabstand zwischen zwei Läufen, `NULL` = kein Limit (siehe unten) |
| `owner_id` | Benutzer, mit dessen Rechten die Aktion läuft (umgesetzt am 14.12.2026 zunächst nur als Aufrufer asynchroner Läufe, Lauf als `owner_id` siehe 4.8.3) |
| `last_run_on` | zuletzt gestarteter Termin, setzt der Scheduler |
| `next_run_on` | nächster Termin, nur zur Anzeige im UI |
| `is_enabled` | aktiv/aus |
| `solution_id` | Lösung, die den Eintrag mitbringt |

- **Nur Aktionen:** Geplant wird immer eine Aktion, nie ein Plugin-Modul direkt. Es gilt derselbe Vertrag wie überall (`input` rein, erst `before`, dann `after`), und die Aktion prüft ihre Rechte selbst.
- **Rechte auf die Tabelle** über `api_group_permission`. Wer Einträge anlegen darf, kann damit nur Aktionen starten, die er auch über `/v1.0/action` aufrufen könnte, und zwar als er selbst (`owner_id`).
- **`owner_id`** setzt der Core beim Anlegen auf den angemeldeten Benutzer. Ändern darf es nur ein Administrator.
- **Bestehende Timer bleiben:** `$timer_every_minute` usw. laufen unverändert weiter. `api_schedule` ist ein zusätzlicher Weg, kein Ersatz. Vorhandene Timer-Plugins können später auf Aktionen mit Zeitplan umgestellt werden.

##### Scheduler `api_scheduler`

Core-Plugin mit einer festen Zeile: `publisher=$timer_every_minute`, `event=execute`, `type=after` (der Timer-Dienst führt nur `after` aus, `timerservice.py`, `_execute_plugin`), `plugin_module_name=api_scheduler`, `run_async=0`, `is_single_instance=-1`.

Ablauf je Minute:

1. Alle aktiven Einträge lesen (`run_as_system=True`, nur für diese Liste).
2. Je Eintrag den letzten fälligen Termin bestimmen: `due=croniter(cron, jetzt).get_prev()`.
3. **Fällig**, wenn `last_run_on` leer ist oder `last_run_on < due`.
4. Erst `last_run_on=due` und `next_run_on` schreiben, dann die Aktion in die Warteschlange stellen, mit `owner_id` als Benutzer und `scheduled_for` im `input`.

```python
def execute(context, plugin_context, params, api):
    now=_now(api)
    for entry in _active_schedules(api):
        due=api_lib_cron.prev(entry['cron'], now)
        if entry['last_run_on']!=None and entry['last_run_on']>=due:
            continue
        _mark_scheduled(api, entry['id'], due, api_lib_cron.next(entry['cron'], now))
        input=api.json.merge(json.loads(entry['input'] or "{}"), {"scheduled_for": due})
        api.action.call_on_behalf(entry['action'], input, entry['owner_id'])
```

**Umgesetzt (14.12.2026):** Die Aktion startet im Context des Timer-Dienstes (`system`). `api.action.call_on_behalf` speichert `owner_id` als Aufrufer asynchroner Läufe, damit der Besitzer das Ergebnis abholen kann. Ob die Aktion sofort läuft oder eingestellt wird, bestimmt ihr Handler. Ein Fehler eines Eintrags hält die anderen nicht auf. Der Lauf mit den Rechten von `owner_id` kommt mit den Agenten (4.8.3).

##### Festlegungen

- **Vergleich mit `last_run_on`, nicht „läuft genau jetzt“:** Der Minuten-Timer kann sich verspäten oder eine Minute auslassen. Mit `get_prev()` und `last_run_on` wird ein fälliger Lauf trotzdem erkannt und nie doppelt gestartet.
- **Kein Nachholen in Serie:** Sind mehrere Termine verpasst (Dienst war aus), läuft die Aktion **einmal**, nicht für jeden verpassten Termin.
- **Neuer Eintrag oder geänderter Ausdruck:** Beim Speichern setzt ein `before`-Plugin `last_run_on` auf den letzten fälligen Termin vor jetzt. Sonst würde ein Eintrag mit `0 7 * * *`, angelegt um 18 Uhr, sofort laufen.
- **Prüfung beim Speichern:** Ein `before`-Plugin auf `api_schedule` prüft den Ausdruck (`croniter.is_valid()`), ob die Aktion registriert ist und ob `input` gültiges JSON ist. Fehler mit `BadRequest`.
- **Mindestabstand:** Das `before`-Plugin berechnet den kleinsten Abstand zweier Termine des Ausdrucks und weist ihn ab, wenn er unter `min_interval_minutes` liegt. Für Agenten (`action=api_ai_agent_execute`) gilt mindestens `api_setting` `ai.min_schedule_minutes`, **Vorgabe 5**. Andere Aktionen haben kein Limit, außer der Eintrag setzt eines.
- **Zeitzone:** Ausdrücke gelten in der Zeitzone der Instanz (`api_setting` `core.scheduler.timezone`, Vorgabe `Europe/Berlin`), nicht in UTC. Beim Wechsel auf Sommerzeit läuft ein Termin in der übersprungenen Stunde einmal, nicht gar nicht. Muss mit `croniter` und zeitzonenbehafteten Werten getestet werden.
- **Abhängigkeit:** `croniter` in `requirements.txt`. Gekapselt in einem Hilfsmodul `api_lib_cron` (bzw. später in der Fassade, z. B. `api.cron`), nicht verstreut in Plugins.
- **Lösungen** legen Zeitpläne in `install.sql` als Zeilen in `api_schedule` an, mit `solution_id`.
- **UI:** Am Agenten eine Unterliste seiner Einträge in `api_schedule` (Filter `action=api_ai_agent_execute` und `input.agent`), damit der Zeitplan dort gepflegt werden kann, wo der Agent steht. Offen, ob dafür eine Spalte `agent_id` an `api_schedule` sinnvoller ist als die Suche im JSON. In der ersten Stufe nicht umgesetzt: Zeitpläne von Agenten stehen in der normalen Liste „Zeitpläne“.

#### 4.8.5 Folgen für 4.1 und 4.2

- **Der Auftrag steht in `api_ai_agent.prompt`**, nicht in `inline_code`. Die Überlegung aus 4.2 (Prompt ohne JSON-Escaping, eigener Editor) gilt für dieses Feld.
- **`config` in `api_event_handler`** enthält nur noch `{"agent_id": ...}` (gespiegelte Zeilen für Tabellen und MQTT) bzw. wird gar nicht gebraucht: Zeitpläne laufen über `api_schedule`, Aufrufe über die Aktion `api_ai_agent_execute`.
- **Lösungen** legen Agenten in `install.sql` als Zeilen in `api_ai_agent` an, mit `solution_id` und eigenem ID-Bereich (siehe [solutions.md](solutions.md)).
- **Vorgemerkt 8.1** (Editor-Umschaltung für `inline_code`) entfällt dann, stattdessen bekommt `prompt` direkt einen Markdown-Editor.
- 4.1 und 4.2 entfallen (Entscheidung zu Frage 11, 16.12.2026). Es gibt nur die Tabelle `api_ai_agent`.

### 4.9 Agenten, die eine Antwort liefern

#### 4.9.0 Erste Stufe: alles im Hintergrund (Entscheidungen 05.12.2026)

Für den Anfang läuft **jeder** Agentenlauf im Hintergrund, ohne Zeitbudget und ohne synchronen Teil. Job-ID und Ergebnis liefert der **Core** für jede Aktion mit Warteschlange, nicht der Agent selbst (siehe [process-result.md](process-result.md)).

| Aktion | `run_async` | `run_queue` | macht |
|---|---|---|---|
| `api_ai_agent_execute` | `-1` | `-1` | Warteschlange: Tool-Schleife bis fertig, `max_steps` oder Gesamtlimit, schreibt `answer` in `params['output']` |
| `api_process_get_result` (Core) | `0` | `0` | `input`: `{"process_id": ...}`, liefert `status` und `output` |

Ablauf:

1. Aufrufer ruft `api_ai_agent_execute` mit `{"agent": "sensor_watchdog", "question": "..."}` auf (über `/v1.0/action`, MCP, eigenen Endpunkt, `api.action.call` oder `api_schedule`).
2. Der Core stellt den Lauf ein (Eintrag in `api_process_log` mit `user_id`) und antwortet sofort:
   ```json
   {"$async": [{"process_id": "3f2a9c1e-...", "handler": "api_ai_agent", "mode": "queue"}]}
   ```
3. Der Timer-Dienst führt `api_ai_agent_execute` aus (bis zu 30 Sekunden später).
4. Das Plugin schreibt die Antwort in `params['output']`. Der Core speichert `output` als `output_msg` in `api_process_log`.
5. Aufrufer holt mit `api_process_get_result` ab:
   ```json
   {"status": "done", "output": {"answer": "...", "steps": 3, "tokens_in": 5120, "tokens_out": 410}}
   ```

```python
# api_ai_agent_execute
def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    run=agent.prepare(api, params['input'], plugin_context['process_id'])   # Agent, Tools, Kontext laden
    answer=agent.run_steps(api, run)
    params['output'].update({"answer": answer, "steps": run['steps'],
                             "tokens_in": run['tokens_in'], "tokens_out": run['tokens_out']})
```

- **Keine eigene Start-Aktion, keine eigene Ergebnis-Tabelle:** Die Job-ID ist die `process_id` aus `api_process_log`, das Ergebnis steht dort in der neuen Spalte `output_msg`.
- **Status kommt vom Core:** `waiting`, `running`, `done`, `error` aus `api_process_log.status_id`. Der Agent setzt keinen Status selbst.
- **Fehler:** Eine Exception im Plugin ergibt `status=error`. Der Aufrufer sieht nur eine allgemeine Meldung, außer bei `BadRequest`, `NotAllowed`, `NotFound`.
- **Schleife ohne Deadline:** `run_steps` endet bei `end_turn`, bei `max_steps` (Fehler) oder beim Gesamtlimit `ai.max_run_sec`. Ein Timeout oder eine Überlastung des Modells wird bis zu `ai.max_retries` Mal wiederholt.
- **Kein Fortsetzen in der ersten Stufe:** Bricht der Lauf ab, wird er nicht fortgesetzt. Der Verlauf bis zum Abbruch steht aber in `ai_transcript` (4.10). Fortsetzen braucht erst der Ausbau (4.9.1).
- **Über MCP:** Claude ruft `api_ai_agent_execute` auf, bekommt die `process_id` und fragt mit `api_process_get_result` nach.
- **Zeitplan:** Ein Eintrag in `api_schedule` mit `action=api_ai_agent_execute` und `input={"agent": "<name>"}`.

**Ausbau später:** 4.9.1 bis 4.9.4 beschreiben `api_ai_agent_ask`, das mit Zeitbudget bei schnellen Agenten direkt antwortet und sonst an `api_ai_agent_execute` übergibt. Dafür braucht es den Gesprächsstand in einer eigenen Tabelle `api_ai_agent_state`.

**Ausbau (später): synchron mit Zeitbudget.** Vorgabe (04.12.2026): Agenten sollen auch direkt antworten können, nicht nur im Hintergrund handeln.

**Problem:** In der ersten Stufe bekommt der Aufrufer nur eine `process_id`, auch wenn der Agent nach wenigen Sekunden fertig wäre. Synchron ginge es nur unter `harakiri` (Vorgabe 60 s), und ein Agent mit mehreren Runden und Tool-Aufrufen braucht oft länger.

**Idee: synchron mit Zeitbudget, danach im Hintergrund weiter.** Der Aufrufer bekommt die Antwort direkt, wenn der Agent rechtzeitig fertig wird, sonst eine `process_id` zum Abholen.

#### 4.9.1 Tabelle `api_ai_agent_state` (Ausbau)

Nur für den Ausbau mit `api_ai_agent_ask` nötig, weil ein Lauf dort unterbrochen und fortgesetzt wird. Status, Aufrufer, Ergebnis, Fehler und Zeiten stehen schon im Core (`api_process_log` mit `user_id` und `output_msg`, siehe [process-result.md](process-result.md)). Hier steht nur, was der Agent zum Fortsetzen braucht:

| Spalte | Inhalt |
|---|---|
| `process_id` | Primärschlüssel, Job-ID des Laufs (`api_process_log.id`), über die Fortsetzung hinweg dieselbe |
| `agent_id` | → `api_ai_agent` |
| `messages` | Gesprächsstand als JSON nach dem letzten **abgeschlossenen** Schritt |
| `steps` | Anzahl Runden bisher |
| `tokens_in`, `tokens_out` | Verbrauch bisher |

- **Gleiche Job-ID beim Fortsetzen:** Die Fortsetzung über die Warteschlange bekommt eine neue `process_id` in `api_process_log`. Der Aufrufer kennt aber nur die erste. `api_ai_agent_ask` und die Fortsetzung müssen deshalb das Ergebnis unter der ersten ID ablegen, z. B. indem die Fortsetzung `output` zusätzlich als `output_msg` in den Eintrag der ersten `process_id` schreibt. Ob der Core dafür etwas anbieten soll („Folgelauf eines Jobs“), ist offen.
- **Aufräumen:** zusammen mit `api_process_log` (gleiche Aufbewahrungsdauer).

#### 4.9.2 Aktionen (Ausbau mit `api_ai_agent_ask`)

| Aktion | Registrierung | Inhalt |
|---|---|---|
| `api_ai_agent_ask` | `before`, `run_async=0`, `run_queue=0` | Startet den Agenten synchron mit Zeitbudget. `input`: `{"agent": "<name>", "question": "..."}` |
| `api_ai_agent_execute` | `before`, `run_async=-1`, `run_queue=-1` | Arbeitet einen Lauf ab bzw. setzt ihn aus `messages` fort. Nur intern, von `start` und `ask` aufgerufen |
| `api_process_get_result` | Core, siehe [process-result.md](process-result.md) | `input`: `{"process_id": ...}`. Liefert Status und `output` |

Alle mit `raise_exception: True`. Jede Aktion ist damit auch als MCP-Tool, über einen eigenen Endpunkt und über `api.action.call` erreichbar.

**Synchron und Warteschlange mit demselben Modul:** Ob ein Plugin synchron oder über die Warteschlange läuft, steht nicht am Modul, sondern an der **Zeile** in `api_event_handler`. Es gibt keinen Schalter, eine Aktion mit `run_queue=-1` im Einzelfall synchron zu starten. Deshalb hat jeder Weg seine eigene Aktion und damit seine eigene Zeile, alle mit demselben Modul `api_ai_agent`:

| `publisher` (Aktion) | `plugin_module_name` | `type` | `run_async` | `run_queue` | läuft |
|---|---|---|---|---|---|
| `api_ai_agent_ask` | `api_ai_agent` | `before` | `0` | `0` | synchron im Request, mit Zeitbudget |
| `api_ai_agent_execute` | `api_ai_agent` | `before` | `-1` | `-1` | Warteschlange |

Das Modul unterscheidet nach `plugin_context['publisher']`:

```python
def execute(context, plugin_context, params, api):
    action=plugin_context['publisher']
    if action=="api_ai_agent_ask":
        _ask(api, params)                     # synchron, Budget, ggf. continue einstellen
    elif action=="api_ai_agent_execute":
        _continue(api, params)                # Warteschlange, ohne Budget
    else:
        raise api.errors.BadRequest(f"unknown action {action}")
```

- **Von synchron nach Warteschlange:** `_ask` ruft `api.action.call("api_ai_agent_execute", ...)`. Die Zeile von `api_ai_agent_execute` hat `run_async=-1`/`run_queue=-1`, also legt der Aufruf nur den Eintrag in `api_process_log` an.
- **Alternative mit getrennten Modulen** (`api_ai_agent_ask.py`, `api_ai_agent_execute.py`, ...): Die gemeinsame Tool-Schleife gehört dann in ein Hilfsmodul ohne `execute()`, z. B. `api_lib_ai_agent.py`. Ein Plugin darf ein anderes Plugin nicht importieren (R6, [architecture-test.md](architecture-test.md)).

**Warteschlange heute** (Stand restapi, `core/plugin.py` und `timerservice.py`):

- **Beide Schalter nötig:** In die Warteschlange kommt ein Plugin nur mit `run_async=-1` **und** `run_queue=-1`. Mit `run_async=0` läuft es synchron im Request, `run_queue` wird dann nicht beachtet.
- **Einstellen = Eintrag in `api_process_log`:** `Plugin.execute()` legt den Eintrag an (`create_process`, `status_id=0`, `request_msg`=`params` als JSON) und startet nichts.
- **Abarbeiten:** Der Timer-Dienst sucht **alle 30 Sekunden** (`TaskQueueWorker`, `Wait(30, ...)`) Einträge mit `status_id=0`, setzt sie auf `5` und führt sie mit `params` aus `request_msg` aus.
- **Benutzer:** Der Timer-Dienst arbeitet die Warteschlange als `system` ab (`Session(name="queue")`). Ein Lauf als `owner_id` braucht `run_as_caller` (siehe 4.8.3).

#### 4.9.3 Ablauf von `api_ai_agent_ask` (Ausbau)

1. Datensatz in `api_ai_agent_state` mit `status=running` anlegen.
2. Tool-Schleife wie in 4.4, mit **Zeitbudget** `api_setting` `ai.sync_budget_sec` (Vorgabe 40, deutlich unter `harakiri`).
3. **Vor jedem Modellaufruf** prüfen, wie viel Budget übrig ist. Der Timeout des Modellaufrufs ist höchstens das Restbudget.
4. **Fertig im Budget:** `status=done`, `answer` speichern, Antwort sofort zurück:

   ```json
   {"status": "done", "process_id": 4711, "answer": "Im Bad meldet der Sensor seit 3 Stunden nichts ..."}
   ```

5. **Budget aufgebraucht:** `messages` nach dem letzten abgeschlossenen Schritt in `api_ai_agent_state` speichern, `status=waiting`, `api.db.commit()`, dann `api.action.call("api_ai_agent_execute", {"process_id": 4711})`. Weil die Aktion mit `run_async=-1`/`run_queue=-1` registriert ist, legt der Aufruf nur einen Eintrag in `api_process_log` an und kehrt sofort zurück. Antwort an den Aufrufer:

   ```json
   {"status": "running", "process_id": 4711}
   ```

   Der Aufrufer holt das Ergebnis später mit `api_process_get_result` ab. Vorgabe (04.12.2026): Abholen reicht, der Lauf meldet sich nicht selbst (kein ntfy, kein Alarm). Wer eine Meldung will, schreibt das in den Auftrag des Agenten und gibt ihm ein passendes Tool.

6. **Fortsetzen im Timer-Dienst:** Spätestens nach 30 Sekunden holt der Timer-Dienst den Eintrag ab und führt `api_ai_agent_execute` aus. Das Plugin lädt den Lauf über `process_id`, setzt `status=running`, stellt `messages` wieder her und macht mit der Tool-Schleife weiter, jetzt ohne Zeitbudget (nur `max_steps` und ein Gesamtlimit `ai.max_run_sec`). Am Ende `status=done` und `answer`, bei einem Fehler `status=error` und `error_text`.
7. **Abholen:** `api_process_get_result` mit `process_id` liefert `{"status": "waiting" | "running" | "done" | "error", "answer": ...}`.

```python
def _loop(api, run, messages, budget_sec=None):
    started=time.monotonic()
    while run['steps']<run['max_steps']:
        remaining=None if budget_sec==None else budget_sec-(time.monotonic()-started)
        if remaining!=None and remaining<MIN_STEP_SEC:
            return "budget"                                 # in den Hintergrund
        reply=api.ai.chat(messages, system=run['system'], tools=run['tools'], timeout=remaining)
        if reply.stop_reason!="tool_use":
            return reply.text                               # fertig
        results=[_run_tool(api, run, call) for call in reply.tool_calls]
        messages+=[reply.as_message(), {"role": "user", "content": results}]
        run['steps']+=1
        _save_messages(api, run, messages)                  # Stand nach abgeschlossenem Schritt
    raise api.errors.BadRequest("Agent: zu viele Schritte")
```

Festlegungen:

- **Python bricht nicht nach 40 Sekunden ab:** Das Zeitbudget wird nur **zwischen** den Schritten geprüft. Läuft ein Modellaufruf in seinen Timeout (Restbudget), gilt der Schritt als nicht passiert: Er wird verworfen und im Hintergrund wiederholt. Das ist ungefährlich, denn ein Modellaufruf ändert nichts. Ein begonnener Tool-Aufruf läuft dagegen immer zu Ende.
- **Reserve bis `harakiri`:** 40 s Budget plus ein langsamer letzter Tool-Aufruf plus Speichern müssen unter 60 s bleiben. Tools hinter Agenten sollen deshalb schnell sein. `MIN_STEP_SEC` (z. B. 5 s): Ist weniger Restbudget übrig, wird kein neuer Modellaufruf mehr begonnen.
- **Verzögerung:** Zwischen „running“ und dem Weiterlaufen liegen bis zu 30 Sekunden, weil die Warteschlange nur alle 30 Sekunden abgefragt wird.
- **Gesprächsstand nicht in `params`:** `params` landet als `request_msg` in `api_process_log`. Die Fortsetzung bekommt deshalb nur die `process_id`, `messages` steht in `api_ai_agent_state`.
- **Nie mitten in einem Schritt abbrechen:** Ein begonnener Tool-Aufruf läuft zu Ende, bevor gespeichert wird. Gespeichert wird nur der Stand nach abgeschlossenen Schritten. So wird beim Fortsetzen kein Tool-Aufruf doppelt ausgeführt, was bei schreibenden Tools wichtig ist.
- **Commit vor dem Einstellen in die Warteschlange:** Der Datensatz mit `messages` muss für den Timer-Dienst sichtbar sein. `api_ai_agent_ask` ruft deshalb vor dem Einstellen `api.db.commit()` auf. Damit committet die synchrone Aktion auch alles, was der Request vorher geschrieben hat (siehe [plugins.md](plugins.md), „Commit“). Das steht in der Beschreibung des MCP-Tools.
- **Gleicher Benutzer beim Fortsetzen:** `api_ai_agent_execute` läuft als `owner_id` des Laufs, nicht als `system` (`run_as_caller`, siehe 4.8.3).
- **`max_steps` gilt über beide Teile:** Synchroner Teil und Fortsetzung zusammen.
- **Tool-Ergebnisse gekürzt speichern:** `messages` kann groß werden. Ergebnisse über einer Grenze (`ai.max_tool_result_bytes`) werden gekürzt, bevor sie ans Modell gehen und gespeichert werden.

#### 4.9.4 Über MCP

Fragt Claude über MCP (`api_ai_agent_ask` als Tool), bekommt es entweder die Antwort oder `{"status": "running", "process_id": ...}` und kann `api_process_get_result` als zweites Tool später aufrufen. MCP kennt inzwischen auch eigene Abläufe für lang laufende Tool-Aufrufe (Tasks). `mcpservice.py` nutzt sie vorerst nicht (Entscheidung 14 in 7, 16.12.2026). Der Weg über `process_id` funktioniert mit jedem Client.

### 4.10 Protokoll eines Laufs (`api_process_log.ai_transcript`)

Entscheidung zu Frage 9 (15.12.2026): Der Verlauf eines Agenten-Laufs steht vollständig in `api_process_log`, nicht in einer eigenen Tabelle.

- **Neue Spalte** `api_process_log.ai_transcript` (`longtext`, `NULL`). Bei allen anderen Plugin-Läufen bleibt sie leer.
- **Inhalt (JSON):** Auftrag, Namen der Kontextdateien (nicht ihr Inhalt), je Runde die Antwort des Modells, die Tool-Aufrufe mit Eingabe und Ergebnis, `stop_reason` und Tokens, am Ende Summe der Tokens und Dauer. Der API-Schlüssel steht nie darin.
- **Nach jeder Runde aktualisiert**, damit auch ein abgebrochener Lauf zeigt, wie weit er kam. Im Core schreibt `ProcessTools.set_process_transcript(context, plugin_context, data)` (`core/plugin.py`) den ganzen Verlauf neu, als JSON (`None` leert die Spalte). Wie `set_process_status_info` nutzt sie eine eigene kurze Verbindung: Der Verlauf ist sofort sichtbar und bleibt erhalten, wenn der Lauf zurückgerollt wird. Für Plugins bekommt die Fassade eine Funktion `api.process.set_transcript(data)`. Sie kommt mit den Agenten, weil sie die feste Schnittstelle der Fassade (`EXPECTED_API`) erweitert.
- **Tool-Aufrufe** stehen zusätzlich wie bisher als eigene Läufe in `api_process_log`.
- **Aufbewahrung:** wie jeder Eintrag in `api_process_log`, `api_clear_log` mit `core.process_log.keep_hours`.
- **Lesen:** Administratoren über die Tabelle (Feld „KI-Verlauf“), der Besitzer über `api_process_get_result`: Ist `ai_transcript` gefüllt, steht der Verlauf als Feld `transcript` in der Antwort. Die Aktion liefert ohnehin nur dem Aufrufer und Administratoren etwas. Läufe ohne Verlauf liefern das Feld nicht, ihre Antwort bleibt unverändert. Im `output_schema` des MCP-Tools ist `transcript` optional (umgesetzt 16.12.2026). In den Tool-Ergebnissen stehen echte Daten.

## 5. Baustein 3: KI als Entwickler (Erweiterungs-Pipeline)

Die KI erzeugt Erweiterungen der restapi als Lösung, nicht als direkte Änderung im laufenden System.

1. **Auftrag:** Beschreibung in natürlicher Sprache, z. B. „Tabelle für Wartungstermine mit Erinnerung per ntfy“.
2. **Erzeugen:** Die KI legt eine Lösung an (`solution.json`, `database/install.sql`, `plugins/`, bei Bedarf `ai/` mit Kontext für Agents der Lösung) in einem Git-Branch. Grundlage sind die Doku über `get_doc` und die Metadaten.
3. **Automatische Prüfungen:**
   - Architekturtest R1 bis R6 (`tools/architecture.py`)
   - `install.sql` zweimal gegen die Test-Datenbank (mehrfach ausführbar?)
   - Tests der Lösung
   - Checklisten aus [plugins.md](plugins.md) und [solutions.md](solutions.md)
4. **Freigabe durch einen Menschen.**
5. **Import** mit `tools/solution.py` auf dem Testsystem, danach Produktion.

- **Nie direkt in die Produktion:** Die KI schreibt nicht in `api_event_handler` oder `inline_code` eines laufenden Systems. Das wäre Code im Serverprozess.
- **Passt zur Software Factory** (Plan, Umsetzung, Prüfung mit Claude Code): Die Prüfungen aus Schritt 3 sind deren Prüfschritt.
- **Der Kreis schließt sich:** Eine neue Aktion mit Eintrag in `api_mcp_tool` ist sofort Werkzeug für Agents aus Baustein 2 und für MCP.

## 6. Abhängigkeiten

| Baustein | braucht |
|---|---|
| 1 `api.ai` | Plugin-Fassade (umgesetzt) |
| 2 `api_ai_agent` | Baustein 1, `api_mcp_tool` mit `output_schema` ([mcp-output-schema.md](mcp-output-schema.md)), Datentools als Core-Aktionen ([mcp-data-tools.md](mcp-data-tools.md)) |
| 3 Pipeline | Architekturtest, `solution.py`, Testsystem; unabhängig von 1 und 2 |
| Zeitplan `api_schedule` (4.8.4) | Warteschlange mit Benutzer je Lauf; unabhängig von der KI, kann zuerst kommen |

Mögliche Reihenfolge: 1 → 2 → 3.

## 7. Entscheidungen und offene Punkte

Stand 16.12.2026. Alle Punkte sind entschieden und im Text eingearbeitet.

| Nr. | Frage | Stand |
|---|---|---|
| 1 | Schwerpunkt | **Entschieden (15.12.2026):** Agenten zur Laufzeit (Baustein 2). Baustein 3 (KI als Entwickler) später. |
| 2 | Modell | **Entschieden (05.12.2026, umgesetzt 14.12.2026):** Claude-API über `api.ai`, Anbieter in `ai.provider`, Modell nur in `ai.model`. Ein lokales Modell wäre ein weiterer Anbieter. |
| 3 | Schreibende Tools | **Entschieden (15.12.2026):** erlaubt, ohne Freigabe durch einen Menschen. Grenzen setzen die Rechte des Besitzers, `allow_write` und die zugeordneten Tools am Agenten (4.6). |
| 4 | Benutzer des Agenten | **Entschieden (15.12.2026):** `owner_id`. Anmeldung wie bei `system` (4.8.3). **Entschieden (16.12.2026, umgesetzt):** `api_event_handler.run_as_caller` für asynchrone Läufe; `api_scheduler` startet die Aktion als `owner_id`; starten darf nur der Besitzer oder ein Administrator. |
| 5 | Freigabeliste | **Entschieden (15.12.2026):** neues Feld `api_mcp_tool.is_agent_default` („Für Agenten automatisch laden“, Vorgabe nein); automatisch lesende Tools mit diesem Feld, schreibende nur mit `allow_write`; zusätzliche Tools je Agent in `api_ai_agent_tool`, unabhängig von `allow_write`. Schreiben ist nur durch die Rechte des Besitzers begrenzt, ohne Eingrenzung auf Tabellen (4.3, 4.8.1). Asynchrone Tools sind erlaubt (4.3, 4.8.3). Allgemeine Datentools als Core-Aktionen: [mcp-data-tools.md](mcp-data-tools.md). |
| 6 | Aktionen ohne MCP-Tool | **Entschieden (15.12.2026):** nein, nur Tools aus `api_mcp_tool`. |
| 7 | Kontextdateien | **Entschieden:** Quellen `api_file` und `ai/` (04.12.2026); Unterordner `ai/<solution_key>/` wird beim Import ganz ersetzt, Kurzname `solution_key` (umgesetzt 14.12.2026); eine Datei in `api_file` ersetzt eine gleichnamige aus `ai/` (15.12.2026). **Entschieden (16.12.2026, umgesetzt):** Pfad in `api_file` ist `ai/<pfad>` (4.5.1). |
| 8 | Kontext aus Lösungen | **Entschieden (16.12.2026, umgesetzt):** Core-Kontext immer, `CLAUDE.md` der Lösung des Agenten (`solution_id`) automatisch, wenn vorhanden; weitere Dateien ausdrücklich in `context` mit Präfix. Dafür speichert `solution.py` den `solution_key` in `api_solution`. |
| 9 | Protokoll | **Entschieden (15.12.2026):** vollständiger Verlauf in `api_process_log.ai_transcript` (4.10). **Entschieden (16.12.2026, umgesetzt):** Der Besitzer liest ihn über `api_process_get_result` (Feld `transcript`). |
| 10 | Kosten | **Entschieden (15.12.2026):** vorerst kein Budget und kein Limit. `max_steps` bleibt die Notbremse. |
| 11 | Agenten-Tabelle oder `api_event_handler` | **Entschieden (16.12.2026, umgesetzt):** nur die Tabelle `api_ai_agent` (4.8). Der Weg über `api_event_handler` (4.1, 4.2) entfällt, ebenso Vorgemerkt 8.1. |
| 12 | Auslöser Tabellenänderung, MQTT | **Entschieden (16.12.2026):** erste Stufe nur Zeitplan und Aktion. Tabellen und MQTT später über gespiegelte Zeilen in `api_event_handler` (4.8.2), mit Positivliste der Tabellen bzw. Mindestabstand, weil häufig geschriebene Tabellen sonst sehr viele Läufe erzeugen. |
| 13 | Benachrichtigung bei fertigem Lauf | **Entschieden (04.12.2026):** Abholen reicht (4.9.3). |
| 14 | MCP-Tasks | **Entschieden (16.12.2026):** vorerst nicht, weil Tasks im MCP-Protokoll noch experimentell sind. Der Weg über `process_id` und `api_process_get_result` funktioniert mit jedem Client. Später prüfen, ob claude.ai und Claude Code Tasks unterstützen. |

## 8. Vorgemerkt

Punkte, die umgesetzt werden sollen, sobald der jeweilige Baustein angegangen wird.

| Nr. | Punkt | gehört zu | vorgemerkt am |
|---|---|---|---|
| 8.1 | **Editor für `inline_code` umschalten:** Im Formular von `api_event_handler` richtet sich der Editor nach `plugin_module_name`: `api_exec_inline_code` → Python, `api_ai_agent` → Markdown/Klartext, sonst wie bisher. Besser als eine feste Liste im UI: eine Zuordnung Plugin → Editor-Modus als Einstellung (z. B. `api_setting` `ui.inline_code_mode.<plugin>`), damit Lösungen eigene Plugins mit Inline-Inhalt eintragen können. Beim Wechsel des Plugins im Formular schaltet der Editor mit um. **Entfällt** (Frage 11): `prompt` in `api_ai_agent` hat direkt einen Markdown-Editor. | Baustein 2 | 04.12.2026 |

## 9. Stand der Umsetzung (erste Stufe, 16.12.2026)

Umgesetzt ist die erste Stufe aus 4.9.0: jeder Lauf im Hintergrund, gestartet über die Aktion oder einen Zeitplan.

| Teil | Ort |
|---|---|
| Tabellen `api_ai_agent`, `api_ai_agent_tool` (api_table 61, 62), Spalten `api_event_handler.run_as_caller`, `api_solution.solution_key` | `install/db/install.sql`, Metadaten, Listen und Menü in `install/db/basedata.sql` |
| Aktion `api_ai_agent_execute` → Plugin `api_ai_agent` (`before`, `run_async=-1`, `run_queue=-1`, `run_as_caller=-1`) | `plugins/api_ai_agent.py` |
| Laden, Tools, Kontext, Tool-Schleife | Hilfsmodul `plugins/api_lib_ai_agent.py` |
| Prüfung beim Speichern (Name, Auftrag, `context`, `max_steps`, `owner_id`) | `plugins/api_ai_agent_validate.py` |
| Lauf als Aufrufer (`run_as_caller`), `execute_action` mit `caller_user_id` als dieser Benutzer | `core/plugin.py` (`login_user`, `AsyncWrapper`, `Plugin.execute_action`) |
| Verlauf nach jeder Runde | `api.process.set_transcript` (Fassade), `ProcessTools.set_process_transcript` |
| Mindestabstand für Agenten-Zeitpläne (`ai.min_schedule_minutes`) | `plugins/api_schedule_validate.py` |
| `solution_key` beim Import | `tools/solution.py` |
| MCP-Tool `api_ai_agent_execute` (`is_read_only=0`, nicht automatisch für Agenten) | `install/db/basedata.sql` |

**Einstellungen** (`api_setting`, nur gesetzt, wenn sie fehlen): `ai.context_file` (`fs:CLAUDE.md`), `ai.max_run_sec` (600), `ai.max_retries` (2), `ai.max_tool_result_bytes` (20000), `ai.min_schedule_minutes` (5).

**Abweichungen und Festlegungen gegenüber dem Text:**

- **Wer startet:** nur der Besitzer oder ein Administrator (4.8.3). Die Aktion läuft als Aufrufer, also als Besitzer bzw. als der Administrator, der sie startet.
- **`is_action=0`:** Der Agent startet nur, wenn `input` `scheduled_for` enthält, also über einen Zeitplan. Das ist eine Bedienhilfe, keine Rechtegrenze: Rechte regelt die Prüfung des Aufrufers.
- **`call_on_behalf` läuft als `user_id`:** Seit dieser Stufe nicht nur Aufrufer asynchroner Läufe, sondern auch die Rechte (4.8.3). Betrifft nur den Scheduler, denn die Funktion ist Administratoren vorbehalten.
- **Benutzernachricht:** `<auftrag>` (der `prompt`), `<frage>` (`input.question`, wenn vorhanden) und `<daten>` (übrige Werte aus `input`, ausdrücklich als Daten gekennzeichnet).
- **Kontext als Jinja-Template:** Der letzte Zeilenumbruch einer Datei fällt dabei weg. Ein Template-Fehler beendet den Lauf mit `BadRequest`.
- **Tools mit ungültigem `input_schema`** (kein JSON-Schema vom Typ `object`) werden nicht angeboten, mit Warnung im Log.
- **Wiederholung:** `AiTimeout` und `AiUnavailable` werden bis zu `ai.max_retries` Mal wiederholt, jeder Aufruf mit höchstens `ai.timeout_sec` bzw. der Restzeit bis `ai.max_run_sec`.
- **Tokens mit Prompt-Cache (17.12.2026):** Der System-Prompt geht mit `cache_control` an die API, die Tokens aus dem Cache zählt sie getrennt und nicht in `input_tokens`. `tokens_in` (Ergebnis und Verlauf) ist deshalb die Summe aus `input_tokens`, `cache_creation_input_tokens` und `cache_read_input_tokens`. Der Verlauf nennt die Cache-Tokens je Runde und für den Lauf zusätzlich als `cache_write` und `cache_read`, nur wenn der Cache benutzt wurde.
- **Beispiel (17.12.2026):** `basedata.sql` enthält den inaktiven Agenten `example_process_errors` und einen inaktiven Zeitplan dazu (siehe [plugins.md](plugins.md), „KI-Agenten“). Ein Zeitplan, der eingeschaltet wird, bekommt seitdem `last_run_on`/`next_run_on` wie beim Anlegen und läuft nicht sofort.
- **Letztes Ergebnis am Agenten (18.12.2026):** `api_process_log` wird aufgeräumt, das Ergebnis soll aber bis zum nächsten Lauf lesbar bleiben. Der Agent schreibt deshalb `last_status` (`done`/`error`), `last_answer` (Antwort oder Fehlertext, ohne Verlauf), `last_answer_on` und `last_process_id` in seine Zeile in `api_ai_agent`, als `system`, weil der Besitzer keine Rechte auf die Tabelle haben muss. Bei einem Fehler wird dieser Stand vor dem Weiterreichen der Exception committet.
- **Nicht umgesetzt:** Unterliste der Zeitpläne und Tools am Agenten im UI (Tools pflegt man in „KI-Agenten Tools“), Ausbau mit `api_ai_agent_ask` (4.9.1 bis 4.9.4), Tabellen und MQTT als Auslöser (Frage 12).

**Tests:** `test/test_ai_agent.py` (DB, Modell als Skript ohne Netz), `test/test_ai_transcript.py`, `test/test_solution_key.py`, `test_process_set_transcript` in `test/test_plugin_api_unit.py`. Mit echtem Modell braucht ein Lauf `ai.api_key`.
