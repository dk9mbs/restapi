# Installation

Diese Anleitung beschreibt die Installation von Anfang an: zuerst die restapi selbst, dann die Aktualisierung einer bestehenden Instanz, danach die Module (Lösungen wie IoTSensorNet, tuxlog oder das Kassenbuch) aus dem Modul-Store oder aus dem Dateisystem.

Hintergrund und Entscheidungen zum Modul-Store stehen in [module-store.md](module-store.md). Den Aufbau eines Moduls und die Regeln für `install.sql` und `plugins/` beschreibt [solutions.md](solutions.md).

## 1. Überblick

| Was | Werkzeug | Abschnitt |
|---|---|---|
| restapi neu installieren | `install.sh` | 3 |
| restapi aktualisieren | `git pull`, `install.sh` | 4 |
| Modul aus dem Store installieren | `tools/solution.py install <modul>` | 5.2 |
| Module aktualisieren | `tools/solution.py update`, `upgrade` | 5.3 |
| Modul in den Katalog aufnehmen | `tools/solution.py add <github-link>` | 5.4 |
| Modul aus einem Ordner installieren | `tools/solution.py -p <ordner>` | 5.5 |

Alle Befehle laufen auf der Kommandozeile des Servers, im Verzeichnis der restapi (im Folgenden `/usr/local/restapi`) und mit dem Benutzer, dem dieses Verzeichnis gehört. Über das Web lässt sich nichts installieren.

## 2. Voraussetzungen

- Debian (Bullseye oder Bookworm) mit Python 3.11 und `python3.11-venv`. `install.sh` installiert das Paket bei Bedarf mit `sudo apt`.
- MariaDB (oder MySQL) mit einem Benutzer, der die Datenbank der Instanz anlegen darf. Die SQL-Skripte nutzen MariaDB-Syntax wie `ADD COLUMN IF NOT EXISTS`.
- Der Kommandozeilen-Client `mysql` im `PATH`. `install.sh` und `tools/solution.py` spielen damit die SQL-Skripte ein.
- `git`, um die restapi zu holen. Für Module aus dem Store ist `git` nicht nötig.
- `sudo`-Rechte für `install.sh`: Es schreibt nach `/etc/restapi/`, `/etc/systemd/system/` und `/var/restapi/`.
- Für den Modul-Store: ausgehende HTTPS-Verbindungen zu `api.github.com` und `codeload.github.com`.
- Optional für den Betrieb: Apache 2 als Reverse-Proxy (Beispiele in `examples/apache2/`). Bei HTTPS muss Apache `RequestHeader set X-Forwarded-Proto "https"` setzen (Modul `headers`), sonst leiten Suche und Formulare auf http um.

## 3. restapi neu installieren

### 3.1 Quellen holen

```bash
cd /usr/local
git clone https://github.com/dk9mbs/restapi.git
cd restapi
```

### 3.2 `config.py` anlegen

`config.py` steht nicht unter Versionskontrolle. Vorlage ist `config.skelet`:

```bash
cp config.skelet config.py
nano config.py
```

| Abschnitt | Inhalt |
|---|---|
| `mysql` | Benutzer, Passwort, Host und Name der Datenbank. Die Datenbank legt `install.sh` an, wenn es sie noch nicht gibt |
| `instance` | `id` der Instanz, z. B. `dev`, `test` oder `prod`. Sie steckt in den Namen der Dienste (`restapi.<id>.service`) und Dateien unter `/etc/restapi/` |
| `server` | Host und Port des Entwicklungsservers (`python restapi.py`). Optional `secret_key`: Schlüssel für die Session-Cookies, z. B. aus `openssl rand -hex 32`. Ohne Angabe wird er aus `jwt.secret` abgeleitet. Ein neuer Schlüssel meldet alle Browser-Sitzungen ab |
| `plugin` | `root`: weiteres Verzeichnis im `PYTHONPATH` für Plugins, die nicht nach `plugins/` kopiert werden |
| `ui` | `wwwroot`: Verzeichnis der Templates und statischen Dateien |
| `jwt` | Pflicht. `secret` mit mindestens 32 Byte, z. B. aus `openssl rand -hex 32` |
| `uwsgi` | Optional: Prozesse, Threads, Zeitlimits (siehe README und [uwsgi-threads.md](uwsgi-threads.md)) |

### 3.3 `install.sh` ausführen

```bash
./install.sh root password
```

Die beiden Argumente sind Benutzer und Passwort der restapi (nicht der Datenbank). `tools/metadata.py` meldet sich damit an. Bei einer neuen Datenbank legt `basedata.sql` den Benutzer `root` mit dem Passwort `password` an. Ändere das Passwort nach der Installation.

`install.sh` bricht beim ersten Fehler ab und macht der Reihe nach Folgendes:

1. **Python-Umgebung:** `init.sh` legt `venv/restapi` an und installiert die Pakete aus `install/python/debian/<version>/requirements.txt`.
2. **Datenbank:** Sie wird angelegt, falls nötig. Dann spielt `install.sh` `install/db/install.sql` (Tabellen, Prozeduren) und `install/db/basedata.sql` (Grunddaten, Metadaten, Benutzer, Katalog des Modul-Stores) ein.
3. **Metadaten-Cache:** `tools/metadata.py` liest die Spalten aller Tabellen aus `api_table` in `api_table_field` ein und schreibt `shared/model.py`. Fehlende Feldnamen (`field_name`) setzt es dabei gleich mit, für neue Tabellen eines Moduls genügt deshalb `metadata.py` allein. Danach läuft `install/db/post_metacache.sql`.
4. **Verzeichnisse:** `plugins/`, `formatter/`, `wwwroot/portal`, `wwwroot/templates/solutions` und das Spool-Verzeichnis unter `/var/restapi/<id>/`.
5. **Dienste:** Es schreibt `/etc/restapi/uwsgi.<id>.ini` und die systemd-Units `restapi.<id>.service` (uwsgi), `restapi-dev.<id>.service` (Entwicklungsserver), `restapi-timer.<id>.service`, `restapi-msg.<id>.service` und `restapi-mcp.<id>.service`.
6. **MCP-Server:** Es legt `venv/mcp` an und schreibt einmalig `/etc/restapi/mcp.<id>.env` mit dem API-Key des Benutzers `mcp` (siehe [mcp-docs.md](mcp-docs.md)).

### 3.4 Dienste starten

```bash
sudo systemctl enable restapi.<id>.service restapi-timer.<id>.service restapi-msg.<id>.service restapi-mcp.<id>.service
tools/services.sh start
```

`tools/services.sh start|stop|restart` steuert alle Dienste der Instanz auf einmal. Die Instanz-ID liest es aus `config.py`. Mit `"standalone": 1` im Abschnitt `instance` (Entwicklungssystem) steuert es `restapi-dev` (Flask-Entwicklungsserver) statt `restapi` (uwsgi), siehe [spec_services_standalone.md](spec_services_standalone.md). Eigene Schritte nach dem Start oder Stopp gehören als Hook nach `tools/services.d/`, siehe [spec_services_hooks.md](spec_services_hooks.md). uwsgi hört laut `uwsgi.<id>.ini` auf Port 8881. Davor gehört ein Reverse-Proxy, z. B. Apache mit den Beispielen aus `examples/apache2/`.

### 3.5 Prüfen

```bash
. ./init.sh
python tools/solution.py list
```

`list` meldet sich mit dem Systembenutzer an der Datenbank an und zeigt den Katalog des Modul-Stores. Nach einer neuen Installation stehen dort IoTSensorNet, tuxlog, Kassenbuch und Entsorgungskalender mit dem Status `AVAILABLE`. Damit funktionieren `config.py`, die Datenbank und die Tabellen des Stores.

## 4. restapi aktualisieren

```bash
cd /usr/local/restapi
git pull
./install.sh root <passwort>
tools/services.sh restart
```

`install.sh` lässt sich beliebig oft ausführen. Die SQL-Skripte legen nur an, was fehlt (`CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, `INSERT IGNORE`), und ändern keine Daten der Module. Eine selbst geänderte Adresse im Katalog des Modul-Stores bleibt erhalten. `/etc/restapi/mcp.<id>.env` wird nicht überschrieben.

Wer `install.sh` nicht komplett laufen lassen will (es schreibt auch die Units neu und ruft `apt` auf), spielt nur die Datenbank-Schritte ein:

```bash
. ./init.sh
mysql -u<db_user> -p -h<db_host> <datenbank> < install/db/install.sql
mysql -u<db_user> -p -h<db_host> <datenbank> < install/db/basedata.sql
python tools/metadata.py -u root -p <passwort>
mysql -u<db_user> -p -h<db_host> <datenbank> < install/db/post_metacache.sql
tools/services.sh restart
```

**Instanz vor dem Modul-Store:** Eine Instanz, die vor dem Modul-Store installiert wurde, hat die Tabellen `api_solution_store` und `api_solution_store_status` und die Spalten `installed_*` in `api_solution` noch nicht. Erst die Aktualisierung oben legt sie an. Bis dahin funktioniert nur `solution.py -p <ordner>`, und zwar ohne Eintrag des installierten Stands. Alle anderen Befehle brechen mit einem Hinweis auf `install.sh` ab.

## 5. Module installieren

### 5.1 Grundlagen

Ein Modul liegt in einem eigenen Repository auf GitHub, entweder im Wurzelverzeichnis (restapi.bank) oder in einem Unterverzeichnis (`IoTSensorNet/restapi/`). Der Katalog `api_solution_store` kennt für jedes Modul:

| Spalte | Beispiel | Bedeutung |
|---|---|---|
| `id` | 10000 | Solution-ID aus `solution.json` |
| `name` | IoTSensorNet | Name, auf der Kommandozeile gleichwertig zur ID |
| `repo_url` | `https://github.com/dk9mbs/IoTSensorNet` | Repository |
| `ref` | `master` | Branch oder Tag, dessen neuester Commit installiert wird |
| `sub_path` | `restapi` | Unterverzeichnis des Moduls, leer für das Wurzelverzeichnis |
| `latest_commit`, `checked_on` | | neuester Commit bei der letzten Prüfung |
| `status_id` | `INSTALLED` | Status, siehe unten |
| `status_info` | | Meldung der letzten Prüfung oder Installation, z. B. ein Fehlertext |
| `is_enabled` | -1 | `0`: `update` und `upgrade` ohne Angabe lassen das Modul aus |

Den installierten Stand trägt `solution.py` in die Zeile der Lösung in `api_solution` ein: `installed_commit` (voller SHA oder leer), `installed_on` und `installed_from` (`github` oder der Ordner bei `-p`).

**Status:**

| Status | Bedeutung | Nächster Schritt |
|---|---|---|
| `AVAILABLE` | im Katalog, nicht installiert | `install <modul>` |
| `INSTALLED` | installiert, neuester bekannter Stand | nichts |
| `UPDATE` | auf GitHub gibt es einen neueren Commit | `upgrade` |
| `LOCAL` | aus dem Dateisystem oder vor dem Store von Hand installiert | `install <modul>`, um auf den Stand von GitHub zu wechseln |
| `ERROR` | letzte Prüfung oder Installation fehlgeschlagen | `show <modul>` zeigt den Fehler |

Der Status ist der Stand der letzten Prüfung. Ob es auf GitHub etwas Neues gibt, fragt erst `update` ab.

Für alle Befehle gilt:

```bash
cd /usr/local/restapi
. ./init.sh
python tools/solution.py <befehl> ...
```

`<modul>` ist der Name (`tuxlog`, Groß- und Kleinschreibung egal) oder die ID (`10001`). `solution.py` muss nicht aus `tools/` aufgerufen werden. Mit `--root <pfad>` lässt sich eine andere restapi angeben. Deren `config.py` gilt dann, und die Dateien werden dorthin kopiert.

### 5.2 Erstes Modul aus dem Store installieren

**1. Katalog ansehen:**

```bash
python tools/solution.py list
```

```
    ID  Name                 Status     Installed   Latest      Source
 10000  IoTSensorNet         AVAILABLE  -           -           -
 10001  tuxlog               AVAILABLE  -           -           -
 10003  Kassenbuch           AVAILABLE  -           -           -
 10007  Entsorgungskalender  AVAILABLE  -           -           -
```

`list` zeigt den Katalog und zusätzlich Lösungen, die installiert sind, aber nicht im Katalog stehen (Status `-`). Die Kern-Lösungen 1 bis 3 (restapi, customizing, system) fehlen in der Liste.

**2. Neueste Stände abfragen:**

```bash
python tools/solution.py update
```

`update` fragt für jedes aktive Modul den neuesten Commit von `ref` bei GitHub ab, setzt `latest_commit`, `checked_on` und den Status. Installiert wird nichts. Mit Modulnamen (`update tuxlog`) prüft es nur diese, auch wenn sie deaktiviert sind.

**3. Ausprobieren ohne zu installieren:**

```bash
python tools/solution.py install IoTSensorNet --dry-run
```

`--dry-run` lädt das Modul in einen temporären Ordner, prüft `solution.json` und die Architektur der Plugins und zeigt Modul, Quelle, Commit und Warnungen. Datenbank und Dateien bleiben unverändert.

**4. Installieren:**

```bash
python tools/solution.py install IoTSensorNet
# oder kurz:
python tools/solution.py -s IoTSensorNet
```

Mehrere Module gehen in einem Aufruf: `install IoTSensorNet tuxlog`. Vor jedem Modul zeigt `solution.py` Modul, Quelle und Commit und fragt nach (`[y/N]`, auch `j` geht). `--yes` überspringt die Frage.

Ablauf je Modul:

1. Zeile aus dem Katalog lesen. Fehlt das Modul, bricht `solution.py` mit einem Hinweis auf `add` ab.
2. Neuesten Commit von `ref` bei GitHub bestimmen.
3. Archiv genau dieses Commits laden (höchstens 50 MB, 30 s Zeitlimit) und nur `sub_path` in einen temporären Ordner auspacken. Links, Gerätedateien, absolute Pfade und `..` werden übersprungen.
4. `solution.json` prüfen: `solution_id` muss gleich der ID im Katalog sein. Sonst Abbruch, damit kein Repository die Daten einer anderen Lösung überschreibt.
5. Architektur-Prüfung der Plugins, nur Warnungen.
6. Nach der Rückfrage: `database/install.sql` mit dem `mysql`-Client, dann `api_proc_prepare_api_tables()`, dann `plugins/` und `wwwroot/` kopieren.
7. In `api_solution`: `installed_commit`, `installed_on`, `installed_from=github`. Im Katalog: `latest_commit`, Status `INSTALLED`, Warnungen in `status_info`.
8. Temporären Ordner löschen.

Schlägt Schritt 2 bis 6 fehl, steht das Modul auf `ERROR` mit dem Text in `status_info`, und `installed_commit` bleibt unverändert.

**5. Metadaten und Neustart:**

```bash
python tools/metadata.py -u root -p <passwort>    # wenn das Modul Tabellen oder Felder anlegt oder ändert
tools/services.sh restart                              # immer
```

`solution.py` gibt diese beiden Schritte am Ende als Hinweis aus, führt sie aber nicht selbst aus. Ohne Neustart laufen weiter die alten Plugins, denn jeder Worker lädt ein Plugin-Modul nur einmal. Bei einem neuen Modul ist `metadata.py` praktisch immer nötig.

**6. Prüfen:**

```bash
python tools/solution.py show IoTSensorNet
```

```
Module..........: IoTSensorNet (10000)
Description.....: Sensoren, Aktoren, Displays
Repository......: https://github.com/dk9mbs/IoTSensorNet
Ref.............: master
Sub path........: restapi
Latest commit...: fb29f5e19cdc97a510ee511a169c426405205e13
Checked on......: 2026-12-06T18:30:12
Status..........: INSTALLED
Enabled.........: yes
Catalog row of..: solution 1
Installed commit: fb29f5e19cdc97a510ee511a169c426405205e13
Installed on....: 2026-12-06T18:30:15
Installed from..: github
```

Katalog und Stand sind auch über die normale Datenansicht und `/v1.0/data` lesbar (`api_solution_store`, `api_solution`), für Admins und lesend für die Gruppe `mcp`.

### 5.3 Module aktualisieren

```bash
python tools/solution.py update       # neueste Stände abfragen
python tools/solution.py upgrade      # alle Module mit Status UPDATE neu installieren
python tools/metadata.py -u root -p <passwort>    # bei geänderten Tabellen
tools/services.sh restart
```

`update` zählt am Ende die Module mit Update. `upgrade` installiert sie wie `install` (gleiche Schritte, gleiche Rückfrage). Ohne Angabe nimmt `upgrade` nur aktive Module mit Status `UPDATE`. Module mit `LOCAL` lässt es aus, damit ein Stand aus der Entwicklung nicht ungefragt überschrieben wird. Mit Namen (`upgrade tuxlog`) nimmt es nur diese und sagt bei den anderen, warum nichts zu tun ist.

Installiert wird immer der neueste Commit von `ref`. Einen älteren Stand kann man nicht wählen. Wer einen festen Stand will, setzt `ref` auf einen Tag (siehe 5.4).

Die `install.sql` der Module müssen mehrfach ausführbar sein (siehe [solutions.md](solutions.md)), denn bei jedem Upgrade läuft das ganze Skript erneut.

### 5.4 Modul in den Katalog aufnehmen oder Adresse ändern

```bash
# Unterverzeichnis über den Link auf GitHub
python tools/solution.py add https://github.com/dk9mbs/IoTSensorNet/tree/master/restapi

# Modul im Wurzelverzeichnis, Standard-Branch des Repositorys
python tools/solution.py add https://github.com/dk9mbs/restapi.bank

# Branch mit / im Namen: ref und Unterverzeichnis einzeln angeben
python tools/solution.py add https://github.com/dk9mbs/tuxlog --ref features/neu --sub-path restapi

# fester Stand über einen Tag
python tools/solution.py add https://github.com/dk9mbs/tuxlog --ref v1.2 --sub-path restapi
```

Erlaubt sind nur öffentliche Repositorys unter `https://github.com/<owner>/<repo>`. `add` lädt das Modul einmal herunter und liest `solution_id` und `solution_name` aus `solution.json`, denn die ID ist vorher nicht bekannt.

- **Neues Modul:** `add` legt die Zeile mit `id` = `solution_id` und `solution_id=2` (customizing) an. Ist die Lösung schon installiert, bekommt sie den Status `LOCAL`, sonst `AVAILABLE`. Danach folgt `install <modul>`.
- **Bekanntes Modul:** `add` zeigt alte und neue Adresse und überschreibt `repo_url`, `ref` und `sub_path` nach Rückfrage, z. B. wenn ein Repository umgezogen ist oder ein anderer Branch verfolgt werden soll.
- **Name vergeben:** Hat ein anderes Modul im Katalog schon denselben Namen, bricht `add` ab.

Die Adresse lässt sich auch in der normalen Datenansicht ändern. Ein Modul, das nicht mehr von GitHub verfolgt werden soll, bekommt dort `is_enabled=0`, oder man löscht die Zeile im Katalog. Das installierte Modul bleibt dabei installiert.

### 5.5 Modul aus dem Dateisystem installieren

Für Module, die schon auf dem Server liegen: ein eigener Git-Klon, ein Modul in Entwicklung oder eines, das nicht auf GitHub liegt. Es braucht keinen Eintrag im Katalog und kein Netz.

```bash
python tools/solution.py -p /home/dk9mbs/src/IoTSensorNet/restapi
# gleichbedeutend:
python tools/solution.py install -p /home/dk9mbs/src/IoTSensorNet/restapi
```

Die Installation läuft wie in 5.2 ab Schritt 4, mit derselben Prüfung von `solution.json` und derselben Architektur-Prüfung, aber ohne Rückfrage (wie der Aufruf vor dem Modul-Store). Wer vorher sehen will, was passiert, nimmt `--dry-run`. Danach trägt `solution.py` in `api_solution` ein:

| Spalte | Wert |
|---|---|
| `installed_from` | absoluter Pfad des Ordners |
| `installed_commit` | Commit des Git-Arbeitsordners, wenn der Modulordner keine ungespeicherten oder neuen Dateien hat, sonst leer |
| `installed_on` | jetzt |

Steht das Modul im Katalog, bekommt es dort den Status `LOCAL` mit einem Hinweis in `status_info`, z. B. „lokal installiert, Branch features/x, Änderungen nicht committet“. Ein späteres `update` vergleicht einen bekannten Commit mit GitHub und setzt dann `INSTALLED` oder `UPDATE`. Ohne bekannten Commit bleibt `LOCAL`. Zurück auf den Stand von GitHub geht es mit `install <modul>`.

Skripte mit dem bisherigen Aufruf `solution.py -p <ordner>` laufen unverändert weiter.

### 5.6 Umstieg von Git-Klonen auf den Store

Bisher von Hand installierte Module haben eine Zeile in `api_solution` ohne `installed_commit`. `basedata.sql` setzt sie im Katalog deshalb auf `LOCAL`. Der Umstieg:

```bash
python tools/solution.py list                      # Module mit LOCAL
python tools/solution.py install IoTSensorNet tuxlog Kassenbuch --dry-run
python tools/solution.py install IoTSensorNet tuxlog Kassenbuch
python tools/metadata.py -u root -p <passwort>
tools/services.sh restart
```

Danach stehen die Module auf `INSTALLED` mit `installed_from=github`, und künftige Updates laufen über `update` und `upgrade`. Die Git-Klone auf dem Server werden nicht mehr gebraucht. Sie dürfen bleiben, der Store nutzt sie nicht.

Prüfe vor dem Umstieg, ob `ref` im Katalog der Branch ist, den der Server bisher installiert hat (`show <modul>`, im Klon `git branch`). Sonst wechselt die Instanz beim Umstieg auf einen anderen Stand.

### 5.7 In Skripten

| Option | Wirkung |
|---|---|
| `--yes`, `-y` | keine Rückfrage bei `install <modul>`, `upgrade` und `add` (`-p` fragt nie) |
| `--dry-run` | nur laden, prüfen und anzeigen |
| `--root <pfad>` | andere restapi (Standard: das Verzeichnis über `tools/`) |
| `-l <wert>` | ausführliche Ausgabe des `mysql`-Clients (`-vv`) |

Rückgabewert: `0` OK, `1` Fehler beim Installieren oder Abfragen (auch eine mit „Nein“ beantwortete Rückfrage), `2` falscher Aufruf. Warnungen der Architektur-Prüfung ändern den Rückgabewert nicht.

Beispiel für ein nächtliches Update, das nur meldet und nicht installiert:

```bash
cd /usr/local/restapi && . ./init.sh >/dev/null && python tools/solution.py update
```

## 6. Fehlerbehebung

| Meldung oder Zustand | Ursache und Abhilfe |
|---|---|
| `tables of the module store missing` | Die restapi ist älter als der Modul-Store. Aktualisieren wie in Abschnitt 4 |
| `hint: installed state not saved` nach `-p` | Wie oben, oder die `install.sql` des Moduls legt keine Zeile in `api_solution` an. Das Modul ist trotzdem installiert |
| `cannot connect to the database` | `config.py` prüfen, läuft MariaDB? |
| `mysql client cannot be started` | `mysql` nicht im `PATH`, z. B. Paket `mariadb-client` installieren |
| `error in database/install.sql` | Ausgabe des `mysql`-Clients darüber lesen. Mehr Details mit `-l 1`. Plugins und `wwwroot` wurden dann nicht kopiert |
| `HTTP 403` oder `rate limit` | Ohne Anmeldung erlaubt die GitHub-API 60 Anfragen pro Stunde und IP-Adresse. Eine Stunde warten. `update` braucht eine Anfrage pro Modul, `install` und `add` zusätzlich einen Download |
| `not found on GitHub` | Repository, Branch oder Tag falsch, oder das Repository ist privat. `show <modul>` und die Adresse prüfen, mit `add` korrigieren |
| `folder not found in the archive` | `sub_path` falsch, oder das Verzeichnis gibt es in diesem Branch nicht |
| `solution_id ... differs from the id ... in the catalog` | Die Adresse im Katalog zeigt auf ein anderes Modul. Adresse prüfen |
| `'solition_id' is misspelled` | Altes `solution.json` mit Tippfehler. Im Modul auf `solution_id` korrigieren |
| Status `ERROR` | `show <modul>` zeigt den Fehler in `Info`. Nach der Behebung `update` oder `install <modul>` |
| neue Plugins wirken nicht | `tools/services.sh restart` fehlt |
| neue Tabellen oder Felder fehlen in der Oberfläche | `tools/metadata.py` fehlt |
| alte Plugin-Datei liegt noch in `plugins/` | `install` und `upgrade` kopieren nur und löschen nichts. Umbenannte oder entfernte Plugins von Hand in `<restapi>/plugins/` löschen und die Zeilen in `api_event_handler` prüfen |

## 7. Grenzen

- Nur öffentliche Repositorys auf GitHub, keine Anmeldung, kein Token.
- Kein Deinstallieren. Dafür bräuchte jedes Modul ein `uninstall.sql` (offene Frage in [module-store.md](module-store.md), 11).
- Keine Abhängigkeiten zwischen Modulen. Die Reihenfolge der Installation bestimmt der Aufrufer.
- Nur der neueste Commit von `ref` ist installierbar. Einen festen Stand gibt es über einen Tag als `ref`.
- Installieren und Aktualisieren nur auf der Kommandozeile, keine Aktion und keine eigene Oberfläche.
