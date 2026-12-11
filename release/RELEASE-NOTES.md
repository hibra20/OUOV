## 1. Installierbare App

| Rechner | Datei | Installieren |
|---|---|---|
| Windows | `…-windows-setup.exe` | ausführen; ohne Administratorrechte |
| Mac mit Apple-Chip | `…-macos-arm64.dmg` | öffnen, `GridHorizon` auf `Applications` ziehen |
| Mac mit Intel | `…-macos-x64.dmg` | ebenso |
| Ubuntu ab 24.04, Debian ab 13 | `…-linux-amd64.deb` | `sudo apt install ./…-linux-amd64.deb` |

## 2. Python-Quellcode mit fertigem frontend/dist und Startskripten

| Rechner | Datei | Start |
|---|---|---|
| Windows, macOS, Linux mit Python 3.12 bis 3.14 | `…-python.zip` | `Starten.cmd`, `Starten.command`, `start.sh` |
| Windows ohne Python (wenn neue Programme gesperrt werden) | `…-windows-browser.zip` | `Starten.cmd` |

Das Python-ZIP enthält Python-Quellcode, `frontend/dist`, `requirements.txt` und Startskripte.
Beim ersten Start wird `.venv` angelegt und pip installiert die Abhängigkeiten. Dafür wird
Internetzugang oder ein konfigurierter Paketserver benötigt. Wheels werden nicht mitgeliefert;
Node.js ist zum Starten nicht nötig.

## 3. Quellcode

`…-quellcode.zip`

Im Betrieb keine Verbindung ins Netz. Die Pakete sind nicht signiert; Hinweise zu Warnungen beim ersten Start
stehen in `LIESMICH.txt`.
