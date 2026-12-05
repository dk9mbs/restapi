# XML importieren

Eine XML-Datei wird in der restapi nicht mit einer festen Zuordnung „Element → Spalte“ importiert. Stattdessen läuft der `XmlReader` (`core/xml_reader.py`) durch die Datei und löst **für jedes Element ein Plugin-Event aus**. Was mit einem Element passiert, entscheiden die Plugins, die für seinen Pfad registriert sind. So lässt sich jedes XML-Format importieren, ohne den Kern zu ändern.

Es gibt zwei Wege:

1. **Generischer Import:** Datei per `POST /v1.0/import/<format>` hochladen. Das Plugin `api_xml_generic_import` liest sie und löst die Events aus (Abschnitt 1 bis 4).
2. **Eigener Import:** Ein Plugin ruft `api.xml.read(...)` selbst auf, z. B. für XML aus einer Aktion, aus `api_file` oder von einem anderen System (Abschnitt 6).

## 1. Ablauf des generischen Imports

```
POST /v1.0/import/<format>   (Datei im Formularfeld "file")
  │  Datei wird im Upload-Ordner gespeichert (Einstellung upload.file.path)
  ▼
Event  publisher=textfileimport2_<format>  event=post  type=before/after
  │  data.file_full_name, data.format
  ▼
Plugin api_xml_generic_import
  │  api.file.read_upload(file_full_name, binary=True)
  │  api.xml.read(xml, <format>, globals={...})
  ▼
für jedes Element der Datei:
Event  publisher=<Pfad des Elements>  event=<format>  type=before/after
  ▼
eigene Plugins, z. B. für .ORDER und .ORDER.ITEM
```

`/v1.0/import` ohne Format im Pfad nimmt das Format aus dem Formularfeld `type_id`. Hat der Request einen Query-Parameter `redirect`, leitet die restapi danach dorthin weiter, sonst antwortet sie mit `{"status": "ok"}`.

Neben `textfileimport2_<format>` löst der Endpunkt noch das ältere Event `textfileimport_<format>` mit dem Dateiinhalt als Text aus (`params['data']['content']`). Für XML wird es nicht gebraucht.

## 2. Format einrichten

Ein Format ist nur ein Name, z. B. `order_xml`. Damit Uploads dieses Formats als XML gelesen werden, wird das generische Plugin für das Upload-Event registriert:

```sql
INSERT INTO api_event_handler (id, plugin_module_name, publisher, event, type, sorting, run_async, solution_id)
VALUES (100090001, 'api_xml_generic_import', 'textfileimport2_order_xml', 'post', 'before', 100, 0, 10009);
```

Danach werden die Plugins für die Elemente registriert (Abschnitt 4). Als `event` steht dort das Format.

## 3. Welche Events ausgelöst werden

Für jedes Element löst der `XmlReader` ein Event mit diesen Werten aus:

| Spalte in `api_event_handler` | Wert |
|---|---|
| `publisher` | Pfad des Elements: alle Tags von der Wurzel bis zum Element, jeweils mit Punkt davor, z. B. `.ORDER.ITEM.QTY` |
| `event` | das Format (beim eigenen Import der Parameter `event` von `api.xml.read`) |
| `type` | `before` und `after` |

**Reihenfolge:**

- **Element mit Kindern:** `before` beim öffnenden Tag, dann alle Kinder, dann `after` beim schließenden Tag.
- **Element ohne Kinder** (Blatt): `before` und `after` direkt nacheinander.
- Die Wurzel ist ein Element wie jedes andere, ihr Pfad ist z. B. `.ORDER`.

**Beispiel** mit dem Format `order_xml`:

```xml
<ORDER id="7">
  <ITEM no="1"><QTY>3</QTY><NAME>Bolt</NAME></ITEM>
  <ITEM no="2"><QTY>5</QTY></ITEM>
</ORDER>
```

| # | publisher | type | Element |
|---|---|---|---|
| 1 | `.ORDER` | before | öffnendes `ORDER` |
| 2 | `.ORDER.ITEM` | before | öffnendes `ITEM` Nr. 1 |
| 3 | `.ORDER.ITEM.QTY` | before | `QTY` = 3 |
| 4 | `.ORDER.ITEM.QTY` | after | `QTY` = 3 |
| 5 | `.ORDER.ITEM.NAME` | before | `NAME` = Bolt |
| 6 | `.ORDER.ITEM.NAME` | after | `NAME` = Bolt |
| 7 | `.ORDER.ITEM` | after | schließendes `ITEM` Nr. 1 |
| 8 | `.ORDER.ITEM` | before | öffnendes `ITEM` Nr. 2 |
| 9 | `.ORDER.ITEM.QTY` | before | `QTY` = 5 |
| 10 | `.ORDER.ITEM.QTY` | after | `QTY` = 5 |
| 11 | `.ORDER.ITEM` | after | schließendes `ITEM` Nr. 2 |
| 12 | `.ORDER` | after | schließendes `ORDER` |

Ein Event ohne registriertes Plugin kostet nur eine Abfrage auf `api_event_handler`. Registriert werden nur die Pfade, die gebraucht werden.

### 3.1 Parameter (`params`)

Jedes Plugin eines Elements bekommt in `params`:

| Schlüssel | Inhalt |
|---|---|
| `tag` | Name des Elements, z. B. `ITEM` |
| `text` | Text des Elements ohne Leerzeichen am Anfang und Ende, `""` wenn keiner da ist |
| `attrib` | Attribute als `dict`, z. B. `{"no": "1"}` |
| `is_item` | `True` für ein Element ohne Kinder, `False` für eines mit Kindern |
| `element` | das ganze Element als XML-Text (mit allen Kindern) |
| `stack` | die übergeordneten Elemente als `dict` Tag → XML-Text. Bei einem Element mit Kindern ist es selbst dabei, bei einem Blatt nicht |
| `globals` | ein `dict`, das alle Events eines Imports gemeinsam haben (3.2) |

`element` und die Einträge in `stack` sind Text. Wer mehr als `tag`, `text` und `attrib` braucht, liest sie mit `xml.etree.ElementTree.fromstring(...)`.

### 3.2 `globals`: Daten zwischen den Events

`globals` ist bei allen Events eines Imports **dasselbe Objekt**. Ein Plugin kann dort Werte ablegen, die spätere Events brauchen, z. B. die ID des Auftrags aus dem Kopf für die Positionen.

Vorbelegt sind:

| Schlüssel | Inhalt |
|---|---|
| `path` | Pfad des aktuellen Elements (wie `publisher`) |
| `format` | das Format (nur beim generischen Import) |
| `file_full_name` | Pfad der hochgeladenen Datei (nur beim generischen Import) |

Beim eigenen Import gibt `api.xml.read` am Ende `globals` zurück.

### 3.3 Pfade

- Ein Pfad beginnt immer mit einem Punkt und enthält die Wurzel: `.ORDER.ITEM`.
- **Namensräume:** Tags mit Namensraum stehen in der Form `{uri}tag` im Pfad, z. B. `.{http://example.com/order}ORDER`. Ein Alias (Abschnitt 6) macht daraus einen lesbaren Namen.
- **Gleichnamige Elemente ineinander:** Steckt ein Element in einem gleichnamigen (`<B><B><C/></B></B>`), heißt das innere `.A.B.B`, seine Kinder aber `.A.B.C`, nicht `.A.B.B.C`. Der Pfad enthält jeden Tag-Namen nur einmal. Solche Formate brauchen eigene Prüfungen mit `stack` oder `element`.

## 4. Plugins für die Elemente

Die Plugins sind gewöhnliche Plugins in der neuen Form ([plugins.md](plugins.md)). Registriert werden sie mit dem Pfad als `publisher` und dem Format als `event`:

```sql
INSERT INTO api_event_handler (id, plugin_module_name, publisher, event, type, sorting, run_async, solution_id)
VALUES
 (100090002, 'myorder_xml_order', '.ORDER',          'order_xml', 'before', 100, 0, 10009),
 (100090003, 'myorder_xml_item',  '.ORDER.ITEM',     'order_xml', 'after',  100, 0, 10009),
 (100090004, 'myorder_xml_value', '.ORDER.ITEM.QTY', 'order_xml', 'before', 100, 0, 10009),
 (100090005, 'myorder_xml_value', '.ORDER.ITEM.NAME','order_xml', 'before', 100, 0, 10009);
```

Beispiel: Der Auftrag wird beim öffnenden `ORDER` angelegt, die Werte einer Position sammelt `myorder_xml_value` in `globals`, und beim schließenden `ITEM` wird die Position geschrieben.

```python
# myorder_xml_order.py: .ORDER before
def execute(context, plugin_context, params, api):
    order_no=params['attrib'].get('id')
    if order_no==None:
        raise api.errors.BadRequest("ORDER without id")

    api.db.fetchxml(f"""<restapi type="insert"><table name="myorder"/><fields>
        <field name="order_no" value="{api.db.escape(order_no)}"/></fields></restapi>""")
    params['globals']['order_no']=order_no
```

```python
# myorder_xml_value.py: .ORDER.ITEM.QTY und .ORDER.ITEM.NAME before
def execute(context, plugin_context, params, api):
    params['globals'].setdefault('item', {})[params['tag']]=params['text']
```

```python
# myorder_xml_item.py: .ORDER.ITEM after
def execute(context, plugin_context, params, api):
    g=params['globals']
    item=g.pop('item', {})

    api.db.fetchxml(f"""<restapi type="insert"><table name="myorder_item"/><fields>
        <field name="order_no" value="{api.db.escape(g['order_no'])}"/>
        <field name="item_no" value="{api.db.escape(params['attrib'].get('no', ''))}"/>
        <field name="qty" value="{api.db.escape(item.get('QTY', '0'))}"/>
        <field name="name" value="{api.db.escape(item.get('NAME', ''))}"/></fields></restapi>""")
```

Werte aus der Datei kommen immer mit `api.db.escape(...)` in FetchXML.

## 5. Hinweise

- **Synchron registrieren** (`run_async=0`): `globals` und die Reihenfolge der Events gelten nur für synchrone Plugins. Ein asynchrones Plugin läuft in einem eigenen Thread mit eigener Sitzung und sieht die Werte der anderen Events nicht zuverlässig.
- **Fehler:** Jeder Lauf eines Plugins steht in `api_process_log`, ein Fehler mit seinem Text. Ein Fehler in einem Plugin eines Elements bricht den Import normalerweise nicht ab, der Import läuft mit dem nächsten Element weiter. Soll ein Fehler den Import abbrechen, gibt das Plugin `config()` mit `{"raise_exception": True}` zurück. `api_xml_generic_import` reicht den Fehler weiter (es hat selbst `raise_exception`), der Upload antwortet dann mit einem Fehler statt mit `ok`. Dasselbe gilt für eine Datei, die kein gültiges XML ist. Was die Plugins bis zum Fehler geschrieben haben, sollte das importierende Plugin selbst prüfen oder aufräumen, z. B. über einen Status am Kopfdatensatz.
- **Große Dateien:** Für jedes Element wird `api_event_handler` abgefragt, und `stack` enthält die übergeordneten Elemente als Text, auch die Wurzel mit der ganzen Datei. Der Aufwand wächst deshalb stärker als die Dateigröße. Der Import ist für Dateien gedacht, wie sie Formulare und Schnittstellen üblicherweise liefern, nicht für Massendaten.
- **Datei:** `api_xml_generic_import` liest die Datei mit `api.file.read_upload(..., binary=True)` als Bytes. Die Kodierung bestimmt der XML-Parser aus der Kopfzeile (`<?xml ... encoding="..."?>`), ohne Kopfzeile gilt UTF-8.

## 6. Eigener Import mit `api.xml.read`

Ein Plugin kann den `XmlReader` auch selbst starten, z. B. in einer Aktion:

```python
def execute(context, plugin_context, params, api):
    xml=params['input']['xml']                     # str oder bytes

    result=api.xml.read(xml, "order_xml",
        globals={"source": "api"},                 # vorbelegte globals
        aliases={"BESTELLUNG": "ORDER"},           # Tag -> Name im Pfad
        callback=None)                             # optional, siehe unten

    params['output']['order_no']=result.get('order_no')
```

| Parameter | Bedeutung |
|---|---|
| `xml` | das XML als `str` oder `bytes` |
| `event` | Wert der Spalte `event` der Plugins, beim generischen Import das Format |
| `globals` | Startwerte für `globals`, Standard `{}` |
| `aliases` | `{Tag: Name}`: Der Tag erscheint im Pfad unter dem Namen. So teilen sich Varianten eines Formats (z. B. `DELVRY01`, `DELVRY03` → `DELVRY`) dieselben Plugins |
| `callback` | Funktion `fn(is_item, element, stack, globals)`, die für jedes Element zwischen `before` und `after` aufgerufen wird. `element` und die Werte in `stack` sind hier `ElementTree`-Elemente, keine Texte. Für kleine Auswertungen ohne eigene Plugins |

Rückgabe: `globals` nach dem letzten Event.

Ein ungültiges XML löst die Exception des Parsers aus (`xml.etree.ElementTree.ParseError`).

## 7. Tests

`test/test_plugin_api.py`: `test_xml_read` (Events und Reihenfolge, `globals`, Alias, Callback, gleichnamige Elemente, ungültiges XML) und `test_xml_generic_import` (Upload-Event → `api_xml_generic_import` → Events der Elemente).
