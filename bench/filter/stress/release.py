"""Build the read-only offline distribution from a fixed, public file list."""

import argparse
import hashlib
import io
import stat
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DIST = ROOT / "output/replication/silicon-verdict-placement.zip"
LEDGER = HERE / "kit-files.txt"


def need(cond, reason):
    if not cond:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def files():
    sources = LEDGER.read_text("ascii").splitlines()
    need(sources == sorted(set(sources)) and len(sources) > 80, "kit inputs")
    material = {
        "kit.py": (HERE / "kit.py").read_bytes(),
        "README.md": (HERE / "kit.md").read_bytes(),
    }
    for name in sources:
        path = ROOT / name
        need(
            name not in material
            and path.is_file()
            and not path.is_symlink()
            and path.resolve().is_relative_to(ROOT)
            and not name.startswith(("/", "."))
            and ".." not in path.parts
            and not any(part.startswith(".") for part in Path(name).parts),
            "invalid kit file " + name,
        )
        material[name] = path.read_bytes()
    material["SHA256SUMS"] = "".join(
        sha(material[k]) + "  " + k + "\n" for k in sorted(material)
    ).encode("ascii")
    return material


def bundle():
    output = io.BytesIO()
    data = files()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as z:
        for name, raw in sorted(data.items()):
            meta = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))
            meta.create_system = 3
            meta.external_attr = (stat.S_IFREG | 0o644) << 16
            z.writestr(meta, raw)
    return output.getvalue()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--build", action="store_true")
    args = cli.parse_args()
    data = bundle()
    if args.build:
        DIST.parent.mkdir(parents=True, exist_ok=True)
        DIST.write_bytes(data)
    need(DIST.read_bytes() == data, "zip differs from checked inputs")
    with zipfile.ZipFile(DIST) as z:
        need(
            z.testzip() is None and {k: z.read(k) for k in z.namelist()} == files(),
            "corrupt zip",
        )
        print("Checked", len(z.namelist()), "files", len(data), "bytes", sha(data))


if __name__ == "__main__":
    main()
