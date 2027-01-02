#!/usr/bin/env bash
# Uses the published forecast. No forecast is refitted on the reference data.
set -euo pipefail
mod=characterization.pairing.transfer
case "${1-}" in
  ""|--preview|--reference) ;;
  *) echo "Use bash characterization/pairing/transfer/reproduce.sh [--preview|--reference]" >&2; exit 2 ;;
esac
python3 -IB characterization/pairing/inputs.py --fetch --extra
python3 -Bu -m characterization.pairing.geometry --fetch
python3 -Bu -m "$mod.prior"
python3 -Bu -m unittest -v "$mod.test_static"
python3 -Bu -m "$mod.reference" --plan
(
  cd characterization/pairing/transfer
  if command -v yosys >/dev/null; then
    yosys -Q -s multiplier.ys
  else
    stackplus-native yosys -Q -s multiplier.ys
  fi
)
case "${1-}" in
  --preview)
    mkdir -p build/ui/activity
    python3 -Bu -m "$mod.preview" build/ui/activity/preview
    python3 -Bu -m "$mod.prior" --replay build/ui/activity/preview
    ;;
  --reference)
    dest=build/ui/activity/reference
    for corner in tt ss ff; do
      python3 -Bu -m "$mod.reference" --out "$dest" --corner "$corner"
    done
    python3 -IB - <<'PY'
from pathlib import Path
import hashlib
import json
p=Path("build/ui/activity/reference")
rows={item.stem:json.loads(item.read_text()) for item in p.glob("*.json")}
assert len(rows)==240 and all(v["identity"]==k for k,v in rows.items())
deck={k:v["deck_sha256"] for k,v in rows.items()}
assert hashlib.sha256(json.dumps(deck,sort_keys=True).encode()).hexdigest()=="dfa2761371559e16d75aeb8d5857f3a67d0678eb6c553ca3c382430cb82b26e1"
print("Verified 240 transfer reference deck identities")
PY
    ;;
esac
