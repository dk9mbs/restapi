# Spezifikation: Modul-Store

Stand: 06.12.2026 · Status: Vorschlag, nicht umgesetzt · Repository: restapi (Core)

## 1. Problem

Ein Modul (Lösung) wie IoTSensorNet, tuxlog oder restapi.bank liegt in einem eigenen GitHub-Repository. Installiert wird es heute so (siehe [solutions.md](solutions.md)):

1. Repository auf den Server klonen bzw. mit `git pull` aktualisieren.
2. `python solution.py -p <ordner>` im Verzeichnis `tools/` der restapi.
3. Bei Bedarf `tools/metadata.py`, dann `services.sh restart`.

Dabei fehlt einiges:

- **Kein Katalog:** Welche Module es gibt und wo sie liegen, steht nirgends in der restapi. `api_solution` kennt nur `id` und `name`.
- **Unterschiedlicher Aufbau:** Der Modulordner liegt mal in einem Unterverzeichnis (`IoTSensorNet/restapi/`, `tuxlog/restapi/`), mal im Wurzelverzeichnis des Repositorys (`restapi.bank/`).
- **Kein Stand:** Welcher Commit eines Moduls installiert ist, ist nicht bekannt. Ob es ein Update gibt, sieht man nur im Git-Arbeitsordner auf dem Server.
- **Arbeitsordner:** Für jedes Modul liegt ein Git-Klon auf dem Server, auf einem Branch, der zum Stand der restapi passen muss.

## 2. Ziel

- Eine Tabelle mit den Modulen und ihren GitHub-Adressen, einschließlich Unterverzeichnis.
- Installieren und Aktualisieren mit einem Befehl, ohne Git-Klon auf dem Server.
- Der installierte Stand jedes Moduls ist als Commit gespeichert, ein Update ist erkennbar.
- Die Installation selbst bleibt die von `solution.py` (gleiche Schritte, gleiche Architektur-Prüfung).
- **Installieren aus dem Dateisystem bleibt** (Anforderung vom 06.12.2026): `python solution.py -p <ordner>` funktioniert weiter wie bisher, für jedes Modul, auch für eines, das nicht im Katalog steht, z. B. während der Entwicklung (7.1).

## 3. Abgrenzung

- **Nur öffentliche Repositorys auf GitHub.** Private Repositorys gibt es vorerst nicht (entschieden am 06.12.2026). Ein Token ist deshalb nicht vorgesehen, die Downloads laufen ohne Anmeldung.
- **Kein Deinstallieren.** Dafür bräuchte jedes Modul ein eigenes `uninstall.sql`. Eigenes Thema (12).
- **Installieren nicht über das Web:** Die Installation führt SQL mit den Datenbank-Zugangsdaten aus `config.py` aus, kopiert Python-Code und braucht einen Neustart der Dienste. Sie läuft auf der Kommandozeile des Servers (8). Lesen (Katalog, Update-Status) geht auch über die API.
- **Keine Abhängigkeiten zwischen Modulen** in der ersten Stufe (12).

## 4. Tabelle `api_module_source`

| Spalte | Typ | Beispiel | Bedeutung |
|---|---|---|---|
| `id` | varchar(50), PK | `iotsensornet` | Schlüssel im Store, wird auf der Kommandozeile angegeben |
| `name` | varchar(100) | IoTSensorNet | Anzeigename |
| `description` | text | Sensoren, Aktoren, Displays | Beschreibung |
| `repo_url` | varchar(250) | `https://github.com/dk9mbs/IoTSensorNet` | Repository auf GitHub |
| `ref` | varchar(100) | `master` | Branch oder Tag, dessen neuester Commit installiert wird |
| `sub_path` | varchar(250) | `restapi` | Unterverzeichnis mit dem Modul, leer für das Wurzelverzeichnis |
| `solution_id` | int, NULL | 10000 | Verweis auf `api_solution`. Wird bei der Installation aus `solution.json` gesetzt |
| `installed_commit` | varchar(40), NULL | `e1bde1d…` | installierter Commit (voller SHA) |
| `installed_on` | datetime, NULL | | Zeitpunkt der Installation |
| `installed_from` | varchar(250), NULL | `github` oder `/home/dk9mbs/src/IoTSensorNet/restapi` | Quelle der letzten Installation: `github` über den Store, sonst der Ordner von `solution.py -p` (7.1) |
| `latest_commit` | varchar(40), NULL | | neuester Commit von `ref` bei der letzten Prüfung |
| `checked_on` | datetime, NULL | | Zeitpunkt der letzten Prüfung |
| `status_id` | varchar(20) | `INSTALLED` | Verweis auf `api_module_source_status` (4.1) |
| `status_info` | text, NULL | | Meldung der letzten Prüfung oder Installation, z. B. ein Fehlertext |
| `is_enabled` | smallint | -1 | Modul wird bei `list`, `check` und `update --all` berücksichtigt |

### 4.1 Status (`api_module_source_status`)

| id | Bedeutung |
|---|---|
| `AVAILABLE` | im Katalog, nicht installiert |
| `INSTALLED` | installiert, `installed_commit` ist der neueste bekannte Stand |
| `UPDATE` | installiert, `latest_commit` ist neuer als `installed_commit` |
| `LOCAL` | zuletzt aus dem Dateisystem installiert (`solution.py -p`), Stand auf GitHub nicht vergleichbar (7.1) |
| `ERROR` | letzte Prüfung oder Installation fehlgeschlagen, Text in `status_info` |

### 4.2 Adresse eines Moduls

`repo_url`, `ref` und `sub_path` sind getrennte Spalten. Beim Anlegen über die Kommandozeile (8) darf man auch einen GitHub-Link auf das Verzeichnis angeben, der Store zerlegt ihn:

```
https://github.com/dk9mbs/IoTSensorNet/tree/master/restapi
   → repo_url=https://github.com/dk9mbs/IoTSensorNet  ref=master  sub_path=restapi

https://github.com/dk9mbs/restapi.bank
   → repo_url=https://github.com/dk9mbs/restapi.bank  ref=<Standard-Branch des Repositorys>  sub_path=
```

Regeln:

- Nur `https://github.com/<owner>/<repo>`. `<owner>` und `<repo>` bestehen aus Buchstaben, Ziffern, `-`, `_` und `.`. Ein `.git` am Ende wird entfernt.
- `sub_path` ist ein relativer Pfad ohne `..` und ohne führenden `/`.
- Ein Branch mit `/` im Namen (z. B. `features/plugin-api`) ist im Link nicht eindeutig vom Unterverzeichnis zu trennen. Dann werden `ref` und `sub_path` einzeln angegeben.

### 4.3 Vorbelegung

In `install/db/basedata.sql`, mit `INSERT IGNORE`, Status `AVAILABLE`:

| id | name | repo_url | ref | sub_path |
|---|---|---|---|---|
| `iotsensornet` | IoTSensorNet | `https://github.com/dk9mbs/IoTSensorNet` | `master` | `restapi` |
| `tuxlog` | tuxlog | `https://github.com/dk9mbs/tuxlog` | `master` | `restapi` |
| `bank` | Kassenbuch | `https://github.com/dk9mbs/restapi.bank` | `main` | |

Auf einer Instanz, auf der ein Modul schon von Hand installiert ist, setzt der erste `check` bzw. `install` den richtigen Status (8.2).

## 5. Herunterladen

Der Store nutzt kein `git`, sondern die öffentlichen Endpunkte von GitHub:

1. **Commit von `ref` bestimmen:** `GET https://api.github.com/repos/<owner>/<repo>/commits/<ref>` mit Header `Accept: application/vnd.github.sha` liefert den SHA als Text. Das ergibt `latest_commit`.
2. **Archiv dieses Commits laden:** `GET https://codeload.github.com/<owner>/<repo>/tar.gz/<sha>`.
3. **Nur das Unterverzeichnis auspacken:** Das Archiv enthält einen Ordner `<repo>-<sha>/`. Ausgepackt werden nur die Einträge unter `<repo>-<sha>/<sub_path>/`, in einen temporären Ordner.

Installiert wird immer ein fester Commit, nie „der gerade aktuelle Stand des Branches“. Prüfung und Installation sehen dadurch denselben Code, und `installed_commit` beschreibt genau, was installiert ist.

**Auspacken:** Nur reguläre Dateien und Verzeichnisse. Einträge mit absolutem Pfad, mit `..`, Links und Gerätedateien werden übersprungen. Ab Python 3.12 mit `tarfile`-Filter `data`, darunter mit eigener Prüfung derselben Regeln.

**Grenzen:** Zeitlimit je Anfrage (30 s), Größe des Archivs höchstens 50 MB. Ohne Anmeldung erlaubt die GitHub-API 60 Anfragen pro Stunde und IP. Ein `check` braucht eine Anfrage pro Modul, das reicht für den Betrieb.

## 6. Prüfen des Modulordners

Bevor installiert wird, prüft der Store den ausgepackten Ordner:

- `solution.json` muss vorhanden und gültiges JSON sein, mit `solution_id` (Zahl) und `solution_name`. Gelesen wird nur `solution_id`. Die frühere Schreibweise `solition_id` ist ein Fehler: Ein Modul damit wird abgelehnt, mit einem Hinweis auf den richtigen Namen (entschieden am 06.12.2026). Die drei vorhandenen Module sind vorher korrigiert (11, Stufe 0).
- Ist `solution_id` in `api_module_source` schon gesetzt und weicht ab, bricht der Store ab. So überschreibt kein Repository aus Versehen die Daten einer anderen Lösung.
- Die Architektur-Prüfung aus `solution.py` läuft wie bisher und meldet Warnungen (siehe [architecture-test.md](architecture-test.md), 7.5).

## 7. Installation: `solution.py` als Funktion

`tools/solution.py` ist heute ein Skript, dessen Schritte beim Laden laufen. Es wird umgebaut:

```python
# tools/solution.py
def install(path, restapi_root, log=print):
    """Installiert den Modulordner path (mit solution.json). Gibt die Architektur-Warnungen zurück."""
    ...

if __name__ == '__main__':
    # bisheriger Aufruf: python solution.py -p <ordner>
    ...
```

- `install()` macht dieselben fünf Schritte wie heute: `install.sql`, `api_proc_prepare_api_tables()`, Architektur-Prüfung, Plugins kopieren, `wwwroot` kopieren.
- Das Verzeichnis der restapi wird übergeben, nicht mehr aus dem aktuellen Verzeichnis abgeleitet. `solution.py` muss dann nicht mehr aus `tools/` aufgerufen werden, der bisherige Aufruf funktioniert weiter.
- Fehler werden als Exception gemeldet statt mit `sys.exit()`, damit der Store den Status `ERROR` setzen kann.
- `install()` prüft `solution.json` wie in 6, für beide Wege gleich.

### 7.1 Installieren aus dem Dateisystem

`python solution.py -p <ordner>` bleibt der Weg für Module, die schon auf dem Server liegen: ein eigener Git-Klon, ein Modul in Entwicklung oder eines, das nicht auf GitHub liegt. Es braucht keinen Katalog-Eintrag und kein Netz.

Damit der Katalog trotzdem stimmt, trägt `solution.py -p` nach einer erfolgreichen Installation den Stand ein, **wenn** es in `api_module_source` einen Eintrag mit derselben `solution_id` gibt:

| Spalte | Wert |
|---|---|
| `installed_from` | der absolute Pfad des Ordners |
| `installed_commit` | Commit des Ordners, wenn er in einem Git-Arbeitsordner liegt und keine ungespeicherten Änderungen hat (`git rev-parse HEAD`, `git status --porcelain`), sonst leer |
| `installed_on` | jetzt |
| `status_id` | `LOCAL` |
| `status_info` | Hinweis, z. B. „lokal installiert, Branch features/x, Änderungen nicht committet“ |

Ohne Katalog-Eintrag wird nichts eingetragen, `solution.py` gibt nur einen Hinweis aus. Ein Modul nimmt man mit `store.py add` in den Katalog auf.

Ein Modul mit Status `LOCAL`:

- `check` vergleicht `installed_commit` mit dem Stand auf GitHub, wenn ein Commit bekannt ist und auf GitHub vorkommt, und setzt dann `INSTALLED` oder `UPDATE`. Sonst bleibt `LOCAL`.
- `update --all` lässt es aus, damit ein Stand aus der Entwicklung nicht ungefragt überschrieben wird. Ein ausdrückliches `store.py install <id>` installiert wieder von GitHub und setzt `installed_from=github`.

## 8. Kommandozeile `tools/store.py`

```bash
cd /usr/local/restapi
. ./init.sh
python tools/store.py list                       # Katalog: id, Name, Status, installiert, neuester Stand
python tools/store.py check [id ...]             # neuesten Commit abfragen, Status setzen
python tools/store.py install <id> [--commit <sha>]
python tools/store.py update <id> | --all        # installierte Module mit Status UPDATE
python tools/store.py add <github-link> [--id <id>] [--ref <ref>] [--sub-path <pfad>]
python tools/store.py remove <id>                # nur den Katalog-Eintrag, nicht das Modul
```

Danach wie bisher, wenn sich Tabellen oder Felder geändert haben `tools/metadata.py`, und `services.sh restart`. `store.py` gibt diese Schritte am Ende als Hinweis aus, führt sie aber nicht selbst aus.

### 8.1 Ablauf von `install`

1. Eintrag aus `api_module_source` lesen.
2. Commit bestimmen (5.1), mit `--commit` einen bestimmten.
3. Archiv laden und `sub_path` auspacken (5.2, 5.3).
4. Modulordner prüfen (6).
5. `solution.install(ordner, restapi_root)` (7).
6. `solution_id`, `installed_commit`, `installed_on`, `latest_commit`, `status_id=INSTALLED`, Warnungen in `status_info` speichern.
7. Temporären Ordner löschen.

Bei einem Fehler in Schritt 2 bis 5: `status_id=ERROR`, Text in `status_info`, `installed_commit` bleibt unverändert, Rückgabewert ungleich 0.

### 8.2 Ablauf von `check`

Für jedes aktive Modul den Commit von `ref` abfragen und `latest_commit`, `checked_on` setzen. Der Status ergibt sich so:

| installed_commit | Status |
|---|---|
| leer | `AVAILABLE` |
| gleich `latest_commit` | `INSTALLED` |
| ungleich `latest_commit` | `UPDATE` |

Ausnahme: Ein Modul mit Status `LOCAL` behält ihn, solange sein Commit auf GitHub nicht bekannt ist (7.1).

Ein Modul, das vor dem Store von Hand installiert wurde, hat keinen `installed_commit` und erscheint als `AVAILABLE`. Ein `install` setzt den Stand, ohne dass dafür etwas Besonderes nötig ist: Die `install.sql` der Module sind wiederholbar (`CREATE TABLE IF NOT EXISTS`, `INSERT IGNORE`, siehe [solutions.md](solutions.md)).

### 8.3 Datenzugriff in `store.py`

`store.py` ist ein Werkzeug in `tools/` und darf wie `metadata.py` `core` und `services` nutzen (siehe [architecture-test.md](architecture-test.md), 8.4). Die Tabelle liest und schreibt es mit FetchXML über `DatabaseServices.exec`, mit einem System-Login, nicht mit eigenem SQL. Die Logik für Adresse, Download und Auspacken liegt in einem Modul ohne Datenbankzugriff (`tools/module_store.py`), damit sie ohne Datenbank getestet werden kann.

## 9. Lesen über die API

- `api_module_source` wird in `api_table` registriert, mit Ansicht für die UI. Rechte nur für Admins (`api_group_permission`).
- Aktion `api_store_check` (Plugin der neuen Form): wie `store.py check`, für einen Admin aus der UI oder als Zeitplan (Timer), damit die Liste „Update verfügbar“ aktuell bleibt. Sie fragt nur GitHub ab und schreibt die Spalten aus 8.2, sie installiert nichts.
- Über den MCP-Server ist die Tabelle lesbar, wenn die Gruppe `mcp` das Leserecht bekommt (eigene Entscheidung).

Für die Aktion braucht die Fassade einen Weg zu GitHub. Vorschlag: Die Funktionen aus `tools/module_store.py` werden für `api_store_check` zu einem Hilfsmodul unter `plugins/` (nur Standardbibliothek, `urllib.request`), dann ist keine Erweiterung der Fassade nötig.

## 10. Tests

Ohne Datenbank und ohne Netz (`test/test_module_store.py`):

- Zerlegen von GitHub-Links (4.2): mit und ohne `tree/<ref>/<pfad>`, mit `.git`, ungültige Hosts und Pfade mit `..` werden abgelehnt.
- Auspacken eines selbst gebauten Archivs: nur `sub_path`, Wurzelverzeichnis, Einträge mit `..`, absolutem Pfad und Links werden übersprungen.
- Lesen von `solution.json`: mit `solution_id`, Ablehnung von `solition_id` mit Hinweis, fehlende Datei, ungültiges JSON, ID keine Zahl.
- Status aus `installed_commit`, `latest_commit` und `LOCAL` (8.2, 7.1).

Mit Datenbank (`test/test_store.py`): `check` und `install` mit einem gefälschten Download (lokales Archiv statt GitHub) und einem kleinen Test-Modul, danach Spalten in `api_module_source` und kopierte Plugins prüfen und wieder aufräumen. Dazu `solution.py -p` mit demselben Test-Modul aus einem Ordner: mit Katalog-Eintrag wird `LOCAL` und der Pfad gesetzt, ohne Eintrag bleibt der Katalog unverändert.

## 11. Einführung in Stufen

0. **Voraussetzung:** `solition_id` in `solution.json` von IoTSensorNet, tuxlog und restapi.bank auf `solution_id` korrigieren (Branches `fix/solution-id` vom 06.12.2026). Bisher liest kein Werkzeug das Feld, die Korrektur ändert also nichts am Verhalten.
1. **Tabellen und Katalog:** `api_module_source`, `api_module_source_status`, Vorbelegung (4.3), Registrierung in `api_table`.
2. **`solution.py` als Funktion** (7), bisheriger Aufruf bleibt, Eintrag des lokalen Stands im Katalog (7.1).
3. **`tools/module_store.py` und `tools/store.py`** mit `list`, `check`, `install`, `update`, `add`, `remove`, Tests aus 10.
4. **Aktion `api_store_check`** und Ansicht in der UI (9).

Nach Stufe 3 kann der Server ohne Git-Klone der Module auskommen. Die Klone dürfen bleiben, der Store nutzt sie nicht.

## 12. Offene Fragen

1. **Branch oder Tags?** Vorschlag: `ref` darf beides sein. Mit einem Branch installiert `update` immer den neuesten Commit, mit einem Tag einen festen Stand, bis man `ref` ändert. Ob die Module Versionen als Tags bekommen, entscheidet jedes Repository selbst.
2. **Abhängigkeiten:** z. B. `"requires": {"restapi": "<commit oder Version>"}` oder `"depends": [10000]` in `solution.json`. Dafür bräuchte die restapi selbst eine Version.
3. **Deinstallieren:** `uninstall.sql` je Modul, Plugins und `wwwroot`-Dateien des Moduls entfernen. Dafür müsste der Store sich merken, welche Dateien ein Modul kopiert hat.
4. **Installieren aus der UI:** nur, wenn es einen sicheren Weg für Neustart und Rückmeldung gibt. Vorerst nein (3).
5. **Weitere Kataloge:** eine JSON-Datei in einem Repository statt einzelner Zeilen, damit andere ihre Module anbieten können.
