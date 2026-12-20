"""Generate and run a separate two-site Verilator model. No configuration writes."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from itertools import combinations
from pathlib import Path

from .. import sequential
from ..check import MODES, formatted, need, sha

HERE = Path(__file__).resolve().parent
PLAN = "1a255e57b912366fb8b26fde644fb2586ca9c5fbdbfa1a0996ef84086fba954d"
REVISION = "9f874d5b647a30cac3703ef157759d6b411a6636"
COUNT = 65536
WIDTH = 10
SIZE = WIDTH * COUNT
CASES = [*((i, 0) for i in range(43)), *combinations(range(1, 42), 2)]
VERSION = "Verilator 5.053 devel rev v5.052-586-g1838b6ed0 (mod)"
BUILD = [
    "verilator",
    "--cc",
    "--exe",
    "--build",
    "-j",
    "1",
    "--top-module",
    "sv_stopped",
    "--output-split",
    "8000",
    "--output-split-cfuncs",
    "400",
    "-CFLAGS",
    "-O2",
    "-Wno-fatal",
    "input.sv",
    "run.cc",
]
BASES = {
    "four": "1832c09980604b9ec1a3976223b1b422690fbcae4516f0ca91232ff63d7e2585",
    "exchange4": "b5bd8fb2078eb8ddd00132d7e9f5d708ef86764d819a79c5699594d8f2de05c5",
}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inputs(mode):
    need(mode in MODES and digest(HERE / "plan.md") == PLAN, "registration")
    src = HERE.parent
    need(
        digest(src / "sequential.py")
        == "aa8e45feeb89c1b6240547582c9a145fdf86f1ee3fa69076c784eb257d5bbcf5"
        and digest(src / "records" / mode / "post.v.gz") == BASES[mode],
        "source",
    )
    parent = sequential.bundle(mode)
    text = parent["input.sv"].decode("ascii")
    for before, after in (
        (", site, data_word,", ", site, second_site, data_word,"),
        ("input [5:0] site;", "input [5:0] site, second_site;"),
    ):
        need(text.count(before) == 1, "unexpected module header")
        text = text.replace(before, after)
    ids = []

    def extend(m):
        selector = int(m[1])
        ids.append(selector)
        return m[0] + " ^ (second_site == 6'd" + str(selector) + ")"

    text = re.sub(r"\(site == 6'd(\d+)\)", extend, text)
    need(sorted(ids) == list(range(1, 43)), "site numbering")
    return {
        "input.sv": text.encode("ascii"),
        "run.cc": (HERE / "capture.cc").read_bytes(),
        "sites.json": parent["sites.json"],
    }


def expected_log():
    return (
        "".join(f"COMPLETE {i} {a} {b} {SIZE}\n" for i, (a, b) in enumerate(CASES))
        + "CONTROL 1 2 SECOND DISABLED 655360\n"
    ).encode("ascii")


def hashes(data):
    return {k: sha(v) for k, v in data.items()}


def identity(mode, source, outputs, drivers):
    return {
        "version": VERSION,
        "plan": REVISION,
        "contract": PLAN,
        "mode": mode,
        "netlist_gzip": BASES[mode],
        "inputs": hashes(source),
        "compile": BUILD,
        "execution": ["./test"],
        "cases": len(CASES),
        "bytes": len(CASES) * SIZE,
        "pairs": 820,
        "outputs": outputs,
        "tools": drivers,
        "submitted": False,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def verify_files(mode, root, source, drivers):
    for k, data in source.items():
        need((root / k).read_bytes() == data, "changed simulator source")
    need((root / "run.log").read_bytes() == expected_log(), "ordering or truncation")
    need(
        (root / "samples.bin").stat().st_size == len(CASES) * SIZE
        and (root / "second-disabled.bin").stat().st_size == SIZE,
        "missing rows",
    )
    outputs = {
        k: digest(root / k)
        for k in ("samples.bin", "second-disabled.bin", "run.log", "compile.log")
    }
    return identity(mode, source, outputs, drivers)


def review(mode, root):
    raw = (root / "run.json").read_bytes()
    tools = json.loads(raw)["tools"]
    need(
        set(tools) == {"verilator", "compiled_test"}
        and all(re.fullmatch(r"[0-9a-f]{64}", v) for v in tools.values()),
        "tool identity",
    )
    record = verify_files(mode, root, inputs(mode), tools)
    need(formatted(record) == raw, "record disagreement")
    return record


def run(mode, root):
    files = inputs(mode)
    version = subprocess.check_output(["verilator", "--version"], text=True).strip()
    need(version == VERSION, "wrong simulator")
    root.mkdir(exist_ok=False, parents=True)
    for k, v in files.items():
        (root / k).write_bytes(v)
    print(mode, hashes(files), flush=True)
    with tempfile.TemporaryDirectory(
        prefix="two-sites-", ignore_cleanup_errors=True
    ) as work:
        scratch = Path(work)
        need(all(not c.isspace() for c in work), "space-free TMPDIR required")
        for name in ("input.sv", "run.cc"):
            (scratch / name).write_bytes(files[name])
        with (root / "compile.log").open("xb") as f:
            subprocess.run(
                BUILD,
                cwd=scratch,
                stdout=f,
                stderr=subprocess.STDOUT,
                env={**os.environ, "TMPDIR": work},
                timeout=10800,
                check=True,
            )
        image = scratch / "obj_dir/Vsv_stopped"
        drivers = {
            "verilator": digest(Path(shutil.which("verilator"))),
            "compiled_test": digest(image),
        }
        print(mode, "compiled", drivers, flush=True)
        tmp = root / "test"
        shutil.copy2(image, tmp)
        need(digest(tmp) == drivers["compiled_test"], "copied test image")
        with (root / "run.log").open("xb") as f:
            subprocess.run(
                ["./test"],
                cwd=root,
                stdout=f,
                stderr=subprocess.STDOUT,
                timeout=43200,
                check=True,
            )
        need(digest(tmp) == drivers["compiled_test"], "changed executable")
    record = verify_files(mode, root, files, drivers)
    (root / "run.json").write_bytes(formatted(record))
    return record


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--verify", action="store_true")
    opt = cli.parse_args()
    print(
        formatted((review if opt.verify else run)(opt.mode, opt.directory)).decode(),
        end="",
    )
