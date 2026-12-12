# SVG-Karte für GridHorizon aufbauen (`gridplanner-svg/1`)

Fertiges Muster mit jedem Betriebsmittel einmal: [karten-vorlage.svg](karten-vorlage.svg). Die Ausschnitte in
den Abschnitten 1 bis 5 sind zur Lesbarkeit mit sprechenden ids geschrieben. In der Vorlage tragen dieselben
Gruppen ids im Format `_UUID`; die Kennung steht in `data-code`, eine abweichende frühere id in `data-alias`.
Die Diagramme zeigt die Markdown-Vorschau von VS Code und GitHub an.

## 0. Die Figma-Ebenenstruktur

Ein vollständiges, ladbares Beispiel: **[figma-netzkarte.svg](figma-netzkarte.svg)**. Die Datei kann direkt
als Karte in GridHorizon geladen und im XML-Editor untersucht werden. Genauso aufgebaut sind
[karten-vorlage.svg](karten-vorlage.svg), `beispiele/beispielnetz.svg` und die Symbolsammlung
`betriebsmittel-bibliothek.svg`.

### 0.1 Der Baum

Eine Datei enthält beliebig viele eigenständige Netze. Jedes ist eine Gruppe `Netzkarte-…-SVG` direkt unter
`svg`. Figma zeigt die vordere Ebene oben; SVG malt dagegen spätere Elemente über frühere. Deshalb steht der
Baum im XML von **hinten nach vorne**:

```text
svg  data-schema="gridplanner-svg/1"  viewBox="…"
├── title, desc, defs
├── rect id="background"
├── g id="Netzkarte-Netz1-SVG"
│   ├── Leitungen 52            data-layer="lines-52"
│   ├── Leitungen 110           data-layer="lines-110"
│   ├── Leitungen 220           data-layer="lines-220"
│   │   └── Container (optional, frei benannt, beliebig tief)
│   │       └── _UUID
│   │           ├── .220kV          Vektor direkt im Objekt, ohne zusätzliche Gruppe
│   │           ├── label           optional
│   │           └── mastknoten      optional: Rectangle, Text
│   ├── Leitungen 380           data-layer="lines-380"
│   ├── Werke_52, Werke_110     data-layer="stations-52", "stations-110"
│   ├── Werke_220, Werke_380    data-layer="stations-220", "stations-380"
│   │   └── Container … └── _UUID
│   │           ├── substation-large oder substation-small
│   │           └── divider         optional
│   ├── Werke frame             data-layer="station-frames"
│   │   └── Container … └── _UUID
│   │           ├── text
│   │           └── box └── border
│   ├── Grossgeraete            data-layer="large-equipment"
│   │   └── Container … └── _UUID
│   │           ├── main vectors
│   │           └── Text
│   └── Grenzen, trafo, Legende, loose elements     frei, ohne Objekt-ids
└── g id="Netzkarte-Netz2-SVG"   gleich aufgebaut
```

Alle zwölf Kategorien stehen in jedem Netz, auch wenn sie leer sind. Freie Ebenen, die in der
Zeichnung unter den Betriebsmitteln liegen (etwa eine Legendenfläche im Hintergrund), stehen vor
`Leitungen 52`; so bleibt die Zeichenreihenfolge erhalten.

### 0.2 Regeln

| Regel | Umsetzung im SVG |
|---|---|
| Container | Anzahl, Name und Tiefe sind frei. Der Name steht in `data-name`, die `id` ist daraus abgeleitet. |
| Wiederkehrende Namen | Die `id` wird nummeriert (`LK1`, `LK1_2`, `_380kV`, `_380kV_2`), `data-name` bleibt gleich. Leerzeichen werden `_`, eine id, die mit einer Ziffer beginnt, bekommt `_` davor. |
| Objekte | Jedes Betriebsmittelobjekt ist eine Gruppe mit `id="_UUID"`, in der ganzen Datei nur einmal. Alles, was zum Objekt gehört, liegt darin. Objektgruppen werden in jeder Tiefe erkannt. |
| Beständige ids | Eine vorhandene `_UUID` bleibt. Sonst wird `data-uuid` übernommen, sonst die id aus der Kennung abgeleitet: Dieselbe Kennung ergibt immer dieselbe id. Bei reiner Zeichnung ohne Kennung gilt die bisherige id, der Name oder die Form. |
| Unterebenen | Leitungsvektoren liegen direkt im Objekt und heißen `.380kV`, `.220kV`, `.110kV` oder `.52kV` (`data-name`, optional `data-part="voltage"`). Dafür ist keine zusätzliche Gruppe nötig. Andere Unterebenen sind Gruppen mit `data-part` (`label`, `mastknoten`, `substation`, `divider`, `vectors`, `text`, `box`, `border`, `rectangle`). Ältere Spannungsgruppen bleiben kompatibel. |
| Transformatoren | Stehen unter `Grossgeraete`; `data-parent` nennt die id der Anlage. |
| 110 und 52 kV | Reine Zeichnung: Objekt mit `_UUID`, aber ohne `data-type` und `data-code`. Sie sind nicht planbar. 52-kV-Leitungen haben weder `label` noch `mastknoten`. |
| Grenzen, Legende, trafo, loose elements | Ohne Objekt-ids. |
| Kreuzungen | Leitungen kreuzen sich oder laufen untereinander durch, ohne Bogen und ohne Unterbrechung. Die höhere Spannung liegt oben, `Leitungen 380` immer über allen anderen Leitungsebenen. Das gilt innerhalb eines Netzes; mehrere Netze liegen in Dateireihenfolge übereinander. |
| Schatten | Für neue Karten keine Schatten, Schatten-Ebenen oder Weichzeichner-Filter zeichnen. Vorhandene dekorative Schatten werden beim Laden entfernt und verhindern den Import nicht. Betriebsmittel mit „shadow“ oder „Schatten“ im Namen bleiben erhalten. Hervorhebungen zeichnet das Programm erst zur Laufzeit. |
| `label` und `mastknoten` | Werden mit dem Objekt ausgeblendet, aber nicht mit hervorgehoben. |
| Tiefe | Container bis 1000 Ebenen; darüber hinaus wird die Datei mit Begründung abgewiesen. |

Die Betriebsmittelattribute bleiben Pflicht: Ein unveränderter Figma-Export, in dem nur Ebenennamen und
`_UUID`-ids stehen, ist noch keine ladbare GridHorizon-Karte. Die Attribute aus 0.3 gehören auf die
Objektgruppe. Beim Export in Figma **Include “id” attribute** aktivieren.

Ältere Karten ohne diese Struktur (etwa mit `circuits` und `stations`) lassen sich weiterhin laden. Abschnitt 8
zeigt, wie man sie umbaut.

### 0.3 Attribute: Pflicht, Werte und Referenzziel

| Attribut | Wo / Pflicht | Inhalt |
|---|---|---|
| `xmlns` | Wurzel `svg`, immer | `http://www.w3.org/2000/svg` |
| `data-schema` | Wurzel, immer | `gridplanner-svg/1` |
| `viewBox` | Wurzel, immer | `minX minY Breite Höhe`, z. B. `0 0 640 340` |
| `data-line-width` | Wurzel, empfohlen | Positive Basis-Linienbreite; Standard `3`; skaliert Hervorhebungen. |
| `data-revision` | Wurzel, optional | Eigene Kartenrevision. |
| `data-layer` | Kategoriegruppe, empfohlen | Wert aus dem Baum in 0.1. Keine Betriebsmittelkennung. |
| `data-part` | Unterebene eines Objekts | Art der Unterebene, siehe 0.2. |
| `id` | Jedes Betriebsmittel, immer | In der Datei eindeutig; im Baum `_UUID`, z. B. `_550e8400-e29b-41d4-a716-446655440380`. |
| `data-code` | Jedes Betriebsmittel, immer | Eindeutige fachliche Kennung, z. B. `SK-380-AB`; bei Abschnitten z. B. `SK-380-AB/1`. Doppelte Codes werden abgewiesen. |
| `data-type` | Jedes Betriebsmittel, immer | `UA`, `SS`, `TR`, `SK`, `SKZ`, `BEIN`, `VS`, `KUE`, `END`. Details in Abschnitt 5. |
| `data-name` | `SK` und `UA`, für lesbare Namen setzen | Menschlicher Leitungs-/Anlagenname, z. B. `Station A – Station B`. Fehlt er, erscheint nur der Code. Der Name im Vektor-Text ersetzt dieses Attribut nicht. |
| `data-voltage` | `SK` und `SS`, setzen | `380` oder `220`, ohne `kV`. Abschnitte und Beine erben vom Stromkreis. |
| `data-circuit` | `SKZ`, `BEIN`, `VS`, `KUE`, `END`, setzen | **`id` der SK-Gruppe**, nicht ihr Code. |
| `data-parent` | Bei räumlich getrennt gezeichneten Kindobjekten | **`id` des fachlichen Elternobjekts**. Ergänzt die Zugehörigkeit, wenn das Kind in einer anderen Kategorie liegt. Etwa `TR`/`SS` → `UA`, `SKZ` → `SK`/`BEIN`. Unbekannte Eltern, Kreise und Widersprüche zu einer echten Betriebsmittel-Verschachtelung werden abgewiesen. |
| `data-from`, `data-to` | `SKZ`, für Netzbeziehungen setzen | **`data-code` der SS bzw. von VS, KUE oder END**. Keine UA-/TR-ID und keine bloße Bildkoordinate. |
| `data-conductor` | `SKZ`, für Artfilter setzen | `overhead` oder `cable`. Strichelung allein setzt keinen Kabelstatus. |
| `data-conductor` auf Vektoren | Direkt gezeichnete Beine, für Artfilter setzen | `overhead` oder `cable` je Leitungsvektor; keine eigene Betriebsmittel-ID nötig. |
| `data-junction` | Eigenständige Dreibein-/Vierbein-Beine (`SK`), optional | Gleicher Verbindungsschlüssel auf den beteiligten Beinen für den Netzgraphen, keine SVG-ID. `data-from` nennt jeweils den äußeren SS-Code. |
| `data-symbol` | Reine Kreis-/Übergangsvektoren eines Beins, optional | `junction` oder `transition`, damit die vorhandenen Symbolfilter diese Zeichnung schalten. |
| `data-uuid` | Betriebsmittel, optional | Zusätzlicher exakter Excel-Zuordnungsschlüssel; die UUID ohne führenden Unterstrich. |
| `data-alias` | Betriebsmittel, optional | Frühere id vor dem Umbau, wenn sie vom Code abweicht. Alte Pläne finden das Betriebsmittel damit weiterhin. |
| `data-operator` | `UA` und `SK`, optional | Betreibername; mehrere Betreiber mit Semikolon. Wird an untergeordnete Teile vererbt. |
| `data-for` | Beschriftung oder Werksrahmen | Ziel-Betriebsmittel per `id`, `data-code` oder `data-uuid`. Rahmen und Text werden mit dem Ziel ausgeblendet und wählen es beim Klick aus. |

Ein Betriebsmittel im Baum, hier ein Stromkreis mit einem Abschnitt:

```xml
<g id="_550e8400-e29b-41d4-a716-446655440380"
   data-type="SK" data-code="SK-380-AB" data-name="Station A – Station B"
   data-uuid="550e8400-e29b-41d4-a716-446655440380" data-voltage="380">
  <g id="_6ba7b810-9dad-11d1-80b4-00c04fd430c8" data-type="SKZ" data-code="SK-380-AB/1"
     data-circuit="_550e8400-e29b-41d4-a716-446655440380"
     data-from="SS-A-380" data-to="SS-B-380" data-conductor="overhead">
    <path id="vector-380" data-name=".380kV" data-part="voltage"
          d="M90 90 L110 70 L410 70 L430 90" fill="none" stroke="#D62027" stroke-width="3"/>
  </g>
  <g id="label" data-name="label" data-part="label">
    <text x="240" y="62" font-size="12" data-for="_550e8400-e29b-41d4-a716-446655440380">A – B</text>
  </g>
</g>
```

Der Plan kann die Leitung über die `id`, den Code `SK-380-AB`, die `data-uuid` oder `data-alias`
referenzieren. `data-circuit` des Abschnitts ist immer die vollständige SVG-ID.

### 0.4 Fachliche Zugehörigkeit trotz getrennter Zeichenebenen

Eine 380/220-kV-Anlage wird **einmal** als `UA` angelegt. Ihre zweite Sammelschiene und ihr Trafo
können in anderen Containern liegen, ohne die Anlage zu duplizieren:

```xml
<!-- Im Container Werke_380 -->
<g id="UA-A" data-type="UA" data-code="UA-A" data-name="Station A">
  <g id="SS-A-380" data-type="SS" data-code="SS-A-380" data-voltage="380">
    <line x1="50" y1="90" x2="130" y2="90" stroke="#D62027" stroke-width="10"/>
  </g>
</g>

<!-- Im Container Werke_220 -->
<g id="SS-A-220" data-type="SS" data-code="SS-A-220" data-voltage="220" data-parent="UA-A">
  <line x1="50" y1="140" x2="130" y2="140" stroke="#008A45" stroke-width="10"/>
</g>

<!-- Im Container Grossgeraete -->
<g id="TR-A" data-type="TR" data-code="TR-A" data-parent="UA-A" data-name="T1">
  <circle cx="70" cy="110" r="8" fill="none" stroke="#D62027" stroke-width="3"/>
  <circle cx="70" cy="122" r="8" fill="none" stroke="#008A45" stroke-width="3"/>
</g>

<!-- Im Container Werke_frame: Darstellung derselben Anlage -->
<g id="Rahmen_A" data-for="UA-A">
  <rect x="30" y="50" width="120" height="115" fill="none" stroke="#C4B5A2" stroke-width="1"/>
  <text x="40" y="45" fill="#252523" font-size="14">Station A</text>
</g>
```

`data-parent` gilt für Datenzuordnung, Auswahlpfad, Filter, Netzbeziehungen, Hervorhebung und
Zoombereich. `data-for` ist dagegen nur die Verknüpfung eines Rahmens/einer Beschriftung mit einem
bereits vorhandenen Betriebsmittel. Ein Rahmen wird nicht als zweite Anlage importiert.

### 0.5 Unterschied zum Analyse-Dashboard

Die Figma-Kategorien entsprechen dem Aufbau in `grid-analysis-dashboard/docs/FIGMA-ZUORDNUNG.md`.
Dessen `figma_id → element_id`-CSV und PowerFactory-Katalog gehören zum Analyse-Dashboard.
GridHorizon liest diese CSV nicht. Für GridHorizon werden die oben beschriebenen `data-…`-Attribute
im SVG hinterlegt; die Excel-Kennungen werden direkt mit `id`, `data-code`, `data-uuid` oder `data-alias`
abgeglichen.

## 1. Aufbau der Datei

Die Reihenfolge ist die Zeichenreihenfolge: Was später kommt, liegt oben.

```mermaid
flowchart LR
    ROOT["svg<br/>data-schema = gridplanner-svg/1 (Pflicht)<br/>viewBox (Pflicht)<br/>data-line-width = 3<br/>data-revision (frei)"]
    ROOT --> T["title<br/>Name der Karte"]
    ROOT --> BG["rect id = background"]
    ROOT --> N["g id = Netzkarte-Netz1-SVG<br/>ein Netz"]
    ROOT --> M["g id = Netzkarte-Netz2-SVG<br/>weitere Netze"]
    N --> L["Leitungen 52, 110, 220, 380"]
    N --> W["Werke_52, 110, 220, 380"]
    N --> F["Werke frame, Grossgeraete"]
    N --> O["Grenzen, trafo, Legende, loose elements"]
```

`highlights` und `background` sind reservierte ids.

## 2. Welches Betriebsmittel steckt in welchem

Ohne `data-parent` bestimmt die Verschachtelung der Betriebsmittelgruppen die Zugehörigkeit.
Mit `data-parent` kann ein Objekt in einer getrennten Zeichenebene fachlich zugeordnet werden. Wird eine Gruppe freigeschaltet oder ausgeblendet,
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
```

**Ein Leitungsanschluss an eine Anlage endet an deren Sammelschiene (SS), nie an der UA oder am Trafo.**
Innere Abschnitte dürfen auch VS, KUE oder END als Endpunkt haben. Nur mit den SS-Codes weiß das
Programm, welche Anlagen der Stromkreis verbindet. Endpunktcodes deshalb mit dem Befehl in
Abschnitt 8 und in der Beispielkarte prüfen.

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
| Im Baum ist die id eine `_UUID`, die Kennung steht in `data-code` | Code `SK-380-0001/1`, id `_561fbf46-…` |
| Der Code eines Beins endet auf `_B` und Nummer | `SK-380-0002_B3` |
| Diese ids sind vergeben | `highlights`, `background`, `outage-visualisation-…` |

Im Excel-Plan darf `id`, `data-code`, `data-uuid` oder `data-alias` stehen. Die Excel-Vorlage nennt bei
`_UUID`-ids den Code.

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

Ein Stromkreis kann seine benannten Leitungsvektoren direkt enthalten. Bei einer Unterteilung in einzeln
planbare Abschnitte liegen sie in SKZ-Gruppen; Spannung und Betreiber werden dann vererbt. Zwei Stromkreise
gleicher Spannung zwischen denselben zwei Anlagen gelten als parallel.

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

### 5.6 Dreibein und Vierbein: jedes Bein ein eigenes Betriebsmittel

Die drei Beine liegen gleichrangig im selben LK. Jedes Bein hat genau eine Betriebsmittel-ID und wird
einzeln geplant, ausgewählt, gefiltert und hervorgehoben. Kreis und Leitungsvektoren liegen direkt darin,
ohne eigene IDs oder weitere Betriebsmittelgruppen. Ein Vierbein hat entsprechend vier solche Objekte.
Das aktuelle [Beispielnetz](../beispiele/beispielnetz.svg) zeigt diese Struktur unter `LK1`.

```text
LK1
├── _UUID-Bein1  data-type="SK", eigener Code
│   ├── .380kV  circle
│   └── .380kV  path
├── _UUID-Bein2  data-type="SK", eigener Code
│   ├── .380kV  circle
│   └── .380kV  path
└── _UUID-Bein3  data-type="SK", eigener Code
    ├── .380kV  circle
    ├── .380kV  path (Freileitung)
    └── .380kV  path (Kabel, falls vorhanden)
```

Jedes Bein ist fachlich eigenständig und verwendet deshalb `data-type="SK"`; es braucht keinen gemeinsamen
SK-Elternknoten und keine zusätzlichen SKZ-, BEIN- oder VS-IDs. Spannung, Name und Betreiber stehen auf
jedem Bein. Die Vektornamen entsprechen der jeweiligen Spannung, etwa `.220kV` oder `.110kV`.
110/52 kV bleiben gemäß Abschnitt 0.2 reine Zeichnung, ohne Planungsattribute.

```xml
<g id="_eb65879e-31eb-5408-a0eb-fea80b77fe92" data-type="SK" data-code="SK-380-0002_B1"
   data-name="Bein 1 nach Station A" data-voltage="380" data-operator="Netz AG"
   data-from="SS-0001-380" data-junction="DREIBEIN-0002">
  <circle data-name=".380kV" data-symbol="junction" cx="440" cy="260" r="8" fill="#D62027"/>
  <path data-name=".380kV" data-conductor="overhead"
        d="M260 140 L284 164 L284 248 L296 260 L440 260" fill="none" stroke="#D62027" stroke-width="3"/>
</g>
```

`data-from` nennt die Sammelschiene am äußeren Ende. Der gleiche freie Schlüssel in `data-junction`
verbindet die Beine im Netzgraphen; er ist keine weitere SVG- oder Betriebsmittel-ID. Die Kreise dürfen
an derselben Stelle liegen. `data-symbol="junction"` bzw. `"transition"` bindet reine Kreis- oder
Kabelübergangszeichnung an die vorhandenen Anzeigefilter. Bei gemischten Beinen steht `data-conductor`
auf jedem Leitungsvektor, damit Freileitung und Kabel getrennt ausgeblendet werden können.

Die ältere Verschachtelung SK → BEIN → SKZ mit eigenständigen VS/KUE bleibt ladbar. Sie wird beim
Konvertieren nicht ungefragt zusammengelegt: Pläne können diese alten IDs einzeln referenzieren.
Beim Wechsel zur eigenständigen Darstellung werden ganze Dreibein-Maßnahmen auf die gewünschten
Beine verteilt; eine frühere gemeinsame Stromkreis-ID wird nicht willkürlich einem einzelnen Bein zugeordnet.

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

### 5.10 Kreuzungen

Für Kreuzungen wird nichts gezeichnet: Die beiden Leitungen laufen durcheinander oder untereinander durch.
Die Kategorien legen fest, was oben liegt: `Leitungen 380` über 220, 110 und 52 kV. GridHorizon ordnet die
Ebenen beim Laden so, auch wenn die Datei sie anders nennt. Eine Berührung zweier Linien ist keine Verbindung;
Verbindungen entstehen nur aus den Attributen (Abschnitt 3).

Ältere Kreuzungsbögen (`class="crossing"`) werden beim Laden entfernt. Die Prüfung meldet vorhandene
Bögen nur als Hinweis; sie verhindern den Import nicht. Ohne solche Elemente gibt es dazu keine Meldung
und es wird keine Crossing-Ebene verlangt. `--figma` entfernt alte Bögen auch aus der Ausgabedatei.

### 5.11 Beschriftung (kein Betriebsmittel)

```mermaid
flowchart LR
    T["text data-for = data-code"] -- "verschwindet mit und wählt beim Klick aus" --> E["Betriebsmittel"]
```

```xml
<text x="80" y="124" data-for="UA-0001">Station A</text>
```

Für den angezeigten Namen zählt `data-name`, nicht der Text in der Karte. Beim Hover über einen
Abschnitt oder ein Bein erscheint der zugehörige Leitungsname direkt am
Mauszeiger; darunter stehen Kennung und Spannung.

## 6. Zeichenregeln

| Regel | Warum |
|---|---|
| **Kein `style="…"` und kein `<style>`.** Farben und Breiten als Attribute: `stroke="…"`, `fill="…"` | Beides wird beim Laden entfernt, die Karte verliert sonst ihr Aussehen |
| `stroke`, `stroke-width` und bei Flächen `fill` an **jede Form selbst**, nicht nur an die Gruppe | Die Hervorhebung liest sie dort |
| Jedes Betriebsmittel braucht mindestens eine Form (`path`, `line`, `circle`, `rect`, `polygon`, `polyline`) | Nur Text gilt als „ohne Symbol“ und kann nicht hervorgehoben werden |
| In `path` nur `M`, `L`, `C`, `Z` mit absoluten Koordinaten. Keine `H`, `V`, `A`, keine Kleinbuchstaben | Sonst springt „zur Auswahl zoomen“ an die falsche Stelle |
| Kein `transform` auf Betriebsmitteln, keine `ellipse` | Gleicher Grund. Verschiebungen (`translate`) rechnet `--figma` in die Koordinaten ein |
| Keine Schatten | Siehe 0.2 |
| Betriebsmittel des Planungsmodells: `data-voltage="380"` oder `"220"` | 110/52 kV nur als Zeichenkontext ohne Betriebsmittelattribute mitführen; dafür gibt es keine eigenen Planungsfilter |

Erlaubte Elemente: `svg`, `g`, `path`, `line`, `circle`, `ellipse`, `rect`, `polygon`, `polyline`, `text`,
`tspan`, `title`, `desc`, `defs`, `filter`, `feGaussianBlur`. **Alles andere wird samt Inhalt entfernt**, zum
Beispiel `use`, `symbol`, `image`, `a`, `switch`, `marker`, `clipPath`, `mask`, Verläufe und Skripte.

Zeichnest du in Inkscape, Illustrator oder Visio: Diese Programme schreiben gern `style="…"`, `<use>` und
`transform`. In Inkscape beim Speichern als „Optimiertes SVG“ die Option zum Umwandeln von CSS in
XML-Attribute einschalten und Transformationen auflösen. Die ids und `data-…`-Attribute setzt du im
XML-Editor.

`betriebsmittel-bibliothek.svg` im Projekt zeigt jedes Symbol als Objekt in der Struktur aus Abschnitt 0 und
lässt sich selbst als Karte laden. Beim Laden nennt sie Hinweise zu Abschnitten ohne `data-from`/`data-to`:
Das sind die offenen Enden im Katalog.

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

Wird die Datei abgewiesen, nennt GridHorizon alle gefundenen Fehler auf einmal, jeweils mit Zeile, Fundstelle,
Erwartung und Abhilfe. Lücken, die das Laden nicht verhindern (etwa ein Abschnitt, dessen Ende auf ein
fehlendes Betriebsmittel zeigt, eine unvollständige Gruppe oder ein entferntes Element), stehen als Hinweise im
Prüfprotokoll.

## 8. Eigene Karte prüfen

In der Anwendung: Datei auswählen und **Struktur als Graph ansehen**, oder bei geladener Karte **Netzgraph**.
Die Ansicht **Datenbank** zeigt jede Gruppe mit ihren Verweisen und unter **Struktur der Daten**, welche Typen wie
verbunden sind und wo Verweise ins Leere führen. Außerdem listet sie Knoten ohne Verbindung und Auffälliges und
zeigt zu jeder Gruppe ihre Attribute.

Ohne Oberfläche, im Projektordner:

```sh
.venv/bin/python -m outage_visualisation --figma alt.svg neu.svg   # Zeichnung in die Struktur umbauen
.venv/bin/python -m outage_visualisation --figma-check neu.svg     # XML, Ebenenstruktur und ids prüfen
```

`--figma` sortiert eine Karte in den Baum aus Abschnitt 0: Es legt Kategorien und Unterebenen an, vergibt
fehlende `_UUID`-ids, zieht Verweise mit, rechnet Verschiebungen in die Koordinaten ein und entfernt Schatten
und Kreuzungsbögen.
Geometrie, Farben, Beschriftungen und Zeichenreihenfolge bleiben. Die Kategorie ergibt sich aus `data-type` und
der Spannung; reine Zeichnung wird den gleichnamigen Ebenen zugeordnet, alles andere kommt nach
`loose elements`. Meldungen nennen, was entfernt wurde oder nicht mehr planbar ist. Die Eingabedatei wird nie
überschrieben.

`--figma-check` meldet jede Abweichung mit Zeile und endet bei Fehlern mit Fehlercode 1.
Dekorative Schatten und veraltete Kreuzungsbögen sind nur Hinweise und verursachen keinen Fehlercode. Beim Laden in der Anwendung
erscheinen dieselben Abweichungen als Hinweise, wenn die Datei eine `Netzkarte-…-SVG`-Gruppe hat.

Betriebsmittel auflisten:

```sh
.venv/bin/python -c '
import sys; from pathlib import Path; from outage_visualisation.svg_map import load_map
for e in load_map(Path(sys.argv[1]).read_bytes())[1].elements.values():
    print(e.type, e.code, e.voltage, e.stations, "" if e.drawn else "OHNE SYMBOL")
' meine-karte.svg
```

Kontrolliere:

- Jedes planbare Betriebsmittel steht in der Liste. Fehlt eines, fehlt `id`, `data-type` oder `data-code`
  (110 und 52 kV fehlen mit Absicht).
- Jeder `SK` nennt in den eckigen Klammern alle Anlagen, die er verbindet. Fehlt eine, stimmt `data-from`
  oder `data-to` eines Abschnitts nicht.
- Nirgends steht `None` als Spannung oder `OHNE SYMBOL`.

Ansehen: `./start.sh --map meine-karte.svg`
