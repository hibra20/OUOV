GridHorizon – Multi-Year Outage Coordination
============================================

To start: {START}

The tool works on this computer only. It does not connect to any server on the network;
the interface talks to the program itself only (127.0.0.1).

With the Python source package the start script first installs the required Python packages
with pip into .venv. Only this first setup needs internet access or a configured package
server. The package holds no wheels and needs no Node.js; the built interface is already in
frontend/dist.

To quit: close the window. If you started it in the browser, close the black window or the
terminal.

Examples to try are in the "examples" folder, or choose "Load example" on the start page.

Warnings at the first start
---------------------------
The packages are not signed with a purchased certificate.

* Windows "Windows protected your PC": "More info", then "Run anyway". For ZIP files this helps
  beforehand: right-click, Properties, "Unblock", then unpack. If programs get blocked, take the
  "windows-browser" package: it has no .exe of its own, only the signed Python.
* PowerShell refuses to run Start.ps1: start Start.cmd instead, or run
  powershell -ExecutionPolicy Bypass -File .\Start.ps1
* macOS "cannot be opened": System Settings, Privacy & Security, "Open Anyway".

No program can get around the policies of a managed computer (e.g. AppLocker); there your
IT department has to approve the tool.

Where the data is kept
----------------------
Windows:  %LOCALAPPDATA%\GridHorizon
macOS:    ~/Library/Application Support/GridHorizon
Linux:    ~/.local/share/GridHorizon

It holds the map and plan loaded last, and older imports under "history".
Install or unpack a new version; the data is kept, even when the program is removed.
