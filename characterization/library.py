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
LIB = {key:PDK / "lib" / f"sg13g2_stdcell_{corner}.lib" for key,corner in
       (("tt","typ_1p20V_25C"),("ff","fast_1p32V_m40C"),("ss","slow_1p08V_125C"))}
LEF = PDK / "lef" / "sg13g2_stdcell.lef"


def verify(fetch=False, pdk=PDK):
    for path, digest in SPEC["files"].items():
        file = pdk / path
        if not file.exists() and fetch:
            url = "https://raw.githubusercontent.com/{repository}/{commit}/{path}/".format(**SPEC) + path
            with urlopen(url,timeout=60) as response:
                data = response.read(8_000_000)
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError(f"download digest mismatch: {path}")
            file.parent.mkdir(parents=True,exist_ok=True)
            with file.open("xb") as stream:
                stream.write(data)
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
            raise ValueError(f"missing or changed {path}, run python3 characterization/library.py --fetch in a fresh checkout")
    print("Verified", len(SPEC["files"]), "files at", SPEC["commit"])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--fetch",action="store_true")
    verify(p.parse_args().fetch)
