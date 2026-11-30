#!/usr/bin/env bash
set -u
cd "$(git rev-parse --show-toplevel)" || exit 2
command -v rg >/dev/null 2>&1 || { echo "prepush scan: ripgrep (rg) is required" >&2; exit 2; }

HISTORY=0
[ "${1:-}" = "--history" ] && HISTORY=1

SELF_RE='^tools/(prepush_scan|install_hooks)\.sh$'
SECRET_RE='AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_|xox[baprs]-|sk-[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----'
ASSIGN_RE='(api[_-]?key|secret|token|password|passwd)\s*[:=]\s*["'"'"'][^"'"'"']{12,}["'"'"']'
ENVNAME_RE='\b[A-Z][A-Z0-9]*_[A-Z0-9_]*(TOKEN|SECRET|API_KEY|ACCOUNT_ID)\s*[:=]\s*["'"'"']?[A-Za-z0-9_+/-]{16,}'
PATH_RE='(^|[[:space:]"'"'"'=(:])/(Users|home|private|Volumes)/|C:\\Users\\'
EMAIL_RE='[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}'
EMAIL_OK_RE='^.*@users\.noreply\.github\.com$'
FORBIDDEN_RE='(^|/)(\.env(\..*)?|.*\.pem|.*\.key|id_rsa.*|\.[a-z]+\.vars)$|^data/(raw|interim)/'
MAX_BYTES=$((5 * 1024 * 1024))

found=0
report() { printf '%s\n' "$*"; found=1; }

files=$(git ls-files | grep -Ev "$SELF_RE")

scan() {
  local label=$1 re=$2; shift 2
  printf '%s\n' "$files" | tr '\n' '\0' | xargs -0 rg -nIH -o "$@" -e "$re" -- 2>/dev/null |
    while IFS= read -r hit; do report "[$label] $hit"; done
}

out=$(scan secret "$SECRET_RE"; scan secret "$ASSIGN_RE" -i; scan secret "$ENVNAME_RE")
[ -n "$out" ] && printf '%s\n' "$out" && found=1

out=$(printf '%s\n' "$files" | grep -E "$FORBIDDEN_RE" | sed 's/^/[forbidden path] /')
[ -n "$out" ] && printf '%s\n' "$out" && found=1

out=$(scan "local path" "$PATH_RE")
[ -n "$out" ] && printf '%s\n' "$out" && found=1

mail=$(printf '%s\n' "$files" | tr '\n' '\0' | xargs -0 rg -nIH -o -e "$EMAIL_RE" -- 2>/dev/null |
  while IFS= read -r hit; do
    addr=${hit##*:}
    printf '%s' "$addr" | grep -Eq "$EMAIL_OK_RE" && continue
    f=${hit%%:*}
    if [ "$f" = LICENSE ]; then
      root=$(git rev-list --max-parents=0 HEAD | tail -1)
      git show "$root:LICENSE" 2>/dev/null | grep -qF -- "$addr" && continue
    fi
    printf '[email] %s\n' "$hit"
  done)
[ -n "$mail" ] && printf '%s\n' "$mail" && found=1

big=$(git ls-files -z | xargs -0 -I{} sh -c 'wc -c < "$1" | awk -v f="$1" -v m="$2" "\$1>m{printf \"[large file] %s %.1f MB\\n\", f, \$1/1048576}"' _ {} "$MAX_BYTES" 2>/dev/null)
[ -n "$big" ] && printf '%s\n' "$big" && found=1

scan_patterns() {
  local n=0 pat hits
  while IFS= read -r pat || [ -n "$pat" ]; do
    case $pat in ''|'#'*) continue ;; esac
    n=$((n + 1))
    hits=$(printf '%s\n' "$files" | tr '\n' '\0' | xargs -0 rg -nIiH -o -e "$pat" -- 2>/dev/null | cut -d: -f1,2)
    [ -n "$hits" ] && printf '%s\n' "$hits" | while IFS= read -r h; do echo "$1 #$n matched in $h"; done
  done < "$2"
}

extra=${PREPUSH_EXTRA_PATTERNS:-}
if [ -n "$extra" ] && [ -r "$extra" ]; then
  out=$(scan_patterns "extra pattern" "$extra")
  [ -n "$out" ] && printf '%s\n' "$out" && found=1
elif [ -n "$extra" ]; then
  echo "warning: PREPUSH_EXTRA_PATTERNS is set but not readable" >&2
fi

words=$(git rev-parse --git-path info/prepush-words)
if [ -r "$words" ]; then
  out=$(scan_patterns "local word" "$words")
  [ -n "$out" ] && printf '%s\n' "$out" && found=1
fi

if [ "$HISTORY" = 1 ]; then
  if git for-each-ref --format='%(refname)' refs/remotes | grep -q .; then
    commits=$(git rev-list HEAD --not --remotes)
  else
    commits=$(git rev-list HEAD)
  fi
  pats=
  if [ -n "$extra" ] && [ -r "$extra" ]; then
    pats=$(mktemp) && grep -Ev '^(#|$)' "$extra" > "$pats"
  fi
  hist=$(
    for c in $commits; do
      short=$(git rev-parse --short "$c")
      for addr in $(git show -s --format='%ae %ce' "$c"); do
        printf '%s' "$addr" | grep -Eq "$EMAIL_OK_RE" || echo "[history email] $short author/committer metadata"
      done
      added=$(git show --format= --unified=0 "$c" -- . ':(exclude)tools/prepush_scan.sh' ':(exclude)tools/install_hooks.sh' | grep -E '^\+[^+]')
      if [ -n "$pats" ]; then
        { git show -s --format='%an%n%cn%n%B' "$c"; printf '%s\n' "$added"; } | rg -q -i -f "$pats" 2>/dev/null &&
          echo "[history extra pattern] $short commit message or added line"
      fi
      printf '%s\n' "$added" | rg -I -o -e "$SECRET_RE" -e "$ENVNAME_RE" 2>/dev/null | while IFS= read -r m; do
        echo "[history secret] $short added line: ${m:0:8}..."; done
      printf '%s\n' "$added" | rg -I -o -i -e "$ASSIGN_RE" 2>/dev/null | while IFS= read -r m; do
        echo "[history secret] $short added line: ${m:0:8}..."; done
      printf '%s\n' "$added" | rg -I -o -e "$EMAIL_RE" 2>/dev/null | while IFS= read -r a; do
        printf '%s' "$a" | grep -Eq "$EMAIL_OK_RE" || echo "[history email] $short added line: $a"; done
    done)
  [ -n "$pats" ] && rm -f "$pats"
  [ -n "$hist" ] && printf '%s\n' "$hist" && found=1
fi

if [ "$found" = 1 ]; then
  echo "prepush scan: findings above" >&2
  exit 1
fi
echo "prepush scan: clean"
