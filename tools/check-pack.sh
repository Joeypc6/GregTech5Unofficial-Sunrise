#!/bin/bash
# cargo check, then pack, for gt5u-fork (one queued job). Usage: bash buildq/run.sh gt5u bash tools/check-pack.sh
bash "/z/AE2 Converter/gt5u-fork/tools/check.sh" check || exit 1
bash /z/AE2Converter-build/pack-main6527.sh "/z/AE2 Converter/gt5u-fork"
