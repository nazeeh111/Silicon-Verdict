"""Check the actual offline ZIP and its two readers on archived and custom inputs."""

import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle

HERE = bundle.HERE
SCRIPT = r"""
const T=require("./engine.cjs"),P=require("./packet.cjs");
const {readers,raw,limit,e,r,split,fixed}=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const menu=T.parse(raw);
const certificate=T.robust(menu,limit,e,r,split,fixed);
P.create(T,readers,"Offline verification fixture",T.nominal(menu,limit),certificate)
 .arrayBuffer().then(blob=>process.stdout.write(Buffer.from(blob)));
"""


def run(base, source, raw, limit, e, r, split, choice=None, fixed=None):
    readers = bundle.readers()
    inputs = {
        "readers": readers,
        "raw": raw,
        "limit": limit,
        "e": e,
        "r": r,
        "split": split,
        "fixed": fixed,
    }
    package = subprocess.run(
        ["node", "-e", SCRIPT],
        cwd=HERE,
        input=json.dumps(inputs).encode(),
        check=True,
        capture_output=True,
        timeout=180,
    ).stdout
    target = base / source
    target.mkdir()
    expected = set(readers) | {
        "README.txt",
        "menu.csv",
        "decision.json",
        "nominal.json",
        "settings.json",
    }
    with ZipFile(io.BytesIO(package)) as z:
        if (
            z.testzip()
            or set(z.namelist()) != expected
            or len(z.namelist()) != len(expected)
        ):
            raise ValueError("archive")
        for file in readers:
            if z.read(file) != readers[file].encode():
                raise ValueError("different reader")
        z.extractall(target)

    def start(ok):
        p = subprocess.run(
            [sys.executable, "-IB", "check.py"],
            cwd=target,
            text=True,
            capture_output=True,
            timeout=150,
            check=False,
        )
        if (
            p.returncode != int(not ok)
            or ("VERIFIED." if ok else "REJECTED.") not in p.stdout + p.stderr
        ):
            raise ValueError((source, p.returncode, p.stdout, p.stderr))
        return p.stdout

    first = start(True)
    if ("Choose " + choice + " under" if choice else "ABSTAIN") not in first:
        raise ValueError((source, first))
    for name, field in (
        ("decision.json", "status"),
        ("nominal.json", "best_case_effort"),
        ("settings.json", "limit_ppm"),
        ("menu.csv", None),
    ):
        f = target / name
        original = f.read_bytes()
        if field:
            fake = json.loads(original)
            fake[field] = False
            f.write_text(json.dumps(fake))
        else:
            f.write_bytes(original + b"More,unknown,1,\n")
        start(False)
        f.write_bytes(original)
    if start(True) != first:
        raise ValueError("restore")
    print(source, first.splitlines()[1], "Four changes rejected.", flush=True)


def exercise():
    examples = bundle.examples()
    base = bundle.ROOT / "build" / "race"
    base.mkdir(exist_ok=True, parents=True)
    folder = Path(tempfile.mkdtemp(prefix="verification-", dir=base))
    trial = examples["circuits"]["05-15"]
    run(
        folder,
        "stopped",
        trial["selective"],
        20100,
        0,
        0,
        True,
        "Butterfly",
        "Butterfly",
    )
    run(folder, "fragile", trial["selective"], 0, 10000, 0, True, None, "Butterfly")
    run(folder, "extra", trial["complete"], 0, 10000, 0, True, "Butterfly", "Butterfly")
    run(folder, "weighted", examples["weighted"], 20099, 0, 0, True)
    run(folder, "tie", examples["devices"]["77"], 20100, 0, 0, True, "D8")
    run(folder, "shared", examples["devices"]["72"], 0, 0, 50000, False, "D8")
    run(folder, "separate", examples["devices"]["72"], 0, 0, 50000, True)
    print("Reproduction receipts", folder.relative_to(bundle.ROOT))


if __name__ == "__main__":
    exercise()
