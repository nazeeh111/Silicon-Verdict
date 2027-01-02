#!/usr/bin/env bash
# Run from the repository root. This is a simulation-only manual replay.
set -euo pipefail
mod=characterization.pairing
case "${1-}" in
    ""|--simulate) ;;
    *) echo "Use bash characterization/pairing/reproduce.sh [--simulate]" >&2; exit 2 ;;
esac
python3 -IB characterization/pairing/inputs.py --fetch
python3 -Bu -m "$mod.geometry" --fetch
python3 -Bu -m "$mod.switches"
python3 -Bu -m "$mod.proposal"
for view in carry light heavy junctions; do
    python3 -Bu -m "$mod.results" --decks --view "$view"
done
python3 -Bu -m "$mod.projection"
python3 -Bu -m "$mod.examples"
python3 -Bu -m "$mod.kit"
python3 -IB output/replication/silicon-verdict-activity.pyz
python3 -Bu -m unittest -v "$mod.test_proposal" "$mod.test_models" "$mod.test_measure" \
    "$mod.test_decision" "$mod.test_menu" "$mod.test_reader" "$mod.test_diagnostics"
python3 -Bu -m "$mod.test_reader"
(
  cd characterization/pairing
  if command -v yosys >/dev/null; then
      yosys -Q -s carry.ys
  else
      stackplus-native yosys -Q -s carry.ys
  fi
)
if [[ "${1-}" == --simulate ]]; then
    python3 -Bu -m "$mod.calibrate" --full
    python3 -Bu -m "$mod.replay" build/ui/activity/replay
fi
