#!/bin/sh
# MYOP-Outage-Visu (Outage Visualisation) starten: richtet beim ersten Mal alles ein, dann http://127.0.0.1:8000
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3.14 -m venv .venv 2>/dev/null || python3 -m venv .venv
fi
.venv/bin/python -c "import outage_visualisation" 2>/dev/null || .venv/bin/python -m pip install -q -e "backend[test]"
[ -d frontend/node_modules ] || (cd frontend && npm ci --no-fund)
(cd frontend && npm run build >/dev/null)
exec .venv/bin/python -m outage_visualisation "$@"
