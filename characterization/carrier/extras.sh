#!/usr/bin/env bash
# The I/O schematic also instantiates the three-terminal resistor and HV models.
set -euo pipefail
base="$PWD/build/transient"
asset="openvaf-r-v24.0.2mob-linux-x86_64.tar.gz"
dir="$base/io-vaf"
mkdir -p "$dir"
cd "$dir"
curl --fail --location --max-time 180 --retry 3 \
  "https://github.com/OpenVAF/OpenVAF-Reloaded/releases/download/v24.0.2mob/$asset" -o "$asset"
echo "b12b7b1726d103e18c2588c3a1f91f8475cf03df8a3bde14d919797d221e3110  $asset" | sha256sum --check
tar -xzf "$asset"
openvaf="$(find "$dir" -type f -name openvaf-r -print -quit)"
for model in r3_cmc mosvar; do
  "$openvaf" -D__NGSPICE__ --target_cpu generic -o "$base/local/$model.osdi" \
    "$base/ihp/ihp-sg13cmos5l/libs.tech/verilog-a/$model/$model.va"
done
sha256sum "$base/local/"*.osdi
