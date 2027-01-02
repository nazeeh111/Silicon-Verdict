#!/usr/bin/env bash
# Install ngspice 47 only into a new, ephemeral runner directory.
set -euo pipefail
: "${RUNNER_TEMP:?Pass a dedicated build directory in RUNNER_TEMP}"
: "${GITHUB_PATH:?Pass a path-list file in GITHUB_PATH}"
test "$(uname -s)" = Linux
tmp="$(mktemp -d "${RUNNER_TEMP}/sv-spice.XXXXXXXX")"
cd "$tmp"
name=ngspice-47.tar.gz
expected=894e649651f1838a14095e5a5439e7d3aa63e87ede14d283173fda4fcdef675f
ok=false
for url in \
  "https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/old-releases/47/$name" \
  "https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/47/$name" \
  "https://sourceforge.net/projects/ngspice/files/ng-spice-rework/old-releases/47/$name/download"; do
  if curl --proto '=https' --proto-redir '=https' -fLsS --retry 2 --max-time 120 "$url" -o "$name" &&
      echo "$expected  $name" | sha256sum -c -; then
    ok=true
    break
  fi
done
if [[ "$ok" != true ]]; then
  echo "No verified ngspice 47 release" >&2
  exit 1
fi
tar -xzf "$name" --no-same-owner
prefix="$tmp/local"
cd ngspice-47
run_build() {
  local target=$1
  shift
  "$@" >"$tmp/$target.log" 2>&1 || { tail -65 "$tmp/$target.log"; exit 1; }
}
run_build config ./configure --without-x --disable-debug --prefix="$prefix" CFLAGS="-O2"
run_build compile make -j3
run_build install make install
"$prefix/bin/ngspice" --version | tee "$tmp/version.txt"
grep -F 'ngspice-47' "$tmp/version.txt"
sha256sum "$prefix/bin/ngspice"
echo "$prefix/bin" >> "$GITHUB_PATH"
