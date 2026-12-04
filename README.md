# MYOP-Outage-Visu (Outage Visualisation)

Hebt geplante Freischaltungen (FS), Außerbetriebnahmen (ABN), Inbetriebnahmen (IBN) und Projekte auf einer
SVG-Netzkarte hervor. Der Plan kommt aus einer Excel-Datei.

**Reine Planungsdarstellung.** Eine geplante Freischaltung ist kein bestätigter Schaltzustand und keine
Schaltfreigabe. Die Hinweise sind aus der Zeichnung abgeleitet und ersetzen keine Netzberechnung.

## Starten

```sh
./start.sh                      # danach http://127.0.0.1:8000 öffnen
./start.sh --port 8100          # anderer Port
./start.sh --map karte.svg      # Karte gleich beim Start laden
./start.sh --workspace ordner   # geladene Dateien woanders ablegen (Standard: var/)
```

Voraussetzungen: Python 3 und Node.js. Beim ersten Start richtet das Skript die Python-Umgebung (`.venv`)
und die Node-Pakete ein; dafür ist eine Internetverbindung nötig.

Zum Ausprobieren: **Beispiel laden** (frei erfundenes Netz) oder die Dateien aus `beispiele/`.

## Ablauf

1. **Karte laden** (SVG, Format siehe unten).
2. **Excel-Vorlage** herunterladen. Sie enthält alle Betriebsmittel der geladenen Karte.
3. Blatt `Massnahmen` ausfüllen und mit **Plan importieren** laden.
4. Zeitraum und Filter wählen.
5. Ansicht als SVG oder PNG exportieren.

## Bedienung

| Bereich | Funktion |
|---|---|
| Auf der Karte zeigen | 380 kV, 380/220 kV und 220 kV einzeln ein- und ausblenden („nur“ zeigt genau eine Ebene), dazu Freileitungen, Kabel, Trafos, Namen und Betreiber |
| Planansicht | **Maßnahmen** hebt hervor. **Netzstand** entfernt zusätzlich, was am letzten Tag des Zeitraums außer Betrieb oder noch nicht in Betrieb ist |
| Zeitplan (Gantt) | Die Achse reicht genau von **von** bis **bis**, gelistet sind nur Maßnahmen in diesem Zeitraum. Tag, Woche, Monat, Quartal, Jahr, Gesamt; ◀ ▶ blättert |
| Streifen „Gesamtplan“ | Klick verschiebt den Zeitraum, Ziehen wählt ihn neu |
| Karte | Ziehen verschiebt, Mausrad zoomt, Klick wählt ein Betriebsmittel |
| Details | Daten zur Auswahl, Maßnahmenliste, Hinweise, Importmeldungen |

Nach dem Import zeigt der Zeitplan 30 Tage: ab heute, wenn der Plan gerade läuft, sonst ab der ersten Maßnahme.

### Bereiche anpassen

- Die grauen Griffe zwischen den Bereichen lassen sich ziehen: Filter, Details, Zeitplan, die Namensspalte im
  Zeitplan und die Höhe der Auswahl in den Details.
- Doppelklick auf einen Griff stellt die Standardgröße wieder her. Mit der Tastatur: Pfeiltasten
  (mit Umschalt in großen Schritten), Pos1, Ende, Eingabe.
- **Filter**, **Zeitplan** und **Details** oben blenden die Bereiche aus und ein.
- Die Abschnitte der Filterleiste lassen sich einklappen.
- Größen und Zustände merkt sich der Browser.

Das Ausblenden betrifft nur die Darstellung. Listen und Hinweise bleiben vollständig.

## Wenn etwas nicht dargestellt werden kann

Nichts wird stillschweigend übergangen oder erraten:

- Nennt der Plan ein Betriebsmittel, das in der Karte fehlt, nicht zum angegebenen Stromkreis gehört oder kein
  Symbol hat, öffnet sich beim Import ein Fehlerdialog mit Maßnahme, Kennung, Grund, Blatt und Zeile.
- **⚠ n nicht darstellbar** oben öffnet den Dialog erneut. Die Maßnahmenliste führt die Fälle unter
  „Nicht darstellbar“.
- Beim Klick auf eine Maßnahme oder einen Suchtreffer, der gerade nicht sichtbar ist, nennt eine rote Meldung
  den Grund (ausgeblendet, entfernt, außerhalb von Zeitraum oder Filtern).
- Findet die Suche nichts, steht das darunter.

## Excel-Format

Spaltennamen in der ersten Zeile. Eine fehlerhafte Zeile wird gemeldet und nicht übernommen.

### Blatt `Massnahmen`

Eine Zeile je Maßnahme und Betriebsmittel. Für mehrere Betriebsmittel dieselbe `Massnahme_ID` wiederholen.

| Spalte | Pflicht | Inhalt |
|---|---|---|
| `Massnahme_ID` | ja | eigene Kennung, z. B. `FS-2027-001` |
| `Typ` | ja | `FS`, `ABN` oder `IBN` |
| `Stromkreis_ID` | eine von beiden | ganzer Stromkreis |
| `Equipment_ID` | eine von beiden | einzelnes Teil: Bein (`…_B1`), Abschnitt, Trafo, Sammelschiene, Anlage. Zusammen mit `Stromkreis_ID` wird geprüft, dass das Teil dazugehört |
| `Beginn` | ja | Datum oder Datum mit Uhrzeit (Europe/Berlin) |
| `Ende` | bei FS | ein Ende ohne Uhrzeit gilt bis Tagesende |
| `Status` | nein | `Draft` (Standard), `Requested`, `Under Coordination`, `Coordinated`, `Confirmed`, `In Progress`, `Completed`, `Postponed`, `Rejected`, `Cancelled`; auch deutsch |
| `Projekt_ID` | nein | Verweis auf das Blatt `Projekte` |
| `UENB`, `Grund`, `Verantwortlich`, `Kommentar` | nein | Zusatzangaben |

Kennungen sind die Gruppen-ids der Karte; auch Kürzel und UUID werden angenommen. Es wird nie ungefähr
zugeordnet. Englische Spaltennamen wie `Measure_ID`, `Circuit_ID` oder `Start_Date` werden ebenfalls erkannt.

### Blatt `Projekte`

`Projekt_ID`, `Projektname`, `Farbe` (`#RRGGBB`, optional), `Status`, `Beginn`, `Ende`.

### Blatt `Projekt_Equipment`

`Projekt_ID`, `Stromkreis_ID`, `Equipment_ID`. So sind Projekte auch ohne Maßnahmen sichtbar.

## Kartenformat `gridplanner-svg/1`

- Wurzelelement mit `data-schema="gridplanner-svg/1"`, `viewBox`, `data-line-width`.
- `<g id="highlights">` hinter dem Netz.
- Jedes Betriebsmittel ist eine Gruppe `<g id="…" data-type="…" data-code="…" data-uuid="…">`.
  Typen: `UA`, `SS`, `TR`, `SK`, `BEIN`, `SKZ`, `VS`, `KUE`, `END`.
- Verschachtelung: Stromkreis → Beine → Abschnitte; Anlage → Sammelschienen und Trafos. Ein Dreibein ist eine
  Gruppe mit drei Bein-Gruppen, die einzeln geschaltet werden können.
- Beschriftungen: `<text data-for="CODE">`.

Beispiel: `beispiele/beispielnetz.svg`. `betriebsmittel-bibliothek.svg` ist eine Symbolbibliothek und keine
ladbare Karte.

## Aufbau

| Ordner | Inhalt |
|---|---|
| `backend/` | Python (FastAPI, Paket `outage_visualisation`): Karte und Excel lesen, Planungsregeln, Tests |
| `frontend/` | React und TypeScript (Vite): Oberfläche, Tests |
| `beispiele/` | Beispielkarte und Beispielplan |
| `var/` | die zuletzt geladene Karte und der Plan, ältere Stände unter `history/` |

## Entwickeln und prüfen

```sh
(cd backend && ../.venv/bin/python -m pytest -q)
(cd frontend && npm test && npm run build)
(cd frontend && npm run dev)    # Oberfläche mit Live-Neuladen; das Backend läuft separat auf Port 8000
```

## Gestaltung

Farben, Schrift, Buttons und die gefederte Auswahlmarke folgen dem Designsystem „Matte Liquid UI“ von
Rayan Property Services. Alle Farbwerte stehen in `frontend/src/styles.css`. Die Schrift Manrope liegt mit
ihrer Lizenz (SIL Open Font License 1.1) in `frontend/src/assets/`.

## Sicherheit und Grenzen

- Der Server hört nur auf `127.0.0.1` und hat keine Anmeldung. Nicht ins Netz stellen.
- Von geladenen SVG-Dateien bleiben nur erlaubte Elemente und Attribute übrig (keine Skripte, keine externen
  Verweise).
- Für eine Person gedacht; keine SharePoint-Anbindung.
- Aus OpenStreetMap abgeleitete Karten unterliegen der ODbL 1.0. Ihre Topologie ist ungeprüft.
