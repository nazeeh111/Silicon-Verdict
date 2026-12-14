#!/usr/bin/env bash
# Only the named in-project example, never the contents of an arbitrary submission.
set -euo pipefail
bank=bench/lineage
out=build/paired-calibration
python3 -m manufacturing.calibration --stage "$out"
cmp "$out/vehicle.json" "$bank/calibration-vehicle.json"
