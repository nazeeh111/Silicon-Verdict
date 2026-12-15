#!/usr/bin/env bash
# Run the actual tool chain on the three predeclared DEF inputs.
set -euo pipefail
python3 benchmark/portability/flow.py libraries
python3 -u -m bench.lineage.outline.response.inputs --fetch
python3 -m unittest bench.lineage.outline.response.test_response -v
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
args=()
case "${1:-baseline}" in
  baseline) ;;
  resistance) args=(--resistance) ;;
  *) echo "Unknown extraction treatment" >&2; exit 2 ;;
esac
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/openrcx:/project/build/openrcx:rw" -w /project \
  --entrypoint /bin/sh "$image" -c 'exec python3 -u -m bench.lineage.outline.response.run "$@"' response "${args[@]}"
