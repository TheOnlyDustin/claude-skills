#!/usr/bin/env bash
# Scan a repo's staged changes for secrets and files that must never be committed.
# Usage: sweep-staged.sh <repo-path>
# Exit: 0 clean, 1 findings, 2 usage or environment error.
# Prints file names and rule names only, never the matched values.
set -uo pipefail

repo="${1:-}"
if [[ -z "$repo" || ! -d "$repo" ]]; then
  echo "usage: sweep-staged.sh <repo-path>" >&2; exit 2
fi
if ! git -C "$repo" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "not a git repository: $repo" >&2; exit 2
fi

findings=0
staged="$(git -C "$repo" diff --cached --name-only --diff-filter=ACMR)"
if [[ -z "$staged" ]]; then
  echo "nothing staged"; exit 0
fi

# 1. Forbidden file names (example/sample/template env files are allowed).
while IFS= read -r f; do
  base="${f##*/}"
  case "$base" in
    .env.example|.env.sample|.env.template) ;;
    .env|.env.*|*.pem|*.key|*.p12|*.pfx|*.keystore|*.jks|id_rsa|id_dsa|id_ecdsa|id_ed25519|\
    credentials.json|secrets.json|service-account*.json|.npmrc|.pypirc|.netrc|*.mobileprovision)
      echo "FORBIDDEN FILE: $f"; findings=1 ;;
  esac
done <<< "$staged"

# 2. High-signal patterns on added lines. Always runs; catches credentialed DB URLs too.
pattern_out="$(git -C "$repo" diff --cached -U0 --no-color --diff-filter=ACMR | awk '
  function add(n, r) { cnt++; name[cnt] = n; re[cnt] = r }
  BEGIN {
    add("aws-access-key", "AKIA[0-9A-Z]{16}")
    add("private-key", "-----BEGIN [A-Z ]*PRIVATE KEY-----")
    add("github-token", "gh[pousr]_[A-Za-z0-9]{36}")
    add("api-key-sk", "sk-(ant-)?[A-Za-z0-9_-]{20,}")
    add("slack-token", "xox[baprs]-[A-Za-z0-9-]{10,}")
    add("google-api-key", "AIza[0-9A-Za-z_-]{35}")
    add("jwt", "eyJ[A-Za-z0-9_-]{10,}\\.eyJ[A-Za-z0-9_-]{10,}")
    add("db-url-with-password", "(postgres(ql)?|mysql|mongodb(\\+srv)?|redis|amqp)://[^/ :@]+:[^@ ]+@")
    add("assigned-secret", "(api[_-]?key|secret|token|passw(or)?d)[\"\x27]?[ ]*[:=][ ]*[\"\x27][^\"\x27]{12,}[\"\x27]")
  }
  /^\+\+\+ / { file = substr($0, 7); next }
  /^@@/ { match($0, /\+[0-9]+/); line = substr($0, RSTART + 1, RLENGTH - 1) + 0; next }
  /^\+/ {
    raw = substr($0, 2); low = tolower(raw)
    for (i = 1; i <= cnt; i++) {
      target = (name[i] == "assigned-secret") ? low : raw
      if (target ~ re[i]) printf "SECRET PATTERN: %s:%d (%s)\n", file, line, name[i]
    }
    line++
  }
')"
if [[ -n "$pattern_out" ]]; then echo "$pattern_out"; findings=1; fi

# 3. gitleaks on the staged diff, when installed.
if command -v gitleaks >/dev/null 2>&1; then
  gl_out="$(cd "$repo" && gitleaks git --pre-commit --staged --redact --no-banner --no-color -v --log-level warn . 2>&1)"
  gl_rc=$?
  if [[ $gl_rc -eq 1 ]]; then
    echo "GITLEAKS FINDINGS (redacted):"
    echo "$gl_out" | grep -E '^(RuleID|File|Line):'
    findings=1
  elif [[ $gl_rc -ne 0 ]]; then
    echo "gitleaks failed (exit $gl_rc); pattern checks above still ran" >&2
  fi
else
  echo "gitleaks not installed; ran pattern checks only"
fi

if [[ $findings -eq 0 ]]; then echo "clean"; fi
exit $findings
