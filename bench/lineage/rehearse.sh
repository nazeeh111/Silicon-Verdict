#!/usr/bin/env bash
# This protocol uses a new directory and software fixtures only.
set -euo pipefail
d=build/lineage-demo
python3 -m bench.lineage demo "$d"
read -r train project expected < <(python3 -c 'import json; v=json.load(open("build/lineage-demo/example-hashes.json")); print(v["calibration"],v["target"],v["frozen"])')
keys=(--calibration-sha256 "$train" --target-sha256 "$project")
echo "Training and held-out layouts $train $project"
frozen=$(python3 -m bench.lineage freeze "$d/calibration" "$d/prospective" "$d/replayed" "${keys[@]}")
test "$expected" = "$frozen"
for key in model prediction; do cmp "$d/sealed/$key.json" "$d/replayed/$key.json"; done
python3 -m bench.lineage score "$d/calibration" "$d/prospective" "$d/replayed" "${keys[@]}" --published "$frozen" --out "$d/score.json"
cmp "$d/result.json" "$d/score.json"
echo "Software forecast $frozen"
