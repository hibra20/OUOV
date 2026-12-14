#!/bin/sh
# Release GridHorizon from this computer, without GitHub Actions.
#
#   ./release.sh                        next patch version, e.g. 0.3.0 -> 0.3.1
#   ./release.sh minor                  next minor version
#   ./release.sh patch "What changed"   with your own commit message
#
# Shows the steps and asks first. Then it commits what is open, runs the tests, counts the
# version up, builds, pushes and publishes (release/publish.py). Older releases are kept.
set -eu
cd "$(dirname "$0")"

bump="${1:-patch}"
message="${2:-Prepare the next release}"
case "$bump" in
  patch|minor|major) ;;
  *) echo 'Usage: ./release.sh [patch|minor|major] ["commit message"]' >&2; exit 2 ;;
esac
python=.venv/bin/python
[ -x "$python" ] || { echo ".venv is missing: run ./start.sh once first." >&2; exit 1; }
[ "$(git branch --show-current)" = main ] || { echo "Please run this on the main branch." >&2; exit 1; }

"$python" release/publish.py --bump "$bump" --keep-all --commit "$message"
open_changes="$(git status --short --untracked-files=all)"
if [ -n "$open_changes" ]; then
  printf '\nThese changes are committed with "%s":\n%s\n' "$message" "$open_changes"
fi
printf '\nRelease now? [y/N] '
read -r answer || answer=""
case "$answer" in
  y|Y|j|J) ;;
  *) echo "Nothing was changed."; exit 0 ;;
esac

# asked before the commit, so that a missing login stops here
state="$(gh workflow list --all --json path,state --jq '.[] | select(.path==".github/workflows/release.yml") | .state')"

# committed here and not by publish.py: the reset it suggests after a failure then keeps these changes
if [ -n "$open_changes" ]; then
  git add -A
  git commit -m "$message"
fi

# the push would otherwise start a second release on GitHub
if [ "$state" = active ]; then
  trap 'gh workflow enable release.yml' EXIT
  trap 'exit 130' INT TERM
  gh workflow disable release.yml
fi

"$python" release/publish.py --publish --bump "$bump" --keep-all
