# GridHorizon

**Multi-Year Outage Coordination**

Hebt geplante Freischaltungen (FS), Außerbetriebnahmen (ABN), Inbetriebnahmen (IBN) und Projekte auf einer
SVG-Netzkarte hervor. Der Plan kommt aus einer Excel-Datei.

**Reine Planungsdarstellung.** Eine geplante Freischaltung ist kein bestätigter Schaltzustand und keine
Schaltfreigabe. Die Hinweise sind aus der Zeichnung abgeleitet und ersetzen keine Netzberechnung.

## Starten

Jedes Release enthält drei Arten von Dateien.

**1. Installierbare App**

| Rechner | Datei | Installieren und starten |
|---|---|---|
| Windows | `…-windows-setup.exe` | ausführen, dann Startmenü. Nur für den angemeldeten Benutzer, ohne Administratorrechte |
| Mac mit Apple-Chip / Intel | `…-macos-arm64.dmg` / `…-macos-x64.dmg` | öffnen, `GridHorizon` auf `Applications` ziehen |
| Ubuntu ab 24.04, Debian ab 13 | `…-linux-amd64.deb` | `sudo apt install ./…-linux-amd64.deb`; öffnet sich im Browser |

**2. Python mit fertig gebauter Oberfläche** (entpacken, starten, nichts zu installieren)

| Rechner | Datei | Start |
|---|---|---|
| mit Python 3.12 bis 3.14 (64 Bit; Windows, Linux, Mac) | `…-python.zip` | `Starten.cmd`, `Starten.command` oder `start.sh`. Die Abhängigkeiten liegen bei, es wird nichts heruntergeladen |
| Windows ohne Python | `…-windows-browser.zip` | `Starten.cmd`. Keine eigene `.exe`, sondern das von der Python Software Foundation signierte Python: der Ausweichweg, wo neue Programme gesperrt werden |

**3. Quellcode:** `…-quellcode.zip`

Gekaufte Signaturzertifikate gibt es nicht; Windows und macOS können beim ersten Start warnen (siehe
`release/LIESMICH.txt`). Die Windows-App braucht für ihr Fenster die WebView2-Laufzeit (auf Windows 11
vorhanden); fehlt sie, öffnet sich der Browser.

Geladene Dateien liegen unter `%LOCALAPPDATA%\GridHorizon`, `~/Library/Application Support/GridHorizon`
bzw. `~/.local/share/GridHorizon`, beim Start aus dem Quellcode unter `var/`.

Zum Ausprobieren: **Beispiel laden** (frei erfundenes Netz) oder die Dateien aus `beispiele/`.

### Aus dem Quellcode

```sh
./start.sh                      # richtet ein und öffnet den Browser
./start.sh --port 8100          # anderer Port (Standard: 47615, sonst ein freier)
./start.sh --map karte.svg      # Karte gleich beim Start laden
./start.sh --workspace ordner   # geladene Dateien woanders ablegen
./start.sh --no-browser         # nur die Adresse ausgeben
```

Voraussetzungen: Python ab 3.12 und Node.js. Nur beim ersten Einrichten werden Pakete aus dem Internet geladen.

## Releases

Jeder Push auf `main` veröffentlicht auf GitHub ein Release:

| Was du tust | Was entsteht |
|---|---|
| committen und pushen | **Dev-Release** (als „Pre-release“ markiert), z. B. `v1.2.1-dev.45` nach `v1.2.0` |
| Version in `backend/outage_visualisation/__init__.py` hochzählen, committen, pushen | **Release**, z. B. `v1.3.0` |

Von Hand geht es auch: **Actions → Release → Run workflow** (mit Versionsnummer), oder `git tag v1.3.0 && git push
origin v1.3.0`. Mit `[skip ci]` in der Commit-Nachricht entsteht nichts. Mehrere Commits in einem Push ergeben ein
Dev-Release für den neuesten Stand.

GitHub testet, prüft die Abhängigkeiten auf bekannte Schwachstellen, baut alle Pakete, startet jedes zur
Probe und legt das Release mit `SHA256SUMS.txt` an. Pull Requests durchlaufen dasselbe ohne Veröffentlichung
(`ci.yml`), montags läuft es zusätzlich von selbst.

Die Paketversionen stehen in `release/constraints.txt`, die Version und Prüfsumme des Windows-Pythons in
`release/build.py`.

## Ablauf

1. **Karte laden** (SVG, Format siehe unten).
2. **Excel-Vorlage** herunterladen. Sie enthält alle Betriebsmittel der geladenen Karte.
3. Blatt `Massnahmen` ausfüllen und mit **Plan importieren** laden.
4. Zeitraum und Filter wählen.
5. Ansicht als SVG oder PNG exportieren.

## Bedienung

Beim ersten Start führt eine kurze Einführung durch die Oberfläche. Sie lässt sich in jedem Schritt
überspringen (auch mit Esc) und mit **?** oben rechts erneut aufrufen. Ohne geladene Karte bietet sie das
Beispielnetz an.

| Bereich | Funktion |
|---|---|
| Auf der Karte zeigen | 380 kV, 380/220 kV und 220 kV einzeln ein- und ausblenden („nur“ zeigt genau eine Ebene), dazu Freileitungen, Kabel, Trafos, Namen und Betreiber |
| Planansicht | **Maßnahmen** hebt hervor. **Netzstand** entfernt zusätzlich, was am letzten Tag des Zeitraums außer Betrieb oder noch nicht in Betrieb ist |
| Zeitplan (Gantt) | Die Achse reicht genau von **von** bis **bis**, gelistet sind nur Maßnahmen in diesem Zeitraum. Tag, Woche, Monat, Quartal, Jahr, Gesamt; ◀ ▶ blättert. Der Filter über den Namen arbeitet wie in Excel: Maßnahmen suchen (Nummer, Typ, Name, Kennung; mehrere Suchen mit Komma), anhaken, OK |
| Streifen „Gesamtplan“ | Klick verschiebt den Zeitraum, Ziehen wählt ihn neu |
| Zeitsimulation (unten auf der Karte) | Durchläuft den Zeitraum von **von** bis **bis** je Tag, Woche oder Monat; Karte und Details zeigen den jeweiligen Schritt, der Zeitplan markiert ihn. **Pause** hält an, **Weiter** setzt fort, **Stopp** zeigt wieder den ganzen Zeitraum. Ist der Zeitraum nur einen Schritt lang, läuft sie bis zum Ende des Plans. Ein anderer Zeitraum, Plan oder eine andere Karte beendet sie |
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

**Ausführlich mit Diagrammen für jedes Betriebsmittel: [docs/SVG-KARTE.md](docs/SVG-KARTE.md)**, dazu die
Musterkarte [docs/karten-vorlage.svg](docs/karten-vorlage.svg).

Beispiel: `beispiele/beispielnetz.svg`. `betriebsmittel-bibliothek.svg` ist eine Symbolbibliothek und keine
ladbare Karte.

## Aufbau

| Ordner | Inhalt |
|---|---|
| `backend/` | Python (FastAPI, Paket `outage_visualisation`): Karte und Excel lesen, Planungsregeln, lokaler Server, Fenster, Tests |
| `frontend/` | React und TypeScript (Vite): Oberfläche, Tests |
| `beispiele/` | Beispielkarte und Beispielplan |
| `release/` | Pakete bauen (`build.py`), festgeschriebene Versionen, Anleitung für Empfänger |
| `.github/` | Prüfungen, Paketbau und Release auf GitHub |
| `var/` | die zuletzt geladene Karte und der Plan, ältere Stände unter `history/` |

## Entwickeln und prüfen

```sh
(cd backend && ../.venv/bin/python -m pytest -q)
(cd frontend && npm test && npm run build)
.venv/bin/python -m outage_visualisation --selftest   # mit --window auch das eigene Fenster (pywebview)

# Oberfläche mit Live-Neuladen, in zwei Terminals
./start.sh --dev                # Port 8000, ohne Sitzungsschlüssel
(cd frontend && npm run dev)
```

## Gestaltung

Farben, Schrift, Buttons und die gefederte Auswahlmarke folgen dem Designsystem „Matte Liquid UI“ von
Rayan Property Services. Alle Farbwerte stehen in `frontend/src/styles.css`. Die Schrift Manrope liegt mit
ihrer Lizenz (SIL Open Font License 1.1) in `frontend/src/assets/`.

## Sicherheit und Grenzen

- Alles bleibt auf dem Rechner. Der Server hört nur auf `127.0.0.1`; das Programm sperrt jede andere
  Verbindung seines Python-Codes, und die Sicherheitsrichtlinie der Seite (CSP) erlaubt ihr nur das Programm
  selbst. Was Browser oder WebView2 von sich aus im Hintergrund senden, steuert das Werkzeug nicht.
- Zugang hat nur, wer die Startadresse bekommt: Ihr Schlüssel gilt einmal und wird gegen ein Cookie getauscht.
  Ist der Browser ganz geschlossen worden und die Seite verlangt das Startprogramm, einfach neu starten.
- Anfragen mit fremdem Hostnamen, ändernde Anfragen anderer Webseiten und übergroße Uploads werden abgewiesen.
- Von geladenen SVG-Dateien bleiben nur erlaubte Elemente und Attribute übrig (keine Skripte, keine externen
  Verweise, auch nicht verschleiert).
- Für eine Person gedacht; keine SharePoint-Anbindung.
- Aus OpenStreetMap abgeleitete Karten unterliegen der ODbL 1.0. Ihre Topologie ist ungeprüft.
