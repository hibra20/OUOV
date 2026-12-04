# SVG-Karte für GridHorizon aufbauen (`gridplanner-svg/1`)

Fertiges Muster mit jedem Betriebsmittel einmal: [karten-vorlage.svg](karten-vorlage.svg). Alle Ausschnitte
unten stammen daraus. Die Diagramme zeigt die Markdown-Vorschau von VS Code und GitHub an.

## 1. Aufbau der Datei

Die Reihenfolge ist die Zeichenreihenfolge: Was später kommt, liegt oben.

```mermaid
flowchart LR
    ROOT["svg<br/>data-schema = gridplanner-svg/1 (Pflicht)<br/>viewBox (Pflicht)<br/>data-line-width = 3<br/>data-revision (frei)"]
    ROOT --> T["title<br/>Name der Karte"]
    ROOT --> BG["rect id = background"]
    ROOT --> H["g id = highlights<br/>leer, hier zeichnet das Programm"]
    ROOT --> C["g id = circuits, fill = none<br/>alle Stromkreise"]
    ROOT --> S["g id = stations<br/>alle Anlagen"]
    ROOT --> X["g id = crossings<br/>Kreuzungsbögen"]
    ROOT --> L["g id = labels<br/>Beschriftungen"]
```

Die Namen `circuits`, `stations`, `crossings` und `labels` sind frei; sie ordnen nur. `highlights` und
`background` kennt das Programm.

## 2. Welches Betriebsmittel steckt in welchem

Die Verschachtelung der Gruppen **ist** die Zugehörigkeit. Wird eine Gruppe freigeschaltet oder ausgeblendet,
gilt das für alles darin.

```mermaid
flowchart TD
    UA["UA<br/>Umspannanlage"] --> SS["SS<br/>Sammelschiene"]
    UA --> TR["TR<br/>Transformator"]
    SK["SK<br/>Stromkreis"] --> SKZ1["SKZ<br/>Abschnitt"]
    SK --> BEIN["BEIN<br/>Bein eines Drei- oder Vierbeins"]
    BEIN --> SKZ2["SKZ<br/>Abschnitt"]
    BEIN --> KUE["KUE<br/>Kabelübergang"]
    SK --> VS["VS<br/>virtuelle Station"]
    SK --> KUE2["KUE<br/>Kabelübergang"]
    SK --> END1["END<br/>offenes Ende"]
```

## 3. Wie die Betriebsmittel verbunden sind

Verbindungen entstehen **nicht** aus der Geometrie, sondern nur aus Attributen. Dass sich zwei Linien
berühren, sagt dem Programm nichts.

```mermaid
flowchart LR
    SKZ["SKZ Abschnitt"] -- "data-from = data-code" --> A["SS oder VS, KUE, END"]
    SKZ -- "data-to = data-code" --> B["SS oder VS, KUE, END"]
    SKZ -- "data-circuit = id" --> SK["SK Stromkreis"]
    N["BEIN, VS, KUE, END"] -- "data-circuit = id" --> SK
    TXT["text"] -- "data-for = data-code" --> ANY["beliebiges Betriebsmittel"]
    CR["g class = crossing"] -- "data-over und data-under = id" --> SKZ
```

**Ein Abschnitt endet an einer Sammelschiene (SS), nie an der Anlage (UA) oder am Trafo.** Nur so weiß das
Programm, welche Anlagen der Stromkreis verbindet. Ein falscher Wert gibt keine Fehlermeldung; prüfe ihn mit
dem Befehl in Abschnitt 8.

Die Musterkarte als Netz:

```mermaid
flowchart LR
    A380["SS-0001-380<br/>Station A"] -- "SK-380-0001/1" --> B["SS-0002-380<br/>Station B"]
    A380 -- "0002/1, Bein 1" --> VS(("VS-0001"))
    VS -- "0002/2, Bein 2" --> B
    VS -- "0002/3, Bein 3" --> K{"KUE-0001"}
    K -. "0002/4, Bein 3, Kabel" .-> C["SS-0003-380<br/>Station C"]
    B -- "SK-380-0003/1" --> C
    A380 === TR["TR-0001"] === A220["SS-0001-220<br/>Station A"]
    D["SS-0004-220<br/>Station D"] -. "SK-220-0001/1, Kabel" .-> A220
    D -- "SK-220-0002/1" --> E["END-0001"]
```

## 4. Kennungen

| Regel | Beispiel |
|---|---|
| Jede `id` kommt in der ganzen Datei nur einmal vor | |
| `data-code` kommt nur einmal vor | |
| `id` = `data-code`, wobei `/` zu `_` wird | Code `SK-380-0001/1`, id `SK-380-0001_1` |
| Der Code eines Beins endet auf `_B` und Nummer | `SK-380-0002_B3` |
| Diese ids sind vergeben | `highlights`, `background`, `outage-visualisation-…` |

Im Excel-Plan darf `id`, `data-code` oder `data-uuid` stehen.

## 5. Jedes Betriebsmittel

Eine Gruppe ist nur dann ein Betriebsmittel, wenn sie **`id`, `data-type` und `data-code`** hat.

Empfohlene Maße (wie in Muster und Beispielnetz): 380 kV `#D62027`, 220 kV `#008A45`, Leitung 3,
Sammelschiene 12, Kabel `stroke-dasharray="8 5"`, Abgänge im 45°-Winkel 24 Einheiten lang.

### 5.1 UA, Umspannanlage

```mermaid
flowchart TD
    UA["g data-type = UA<br/>id, data-code (Pflicht)<br/>data-name, data-operator, data-uuid"]
    UA --> S1["g data-type = SS, 380"]
    UA --> S2["g data-type = SS, 220"]
    UA --> T["g data-type = TR"]
```

| Anlage | Inhalt | Das Programm ordnet sie ein als |
|---|---|---|
| 380/220 kV | SS 380, SS 220, ein oder mehrere TR | 380/220 |
| 380 kV | SS 380 | 380 |
| 220 kV | SS 220 | 220 |

Die Spannung der Anlage ergibt sich aus ihren Sammelschienen.

```xml
<g id="UA-0001" data-type="UA" data-code="UA-0001" data-name="Station A" data-operator="Netz AG">
  <!-- Trafos und Sammelschienen als eigene Gruppen -->
</g>
```

Mehrere Betreiber: `data-operator="Netz AG;Andere AG"`.

### 5.2 SS, Sammelschiene

```mermaid
flowchart TD
    UA["g UA"] --> SS["g data-type = SS<br/>id, data-code<br/>data-voltage = 380 oder 220 (Pflicht)"]
    SS --> L["line, waagerecht<br/>stroke = Farbe der Ebene<br/>stroke-width = 12"]
```

```xml
<g id="SS-0001-380" data-type="SS" data-code="SS-0001-380" data-voltage="380">
  <line x1="80" y1="140" x2="280" y2="140" stroke="#D62027" stroke-width="12"/>
</g>
```

### 5.3 TR, Transformator

```mermaid
flowchart TD
    UA["g UA"] --> TR["g data-type = TR<br/>id, data-code<br/>data-name = T1"]
    TR --> L1["line von SS 380 zum oberen Kreis"]
    TR --> K1["circle r = 11, rot, fill = none"]
    TR --> K2["circle r = 11, grün, fill = none<br/>Mittelpunkte 16 auseinander"]
    TR --> L2["line von SS 220 zum unteren Kreis"]
    TR --> TX["text T1"]
```

```xml
<g id="TR-0001" data-type="TR" data-code="TR-0001" data-name="T1">
  <line x1="160" y1="140" x2="160" y2="171" stroke="#D62027" stroke-width="3"/>
  <circle cx="160" cy="182" r="11" fill="none" stroke="#D62027" stroke-width="3"/>
  <line x1="160" y1="240" x2="160" y2="209" stroke="#008A45" stroke-width="3"/>
  <circle cx="160" cy="198" r="11" fill="none" stroke="#008A45" stroke-width="3"/>
  <text x="176" y="195" font-size="14" fill="#1A1F27">T1</text>
</g>
```

### 5.4 SK, Stromkreis

```mermaid
flowchart TD
    SK["g data-type = SK<br/>id, data-code<br/>data-voltage = 380 oder 220 (Pflicht)<br/>data-name, data-operator, data-uuid"]
    SK --> Z["ein oder mehrere g SKZ"]
    SK --> B["oder g BEIN, darin die SKZ"]
    SK --> N["dazu VS, KUE, END"]
```

Der Stromkreis selbst enthält keine Linien; die liegen in den Abschnitten. Spannung und Betreiber vererbt er
an alles darin. Zwei Stromkreise gleicher Spannung zwischen denselben zwei Anlagen gelten als parallel.

```xml
<g id="SK-380-0001" data-type="SK" data-code="SK-380-0001" data-name="A – B" data-voltage="380" data-operator="Netz AG">
  <!-- Abschnitte -->
</g>
```

### 5.5 SKZ, Abschnitt (Freileitung oder Kabel)

```mermaid
flowchart TD
    P["g SK oder g BEIN"] --> Z["g data-type = SKZ<br/>id, data-code<br/>data-circuit = id des SK<br/>data-from, data-to<br/>data-conductor = overhead oder cable"]
    Z --> F["Freileitung: path<br/>stroke, stroke-width = 3"]
    Z --> K["Kabel: path<br/>zusätzlich stroke-dasharray = 8 5"]
```

```xml
<g id="SK-380-0001_1" data-type="SKZ" data-code="SK-380-0001/1" data-circuit="SK-380-0001"
   data-conductor="overhead" data-from="SS-0001-380" data-to="SS-0002-380">
  <path d="M200 140 L224 116 L224 92 L236 80 L664 80 L676 92 L676 116 L700 140" stroke="#D62027" stroke-width="3"/>
</g>
```

`data-conductor` steuert das Ein- und Ausblenden von Freileitungen und Kabeln. Die Strichelung allein tut das
nicht.

### 5.6 BEIN, Dreibein und Vierbein

Ein Dreibein ist ein Stromkreis mit drei Bein-Gruppen und einer virtuellen Station in der Mitte. Jedes Bein
lässt sich einzeln freischalten. Ein Vierbein hat ein Bein mehr.

```mermaid
flowchart TD
    SK["g SK-380-0002"] --> B1["g BEIN SK-380-0002_B1"]
    SK --> B2["g BEIN SK-380-0002_B2"]
    SK --> B3["g BEIN SK-380-0002_B3"]
    SK --> VS["g VS-0001"]
    B1 --> Z1["g SKZ 0002/1<br/>SS A nach VS"]
    B2 --> Z2["g SKZ 0002/2<br/>VS nach SS B"]
    B3 --> Z3["g SKZ 0002/3<br/>VS nach KUE"]
    B3 --> Z4["g SKZ 0002/4<br/>KUE nach SS C, Kabel"]
    B3 --> K["g KUE-0001"]
```

```xml
<g id="SK-380-0002_B1" data-type="BEIN" data-code="SK-380-0002_B1" data-circuit="SK-380-0002">
  <g id="SK-380-0002_1" data-type="SKZ" data-code="SK-380-0002/1" data-circuit="SK-380-0002"
     data-conductor="overhead" data-from="SS-0001-380" data-to="VS-0001">
    <path d="M260 140 L284 164 L284 248 L296 260 L440 260" stroke="#D62027" stroke-width="3"/>
  </g>
</g>
```

### 5.7 VS, virtuelle Station (Verzweigungspunkt)

```mermaid
flowchart TD
    SK["g SK, nicht in ein Bein"] --> VS["g data-type = VS<br/>id, data-code<br/>data-circuit"]
    VS --> C["circle r = 8<br/>fill = Farbe der Ebene"]
```

```xml
<g id="VS-0001" data-type="VS" data-code="VS-0001" data-circuit="SK-380-0002">
  <circle cx="440" cy="260" r="8" fill="#D62027"/>
</g>
```

### 5.8 KUE, Kabelübergang

```mermaid
flowchart LR
    Z1["SKZ overhead<br/>data-to = KUE-0001"] --> K["g data-type = KUE<br/>path Raute + line"] --> Z2["SKZ cable<br/>data-from = KUE-0001"]
```

Liegt der Übergang auf einem Bein, kommt er in die Bein-Gruppe, sonst direkt in den Stromkreis.

```xml
<g id="KUE-0001" data-type="KUE" data-code="KUE-0001" data-circuit="SK-380-0002">
  <path d="M520 333 L527 340 L520 347 L513 340 Z" fill="#FFFFFF" stroke="#D62027" stroke-width="3"/>
  <line x1="520" y1="335" x2="520" y2="345" stroke="#D62027" stroke-width="2"/>
</g>
```

### 5.9 END, offenes Ende

```mermaid
flowchart LR
    S["SS"] --> Z["SKZ<br/>data-to = END-0001"] --> E["g data-type = END<br/>line, quer zur Leitung"]
```

```xml
<g id="END-0001" data-type="END" data-code="END-0001" data-circuit="SK-220-0002">
  <line x1="400" y1="510" x2="400" y2="530" stroke="#008A45" stroke-width="3"/>
</g>
```

### 5.10 Kreuzung ohne Verbindung (kein Betriebsmittel)

```mermaid
flowchart TD
    G["g class = crossing<br/>data-over = id des oberen Abschnitts<br/>data-under = id des unteren Abschnitts<br/>transform = translate zum Kreuzungspunkt"]
    G --> R["rect, weiß: unterbricht"]
    G --> P["path: Bogen in der Farbe der oberen Linie"]
```

Ohne `data-type` und `data-code`. Wird einer der beiden Abschnitte ausgeblendet, verschwindet auch der Bogen.
Für eine senkrechte obere Linie zusätzlich `rotate(90)`.

```xml
<g class="crossing" data-over="SK-380-0003_1" data-under="SK-380-0002_2" transform="translate(556 260) rotate(90)">
  <rect x="-6" y="-2.5" width="12" height="5" fill="#FFFFFF"/>
  <path d="M-6 0 C-6 -3.314 -3.314 -6 0 -6 C3.314 -6 6 -3.314 6 0" fill="none" stroke="#D62027" stroke-width="3"/>
</g>
```

### 5.11 Beschriftung (kein Betriebsmittel)

```mermaid
flowchart LR
    T["text data-for = data-code"] -- "verschwindet mit und wählt beim Klick aus" --> E["Betriebsmittel"]
```

```xml
<text x="80" y="124" data-for="UA-0001">Station A</text>
```

Für den angezeigten Namen zählt `data-name`, nicht der Text in der Karte.

## 6. Zeichenregeln

| Regel | Warum |
|---|---|
| **Kein `style="…"` und kein `<style>`.** Farben und Breiten als Attribute: `stroke="…"`, `fill="…"` | Beides wird beim Laden entfernt, die Karte verliert sonst ihr Aussehen |
| `stroke`, `stroke-width` und bei Flächen `fill` an **jede Form selbst**, nicht nur an die Gruppe | Die Hervorhebung liest sie dort |
| Jedes Betriebsmittel braucht mindestens eine Form (`path`, `line`, `circle`, `rect`, `polygon`, `polyline`) | Nur Text gilt als „ohne Symbol“ und kann nicht hervorgehoben werden |
| In `path` nur `M`, `L`, `C`, `Z` mit absoluten Koordinaten. Keine `H`, `V`, `A`, keine Kleinbuchstaben | Sonst springt „zur Auswahl zoomen“ an die falsche Stelle |
| Kein `transform` auf Betriebsmitteln (bei Kreuzungen erlaubt), keine `ellipse` | Gleicher Grund |
| `data-voltage` nur `380` oder `220` | Andere Werte behandelt das Programm wie 380 |
| Datei höchstens 30 MB | |

Erlaubte Elemente: `svg`, `g`, `path`, `line`, `circle`, `ellipse`, `rect`, `polygon`, `polyline`, `text`,
`tspan`, `title`, `desc`, `defs`, `filter`, `feGaussianBlur`. **Alles andere wird samt Inhalt entfernt**, zum
Beispiel `use`, `symbol`, `image`, `a`, `switch`, `marker`, `clipPath`, `mask`, Verläufe und Skripte.

Zeichnest du in Inkscape, Illustrator oder Visio: Diese Programme schreiben gern `style="…"`, `<use>` und
`transform`. In Inkscape beim Speichern als „Optimiertes SVG“ die Option zum Umwandeln von CSS in
XML-Attribute einschalten und Transformationen auflösen. Die ids und `data-…`-Attribute setzt du im
XML-Editor.

`betriebsmittel-bibliothek.svg` im Projekt zeigt Symbole, folgt aber nicht dieser Gruppenform: Übernimm von
dort nur die Formen, nicht die Gruppen.

## 7. Was beim Laden passiert

```mermaid
flowchart TD
    F["Datei laden"] --> A{"lesbares SVG?"}
    A -- nein --> E["Fehlermeldung"]
    A -- ja --> B{"data-schema und viewBox?"}
    B -- nein --> E
    B -- ja --> C["Unerlaubte Elemente und Attribute entfernen"]
    C --> D{"jede id nur einmal,<br/>mindestens ein Betriebsmittel?"}
    D -- nein --> E
    D -- ja --> G["Anlagen, Spannung und Betreiber<br/>aus Verschachtelung und data-from, data-to ableiten"]
    G --> OK["Karte wird angezeigt"]
```

## 8. Eigene Karte prüfen

Im Projektordner:

```sh
.venv/bin/python -c '
import sys; from pathlib import Path; from outage_visualisation.svg_map import load_map
for e in load_map(Path(sys.argv[1]).read_bytes())[1].elements.values():
    print(e.type, e.id, e.voltage, e.stations, "" if e.drawn else "OHNE SYMBOL")
' meine-karte.svg
```

Kontrolliere:

- Jedes Betriebsmittel steht in der Liste. Fehlt eines, fehlt `id`, `data-type` oder `data-code`.
- Jeder `SK` nennt in den eckigen Klammern alle Anlagen, die er verbindet. Fehlt eine, stimmt `data-from`
  oder `data-to` eines Abschnitts nicht.
- Nirgends steht `None` als Spannung oder `OHNE SYMBOL`.

Ansehen: `./start.sh --map meine-karte.svg`
