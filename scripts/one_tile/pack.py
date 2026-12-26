"""Build or verify the offline two-lane experiment from an explicit source list."""

import argparse
import hashlib
import io
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from asic.carrytile import stage
from scripts.carry_package import compare, require

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "silicon-verdict-one-tile/"
TARGET = ROOT / "output/replication/silicon-verdict-one-tile.zip"
ONLINE = "https://nazeeh111.github.io/Silicon-Verdict/"
VIEW = [
    "index.html",
    "style.css",
    "layouts.js",
    "experiment.js",
    "engine.js",
    "drawing.js",
    "app.js",
]
PARTS = {
    "": ("LICENSE", "NOTICE", "CITATION.cff", "benchmark/trace/upstream/LICENSE"),
    "paper": (
        "silicon-verdict-source.tar.gz",
        "arxiv-fields.md",
        "input_study.py",
        "search_study.py",
        "search.tex",
        "visibility.tex",
        "samples.tex",
    ),
    "output/pdf": ("silicon-verdict.pdf",),
    "docs": ("mark.svg",),
    "docs/one-tile": VIEW,
    "docs/sparse": ("index.html", "model.js", "study.js", "study.css", "data.js"),
    "benchmark/sparse": (
        "upstream/LICENSE",
        "upstream/release.json",
        "records/timing.csv",
        "records/decisions.csv",
        "records/predictions.json",
        "records/first/programs.json",
        "records/replay/programs.json",
        "orbits/witnesses.json",
        "orbits/records/scores.json",
        "orbits/records/trial.json",
        "orbits/records/first.csv",
        "fanout/records/timing.csv",
        "fanout/records/decisions.csv",
        "fanout/records/scores.json",
        "fanout/records/agreement.csv",
        "fanout/records/offsets.csv",
    ),
    "docs/bit-lab": (
        "cell-data.js",
        "index.html",
        "engine.js",
        "lab.js",
        "lab.css",
        "readbacks.js",
        "signals.js",
    ),
    "bench/carrytile/targets": (
        "__init__.py",
        "portable.py",
        "records/manifest.json",
        "findings.json",
        "records/report.json",
    ),
    "characterization/transient/preload_exchange": (
        "outcomes.json",
        "resolution/results.json",
        "resolution/intervals.csv",
    ),
    "test": ("one-tile.cjs", "bit-lab.cjs", "sparse.cjs"),
    "characterization/transient/preload_exchange/side_input": (
        "scores.json",
        "receiver/effects.json",
        "receiver/timing.json",
        "receiver/comparison.csv",
        "receiver/inputs.json",
    ),
    "asic/carrytile": (
        "read_pins.py",
        "check_common.py",
        "read_loads.py",
        "interface.md",
        "registered.json",
    ),
    "asic/carrytile/records": (
        "common-input.json.gz",
        "pins/findings.json",
        "packets/selection.json",
    ),
    "manufacturing": ("__init__.py", "records.py", "loading/tile-comparison.json"),
    "bench": ("__init__.py",),
    "bench/carrytile": (
        "__init__.py",
        "read.py",
        "proof.py",
        "stopped.sv",
        "plan.md",
        "symbolic-plan.md",
        "records/findings.json",
        "records/banks.bin.gz",
        "records/symbolic.json",
    ),
    "firmware": (
        "carrytile.py",
        "carryspan.py",
        "tile_link.py",
        "tile_capture.py",
        "fourway.py",
    ),
    "fpga": ("four_serial.py", "uart.v", "offset/offset.pcf", "serial_image.py"),
    "fpga/carrytile": (
        "__init__.py",
        "acquire.py",
        "published.py",
        "pins_tb.sv",
        "bank_tb.sv",
        "session.v",
        "records/summary.json",
    ),
}


def archive(entries):
    """Fix member order and metadata, deflate text and store compressed binaries."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, payload in sorted(entries.items()):
            meta = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            meta.create_system = 3
            meta.external_attr = 0o100644 << 16
            method = (
                zipfile.ZIP_STORED
                if name.endswith((".gz", ".pdf"))
                else zipfile.ZIP_DEFLATED
            )
            z.writestr(meta, payload, compress_type=method, compresslevel=9)
    return buf.getvalue()


def paths():
    files = [str(Path(k) / s) for k, v in PARTS.items() for s in v]
    for group in stage.MODES[::2]:
        files.extend(
            f"asic/carrytile/records/{kind}/{group}/manifest.json"
            for kind in ("direct", "pins", "timing")
        )
        files.extend(
            f"{k}/carrytile/records/{group}-archive.json" for k in ("fpga", "bench")
        )
    for mode in stage.MODES:
        group = mode.replace("flip", "")
        data = "asic/carrytile/records/"
        files.extend(
            data + x
            for x in (
                f"{mode}.json",
                f"packets/{mode}.json",
                f"direct/{group}/{mode}-ports.json.gz",
                f"pins/{group}/{mode}-banks.json.gz",
                *(
                    f"pins/{group}/{mode}-{c}-support.json.gz"
                    for c in ("ff", "tt", "ss")
                ),
                *(f"timing/{group}/{mode}-{c}.rpt.gz" for c in ("ff", "tt", "ss")),
            )
        )
        files.extend(
            f"fpga/carrytile/records/{mode}/{name}"
            for name in (
                "frames.json.gz",
                "route.json.gz",
                "controller.bin",
                "summary.json",
            )
        )
        files.append(f"bench/carrytile/records/{mode}.json")
        for approach in ("manual", "strict"):
            files.extend(
                f"manufacturing/loading/carry/{approach}-{mode}/{name}"
                for name in (
                    "exact.csv.gz",
                    "receipt.json",
                    "signals.csv.gz",
                    "summary.json",
                )
            )
    files.extend(
        f"characterization/transient/preload_exchange/records/{folder}{m}-{corner}.json"
        for folder in ("", "retention/")
        for m in ("carrytile", "carryfliptile")
        for corner in ("tt", "ff", "ss")
    )
    require(len(files) == len(set(files)), "duplicate kit path")
    return files


def projection():
    require(stage.manifest() == stage.LOCK.read_bytes(), "different RTL source family")
    body = {}
    for name in paths():
        p = ROOT / name
        require(p.is_file() and p.resolve() == p, "unavailable kit file " + name)
        body[name] = p.read_bytes()
    for mode in stage.MODES:
        body[f"rtl/{mode}/core.v"] = stage.rtl(mode).encode()
    # Resolve human-readable template text without touching the registered RTL.
    interface = "asic/carrytile/interface.md"
    manual = body[interface].decode()
    require(manual.count("ORDERED_LANES") == 1, "lane template changed")
    body[interface] = manual.replace(
        "ORDERED_LANES", "listed in the table below"
    ).encode()
    rows = [
        "",
        "## Read order",
        "",
        "| Image | First word | Second word |",
        "|---|---|---|",
    ]
    for mode in stage.MODES:
        a, b = [("Direct", "Neural", "Skip 8")[i] for i in stage.methods(mode)]
        rows.append(f"| {mode} | {a} | {b} |")
    body[interface] += ("\n".join(rows) + "\n").encode()
    github = "https://github.com/nazeeh111/Silicon-Verdict/tree/main/"
    sheet = "paper/arxiv-fields.md"
    body[sheet] = (
        body[sheet]
        .decode()
        .replace(
            "Run `python3 -B paper/fields.py`",
            "From the full repository, run `python3 -B paper/fields.py`",
        )
        .replace("(README.md)", "(" + github + "paper/)")
    ).encode()
    body["bench/carrytile/README.md"] = (
        "# Read the stopped scans\n\nFrom the extracted root run `python3 -IB run.py --example 253`. "
        "See the [offline instructions](../../README.md) and the [source study]("
        + github
        + "bench/carrytile/).\n"
    ).encode()
    for key in ("run.py", "README.md"):
        body[key] = (ROOT / "scripts/one_tile" / key).read_bytes()
    # Preserve the executable viewer. Repair the two links to neighboring
    # experiments and keep the PDF in the same download as the viewer.
    page = "docs/one-tile/index.html"
    html = body[page].decode()
    for old, new in (
        ("../index.html", ONLINE),
        ("../carryspan/index.html", ONLINE + "carryspan/"),
        (
            "https://github.com/nazeeh111/Silicon-Verdict/blob/main/output/pdf/silicon-verdict.pdf",
            "../../output/pdf/silicon-verdict.pdf",
        ),
    ):
        token = f'href="{old}"'
        require(html.count(token) == 1, "viewer navigation changed")
        html = html.replace(token, f'href="{new}"')
    body[page] = html.encode()
    for viewer in ("bit-lab", "sparse"):
        page = f"docs/{viewer}/index.html"
        html = body[page].decode()
        require(html.count('href="../index.html"') == 1, viewer + " navigation changed")
        body[page] = html.replace('href="../index.html"', f'href="{ONLINE}"').encode()
    body["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(b).hexdigest()}  {k}\n" for k, b in sorted(body.items())
    ).encode("ascii")
    return {PREFIX + k: v for k, v in body.items()}


def extract(contents, folder, expected):
    """Accept only the exact files generated locally. Never execute a downloaded ZIP."""
    with zipfile.ZipFile(io.BytesIO(contents)) as z:
        require(z.namelist() == sorted(expected), "different entries or order")
        for name, want in expected.items():
            meta = z.getinfo(name)
            require(
                meta.file_size == len(want) and z.read(meta) == want,
                "changed kit entry " + name,
            )
            dest = folder / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            with dest.open("xb") as f:
                f.write(want)
    return folder / PREFIX


def exercise(contents, expected, *, rtl=None, rebuild=None, viewer=False):
    with tempfile.TemporaryDirectory() as path:
        folder = Path(path)
        root = extract(contents, folder, expected)

        def run(*args):
            subprocess.run(
                [sys.executable, "-IB", "run.py", *args],
                check=True,
                cwd=root,
                timeout=10800,
            )

        run("--inventory")
        run("--example", "253")
        run("--capture")
        run()
        if viewer:
            for suite in ("one-tile", "bit-lab", "sparse"):
                subprocess.run(
                    ["node", f"test/{suite}.cjs"], check=True, cwd=root, timeout=300
                )
        if rtl:
            run("--rtl", rtl)
        if rebuild:
            run("--rebuild", rebuild)
        actual = {
            x.relative_to(folder).as_posix(): x.read_bytes()
            for x in folder.rglob("*")
            if x.is_file()
        }
        require(expected == actual, "replay changed the extracted files")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    target = cli.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path, help="new archive path")
    target.add_argument(
        "--check",
        type=Path,
        nargs="?",
        const=TARGET,
        help="check the released copy or a local ZIP",
    )
    cli.add_argument(
        "--exercise", action="store_true", help="run from a clean temporary extraction"
    )
    cli.add_argument(
        "--viewer", action="store_true", help="include the Node viewer tests"
    )
    cli.add_argument(
        "--rtl", choices=(*stage.MODES, "all"), help="include Icarus Verilog"
    )
    cli.add_argument(
        "--rebuild",
        choices=(*stage.MODES, "all"),
        help="include FPGA synthesis and route",
    )
    args = cli.parse_args()
    expected = projection()
    data = archive(expected)
    print(
        "One-tile kit",
        len(expected),
        "members",
        len(data),
        "bytes",
        hashlib.sha256(data).hexdigest(),
        flush=True,
    )
    if args.check:
        compare(args.check, data)
    if args.exercise or args.viewer or args.rtl or args.rebuild:
        exercise(data, expected, rtl=args.rtl, rebuild=args.rebuild, viewer=args.viewer)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("xb") as f:
            f.write(data)
        compare(args.out, data)
    print("One-tile ZIP verified. No device access.")


if __name__ == "__main__":
    main()
