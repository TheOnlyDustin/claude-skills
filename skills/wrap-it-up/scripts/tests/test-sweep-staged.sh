#!/usr/bin/env bash
# Regression tests for sweep-staged.sh. Builds throwaway repos; fake secrets are assembled
# at runtime so this file itself does not trip scanners.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
sweep="$here/../sweep-staged.sh"
pass=0; fail=0

new_repo() {
  local d; d="$(mktemp -d)"
  git -C "$d" init -q && git -C "$d" config user.email t@example.invalid && git -C "$d" config user.name t
  echo "$d"
}
expect() { # name expected_rc repo
  local out rc; out="$("$sweep" "$3" 2>&1)"; rc=$?
  if [[ $rc -eq $2 ]]; then pass=$((pass+1)); echo "ok   $1"
  else fail=$((fail+1)); echo "FAIL $1 (rc=$rc want $2)"; echo "$out" | sed 's/^/     /'; fi
  if [[ "$out" == *"$4"* ]]; then :; else fail=$((fail+1)); echo "FAIL $1 output lacks: $4"; fi
}

r="$(new_repo)"; expect "nothing staged" 0 "$r" "nothing staged"

r="$(new_repo)"; echo "hello" > "$r/readme.md"; git -C "$r" add readme.md
expect "clean change" 0 "$r" "clean"

r="$(new_repo)"; envname=".e""nv"; echo "X=1" > "$r/$envname"; git -C "$r" add -f "$envname"
expect "env file blocked" 1 "$r" "FORBIDDEN FILE"

r="$(new_repo)"; echo "X=" > "$r/.env.example"; git -C "$r" add -f .env.example
expect "env example allowed" 0 "$r" "clean"

r="$(new_repo)"; key="AKIA""ABCDEFGHIJKLMNOP"; echo "aws = $key" > "$r/c.txt"; git -C "$r" add c.txt
expect "aws key blocked" 1 "$r" "aws-access-key"

r="$(new_repo)"; scheme="postgres"; echo "url = $scheme://app:hunter2pass""@db.internal/x" > "$r/c.txt"; git -C "$r" add c.txt
expect "db url blocked" 1 "$r" "db-url-with-password"

r="$(new_repo)"; key="AKIA""ABCDEFGHIJKLMNOP"; echo "aws = $key" > "$r/c.txt"; git -C "$r" add c.txt
out="$("$sweep" "$r" 2>&1)"
if [[ "$out" == *"$key"* ]]; then fail=$((fail+1)); echo "FAIL value leaked in output"; else pass=$((pass+1)); echo "ok   value not printed"; fi

expect "not a repo" 2 "$(mktemp -d)" "not a git repository"

echo "passed $pass, failed $fail"
[[ $fail -eq 0 ]]
