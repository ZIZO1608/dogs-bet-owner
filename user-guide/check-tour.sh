#!/bin/bash
# Walks the guided tours on the demo panel for every kind of account, on phone and desktop.
# Usage: SKILL=<website-tour skill folder> user-guide/check-tour.sh [output folder]
cd "$(dirname "$0")"; export OUT=${1:-.tour}; pids=()
CASHIER_PASSWORD=demo-cash-1 python demo.py 8211 & pids+=($!)   # also has "cashier", the shared cashier without a bot
DEMO_EMPTY=1 python demo.py 8212 & pids+=($!)                   # a new panel: no bots, requests or coupons
python demo.py 8213 & pids+=($!)                                # gets a main bot, so bots are made automatically
trap 'kill "${pids[@]}" 2>/dev/null' EXIT
for p in 8211 8212 8213; do until curl -s -o /dev/null localhost:$p/health; do sleep .3; done; done
walk() {  # folder port size user password [tours]
  local extra=(); [ -n "$6" ] && extra=(--only "$6"); [ $1 = owner-auto ] && export TOUR_NEW_BOT=1
  TOUR_USER=$4 TOUR_PASSWORD=$5 node "$SKILL/scripts/check_tour.mjs" --url http://localhost:$2/login --langs ar --setup tour-login.mjs --sizes $3 --out "$OUT/$1-$3" "${extra[@]}" > "$OUT/$1-$3.log" 2>&1
  local code=$?; echo "$([ $code = 0 ] && echo ok || echo FAILED) $1 $3"; [ $code = 0 ] || sed -n '/## Problems/,$p' "$OUT/$1-$3.log"; return $code
}
export -f walk; mkdir -p "$OUT"
{
  for size in 1440x900 390x844 320x640; do
    # The owner has the most tours, so they are walked in two halves.
    echo owner-a 8211 $size owner demo-owner-1 owner-start,owner-deposits,owner-withdraws,manual-deposit,owner-players,owner-prices,owner-offers
    echo owner-b 8211 $size owner demo-owner-1 owner-follow,owner-team,owner-pay,owner-main-bot,owner-new-bot,owner-bot-daily,owner-bot-setup
    echo cashier 8211 $size cashier_damascus demo-cash-1
    echo sub-viewer 8211 $size viewer demo-sub-1       # may change nothing
    echo sub-all 8211 $size rana demo-sub-1            # may change everything a sub-owner can
  done
  for size in 1440x900 390x844; do
    echo sub-coupons 8211 $size sami demo-sub-1        # one permission
    echo cashier-shared 8211 $size cashier demo-cash-1
    echo owner-auto 8213 $size owner demo-owner-1 owner-auto,owner-main-bot,owner-new-bot
  done
  echo empty-owner 8212 390x844 owner demo-owner-1
  echo empty-viewer 8212 390x844 viewer demo-sub-1
} | sed 's/ *#.*//' | xargs -P "${JOBS:-$(($(nproc) * 2))}" -L1 bash -c 'walk "$@"' _
