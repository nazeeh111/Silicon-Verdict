"""Run one-tile reproductions in a verified extraction. No port or network access."""

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
MODES = tuple("carry" + w + x for x in ("tile", "race", "base") for w in ("", "flip"))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_tree(root):
    """Check local integrity. Verify the ZIP against the posted digest before running."""
    manifest = root / "SHA256SUMS"
    require(
        manifest.is_file() and not manifest.is_symlink(),
        "extract a complete one-tile kit first",
    )
    rows = manifest.read_text(encoding="ascii").splitlines()
    paths = []
    for row in rows:
        m = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.\-/]+)", row)
        require(m, "invalid manifest line")
        checksum, name = m.groups()
        path = PurePosixPath(name)
        require(
            not path.is_absolute() and ".." not in path.parts and str(path) == name,
            "unsafe member",
        )
        file = root
        for part in path.parts:
            file = file / part
            require(not file.is_symlink(), "linked member " + name)
        require(
            file.is_file() and sha(file.read_bytes()) == checksum,
            "missing or changed " + name,
        )
        paths.append(name)
    require(
        paths == sorted(set(paths)) and "run.py" in paths and "README.md" in paths,
        "manifest coverage",
    )
    # New code in an import directory can shadow a verified file. User logs
    # and local operating-system metadata need not be part of the checksum list.
    for file in root.rglob("*"):
        if file.suffix in (".py", ".pyc", ".so", ".pyd", ".pth"):
            require(
                file.relative_to(root).as_posix() in paths,
                "unexpected code " + file.name,
            )
    return len(paths)


def sources(mode, frames, summary):
    """Regenerate all seven source digests, including the uncompressed bus trace."""
    from firmware import tile_link as wire

    base = ROOT / "fpga" / "carrytile"
    clocks = []
    for tx, _ in frames["sessions"]:
        data = wire.bus(mode, bytes.fromhex(tx))
        clocks.extend([0, 0, 0])
        clocks.extend(
            0x10000 + int.from_bytes(data[j : j + 2], "big")
            for j in range(0, len(data), 2)
        )
        clocks.extend(0x10000 + (addr << 8) for addr in wire.READS)
    bench = (base / "bank_tb.sv").read_text(encoding="ascii")
    test = bench.replace("NCLOCKS", str(len(clocks))).replace(
        "NFRAMES", str(len(frames["sessions"]))
    )
    session = (base / "session.v").read_text(encoding="ascii")
    session = session.replace("DESIGN=8'hb0", f"DESIGN=8'h{wire.LAYOUTS[mode]:02x}")
    code = {
        "core.v": (ROOT / "rtl" / mode / "core.v").read_bytes(),
        "bank_tb.sv": test.encode("ascii"),
        "pins_tb.sv": (base / "pins_tb.sv").read_bytes(),
        "session.v": session.encode("ascii"),
        "bus.txt": "".join(f"{c:05x}\n" for c in clocks).encode("ascii"),
        "uart.v": (base.parent / "uart.v").read_bytes(),
        "offset.pcf": (base.parent / "offset/offset.pcf").read_bytes(),
    }
    require(
        {k: sha(v) for k, v in code.items()} == summary["sources"],
        "FPGA sources or clock order changed",
    )
    return code


def image(mode):
    from fpga.carrytile import published

    files = published.material(mode)
    summary = published.audit(mode, files)
    frames = json.loads(files["frames.json"])
    return files, frames, summary, sources(mode, frames, summary)


def fpga_rebuild(mode, *, full):
    """Use the original flow with fresh output and physically inert test inputs."""
    from firmware import tile_link as wire
    from fpga import serial_image

    files, frames, summary, code = image(mode)
    tx = [bytes.fromhex(p[0]) for p in frames["sessions"]]
    pins = [bytes.fromhex(p[0]) for p in frames["logic"][:-1]]

    def responses(layout, items):
        return [[q.hex(), wire.expected(layout, q).hex()] for q in items]

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        serial_image.build(
            mode=mode,
            folder=root,
            session_only=not full,
            family="carrytile",
            symbol="SV_CARRY_LOGIC",
            wire=wire,
            sources=lambda layout: code,
            requests=lambda layout: (tx, pins),
            responses=responses,
            session_controls=9,
        )
        if full:
            output = root / "offset-reports" / mode
            new = json.loads((output / "summary.json").read_bytes())
            require(
                (output / "frames.json").read_bytes() == files["frames.json"]
                and new["top"] == summary["top"]
                and new["sources"] == summary["sources"]
                and new["approved"] is new["device_tested"] is False,
                "different decoded image behavior",
            )
            print("Rebuilt", mode, "image SHA-256", new["files"]["controller.bin"])
            print(
                "Byte-identical to the archived Linux image:",
                (output / "controller.bin").read_bytes() == files["controller.bin"],
            )
        print("Checked FPGA logic", mode, len(tx), "sessions. No board accessed.")


def stopped_rebuild(mode):
    from bench.carrytile import proof
    from firmware import tile_capture

    reports = ROOT / "bench/carrytile/records"
    meta = json.loads((reports / (mode + ".json")).read_bytes())["views"]["alias"]
    files = {
        "stopped.sv": (reports.parent / "stopped.sv").read_bytes(),
        "chip.v": (ROOT / "rtl" / mode / "core.v").read_bytes(),
        "steps.hex": tile_capture.schedule(),
    }
    require(
        {k: sha(v) for k, v in files.items()} == meta["sha256"], "ASIC source inputs"
    )
    with TemporaryDirectory() as tmp:
        for k, v in files.items():
            (Path(tmp) / k).write_bytes(v)
        # The archive never supplies the command line to execute.
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "tb",
                "-DSTEPS=489456",
                "-DSV_CARRY_LOGIC",
                "-o",
                "sim.vvp",
                "chip.v",
                "stopped.sv",
            ],
            cwd=tmp,
            check=True,
            timeout=900,
        )
        result = subprocess.run(
            ["vvp", "sim.vvp"], cwd=tmp, check=True, capture_output=True, timeout=2700
        )
        observed = (Path(tmp) / "banks.bin").read_bytes()
        _, published = proof.check()
        require(
            result.stdout.splitlines().count(b"PASS pulses=61776 bytes=427680") == 1
            and observed == published,
            "different RTL scans",
        )
    print("Verified", mode, len(observed), "stopped read bytes on functional RTL.")


def capture():
    """Recompute the scan streams, voltage changes and plotted TeX values."""
    from bench.carrytile.targets import portable
    from paper import input_study, search_study

    portable.audit()
    search_study.write(ROOT / "paper")
    for name, value in input_study.products().items():
        require(
            (ROOT / "paper" / name).read_bytes() == value.encode("ascii"),
            "paper figure " + name,
        )
    print(
        "Rebuilt the paper tables, D-pin traces and isolated NOR plot from the compact data."
    )


def replay():
    from asic.carrytile import check_common, read_loads, read_pins
    from bench.carrytile import proof
    from fpga.carrytile import published

    records = ROOT / "asic/carrytile/records"
    check_common.audit(
        json.loads(gzip.decompress((records / "common-input.json.gz").read_bytes()))
    )
    findings = read_pins.analyze()
    require(
        (records / "pins/findings.json").read_bytes() == read_pins.encoded(findings),
        "pin recount",
    )
    print("Checked", findings["metrics"]["transactions"], "scheduled comparisons.")
    changes = read_loads.recover()["all"]
    print(
        "Opposite directions of passive load change",
        changes["counts"][0],
        "among",
        changes["count"],
        "wires.",
    )
    doc, _ = proof.check()
    print(
        "Stopped histories with correct words",
        {h: v["count"] for h, v in doc["arithmetic_matches"].items()},
    )
    print("Distinguishing byte pairs", doc["byte_test"]["working_pairs"])
    totals = published.verify_all()["models"]
    require(tuple(row["layout"] for row in totals) == MODES, "summary layout order")
    for mode in MODES:
        files = published.material(mode)
        sources(
            mode, json.loads(files["frames.json"]), json.loads(files["summary.json"])
        )
    print(
        "Verified",
        len(totals),
        "FPGA image sets and all source hashes,",
        sum(row["sessions"] for row in totals),
        "simulated sessions and",
        sum(row["cycles"] for row in totals),
        "bus cycles.",
    )
    capture()
    print("The measurements needed to evaluate these predictions are still pending.")


def example(index):
    from bench.carrytile import read
    from firmware import tile_capture as tile

    raw = gzip.decompress((ROOT / "bench/carrytile/records/banks.bin.gz").read_bytes())
    i = index
    print(f"Input {i}    lane 0   lane 1   ref  token extra status")
    for h in read.HISTORIES:
        sample = read.record(raw, i, h)
        _, bank = read.checked(sample, i, h)
        d = tile.inspect(bank)
        a, b = d["lane"]
        print(
            f"{h:12} {a:08X} {b:08X} {d['reference']:04X} {d['token']:02X}    {d['extra']:02X}    {d['status']:02X}"
        )
    print(
        "Read through the status and extra fields. State alone cannot count every clock edge."
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--example", type=int, choices=range(792), metavar="0..791")
    group.add_argument(
        "--rtl", choices=(*MODES, "all"), help="Icarus replay of the stopped ASIC RTL"
    )
    group.add_argument(
        "--sessions",
        choices=(*MODES, "all"),
        help="lint and simulate the FPGA controller",
    )
    group.add_argument(
        "--rebuild",
        choices=(*MODES, "all"),
        help="temporary FPGA place, route, bitstream and decoded UART",
    )
    group.add_argument(
        "--capture",
        action="store_true",
        help="check retained values, sampled voltages, search ledgers and paper data",
    )
    group.add_argument("--inventory", action="store_true")
    args = p.parse_args()
    print(
        "Verified",
        verify_tree(ROOT),
        "file digests. Functional and modeled evidence only.",
        flush=True,
    )
    if args.inventory:
        return
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))
    if args.capture:
        capture()
    elif args.example is not None:
        example(args.example)
    elif target := args.rtl or args.sessions or args.rebuild:
        for layout in MODES if target == "all" else (target,):
            if args.rtl:
                stopped_rebuild(layout)
            else:
                fpga_rebuild(layout, full=bool(args.rebuild))
    else:
        replay()


if __name__ == "__main__":
    main()
