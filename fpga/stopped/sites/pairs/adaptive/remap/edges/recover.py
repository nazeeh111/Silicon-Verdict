"""Read only the registered original simulation archives from the failed reporter.

Archive metadata and the saved wire hashes retain the distinction between a
successful acquisition and an unsuccessful reporting job. No ZIP paths are
extracted to disk. The recovered files have fixed names, chosen here.
"""

import argparse
import hashlib
import io
import json
import tempfile
import zipfile
from pathlib import Path

from .....check import MODES, need, sha
from .. import pins, synthesis
from ..ports import serial
from . import panel

META = panel.HERE / "first-run.json"


def recover(payload, mode, origin, store):
    item = json.loads(META.read_text())["jobs"][mode + "-" + origin]
    need(
        len(payload) == item["size"]
        and hashlib.sha256(payload).hexdigest() == item["archive"],
        "different initial job",
    )
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        entries = z.infolist()
        names = [v.filename for v in entries]
        need(
            len(set(names)) == len(names)
            and sum(i.file_size for i in entries) < 1000000,
            "unexpected ZIP content",
        )
        for backend in pins.ENGINES:
            (store / backend).mkdir()
        for key in serial.members(mode):
            name = "observations/" + key
            need(
                name in names and z.getinfo(name).file_size < 100000,
                "missing registered file " + name,
            )
            synthesis.put(store, key, z.read(name))
        for engine in pins.ENGINES:
            folder = store / engine
            report = json.loads((folder / "record.json").read_bytes())
            need(
                sha(z.read(engine + "/build.log")) == report["tools"]["compiler_log"],
                "compiler output",
            )
            for k in range(1, len(report["cases"]) + 1):
                need(
                    z.read(f"{engine}/{k:02d}.log")
                    == (folder / f"process-{k:02d}.txt").read_bytes(),
                    "process log",
                )
    result = panel.verify(mode, origin, store)
    need(result["wire"] == item["wire"], "failed reporter printed different bytes")
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("origin", choices=panel.HOSTS)
    ap.add_argument("zip", type=Path)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = recover(args.zip.read_bytes(), args.mode, args.origin, root)
        for item in doc["cases"]:
            print(
                item["sites"],
                item["first_rejected_trial"],
                item["first_slow_count_by_input"],
            )
        serial.transport(args.mode, root)
