"""Assemble a deterministic, offline stdlib kit. Exclude private results."""

import argparse
import io
import zipfile
from pathlib import Path

from . import data

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT / "output/replication/compare.pyz"


def create():
    buf = io.BytesIO()
    files = {
        "__main__.py": b"from duel.cli import run\nrun()\n",
        "duel/cases.json": data.raw(dict(data.routes())),
    }
    for name in (
        "__init__",
        "cli",
        "solver",
        "check",
        "data",
        "panel",
        "meter",
        "read_meter",
        "relative",
        "guard",
        "diagnose",
    ):
        files["duel/" + name + ".py"] = (HERE / (name + ".py")).read_bytes()
    files["LICENSE"] = (ROOT / "LICENSE").read_bytes()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, content in sorted(files.items()):
            member = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, content)
    return buf.getvalue()


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--build", action="store_true")
    blob = create()
    if arg.parse_args().build:
        KIT.write_bytes(blob)
    data.require(blob == KIT.read_bytes(), "kit differs")
    print(len(blob), "bytes verified")
