# Spezifikation: Modul-Store

Stand: 06.12.2026 · Status: umgesetzt (Stufen 0 bis 3) · Repository: restapi (Core)

## 1. Problem

Ein Modul (Lösung) wie IoTSensorNet, tuxlog oder restapi.bank liegt in einem eigenen GitHub-Repository. Installiert wird es heute so (siehe [solutions.md](solutions.md)):

1. Repository auf den Server klonen bzw. mit `git pull` aktualisieren.
2. `python solution.py -p <ordner>` im Verzeichnis `tools/` der restapi.
3. Bei Bedarf `tools/metadata.py`, dann `tools/services.sh restart`.

Dabei fehlt einiges:

- **Kein Katalog:** Welche Module es gibt und wo sie liegen, steht nirgends in der restapi. `api_solution` kennt nur `id` und `name`.
- **Unterschiedlicher Aufbau:** Der Modulordner liegt mal in einem Unterverzeichnis (`IoTSensorNet/restapi/`, `tuxlog/restapi/`), mal im Wurzelverzeichnis des Repositorys (`restapi.bank/`).
- **Kein Stand:** Welcher Commit eines Moduls installiert ist, ist nicht bekannt. Ob es ein Update gibt, sieht man nur im Git-Arbeitsordner auf dem Server.
- **Arbeitsordner:** Für jedes Modul liegt ein Git-Klon auf dem Server, auf einem Branch, der zum Stand der restapi passen muss.

## 2. Ziel

- Eine Tabelle mit den Modulen und ihren GitHub-Adressen, einschließlich Unterverzeichnis.
- Installieren und Aktualisieren mit einem Befehl, ohne Git-Klon auf dem Server, mit demselben Werkzeug wie aus dem Dateisystem (`tools/solution.py`, wie ein Paketmanager, 7).
- Der installierte Stand jedes Moduls ist als Commit gespeichert, ein Update ist erkennbar.
- Die Installation selbst bleibt die von `solution.py` (gleiche Schritte, gleiche Architektur-Prüfung).
- **Installieren aus dem Dateisystem bleibt** (Anforderung vom 06.12.2026): `python solution.py -p <ordner>` funktioniert weiter wie bisher, für jedes Modul, auch für eines, das nicht im Katalog steht, z. B. während der Entwicklung (7.3).

## 3. Abgrenzung

- **Nur öffentliche Repositorys auf GitHub.** Private Repositorys gibt es vorerst nicht (entschieden am 06.12.2026). Ein Token ist deshalb nicht vorgesehen, die Downloads laufen ohne Anmeldung.
- **Kein Deinstallieren.** Dafür bräuchte jedes Modul ein eigenes `uninstall.sql`. Eigenes Thema (11).
- **Installieren nicht über das Web:** Die Installation führt SQL mit den Datenbank-Zugangsdaten aus `config.py` aus, kopiert Python-Code und braucht einen Neustart der Dienste. Sie läuft auf der Kommandozeile des Servers (7).
- **Keine Aktion und keine eigene UI für den Store** (nicht geplant, entschieden am 06.12.2026). Abfragen und Installieren laufen nur über `solution.py`. Die Tabelle ist über die normale Datenansicht lesbar (8).
- **Keine Abhängigkeiten zwischen Modulen** in der ersten Stufe (11).
- **Kein Aufräumen alter Dateien** (entschieden am 06.12.2026): `install` und `upgrade` kopieren nur. Wird ein Plugin in einem Modul entfernt oder umbenannt, bleibt die alte Datei in `plugins/` liegen und muss von Hand gelöscht werden. Ein Verzeichnis der kopierten Dateien je Modul gehört zum Deinstallieren (11.3).

## 4. Tabellen

Zwei Tabellen mit getrennten Aufgaben (entschieden am 06.12.2026):

- **`api_solution_store`:** der Katalog, also die Module, die es gibt, mit ihrer Adresse auf GitHub.
- **`api_solution`:** wie bisher nur die installierten Lösungen. Sie bekommt zusätzlich den installierten Stand.

Beide verbindet die Solution-ID aus `solution.json`: `api_solution_store.id` = `api_solution.id`, für IoTSensorNet also beide 10000. Die Katalog-Zeile ist eine 1:1-Ergänzung zu einer möglichen Zeile in `api_solution`. Ein Fremdschlüssel ist das nicht und darf auch keiner werden, denn ein Modul im Katalog muss nicht installiert sein.

**Namen der Felder** nach der Konvention der restapi (entschieden am 06.12.2026): Der Primärschlüssel heißt `id`. `solution_id` bedeutet wie in jeder anderen Tabelle (z. B. `api_event_handler`) die Lösung, aus der die Zeile kommt, mit Fremdschlüssel auf `api_solution(id)`. Es ist also nicht das Modul, das die Zeile beschreibt.

### 4.1 Katalog `api_solution_store`

| Spalte | Typ | Beispiel | Bedeutung |
|---|---|---|---|
| `id` | int, PK | 10000 | Solution-ID des Moduls aus `solution.json`, kein Verweis auf `api_solution` |
| `name` | varchar(50), eindeutig | IoTSensorNet | Name des Moduls. Auf der Kommandozeile gleichwertig zu `id` (7) |
| `description` | text, NULL | Sensoren, Aktoren, Displays | Beschreibung |
| `repo_url` | varchar(250) | `https://github.com/dk9mbs/IoTSensorNet` | Repository auf GitHub |
| `ref` | varchar(100) | `master` | Branch oder Tag, dessen neuester Commit installiert wird |
| `sub_path` | varchar(250) | `restapi` | Unterverzeichnis mit dem Modul, leer für das Wurzelverzeichnis |
| `latest_commit` | varchar(40), NULL | | neuester Commit von `ref` bei der letzten Prüfung |
| `checked_on` | datetime, NULL | | Zeitpunkt der letzten Prüfung |
| `status_id` | varchar(20) | `INSTALLED` | Verweis auf `api_solution_store_status` (4.3) |
| `status_info` | text, NULL | | Meldung der letzten Prüfung oder Installation, z. B. ein Fehlertext |
| `is_enabled` | smallint | -1 | Modul wird bei `update` und `upgrade` ohne Angabe berücksichtigt. `0` heißt: nicht mehr von GitHub verfolgen |
| `solution_id` | int, Standard `1`, FK auf `api_solution(id)` | 1 | Lösung, aus der die Zeile kommt: `1` (restapi) für die Vorbelegung, `2` (customizing) für Zeilen von `add`. Beide Zeilen legt `basedata.sql` auf jeder Instanz an, der Fremdschlüssel findet sein Ziel also immer |

Eine Zeile im Katalog kann man über die normale Datenansicht löschen, nichts verweist auf sie. Ein installiertes Modul bleibt dabei installiert.

### 4.2 Installierter Stand in `api_solution`

`api_solution` bekommt drei Spalten, mit `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` in `install/db/install.sql` wie die übrigen Erweiterungen dort:

| Spalte | Typ | Beispiel | Bedeutung |
|---|---|---|---|
| `installed_commit` | varchar(40), NULL | `e1bde1d…` | installierter Commit (voller SHA), leer wenn unbekannt |
| `installed_on` | datetime, NULL | | Zeitpunkt der Installation |
| `installed_from` | varchar(250), NULL | `github` oder `/home/dk9mbs/src/IoTSensorNet/restapi` | Quelle der letzten Installation: `github` über den Store, sonst der Ordner von `solution.py -p` (7.3) |

Eine Zeile in `api_solution` legt wie bisher nur die `install.sql` des Moduls an, der Store schreibt nur diese drei Spalten. Die Kern-Zeilen `1` (restapi), `2` (customizing) und `3` (system) bleiben unberührt.

### 4.3 Status (`api_solution_store_status`)

Der Status gehört zur Zeile im Katalog und ergibt sich aus dem Vergleich mit `api_solution` (Regeln in 7.4):

| id | Bedeutung |
|---|---|
| `AVAILABLE` | im Katalog, nicht installiert (keine Zeile in `api_solution`) |
| `INSTALLED` | installiert, `installed_commit` ist der neueste bekannte Stand |
| `UPDATE` | installiert, `latest_commit` ist neuer als `installed_commit` |
| `LOCAL` | installiert, aber aus dem Dateisystem (`solution.py -p`) oder vor dem Store von Hand, Stand auf GitHub nicht vergleichbar (7.3) |
| `ERROR` | letzte Prüfung oder Installation fehlgeschlagen, Text in `status_info` |

### 4.4 Adresse eines Moduls

`repo_url`, `ref` und `sub_path` sind getrennte Spalten. Beim Anlegen über die Kommandozeile (`solution.py add`, 7) darf man auch einen GitHub-Link auf das Verzeichnis angeben, der Store zerlegt ihn:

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

### 4.5 Vorbelegung

In `install/db/basedata.sql`, mit `INSERT IGNORE` in `api_solution_store`, Status `AVAILABLE`, `solution_id=1`. Jede neue Instanz bekommt diese Module damit im Katalog (entschieden am 06.12.2026). Eine selbst geänderte Adresse bleibt bei einem erneuten Einspielen erhalten.

| id | name | repo_url | ref | sub_path |
|---|---|---|---|---|
| 10000 | IoTSensorNet | `https://github.com/dk9mbs/IoTSensorNet` | `master` | `restapi` |
| 10001 | tuxlog | `https://github.com/dk9mbs/tuxlog` | `master` | `restapi` |
| 10003 | Kassenbuch | `https://github.com/dk9mbs/restapi.bank` | `main` | |
| 10007 | Entsorgungskalender | `https://github.com/dk9mbs/restapi.trashcalendar` | `main` | |

Ein Modul, das auf einer Instanz schon von Hand installiert ist, hat eine Zeile in `api_solution` ohne `installed_commit` und steht deshalb auf `LOCAL`, bis ein `install` den Stand setzt (7.2).

## 5. Herunterladen

Der Store nutzt kein `git`, sondern die öffentlichen Endpunkte von GitHub:

1. **Commit von `ref` bestimmen:** `GET https://api.github.com/repos/<owner>/<repo>/commits/<ref>` mit Header `Accept: application/vnd.github.sha` liefert den SHA als Text. Das ergibt `latest_commit`.
2. **Archiv dieses Commits laden:** `GET https://codeload.github.com/<owner>/<repo>/tar.gz/<sha>`.
3. **Nur das Unterverzeichnis auspacken:** Das Archiv enthält einen Ordner `<repo>-<sha>/`. Ausgepackt werden nur die Einträge unter `<repo>-<sha>/<sub_path>/`, in einen temporären Ordner.

Installiert wird immer der neueste Commit von `ref`, einen älteren Stand kann man nicht wählen (entschieden am 06.12.2026, kein `--commit`). Er wird aber als fester Commit geladen, nicht als „der gerade aktuelle Stand des Branches“. Prüfung und Installation sehen dadurch denselben Code, und `installed_commit` beschreibt genau, was installiert ist.

**Auspacken:** Nur reguläre Dateien und Verzeichnisse. Einträge mit absolutem Pfad, mit `..`, Links und Gerätedateien werden übersprungen. Ab Python 3.12 mit `tarfile`-Filter `data`, darunter mit eigener Prüfung derselben Regeln.

**Grenzen:** Zeitlimit je Anfrage (30 s), Größe des Archivs höchstens 50 MB. Ohne Anmeldung erlaubt die GitHub-API 60 Anfragen pro Stunde und IP. Ein `update` braucht eine Anfrage pro Modul, das reicht für den Betrieb.

## 6. Prüfen des Modulordners

Bevor installiert wird, prüft der Store den ausgepackten Ordner:

- `solution.json` muss vorhanden und gültiges JSON sein, mit `solution_id` (Zahl) und `solution_name`. Gelesen werden `solution_id` und, nur für `add`, `solution_name`. Die frühere Schreibweise `solition_id` ist ein Fehler: Ein Modul damit wird abgelehnt, mit einem Hinweis auf den richtigen Namen (entschieden am 06.12.2026). Die drei vorhandenen Module sind vorher korrigiert (10, Stufe 0).
- Bei `install <modul>` muss die `solution_id` aus `solution.json` gleich der `id` der Zeile in `api_solution_store` sein, sonst bricht der Store ab. So überschreibt kein Repository aus Versehen die Daten einer anderen Lösung.
- Die Architektur-Prüfung aus `solution.py` läuft wie bisher und meldet Warnungen (siehe [architecture-test.md](architecture-test.md), 7.5).

## 7. Ein Werkzeug: `tools/solution.py` als Paketmanager

Es gibt **ein** Skript für beide Quellen, wie ein Paketmanager unter Linux (`apt`, `dnf`): `tools/solution.py` installiert Module aus dem Dateisystem und aus dem Store, pflegt den Katalog und zeigt den Stand (Anforderung vom 06.12.2026). Ein eigenes `store.py` gibt es nicht.

```bash
cd /usr/local/restapi
. ./init.sh

# Katalog
python tools/solution.py list                    # Katalog und installierte Lösungen: Name, ID, Status, installiert, neuester Stand, Quelle
python tools/solution.py show <modul>            # Details eines Moduls (Adresse, Commits, status_info)
python tools/solution.py update                  # neueste Stände von GitHub abfragen (wie apt update), installiert nichts

# Installieren
python tools/solution.py install <modul> [...]   # aus dem Store, neuester Commit von ref (wie apt install)
python tools/solution.py upgrade [<modul> ...]   # installierte Module mit Status UPDATE neu installieren (wie apt upgrade)
python tools/solution.py install -p <ordner>     # aus dem Dateisystem (wie dpkg -i)

# Katalog pflegen
python tools/solution.py add <github-link> [--ref <ref>] [--sub-path <pfad>]
```

**`<modul>`** ist der Name (`tuxlog`, Groß- und Kleinschreibung egal) oder die `id` (`10001`) aus `api_solution_store`. Beides ist gleichwertig.

**`add`** lädt das Archiv einmal herunter und liest `solution_id` und `solution_name` aus `solution.json`, denn die ID ist vorher nicht bekannt. Fehlt die Zeile in `api_solution_store`, legt `add` sie mit `id` = `solution_id` aus `solution.json` und `solution_id=2` (customizing) an, mit `AVAILABLE` oder, wenn die Lösung schon installiert ist, mit `LOCAL`. Gibt es sie schon, überschreibt `add` nach Rückfrage `repo_url`, `ref` und `sub_path`, z. B. wenn ein Repository umgezogen ist.

**Kurzformen** für die beiden häufigsten Fälle:

| Kurzform | entspricht |
|---|---|
| `solution.py -p <ordner>` | `solution.py install -p <ordner>`, der bisherige Aufruf, unverändert |
| `solution.py -s <modul>` | `solution.py install <modul>` (aus dem Store) |

**Gemeinsame Optionen:** `--root <restapi>` (Standard: das Verzeichnis über `tools/`, `solution.py` muss nicht mehr aus `tools/` aufgerufen werden), `--yes` (keine Rückfrage), `--dry-run` (nur anzeigen, was passieren würde: Modul, Commit, Quelle, Warnungen der Architektur-Prüfung).

**Rückfrage:** `install <modul>` und `upgrade` zeigen vor dem Installieren Modul, Quelle und Commit und fragen nach, wie `apt`. `--yes` überspringt das, z. B. in Skripten. `install -p` (und die Kurzform `-p`) installiert ohne Rückfrage, wie der Aufruf vor dem Store (entschieden am 06.12.2026).

**Danach** wie bisher: wenn sich Tabellen oder Felder geändert haben `tools/metadata.py`, dann `tools/services.sh restart`. `solution.py` gibt diese Schritte am Ende als Hinweis aus, führt sie aber nicht selbst aus.

**Rückgabewert:** `0` OK, `1` Fehler beim Installieren oder Abfragen, `2` falscher Aufruf. Warnungen der Architektur-Prüfung ändern den Rückgabewert nicht.

**Kein `forget`** (entschieden am 06.12.2026): Soll ein Modul nicht mehr von GitHub verfolgt werden, setzt man `is_enabled=0` oder löscht die Zeile in `api_solution_store` über die normale Datenansicht. Eine neue Adresse setzt `add` oder die Datenansicht. `remove` (Modul deinstallieren) gibt es erst mit offener Frage 11.3.

### 7.1 Architektur

Drei Teile, die sich getrennt testen lassen:

```
tools/solution.py          Kommandozeile: Argumente, Rückfragen, Ausgabe, Rückgabewert
   │
   ├── Befehle             cmd_list / cmd_show / cmd_update / cmd_install / cmd_upgrade / cmd_add
   │      │
   │      ├── tools/module_store.py   GitHub und Dateien, ohne Datenbank (7.1.1)
   │      ├── tools/module_catalog.py api_solution_store und Stand in api_solution (7.1.2)
   │      └── install_folder()        die eigentliche Installation (7.1.3)
```

#### 7.1.1 `tools/module_store.py`: ohne Datenbank

Reine Funktionen, nur Standardbibliothek, ohne `config.py` und ohne `core`:

| Funktion | Aufgabe |
|---|---|
| `parse_github_url(link)` → `(repo_url, ref, sub_path)` | Link zerlegen und prüfen (4.4) |
| `resolve_commit(repo_url, ref, fetch=...)` → SHA | eine Anfrage an die GitHub-API (5, Schritt 1) |
| `download(repo_url, sha, sub_path, target, fetch=...)` | Archiv laden und nur `sub_path` auspacken (5, Schritte 2 und 3) |
| `read_solution_json(folder)` → `(solution_id, name)` | Prüfung aus 6 |
| `local_commit(folder)` → `(sha, branch, dirty)` | Stand eines Git-Arbeitsordners (7.3), `None` ohne Git |
| `status_for(installed_commit, latest_commit, installed_from)` | Statusregel aus 7.4 |

Netzwerkzugriff gibt es nur in `resolve_commit` und `download`. Beide bekommen die Funktion zum Laden als Parameter `fetch` (Standard: `urllib.request`), die Tests geben stattdessen ein lokales Archiv. So laufen die Tests aus 9 ohne Netz und ohne Datenbank.

#### 7.1.2 `tools/module_catalog.py`: Katalog

Ein eigenes Modul (Entscheidung vom 06.12.2026) mit einer kleinen Klasse `Catalog(context)` mit `find(modul)` (Name oder `id` im Katalog), `all()`, `save(id, **spalten)` und `add(id, name, repo_url, ref, sub_path)` für `api_solution_store` sowie `installed(id)` und `set_installed(id, commit, source)` für die drei Spalten in `api_solution`. Gelöscht wird nichts.

- **Datenzugriff** mit FetchXML über `FetchXmlParser` und `DatabaseServices.exec`, wie in `tools/metadata.py`. `solution.py` ist ein Werkzeug in `tools/` und darf `core` und `services` nutzen (siehe [architecture-test.md](architecture-test.md), 8.4). Kein eigenes SQL.
- **Context** aus einem System-Login (`AppInfo.init`, `AppInfo.system_credentials()`). Er wird nach jedem Befehl committet und abgemeldet.
- **Erst nach `install.sql` öffnen:** Die Zeile in `api_solution` legt erst die `install.sql` des Moduls an, und auf einer älteren Instanz fehlen Tabelle und Spalten des Stores, bis die restapi neu eingespielt ist. Fehlen sie, läuft `install -p` trotzdem, nur ohne Eintrag des Stands, mit einem Hinweis.
- **Eigenes Modul**, damit `solution.py` nur noch die Kommandozeile enthält und die Tests mit Datenbank den Katalog direkt nutzen können, ohne die Kommandozeile zu laden. `module_store.py` kennt den Katalog nicht, die Verbindung stellen die Befehle in `solution.py` her.

#### 7.1.3 `install_folder(path, root, warn)`

Die bisherigen Schritte von `solution.py` als Funktion, ohne Seiteneffekte beim Laden des Moduls:

1. `solution.json` prüfen (`module_store.read_solution_json`, 6).
2. Architektur-Prüfung der Plugins (`architecture.check_file`), Warnungen über `warn` sammeln.
3. `install.sql` mit dem `mysql`-Client.
4. `api_proc_prepare_api_tables()`.
5. Plugins nach `<restapi>/plugins/`, `wwwroot/` nach `<restapi>/wwwroot/` kopieren.

Gegenüber heute ändert sich:

- **Erst prüfen, dann installieren.** Heute läuft `install.sql` vor der Architektur-Prüfung. Neu kommen die Prüfungen (Schritte 1 und 2) zuerst. Warnungen bleiben Warnungen, aber ein ungültiges `solution.json` bricht ab, bevor die Datenbank geändert wird.
- **Fehler als Exception** (`InstallError` mit Text) statt `sys.exit()`, damit der Aufrufer `ERROR` in den Katalog schreiben kann.
- **Zugangsdaten für den `mysql`-Client** kommen aus einer temporären Optionsdatei (`--defaults-extra-file`, nur für den aufrufenden Benutzer lesbar, nach dem Aufruf gelöscht), nicht als Argumente auf der Kommandozeile.

#### 7.1.4 Kommandozeile

- `argparse` mit Unterbefehlen. Vor dem Parsen übersetzt `solution.py` die Kurzformen: `-p <ordner>` → `install -p <ordner>`, `-s <modul>` → `install <modul>`. Der bisherige Aufruf funktioniert damit unverändert.
- Jeder Befehl ist eine Funktion `cmd_<befehl>(args, ...)` und gibt den Rückgabewert zurück (`0` OK, `1` Fehler, `2` falscher Aufruf).
- `main(argv)` ist aufrufbar wie in `tools/architecture.py`, die Tests rufen `main([...])` direkt auf.
- `--dry-run` läuft bis vor Schritt 3 von `install_folder`: Commit bestimmen, laden, prüfen, anzeigen. `--yes` überspringt die Rückfrage.

#### 7.1.5 Zusammenspiel bei `install <modul>`

```
cmd_install
  ├─ catalog.find(modul)                      Zeile aus api_solution_store, Adresse
  ├─ module_store.resolve_commit(...)         SHA von ref
  ├─ module_store.download(...) → tmp/        nur sub_path
  ├─ module_store.read_solution_json(tmp)     solution_id gleich id im Katalog?
  ├─ Rückfrage (außer --yes, Ende bei --dry-run)
  ├─ install_folder(tmp, root)                prüfen, install.sql, kopieren
  ├─ catalog.set_installed(id, SHA, 'github')
  ├─ catalog.save(id, latest_commit=SHA, status_id='INSTALLED', ...)
  └─ tmp/ löschen, Hinweis auf metadata.py und tools/services.sh restart
```

`install -p <ordner>` lässt `resolve_commit` und `download` weg und nimmt den Stand aus `module_store.local_commit(ordner)` (7.3).

### 7.2 `install <modul>`: aus dem Store

1. Zeile aus `api_solution_store` lesen (Name oder `id`). Fehlt sie, Abbruch mit Hinweis auf `add`.
2. Commit bestimmen (5, Schritt 1).
3. Archiv laden und `sub_path` in einen temporären Ordner auspacken (5).
4. Modulordner prüfen (6).
5. `install_folder(ordner, root)` (7.1.3).
6. In `api_solution`: `installed_commit`, `installed_on`, `installed_from=github`. In `api_solution_store`: `latest_commit`, `status_id=INSTALLED`, Warnungen in `status_info`.
7. Temporären Ordner löschen.

Bei einem Fehler in Schritt 2 bis 5: `status_id=ERROR`, Text in `status_info`, `installed_commit` bleibt unverändert, Rückgabewert 1.

Ein Modul, das vor dem Store von Hand installiert wurde, hat keinen `installed_commit` und erscheint als `LOCAL`. `install <modul>` setzt den Stand, ohne dass dafür etwas Besonderes nötig ist: Die `install.sql` der Module sind wiederholbar (`CREATE TABLE IF NOT EXISTS`, `INSERT IGNORE`, siehe [solutions.md](solutions.md)).

### 7.3 `install -p <ordner>`: aus dem Dateisystem

Der Weg für Module, die schon auf dem Server liegen: ein eigener Git-Klon, ein Modul in Entwicklung oder eines, das nicht auf GitHub liegt. Es braucht keine Adresse im Katalog und kein Netz. Die Prüfung von `solution.json` (6) gilt genauso.

Nach einer erfolgreichen Installation trägt `solution.py` den Stand in die Zeile der Lösung in `api_solution` ein. Die Zeile gibt es immer, weil die `install.sql` des Moduls sie anlegt:

| Spalte | Wert |
|---|---|
| `installed_from` | der absolute Pfad des Ordners |
| `installed_commit` | Commit des Ordners, wenn er in einem Git-Arbeitsordner liegt und keine ungespeicherten Änderungen hat (`git rev-parse HEAD`, `git status --porcelain`), sonst leer |
| `installed_on` | jetzt |

Steht das Modul auch im Katalog, setzt `solution.py` dort `status_id=LOCAL` und in `status_info` einen Hinweis, z. B. „lokal installiert, Branch features/x, Änderungen nicht committet“.

Ohne Zeile im Katalog bleibt die Lösung ein reines Dateisystem-Modul: `list` zeigt sie mit ihrer Quelle, `update` und `upgrade` kennen sie nicht. In den Katalog kommt sie mit `add`.

Ein Modul mit Status `LOCAL`:

- `update` vergleicht `installed_commit` mit dem Stand auf GitHub, wenn ein Commit bekannt ist, und setzt dann `INSTALLED` oder `UPDATE`. Sonst bleibt `LOCAL`.
- `upgrade` ohne Angabe lässt es aus, damit ein Stand aus der Entwicklung nicht ungefragt überschrieben wird. Ein ausdrückliches `install <modul>` installiert wieder von GitHub und setzt `installed_from=github`.

### 7.4 `update`: Stand abfragen

Für jedes aktive Modul in `api_solution_store` den Commit von `ref` abfragen und `latest_commit`, `checked_on` setzen. Der Status ergibt sich aus der Zeile mit derselben ID in `api_solution`:

| `api_solution` | Status |
|---|---|
| keine Zeile | `AVAILABLE` |
| `installed_commit` leer | `LOCAL` (aus dem Dateisystem mit ungespeicherten Änderungen oder vor dem Store von Hand installiert) |
| `installed_commit` gleich `latest_commit` | `INSTALLED` |
| `installed_commit` ungleich `latest_commit` | `UPDATE` |

Am Ende gibt `update` aus, wie viele Module ein Update haben, und den Befehl dafür (`solution.py upgrade`).

## 8. Lesen über die API

- `api_solution_store` und `api_solution_store_status` werden in `api_table` registriert, `status_id` als Verweis auf den Status. `api_solution` ist schon registriert (id 25), dort kommen die drei neuen Spalten in `api_table_field` dazu. Rechte nur für Admins. Damit sind Katalog und Stand über `/v1.0/data` und die normale Datenansicht lesbar, so wie `solution.py update` sie zuletzt geschrieben hat.
- **MCP:** Die Gruppe `mcp` (id 101) bekommt in `basedata.sql` das Leserecht (`mode_read`) auf `api_solution_store`, `api_solution_store_status` und `api_solution`, wie heute für `api_table` und `api_mcp_tool` (entschieden am 06.12.2026). Damit ist der Stand der Module über den MCP-Server abfragbar, ändern lässt er sich darüber nicht.
- Eine Aktion, die GitHub aus der restapi heraus abfragt, und eine eigene Oberfläche für den Store sind nicht geplant (3).

## 9. Tests

Ohne Datenbank und ohne Netz (`test/test_module_store.py`):

- Zerlegen von GitHub-Links (4.4): mit und ohne `tree/<ref>/<pfad>`, mit `.git`, ungültige Hosts und Pfade mit `..` werden abgelehnt.
- Auspacken eines selbst gebauten Archivs: nur `sub_path`, Wurzelverzeichnis, Einträge mit `..`, absolutem Pfad und Links werden übersprungen.
- Lesen von `solution.json`: mit `solution_id`, Ablehnung von `solition_id` mit Hinweis, fehlende Datei, ungültiges JSON, ID keine Zahl.
- Status aus `installed_commit`, `latest_commit` und `LOCAL` (7.4, 7.3).
- Kommandozeile: Zerlegen der Aufrufe, Kurzformen `-p` und `-s`, falscher Aufruf mit Rückgabewert 2.

Mit Datenbank (`test/test_solution_store.py`): `Catalog` aus `tools/module_catalog.py` direkt (anlegen, nach Name und `id` finden, speichern, Stand in `api_solution` setzen), außerdem `update` und `install <modul>` mit einem gefälschten Download (lokales Archiv statt GitHub) und einem kleinen Test-Modul, danach die Zeilen der Test-Lösung in `api_solution_store` und `api_solution` sowie kopierte Plugins prüfen und wieder aufräumen. Dazu `install -p` mit demselben Test-Modul aus einem Ordner: Pfad in `api_solution`, mit Katalog-Zeile zusätzlich `LOCAL`, ohne Katalog-Zeile bleibt der Katalog unverändert.

## 10. Einführung in Stufen

0. **Voraussetzung:** `solition_id` in `solution.json` von IoTSensorNet, tuxlog und restapi.bank auf `solution_id` korrigieren. Bisher liest kein Werkzeug das Feld, die Korrektur ändert also nichts am Verhalten. Erledigt am 06.12.2026 (IoTSensorNet `fb29f5e`, tuxlog `ba68ccc`, restapi.bank `b478bb5`).
1. **Tabellen und Katalog:** `api_solution_store`, `api_solution_store_status`, drei neue Spalten in `api_solution`, Vorbelegung (4.5), Registrierung in `api_table`/`api_table_field`, Leserecht für die Gruppe `mcp` (8).
2. **`solution.py` umbauen:** Funktion `install_folder()`, Unterbefehle mit `install -p` und der Kurzform `-p` (bisheriger Aufruf bleibt), `tools/module_catalog.py`, Eintrag des lokalen Stands im Katalog (7.3), `list`, `show`.
3. **Store in `solution.py`:** `tools/module_store.py`, Unterbefehle `update`, `install <modul>`/`-s`, `upgrade`, `add`, Tests aus 9.

Stufen 1 bis 3 sind umgesetzt (06.12.2026). Abweichungen und Ergänzungen gegenüber dem Text oben:

- `api_solution_store.sub_path` darf `NULL` sein und steht dann wie `''` für das Wurzelverzeichnis. FetchXML speichert einen leeren Wert als `NULL`.
- `module_store.status_for()` hat einen vierten Parameter `installed` (gibt es eine Zeile in `api_solution`?). Ohne bekannten `latest_commit` gilt `INSTALLED` bei `installed_from=github`, sonst `LOCAL`.
- `module_store.default_branch()` fragt den Standard-Branch für `add` ohne `ref` ab (eine weitere Anfrage an die GitHub-API).
- `update <modul> ...` fragt nur die genannten Module ab, auch wenn `is_enabled=0`. `list` zeigt die Kern-Lösungen 1 bis 3 nicht.
- `local_commit()` wertet `git status --porcelain` nur für den Modulordner aus. Änderungen an anderer Stelle im Repository (z. B. Firmware) machen den Stand nicht ungültig.
- Die Felder der drei Tabellen legt `basedata.sql` mit Beschriftung an (`api_table` 56 `api_solution_store`, 57 `api_solution_store_status`), damit sie vor dem nächsten `tools/metadata.py` lesbar sind.

Nach Stufe 3 kann der Server ohne Git-Klone der Module auskommen. Die Klone dürfen bleiben, der Store nutzt sie nicht.

## 11. Offene Fragen

1. **Branch oder Tags?** Vorschlag: `ref` darf beides sein. Mit einem Branch installiert `update` immer den neuesten Commit, mit einem Tag einen festen Stand, bis man `ref` ändert. Ob die Module Versionen als Tags bekommen, entscheidet jedes Repository selbst.
2. **Abhängigkeiten:** z. B. `"requires": {"restapi": "<commit oder Version>"}` oder `"depends": [10000]` in `solution.json`. Dafür bräuchte die restapi selbst eine Version.
3. **Deinstallieren:** `uninstall.sql` je Modul, Plugins und `wwwroot`-Dateien des Moduls entfernen. Dafür müsste der Store sich merken, welche Dateien ein Modul kopiert hat.
4. **Weitere Kataloge:** eine JSON-Datei in einem Repository statt einzelner Zeilen, damit andere ihre Module anbieten können.
