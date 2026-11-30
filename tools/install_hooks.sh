#!/bin/sh
set -eu
hooks=$(git rev-parse --git-path hooks)
mkdir -p "$hooks"
hook="$hooks/pre-push"
cat > "$hook" <<'HOOK'
#!/bin/sh
root=$(git rev-parse --show-toplevel)
if [ -z "${PREPUSH_EXTRA_PATTERNS:-}" ]; then
  PREPUSH_EXTRA_PATTERNS=$(git config --get prepush.extraPatterns || true)
  export PREPUSH_EXTRA_PATTERNS
fi
local_hook=$(git rev-parse --git-path info/pre-push-local)
if [ -x "$local_hook" ]; then
  "$local_hook" "$@" || { echo "push aborted by the local pre-push script" >&2; exit 1; }
fi
"$root/tools/prepush_scan.sh" --history || { echo "push aborted by prepush scan" >&2; exit 1; }
HOOK
chmod +x "$hook"
echo "installed $hook"
