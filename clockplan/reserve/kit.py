"""Build the small offline replication utility from an explicit file list."""

import argparse
import io
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from . import named, reserve, study

TARGET = study.ROOT / "output/replication/silicon-verdict-reserve.pyz"


def sources():
    # Never scan personal report directories. Include only the public adder model.
    report, _, _ = named.reference()
    files = {
        "__main__.py": b"from repl.cli import main\nmain()\n",
        "LICENSE": (study.ROOT / "LICENSE").read_bytes(),
        "repl/explore.html": (study.ROOT / "docs/reserve/index.html").read_bytes(),
    }
    for filename in (
        "__init__.py",
        "cli.py",
        "cohort.py",
        "reserve.py",
        "certificate.py",
        "fourteen.txt",
        "named.json",
    ):
        files["repl/" + filename] = (study.HERE / filename).read_bytes()
    files.update({"repl/example/" + key: val for key, val in report.items()})
    return files


def pack(files):
    buff = io.BytesIO()
    with zipfile.ZipFile(buff, "w") as z:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buff.getvalue()


def check_archive(blob, files):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        reserve.check(z.namelist() == sorted(files), "different member list")
        for name, expected in files.items():
            reserve.check(z.read(name) == expected, "different archive member " + name)


def exercise(path):
    with tempfile.TemporaryDirectory(prefix="sv-reserve-demo-") as folder:
        d = Path(folder)

        def call(cmd, *, code=0, app=path):
            result = subprocess.run(
                [sys.executable, "-IB", str(app), *cmd.split()],
                cwd=d,
                text=True,
                capture_output=True,
                timeout=600,
                check=False,
            )
            reserve.check(result.returncode == code, result.stderr[-640:] or cmd)
            return result.stdout

        print(call("demo --export demo"), end="")
        call("demo --export demo", code=2)
        plan = "demo/original"
        call("--demo adder --verify " + plan, app=study.APP)
        settings = "--budget 25 --case-list demo/fourteen.txt"
        call(f"protect {plan} {settings} --out witness.json")
        call(f"verify {plan} witness.json {settings}")
        check = study.HERE / "certificate.py"
        print(call(f"{plan} witness.json {settings}", app=check), end="")
        call(
            f"{plan} witness.json --budget 24 --case-list demo/fourteen.txt",
            app=check,
            code=2,
        )
        call(f"protect {plan} --original --band-ps 3 --out failure.json")
        call(f"verify {plan} failure.json --original --band-ps 3")
        call(f"compare {plan} --budget 2 --band-ps 50 --out result.json")
        call(
            f"compare {plan} --verify result.json --policy fixed --roster requests.csv"
        )
        reserve.check(
            (d / "demo/explore.html").read_bytes()
            == (study.ROOT / "docs/reserve/index.html").read_bytes(),
            "viewer drift",
        )
        print(
            "Portable replay passed. Verified the example with the original app and independent checker."
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save", action="store_true")
    p.add_argument("--exact", action="store_true")
    args = p.parse_args()
    files = sources()
    raw = pack(files)
    check_archive(raw, files)
    if args.save:
        reserve.check(
            not TARGET.exists() and not TARGET.is_symlink(), "preserve existing app"
        )
        with tempfile.TemporaryDirectory(prefix="sv-reserve-pack-") as tmp:
            stage = Path(tmp) / "review.pyz"
            stage.write_bytes(raw)
            exercise(stage)
        with TARGET.open("xb") as f:
            f.write(raw)
    deployed = TARGET.read_bytes()
    check_archive(deployed, files)
    reserve.check(not args.exact or raw == deployed, "different compressed bytes")
    if not args.save:
        exercise(TARGET)
    print(len(files), "files", len(deployed), "bytes", reserve.sha(deployed))


if __name__ == "__main__":
    main()
