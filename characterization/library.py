"""Check or fetch only the pinned files under a project-local cache."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PDK = ROOT / ".work" / "pdk"
SPEC = json.loads((HERE / "library.json").read_text())
LIB = {
    key: PDK / "lib" / f"sg13g2_stdcell_{corner}.lib"
    for key, corner in (
        ("tt", "typ_1p20V_25C"),
        ("ff", "fast_1p32V_m40C"),
        ("ss", "slow_1p08V_125C"),
    )
}
LEF = PDK / "lef" / "sg13g2_stdcell.lef"


def check_files(spec, fetch=False, pdk=PDK):
    for path, digest in spec["files"].items():
        file = pdk / path
        if not file.exists() and fetch:
            url = (
                "https://raw.githubusercontent.com/{repository}/{commit}/{path}/".format(
                    **spec
                )
                + path
            )
            with urlopen(url, timeout=60) as response:
                data = response.read(8_000_000)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"download digest mismatch: {path}")
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as stream:
                stream.write(data)
        if (
            not file.is_file()
            or hashlib.sha256(file.read_bytes()).hexdigest() != digest
        ):
            raise ValueError(
                f"missing or changed {path}, run python3 characterization/library.py --fetch in a fresh checkout"
            )
    print("Verified", len(spec["files"]), "files at", spec["commit"])


CMOS = ROOT / ".work" / "cmos"
FIVE = json.loads((HERE / "cmos5l.json").read_text())


def verify(fetch=False):
    check_files(SPEC, fetch, PDK)
    check_files(FIVE, fetch, CMOS)
    template = json.loads((HERE / "template.json").read_text())
    check_files(template, fetch, ROOT / ".work" / "tt" / template["path"])
    # These files are equivalent after a namespace change in this exact snapshot.
    # Do not reuse the G2 technology LEF or any G2 routing assumptions on CMOS5L.
    for name in [*LIB.values(), LEF]:
        alt = CMOS / str(name.relative_to(PDK)).replace("sg13g2", "sg13cmos5l")
        if alt.read_bytes().replace(b"sg13cmos5l", b"sg13g2") != name.read_bytes():
            raise ValueError("library equivalence invalidated")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--fetch", action="store_true")
    verify(p.parse_args().fetch)
