"""Build the offline checker byte for byte from an explicit public inventory."""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from ..audit import LAYOUTS, must
from .replay import replay

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
OUT = ROOT / "output" / "replication" / "silicon-verdict-wires.pyz"


def bundle():
    parts = {
        "__main__.py": b"from clock.precision.cli import main\n\nmain()\n",
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
    }
    for item in (
        "__init__.py",
        "audit.py",
        "observers.json",
        "witnesses.json.z",
        *(layout + ".json.z" for layout in LAYOUTS),
    ):
        parts["clock/" + item] = (HERE.parent / item).read_bytes()
    for item in (
        "__init__.py",
        "proof.py",
        "replay.py",
        "cli.py",
        "sample.py",
        "panel.py",
        "panel_cli.py",
        "adversary.py",
        "choose.py",
        "access.py",
        "access_check.py",
        "extremal.py",
        "thresholds.json.z",
        "thresholds.csv",
    ):
        parts["clock/precision/" + item] = (HERE / item).read_bytes()
    data = BytesIO()
    with ZipFile(data, "w", compression=ZIP_STORED) as archive:
        for name, body in sorted(parts.items()):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, body)
    return data.getvalue()


def run(create=False):
    if create:
        must(
            not OUT.exists() and not OUT.is_symlink(), "do not replace a published kit"
        )
    replay()
    raw = bundle()
    if create:
        with OUT.open("xb") as f:
            f.write(raw)
    must(OUT.read_bytes() == raw, "offline kit differs from source")
    print(OUT.name, len(raw), "bytes SHA-256", sha256(raw).hexdigest())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--create", action="store_true", help="create the missing archive once"
    )
    run(ap.parse_args().create)
