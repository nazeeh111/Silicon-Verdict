"""Run the same low-rate program against both generated mixed RTL assignments."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from . import program
from . import verify as v

LIB = {
    "sg13cmos5l_udp.v": "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055",
    "sg13cmos5l_stdcell.v": "485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735",
}
GATE = {
    "mixed": "93416c34096eba45d1055cf5aa3adf7f0534cbf740e3b5f8f99235852da389e2",
    "swapped": "a5a1c0b1be9aa5ae72fc20291fdce2319eb97cc417d2a203d0235d994d4585c1",
}


def bind(folder, mode, kind):
    from manufacturing.toggles.shift import geometry

    selected, _, files = geometry.bare(mode)
    for name, digest in LIB.items():
        data = files["models/" + name]
        v.require(v.digest(data) == digest, "different cell model")
        (folder / name).write_bytes(data)
    rtl = program.layout(mode)
    if kind == "gates":
        rtl = selected[geometry.GATES]
        v.require(v.digest(rtl) == GATE[mode], "changed gate netlist")
    return rtl


def run(folder, mode, kind, words, counts):
    folder.mkdir(parents=True, exist_ok=False)
    commands, expected, receipt = program.transcript(words, counts)
    rtl = bind(folder, mode, kind)
    bench = (v.HERE / "scan.sv").read_bytes()
    (folder / "device.v").write_bytes(rtl)
    (folder / "scan.sv").write_bytes(bench)
    (folder / "commands.bin").write_bytes(commands)
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "scan_cycle",
            "-o",
            "check",
            *LIB,
            "device.v",
            "scan.sv",
        ],
        cwd=folder,
        check=True,
        timeout=600,
    )
    failures = []
    for fault in (1, 2, 3, 4, 0):
        args = [
            "vvp",
            "check",
            f"+words={len(words)}",
            f"+edges={receipt['edges']}",
            f"+fault={fault}",
        ]
        task = subprocess.run(
            args,
            check=False,
            cwd=folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=25200,
        )
        log = task.stdout.decode(errors="replace")
        (folder / f"fault-{fault}.log").write_text(log)
        print(
            mode, log.splitlines()[0] if log else "empty simulator output", flush=True
        )
        if fault:
            match = re.search(
                r"MISMATCH fault=(\d+) planted=1 read=(\d+) slot=(\d+) expected=([0-9a-f]{2}) observed=([0-9a-f]{2})",
                log,
            )
            v.require(
                task.returncode != 0
                and match
                and int(match[1]) == fault
                and int(match[3]) == int(match[2]) % 16
                and match[4] != match[5],
                "fault missed " + log[-360:],
            )
            failures.append(match[0])
        else:
            v.require(
                task.returncode == 0
                and f"PASS launches={len(words)} edges={receipt['edges']} reads={len(expected)} actions={receipt['records']}"
                in log,
                "incomplete test " + log[-450:],
            )
    found = (folder / "observed.bin").read_bytes()
    v.require(found == expected, "wrong stopped bytes")
    v.require(program.readback_verdict(commands, found) == len(expected), "reply count")
    return {
        **receipt,
        "assignment": mode,
        "implementation": kind,
        "chip_sha256": v.digest(rtl),
        "models": LIB,
        "bench_sha256": v.digest(bench),
        "injected": failures,
        "readback": v.digest(found),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=tuple(program.SOURCE))
    cli.add_argument("folder", type=Path)
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--kind", choices=("rtl", "gates"), default="rtl")
    cli.add_argument(
        "--attest",
        action="store_true",
        help="emit a clean-run summary for a fresh comparison",
    )
    args = cli.parse_args()
    words, doc = v.audit()
    counts = doc["uniform"]
    if args.smoke:
        v.require(not args.record and not args.attest, "cannot publish smoke result")
        words = words[:64]
        writes = sum(
            3 - v.score(v.post(i), j)
            for i, j in zip(words, words[1:] + words[:1], strict=True)
        )
        counts = v.total_edges(writes, len(words))
    result = run(args.folder, args.mode, args.kind, words, counts)
    if not args.smoke:
        v.require(
            v.package(
                {
                    k: result[k]
                    for k in result
                    if k
                    not in (
                        "assignment",
                        "implementation",
                        "chip_sha256",
                        "models",
                        "bench_sha256",
                        "injected",
                        "readback",
                    )
                }
            )
            == (v.HERE / "uniform.json").read_bytes(),
            "different program",
        )
    body = v.package(result)
    (args.folder / "run.json").write_bytes(body)
    print(
        "simulated", args.mode, v.digest(body), result["readback"], "HOLD", flush=True
    )
    if not args.smoke:
        path = v.HERE / (args.mode + "-" + args.kind + ".json")
        if args.record:
            with path.open("xb") as f:
                f.write(body)
        if not args.attest or path.exists():
            v.require(path.read_bytes() == body, "different simulator receipt")
        if args.attest:
            print(
                "::notice title=Stopped mixed cycle::"
                + json.dumps(result, sort_keys=True, separators=(",", ":"))
            )


if __name__ == "__main__":
    main()
