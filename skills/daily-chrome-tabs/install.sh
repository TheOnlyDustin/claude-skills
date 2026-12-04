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

if [ ! -f "$DATA/profiles.json" ]; then
  # Draft a registry from every Chrome profile that is signed in to an account.
  "$PY" -I - "$LOCAL_STATE" "$DATA/profiles.json" <<'PYEOF'
import json, os, re, sys
cache = json.load(open(sys.argv[1], encoding="utf-8")).get("profile", {}).get("info_cache", {})
rows = [{"email": v.get("user_name"), "profile_dir": k} for k, v in sorted(cache.items())
        if "@" in (v.get("user_name") or "") and re.fullmatch(r"Default|Profile \d+", k)]
if not rows:
    sys.exit("No signed-in Chrome profile found. Sign in to Chrome in each profile, then rerun.")
fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump({"profiles": rows, "safe_to_close": []}, f, indent=2)
print("Created %s with %d profile(s):" % (sys.argv[2], len(rows)))
for r in rows:
    print("  %-12s %s" % (r["profile_dir"], r["email"]))
print("Remove any profile you don't want broken down at night.")
PYEOF
else
  echo "Keeping your existing $DATA/profiles.json."
fi

mkdir -p "$SKILLS"
umask 022
for s in daily-break-down daily-set-up; do
  rm -rf "${SKILLS:?}/$s"
  mkdir -p "$SKILLS/$s"
  sed "s|__HELPER__|$HELPER|g" "$SRC/$s/SKILL.md" > "$SKILLS/$s/SKILL.md"
done

"$PY" -I "$HELPER" profiles >/dev/null || echo "warning: '$PY -I $HELPER profiles' reports a problem; check $DATA/profiles.json."

cat <<MSG

Installed /daily-break-down and /daily-set-up in $SKILLS
Helper and data: $DATA

Next:
  1. Review $DATA/profiles.json (one entry per Chrome profile to manage).
  2. Start a new Claude Code session and type /daily-break-down at night, /daily-set-up in the morning.
  3. On the first run, approve macOS's prompt to let your terminal (or Claude) control Google Chrome.
MSG
