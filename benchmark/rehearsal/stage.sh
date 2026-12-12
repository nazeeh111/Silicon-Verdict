#!/usr/bin/env bash
# Rebuild one internal practice roster. This never programs, submits or pays.
set -euo pipefail
dir=benchmark/rehearsal
dest=build/practice-ihp
receipt=3d8b50753396a14f008371e5872e4cea0702ed1e9ee02453b70a631df6e668fc
test "$(cat "$dir/receipt.txt")" = "$receipt"
python3 benchmark/vehicle.py build --roster "$dir/roster" \
  --commitment "$receipt" --beacon "$(printf '%064d' 31)" --out "$dest"
cmp "$dest/vehicle.json" "$dir/vehicle.json"
(cd "$dest" && python3 chip_score.py self-test)
echo "Verified the internal rehearsal in $dest"
