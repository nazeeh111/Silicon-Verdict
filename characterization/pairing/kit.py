"""Build the dependency-free decision reader from exact source files."""

import argparse
import io
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from .examples import compile_examples
from .inputs import HERE, ROOT, check, digest
from .results import dump


def kit():
    content = {
        "__main__.py": b"from activity.cli import main\nmain()\n",
        "activity/__init__.py": b"",
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
    }
    for name in ("cli.py", "menu.py", "decision.py", "examples.json"):
        content["activity/" + name] = (HERE / name).read_bytes()
    check(
        content["activity/examples.json"] == dump(compile_examples()).encode(),
        "Stale cases",
    )
    buf = io.BytesIO()
    with ZipFile(buf, "w") as output:
        for name, value in sorted(content.items()):
            meta = ZipInfo(name)
            meta.compress_type = ZIP_STORED
            meta.create_system = 3
            meta.external_attr = 0o100644 << 16
            output.writestr(meta, value)
    return buf.getvalue()


if __name__ == "__main__":
    path = ROOT / "output/replication/silicon-verdict-activity.pyz"
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", action="store_true")
    opt = ap.parse_args()
    data = kit()
    if opt.build and not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as out:
            out.write(data)
    check(data == path.read_bytes(), "Offline program differs")
    print(path.name, len(data), digest(data))
