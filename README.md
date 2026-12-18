# GridHorizon

**Multi-Year Outage Coordination**

Highlights planned outages (FS), decommissionings (ABN), commissionings (IBN) and projects on an SVG network
map. The plan comes from an Excel file.

**A planning picture only.** A planned outage is not a confirmed switching state and not a switching
authorisation. The hints are derived from the drawing and do not replace a network calculation.

## Starting

Every release contains three kinds of files.

**1. Installable app**

| Computer | File | Install and start |
|---|---|---|
| Ubuntu 24.04 or later, Debian 13 or later | `…-linux-amd64.deb` | `sudo apt install ./…-linux-amd64.deb`; opens in the browser |

**2. Python sources with the interface already built** (unpack, run the start script; this is also the way on a Mac)

| Computer | File | Start |
|---|---|---|
| with Python 3.12 to 3.14 (64 bit; Windows, Linux, Mac) | `…-python.zip` | `Start.cmd`, `Start.ps1`, `Start.command` or `start.sh`. The first start creates `.venv`, installs the dependencies and opens the application in the browser |
| Windows without Python | `…-windows-browser.zip` | `Start.cmd` or `Start.ps1`. No `.exe` of its own, but the Python signed by the Python Software Foundation: the way round where new programs are blocked |

The Python ZIP contains `backend/` with the Python sources, `frontend/dist/`, `requirements.txt`
and the start scripts. It contains no `.whl` files, no virtual environment and no Node
dependencies. Only the first setup needs internet access or a configured package server for pip.
Later starts use the existing `.venv`; the application works locally. Node.js is not needed for this package.

**3. Source code:** `…-source.zip`

There are no purchased signing certificates; Windows and macOS may warn at the first start (see
`release/README.txt`).

**Windows setup program (optional, not part of the releases):** on Windows with Inno Setup 6,
`python release/build.py desktop` builds `…-windows-setup.exe` (needs PyInstaller, see `release/build.py`).
Its window needs the WebView2 runtime (present on Windows 11); without it the browser opens.

In PowerShell the start script is `Start.ps1` (from the sources `start.ps1`). If Windows refuses to run it:
`powershell -ExecutionPolicy Bypass -File .\Start.ps1`.

Loaded files are kept in `%LOCALAPPDATA%\GridHorizon`, `~/Library/Application Support/GridHorizon`
or `~/.local/share/GridHorizon`, and in `var/` when started from the sources.

To try it: **Load example** (an entirely fictional network) or the files in `examples/`.

### From the sources

```sh
./start.sh                      # sets up and opens the browser
./start.sh --port 8100          # a fixed port (default: a new one at every start)
./start.sh --map map.svg        # load a map right at the start
./start.sh --workspace folder   # keep the loaded files elsewhere
./start.sh --no-browser         # only print the address
```

On Windows use `.\start.ps1` with the same options. It finds Python by itself (3.12 first), also when
it is not in the PATH.

Requirements: Python 3.12 or later and Node.js. Packages are downloaded from the internet at the first setup only.

## Releases

Every push to `main` publishes a release on GitHub:

| What you do | What is created |
|---|---|
| commit and push | a **dev release** (marked as "Pre-release"), e.g. `v1.2.1-dev.45` after `v1.2.0` |
| count up the version in `backend/outage_visualisation/__init__.py`, commit, push | a **release**, e.g. `v1.3.0` |

It also works by hand: **Actions → Release → Run workflow** on `main` (with a version number), or `git tag v1.3.0 && git push
origin v1.3.0`. With `[skip ci]` in the commit message nothing is created. Several commits in one push give one
dev release of the newest state.

GitHub runs the tests, checks the dependencies for known vulnerabilities, builds all packages, starts each one as a
trial and creates the release with `SHA256SUMS.txt`. Pull requests go through the same without publishing
(`ci.yml`), and on Mondays it runs by itself as well.

The package versions are in `release/constraints.txt`, the version and checksum of the Windows Python in
`release/build.py`, the versions of Python, Node and the build machines in `.github/workflows/build.yml`.
Only exactly the four files the package jobs built are published (checksums are compared). The publishing step
runs in the GitHub environment `release`; approval rules for it and the protection of `main` and the `v*` tags
are set by the owner in the repository settings.

### From your own computer, without GitHub Actions

```sh
./release.sh                       # next patch version, e.g. 0.3.0 -> 0.3.1
./release.sh minor                 # next minor version
./release.sh patch "What changed"  # with your own commit message
```

The script shows the steps and asks before anything happens. It then commits what is open, switches the release
workflow off for the duration, and runs `release/publish.py`, which tests, counts the version up, builds, pushes and
publishes. Older releases are kept. It needs `gh` (signed in) and PyInstaller in `.venv`. On a Mac it builds the source ZIP
and the Python ZIP only; the windows-browser and Linux packages need those systems or GitHub Actions.

## Workflow

1. **Network map:** select the SVG, look at the validation result and choose **Import SVG · Continue to step 2**. The assistant moves on to the plan; the loaded SVG stays visible as a compact confirmation.
2. **Plan:** select the Excel file from SharePoint, validate it and apply it with **Import plan · Continue to overview**. This step is unlocked only after the SVG.
3. **Planning:** check both files in the overview and choose **Open planning view**, or start directly with **Edit plan as a table** or **Open network graph**. With **Back** or the step indicator, files can be replaced without losing the current state.

Without files of your own: **Load example**. If there is no Excel template yet, **Optional: view the map only** opens the map view, where the template can be downloaded. The sheet `Measures` holds one row per measure and piece of equipment.

The **Loaded data** bar shows the SVG and Excel file names and the current step or planning state in every view.
**Storage location** shows the working files stored locally.
When the program is opened again, the active working state is restored.
Returning through the GridHorizon logo (after confirmation), on the other hand, closes the network map and plan and
starts again at step 1 with a new file selection. The last state, including the MYOP documentation,
is archived under `history/` first. The active files then stay empty, even after a restart.

## Using it

At the first start a short introduction leads through the interface. It can be skipped at every step
(also with Esc) and called up again with **?** at the top right. It also explains the way back to the start page through the GridHorizon logo. Without a loaded map it offers the
example network.

| Area | Function |
|---|---|
| Show on map | show and hide 380 kV, 380/220 kV and 220 kV one by one ("only" shows exactly one level), plus overhead lines, cables, transformers, names and operators |
| Plan view | **Measures** highlights. **Network state** additionally removes what is out of operation or not yet in operation on the last day of the range |
| Timeline (Gantt) | the axis reaches exactly from the start date to the end date, and only measures in that range are listed. Day, week, month, quarter, year, all; ◀ ▶ page through. The filter above the names works as in Excel: search for measures (number, type, name, code; several searches separated by commas), tick them, OK |
| **Full plan** strip | hold the marked range and drag to move it; a click elsewhere jumps there, dragging there selects a new range |
| Date simulation (in the timeline bar) | walks through the date range by day, week or month; the map and details show the current step and the timeline marks it. **Pause** holds, **Continue** carries on, **Stop** shows the whole range again. If the range is only one step long, it runs to the end of the plan. Another range, plan or map ends it |
| Map | drag to pan, mouse wheel to zoom, click to select a piece of equipment |
| Details | data on the selection, list of measures, hints, import messages |

Dates are written as DD.MM.YYYY. After the import the timeline shows 30 days: from today if the plan is running,
otherwise from the first measure.

In the measures view, decommissionings (ABN) get a heavy dotted outline in the ABN colour and a red × on a white
background on the equipment concerned. The mark can be selected like the equipment itself; pointing at it shows the
equipment name. The mark is exported to SVG and PNG as well. In the network state view the state on the reference
day still applies: decommissioned equipment is removed, or shown faded if you wish.

In both views the state on the last day of the range is decisive (without a range: today), also during the date
simulation. In the measures view:

- **After an ABN** the equipment is permanently gone: it is grey and keeps the ABN mark in every later range,
  until a new IBN follows.
- **Before its IBN** (without an earlier ABN) the equipment does not exist yet: it is marked grey and is drawn in
  its own colours from the IBN date on; the project colour appears only then, too. An outage in this period stays
  visible.

The status and project filters act on this state. If "Decommissioning" is unticked under "Highlight", only the ABN
mark goes; the grey stays.

Project highlighting is off by default. Tick "Project" under "Highlight" to show project colours on the map.

### Adjusting the areas

- The grey handles between the areas can be dragged: filter, details, timeline, the name column in the timeline and
  the height of the selection in the details.
- Double-clicking a handle restores the default size. With the keyboard: arrow keys (with Shift in large steps),
  Home, End, Enter.
- Small arrows right next to **Filter**, **Timeline** and **Details** hide and show these areas. Collapsed areas keep a small arrow to open them.
- The full-screen symbol at the top right opens the application in browser full screen; another click or Esc ends it.
- A click on the GridHorizon logo leads, after confirmation, to the welcome page and clears the active file selection. The network map and plan are archived with the MYOP documentation first. Then select the SVG and after it the Excel plan again. **Cancel** leaves the loaded state unchanged.
- The sections of the filter rail can be collapsed.
- Sizes and states are kept in the data folder and are there again at the next start.

Hiding affects the picture only. Lists and hints stay complete.

## When something cannot be shown

Nothing is skipped silently or guessed:

- If the plan names equipment that is missing from the map, does not belong to the stated circuit or has no symbol,
  an error dialog opens during the import with the measure, code, reason, sheet and row.
- The notice about equipment that cannot be shown, at the top, opens the dialog again. The list of measures collects
  these cases.
- Clicking a measure or search hit that is not visible at the moment brings up a red message with the reason (hidden,
  removed, outside the date range or filters).
- If the search finds nothing, it says so below.

## When a file does not match

The **Validate file** dialog names, under **Why the SVG does not match** or **Why the Excel file does not match**,
the first error with everything needed to correct it:

- **Where:** for Excel the sheet, row, cell and column; for the SVG the line in the file and the code.
- **Found** and **Expected:** what is there and what should be there.
- **Remedy:** what to do. For an unknown code it names similar codes of the map (different spelling, leading zeros, a
  typo) or points out that the name was entered instead of the code. Only what really is in the file is taken over;
  similar codes are suggestions.

Below is the validation log with all errors and notices, which can be filtered and searched. **Copy report** puts it
on the clipboard as text. **View file as a table** marks the faulty cells of the workbook, **View structure as a
graph** shows how the SVG is built, even if the file was refused. If a new map does not match the loaded plan, the
plan can also be opened with the affected rows marked.

**Validation unavailable**, on the other hand, means that the file was not checked at all, for example because the
program does not answer. **No connection to the session** appears when the page no longer belongs to the running
program, for example after a restart or update: quit GridHorizon and reopen it with the launcher.

## Plan as a table and network graph

In planning, **Map · Table · Network graph** above the map switches what is in the middle. The same views also open
through the buttons at the top in a window beside the application that can be moved, resized, maximised and closed
with **×** or Esc.

### Table

One table for the whole plan: the sheet `Measures`, plus `Projects` and `Project_Equipment` if they are filled in.
To the right of **End** are **Discussed Start** and **Discussed End**. The MYOP sheets and columns are not shown
here, but stay in the Excel file. Search across all columns, sort by clicking a column heading, show only rows with
messages; clicking a row number shows the measure on the map. The row number and first column stay in place when
scrolling sideways.

| Action | Effect |
|---|---|
| click a cell | edit. **Tab** to the next editable cell, **Enter** one row down, **Esc** cancels |
| **Add row** | a new measure or further equipment; discussed dates after applying |
| **✕** in front of the row | delete the row (**↺** takes it back). In Excel it remains as an empty row so that formulas stay correct |
| **Validate & apply** | checks all collected changes as during an import. All or nothing is taken over; on errors the reason and place are shown and your entries are kept |
| **Discard** | take back all entries not yet applied |

What is locked is grey; clicking it names the reason:

- **Outages:** the reported **Start** and **End** stay. New dates are entered under **Discussed Start / End** and are
  recorded in the history as a confirmed change, as in a meeting. This needs a name under **Modified by** unless a
  meeting is running. Clearing both cells returns to the reported period. Once something has been discussed,
  `Measure_ID` and `Type` are fixed.
- **ABN and IBN:** there are no discussed dates here. Start and end are changed directly, with a note in the history.
- **Formulas** are not overwritten, and typed text never becomes a formula. Formulas that depend on changed cells are
  only recalculated by Excel.
- If a measure has several rows, ID, type, dates, status and project apply to all of them together.

Before every change the previous state is stored under `history/` (file name with `Previous-`). Very large plans take
a while to check and save: with 50,000 rows on a current Mac about half a minute for discussed dates and just under a
minute for other cells.

### Network graph

| Action | Effect |
|---|---|
| **Network** / **Database** | equipment and its connections, or everything as nodes as in a graph database: every group of the SVG and, with a loaded plan, every measure and project |
| node types (Database) | with their number; a click hides and shows a type |
| only issues | only nodes with messages or a missing target, and what is attached to them |
| **Data structure** | which types are connected how and how often; **… no target** lists references that lead nowhere |
| **As drawn on the map** / **Spread out** | positions as in the drawing, or freely arranged |
| **Selection neighbourhood** | show only what is 1, 2 or 4 steps away from the selection |
| search (name, code, id) | click a hit: the selection is highlighted and brought into view |
| click a node | connections, relations, attributes; for measures the values and **Go to table row** |
| nodes without a connection, nodes with issues | lists of what is probably wrong |

What is referenced but missing has a dashed outline. Names that would overlap appear when zooming in or pointing at
the node. A refused plan is shown in the same way with **View file as a graph** in the validation dialog, so you can
see which measures lead nowhere.

## MYOP Meeting Mode

**Start meeting** records the date, title, editor and optionally the participants. The running meeting stays
available after a restart. Under **Discussed in MYOP**, FS bars can be moved in whole calendar days and adjusted at
both ends. Moving keeps the duration of the outage, also across a summer/winter time change; the end time adjusts if
necessary. Checkboxes select several outages to move together. The ↕ handle changes the row order by dragging or with
the arrow keys. The bars and their ends can also be operated with left/right; Shift moves seven days.

After a change of dates a dialog shows the previous and new period, the shift and the change in duration. Only
**Confirm change** applies and records it. **Discard** restores the previous state. **Record as proposal** notes a
proposal in the history without changing the plan.

A grey reference bar still shows the originally reported period. Coloured bars and deviation marks show the MYOP
planning. The tooltip compares both periods. **Reported / Discussed in MYOP** switches the Gantt, details and network
map together.

**Discussion History** shows the unchangeable history of each outage or project. Project histories also contain the
entries of their outages. During a meeting, general comments and open issues can be added without changing dates.
**End meeting & summary** sums up outages, changes, comments, open issues and projects. Earlier summaries remain
available from the list of meetings.

**Export plan** saves the original workbook with separate MYOP data:

- `FS_ID` identifies every separate period, also when a `Measure_ID` is repeated.
- Under the column prefix `Discussed in MYOP |` are `MYOP Start`, `MYOP End`, `MYOP Status`,
  `Meeting Date`, `Comment`, `Modified By` and `Revision`.
- `MYOP Discussion History` contains all original reports, proposals, confirmed changes, comments and open issues.
  Comments are added with their date.
- `MYOP Meetings`, `MYOP Meeting Summary` and `MYOP Row Order` keep meetings, summaries and row order for the next
  import.

Reported dates, original comments, additional columns, sheets and formulas are kept. For the way back to SharePoint,
an existing structured Excel table keeps its name, table style and original columns. The MYOP columns are added to the
same table; filter and table range are extended accordingly. The documentation sheets are structured Excel tables,
too. The download uses the original file name, so the file can be stored in SharePoint as a new document version. The
export can be loaded again with **Import plan**, including the MYOP history. Very long collections of comments are
shortened in overview cells; the complete entries stay in the history sheet.

When an older state with the same FS IDs is imported, known history entries and newer MYOP revisions are kept.
Contradicting entries are refused with a message, as are new entries in finished meetings and MYOP dates without a
matching confirmed history entry. The check before the import lists under "MYOP comparison" what the file changes
compared with the agreed state. When a discussed plan is closed or replaced, the complete MYOP state is archived under
`history/`.

**A confirmed MYOP date change is not a binding operational approval.**

## Excel format

Column names in the first row. Before applying, the interface checks the file, structure, dates, codes and MYOP data.
Errors with sheet and row block the import; notices can be accepted after review. Until confirmation the previous data
stays unchanged.

### Sheet `Measures`

One row per measure and piece of equipment. Repeat the same `Measure_ID` for several pieces of equipment.

| Column | Required | Content |
|---|---|---|
| `Measure_ID` | yes | your own code, e.g. `FS-2027-001` |
| `Type` | yes | `FS` (outage), `ABN` (decommissioning) or `IBN` (commissioning) |
| `Circuit_ID` | one of the two | the whole circuit |
| `Equipment_ID` | one of the two | a single part: leg (`…_B1`), section, transformer, busbar, station. Together with `Circuit_ID` it is checked that the part belongs to it |
| `Start` | yes | a date, or a date with time (Europe/Berlin) |
| `End` | for FS | an end without a time lasts until the end of the day |
| `Status` | no | `Draft` (default), `Requested`, `Under Coordination`, `Coordinated`, `Confirmed`, `In Progress`, `Completed`, `Postponed`, `Rejected`, `Cancelled` |
| `Project_ID` | no | reference to the sheet `Projects` |
| `TSO`, `Reason`, `Responsible`, `Comment` | no | additional information |

Codes are the codes (`data-code`) or group ids of the map; UUIDs and earlier ids (`data-alias`) are accepted too.
Nothing is ever matched approximately.

### Sheet `Projects`

`Project_ID`, `Project_Name`, `Color` (`#RRGGBB`, optional), `Status`, `Start`, `End`.

### Sheet `Project_Equipment`

`Project_ID`, `Circuit_ID`, `Equipment_ID`. This makes projects visible without any measures.

### Older German workbooks

Workbooks with the earlier German sheet names, column names and status words (`Massnahmen`, `Beginn`, `Ende`,
`Stromkreis_ID`, …) can still be imported. The template and everything the program creates are in English.

## Map format `gridplanner-svg/1`

- Root element with `data-schema="gridplanner-svg/1"`, `viewBox`, `data-line-width`.
- `<g id="highlights">` behind the network.
- Every piece of equipment is a group `<g id="…" data-type="…" data-code="…" data-uuid="…">`.
  Types: `UA`, `SS`, `TR`, `SK`, `BEIN`, `SKZ`, `VS`, `KUE`, `END`.
- Nesting: circuit → legs → sections; station → busbars and transformers. A three-leg line is three independent
  equipment groups side by side in one line container, each switched on its own.
- The file follows the Figma layer structure: any number of networks `Network-Map-…-SVG`, each with categories per
  voltage level (`Lines_…`, `Stations_…`), plus `Station frames`, `Large equipment`, `Boundaries`, `Transformers`,
  `Legend` and `loose elements`. Containers can be named freely and nested to any depth.
- Lines are structured like this:

  ```text
  Lines_380
  └── LK1                 line container
      ├── _equipment-ID   one equipment group with its vectors directly inside
      └── _equipment-ID
  ```

- Every object is a group with an id `_UUID`; the technical code is in `data-code`.
  `data-parent="PARENT-ID"` links a transformer to its station, `data-for` links labels and station frames.
- 110 and 52 kV are drawn only. There are no shadows.
- Lines cross without arcs; `Lines_380` is always on top.
- Pointing at a line or section shows the line name right at the mouse pointer.

```sh
.venv/bin/python -m outage_visualisation --figma old.svg new.svg   # rebuild a drawing into the structure
.venv/bin/python -m outage_visualisation --figma-check new.svg     # check XML, layer structure and ids
```

**Complete tree, attribute matrix and examples: [docs/SVG-MAP.md](docs/SVG-MAP.md).** A Figma sample that loads
directly: [docs/figma-network-map.svg](docs/figma-network-map.svg). The additional
[map with all equipment](docs/map-template.svg) also contains a three-leg line, a cable transition and an open end.

Example: `examples/example-network.svg`. `equipment-library.svg` shows all symbols and can be loaded as a map.

## Layout of the repository

| Folder | Content |
|---|---|
| `backend/` | Python (FastAPI, package `outage_visualisation`): reading map and Excel, planning rules, local server, window, tests |
| `frontend/` | React and TypeScript (Vite): interface, tests |
| `examples/` | example map and example plan |
| `release/` | building packages (`build.py`), pinned versions, instructions for recipients |
| `.github/` | checks, package build and release on GitHub |
| `var/` | the map and plan loaded last, older states under `history/` |

## Developing and checking

```sh
(cd backend && ../.venv/bin/python -m pytest -q)
(cd frontend && npm test && npm run build)
.venv/bin/python -m outage_visualisation --selftest   # with --window also the own window (pywebview)

# interface with live reload, in two terminals
./start.sh --dev                # port 8000, without a session key
(cd frontend && npm run dev)
```

The `--dev` mode has no access protection; every user of the computer can reach it. Pinned versions of the test tools
are in `release/constraints-test.txt`, those of the packing tools in
`release/constraints-build.txt`.

## Design

Colours, type, buttons and the sprung selection mark follow the "Matte Liquid UI" design system of
Rayan Property Services. All colour values are in `frontend/src/styles.css`. The Manrope font is in
`frontend/src/assets/` with its licence (SIL Open Font License 1.1).

## Security and limits

- Everything stays on the computer. The server listens on `127.0.0.1` only; the program blocks every other connection
  of its Python code, and the security policy of the page (CSP) allows it the program itself only. What a browser or
  WebView2 sends in the background of its own accord is not controlled by the tool.
- Access is given only to whoever gets the start address: its key is valid once and is exchanged for a cookie and a
  session token that only the interface itself sends. On Linux, no other user of the computer can redeem the key
  either. If the page reports "No connection to the session", restart GridHorizon.
- Stored maps, plans and the `history/` archive are readable on Linux and macOS by your own user account only. On
  Windows the permissions of the folder in the user profile apply.
- Requests with a foreign host name and changing requests from other websites are refused.
- Maps and plans may be of any size; the program sets no size or row limits. Only memory and patience set limits: a
  very large or damaged file can put a heavy load on the computer. Quit the program then; nothing has been changed
  before applying.
- Of loaded SVG files only permitted elements and attributes remain (no scripts, no external references, not even
  disguised ones). Names that begin with `outage-visualisation-` are reserved for the program.
- **Exported Excel files** keep formulas, external references and data connections of the imported workbook so that the
  way back to SharePoint works. They are not cleaned like the map; treat workbooks from a foreign source accordingly.
  Merged cells in the range of the data table are unmerged when saving, because an Excel table cannot contain any.
- **SVG and PNG export** show the view: removed or hidden equipment is not in the file, faded equipment is. All visible
  equipment is in it with names and codes.
- Every imported file stays under `history/`, even after "Close plan". Whoever wants to remove confidential states
  deletes them there.
- Meant for one person. SharePoint files are checked and edited locally; the way back to SharePoint is the Excel export
  and a manual upload.
- Maps derived from OpenStreetMap are subject to the ODbL 1.0. Their topology is unchecked.
