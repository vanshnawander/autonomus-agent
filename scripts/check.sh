#!/usr/bin/env bash
# Run every backend test, plus the dashboard build and lint, side by side.
# Usage: scripts/check.sh [--no-ui]
set -u
cd "$(dirname "$0")/.."
PY="${DEVIN_ORCH_PYTHON:-python}"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
export PYTHONDONTWRITEBYTECODE=1
names=()
run() { # name, command...
  local name="$1"; shift
  names+=("$name")
  ( "$@" >"$out/$name.log" 2>&1; echo $? >"$out/$name.code" ) &
}

# The smoke tests wait on real terminals, so they are dealt out over shards.
if ! "$PY" -m pytest --collect-only -q -p no:cacheprovider tests/smoke_test.py >"$out/collected" 2>&1; then
  cat "$out/collected"; exit 1
fi
mapfile -t smoke < <(grep '::' "$out/collected")
shards=6
for ((s = 0; s < shards; s++)); do
  ids=()
  for ((i = s; i < ${#smoke[@]}; i += shards)); do ids+=("${smoke[i]}"); done
  ((${#ids[@]})) && run "smoke-$s" "$PY" -m pytest -q -p no:cacheprovider "${ids[@]}"
done
for file in tests/test_*.py; do
  run "$(basename "$file" .py)" "$PY" -m pytest -q -p no:cacheprovider "$file"
done
if [[ "${1:-}" != "--no-ui" ]]; then
  run ui-build npm --prefix dashboard run build
  run ui-lint npm --prefix dashboard run lint
fi
wait

failed=0
for name in "${names[@]}"; do
  code="$(cat "$out/$name.code" 2>/dev/null || echo "no result")"
  if [[ "$code" == 0 ]]; then
    printf 'ok    %-28s %s\n' "$name" "$(grep -E 'passed|built in' "$out/$name.log" | tail -1)"
  else
    failed=1
    printf 'FAIL  %s (exit %s)\n' "$name" "$code"
    tail -40 "$out/$name.log"
  fi
done
exit "$failed"
