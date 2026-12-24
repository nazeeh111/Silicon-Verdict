#!/usr/bin/env bash
# Run from the repository root, with a clean pinned checkout under build/sparse.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
path=build/sparse/upstream/forge
test "$(git -C "$path" rev-parse HEAD)" = '20b727fbd486f38e4f83fda099e807757b1dd951'
test -z "$(git -C "$path" status --porcelain)"
test ! -e build/sparse/records
python3 -m unittest benchmark.sparse.test_program -v
python3 -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.9.1
python3 -m pip install --no-cache-dir numpy==2.5.5 safetensors==0.6.2 packaging==25.0
python3 -c 'import safetensors.torch, numpy, torch'
make -C "$path" relation/terminal.so relation/contract.so recover/sample.so recover/libcofactor.so
# A retry only fetches missing shards. The installer rejects changed files.
python3 "$path/weights/fetch.py" --source github || python3 "$path/weights/fetch.py" --source github
python3 "$path/weights/fetch.py" --check
python3 -u -m benchmark.sparse.infer "$@"
