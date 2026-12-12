# Building an SVG map for GridHorizon (`gridplanner-svg/1`)

A finished sample with every kind of equipment once: [map-template.svg](map-template.svg). The snippets in
sections 1 to 5 are written with descriptive ids for readability. In the template the same groups carry ids in the
`_UUID` format; the code is in `data-code`, a differing earlier id in `data-alias`.
The diagrams are shown by the Markdown preview of VS Code and GitHub.

## 0. The Figma layer structure

A complete, loadable example: **[figma-network-map.svg](figma-network-map.svg)**. The file can be loaded directly as a
map in GridHorizon and inspected in an XML editor. [map-template.svg](map-template.svg),
`examples/example-network.svg` and the symbol collection `equipment-library.svg` are built the same way.

### 0.1 The tree

A file contains any number of independent networks. Each is a group `Network-Map-…-SVG` directly under `svg`. Figma
shows the front layer at the top; SVG, however, paints later elements over earlier ones. So the tree in the XML goes
**from back to front**:

```text
svg  data-schema="gridplanner-svg/1"  viewBox="…"
├── title, desc, defs
├── rect id="background"
├── g id="Network-Map-1-SVG"
│   ├── Lines_52                data-layer="lines-52"
│   ├── Lines_110               data-layer="lines-110"
│   ├── Lines_220               data-layer="lines-220"
│   │   └── LK1 (container, optional, named freely, any depth)
│   │       └── _UUID
│   │           ├── .220kV          vector directly in the object, without an extra group
│   │           ├── label           optional
│   │           └── tower node      optional: Rectangle, Text
│   ├── Lines_380               data-layer="lines-380"
│   ├── Stations_52, Stations_110     data-layer="stations-52", "stations-110"
│   ├── Stations_220, Stations_380    data-layer="stations-220", "stations-380"
│   │   └── Container … └── _UUID
│   │           ├── substation-large or substation-small
│   │           └── divider         optional
│   ├── Station frames          data-layer="station-frames"
│   │   └── Container … └── _UUID
│   │           ├── text
│   │           └── box └── border
│   ├── Large equipment         data-layer="large-equipment"
│   │   └── Container … └── _UUID
│   │           ├── main vectors
│   │           └── Text
│   └── Boundaries, Transformers, Legend, loose elements     free, without object ids
└── g id="Network-Map-2-SVG"    built the same way
```

All twelve categories are in every network, even when empty. Free layers that lie below the equipment in the drawing
(such as a legend area in the background) come before `Lines_52`, so that the drawing order is kept.

**Lines.** A line container (`LK1`, `LK2`, …) holds the equipment groups of one line side by side. Each group has its
own `_UUID` and holds its vectors directly; no further equipment is nested inside it:

```text
Lines_380
└── LK1
    ├── _equipment-ID
    │   └── .380kV  path
    └── _equipment-ID
        └── .380kV  path
```

`--figma` keeps the containers a drawing already has; it does not invent `LK` containers.

### 0.2 Rules

| Rule | How it looks in the SVG |
|---|---|
| Containers | number, name and depth are free. The name is in `data-name`, the `id` is derived from it. |
| Repeated names | the `id` is numbered (`LK1`, `LK1_2`, `_380kV`, `_380kV_2`), `data-name` stays the same. Spaces become `_`, an id that starts with a digit gets a `_` in front. |
| Objects | every equipment object is a group with `id="_UUID"`, unique in the whole file. Everything that belongs to the object lies inside. Object groups are recognised at any depth. |
| Stable ids | an existing `_UUID` stays. Otherwise `data-uuid` is taken over, otherwise the id is derived from the code: the same code always gives the same id. For pure drawing without a code, the previous id, the name or the shape counts. |
| Sublayers | line vectors lie directly in the object and are called `.380kV`, `.220kV`, `.110kV` or `.52kV` (`data-name`, optionally `data-part="voltage"`). No extra group is needed. Other sublayers are groups with `data-part` (`label`, `tower-node`, `substation`, `divider`, `vectors`, `text`, `box`, `border`, `rectangle`). Older voltage groups stay compatible. |
| Transformers | are in `Large equipment`; `data-parent` names the id of the station. |
| 110 and 52 kV | pure drawing: an object with `_UUID`, but without `data-type` and `data-code`. They cannot be planned. 52 kV lines have neither `label` nor `tower-node`. |
| Boundaries, Legend, Transformers, loose elements | without object ids. |
| Crossings | lines cross or pass under each other, without an arc and without a gap. The higher voltage lies on top, `Lines_380` always above all other line layers. This applies within a network; several networks lie on top of each other in file order. |
| Shadows | draw no shadows, shadow layers or blur filters in new maps. Existing decorative shadows are removed on loading and do not prevent the import. Equipment with "shadow" or "Schatten" in its name is kept. The program draws highlights only at run time. |
| `label` and `tower-node` | are hidden together with the object, but not highlighted with it. |
| Depth | containers up to 1000 levels; beyond that the file is refused with the reason. |

The equipment attributes remain required: an unchanged Figma export that holds only layer names and `_UUID` ids is not
yet a loadable GridHorizon map. The attributes from 0.3 belong on the object group. Turn on **Include “id” attribute**
when exporting from Figma.

Older maps without this structure (for instance with `circuits` and `stations`) can still be loaded. Section 8 shows
how to rebuild them. Maps with the earlier German layer names (`Netzkarte-…-SVG`, `Leitungen 380`, `Werke_380`,
`Werke frame`, `Grossgeraete`, `Grenzen`, `Legende`, `mastknoten`) are understood as well.

### 0.3 Attributes: required, values and reference target

| Attribute | Where / required | Content |
|---|---|---|
| `xmlns` | root `svg`, always | `http://www.w3.org/2000/svg` |
| `data-schema` | root, always | `gridplanner-svg/1` |
| `viewBox` | root, always | `minX minY width height`, e.g. `0 0 640 340` |
| `data-line-width` | root, recommended | positive base line width; default `3`; scales highlights. |
| `data-revision` | root, optional | your own map revision. |
| `data-layer` | category group, recommended | value from the tree in 0.1. Not an equipment code. |
| `data-part` | sublayer of an object | kind of sublayer, see 0.2. |
| `id` | every piece of equipment, always | unique in the file; in the tree `_UUID`, e.g. `_550e8400-e29b-41d4-a716-446655440380`. |
| `data-code` | every piece of equipment, always | unique technical code, e.g. `SK-380-AB`; for sections e.g. `SK-380-AB/1`. Duplicate codes are refused. |
| `data-type` | every piece of equipment, always | `UA`, `SS`, `TR`, `SK`, `SKZ`, `BEIN`, `VS`, `KUE`, `END`. Details in section 5. |
| `data-name` | set for `SK` and `UA` for readable names | human-readable line or station name, e.g. `Station A – Station B`. Without it only the code appears. The name in a vector text does not replace this attribute. |
| `data-voltage` | set for `SK` and `SS` | `380` or `220`, without `kV`. Sections and legs inherit from the circuit. |
| `data-circuit` | set for `SKZ`, `BEIN`, `VS`, `KUE`, `END` | the **`id` of the SK group**, not its code. |
| `data-parent` | for child objects drawn apart | **`id` of the technical parent object**. Adds the membership when the child is in another category, e.g. `TR`/`SS` → `UA`, `SKZ` → `SK`/`BEIN`. Unknown parents, cycles and contradictions to a real equipment nesting are refused. |
| `data-from`, `data-to` | set for `SKZ` for network relations | **`data-code` of the SS or of a VS, KUE or END**. Not a UA or TR id and not a mere picture coordinate. |
| `data-conductor` | set for `SKZ` for the kind filters | `overhead` or `cable`. Dashes alone do not make a cable. |
| `data-conductor` on vectors | directly drawn legs, set for the kind filters | `overhead` or `cable` per line vector; no equipment id of its own needed. |
| `data-junction` | independent legs (`SK`) of a three- or four-leg line, optional | the same connection key on the legs involved, for the network graph; not an SVG id. `data-from` names the outer SS code of each. |
| `data-symbol` | pure circle or transition vectors of a leg, optional | `junction` or `transition`, so that the existing symbol filters switch this drawing. |
| `data-uuid` | equipment, optional | additional exact Excel matching key; the UUID without the leading underscore. |
| `data-alias` | equipment, optional | earlier id before the rebuild, if it differs from the code. Old plans still find the equipment with it. |
| `data-operator` | `UA` and `SK`, optional | operator name; several operators separated by semicolons. Inherited by the parts inside. |
| `data-for` | label or station frame | target equipment by `id`, `data-code` or `data-uuid`. Frame and text are hidden with the target and select it on click. |

A piece of equipment in the tree, here a circuit with one section:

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

The plan can refer to the line by the `id`, the code `SK-380-AB`, the `data-uuid` or `data-alias`. The `data-circuit`
of a section is always the full SVG id.

### 0.4 Technical membership despite separate drawing layers

A 380/220 kV station is created **once** as `UA`. Its second busbar and its transformer may lie in other containers
without duplicating the station:

```xml
<!-- in the container Stations_380 -->
<g id="UA-A" data-type="UA" data-code="UA-A" data-name="Station A">
  <g id="SS-A-380" data-type="SS" data-code="SS-A-380" data-voltage="380">
    <line x1="50" y1="90" x2="130" y2="90" stroke="#D62027" stroke-width="10"/>
  </g>
</g>

<!-- in the container Stations_220 -->
<g id="SS-A-220" data-type="SS" data-code="SS-A-220" data-voltage="220" data-parent="UA-A">
  <line x1="50" y1="140" x2="130" y2="140" stroke="#008A45" stroke-width="10"/>
</g>

<!-- in the container Large equipment -->
<g id="TR-A" data-type="TR" data-code="TR-A" data-parent="UA-A" data-name="T1">
  <circle cx="70" cy="110" r="8" fill="none" stroke="#D62027" stroke-width="3"/>
  <circle cx="70" cy="122" r="8" fill="none" stroke="#008A45" stroke-width="3"/>
</g>

<!-- in the container Station frames: a drawing of the same station -->
<g id="Frame_A" data-for="UA-A">
  <rect x="30" y="50" width="120" height="115" fill="none" stroke="#C4B5A2" stroke-width="1"/>
  <text x="40" y="45" fill="#252523" font-size="14">Station A</text>
</g>
```

`data-parent` counts for data membership, selection path, filters, network relations, highlighting and zoom area.
`data-for`, on the other hand, only links a frame or label to equipment that already exists. A frame is not imported
as a second station.

### 0.5 Difference to the analysis dashboard

The Figma categories correspond to the structure in `grid-analysis-dashboard/docs/FIGMA-ZUORDNUNG.md`. Its
`figma_id → element_id` CSV and PowerFactory catalogue belong to the analysis dashboard. GridHorizon does not read this
CSV. For GridHorizon the `data-…` attributes described above are stored in the SVG; the Excel codes are matched directly
against `id`, `data-code`, `data-uuid` or `data-alias`.

## 1. Structure of the file

The order is the drawing order: what comes later lies on top.

```mermaid
flowchart LR
    ROOT["svg<br/>data-schema = gridplanner-svg/1 (required)<br/>viewBox (required)<br/>data-line-width = 3<br/>data-revision (free)"]
    ROOT --> T["title<br/>name of the map"]
    ROOT --> BG["rect id = background"]
    ROOT --> N["g id = Network-Map-1-SVG<br/>one network"]
    ROOT --> M["g id = Network-Map-2-SVG<br/>further networks"]
    N --> L["Lines_52, 110, 220, 380"]
    N --> W["Stations_52, 110, 220, 380"]
    N --> F["Station frames, Large equipment"]
    N --> O["Boundaries, Transformers, Legend, loose elements"]
```

`highlights` and `background` are reserved ids.

## 2. Which equipment is inside which

Without `data-parent` the nesting of the equipment groups decides the membership. With `data-parent` an object in a
separate drawing layer can be assigned. When a group is switched off or hidden, this applies to everything inside.

```mermaid
flowchart TD
    UA["UA<br/>substation"] --> SS["SS<br/>busbar"]
    UA --> TR["TR<br/>transformer"]
    SK["SK<br/>circuit"] --> SKZ1["SKZ<br/>section"]
    SK --> BEIN["BEIN<br/>leg of a three- or four-leg line"]
    BEIN --> SKZ2["SKZ<br/>section"]
    BEIN --> KUE["KUE<br/>cable transition"]
    SK --> VS["VS<br/>virtual station"]
    SK --> KUE2["KUE<br/>cable transition"]
    SK --> END1["END<br/>open end"]
```

## 3. How the equipment is connected

Connections do **not** arise from the geometry, only from attributes. Two lines touching says nothing to the program.

```mermaid
flowchart LR
    SKZ["SKZ section"] -- "data-from = data-code" --> A["SS or VS, KUE, END"]
    SKZ -- "data-to = data-code" --> B["SS or VS, KUE, END"]
    SKZ -- "data-circuit = id" --> SK["SK circuit"]
    N["BEIN, VS, KUE, END"] -- "data-circuit = id" --> SK
    TXT["text"] -- "data-for = data-code" --> ANY["any equipment"]
```

**A line connection to a station ends at its busbar (SS), never at the UA or the transformer.** Inner sections may also
end at a VS, KUE or END. Only with the SS codes does the program know which stations the circuit connects. So check the
end point codes with the command in section 8 and in the example map.

The sample map as a network:

```mermaid
flowchart LR
    A380["SS-0001-380<br/>Station A"] -- "SK-380-0001/1" --> B["SS-0002-380<br/>Station B"]
    A380 -- "0002/1, leg 1" --> VS(("VS-0001"))
    VS -- "0002/2, leg 2" --> B
    VS -- "0002/3, leg 3" --> K{"KUE-0001"}
    K -. "0002/4, leg 3, cable" .-> C["SS-0003-380<br/>Station C"]
    B -- "SK-380-0003/1" --> C
    A380 === TR["TR-0001"] === A220["SS-0001-220<br/>Station A"]
    D["SS-0004-220<br/>Station D"] -. "SK-220-0001/1, cable" .-> A220
    D -- "SK-220-0002/1" --> E["END-0001"]
```

## 4. Codes

| Rule | Example |
|---|---|
| Every `id` occurs only once in the whole file | |
| `data-code` occurs only once | |
| In the tree the id is a `_UUID`, the code is in `data-code` | code `SK-380-0001/1`, id `_561fbf46-…` |
| The code of a leg ends with `_B` and a number | `SK-380-0002_B3` |
| These ids are taken | `highlights`, `background`, `outage-visualisation-…` |

The Excel plan may contain `id`, `data-code`, `data-uuid` or `data-alias`. For `_UUID` ids the Excel template names the
code.

## 5. Every kind of equipment

A group is equipment only if it has **`id`, `data-type` and `data-code`**.

Recommended sizes (as in the sample and the example network): 380 kV `#D62027`, 220 kV `#008A45`, line 3, busbar 12,
cable `stroke-dasharray="8 5"`, outgoing connections at 45° 24 units long.

### 5.1 UA, substation

```mermaid
flowchart TD
    UA["g data-type = UA<br/>id, data-code (required)<br/>data-name, data-operator, data-uuid"]
    UA --> S1["g data-type = SS, 380"]
    UA --> S2["g data-type = SS, 220"]
    UA --> T["g data-type = TR"]
```

| Station | Content | The program classifies it as |
|---|---|---|
| 380/220 kV | SS 380, SS 220, one or more TR | 380/220 |
| 380 kV | SS 380 | 380 |
| 220 kV | SS 220 | 220 |

The voltage of a station follows from its busbars.

```xml
<g id="UA-0001" data-type="UA" data-code="UA-0001" data-name="Station A" data-operator="Grid AG">
  <!-- transformers and busbars as groups of their own -->
</g>
```

Several operators: `data-operator="Grid AG;Other AG"`.

### 5.2 SS, busbar

```mermaid
flowchart TD
    UA["g UA"] --> SS["g data-type = SS<br/>id, data-code<br/>data-voltage = 380 or 220 (required)"]
    SS --> L["line, horizontal<br/>stroke = colour of the level<br/>stroke-width = 12"]
```

```xml
<g id="SS-0001-380" data-type="SS" data-code="SS-0001-380" data-voltage="380">
  <line x1="80" y1="140" x2="280" y2="140" stroke="#D62027" stroke-width="12"/>
</g>
```

### 5.3 TR, transformer

```mermaid
flowchart TD
    UA["g UA"] --> TR["g data-type = TR<br/>id, data-code<br/>data-name = T1"]
    TR --> L1["line from SS 380 to the upper circle"]
    TR --> K1["circle r = 11, red, fill = none"]
    TR --> K2["circle r = 11, green, fill = none<br/>centres 16 apart"]
    TR --> L2["line from SS 220 to the lower circle"]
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

### 5.4 SK, circuit

```mermaid
flowchart TD
    SK["g data-type = SK<br/>id, data-code<br/>data-voltage = 380 or 220 (required)<br/>data-name, data-operator, data-uuid"]
    SK --> Z["one or more g SKZ"]
    SK --> B["or g BEIN with the SKZ inside"]
    SK --> N["plus VS, KUE, END"]
```

A circuit can hold its named line vectors directly. When it is divided into sections that are planned one by one, the
vectors lie in SKZ groups; voltage and operator are then inherited. Two circuits of the same voltage between the same
two stations count as parallel.

```xml
<g id="SK-380-0001" data-type="SK" data-code="SK-380-0001" data-name="A – B" data-voltage="380" data-operator="Grid AG">
  <!-- sections -->
</g>
```

### 5.5 SKZ, section (overhead line or cable)

```mermaid
flowchart TD
    P["g SK or g BEIN"] --> Z["g data-type = SKZ<br/>id, data-code<br/>data-circuit = id of the SK<br/>data-from, data-to<br/>data-conductor = overhead or cable"]
    Z --> F["overhead line: path<br/>stroke, stroke-width = 3"]
    Z --> K["cable: path<br/>additionally stroke-dasharray = 8 5"]
```

```xml
<g id="SK-380-0001_1" data-type="SKZ" data-code="SK-380-0001/1" data-circuit="SK-380-0001"
   data-conductor="overhead" data-from="SS-0001-380" data-to="SS-0002-380">
  <path d="M200 140 L224 116 L224 92 L236 80 L664 80 L676 92 L676 116 L700 140" stroke="#D62027" stroke-width="3"/>
</g>
```

`data-conductor` controls showing and hiding of overhead lines and cables. The dashes alone do not.

### 5.6 Three-leg and four-leg lines: every leg is equipment of its own

The three legs lie side by side in the same line container (`LK`). Each leg has exactly one equipment id and is planned,
selected, filtered and highlighted on its own. Circle and line vectors lie directly inside it, without ids of their own
and without further equipment groups. A four-leg line accordingly has four such objects. The current
[example network](../examples/example-network.svg) shows this structure under `LK1`.

```text
LK1
├── _UUID-leg1  data-type="SK", own code
│   ├── .380kV  circle
│   └── .380kV  path
├── _UUID-leg2  data-type="SK", own code
│   ├── .380kV  circle
│   └── .380kV  path
└── _UUID-leg3  data-type="SK", own code
    ├── .380kV  circle
    ├── .380kV  path (overhead line)
    └── .380kV  path (cable, if present)
```

Each leg is technically independent and therefore uses `data-type="SK"`; it needs no common SK parent and no additional
SKZ, BEIN or VS ids. Voltage, name and operator are on every leg. The vector names follow the voltage, such as `.220kV`
or `.110kV`. 110/52 kV remain pure drawing without planning attributes, as in section 0.2.

```xml
<g id="_eb65879e-31eb-5408-a0eb-fea80b77fe92" data-type="SK" data-code="SK-380-0002_B1"
   data-name="Leg 1 to Station A" data-voltage="380" data-operator="Grid AG"
   data-from="SS-0001-380" data-junction="THREELEG-0002">
  <circle data-name=".380kV" data-symbol="junction" cx="440" cy="260" r="8" fill="#D62027"/>
  <path data-name=".380kV" data-conductor="overhead"
        d="M260 140 L284 164 L284 248 L296 260 L440 260" fill="none" stroke="#D62027" stroke-width="3"/>
</g>
```

`data-from` names the busbar at the outer end. The same free key in `data-junction` connects the legs in the network
graph; it is not a further SVG or equipment id. The circles may lie in the same place. `data-symbol="junction"` or
`"transition"` ties a pure circle or cable transition drawing to the existing display filters. For mixed legs,
`data-conductor` is on every line vector, so that overhead line and cable can be hidden separately.

The older nesting SK → BEIN → SKZ with independent VS/KUE can still be loaded. It is not merged unasked during
conversion: plans may refer to these old ids one by one. When moving to the independent form, whole three-leg measures
are spread over the wanted legs; an earlier common circuit id is not arbitrarily assigned to a single leg.

### 5.7 VS, virtual station (branch point)

```mermaid
flowchart TD
    SK["g SK, not in a leg"] --> VS["g data-type = VS<br/>id, data-code<br/>data-circuit"]
    VS --> C["circle r = 8<br/>fill = colour of the level"]
```

```xml
<g id="VS-0001" data-type="VS" data-code="VS-0001" data-circuit="SK-380-0002">
  <circle cx="440" cy="260" r="8" fill="#D62027"/>
</g>
```

### 5.8 KUE, cable transition

```mermaid
flowchart LR
    Z1["SKZ overhead<br/>data-to = KUE-0001"] --> K["g data-type = KUE<br/>path diamond + line"] --> Z2["SKZ cable<br/>data-from = KUE-0001"]
```

If the transition is on a leg, it goes into the leg group, otherwise directly into the circuit.

```xml
<g id="KUE-0001" data-type="KUE" data-code="KUE-0001" data-circuit="SK-380-0002">
  <path d="M520 333 L527 340 L520 347 L513 340 Z" fill="#FFFFFF" stroke="#D62027" stroke-width="3"/>
  <line x1="520" y1="335" x2="520" y2="345" stroke="#D62027" stroke-width="2"/>
</g>
```

### 5.9 END, open end

```mermaid
flowchart LR
    S["SS"] --> Z["SKZ<br/>data-to = END-0001"] --> E["g data-type = END<br/>line across the line"]
```

```xml
<g id="END-0001" data-type="END" data-code="END-0001" data-circuit="SK-220-0002">
  <line x1="400" y1="510" x2="400" y2="530" stroke="#008A45" stroke-width="3"/>
</g>
```

### 5.10 Crossings

Nothing is drawn for crossings: the two lines run through or under each other. The categories decide what lies on top:
`Lines_380` above 220, 110 and 52 kV. GridHorizon orders the layers like this on loading, even if the file names them
differently. Two lines touching is not a connection; connections arise from the attributes only (section 3).

Older crossing arcs (`class="crossing"`) are removed on loading. The check reports existing arcs as a notice only; they
do not prevent the import. Without such elements there is no message about them, and no crossing layer is required.
`--figma` also removes old arcs from the output file.

### 5.11 Label (not equipment)

```mermaid
flowchart LR
    T["text data-for = data-code"] -- "is hidden together with it and selects it on click" --> E["equipment"]
```

```xml
<text x="80" y="124" data-for="UA-0001">Station A</text>
```

The displayed name is `data-name`, not the text in the map. Pointing at a section or a leg shows the line name right at
the mouse pointer, with code and voltage below it.

## 6. Drawing rules

| Rule | Why |
|---|---|
| **No `style="…"` and no `<style>`.** Colours and widths as attributes: `stroke="…"`, `fill="…"` | both are removed on loading, and the map would lose its look |
| `stroke`, `stroke-width` and for areas `fill` on **every shape itself**, not only on the group | the highlighting reads them there |
| Every piece of equipment needs at least one shape (`path`, `line`, `circle`, `rect`, `polygon`, `polyline`) | text alone counts as "no symbol" and cannot be highlighted |
| In `path` only `M`, `L`, `C`, `Z` with absolute coordinates. No `H`, `V`, `A`, no lower-case letters | otherwise "zoom to selection" jumps to the wrong place |
| No `transform` on equipment, no `ellipse` | same reason. `--figma` calculates shifts (`translate`) into the coordinates |
| No shadows | see 0.2 |
| Equipment of the planning model: `data-voltage="380"` or `"220"` | carry 110/52 kV only as drawing context without equipment attributes; there are no planning filters of their own for them |

Permitted elements: `svg`, `g`, `path`, `line`, `circle`, `ellipse`, `rect`, `polygon`, `polyline`, `text`, `tspan`,
`title`, `desc`, `defs`, `filter`, `feGaussianBlur`. **Everything else is removed together with its content**, for
example `use`, `symbol`, `image`, `a`, `switch`, `marker`, `clipPath`, `mask`, gradients and scripts.

If you draw in Inkscape, Illustrator or Visio: these programs like to write `style="…"`, `<use>` and `transform`. In
Inkscape, when saving as "Optimized SVG", turn on the option that converts CSS to XML attributes and resolve the
transformations. Set the ids and `data-…` attributes in the XML editor.

`equipment-library.svg` in the project shows every symbol as an object in the structure from section 0 and can itself be
loaded as a map. On loading it reports notices about sections without `data-from`/`data-to`: these are the open ends in
the catalogue.

## 7. What happens on loading

```mermaid
flowchart TD
    F["load file"] --> A{"readable SVG?"}
    A -- no --> E["error message"]
    A -- yes --> B{"data-schema and viewBox?"}
    B -- no --> E
    B -- yes --> C["remove elements and attributes that are not permitted"]
    C --> D{"every id only once,<br/>at least one piece of equipment?"}
    D -- no --> E
    D -- yes --> G["derive stations, voltage and operator<br/>from nesting and data-from, data-to"]
    G --> OK["map is shown"]
```

If the file is refused, GridHorizon names all errors found at once, each with line, place, expectation and remedy. Gaps
that do not prevent loading (such as a section whose end points to missing equipment, an incomplete group or a removed
element) appear as notices in the validation log.

## 8. Checking your own map

In the application: select the file and **View structure as a graph**, or with a loaded map **Network graph**. The
**Database** view shows every group with its references and, under **Data structure**, which types are connected how and
where references lead nowhere. It also lists nodes without a connection and anything with issues, and shows the
attributes of every group.

Without the interface, in the project folder:

```sh
.venv/bin/python -m outage_visualisation --figma old.svg new.svg   # rebuild a drawing into the structure
.venv/bin/python -m outage_visualisation --figma-check new.svg     # check XML, layer structure and ids
```

`--figma` sorts a map into the tree of section 0: it creates categories and sublayers, assigns missing `_UUID` ids, keeps
references consistent, calculates shifts into the coordinates and removes shadows and crossing arcs. Geometry, colours,
labels and drawing order are kept. The category follows from `data-type` and the voltage; pure drawing is assigned to the
layers of the same name, everything else goes to `loose elements`. Messages say what was removed or can no longer be
planned. The input file is never overwritten.

`--figma-check` reports every deviation with its line and ends with exit code 1 on errors. Decorative shadows and
outdated crossing arcs are notices only and cause no error code. When loading in the application, the same deviations
appear as notices if the file has a `Network-Map-…-SVG` group.

Listing the equipment:

```sh
.venv/bin/python -c '
import sys; from pathlib import Path; from outage_visualisation.svg_map import load_map
for e in load_map(Path(sys.argv[1]).read_bytes())[1].elements.values():
    print(e.type, e.code, e.voltage, e.stations, "" if e.drawn else "NO SYMBOL")
' my-map.svg
```

Check:

- Every piece of equipment to be planned is in the list. If one is missing, `id`, `data-type` or `data-code` is missing
  (110 and 52 kV are missing on purpose).
- Every `SK` names in the square brackets all stations it connects. If one is missing, the `data-from` or `data-to` of a
  section is wrong.
- `None` appears nowhere as a voltage, and `NO SYMBOL` nowhere.

To view it: `./start.sh --map my-map.svg`
