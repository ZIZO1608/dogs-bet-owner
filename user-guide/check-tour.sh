#!/bin/bash
# Walks every guided tour on the demo panel, phone and desktop, as owner, cashier and sub-owner (rana may change everything, viewer nothing).
# Usage: SKILL=<website-tour skill folder> user-guide/check-tour.sh [output folder]
cd "$(dirname "$0")"; OUT=${1:-.tour}; pids=()
python demo.py 8211 & pids+=($!); python demo.py 8212 & pids+=($!); python demo.py 8213 & pids+=($!)
trap 'kill "${pids[@]}" 2>/dev/null' EXIT
for p in 8211 8212 8213; do until curl -s -o /dev/null localhost:$p/health; do sleep .3; done; done
checks=()
for size in 1440x900 390x844 320x640; do
  TOUR_USER=owner TOUR_PASSWORD=demo-owner-1 node "$SKILL/scripts/check_tour.mjs" --url http://localhost:8211/login --langs ar --setup tour-login.mjs --sizes $size --out "$OUT/owner-$size" & checks+=($!)
  TOUR_USER=cashier_damascus TOUR_PASSWORD=demo-cash-1 node "$SKILL/scripts/check_tour.mjs" --url http://localhost:8212/login --langs ar --setup tour-login.mjs --sizes $size --out "$OUT/cashier-$size" & checks+=($!)
done
# Sub-owners reuse the owner's tours, so one phone and one desktop size are enough.
for who in rana:390x844 rana:1440x900 viewer:390x844; do
  TOUR_USER=${who%:*} TOUR_PASSWORD=demo-sub-1 node "$SKILL/scripts/check_tour.mjs" --url http://localhost:8213/login --langs ar --setup tour-login.mjs --sizes ${who#*:} --out "$OUT/sub-${who/:/-}" & checks+=($!)
done
bad=0; for c in "${checks[@]}"; do wait $c || bad=1; done; exit $bad
