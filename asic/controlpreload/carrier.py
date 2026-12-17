"""Rehearse private writes on two hypothetical branches of the digital 27a carrier."""

import argparse
import json
import subprocess
from pathlib import Path

from bench.fourway import catalog
from bench.model import digest, require, sha
from characterization.shuttle27 import assemble, simulation
from firmware import fourway, one_tile
from manufacturing.records import formatted

from . import bus, graph

HOME = Path(__file__).resolve().parent
PROOF = HOME / "records/proof.json"
OUTPUT = HOME / "records/carrier.json"
TRANSCRIPT = HOME / "records/carrier.txt"
POLICIES = ("private", "broadcast", "sham")
BROKEN = {"missed_write": 3, "wrong_arithmetic": 6}


def encode(mode, policy, a, b):
    require(policy in POLICIES, "unknown write policy")
    if policy != "sham":
        return bus.simulate_case(mode, policy, a, b)
    tx = fourway.packet(mode, 0, a, b, 2, 15, 3, b)
    driver = bus.Program(mode, "broadcast", a, b)
    driver.code = [(31, b), (19, b), (48, a)]
    outcome = one_tile.execute(driver, mode, tx, 80000, lambda *args: None)
    require(
        not outcome["mismatch"] and driver.burst and len(driver.reads) == 256,
        "matched write did not preserve the scan",
    )
    return driver


def scripts():
    proof = json.loads(PROOF.read_bytes())
    cases = proof["results"]["private/order"]["levels"]["robust"]["minimum"]
    require(proof["physical"] is False and len(set(cases)) == 5, "unrecognized test")
    expected = ["CENSUS 1024 320 704 1 1\n", "CONTROLS 256 256\n"]
    files = {}
    meta = {}
    for selected, mode in enumerate(assemble.NAMES):
        stream = []
        edges = count = 0
        for tag in cases:
            v = catalog.read()["vectors"][tag]
            runs = {p: encode(mode, p, v["a"], v["b"]) for p in POLICIES}
            require(
                runs["broadcast"].reads == runs["sham"].reads, "different sham result"
            )
            require(
                [
                    i % 16
                    for i, (a, b) in enumerate(
                        zip(runs["private"].reads, runs["sham"].reads, strict=True)
                    )
                    if a != b
                ]
                == [3] * 16,
                "changed registers outside monitor",
            )
            for unit in runs.values():
                for op, r, c, x, want in unit.actions:
                    stream.append(f"{count} {op} {r} {c} {x} {want}\n")
                    edges += 2 if op == 3 else int(op == 1)
                expected.append(f"SCAN {selected} {count} {bytes(unit.reads).hex()}\n")
                count += 1
        require(count == 15 and edges == 340, "wrong carrier command count")
        expected.append(
            f"DONE {selected} {count} {len(stream)} {count * 256} {edges}\n"
        )
        files[mode] = "".join(stream).encode()
        meta[mode] = {
            "packets": count,
            "reads": count * 256,
            "project_edges": edges,
            "actions": len(stream),
            "commands_sha256": digest(files[mode]),
        }
    expected.append("END OK\n")
    return files, "".join(expected).encode(), meta, cases


def reject(folder, kind, mode, commands, fault):
    target = folder / (mode + ".txt")
    target.write_bytes(bus.corrupted(commands, fault))
    try:
        run = subprocess.run(
            ["vvp", "-i", kind + ".vvp", "+skip_control"],
            cwd=folder,
            capture_output=True,
            check=False,
            timeout=1800,
        )
        raw = run.stdout + run.stderr
        (folder / f"{kind}-{mode}-{fault}.log").write_bytes(raw)
        require(
            run.returncode != 0
            and b"END OK" not in raw
            and f"byte mismatch test=0 address={BROKEN[fault]} ".encode() in raw,
            "wrong fault response",
        )
    finally:
        target.write_bytes(commands)


def check(folder=None, fetch=False, native=False):
    files, expected, inputs, cases = scripts()
    bench = simulation.i.HERE / "tb.sv"
    receipt = {
        "schema": "sv-monitor-carrier-1",
        "evidence": "digital_fixture",
        "physical": False,
        "approved": False,
        "assigned": False,
        "timing_model": False,
        "assembly_sha256": simulation.REG,
        "bench_sha256": sha(bench),
        "probe_sha256": digest(simulation.probe()),
        "proof_sha256": sha(PROOF),
        "keys": cases,
        "policies": list(POLICIES),
        "inputs": inputs,
        "readback_sha256": digest(expected),
        "negative_tests": [
            *simulation.FAULTS,
            *[m + "/" + k for m in graph.MODES for k in BROKEN],
        ],
        "versions": list(simulation.ROLE),
    }
    if folder is not None:
        assembly = assemble.assemble(folder, fetch, native)
        require(
            digest(formatted(assembly)) == simulation.REG == sha(assemble.REGISTRY),
            "different shuttle assignment",
        )
        (folder / "tb.sv").write_bytes(bench.read_bytes())
        (folder / "probe.svh").write_bytes(simulation.probe())
        for mode, script in files.items():
            (folder / (mode + ".txt")).write_bytes(script)
        for version in simulation.ROLE:
            simulation.compile_design(folder, version)
            print(version, "compiled", flush=True)
            for fault in simulation.FAULTS:
                simulation.execute(folder, version, expected, fault)
            for mode, commands in files.items():
                for fault in BROKEN:
                    reject(folder, version, mode, commands, fault)
            print(version, "rejected seven injected errors", flush=True)
            observed = simulation.execute(folder, version, expected)
            require(observed == receipt["readback_sha256"], "different pins")
            print(
                version,
                "verified 1024 selections and 7680 byte reads",
                observed,
                flush=True,
            )
    return formatted(receipt), expected


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", type=Path, help="new directory for Icarus")
    for name in ("record", "fetch", "native"):
        cli.add_argument("--" + name, action="store_true")
    opts = cli.parse_args()
    require(
        opts.run is not None or not any((opts.record, opts.fetch, opts.native)),
        "specify --run",
    )
    body, expected = check(opts.run, opts.fetch, opts.native)
    if opts.record:
        require(not TRANSCRIPT.exists() and not OUTPUT.exists(), "receipts exist")
        for dest, raw in ((TRANSCRIPT, expected), (OUTPUT, body)):
            with dest.open("xb") as out:
                out.write(raw)
    require(
        TRANSCRIPT.read_bytes() == expected and OUTPUT.read_bytes() == body,
        "different carrier bytes",
    )
    print(
        "Simulated" if opts.run else "Reconstructed",
        "two hypothetical selections",
        digest(body),
    )


if __name__ == "__main__":
    main()
