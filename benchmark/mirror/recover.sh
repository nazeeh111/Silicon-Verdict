#!/usr/bin/env bash
# From the repository root. All archived reports and HDL are read as data.
# No design, routing, benchmark submission, programming or hardware commands.
set -euo pipefail
case "${1-}" in
  --fetch)
    more=(--fetch)
    history=(--fetch)
    python3 benchmark/portability/flow.py libraries
    ;;
  "")
    more=()
    history=(--history)
    ;;
  *) echo "Usage: bash benchmark/mirror/recover.sh [--fetch]" >&2; exit 2;;
esac
p=benchmark/mirror
for stage in prepare left right; do
    python3 -B -u "$p/binding.py" "$stage" "${more[@]}"
done
python3 -B "$p/analysis_lock.py" "${history[@]}"
python3 -B "$p/score.py"
python3 -B "$p/checker.py"
python3 -B "$p/net_check.py" --raw "${more[@]}"
python3 -B "$p/adaptive_check.py" --raw "${more[@]}"
python3 -B "$p/witness.py" --raw "${more[@]}"
python3 -B "$p/remedy_check.py" --raw "${more[@]}"
python3 -B "$p/subset.py"
python3 -B "$p/margins.py"
python3 -B "$p/export_view.py"
