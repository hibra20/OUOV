#!/bin/sh
# GridHorizon aus dem Quellcode starten: richtet beim ersten Mal alles ein.
# Fertige Pakete ohne Einrichtung gibt es als Release (siehe README.md).
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3.14 -m venv .venv 2>/dev/null || python3 -m venv .venv
fi
.venv/bin/python -c "import outage_visualisation" 2>/dev/null || .venv/bin/python -m pip install -q -c release/constraints.txt -e backend
[ -d frontend/node_modules ] || (cd frontend && npm ci --no-fund)
(cd frontend && npm run build >/dev/null)
# Immer den Backend-Code dieses Checkouts verwenden, auch wenn in .venv noch
# eine nicht-editierbare Installation aus einem früheren Start liegt.
export PYTHONPATH="$PWD/backend${PYTHONPATH:+:$PYTHONPATH}"
exec .venv/bin/python -m outage_visualisation "$@"
