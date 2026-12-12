"""Add a single direction field to OpenSTA's JSON printer in an isolated source build.

Only the output formatting changes. Compare the complete original report with
the instrumented report after dropping the inserted lines, byte for byte.
"""

import subprocess
import sys
from hashlib import sha256
from pathlib import Path

SOURCE = "86fd2892056c70a90e56d6efcc247a40d607c36a7eb280d9e47ef8803b282bcd"
ROOT = Path(__file__).resolve().parents[2]


def extend(raw):
    if sha256(raw).hexdigest() != SOURCE:
        raise ValueError("unexpected OpenSTA JSON writer")
    lines = raw.decode().splitlines(True)
    (i,) = [
        j for j, t in enumerate(lines) if t.strip() == "sdc_network_->pathName(pin));"
    ]
    before = "".join(lines[i - 2 : i + 1])
    if before.count(r"\"pin\"") != 1:
        raise ValueError("wrong output statement")
    extra = before.replace(r"\"pin\"", r"\"sv_transition\"").replace(
        "sdc_network_->pathName(pin)", "rf->shortName()"
    )
    expanded = "".join(lines[: i + 1]) + extra + "".join(lines[i + 1 :])
    if expanded.replace(extra, "").encode() != raw:
        raise ValueError("change outside JSON print statement")
    return expanded.encode()


def main():
    if sys.argv[1:] == ["--insert"]:
        file = Path("opensta/search/ReportPath.cc")
        file.write_bytes(extend(file.read_bytes()))
        print("Writer with transitions", sha256(file.read_bytes()).hexdigest())
        return
    if len(sys.argv) != 1:
        raise ValueError("no arguments for an independent build")
    script = (ROOT / "characterization/build_sta.sh").read_text()
    marker = 'prefix="$PWD/cudd-dist"'
    if script.count(marker) != 1:
        raise ValueError("build method changed")
    # Keep the original compiler flags, source revisions and build commands.
    # The working directory at this point is build/timing-tools.
    body = script.replace(
        marker,
        "python3 ../../characterization/exercise/instrument.py --insert\n" + marker,
    )
    subprocess.run(["bash", "-c", body], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
