# Spezifikation: Architekturtest für die Schichtung

Stand: 01.12.2026 · Status: umgesetzt (`tools/architecture.py`, `test/test_architecture.py`), alle Fragen entschieden · Repository: restapi (Core)

## 1. Problem

Die restapi ist in Schichten aufgebaut: Plugins → `services/` → `core/`. Plugins führen kein SQL direkt aus, sondern greifen über `DatabaseServices.exec()` auf Daten zu (siehe `CLAUDE.md` und [plugins.md](plugins.md)). `core/` darf nichts aus den Schichten darüber importieren.

Diese Regeln stehen nur in der Doku. Nichts prüft sie. Verstöße fallen erst auf, wenn sie Folgen haben, zum Beispiel:

- `core/ormparser.py` importierte ungenutzte Namen aus `services/orm`. Daraus entstand ein zirkulärer Import, sobald `core.ormparser` als Erstes geladen wurde (behoben in `505fca1`).
- `core/jinjaenv.py` importierte ungenutzt `services.filesystemtools` (behoben in `694c005`).

## 2. Ziel

Ein Test prüft die Schichtung bei jedem Testlauf automatisch, auch in der CI auf GitHub (`.github/workflows/tests.yml`). Ein neuer Verstoß macht den Test rot, mit Datei, Zeile und Regel in der Meldung.

## 3. Abgrenzung

- Der Test prüft den Quelltext in diesem Repository. Plugins anderer Lösungen (IoTSensorNet, tuxlog, restapi.bank, ...) liegen in deren Repositories. Sie prüft `tools/solution.py` beim Import, aber nur mit einer Warnung (7.5).
- Inline-Code aus `api_event_handler.inline_code` steht in der Datenbank und wird nicht geprüft.
- Der Test verhindert Versehen, keine Absicht. Dynamische Zugriffe (siehe 6) erkennt er nicht.
- Keine neue Abhängigkeit: nur die Standardbibliothek (`ast`, `os`, `unittest`).

## 4. Schichten und Regeln

### 4.1 Schichten

| Schicht | Verzeichnis | Inhalt |
|---|---|---|
| core | `core/` | Parser, Metadaten, Rechte, Plugin-Mechanismus, Kontext |
| services | `services/` | Technische Infrastruktur ohne Fachlogik: Datenzugriff (`DatabaseServices`), ORM-Framework (`services/orm`), Formatter, HTTP, MQTT, Templates |
| shared | `shared/` | Erzeugte ORM-Modelle (`shared/model.py`, von `tools/metadata.py`) |
| plugins | `plugins/` | Fachlogik, registriert in `api_event_handler` |
| api | `api/` | REST-Endpunkte |
| ui | `ui/` | UI- und Portal-Endpunkte |

Nicht geprüft werden `tools/` (Skripte für den Betrieb), `test/`, `formatter/`, `install/`, `venv/` und die Startskripte im Hauptverzeichnis (`restapi.py`, `timerservice.py`, `msgservice.py`, `mcpservice.py`). `restapi.py` verdrahtet als einzige Datei `api/` und `ui/`.

### 4.2 Erlaubte Importe zwischen den Schichten

Die Schichten bauen in dieser Reihenfolge aufeinander auf. Jede importiert nur aus den Schichten darunter:

```
core → services → shared → plugins / api / ui
```

`plugins`, `api` und `ui` stehen auf derselben Stufe und importieren sich nicht gegenseitig.

| Schicht | darf importieren aus |
|---|---|
| core | core |
| services | core, services |
| shared | core, services |
| plugins | core, services, shared, plugins |
| api | core, services, shared, api |
| ui | core, services, shared, ui |

Fremde Pakete (Flask, PyMySQL, ...) und die Standardbibliothek sind überall erlaubt, mit Ausnahme von R4.

### 4.3 Regeln

| Regel | Inhalt |
|---|---|
| **R1** | Importe nur nach Tabelle 4.2. Insbesondere importiert `core/` nichts aus `services`, `shared`, `plugins`, `api` oder `ui`. |
| **R2** | Niemand außer `restapi.py` importiert aus `api` oder `ui`, niemand aus `plugins` (Plugins lädt `core/plugin.py` dynamisch, siehe 6). Plugins untereinander dürfen sich importieren (z. B. `bank_lib_*`). |
| **R3** | Kein direktes SQL in `plugins/`, `api/` und `ui/`: keine Aufrufe von `get_connection()`, `.cursor()` und `exec_raw_sql()`. |
| **R4** | Kein Import von `pymysql` oder `flaskext.mysql` in `plugins/`, `api/` und `ui/`. Die Datenbankverbindung gehört `core/` und `services/`. |
| **R5** | Ein Plugin der neuen Form (`execute` mit vier Argumenten, siehe [plugin-api.md](plugin-api.md)) importiert nichts aus `core` oder `services`. Es nutzt die Fassade `api`. Hilfsmodule und Plugins der alten Form fallen nicht darunter. Seit 02.12.2026. |
| **R6** | Kein Modul in `plugins/` importiert ein anderes Modul aus `plugins/`, das `execute()` definiert. Plugins rufen sich über `api.action.call` auf, Hilfsmodule dürfen importiert werden. Seit 02.12.2026. |

**Plugin und Hilfsmodul** (für R5 und R6): Ein Modul in `plugins/` mit einer Funktion `execute` auf oberster Ebene ist ein **Plugin**, eines ohne ist ein **Hilfsmodul**. Der Dateiname spielt keine Rolle. Ein Plugin hat die **neue Form**, wenn sich `execute` mit vier positionalen Argumenten aufrufen lässt (`tools/architecture.py`, `plugin_form()`). Für R6 bildet der Test aus allen geprüften Dateien in `plugins/` eine Liste „Modulname → hat `execute()`“ (`plugin_modules()`) und prüft jeden Import mit seinem ersten Namensteil dagegen. `import x`, `from x import y`, `from plugins.x import y` und `from plugins import x` werden gleich behandelt. Unbekannte Namen (Standardbibliothek, fremde Pakete) sind kein Treffer.

Zu R3 und R4 in `api/` und `ui/`: `CLAUDE.md` nennt die Regel bisher nur für Plugins. Endpunkte führen aber ebenfalls kein SQL direkt aus (siehe 5). Entschieden am 29.11.2026: Die Regel gilt auch für `api/` und `ui/` und wird in `CLAUDE.md` ergänzt (siehe 10).

## 5. Ist-Stand (Scan vom 29.11.2026 mit `ast`)

| Regel | Treffer | Bewertung |
|---|---|---|
| R1, R2 | keine | Seit `694c005` sauber. |
| R3 | `connection=context.get_connection()` in `plugins/tuxlog_adif.py`, `plugins/tuxlog_endpoint_adif.py`, `plugins/tuxlog_endpoint_cty.py`, `plugins/tuxlog_plugin_import-adif.py`, `api/data/file.py` (3×), `api/imports/textimport.py` | Toter Code: `connection` wird danach nirgends verwendet. Kein SQL. |
| R4 | `from flaskext.mysql import MySQL` in 17 Dateien in `api/`, `ui/` und `plugins/` | Toter Code: `MySQL` wird nirgends verwendet. |

Es gibt also keinen echten Verstoß, nur Zeilen, die sich ohne Verhaltensänderung löschen lassen.

## 6. Grenzen

- **Dynamische Importe:** `core/plugin.py` lädt Plugins mit `importlib.import_module(name)`. Das ist der vorgesehene Weg und kein Verstoß gegen R1. `ast` sieht den Modulnamen ohnehin nicht.
- **Dynamische Aufrufe** wie `getattr(context, "get_connection")()` werden nicht erkannt.
- **Umbenennungen** wie `c=context; c.get_connection()` werden erkannt, weil der Test auf den Methodennamen prüft, nicht auf den Variablennamen. Dafür meldet er auch eine fremde Methode, die zufällig `get_connection` oder `cursor` heißt. Das ist gewollt: Solche Namen in Plugins sind verdächtig genug für einen Blick.
- **Relative Importe** (`from . import x`, `from .expression import ...`) bleiben innerhalb des eigenen Pakets und werden nicht geprüft.

## 7. Umsetzung

### 7.1 Datei und Ablauf

`test/test_architecture.py`, ein `unittest.TestCase` ohne Datenbank, ohne `config.py` und ohne `AppInfo`. Er läuft dadurch in der normalen Suite, in `integrationtest.sh` und in der CI mit, in weniger als einer Sekunde. Die Prüflogik der folgenden Schritte liegt in `tools/architecture.py` (siehe 7.5), der Test ruft sie auf und wertet das Ergebnis aus.

1. Ausgehend vom Repository-Wurzelverzeichnis (`os.path.dirname(__file__)/..`) alle `*.py` in den Verzeichnissen aus 4.1 einlesen, ohne `__pycache__`. Es zählen nur Dateien unter Versionskontrolle (`git ls-files`), denn `solution.py` kopiert die Plugins anderer Lösungen in dasselbe Verzeichnis `plugins/` (siehe 3). Ohne `git` werden die Verzeichnisse durchsucht. Dateien mit Bindestrich im Namen (z. B. `tuxlog_plugin_import-adif.py`) werden normal eingelesen, nicht importiert.
2. Jede Datei mit `ast.parse()` einlesen. Ein Syntaxfehler ist ein eigener Fehler mit Dateinamen.
3. Mit `ast.walk()` alle Knoten prüfen. Damit sind auch Importe innerhalb von Funktionen erfasst, wie sie im Code oft vorkommen.
   - `ast.Import` und `ast.ImportFrom` mit `level==0`: Das erste Segment des Modulnamens (`services.orm.field` → `services`) gegen Tabelle 4.2 prüfen (R1, R2) und gegen R4.
   - `ast.Call`, dessen Funktion ein Attribut `get_connection` oder `cursor` ist, oder ein Name bzw. Attribut `exec_raw_sql` (R3).
4. Alle Verstöße sammeln und am Ende **einmal** mit allen Treffern fehlschlagen, nicht beim ersten.

### 7.2 Meldung

Eine Zeile je Verstoß, sortiert nach Datei und Zeile:

```
R1 core/jinjaenv.py:8 imports services.filesystemtools (core may import: core)
R3 plugins/foo.py:37 calls get_connection() (no direct SQL in plugins, use DatabaseServices.exec)
```

### 7.3 Keine Ausnahmen

Entschieden am 29.11.2026: Der Test meldet von Anfang an jeden Verstoß. Es gibt keine Ausnahmeliste und keine Datei, die übersprungen wird.

Daraus folgt die Reihenfolge der Umsetzung:

1. Den toten Code aus 5 entfernen, als eigener Commit ohne Verhaltensänderung: die ungenutzten `get_connection()`-Zeilen und die Importe von `flaskext.mysql`.
2. Den Test im selben Branch ergänzen. Er ist dann grün.

Ein Verstoß, der sich nicht sofort beheben lässt, wird nicht ausgenommen, sondern behoben, bevor der Test in `master` kommt.

### 7.4 Tests für den Test

Damit eine Regel nicht still wirkungslos wird, prüft eine zweite Testmethode die Erkennung an kleinen Code-Schnipseln als String, ohne Dateien:

- `from services.x import y` in `core/` → R1
- `import services.x` in `core/` → R1
- ein Import innerhalb einer Funktion → erkannt
- `from api.data import x` in `plugins/` → R2
- `context.get_connection()` und `exec_raw_sql(...)` in `plugins/` → R3
- `from flaskext.mysql import MySQL` in `ui/` → R4
- `# from services.x import y` als Kommentar und `"get_connection()"` im String → kein Treffer
- `from .expression import x` in `services/orm/` → kein Treffer

Dafür bekommt die Prüfung eine Funktion `check_source(layer, path, source) -> list`, die der Test über das Repository und über die Schnipsel aufruft.

### 7.5 Prüfung beim Import einer Lösung

Entschieden am 29.11.2026: `tools/solution.py` wendet R3 und R4 auf die Plugins der Lösung an, bevor sie nach `<restapi>/plugins/` kopiert werden. Seit 02.12.2026 auch R5 und R6, seit 05.12.2026 alle Regeln, R1 dabei schon in der strengen Form von Stufe 5 (siehe unten). Für R6 kennt die Prüfung die Plugins der Lösung und die in `<restapi>/plugins/`, sonst ließen sich Importe zwischen beiden nicht auflösen.

- **Ort der Prüfung:** `check_source()` und die Regeln (`ALLOWED_IMPORTS`, verbotene Aufrufe und Pakete) liegen nicht im Test, sondern in `tools/architecture.py`. Test und `solution.py` nutzen dieses eine Modul, damit R3 und R4 überall dasselbe bedeuten. Die Schnipsel-Tests aus 7.4 sichern damit auch die Prüfung beim Import ab. Vorbild ist `tools/clientlib.py`, das `solution.py` ebenfalls aus `tools/` lädt.
- **Nicht in `core/` oder `test/`:** `core/` ist der Laufzeit-Kern und wird bei jedem Request geladen. Eine Prüfung für Entwicklung und Import gehört nicht dorthin. Ein Betriebswerkzeug wie `solution.py` soll nicht aus `test/` importieren.
- **Nur Standardbibliothek:** `tools/architecture.py` importiert nur `ast`, `os` und Ähnliches, kein `config`, kein `core`, kein `AppInfo`. So läuft der Test ohne Datenbank und ohne `config.py`, und `solution.py` bekommt keine zusätzliche Abhängigkeit.
- **Importwege:** `solution.py` läuft in `tools/` und importiert wie bei `clientlib` mit `from architecture import check_source`. Der Test importiert mit `from tools.architecture import check_source`. Das funktioniert, weil `init.sh` und die CI das Hauptverzeichnis in den `PYTHONPATH` legen. Ein `tools/__init__.py` ist nicht nötig.
- **Keine Selbstprüfung:** `tools/` ist nach Frage 8.4 vom Architekturtest ausgenommen, also auch `tools/architecture.py`. Das passt, weil das Modul nur die Standardbibliothek braucht.
- **Nur Warnung:** Treffer werden ausgegeben, der Import läuft weiter. Bestehende Lösungen funktionieren so unverändert weiter, auch wenn sie noch toten Code wie `get_connection()` enthalten.
- **Ausgabe:** am Ende des Imports gesammelt, im Format aus 7.2, unter einer Überschrift wie `| architecture warnings ...`. Ohne Treffer erscheint `architecture check:OK`.
- **Alle Regeln, R1 streng.** Bis 05.12.2026 prüfte `solution.py` nur R3 bis R6, weil R1 und R2 für Plugins kaum verletzbar sind: Plugins durften `core`, `services`, `shared` und `plugins` importieren. Damit Lösungen schon vor Stufe 5 der Plugin-Fassade ([plugin-api.md](plugin-api.md), 10) sehen, was dann nicht mehr erlaubt ist, prüft `solution.py` R1 mit `strict_plugins=True`: Module in `plugins/` dürfen nur `shared` und `plugins` importieren (`STRICT_PLUGIN_IMPORTS`). Das betrifft vor allem Hilfsmodule und Plugins der alten Form, die noch `core` oder `services` importieren. Für ein Plugin der neuen Form meldet schon R5 denselben Import, R1 meldet ihn dann nicht noch einmal. Der Architekturtest dieses Repositorys prüft R1 weiter in der heutigen Form, bis Stufe 5 die strenge Form zur Regel macht.
- **Syntaxfehler** in einem Plugin der Lösung sind ebenfalls nur eine Warnung. Der Fehler zeigt sich sonst erst beim ersten Laden des Plugins.

### 7.6 Aufruf von der Kommandozeile

`tools/architecture.py` lässt sich auch direkt starten, ohne Datenbank, ohne `config.py` und ohne `PYTHONPATH`:

```bash
python tools/architecture.py                              # ganzes Repository, wie test_repository
python tools/architecture.py plugins/bank_import.py api/  # nur diese Dateien bzw. Verzeichnisse
python tools/architecture.py -L plugins /tmp/demosolution/restapi/plugins   # Plugins einer Lösung
python tools/architecture.py --rules R3,R4 -q             # nur R3 und R4, keine Ausgabe
python tools/architecture.py -L plugins -s ../IoTSensorNet/restapi/plugins   # wie solution.py, R1 streng
```

- Ohne Pfade prüft es wie der Test alle Dateien unter Versionskontrolle. Angegebene Pfade werden immer geprüft, auch wenn sie nicht unter Versionskontrolle stehen.
- Die Schicht ergibt sich aus dem ersten Verzeichnis unterhalb des Hauptverzeichnisses (`plugins/foo.py` → `plugins`). Für Dateien außerhalb, z. B. die Plugins einer Lösung, ist `--layer` (`-L`) nötig.
- `--root` (`-r`) setzt das Hauptverzeichnis (Standard: das Verzeichnis über `tools/`), `--rules` wählt Regeln aus (Standard: alle), `--strict-plugins` (`-s`) prüft R1 für `plugins/` in der strengen Form von Stufe 5 (wie `solution.py`), `--quiet` (`-q`) unterdrückt die Ausgabe.
- Ausgabe im Format aus 7.2, ohne Treffer `architecture check:OK`.
- Rückgabewert: `0` ohne Verstoß, `1` bei Verstößen, `2` bei falschem Aufruf. Damit eignet sich das Skript auch für einen Git-Hook.

## 8. Offene Fragen

1. **R3 und R4 auch für `api/` und `ui/`?** Entschieden am 29.11.2026: ja (siehe 4.3).
2. **`services` ↔ `shared`:** `shared/model.py` importierte `services.orm`, und `services/activity.py`, `services/httpresponse.py` und `services/mqtt_client.py` importierten `shared.model`. Das war eine Schleife zwischen zwei Schichten. Entschieden am 01.12.2026: `services` ist technische Infrastruktur, Fachlogik gehört in Plugins. `services` importiert deshalb nichts aus `shared`. Das ORM-Framework (`services/orm`) bleibt in `services`, die generierten Modelle nutzen nur die Schichten darüber. Datenzugriff in `services` läuft über `FetchXmlParser` bzw. `FetchSqlParser` und `DatabaseServices.exec()`. Umgesetzt:
   - `services/httpresponse.py` liest `api_http_header` mit FetchXML statt mit dem ORM.
   - `services/mqtt_client.py`: ungenutzter Import von `shared.model` entfernt.
   - `services/activity.py` entfällt. Die Logik (Alarm anlegen, falls es zu Tag und Status noch keinen gibt) steckt jetzt in der Aktion `api_create_alert`. `iot_plugin_sensor_watchdog` ruft diese Aktion auf (siehe [plugins.md](plugins.md#andere-plugins-aufrufen)).
3. **Lösungen beim Import prüfen?** Entschieden am 29.11.2026: ja, als Warnung (siehe 7.5).
4. **`tools/`** bleibt ausgenommen (entschieden am 29.11.2026). Die Skripte laufen außerhalb von Requests und nutzen bewusst `core` und `services` direkt. `tools/architecture.py` aus 7.5 ist davon nicht betroffen, es enthält nur die Prüfung.

## 9. Folgethemen

- Eine öffentliche Schnittstelle für Plugins (z. B. `services/plugin_api.py`), aus der Plugins künftig ausschließlich importieren. Dann könnte R1 für Plugins enger werden: nur noch `plugin_api`, `shared` und `plugins`. Umgesetzt ist die Fassade `api` als viertes Argument ([plugin-api.md](plugin-api.md)), Plugins importieren sie nicht. Die strenge Form von R1 (nur `shared` und `plugins`) gibt es als `strict_plugins` in `tools/architecture.py`, heute nur für Lösungen beim Import (7.5). Im Repository wird sie mit Stufe 5 zur Regel. Treffer am 05.12.2026: `plugins/api_xml_generic_import.py` (`XmlReader`, offene Frage 12.1 in plugin-api.md), am selben Tag auf `api.xml.read` umgestellt. Seitdem gibt es keinen Treffer mehr. `iot_jinja` in IoTSensorNet ist entfernt (offene Frage 12.4 entschieden).

## 10. Dokumentation

- `CLAUDE.md`, Abschnitt „Rule for plugins“: Die Regel gilt auch für `api/` und `ui/`. Hinweis, dass `test/test_architecture.py` die Regeln prüft und `tools/solution.py` beim Import warnt.
- [plugins.md](plugins.md), Checkliste: „Kein `get_connection()`, `.cursor()`, `exec_raw_sql()` und kein `pymysql` im Plugin (prüft `test_architecture.py`, beim Import einer Lösung warnt `solution.py`)“.
- [solutions.md](solutions.md), Schritte von `solution.py`: neuer Schritt „Architektur-Prüfung“ mit Hinweis, dass Treffer nur Warnungen sind.
- `docs/index.md`: diese Spezifikation unter „Änderungen“.
