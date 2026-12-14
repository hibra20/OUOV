#!/bin/sh
# Start GridHorizon from the sources: sets everything up the first time.
# Ready-made packages without any setup are published as releases (see README.md).
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3.12 -m venv .venv 2>/dev/null || python3 -m venv .venv
fi
.venv/bin/python -c "import outage_visualisation" 2>/dev/null || .venv/bin/python -m pip install -q --disable-pip-version-check -c release/constraints.txt -e backend
[ -d frontend/node_modules ] || (cd frontend && npm ci --no-fund)
(cd frontend && npm run build >/dev/null)
# Always use the backend code of this checkout, even if .venv still holds a
# non-editable installation from an earlier start.
export PYTHONPATH="$PWD/backend${PYTHONPATH:+:$PYTHONPATH}"
exec .venv/bin/python -m outage_visualisation "$@"
