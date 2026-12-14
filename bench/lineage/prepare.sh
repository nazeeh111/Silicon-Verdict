#!/usr/bin/env bash
# Only the named in-project example, never the contents of an arbitrary submission.
set -euo pipefail
bank=bench/lineage
out=build/paired-calibration
python3 benchmark/vehicle.py build --roster "$bank/roster" \
  --commitment 6f4cc37a0f1b2f01c173221789015e1a0cc78ebfec861e868442b8a79c035b70 \
  --beacon "$(printf '%064d' 27)" --out "$out"
cmp "$out/vehicle.json" "$bank/calibration-vehicle.json"
(cd "$out" && python3 chip_score.py self-test)
