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

**2. Python-Quellcode mit fertig gebauter Oberfläche** (entpacken, Startskript ausführen)

| Rechner | Datei | Start |
|---|---|---|
| mit Python 3.12 bis 3.14 (64 Bit; Windows, Linux, Mac) | `…-python.zip` | `Starten.cmd`, `Starten.command` oder `start.sh`. Erstellt beim ersten Start `.venv`, installiert die Abhängigkeiten und öffnet die Anwendung im Browser |
| Windows ohne Python | `…-windows-browser.zip` | `Starten.cmd`. Keine eigene `.exe`, sondern das von der Python Software Foundation signierte Python: der Ausweichweg, wo neue Programme gesperrt werden |

Das Python-ZIP enthält `backend/` mit den Python-Quellen, `frontend/dist/`, `requirements.txt`
und die Startskripte. Es enthält keine `.whl`-Dateien, keine virtuelle Umgebung und keine
Node-Abhängigkeiten. Nur die erste Einrichtung benötigt Internetzugang oder einen konfigurierten
Paketserver für pip. Spätere Starts verwenden die vorhandene `.venv`; die Anwendung arbeitet lokal.
Node.js wird für dieses Paket nicht benötigt.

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

Von Hand geht es auch: **Actions → Release → Run workflow** auf `main` (mit Versionsnummer), oder `git tag v1.3.0 && git push
origin v1.3.0`. Mit `[skip ci]` in der Commit-Nachricht entsteht nichts. Mehrere Commits in einem Push ergeben ein
Dev-Release für den neuesten Stand.

GitHub testet, prüft die Abhängigkeiten auf bekannte Schwachstellen, baut alle Pakete, startet jedes zur
Probe und legt das Release mit `SHA256SUMS.txt` an. Pull Requests durchlaufen dasselbe ohne Veröffentlichung
(`ci.yml`), montags läuft es zusätzlich von selbst.

Die Paketversionen stehen in `release/constraints.txt`, die Version und Prüfsumme des Windows-Pythons in
`release/build.py`, die Versionen von Python, Node und den Build-Rechnern in `.github/workflows/build.yml`.
Veröffentlicht werden nur genau die sieben Dateien, die die Paket-Jobs gebaut haben (Prüfsummen werden
verglichen). Der Veröffentlichungsschritt läuft in der GitHub-Umgebung `release`; Freigaberegeln dafür sowie
Schutz für `main` und `v*`-Tags stellt der Eigentümer in den Repository-Einstellungen ein.

## Ablauf

1. **Netzkarte:** SVG auswählen, Prüfergebnis ansehen und **SVG übernehmen · Weiter zu Schritt 2** wählen. Der Assistent wechselt zum Plan; die geladene SVG bleibt als kompakte Bestätigung sichtbar.
2. **Plan:** Excel-Datei aus SharePoint auswählen, prüfen und mit **Plan übernehmen · Weiter zur Übersicht** übernehmen. Dieser Schritt ist erst nach der SVG freigeschaltet.
3. **Planung:** Beide Dateien in der Übersicht kontrollieren und **Planung öffnen** wählen, oder direkt mit **Plan als Tabelle bearbeiten** bzw. **Netzgraph öffnen** beginnen. Über **Zurück** oder die Schrittanzeige lassen sich Dateien ersetzen, ohne den bisherigen Stand zu verlieren.

Ohne eigene Dateien: **Beispiel laden**. Fehlt noch eine Excel-Vorlage, öffnet **Optional: nur die Netzkarte ansehen** die Kartenansicht mit dem Vorlagen-Download. Das Blatt `Massnahmen` enthält eine Zeile je Maßnahme und Betriebsmittel.

Die Leiste **Geladener Datenstand** zeigt in jeder Ansicht die SVG- und Excel-Dateinamen sowie den
aktuellen Schritt bzw. Planungsstand. **Speicherort** zeigt die lokal gespeicherten Arbeitsdateien.
Beim erneuten Öffnen des Programms wird der aktive Arbeitsstand wiederhergestellt.
Die bestätigte Rückkehr über das GridHorizon-Logo schließt dagegen Netzkarte und Plan und beginnt
bei Schritt 1 mit einer neuen Dateiauswahl. Der letzte Stand einschließlich MYOP-Dokumentation
wird vorher unter `history/` archiviert. Auch nach einem Neustart bleiben die aktiven Dateien dann leer.

## Bedienung

Beim ersten Start führt eine kurze Einführung durch die Oberfläche. Sie lässt sich in jedem Schritt
überspringen (auch mit Esc) und mit **?** oben rechts erneut aufrufen. Sie erklärt auch den Rückweg zur Startseite über das GridHorizon-Logo. Ohne geladene Karte bietet sie das
Beispielnetz an.

| Bereich | Funktion |
|---|---|
| Auf der Karte zeigen | 380 kV, 380/220 kV und 220 kV einzeln ein- und ausblenden („nur“ zeigt genau eine Ebene), dazu Freileitungen, Kabel, Trafos, Namen und Betreiber |
| Planansicht | **Maßnahmen** hebt hervor. **Netzstand** entfernt zusätzlich, was am letzten Tag des Zeitraums außer Betrieb oder noch nicht in Betrieb ist |
| Zeitplan (Gantt) | Die Achse reicht genau von **von** bis **bis**, gelistet sind nur Maßnahmen in diesem Zeitraum. Tag, Woche, Monat, Quartal, Jahr, Gesamt; ◀ ▶ blättert. Der Filter über den Namen arbeitet wie in Excel: Maßnahmen suchen (Nummer, Typ, Name, Kennung; mehrere Suchen mit Komma), anhaken, OK |
| Streifen „Gesamtplan“ | Klick verschiebt den Zeitraum, Ziehen wählt ihn neu |
| Zeitsimulation (in der Zeitplanleiste) | Durchläuft den Zeitraum von **von** bis **bis** je Tag, Woche oder Monat; Karte und Details zeigen den jeweiligen Schritt, der Zeitplan markiert ihn. **Pause** hält an, **Weiter** setzt fort, **Stopp** zeigt wieder den ganzen Zeitraum. Ist der Zeitraum nur einen Schritt lang, läuft sie bis zum Ende des Plans. Ein anderer Zeitraum, Plan oder eine andere Karte beendet sie |
| Karte | Ziehen verschiebt, Mausrad zoomt, Klick wählt ein Betriebsmittel |
| Details | Daten zur Auswahl, Maßnahmenliste, Hinweise, Importmeldungen |

Nach dem Import zeigt der Zeitplan 30 Tage: ab heute, wenn der Plan gerade läuft, sonst ab der ersten Maßnahme.

Außerbetriebnahmen (ABN) erhalten in der Maßnahmenansicht eine kräftig gepunktete Kontur in der
ABN-Farbe und ein rotes × auf weißem Grund am betroffenen Betriebsmittel. Das Zeichen lässt sich
wie das Betriebsmittel auswählen; beim Überfahren erscheint dessen Name. Die Markierung wird
auch als SVG oder PNG exportiert. In der Netzstandansicht gilt weiterhin der Zustand am Stichtag:
außer Betrieb genommene Betriebsmittel werden entfernt oder auf Wunsch blass angezeigt.

Maßgeblich ist in beiden Ansichten der Zustand am letzten Tag des Zeitraums (ohne Zeitraum: heute),
auch während der Zeitsimulation. In der Maßnahmenansicht gilt:

- **Nach einer ABN** ist das Betriebsmittel dauerhaft nicht mehr vorhanden: Es ist grau und behält in
  jedem späteren Zeitraum die ABN-Markierung, bis eine neue IBN folgt.
- **Vor seiner IBN** (ohne frühere ABN) gibt es das Betriebsmittel noch nicht: Es ist grau markiert
  und wird ab dem IBN-Datum in seinen Farben gezeichnet; auch die Projektfarbe erscheint erst dann.
  Eine Freischaltung in diesem Zeitraum bleibt sichtbar.

Der Status- und der Projektfilter wirken auf diesen Zustand. Wird „Außerbetriebnahme“ unter
„Hervorheben“ abgewählt, entfällt nur die ABN-Markierung; das Grau bleibt.

### Bereiche anpassen

- Die grauen Griffe zwischen den Bereichen lassen sich ziehen: Filter, Details, Zeitplan, die Namensspalte im
  Zeitplan und die Höhe der Auswahl in den Details.
- Doppelklick auf einen Griff stellt die Standardgröße wieder her. Mit der Tastatur: Pfeiltasten
  (mit Umschalt in großen Schritten), Pos1, Ende, Eingabe.
- Kleine Pfeile direkt an **Filter**, **Zeitplan** und **Details** blenden die Bereiche aus und ein. Eingeklappte Bereiche behalten einen kleinen Pfeil zum Öffnen.
- Das Vollbildsymbol oben rechts öffnet die Anwendung im Browser-Vollbild; erneuter Klick oder Esc beendet es.
- Klick auf das GridHorizon-Logo führt nach Bestätigung zur Willkommensseite und leert die aktive Dateiauswahl. Netzkarte und Plan werden vorher mit MYOP-Dokumentation archiviert. Danach zuerst die SVG und anschließend den Excel-Plan neu auswählen. **Abbrechen** lässt den geladenen Stand unverändert.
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

## Wenn eine Datei nicht passt

Der Dialog **Datei prüfen** nennt unter **Warum die SVG nicht passt** bzw. **Warum die Excel-Datei nicht
passt** den ersten Fehler mit allem, was zum Korrigieren nötig ist:

- **Wo:** bei Excel Blatt, Zeile, Zelle und Spalte; bei der SVG die Zeile in der Datei und die Kennung.
- **Gefunden** und **Erwartet:** was dort steht und was dort stehen müsste.
- **Abhilfe:** was zu tun ist. Bei einer unbekannten Kennung nennt sie ähnliche Kennungen der Karte (abweichende
  Schreibweise, führende Nullen, ein Tippfehler) oder weist darauf hin, dass der Name statt der Kennung
  eingetragen ist. Übernommen wird nur, was wirklich in der Datei steht; ähnliche Kennungen sind Vorschläge.

Darunter steht das **Prüfprotokoll** mit allen Fehlern und Hinweisen, filter- und durchsuchbar. **Bericht
kopieren** legt es als Text in die Zwischenablage. **Datei als Tabelle ansehen** markiert die fehlerhaften
Zellen der Arbeitsmappe, **Struktur als Graph ansehen** zeigt den Aufbau der SVG – auch wenn die Datei
abgewiesen wurde. Passt eine neue Karte nicht zum geladenen Plan, lässt sich auch dieser mit markierten Zeilen
öffnen.

**Prüfung nicht möglich** heißt dagegen: Die Datei wurde gar nicht geprüft, etwa weil das Programm nicht
antwortet. **Keine Verbindung zur Sitzung** erscheint, wenn die Seite nicht mehr zum laufenden Programm gehört,
zum Beispiel nach einem Neustart oder Update: GridHorizon beenden und über das Startprogramm neu öffnen.

## Plan als Tabelle und Netzgraph

In der Planung schaltet **Karte · Tabelle · Netzgraph** über der Karte um, was in der Mitte steht. Dieselben
Ansichten öffnen sich über die Knöpfe oben in einem Fenster neben der Anwendung, das sich verschieben, in der
Größe ändern, vergrößern und mit **×** oder Esc schließen lässt.

### Tabelle

Eine Tabelle für den ganzen Plan: das Blatt `Massnahmen`, dazu `Projekte` und `Projekt_Equipment`, wenn sie
ausgefüllt sind. Rechts neben **Ende** stehen **Besprochen Beginn** und **Besprochen Ende**. Die MYOP-Blätter und
-Spalten werden hier nicht gezeigt, bleiben aber in der Excel-Datei. Suche über alle Spalten, Sortieren per Klick
auf die Spaltenüberschrift, **nur Zeilen mit Meldungen**; ein Klick auf die Zeilennummer zeigt die Maßnahme auf
der Karte. Zeilennummer und erste Spalte bleiben beim seitlichen Scrollen stehen.

| Bedienung | Wirkung |
|---|---|
| Zelle anklicken | Bearbeiten. **Tab** zur nächsten änderbaren Zelle, **Enter** eine Zeile tiefer, **Esc** bricht ab |
| **Zeile hinzufügen** | Neue Maßnahme oder weiteres Betriebsmittel; besprochene Termine nach dem Übernehmen |
| **✕** vor der Zeile | Zeile löschen (**↺** nimmt das zurück). In Excel bleibt sie als leere Zeile stehen, damit Formeln stimmen |
| **Prüfen & übernehmen** | Prüft alle gesammelten Änderungen wie beim Import. Übernommen wird alles oder nichts; bei Fehlern stehen Grund und Stelle dabei, die Eingaben bleiben erhalten |
| **Verwerfen** | Alle noch nicht übernommenen Eingaben zurücknehmen |

Was gesperrt ist, ist grau; ein Klick darauf nennt den Grund:

- **Freischaltungen:** Der gemeldete **Beginn** und das gemeldete **Ende** bleiben stehen. Neue Termine kommen unter
  **Besprochen Beginn / Ende** und werden wie in einer Besprechung als bestätigte Änderung im Verlauf
  festgehalten. Dafür ist ein **Bearbeiter** nötig, sofern keine Besprechung läuft. Beide Zellen leeren führt zum
  gemeldeten Zeitraum zurück. Ist etwas besprochen, bleiben `Massnahme_ID` und `Typ` fest.
- **ABN und IBN:** Hier gibt es keine besprochenen Termine. Beginn und Ende werden direkt geändert, mit einem Vermerk
  im Verlauf.
- **Formeln** werden nicht überschrieben, und eingetippter Text wird nie zu einer Formel. Formeln, die von geänderten
  Zellen abhängen, rechnet erst Excel neu.
- Hat eine Maßnahme mehrere Zeilen, gelten ID, Typ, Termine, Status und Projekt für alle gemeinsam.

Vor jeder Übernahme wird der bisherige Stand unter `history/` abgelegt (Dateiname mit `Stand-`). Bei sehr großen
Plänen dauert das Prüfen und Speichern: bei 50.000 Zeilen auf einem aktuellen Mac etwa eine halbe Minute für
besprochene Termine und knapp eine Minute für andere Zellen.

### Netzgraph

| Bedienung | Wirkung |
|---|---|
| **Netz** / **Datenbank** | Anlagen und ihre Verbindungen, oder alles als Knoten wie in einer Graphdatenbank: jede Gruppe der SVG und, mit geladenem Plan, jede Maßnahme und jedes Projekt |
| Knotentypen (Datenbank) | Mit Anzahl; Anklicken blendet einen Typ aus und ein |
| **nur Auffälliges** | Nur Knoten mit Meldungen oder fehlendem Ziel und was an ihnen hängt |
| **Struktur der Daten** | Welche Typen wie verbunden sind und wie oft; **… ohne Ziel** listet Verweise ins Leere |
| **Wie in der Karte** / **Entzerrt** | Lage wie in der Zeichnung, oder frei angeordnet |
| **Umgebung der Auswahl** | Nur zeigen, was 1, 2 oder 4 Schritte von der Auswahl entfernt ist |
| Suche (Name, Code, id) | Treffer anklicken: Die Auswahl wird hervorgehoben und ins Bild geholt |
| Klick auf einen Knoten | Verbindungen, Beziehungen, Attribute; bei Maßnahmen die Werte und **Zur Zeile in der Tabelle** |
| **ohne Verbindung**, **auffällige Knoten** | Listen dessen, was vermutlich nicht stimmt |

Gestrichelt umrandet ist, worauf verwiesen wird, was aber fehlt. Namen, die übereinander lägen, erscheinen beim
Hineinzoomen oder beim Zeigen auf den Knoten. Einen abgewiesenen Plan zeigt **Datei als Graph ansehen** im
Prüfdialog genauso: So sieht man, welche Maßnahmen ins Leere verweisen.

## MYOP Meeting Mode

**Besprechung starten** erfasst Datum, Titel, Bearbeiter und optional Teilnehmer. Die laufende
Besprechung bleibt auch nach einem Neustart verfügbar. Unter **Discussed in MYOP** lassen sich
FS-Balken in ganzen Kalendertagen verschieben und an beiden Enden anpassen. Verschieben erhält
die Freischaltdauer auch über einen Sommer-/Winterzeitwechsel; falls nötig passt sich die Enduhrzeit an.
Checkboxen wählen mehrere Freischaltungen für eine gemeinsame
Verschiebung. Der Griff ↕ ändert per Ziehen oder Pfeiltasten die Zeilenreihenfolge.
Die Balken und ihre Enden lassen sich ebenfalls mit Links/Rechts bedienen; Umschalt bewegt sieben Tage.

Nach einer Terminänderung zeigt ein Dialog bisherigen und neuen Zeitraum, Verschiebung und
Daueränderung. Erst **Änderung bestätigen** übernimmt und protokolliert die Änderung.
**Verwerfen** stellt den bisherigen Stand wieder her. **Als Vorschlag protokollieren** hält einen
Vorschlag im Verlauf fest, ohne die Planung zu ändern.

Ein grauer Referenzbalken zeigt weiterhin den ursprünglich gemeldeten Zeitraum. Farbige Balken
und Abweichungsmarkierungen zeigen die MYOP-Planung. Der Tooltip vergleicht beide Zeiträume.
**Gemeldet / Discussed in MYOP** schaltet Gantt, Details und Netzkarte gemeinsam um.

**Discussion History** zeigt den unveränderlichen Verlauf je Freischaltung oder Projekt.
Projektverläufe enthalten auch die Einträge ihrer Freischaltungen. Während einer Besprechung können
allgemeine Kommentare und offene Klärungspunkte ohne Terminänderung ergänzt werden.
**Beenden & Summary** fasst Freischaltungen, Änderungen, Kommentare, offene Punkte und Projekte
zusammen. Frühere Zusammenfassungen bleiben über die Besprechungsliste erreichbar.

**Plan exportieren** speichert die ursprüngliche Arbeitsmappe mit separaten MYOP-Daten:

- `FS_ID` identifiziert jeden getrennten Zeitraum eindeutig, auch bei wiederholter `Massnahme_ID`.
- Unter dem Spaltenpräfix `Discussed in MYOP |` stehen `MYOP Start`, `MYOP End`, `MYOP Status`,
  `Meeting Date`, `Comment`, `Modified By` und `Revision`.
- `MYOP Discussion History` enthält alle ursprünglichen Meldungen, Vorschläge, bestätigten
  Änderungen, Kommentare und offenen Punkte. Kommentare werden mit Datum ergänzt.
- `MYOP Meetings`, `MYOP Meeting Summary` und `MYOP Row Order` erhalten Besprechungen,
  Zusammenfassungen und Zeilenreihenfolge für den erneuten Import.

Gemeldete Termine, ursprüngliche Kommentare, zusätzliche Spalten, Blätter und Formeln bleiben
bestehen. Für den Rückweg nach SharePoint bleibt eine vorhandene strukturierte Excel-Tabelle
mit ihrem Namen, Tabellenstil und ihren Originalspalten erhalten. Die MYOP-Spalten werden in
dieselbe Tabelle aufgenommen; Filter und Tabellenbereich werden entsprechend erweitert. Auch
die Dokumentationsblätter sind strukturierte Excel-Tabellen. Der Download verwendet den
ursprünglichen Dateinamen, sodass die Datei als neue Dokumentversion in SharePoint abgelegt werden kann. Der Export lässt sich mit **Plan importieren** einschließlich MYOP-Historie wieder laden.
Sehr lange Kommentarzusammenstellungen werden in Übersichts-Zellen gekürzt; die vollständigen
Einträge bleiben im Historienblatt erhalten.

Beim Import eines älteren Stands derselben FS-IDs bleiben bekannte Historieneinträge und neuere
MYOP-Revisionen erhalten. Widersprüchliche Einträge werden mit einer Meldung zurückgewiesen, ebenso neue
Einträge in beendeten Besprechungen und MYOP-Termine ohne passenden bestätigten Historieneintrag. Die Prüfung
vor dem Import listet unter „MYOP-Abgleich“, was die Datei am abgestimmten Stand ändert.
Beim Schließen oder Ersetzen eines besprochenen Plans wird der vollständige MYOP-Stand unter
`history/` archiviert.

**Eine bestätigte MYOP-Terminänderung ist keine verbindliche betriebliche Freigabe.**

## Excel-Format

Spaltennamen in der ersten Zeile. Vor der Übernahme prüft die Oberfläche Datei, Struktur, Termine, Kennungen und MYOP-Daten. Fehler mit Blatt und Zeile blockieren den Import; Hinweise können nach Prüfung übernommen werden. Bis zur Bestätigung bleibt der bisherige Datenstand unverändert.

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

Kennungen sind die Codes (`data-code`) oder Gruppen-ids der Karte; auch UUID und frühere ids (`data-alias`)
werden angenommen. Es wird nie ungefähr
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
- Die Datei folgt der Figma-Ebenenstruktur: beliebig viele Netze `Netzkarte-…-SVG`, darin je Spannungsebene
  eigene Kategorien (`Leitungen …`, `Werke_…`), dazu `Werke frame`, `Grossgeraete`, `Grenzen`, `trafo`,
  `Legende` und `loose elements`. Container sind frei benennbar und beliebig tief verschachtelbar.
- Jedes Objekt ist eine Gruppe mit einer id `_UUID`; die fachliche Kennung steht in `data-code`.
  `data-parent="ELTERN-ID"` verknüpft einen Trafo mit seiner Anlage, `data-for` Beschriftungen und Werksrahmen.
- 110 und 52 kV werden nur gezeichnet. Schatten gibt es nicht.
- Leitungen kreuzen sich ohne Bogen; `Leitungen 380` liegt immer oben.
- Hover über Leitung oder Abschnitt zeigt den Leitungsnamen direkt am Mauszeiger.

```sh
.venv/bin/python -m outage_visualisation --figma alt.svg neu.svg   # Zeichnung in die Struktur umbauen
.venv/bin/python -m outage_visualisation --figma-check neu.svg     # XML, Ebenenstruktur und ids prüfen
```

**Vollständiger Baum, Attributmatrix und Beispiele: [docs/SVG-KARTE.md](docs/SVG-KARTE.md).** Direkt ladbares
Figma-Muster: [docs/figma-netzkarte.svg](docs/figma-netzkarte.svg). Die ergänzende
[Musterkarte aller Betriebsmittel](docs/karten-vorlage.svg) enthält auch Dreibein, Kabelübergang und offenes Ende.

Beispiel: `beispiele/beispielnetz.svg`. `betriebsmittel-bibliothek.svg` zeigt alle Symbole und lässt sich als
Karte laden.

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

Der Modus `--dev` hat keinen Zugangsschutz; jeder Benutzer des Rechners erreicht ihn. Feste Versionen der
Testwerkzeuge stehen in `release/constraints-test.txt`.

## Gestaltung

Farben, Schrift, Buttons und die gefederte Auswahlmarke folgen dem Designsystem „Matte Liquid UI“ von
Rayan Property Services. Alle Farbwerte stehen in `frontend/src/styles.css`. Die Schrift Manrope liegt mit
ihrer Lizenz (SIL Open Font License 1.1) in `frontend/src/assets/`.

## Sicherheit und Grenzen

- Alles bleibt auf dem Rechner. Der Server hört nur auf `127.0.0.1`; das Programm sperrt jede andere
  Verbindung seines Python-Codes, und die Sicherheitsrichtlinie der Seite (CSP) erlaubt ihr nur das Programm
  selbst. Was Browser oder WebView2 von sich aus im Hintergrund senden, steuert das Werkzeug nicht.
- Zugang hat nur, wer die Startadresse bekommt: Ihr Schlüssel gilt einmal und wird gegen ein Cookie und ein
  Sitzungstoken getauscht, das nur die Oberfläche selbst mitschickt. Unter Linux kann außerdem kein anderer
  Benutzer des Rechners den Schlüssel einlösen. Meldet die Seite „Keine Verbindung zur Sitzung“, GridHorizon neu starten.
- Gespeicherte Karten, Pläne und das Archiv `history/` sind unter Linux und macOS nur für das eigene
  Benutzerkonto lesbar. Unter Windows gelten die Rechte des Ordners im Benutzerprofil.
- Anfragen mit fremdem Hostnamen und ändernde Anfragen anderer Webseiten werden abgewiesen.
- Karten und Pläne dürfen beliebig groß sein; das Programm setzt keine Größen- oder Zeilengrenzen. Grenzen setzen
  nur Arbeitsspeicher und Geduld: Eine sehr große oder beschädigte Datei kann den Rechner stark belasten. Dann das
  Programm beenden; vor dem Übernehmen wurde noch nichts geändert.
- Von geladenen SVG-Dateien bleiben nur erlaubte Elemente und Attribute übrig (keine Skripte, keine externen
  Verweise, auch nicht verschleiert). Namen, die mit `outage-visualisation-` beginnen, sind dem Programm
  vorbehalten.
- **Exportierte Excel-Dateien** behalten Formeln, externe Verweise und Datenverbindungen der importierten
  Mappe, damit der Rückweg nach SharePoint funktioniert. Sie werden nicht bereinigt wie die Karte; Mappen aus
  fremder Quelle entsprechend behandeln. Verbundene Zellen im Bereich der Datentabelle werden beim Speichern
  aufgelöst, weil eine Excel-Tabelle keine enthalten kann.
- **SVG- und PNG-Export** zeigen die Ansicht: Entfernte oder ausgeblendete Betriebsmittel sind nicht in der
  Datei, blass dargestellte schon. Alle sichtbaren Betriebsmittel stehen mit Namen und Kennungen darin.
- Jede importierte Datei bleibt unter `history/`, auch nach „Plan schließen“. Wer vertrauliche Stände
  entfernen will, löscht sie dort selbst.
- Für eine Person gedacht. SharePoint-Dateien werden lokal geprüft und bearbeitet; der Rückweg nach SharePoint erfolgt über den Excel-Export und manuellen Upload.
- Aus OpenStreetMap abgeleitete Karten unterliegen der ODbL 1.0. Ihre Topologie ist ungeprüft.
