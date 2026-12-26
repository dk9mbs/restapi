# Messwerte aus `iot_sensor_data` archivieren

Alte Messwerte in eine Datei sichern, prüfen und danach aus der Datenbank löschen. Die Tabelle gehört zur Lösung IoTSensorNet, der Ablauf gilt aber für jede große Tabelle mit einem Zeitstempel.

## Warum in eine Datei

Eine Archivtabelle in derselben Datenbank (`iot_sensor_data_archiv`) spart keinen Platz: Die Zeilen liegen weiter auf derselben Platte, während des Kopierens sogar doppelt. Als gepackte Datei brauchen sie nur einen Bruchteil davon.

Drei Eigenschaften von InnoDB sind dabei wichtig:

- **`DELETE` macht die Datei der Tabelle nicht kleiner.** Der Platz wird nur für neue Zeilen derselben Tabelle wiederverwendet. Wer regelmäßig archiviert, braucht mehr nicht: Die Tabelle wächst dann nicht weiter.
- **`TRUNCATE TABLE` gibt den Platz sofort frei**, leert aber die ganze Tabelle.
- **`OPTIMIZE TABLE` baut die Tabelle neu auf** und gibt den Platz gelöschter Zeilen frei. Dafür muss kurzzeitig so viel frei sein, wie die Tabelle danach groß ist.

## Vorbereitung

Die Zugangsdaten gehören nicht in die Befehlszeile, dort stehen sie in der Prozessliste und in der History. Stattdessen eine Datei `~/.my.cnf` anlegen, die nur der eigene Benutzer lesen darf (`chmod 600 ~/.my.cnf`):

```ini
[client]
user=<db_user>
password=<passwort>
```

Dann die Werte für diesen Lauf festlegen. Alle folgenden Befehle in derselben Shell ausführen:

```bash
set -o pipefail
DB=<datenbank>
ZIEL=<ordner auf einer anderen Platte>
BIS=2026-09-01
WO="created_on<FROM_UNIXTIME($(date -d "$BIS" +%s)) AND sensor_namespace NOT LIKE '%.energy.hourly'"
F="$ZIEL/$DB.iot_sensor_data.bis-$BIS.sql.gz"
test ! -e "$F" || echo "ACHTUNG: $F gibt es schon"
```

- **`BIS` ist ein festes Datum**, nicht „älter als x Monate“. Nur so treffen Sicherung und Löschen dieselben Zeilen.
- **`FROM_UNIXTIME(...)` statt des Datums als Text:** `mysqldump` arbeitet in UTC, der `mysql`-Client in der Zeitzone des Servers. Mit `created_on<'2026-09-01'` lägen die Grenzen von Sicherung und Löschen deshalb eine oder zwei Stunden auseinander.
- **`WO` gilt für alle Schritte.** Die Bedingung deshalb nie einzeln in einem Befehl ändern.
- **Stundenwerte des Energieverbrauchs bleiben in der Datenbank.** Es sind wenige Zeilen, und man braucht sie für Vergleiche über Jahre. Sollen sie mit ins Archiv, den zweiten Teil der Bedingung weglassen.

## 1. Zählen und Platz prüfen

```bash
df -h "$ZIEL"
mysql $DB -e "SELECT COUNT(*), MIN(created_on), MAX(created_on) FROM iot_sensor_data WHERE $WO"
```

## 2. Sichern

```bash
mysqldump --single-transaction --quick --skip-lock-tables --skip-triggers --no-create-info \
    --where="$WO" $DB iot_sensor_data | gzip > "$F" && echo "Sicherung OK"
```

`--no-create-info` ist wichtig: Ohne diese Option steht ein `DROP TABLE iot_sensor_data` in der Datei, und ein Zurückspielen würde alle aktuellen Messwerte löschen.

## 3. Sicherung prüfen

```bash
gunzip -t "$F" && echo "Datei OK"
zcat "$F" | tail -n 1
ls -lh "$F"
```

Die letzte Zeile muss mit `-- Dump completed` beginnen. Ganz sicher geht man mit einer Probe in einer eigenen Datenbank, siehe [Archiv lesen](#archiv-lesen). Die Zahl der Zeilen muss dort dieselbe sein wie in Schritt 1.

Danach die Datei an einen zweiten Ort kopieren. Nach dem Löschen ist sie die einzige Kopie, denn die tägliche Sicherung enthält diese Zeilen dann nicht mehr.

## 4. Löschen

Erst löschen, wenn Schritt 3 in Ordnung ist. **Das lässt sich nur über die Sicherung rückgängig machen.**

```bash
while true; do
    N=$(mysql -N $DB -e "DELETE FROM iot_sensor_data WHERE $WO LIMIT 50000; SELECT ROW_COUNT();") || break
    echo "$N Zeilen gelöscht"
    [ "$N" -gt 0 ] || break
    sleep 1
done
mysql $DB -e "SELECT COUNT(*) FROM iot_sensor_data WHERE $WO"
```

Gelöscht wird in Blöcken. Ein einziges großes `DELETE` sperrt lange und lässt die interne Datei `ibdata1` anwachsen, und die wird normalerweise nicht wieder kleiner. Die Schleife kann man jederzeit abbrechen und später mit demselben `BIS` fortsetzen.

## 5. Platz freigeben (nur bei Bedarf)

Nötig ist das nur nach dem ersten großen Aufräumen. Vorher prüfen, ob genug Platz frei ist:

```bash
df -h /var/lib/mysql
mysql -e "SELECT ROUND((data_length+index_length)/1048576) AS belegt_mb, ROUND(data_free/1048576) AS frei_mb
    FROM information_schema.tables WHERE table_schema='$DB' AND table_name='iot_sensor_data'"
mysql $DB -e "OPTIMIZE TABLE iot_sensor_data"
```

Die Meldung „Table does not support optimize, doing recreate + analyze instead“ ist bei InnoDB normal.

`df` zeigt den Platz, den MariaDB noch nutzen kann. Bei ext4 sind meist 5 % für root reserviert. Eine Überwachung, die belegt durch gesamt rechnet, zeigt deshalb schon bei rund 95 % eine volle Platte.

## Archiv lesen

Eine Archivdatei immer zuerst in eine eigene Datenbank einspielen, nie direkt in die laufende:

```bash
mysql -e "CREATE DATABASE IF NOT EXISTS archiv"
mysql -e "CREATE TABLE IF NOT EXISTS archiv.iot_sensor_data LIKE $DB.iot_sensor_data"
zcat "$F" | mysql archiv
mysql archiv -e "SELECT COUNT(*), MIN(created_on), MAX(created_on) FROM iot_sensor_data"
```

Das braucht so viel Platz wie die Zeilen vor dem Archivieren. Wer die Daten nicht mehr braucht, löscht die Datenbank `archiv` wieder.

Einzelne Zeilen holt man von dort zurück. Die Nummern (`id`) bleiben gleich, vorhandene Zeilen werden übersprungen:

```bash
mysql -e "INSERT IGNORE INTO $DB.iot_sensor_data SELECT * FROM archiv.iot_sensor_data
    WHERE sensor_id='<sensor>' AND created_on>='2026-05-01' AND created_on<'2026-06-01'"
```

`SELECT *` setzt gleiche Spalten in beiden Tabellen voraus. Kam seit dem Archivieren eine Spalte dazu, die Spalten einzeln nennen.

## Vorhandene Archivtabelle ablösen

Steht noch eine gefüllte `iot_sensor_data_archiv` in der Datenbank, einmalig als Ganzes sichern und leeren. Zwischen Sichern und Leeren darf nichts mehr hineingeschrieben werden, die Zahlen müssen vorher und nachher gleich sein:

```bash
A="$ZIEL/$DB.iot_sensor_data_archiv.$(date +%F).sql.gz"
mysql $DB -e "SELECT COUNT(*), MAX(id) FROM iot_sensor_data_archiv"
mysqldump --single-transaction --quick --skip-lock-tables $DB iot_sensor_data_archiv | gzip > "$A" && echo "Sicherung OK"
gunzip -t "$A" && zcat "$A" | tail -n 1
mysql $DB -e "SELECT COUNT(*), MAX(id) FROM iot_sensor_data_archiv"
mysql $DB -e "TRUNCATE TABLE iot_sensor_data_archiv"
```

## Checkliste

- [ ] Zieldatei liegt auf einer anderen Platte und überschreibt nichts
- [ ] Festes Datum in `BIS`, dieselbe Bedingung `WO` in allen Schritten
- [ ] `Sicherung OK`, `Datei OK` und `-- Dump completed`
- [ ] Zweite Kopie der Datei angelegt
- [ ] In Blöcken gelöscht, danach 0 Zeilen für `WO`
- [ ] `df -h` geprüft
