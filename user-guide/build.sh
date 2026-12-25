#!/bin/bash
# Re-captures every screen from the demo panel. Usage: SKILL=<client-user-guide skill folder> PY=<python with playwright> user-guide/build.sh [pdf]
cd "$(dirname "$0")"; PY=${PY:-python}; APP_PY=${APP_PY:-python}
if [ "$1" != pdf ]; then
  $APP_PY shots.py; pids=()
  for p in 8201 8202 8203 8204; do $APP_PY demo.py $p & pids+=($!); done
  trap 'kill "${pids[@]}" 2>/dev/null' EXIT
  for p in 8201 8202 8203 8204; do until curl -s -o /dev/null localhost:$p/health; do sleep .3; done; done
  caps=(); for c in work setup phone desk cash; do $PY "$SKILL/scripts/capture.py" .configs/$c.json --out shots & caps+=($!); done
  wait "${caps[@]}"
fi
[ "$1" = shots ] || $PY "$SKILL/scripts/build_guide.py" guide.ar.json --shots shots --out "Dogs Bet – دليل الاستخدام.pdf" --preview .preview
