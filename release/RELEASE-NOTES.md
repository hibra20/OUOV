## 1. Installable app

| Computer | File | Install |
|---|---|---|
| Windows | `…-windows-setup.exe` | run it; no administrator rights needed |
| Mac with Apple silicon | `…-macos-arm64.dmg` | open, drag `GridHorizon` onto `Applications` |
| Mac with Intel | `…-macos-x64.dmg` | the same |
| Ubuntu 24.04 or later, Debian 13 or later | `…-linux-amd64.deb` | `sudo apt install ./…-linux-amd64.deb` |

## 2. Python sources with built frontend/dist and start scripts

| Computer | File | Start |
|---|---|---|
| Windows, macOS, Linux with Python 3.12 to 3.14 | `…-python.zip` | `Start.cmd`, `Start.command`, `start.sh` |
| Windows without Python (when new programs are blocked) | `…-windows-browser.zip` | `Start.cmd` |

The Python ZIP holds the Python sources, `frontend/dist`, `requirements.txt` and start scripts.
The first start creates `.venv` and pip installs the dependencies. That needs internet access
or a configured package server. No wheels are included; Node.js is not needed to run it.

## 3. Source code

`…-source.zip`

No network connection while in use. The packages are not signed; notes on warnings at the first
start are in `README.txt`.
