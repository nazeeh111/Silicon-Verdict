"""Observe both stopped banks and selected routed ports for the registered bit exchanges."""

import argparse
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory

from asic.carrytile import audit, delivery, direct, probe
from bench.carrytile import edges, read, simulate
from characterization.library import verify as verify_library
from firmware.carrytile import trials
from manufacturing.records import digest, formatted, require

from . import design, verify

PIN = "74654899cf96f01340c06454dbaa7e419aac8cf63d4c0655ef4986b6a94606a7"
TOTAL = 792


def population():
    design_set = design.load()
    require(digest(design.LOCK.read_bytes()) == PIN, "preload table changed")
    verify.audit(design_set)
    for index, t in enumerate(trials()):
        info = design_set["rows"][index // 8]["policies"]["coupled"]
        yield index, t, info["a"], info["q"]


def banks(index, a, q):
    """Replace the preload and A readback. Preserve the original arithmetic verdict."""
    initial = pack("<II8xI", q, q, a) + read.truth(index, "omitted")[20:]
    final = read.truth(index, "complete")
    post = final[:16] + pack("<I", a) + final[20:]
    four = post[:8] + post[16:25] + bytes([2, 0xD4])
    return initial + initial[::-1] + post + post[::-1], four


def patterns():
    steps = []
    scans = []
    commands = []
    expected = []
    scan = [f"2{addr:02x}00\n" for addr in range(27)]
    scan += scan[::-1]
    for i, t, a, q in population():
        writes = bytearray(t.writes())
        writes[1:16:2] = pack("<II", a, q)
        before_and_after, four = banks(i, a, q)
        steps.extend(["10000\n"] * 3)
        steps.extend(f"3{writes[j]:02x}{writes[j + 1]:02x}\n" for j in range(0, 22, 2))
        steps.extend(scan)
        steps.extend(["3c1ad\n"] * 2)
        steps.extend(scan)
        scans.append(before_and_after)
        commands.append(f"{i} 15 {writes.hex()} {four.hex()}\n")
        expected.append([i, four.hex()])
    require(
        len(steps) == TOTAL * 124
        and len(commands) == len(scans) == len(expected) == TOTAL,
        "complete cases",
    )
    return (
        "".join(steps).encode(),
        b"".join(scans),
        "".join(commands).encode(),
        expected,
    )


def run(out, fetch=False, only=None):
    verify_library(fetch)
    hexcode, scans, commands, expected = patterns()
    out.mkdir(parents=True, exist_ok=False)
    for group, modes in audit.PAIRS.items():
        if only and only not in modes:
            continue
        archived = direct.load(group)
        for mode in modes:
            if only and mode != only:
                continue
            old = archived[mode]
            test = probe.bench(old["names"])
            net = delivery.gates(mode, fetch)
            require(
                digest(net) == old["net"] and digest(test) == old["bench"],
                "different circuit or ports",
            )
            print(
                mode, "two edges, 27 addresses, stopped in both directions", flush=True
            )
            with TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as tmp:
                data, meta = edges.execute(
                    mode, net, Path(tmp), hexcode, 16 * TOTAL, len(scans)
                )
            simulate.save(out / (mode + ".bin"), data)
            print(mode, "four edges, original matched port bench", flush=True)
            with TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as tmp:
                values = probe.execute(Path(tmp), net, test, commands, expected)
            body = {
                "schema": "sv-exchanged-inputs-1",
                "mode": mode,
                "approved": False,
                "physical": False,
                "decision": "HOLD",
                "registration": design.REVISION,
                "plan": design.PLAN,
                "solution": PIN,
                "prior": digest(formatted(old)),
                "probe": digest(test),
                "commands": digest(commands),
                "steps": digest(hexcode),
                "net": digest(net),
                "scan": digest(data),
                "observer": meta,
                "pins": values["PORTS"],
                "banks": values["BANK"],
            }
            simulate.save(out / (mode + ".json"), formatted(body))
            require(scans == data, "new stopped words or controller fields differ")
            require(
                values["BANK"] == [v for _, v in expected], "new four-edge scan differs"
            )
            print(
                mode,
                len(data),
                "stopped bytes,",
                len(values["PORTS"]),
                "settled port vectors",
                flush=True,
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--out", type=Path, default=Path("build/carryline-reports"))
    cli.add_argument(
        "--mode", choices=tuple(m for pair in audit.PAIRS.values() for m in pair)
    )
    args = cli.parse_args()
    run(args.out, args.fetch, args.mode)
