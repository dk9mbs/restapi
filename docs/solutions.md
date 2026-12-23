# Eigene Lösungen (Zusatzmodule)

Eigene Lösungen wie IoTSensorNet oder tuxlog liegen in einem eigenen Repository. Sie werden mit `tools/solution.py` in eine restapi-Instanz importiert.

## Aufbau des Lösungsordners

```
<repo>/restapi/
    solution.json        Pflicht: ID und Name der Lösung (siehe IoTSensorNet/restapi/solution.json)
    database/install.sql Tabellen, Metadaten, Plugin-Registrierung, Views, Menüs
    plugins/             Plugin-Module (nur Dateien, keine Unterordner)
    wwwroot/             Templates und statische Dateien
    ai/                  Kontextdateien für KI-Agenten (.md, .txt), braucht solution_key
```

`solution.json` mit allen Schlüsseln:

```json
{"solution_id": 10000, "solution_name": "IoTSensorNet", "solution_key": "iotsensornet"}
```

`solution_key` ist der feste Kurzname der Lösung (nur `a-z`, `0-9`, `_`). Er ist nur Pflicht, wenn es den Ordner `ai/` gibt.

`solution.py` verarbeitet nur `database/install.sql`, `plugins/`, `wwwroot/` und `ai/`. Andere Ordner im Lösungsordner (z. B. `tools/`, `test/`, `docs/`) werden nicht kopiert.

## Import

`tools/solution.py` ist ein Paketmanager für Lösungen: Es installiert aus einem Ordner im Dateisystem und aus dem Modul-Store (Module auf GitHub, siehe [module-store.md](module-store.md)). Eine ausführliche Anleitung mit Beispielen und Fehlerbehebung steht in [installation.md](installation.md).

```bash
cd /pfad/zur/restapi
. ./init.sh

# aus dem Dateisystem (wie dpkg -i)
python tools/solution.py -p /pfad/zu/IoTSensorNet/restapi/          # Kurzform von: install -p <ordner>

# aus dem Modul-Store (wie apt)
python tools/solution.py list                    # Katalog und installierte Lösungen mit Status
python tools/solution.py show <modul>            # Details: Adresse, Commits, Meldung
python tools/solution.py update                  # neueste Stände von GitHub abfragen, installiert nichts
python tools/solution.py install <modul> [...]   # neuester Commit von ref (Kurzform: -s <modul>)
python tools/solution.py upgrade [<modul> ...]   # Module mit Status UPDATE neu installieren
python tools/solution.py add <github-link> [--ref <ref>] [--sub-path <pfad>]   # Modul in den Katalog aufnehmen
```

`<modul>` ist der Name (`tuxlog`, Groß- und Kleinschreibung egal) oder die ID (`10001`) aus `api_solution_store`.

Gemeinsame Optionen: `--root <restapi>` (Standard: das Verzeichnis über `tools/`; das Skript muss nicht mehr aus `tools/` aufgerufen werden), `--yes`/`-y` (keine Rückfrage), `--dry-run` (nur prüfen und anzeigen, nichts installieren), `-l` (ausführliche Ausgabe des `mysql`-Clients). Vor dem Installieren aus dem Store (`install <modul>`, `upgrade`) zeigt `solution.py` Modul, Quelle und Commit und fragt nach, in Skripten deshalb `--yes` angeben. `-p <ordner>` installiert ohne Rückfrage wie bisher. Rückgabewert: `0` OK, `1` Fehler, `2` falscher Aufruf.

Eine Installation macht Folgendes, egal ob aus dem Ordner oder aus dem Store:

1. **`solution.json` prüfen:** Die Datei muss gültiges JSON mit `solution_id` (Zahl) und `solution_name` sein. Ein Modul mit der alten Schreibweise `solition_id` wird abgelehnt. Beim Store muss `solution_id` gleich der ID der Zeile im Katalog sein.
2. **Architektur-Prüfung:** Es prüft die Plugins aus `plugins/` mit allen Regeln aus [architecture-test.md](architecture-test.md) (7.5), unter anderem: kein `get_connection()`, `.cursor()` oder `exec_raw_sql()`, kein Import von `pymysql` oder `flaskext.mysql`, keine direkten Aufrufe anderer Plugins. Plugins und Hilfsmodule importieren nur aus `shared` und `plugins`, alles andere läuft über `api` (R1, seit Stufe 5 der Plugin-Fassade). Treffer und Syntaxfehler sind nur Warnungen, der Import läuft weiter. Sie erscheinen gesammelt am Ende unter `architecture warnings`, ohne Treffer steht dort `architecture check:OK`. Die Schritte 1 und 2 laufen vor jeder Änderung an der Datenbank. Ein ungültiges `solution.json` bricht also ab, bevor etwas geändert wird.
3. **Datenbank:** Es führt `database/install.sql` mit dem `mysql`-Client und den Zugangsdaten aus `config.py` aus. Die Zugangsdaten bekommt der Client über eine temporäre Optionsdatei, nicht auf der Kommandozeile. Bei einem Fehler bricht es ab.
4. **Systemfelder:** Es ruft `api_proc_prepare_api_tables()` auf. Die Prozedur ergänzt an allen Tabellen aus `api_table` die Spalte `sys_row_id` mit eindeutigem Schlüssel, also auch an den neuen Tabellen der Lösung. Ohne diese Spalte scheitert jedes `select` auf die Tabelle. Das `install.sql` der Lösung muss die Prozedur deshalb nicht selbst aufrufen.
5. **Plugins und wwwroot:** Es kopiert alle Dateien aus `plugins/` nach `<restapi>/plugins/` und `wwwroot/` rekursiv nach `<restapi>/wwwroot/`.
   **Kontext (`ai/`):** Gibt es den Ordner `ai/`, ersetzt es `<restapi>/ai/<solution_key>/` ganz durch dessen Inhalt (löschen, dann rekursiv kopieren). In der Lösung gelöschte Dateien verschwinden damit auch in der Instanz, die Ordner anderer Lösungen und `<restapi>/ai/CLAUDE.md` bleiben unberührt. Symbolische Links werden übersprungen. Fehlt `solution_key` oder ist er ungültig, bricht der Import schon in Schritt 1 ab, also vor jeder Änderung an der Datenbank.
6. **Stand:** In der Zeile der Lösung in `api_solution` stehen danach `installed_commit`, `installed_on` und `installed_from` (`github` oder der Ordner). Aus einem Ordner wird der Commit nur eingetragen, wenn der Ordner in einem Git-Arbeitsordner ohne ungespeicherte Änderungen liegt. Steht die Lösung im Katalog, bekommt sie dort den Status `INSTALLED` (Store) bzw. `LOCAL` (Ordner).

Danach:

```bash
cd /pfad/zur/restapi
python tools/metadata.py -u <restapi_user> -p <restapi_password>   # wenn sich Tabellen oder Felder geändert haben
tools/services.sh restart
```

- **`tools/metadata.py`** baut den Metadaten-Cache (`api_table_field`) und `shared/model.py` neu auf. Das ist nötig, wenn die Lösung Tabellen oder Felder hinzufügt oder ändert.
- **`tools/services.sh restart`** ist immer nötig. Jeder Worker lädt ein Plugin-Modul nur einmal, neuer Plugin-Code wird erst nach einem Neustart aktiv. Das gilt auch für den Timer- und den Msg-Dienst.

## Regeln für `database/install.sql`

Das Skript läuft bei jedem Import erneut und muss deshalb mehrfach ausführbar sein:

- **Eigene Zeilen über `solution_id` ersetzen:** Am Anfang die eigenen Zeilen löschen und danach mit `INSERT IGNORE` neu anlegen. Das betrifft die Zeilen aus `api_event_handler`, `api_table_view`, `api_ui_app` und `api_ui_app_nav_item`:
  ```sql
  DELETE FROM api_event_handler WHERE solution_id=10000;
  INSERT IGNORE INTO api_solution(id,name) VALUES (10000, 'IoTSensorNet');
  ```
  Die Einträge in `api_process_log` zu den gelöschten Event-Handlern löscht die Datenbank mit (`ON DELETE CASCADE`), auch solche, die laufende Dienste während des Imports schreiben. Ein eigenes `DELETE FROM api_process_log ...` vorher ist nicht mehr nötig. Es schadet nicht und ist nur für Instanzen mit einer restapi vor dieser Änderung noch sinnvoll.
  Lösche nur Zeilen mit der eigenen `solution_id`, niemals Zeilen anderer Lösungen oder der restapi selbst.
- **Tabellen nicht löschen:** Tabellen mit `CREATE TABLE IF NOT EXISTS` anlegen, Spalten und Schlüssel mit `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` bzw. `ADD ... KEY IF NOT EXISTS` ergänzen. Kein `DROP TABLE` und kein `TRUNCATE` auf Tabellen mit Daten.
- **Eigener ID-Bereich:** Vergib IDs in einem eigenen Bereich, z. B. `solution_id` 10000 mit IDs ab `10000001`. So kommen sich Lösungen nicht in die Quere.
- **Metadaten:** Neue Tabellen brauchen eine Zeile in `api_table` (mit `solution_id`) und Rechte in `api_group_permission`. Gib dabei nur die Rechte, die die Gruppen wirklich brauchen. Für `guest` gilt das besonders.
- **Plugins registrieren:** in `api_event_handler` mit `solution_id` (siehe „Aufbau“ in [plugins.md](plugins.md)).

### Felder im Standardformular (`control_config`)

Das Standardformular (`$default_ui`) richtet sich nach `api_table_field.control_config` (JSON, letzter Parameter von `api_proc_create_table_field_instance`):

| Schlüssel | Wirkung |
|---|---|
| `disabled` | `true`: Feld nur anzeigen, nicht bearbeiten |
| `hidden` | `true`: Feld erscheint nicht im Formular, z. B. `sys_row_id` |
| `default` | Startwert eines Ja/Nein-Felds (Steuerelement 19) in einem neuen Datensatz, z. B. `-1` für „Yes“. Vorhandene Datensätze zeigen immer ihren gespeicherten Wert |
| `true_value` | Wert für „Yes“ bei Ja/Nein-Feldern, Vorgabe `-1` |

Die Feldzeile `sys_row_id` in `api_table_field` legt erst `tools/metadata.py` an. Ein `UPDATE api_table_field SET control_config=... WHERE name='sys_row_id'` in `install.sql` wirkt deshalb erst beim nächsten Import. `tools/metadata.py` überschreibt `control_config` nicht.

### Auswahllisten (`SELECTVIEW`)

Ein Verweisfeld mit Steuerelement 2 (Dropdown) oder 21 (Dropdown mit Suche) zeigt die Datensätze der verwiesenen Tabelle. Gibt es für diese Tabelle eine Ansicht `default` vom Typ `SELECTVIEW` in `api_table_view`, füllt sie die Liste. Ihr Filter und ihre Sortierung gelten, Platzhalter `$$query$$` passen auf alles. Sonst zeigt die Liste `desc_field_name` aus `api_table`.

| Spalte der Ansicht | Wirkung |
|---|---|
| `id` | Wert, der im Feld gespeichert wird |
| `group_name` | optional: Zwischenüberschrift (`<optgroup>`), aufeinanderfolgende Zeilen mit gleicher Überschrift bilden eine Gruppe. Nach ihr sortieren |
| `group_…` | optional: weitere Teile der Überschrift (z. B. `group_device`), in Spaltenreihenfolge an `group_name` angehängt |
| alle anderen | Text des Eintrags |

Überschrift und Text verbinden die nicht leeren Werte mit „ · “. Von der restapi ergänzte Spalten mit `@` (z. B. `<feld>@name`) zählen bei keinem von beiden.

Eine Ansicht nur mit `id` und `name` zeigt also den Namen. Beispiel mit Gruppe je Gerät, Überschrift „Gerätename · Geräte-ID“:

```xml
<select>
    <field name="id" table_alias="c" alias="id"/>
    <field name="name" table_alias="d" alias="group_name"/>
    <field name="id" table_alias="d" alias="group_device"/>
    <field name="channel" table_alias="c" alias="channel" func="concat" string_before="Kanal "/>
    <field name="name" table_alias="c" alias="name"/>
</select>
```

Steht der gespeicherte Wert nicht in der Liste (Datensatz gelöscht oder durch die Ansicht gefiltert), zeigt das Dropdown ihn mit dem Zusatz „(nicht in der Liste)“ und behält ihn beim Speichern.

Läuft die Ansicht nicht (z. B. unbekanntes Feld), protokolliert die restapi eine Warnung und zeigt die Liste wie ohne Ansicht.

### Dropdown mit Suche (Steuerelement 21)

Steuerelement 21 (`SELECTSEARCH`) ist gegen 2 (`SELECT`) austauschbar: gleiche Daten, gleiche Ansicht, gleicher gespeicherter Wert, gleiches `control_config`. Es ergänzt nur ein Suchfeld. Umschalten über `control_id` in `api_table_field`, in einer Lösung über den Parameter `picontrol_id` von `api_proc_create_table_field_instance`. Von Hand geänderte Felder überschreibt das nächste Update, außer `provider_id` ist `SELF`. Dann überspringt das Update das Feld ganz.

- **Suche:** ohne Groß- und Kleinschreibung in Überschrift, Text und ID. Mehrere Wörter müssen alle vorkommen, die Reihenfolge ist egal. Eine rein numerische ID wird nur gefunden, wenn sie allein und vollständig eingegeben ist.
- **Tastatur:** Pfeiltasten oder Lostippen öffnen die Liste, Enter wählt, Esc schließt, Entf leert das Feld.
- **Eigene Templates:** `forms.data_select(..., search=true)`. Für nachträglich geladenes HTML `restapiCombobox.init(<element>)` aufrufen.
- **Technik:** `restapi_combobox.js` (in `basedata.sql`, Tabelle `api_file`) legt die Suche über das `<select>`, das den Wert behält. Ohne das Skript erscheint das normale Dropdown.

## Regeln für `plugins/`

- **Eindeutige Dateinamen:** Alle Lösungen landen im selben Verzeichnis `<restapi>/plugins/`, und eine Datei mit gleichem Namen wird überschrieben. Verwende deshalb ein Präfix der Lösung (`iot_`, `tuxlog_`, ...).
- **Keine Unterordner:** Lege Hilfsmodule als eigene Dateien mit Präfix an, z. B. `iot_common.py`. Unterordner wie `__pycache__` überspringt `solution.py`.
- **Umbenennen oder Löschen:** Entfernt oder umbenannt wird eine Datei nur in der Lösung, nicht in der Instanz. Lösche alte Dateien in `<restapi>/plugins/` von Hand und deaktiviere bzw. entferne die zugehörigen Zeilen in `api_event_handler`.
- **Alternative ohne Kopieren:** `plugin.root` in `config.py` liegt ebenfalls im `PYTHONPATH`. Module dort werden ohne Kopieren gefunden.

## Regeln für `ai/`

- **Inhalt:** Kontext für KI-Agenten der Lösung, z. B. `CLAUDE.md` mit Räumen, Sensortypen und Schwellenwerten. Nur `.md` und `.txt`, knapp halten: Der Kontext geht bei jedem Aufruf des Modells mit.
- **Verweis:** Plugins lesen die Dateien mit `api.ai.context("fs:<solution_key>/CLAUDE.md")`. Der Kontext des Core steht unter `fs:CLAUDE.md`.
- **KI-Agenten der Lösung** (`api_ai_agent` mit `solution_id`) bekommen `fs:<solution_key>/CLAUDE.md` automatisch in den System-Prompt. Dafür speichert `solution.py` den `solution_key` beim Import in `api_solution.solution_key`, nur wenn es einen Ordner `ai/` gibt.
- **Ohne Neustart wirksam:** Kontextdateien werden bei jedem Aufruf gelesen.
- **Anweisungen, keine Daten:** Kontextdateien gehören in den System-Prompt. Daten aus Eingaben, Geräten oder Datensätzen gehören nicht hinein.

## Während des Imports

Zwischen dem Löschen und dem Neuanlegen der eigenen Zeilen in `install.sql` fehlen die Event-Handler der Lösung kurz. Plugins, die in diesem Moment laufen sollten, werden übersprungen. Importiere deshalb möglichst in einer ruhigen Zeit, und starte die Dienste direkt danach neu.

## Checkliste

- [ ] `solution.json` vorhanden, mit `solution_id` (Zahl) und `solution_name`
- [ ] Mit Ordner `ai/`: `solution_key` in `solution.json` (nur `a-z`, `0-9`, `_`), nur `.md`/`.txt`-Dateien, keine Daten im Kontext
- [ ] `install.sql` mehrfach ausführbar: `CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, kein `DROP TABLE`/`TRUNCATE` auf Datentabellen
- [ ] Nur Zeilen der eigenen `solution_id` gelöscht und neu angelegt
- [ ] IDs im eigenen Bereich
- [ ] Neue Tabellen in `api_table` mit Rechten in `api_group_permission`, nur so weit wie nötig
- [ ] Plugin-Dateien mit dem Präfix der Lösung, keine Unterordner
- [ ] Plugins erfüllen die Checkliste in [plugins.md](plugins.md), neue Plugins in der Form mit vier Argumenten (`execute(context, plugin_context, params, api)`, siehe [plugin-api.md](plugin-api.md))
- [ ] Nach dem Import: `tools/metadata.py` (bei geänderten Tabellen) und `tools/services.sh restart`
