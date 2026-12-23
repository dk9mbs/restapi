# Oberfläche: Navigation links, Inhalt rechts

Stand: Entwurf (23.12.2026), Branch `features/ui-shell`.

## Ausgangslage

`/ui/home` zeigte den Navigationsbaum als eigene Seite. Ein Klick auf einen Eintrag hat die Seite
gewechselt, und beim Zurückkommen über „Navigator“ war der Baum wieder zugeklappt.

## Aufbau

`/ui/home` ist jetzt eine Shell im Stil eines SAP-Clients: links der Baum, rechts ein `iframe`
mit der Liste oder der Maske. Die Shell selbst wird nie neu geladen, der Baum bleibt also stehen.
Umgesetzt mit HTML, CSS und JavaScript ohne Framework (`templates/base/uishell.htm`).

| Teil | Inhalt |
|---|---|
| Kopfzeile | Baum ein-/ausblenden, Pfad zur aktuellen Seite (App › Eintrag), Benutzer, Start, Abmelden |
| Baum | Ein Knoten je `api_ui_app`, darunter die `api_ui_app_nav_item` (nach Name sortiert). Suchfeld filtert und hebt Treffer hervor, Enter öffnet den ersten Treffer, Escape leert das Feld. `+`/`−` klappt alles auf oder zu |
| Trenner | Breite des Baums ziehen, Doppelklick setzt sie zurück |
| Inhalt | Bestehende Listen und Masken, unverändert. `/ui/start` ist die Startseite mit Datei-Upload, Datenimport und einer Übersicht der Anwendungen |

Die Adresse eines Eintrags ist `url` des Navigationseintrags, ergänzt um `query_string` und
`app_id` der App (für die App-Leiste der Masken).

## Zustand

Im `localStorage` des Browsers (je Browser, nicht je Benutzer):

| Schlüssel | Inhalt |
|---|---|
| `restapi.shell.open` | aufgeklappte Apps |
| `restapi.shell.width` | Breite des Baums |
| `restapi.shell.hidden` | Baum ausgeblendet |
| `restapi.shell.last` | zuletzt geöffnete Seite |

Die Seite im Inhaltsbereich steht außerdem im Fragment der Adresse (`/ui/home#/api/v1.0/data/...`).
So lässt sich eine Ansicht als Lesezeichen speichern, und Neuladen öffnet dieselbe Seite.
Reihenfolge beim Start: Fragment, zuletzt geöffnete Seite, `/ui/start`. Ins `iframe` kommen nur
Pfade derselben Seite (beginnen mit `/`).

Der aktive Eintrag im Baum wird aus der Adresse im Inhaltsbereich bestimmt. Eine Maske
(`/api/v1.0/data/<tabelle>/<id>`) oder Liste (`/api/v1.0/view/<tabelle>/...`) markiert den
Eintrag, dessen Liste auf dieselbe Tabelle zeigt.

## Tastatur

| Taste | Wirkung |
|---|---|
| Strg+K | Suchfeld im Baum |
| Strg+B | Baum ein-/ausblenden |
| Pfeil hoch/runter | im Baum bewegen |
| Pfeil rechts/links | App auf-/zuklappen, links springt von einem Eintrag zur App |

Strg+K und Strg+B wirken auch, wenn der Fokus im Inhaltsbereich liegt.

## Anpassungen an bestehenden Seiten

- `base.htm`: Im `iframe` bekommt `<html>` die Klasse `in-shell`, der Link „Navigator“ in der
  Leiste der Masken wird dann ausgeblendet (Klasse `shell-hide`).
- `login.htm`: Läuft die Sitzung im Inhaltsbereich ab, öffnet sich die Anmeldung im ganzen Fenster
  und führt danach zurück zu `/ui/home`.
- `uishell.htm` im `iframe` (z. B. nach einer Weiterleitung auf `/ui/home`) lädt dort `/ui/start`,
  damit keine Shell in der Shell entsteht.
- Die alte Startseite `uihome.htm` entfällt. Upload und Import sind nach `/ui/start` umgezogen
  (Weiterleitung nach dem Upload ebenfalls `/ui/start`).

## Offen

- Masken und Listen nutzen weiter Bootstrap. Sie könnten in einem zweiten Schritt auf eigenes CSS
  umgestellt werden, damit Shell und Inhalt gleich aussehen.
- Mehrere Inhalte nebeneinander (Tabs wie „neuer Modus“ im SAP-Client) sind nicht enthalten.
- Der Zustand liegt im Browser. Soll er je Benutzer gespeichert werden, bräuchte es eine Tabelle
  oder Benutzereinstellung.
