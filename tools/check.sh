#!/bin/bash
# cargo check (or clippy; the tool has no test command) of this port against the local SDK of Sunrise main (cffe922e60), for the build queue:
#   bash Z:/AE2Converter-build/buildq/run.sh gt5u bash "Z:/AE2 Converter/gt5u-fork/tools/check.sh" [check|clippy]
what="${1:-check}"; case "$what" in [0-9]) what=check ;; esac
cd "/z/AE2 Converter/gt5u-fork" || exit 1
export CARGO_TARGET_DIR='Z:\AE2Converter-build\main6527-target-pack'
case "$what" in
  clippy) /z/AE2Converter-build/devtool-main.sh clippy 2>&1 | grep -E "^(error|warning)|-->|^\s+\||^\s*=|Finished|Compiling mod" | head -250 ;;
  *) out=$(/z/AE2Converter-build/devtool-main.sh check 2>&1); rc=$?
     echo "$out" | grep -vE "^\s+(Compiling|Checking|Fresh) " | head -60
     log=$(echo "$out" | grep -oE "Z:.*build\.log" | head -1); log="${log//\\//}"
     [ -n "$log" ] && [ -f "$log" ] && grep -E "^(error|warning)|-->|^ *[0-9]* \||^\s*=" "$log" | head -400
     exit $rc ;;
esac
exit "${PIPESTATUS[0]}"
