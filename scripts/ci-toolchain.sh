#!/usr/bin/env bash
# Linux x86-64 upstream binary archive, verified before extracting.
set -euo pipefail
case "$(uname -sm)" in "Linux x86_64") ;; *) echo 'Use an OSS CAD Suite distribution for this platform' >&2; exit 1 ;; esac
mkdir -p build/eda
cd build/eda
tarball=oss-cad-suite-linux-x64-20261025.tgz
digest=4de9b4fe89a368f765aa7fc25b9f71ec9b337a54d76166eafd9e810da90f781e
if [[ ! -f "$tarball" ]]; then
    curl --fail --location --retry 3 --output "$tarball" "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-10-25/$tarball"
fi
echo "$digest  $tarball" | sha256sum -c -
tar -xzf "$tarball"
if [[ -n "${GITHUB_PATH:-}" ]]; then
    echo "$PWD/oss-cad-suite/bin" >> "$GITHUB_PATH"
fi
echo "For a local build, put $PWD/oss-cad-suite/bin on PATH."
