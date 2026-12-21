# GridHorizon

**Multi-Year Outage Coordination**

Highlights planned outages (FS), decommissionings (ABN), commissionings (IBN) and projects on an SVG network
map. The plan comes from an Excel file.

**A planning picture only.** A planned outage is not a confirmed switching state and not a switching
authorisation. The hints are derived from the drawing and do not replace a network calculation.

This guide covers setup, file validation, navigation, planning, review and export. The interface is in English;
dates are displayed as DD.MM.YYYY. The walkthrough screenshots use the bundled fictional network with example
planning changes. The large-network performance example uses public PyPSA-Eur / OpenStreetMap data and synthetic
outages. Click an image to inspect it at full size.

| Get started | Work with a plan | Review and exchange |
|---|---|---|
| [Starting](#starting) | [Map, filters and timeline](#using-it) | [Compare plan states](#comparing-plan-states) |
| [Import workflow](#workflow) | [Large networks and saved views](#working-with-large-networks) | [Review notices](#reviewing-notices) |
| [File validation](#when-a-file-does-not-match) | [Table and network graph](#plan-as-a-table-and-network-graph) | [Review before export](#review-before-export) |
| [Excel format](#excel-format) | [MYOP meetings and history](#myop-meeting-mode) | [Security and limits](#security-and-limits) |
| [SVG format](#map-format-gridplanner-svg1) | [Keyboard controls](#keyboard-controls) | [Development and tests](#developing-and-checking) |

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
For a large test case, use the public [European network and matching plan](<example networks/README.md>).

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

Without files of your own: **Load example**. If there is no Excel template yet, **Optional: view the map only** opens the map view, where **File → Excel template** downloads it. The sheet `Measures` holds one row per measure and piece of equipment.

The **Loaded data** bar shows the SVG and Excel file names and the current step or planning state in every view.
**Storage location** shows the working files stored locally.
When the program is opened again, the active working state is restored.
Returning through the GridHorizon logo (after confirmation), on the other hand, closes the network map and plan and
starts again at step 1 with a new file selection. The last state, including the MYOP documentation,
is archived under `history/` first. The active files then stay empty, even after a restart.

![Preparation overview after validating the SVG and Excel files](docs/screenshots/01-start.jpg)

The validation dialog lists the checks before anything replaces the active files. **Cancel** retains the current
state; the import button applies the checked file.

![SVG validation with equipment count, checks and explicit import action](docs/screenshots/02-validation.jpg)

## Using it

At the first start a short introduction leads through the interface. It can be skipped at every step
(also with Esc) and called up again with **?** at the top right. It also explains the way back to the start page through the GridHorizon logo. Without a loaded map it offers the
example network.

| Area | Function |
|---|---|
| Show on map | quick filters **Substations only**, **No transformers**, **No 380 kV** and **No 220 kV**; 380 kV, 380/220 kV and 220 kV one by one ("only" shows exactly one level), plus overhead lines, cables, transformers, names and operators |
| Plan view | **Measures** highlights. **Network state** additionally removes what is out of operation or not yet in operation on the last day of the range |
| Timeline (Gantt) | the axis reaches exactly from the start date to the end date, and only measures in that range are listed. Day, week, month, quarter, year, all; ◀ ▶ page through. The filter above the names works as in Excel: search for measures (number, type, name, code; several searches separated by commas), tick them, OK |
| **Full plan** strip | hold the marked range and drag to move it; a click elsewhere jumps there, dragging there selects a new range |
| Date simulation (in the timeline bar) | walks through the date range by day, week or month; the map and details show the current step and the timeline marks it. **Pause** holds, **Continue** carries on, **Stop** shows the whole range again. If the range is only one step long, it runs to the end of the plan. Another range, plan or map ends it |
| Map | drag to pan, mouse wheel to zoom, click to select a piece of equipment |
| Details | data on the selection, list of measures, hints, import messages |

![Map, Gantt, filters, details and the network overview](docs/screenshots/03-planning.jpg)

Dates are written as DD.MM.YYYY. After the import the timeline shows 30 days: from today if the plan is running,
otherwise from the first measure.

On dense maps, hold the pointer briefly over equipment to see its name and a blue outline. Small hand movements
keep the current hover target stable. Clicking overlapping or closely spaced equipment opens a selection list;
point at an entry to preview it, then click to select. Arrow keys move through the entries; Esc closes the list.
Hover is suspended while panning or zooming.

The date simulation has independent **Step** and **Speed** choices. **Pause** preserves the current date;
**Continue** resumes; **Stop** returns to the selected date range. Changing the range or loading another file stops it.

![Paused date simulation with step, speed and the timeline playhead](docs/screenshots/15-date-simulation.jpg)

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

![Network state removes equipment that is not in operation on the reference date](docs/screenshots/16-network-state.jpg)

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

## Working with large networks

### Saved views

1. Choose the date range, schedule (**Reported** or **Discussed in MYOP**), planning mode and filters.
2. Pan and zoom to the region you need.
3. Open **Saved views** in the filter rail, enter a name and choose **Save view**.
4. Click the saved name to restore the position and settings. Enter the same name to **Update view**, or use **×**
   beside it to delete that view.

A view contains the map rectangle, dates, highlight types, measure statuses, project and operator restrictions,
equipment visibility, names, manually hidden groups and the faded-equipment option. It does not contain a copy of
the plan, a running simulation, comparison results or review marks. Restoring a saved view ends surroundings focus.
The map drawing identifies which views belong to it: views for another drawing are kept but are not offered for the
current network. A modified SVG can therefore have its own set of views.

Views are kept in the local view settings across restarts. They remain personal to this workspace and are not written
into the Excel workbook. If the program cannot save settings, the browser retains them for the current address.

![A named working view stored in the filter rail](docs/screenshots/04-saved-views.jpg)

### Network overview

The small overview at the bottom right always shows the original network drawing. Its blue rectangle marks the
current map viewport. Click a location or drag in the overview to move there while retaining the current zoom.
With the overview focused, arrow keys move the viewport by a tenth of its width or height; **Home** fits the complete
network. **Hide overview** collapses it; **Overview** opens it again.

The overview is for orientation: it does not duplicate the active plan highlights or display filters. Its image is
loaded once per drawing while open; navigation updates only the rectangle. It shrinks when the map area is short.

### Surroundings of the selection

Select equipment on the map or through **Search equipment**, then choose **1 connection** or **2 connections** under
**Surroundings** above the map. The map centres on the selected area; other equipment stays visible but faded.
Choose **Whole network** to remove the fading. Use **Fit whole map** to restore the full map rectangle as well.

A connection follows a drawn circuit between stations. Starting at a station, one connection includes its incident
circuits and their end stations. Starting on a circuit, one connection includes that circuit and its end stations;
two connections add adjacent circuits. Equipment inside those stations and circuits is included. Selecting another
piece of equipment moves the surroundings focus to it.

This uses the topology supplied by the SVG. It does not determine electrical reachability, switching positions or
network security. Voltage and visibility filters still apply; **Whole network** removes only the surroundings focus.

![A station and its immediate connections, with the remaining network faded](docs/screenshots/05-surroundings.jpg)

### Interaction and performance

Hover waits approximately 150 ms before showing a name and a crisp blue outline. A four-pixel tolerance helps keep
the target stable around closely spaced lines. Nearby thin lines are searched only after the pointer settles;
an empty search is cached until the pointer moves away. The outline is reused while the target stays the same.

Clicking a congested location opens **Choose equipment** with candidate names and codes. Point at an entry or move
through it with the keyboard to preview its geometry, then click or press **Enter** to select it. **Esc**, the close
button or a click outside dismisses the chooser. Sections of one selectable circuit or leg are combined;
independently planned legs remain separate.

Pointer movement, tooltip positioning, panning and wheel zoom do not update React state. Movement and zoom are
coalesced to animation frames. Full overlap enumeration happens on click; no second geometry index is built for
hover. Network adjacency is indexed once per loaded map, and full-plan notice results are reused until the loaded
data changes. Long plan and graph lists reveal further rows as they are scrolled into view.

Use **Labels** beside the zoom buttons to hide long equipment names. **Labels off** persists across sessions.
Click again to enable both name categories. Under **Show on map → Equipment and names**, choose **Substation
names** and **Line and point names** independently. **Labels partial** means one category is enabled. Hover over
equipment at rest to read its full name with any of these settings. After zooming it appears for the element under the
mouse without moving it again.

Wheel and trackpad zoom, the zoom buttons, dragging, and overview navigation temporarily remove names from the
drawing. Enabled names return after 700 ms of inactivity, measured from release when dragging: first the exact view is drawn,
then the names inside it, in steps that a new movement interrupts. Names outside the view stay out of the drawing. Large maps move
a composited surface with a 25% margin. Saved views use the logical coordinates even mid-gesture. SVG and PNG
exports use the manual label settings.

Actual speed depends on SVG geometry, file size, browser and hardware. There is no guarantee of a particular frame
rate for an arbitrary ENTSO-E drawing. For dense regions, combine a saved regional view, voltage filters, the overview
and surroundings focus.

### Measured European network example

A reproducible performance fixture converts the public **PyPSA-Eur v0.7** network: **6,863 buses, 10,146 connections,
808,922 geometry points** and **33,073 selectable display objects**, with 5,000 synthetic planning measures. The
object count includes separate station/busbar and circuit/section groups; it is not a count of physical assets.

On an Apple M5, eight browser-routed wheel steps with simultaneous mouse movement reduced the p95 frame interval
from **166.7 to 16.8 ms** and the Long Task count from **21 to 2**. The measurement includes the first input
and the final redraw. An exact redraw after repeated zoom-button clicks still produced a **179 ms** task.
The report gives p50, p95, p99 and maxima for each input sequence. [Performance results and method](docs/PERFORMANCE.md).

![European planning view with map labels enabled](docs/screenshots/17-performance-europe.jpg)

![The same view with labels disabled using the map toolbar](docs/screenshots/18-map-labels-hidden.jpg)

Network data: Xiong, Fioriti, Neumann, Riepin and Brown,
[PyPSA-Eur v0.7](https://zenodo.org/records/18619025), © OpenStreetMap contributors, ODbL 1.0.
The outage dates are test data. This is a geographic performance fixture, not an operational network model.

The ready-to-load files are in **[example networks](<example networks/README.md>)**:
[European SVG](<example networks/europe-pypsa-v0.7.svg>) and
[matching synthetic plan](<example networks/europe-synthetic-plan.xlsx>).
**Choose File → Close plan first if a demo or other network's plan is loaded.** Its equipment codes do not match this map.
Then load and apply the SVG, followed by its matching Excel plan. The corrected pair passes import validation
without errors or notices in an empty workspace.

See [the measurement report](docs/PERFORMANCE.md) for timings, hardware, limitations, raw results and reproduction
commands. Regenerate the example SVG and Excel file with:

```sh
.venv/bin/python tools/prepare_performance_grid.py --download
```

The generator writes to `data/exports/performance-europe/`. Keep every voltage level enabled. The drawing maps
nominal voltages up to 225 kV into the schema's 220 display family and higher values into 380. Original nominal
values remain in `data-source-voltage` and station names. Raw downloads and working files stay outside Git;
the public example pair is included under `example networks/` with its attribution and manifest.

## Comparing plan states

**Compare plans** compares the active plan with either another `.xlsx` file or a state already retained under
`history/`. Choose the schedule (**Reported** or **Discussed in MYOP**) before opening the comparison. The selected
schedule is used on both sides. Reading a comparison does not import it, merge MYOP records or modify either file.

1. Choose **Review → Compare plans**.
2. Use **Choose comparison file**, or select **Archived plan** and choose **Compare archived plan**.
3. Search by measure/project ID or changed field, and narrow the list to **Added**, **Removed** or **Changed**.
4. Select a change to open its equipment and the combined before/current date range on the map and timeline.

The comparison covers measure dates, status, type, project assignment, operator, reason, responsible person, comment
and equipment; for projects it also covers name and colour. It compares planning data, not arbitrary workbook cells,
formulas, row order or the entire discussion history. Measures are matched by `FS_ID` first. Where those IDs differ,
a unique `Measure_ID` on each side can still be matched. Repeated IDs with ambiguous periods are shown separately
as removed and added, with an explanatory note. Projects are matched by `Project_ID`.

![Read-only comparison against an archived plan](docs/screenshots/11-plan-comparison.jpg)

The map uses green outlines for additions, red dashed outlines for removals and amber for changes. Shared equipment
affected by different categories is marked amber. The timeline adds **Before** and **Current** rows for the selected
change, including a removed measure that is no longer in the active plan. Selecting a change clears map visibility
filters and surroundings focus so its equipment can be inspected. Existing planning filters are otherwise retained.

**All changes** returns from one selected change to the full map comparison; **Clear comparison** removes its
outlines and timeline rows. Editing/loading a plan or switching schedule clears the comparison. Messages from the
comparison file identify equipment that the current SVG cannot resolve; such equipment cannot acquire a map outline.

![A shifted outage with an amber map outline and aligned before/current timeline rows](docs/screenshots/12-comparison-map-timeline.jpg)

## Reviewing notices

**Review → Review notices**, or the **Notices** details tab, opens a worklist for the full plan in the current schedule.
It includes overlapping measures on shared equipment, parallel circuits out at the same time, stations whose drawn
connections are all out, and any applicable notices about removed stations with connections left behind. The tab badge
continues to count notices for the current map/date view; the worklist explicitly shows its full-plan count.

- **Show notice** opens its equipment and actual overlap dates. **Previous notice**, **Next notice** and the list
  below move between notices.
- Opening a notice stops simulation, opens the map and timeline, clears map visibility and planning restrictions,
  and uses the selected **Reported/MYOP** schedule. Save a working view first to return to a custom filter setup.
- **Reviewed** records that the notice has been inspected here. **Review & next** marks it and opens the next
  remaining notice, wrapping to earlier entries when necessary. The count shows reviewed and remaining notices.
- Review marks are stored locally for this planning state and schedule. Changed dates, targets or statuses start a
  new review state; earlier marks are not silently applied to a different plan.

These are checks of the topology and dates drawn in the files. A review mark does not resolve a technical conflict,
change the plan, create a MYOP decision or provide operational authorisation. An unavailable check is displayed as an
error, never as an empty list of conflicts.

![Full-plan notice worklist linked to the overlap interval and affected circuits](docs/screenshots/06-notice-review.jpg)

## Review before export

**Export plan**, **Export SVG** and **Export PNG** in the **Export** menu first open **Review before export**. The review shows import errors, equipment
that cannot be displayed, full-plan notices, notices not yet reviewed here and recorded MYOP open points.

Import messages link to the affected table row or import details. **Review notices** opens the worklist;
**Open MYOP history** opens recorded open points. Open-point counts refer to recorded history entries, rather than a
separate issue-resolution system. Unapplied table edits are identified: **Open table** lets you apply them, while
**Export saved state** explicitly exports the last applied state. Exporting never applies a draft automatically.

| Export | Contents |
|---|---|
| **Excel plan** | Entire saved workbook and MYOP records, using the original filename; current map/date filters do not restrict it |
| **SVG map** | Full drawing with current planning highlights, visible names, fading and comparison outlines; hidden equipment is omitted |
| **PNG map** | Raster version of the same drawing; export size is limited to 6,000 pixels on the longest side |

Map exports use the full drawing rectangle, not a crop of the current zoom. The review lists the schedule, date
range, display mode, hidden groups, names, surroundings focus, comparison and simulation state. If simulation is
active, opening the review pauses it and its current step is exported. Use **Continue** afterward to resume.
Hover outlines, the chooser, overview and other interface panels are excluded.

The notice check must finish before the export button becomes available. If it fails, **Export without notice check**
offers an explicit way to export while retaining that limitation. Exporting does not repair errors or certify the
planning state. **Cancel** returns without creating a file.

![Export review with saved-plan scope, import checks and outstanding notices](docs/screenshots/13-export-review.jpg)

## Keyboard controls

| Area | Controls |
|---|---|
| Overlapping equipment chooser | ↑ / ↓, Home / End, Enter to select, Esc to dismiss |
| Network overview | Arrow keys to move the viewport, Home to fit the complete network |
| Full-plan timeline strip | ← / → move the range by one day; Shift moves seven days |
| MYOP bars and ends | ← / → adjust dates; Shift adjusts seven days; a review dialog precedes applying |
| MYOP row handle | ↑ / ↓ reorder rows |
| Table cell | Tab to the next cell, Enter down, Esc cancel |
| Panel splitter | Arrow keys, Shift for larger steps, Home / End, Enter to restore the default |
| Introduction and dialogs | Esc closes or cancels where no save is in progress |
| Full screen | Esc exits browser full screen |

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
through **Windows** at the top in a window beside the application that can be moved, resized, maximised and closed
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

![Editable plan table with original and discussed dates, validation and apply controls](docs/screenshots/07-plan-table.jpg)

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

![Network graph with node types, relationships and searchable structure](docs/screenshots/08-network-graph.jpg)

## MYOP Meeting Mode

**Start meeting** records the date, title, editor and optionally the participants. The running meeting stays
available after a restart. Under **Discussed in MYOP**, FS bars can be moved in whole calendar days and adjusted at
both ends. Moving keeps the duration of the outage, also across a summer/winter time change; the end time adjusts if
necessary. Checkboxes select several outages to move together. The ↕ handle changes the row order by dragging or with
the arrow keys. The bars and their ends can also be operated with left/right; Shift moves seven days.

After a change of dates a dialog shows the previous and new period, the shift and the change in duration. Only
**Confirm change** applies and records it. **Discard** restores the previous state. **Record as proposal** notes a
proposal in the history without changing the plan.

![MYOP change review before confirming a one-day schedule adjustment](docs/screenshots/09-myop-change.jpg)

A grey reference bar still shows the originally reported period. Coloured bars and deviation marks show the MYOP
planning. The tooltip compares both periods. **Reported / Discussed in MYOP** switches the Gantt, details and network
map together.

**Discussion History** shows the unchangeable history of each outage or project. Project histories also contain the
entries of their outages. During a meeting, general comments and open issues can be added without changing dates.
**End meeting & summary** sums up outages, changes, comments, open issues and projects. Earlier summaries remain
available from the list of meetings.

![MYOP discussion history alongside the map and timeline](docs/screenshots/10-myop-history.jpg)

![Completed meeting summary retaining the planning change](docs/screenshots/14-meeting-summary.jpg)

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
| `example networks/` | public European performance network, matching synthetic plan and data attribution |
| `docs/` | SVG format guide, sample drawings and screenshots embedded in this README |
| `release/` | building packages (`build.py`), pinned versions, instructions for recipients |
| `.github/` | checks, package build and release on GitHub |
| `var/` | the map and plan loaded last, older states under `history/` |

## Developing and checking

Use [Graphify for codebase navigation](docs/CODE-GRAPH.md). Build the local code graph with:

```sh
graphify extract . --code-only --no-cluster --max-workers 4
graphify cluster-only . --no-label
```

Open `graphify-out/graph.html` to explore dependencies. For targeted questions, use commands such as
`graphify callers setMapNames` or `graphify chain mapInteraction mapMotion`. Refresh after source changes;
the graph supports source navigation while browser measurements establish performance.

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
