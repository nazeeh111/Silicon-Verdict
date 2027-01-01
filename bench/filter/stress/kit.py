"""Verify the release, inspect a decision or compare your own trusted Verilog."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "LICENSE").exists() else HERE.parents[2]
FOLDER = ROOT / "bench/filter/stress"
HOME = ROOT / "docs/margins/index.html"
MODES = ("prepare", "solve", "select", "audit", "check")
ENTRY = {
    "verify": "replay the published placement choices and both audits",
    "full": "also verify archived logic, the 315 earlier timing graphs and all controls",
    "inspect": "verify an explorer decision, with --input for a private table",
    "report": "turn a sealed local run into a portable report",
    "demo": "run the three flag designs through the FPGA toolchain",
    "solve": "verify trusted source files, run the queue and save a local report",
    "prepare": "prove and map only",
    "select": "continue a paused selection",
    "audit": "finish the deferred placements",
    "check": "check a private run without the FPGA tools",
}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def verify_files():
    manifest = ROOT / "SHA256SUMS"
    if ROOT != HERE:
        print(
            "Using the source tree. Distribution digest verification runs inside the kit.",
            flush=True,
        )
        return
    need(manifest.is_file() and not manifest.is_symlink(), "missing kit manifest")
    seen = set()
    for line in manifest.read_text("ascii").splitlines():
        code, name = line.split("  ", 1)
        part = PurePosixPath(name)
        need(
            not part.is_absolute()
            and ".." not in part.parts
            and "\\" not in name
            and str(part) == name
            and name not in seen,
            "invalid inventory",
        )
        seen.add(name)
        file = ROOT / name
        need(
            file.resolve().is_relative_to(ROOT)
            and not file.is_symlink()
            and file.is_file()
            and hashlib.sha256(file.read_bytes()).hexdigest() == code,
            "corrupt or missing " + name,
        )
    need(
        {"kit.py", "docs/margins/index.html", "bench/filter/stress/read_queue.py"}
        <= seen,
        "incomplete manifest",
    )
    print("Checked", len(seen), "file digests.", flush=True)


def call(name, *params):
    result = subprocess.run(
        [sys.executable, "-IB", FOLDER / name, *params], check=False
    )
    if result.returncode:
        raise SystemExit(result.returncode)


def report(where, audit, identity):
    sys.path[:0] = [str(FOLDER / "view"), str(FOLDER)]
    import examples
    import prepare

    data = examples.own(where, audit, identity)
    label = "audit" if audit else "selection"
    content = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    need("<" not in content and "&" not in content, "unsafe report")
    page = HOME.read_text("utf8")
    # The viewer otherwise has only public cases. A private local copy
    # starts at this run and keeps its comparison entirely on-device.
    pos = page.index('<script id="samples" type="application/json">') + len(
        '<script id="samples" type="application/json">'
    )
    end = page.index("</script>", pos)
    template = page[end:]
    need(template.count('main = "reserve-11-15"') == 1, "unexpected viewer")
    template = template.replace('main = "reserve-11-15"', 'main = "private"')
    dataset = '{"private":["Private","Local comparison",' + content + "]}"
    path = where / (label + ".html")
    prepare.seal(where / (label + ".json"), (content + "\n").encode("ascii"))
    prepare.seal(path, (page[:pos] + dataset + template).encode("utf8"))
    print("Open", path.resolve())
    print(
        "Local report only. The files contain design names, seeds and delay coefficients."
    )


def main():
    if len(sys.argv) == 1 or sys.argv[1] in ("-h", "--help"):
        print(__doc__, "\n\nUse python3 kit.py COMMAND [arguments]\n")
        for name, description in ENTRY.items():
            print("  " + name.ljust(10), description)
        print(
            "\nExamples\n  python3 kit.py verify\n  python3 kit.py demo work/flags\n  python3 kit.py solve work/mine Original.sv Candidate.sv"
        )
        return
    verify_files()
    action, *words = sys.argv[1:]
    need(action in ENTRY, "unknown command. Try --help")
    if action in ("verify", "full"):
        need(not words, "no extra options for verification")
        call("read_queue.py")
        call("read_queue.py", "--audit")
        call("check_scores.py")
        call("../rtl/readback.py", "--audit")
        call("view/examples.py")
        if action == "full":
            for path in (
                "../rtl/primitive.py",
                "../rtl/held.py",
                "../rtl/compare.py",
                "freeze_queue.py",
                "check_graph.py",
                "check_decisions.py",
                "ledger.py",
                "study.py",
                "score.py",
                "test_decision.py",
                "test_order.py",
                "../rtl/test_replay.py",
            ):
                call(path, *(["check"] if path.endswith("/held.py") else []))
        print("Verification complete. All placement results are model estimates.")
        return
    if action == "inspect":
        call("view/check_view.py", *words)
        return
    if action == "report":
        parser = argparse.ArgumentParser(prog="kit.py report")
        parser.add_argument("directory", type=Path)
        parser.add_argument("--audit", action="store_true")
        parser.add_argument("--expect")
        args = parser.parse_args(words)
        report(args.directory, args.audit, args.expect)
        return
    if action == "demo":
        need(words and not words[0].startswith("-"), "supply a fresh work directory")
        paths = [
            FOLDER.parent / "rtl" / "cases" / "mask" / (x + ".sv")
            for x in ("Loop", "Tree", "Packed")
        ]
        words = [words[0], *map(str, paths), *words[1:]]
        action = "solve"
    need(action in MODES, "unknown stage")
    if any(k in words for k in ("--help", "-h")):
        call("timing.py", action, "--help")
        return
    need(
        words and not words[0].startswith("-"),
        "use the experiment directory as the first argument",
    )
    call("timing.py", action, *words)
    if action in ("solve", "select", "audit"):
        if "--expect" in words:
            identity = words[words.index("--expect") + 1]
        else:
            identity = next((k[9:] for k in words if k.startswith("--expect=")), None)
        try:
            report(Path(words[0]), action == "audit", identity)
        except ValueError as error:
            print("Queue completed. Viewer unavailable.", error, file=sys.stderr)
            print(
                "The full decision is in the routes directory. Check with kit.py check before relying on it.",
                file=sys.stderr,
            )
            raise SystemExit(3) from error


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        IndexError,
        RecursionError,
    ) as error:
        sys.exit("HOLD. " + str(error))
