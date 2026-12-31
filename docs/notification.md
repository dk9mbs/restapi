# Benachrichtigungen

Der Core hat eine Warteschlange für Benachrichtigungen: `api_notification`. Wer eine Meldung verschicken will, legt dort einen Datensatz an. Das Plugin des Versandwegs verschickt offene Meldungen jede Minute und trägt das Ergebnis ein. Erster Versandweg ist Nextcloud Talk.

Umgesetzt am 31.12.2026, als Übernahme von `iot_notification` (IoTSensorNet) und dem Agenten `notify` (IoT-Dashboard). Beide laufen unverändert weiter, getrennt vom Core. Siehe Abschnitt 6.

## 1. Tabellen

**`api_notification`** (Menü „Benachrichtigungen“, nur Administratoren):

| Feld | Bedeutung |
|---|---|
| `id` | laufende Nummer |
| `message` | Text der Meldung (höchstens 1000 Zeichen) |
| `channel_id` | Versandweg (`api_notification_channel`), Standard `nc_talk` |
| `status_id` | `new`, `sent` oder `failed` (`api_notification_status`) |
| `attempts` | Anzahl der Versuche |
| `last_error` | Fehler des letzten Versuchs |
| `sent_on` | Zeitpunkt des erfolgreichen Versands |
| `created_on` | Zeitpunkt des Eintrags |

`sys_row_id` ergänzt `api_proc_prepare_api_tables()` wie bei jeder Tabelle in `api_table`.

**`api_notification_channel`** (Menü „Benachrichtigungen Versandwege“) ist die Auswahl der Versandwege: `id`, `name`, `description` („Beschreibung KI“). Der Core legt `nc_talk` (Nextcloud Talk) an.

**`api_notification_status`** enthält die Status `new`, `sent` und `failed`.

## 2. Meldung anlegen

Einen Datensatz in `api_notification` anlegen, mindestens mit `message`. Ohne `channel_id` geht die Meldung über Nextcloud Talk:

```python
rs=api.db.by_alias('api_notification', type='insert', run_as_system=True,
    data={"message": "Waschmaschine fertig"})
rs.close()
```

Über REST geht es wie bei jeder Tabelle mit `insert` (siehe [fetchxml.md](fetchxml.md)), mit den Rechten des Aufrufers. Die Tabelle hat keine Gruppenrechte, nur Administratoren dürfen schreiben.

## 3. Herkunft in `api_record_meta`

Woher eine Meldung stammt, steht nicht in `api_notification`, sondern als Zusatzdaten in `api_record_meta` (siehe [record-meta.md](record-meta.md)). Die Typen legt die Lösung an, die die Herkunft kennt. IoTSensorNet legt den Typ 100000001 „Agent Config“ an: `value_int` ist die `iot_agent_config.id` des Agenten, der die Meldung eingestellt hat.

Ein Eintrag braucht `table_id` von `api_notification`, `foreign_sys_row_id` = `sys_row_id` der Meldung, `user_id` leer und den Wert. Die Datensatzmaske zeigt ihn im Bereich „Eigenschaften“.

## 4. Versand über Nextcloud Talk

Das Plugin `api_notification_nc_talk` hängt am Minuten-Timer (`$timer_every_minute`, `after`).

- **Thread:** Es läuft in einem eigenen Thread (`run_async=-1`). Der Timer und die anderen Handler wie `api_scheduler` warten nicht auf Nextcloud.
- **Nur ein Lauf gleichzeitig:** `is_single_instance=-1`. Dauert ein Lauf länger als eine Minute, startet der nächste erst danach. So geht keine Meldung doppelt raus.
- **Was es verschickt:** nur Meldungen mit `channel_id='nc_talk'`, deren Status nicht `sent` ist und die weniger als `max_attempts` Versuche haben. Die älteste geht zuerst, höchstens 20 je Lauf.
- **Ergebnis:** Jede Meldung wird sofort zurückgeschrieben und gespeichert. Bei Erfolg wird sie `sent` mit `sent_on`, bei einem Fehler `failed` mit `last_error`. `attempts` zählt in beiden Fällen hoch. Eine fehlgeschlagene Meldung versucht das Plugin im nächsten Lauf wieder, bis `max_attempts` erreicht ist.
- **Timeout:** 10 Sekunden je Nachricht.
- **Push:** Die Nachricht geht als JSON an die Chat-API (OCS) von Talk. Nur dann zeigt die Talk-App eine Push-Benachrichtigung auf dem Handy.

Einstellungen in `api_setting`:

| Einstellung | Inhalt |
|---|---|
| `notification.nc_talk.url` | Adresse der Nextcloud, ohne `https://` wird es ergänzt |
| `notification.nc_talk.username` | Benutzer, der die Nachrichten schreibt |
| `notification.nc_talk.app_password` | App-Passwort (Nextcloud: Einstellungen > Sicherheit > Geräte & Sitzungen), nicht das normale Passwort. Über `api.setting` nur für Administratoren lesbar |
| `notification.nc_talk.room_token` | Token des Raums, steht im Talk-Link: `https://<host>/call/<token>` |
| `notification.nc_talk.max_attempts` | Versuche je Meldung, Standard 5 |

Solange `url`, `username`, `app_password` oder `room_token` leer ist, tut das Plugin nichts. Nach einer Neuinstallation ist der Versand also aus, bis die Einstellungen gefüllt sind.

## 5. Weitere Versandwege

Ein neuer Weg, z. B. Telegram, braucht:

1. eine Zeile in `api_notification_channel` (z. B. `telegram`, mit Beschreibung),
2. ein eigenes Plugin am Minuten-Timer, das nur Meldungen seiner `channel_id` verschickt, mit eigenen Einstellungen `notification.<id>.*`. Vorlage ist `api_notification_nc_talk`.

Tabellen und das Nextcloud-Plugin bleiben dabei unverändert. Ein Versandweg kann auch aus einer Lösung kommen.

## 6. Parallelbetrieb mit IoTSensorNet

`iot_notification` und der Agent `notify` im IoT-Dashboard bleiben unverändert und laufen weiter. In `api_notification` schreibt vorerst niemand automatisch, es gibt also keinen doppelten Versand. Später stellt das IoT-Dashboard auf `api_notification` um und schreibt die `config_id` als „Agent Config“ in `api_record_meta`.

## 7. Tests

`test/test_notification.py` (Datenbank, Nextcloud ersetzt durch einen Mock von `requests.post`): Standardwerte, Versand, Fehler und `max_attempts`, erneuter Versuch nach `failed`, Nextcloud nicht erreichbar, anderer Versandweg bleibt liegen, ohne Einstellungen kein Versand, gekürzter Fehlertext, Zusatzdaten über `api_record_meta_list`, Registrierung des Handlers.

Nach dem Update auf einer Instanz `tools/metadata.py` laufen lassen (wie `install.sh`), sonst fehlen die Feldmetadaten der neuen Tabellen.
