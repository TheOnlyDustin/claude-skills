#!/bin/bash
# Install the daily-chrome-tabs bundle: /daily-break-down and /daily-set-up plus their shared helper.
# macOS + Google Chrome only.
#
#   ./install.sh               install or update
#   ./install.sh --uninstall   remove the two skills and the helper (saved links and backups are kept)
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
DATA="$HOME/.daily-chrome-tabs"
SKILLS="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
PY=/usr/bin/python3
CHROME="/Applications/Google Chrome.app"
LOCAL_STATE="$HOME/Library/Application Support/Google/Chrome/Local State"

die() { echo "error: $*" >&2; exit 1; }

if [ "${1:-}" = "--uninstall" ]; then
  rm -rf "$SKILLS/daily-break-down" "$SKILLS/daily-set-up" "$DATA/helper"
  echo "Removed both skills and the helper. Your saved links, backups and profiles.json are still in $DATA."
  echo "Delete that folder yourself if you no longer need them."
  exit 0
fi

[ "$(uname -s)" = "Darwin" ] || die "macOS only: the helper drives Chrome through AppleScript (osascript)."
[ -d "$CHROME" ] || die "Google Chrome not found at $CHROME."
[ -f "$LOCAL_STATE" ] || die "Chrome profile data not found. Open Chrome once, then rerun."
[ -x "$PY" ] || die "$PY not found. Install the Xcode Command Line Tools: xcode-select --install"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' \
  || die "$PY must be Python 3.9 or newer. Install the Xcode Command Line Tools: xcode-select --install"

echo "Running the helper's unit tests..."
"$PY" -B -m unittest discover -s "$SRC/helper" >/dev/null 2>&1 || die "unit tests failed: $PY -m unittest discover -s \"$SRC/helper\" -v"

umask 077
mkdir -p "$DATA/helper"
chmod 700 "$DATA"
cp "$SRC/helper/daily_tabs.py" "$DATA/helper/daily_tabs.py"
HELPER="$DATA/helper/daily_tabs.py"

if [ -f "$DATA/profiles.json" ]; then
  echo "Keeping your existing $DATA/profiles.json."
fi

mkdir -p "$SKILLS"
umask 022
for s in daily-break-down daily-set-up; do
  rm -rf "${SKILLS:?}/$s"
  (cd "$SRC/$s" && find . -name '*.md' -type f) | while IFS= read -r f; do
    mkdir -p "$(dirname "$SKILLS/$s/$f")"
    sed "s|__HELPER__|$HELPER|g" "$SRC/$s/$f" > "$SKILLS/$s/$f"
  done
done

if [ -f "$DATA/profiles.json" ]; then
  "$PY" -I "$HELPER" profiles >/dev/null \
    || echo "warning: '$PY -I $HELPER profiles' reports a problem; run /daily-set-up --setup to fix the profile list."
fi

cat <<MSG

Installed /daily-break-down and /daily-set-up in $SKILLS
Helper and data: $DATA

Next:
  1. Start a new Claude Code session and run /daily-set-up --setup to choose your Chrome profiles.
  2. Type /daily-break-down at night and /daily-set-up in the morning.
  3. On the first break-down, approve macOS's prompt to let your terminal (or Claude) control Google Chrome.
MSG
