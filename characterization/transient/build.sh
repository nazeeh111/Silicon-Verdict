#!/usr/bin/env bash
# Build a local executable and PSP objects. No system installation.
set -euo pipefail
base="$PWD/build/transient"
bin="$base/local"
mkdir -p "$bin" "$base/src"
test "$(uname -sm)" = 'Linux x86_64'
test "$(git -C "$base/ihp" rev-parse HEAD)" = e73adb4045731ddec21634146d536380057f6a26
git -C "$base/ihp" diff --exit-code HEAD
cd "$base/src"
asset="openvaf-r-v24.0.2mob-linux-x86_64.tar.gz"
curl --fail --location --max-time 180 --retry 3 \
  "https://github.com/OpenVAF/OpenVAF-Reloaded/releases/download/v24.0.2mob/$asset" -o "$asset"
echo "b12b7b1726d103e18c2588c3a1f91f8475cf03df8a3bde14d919797d221e3110  $asset" | sha256sum --check
mkdir -p release
tar -xzf "$asset" -C release
openvaf="$(find "$PWD/release" -type f -name openvaf-r -print -quit)"
"$openvaf" --version | tee "$bin/openvaf.version"
for device in psp103 psp103_nqs;do
    sourcefile="$base/ihp/ihp-sg13cmos5l/libs.tech/verilog-a/psp103/$device.va"
    "$openvaf" -D__NGSPICE__ --target_cpu generic -o "$bin/$device.osdi" "$sourcefile"
done
sha256sum "$bin"/*.osdi
# The ngspice project marks 46 at this precise revision.
rev=ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6
git init -q spice
cd spice
git fetch --depth=1 --no-tags https://github.com/danchitnis/ngspice-sf-mirror.git "$rev"
git checkout -q --detach "$rev"
test "$(git rev-parse HEAD)" = "$rev"
tail_on_error() {
    local name="$1"
    shift
    "$@" >"$base/$name.log" 2>&1 || { tail -100 "$base/$name.log"; return 1; }
}
tail_on_error autogen ./autogen.sh
tail_on_error configure ./configure --prefix="$bin" --without-x --disable-debug --enable-osdi
tail_on_error compile make -j3
tail_on_error install make install
"$bin/bin/ngspice" --version
sha256sum "$bin/bin/ngspice"
