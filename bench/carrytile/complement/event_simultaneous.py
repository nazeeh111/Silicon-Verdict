"""Cross-check the simultaneous schedules in an event-driven simulator.

Loads only data commands and which two register outputs to override.
The expected scans and path values stay outside of the Verilog process.
"""

import argparse
import json
import os
import re
import subprocess
import zlib
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from bench.carrytile import simulate
from bench.carrytile.targets.drive import registers, terminals
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import archive, routes, vectors
from . import read_simultaneous as scalar
from . import simultaneous_bus as bus
from .simultaneous_packed import transfer_net

HERE = Path(__file__).resolve().parent


def port_list(names):
    result = [f"wire [{len(names) - 1}:0] observed;"]
    for j, name in enumerate(names):
        require(re.fullmatch(r"[A-Za-z_]\w*/[A-Za-z_]\w*", name), "unexpected port")
        result.append(f"assign observed[{j}] = dut.{name.replace('/', '.')};")
    return ("\n".join(result) + "\n").encode()


@lru_cache(1)
def requests(only_row):
    menus = bus.load()
    streams = json.loads((bus.ROOT / "simultaneous_bus.json").read_bytes())
    commands = []
    responses = []
    offsets = []
    active = defaultdict(list)
    absolute = 0
    for label in scalar.ORDER:
        bank = menus["representatives"][label]
        steps = bytearray()
        begin = len(commands)
        for row, q, a in scalar.cases(bank):
            if only_row is not None and row != only_row:
                absolute += 8
                continue
            config = {"rows": {row: {"q": q, "a": a}}}
            for i in range(8 * row, 8 * row + 8):
                sequence = vectors.program(config, i, False)
                pre, post, _ = vectors.oracle(i, sequence)
                steps.extend(
                    "".join(step.encode() for step in sequence).encode("ascii")
                )
                if i % 2:
                    active[label, i].append(
                        (len(commands), vectors.scans(pre) + vectors.scans(post))
                    )
                commands.append(
                    bytes(k for s in sequence[3:14] for k in (s.op, s.data))
                )
                responses.append(vectors.scans(pre) + vectors.scans(post))
                offsets.append(absolute)
                absolute += 1
        if only_row is None:
            record = streams[label]
            require(
                record["steps_sha256"] == digest(steps)
                and record["expected_sha256"] == digest(b"".join(responses[begin:]))
                and record["transactions"] == len(commands) - begin,
                "different nominal tests",
            )
    require(
        absolute == 13648 and len(set(offsets)) == len(commands), "command alignment"
    )
    return commands, responses, offsets, active


def experiment(links, declared, only_row):
    loads, scans, offsets, active = requests(only_row)
    faults = defaultdict(Counter)
    for name in scalar.ORDER:
        unique = Counter()
        for row, c, x, y in links:
            if x is None or y is None or (only_row is not None and row != only_row):
                continue
            for addr in (1, 3):
                hit = bus.first_hit(active[name, 8 * row + 4 * c + addr], x, y)
                if hit == "miss":
                    continue
                unique[hit, x, 32 + y] += 1
        if only_row is None:
            expected = declared[name]
            require(
                expected["selected"] == sum(unique.values())
                and expected["distinct_within_menu"] == len(unique),
                "selection counts",
            )
        for (i, x, y), count in unique.items():
            faults[i][x, y] += count
    lines = []
    wanted = bytearray()
    total = 0
    for i, (program, response) in enumerate(zip(loads, scans, strict=True)):
        row = faults.get(i, {})
        require(len(program) == 22 and len(row) <= 3, "test dimensions")
        lines.append(f"{i} {program.hex()} {len(row)}\n")
        pre, post = response[:27], response[54:81]
        for (x, y), weight in sorted(row.items()):
            lines.append(f"{x} {y} {weight}\n")
            total += weight
            forced = bytearray(post)
            for z in (x, y):
                b, bit = divmod(z, 8)
                mask = 1 << bit
                require((pre[b] ^ post[b]) & mask, "unchanging proposal")
                forced[b] ^= mask
            wanted.extend(vectors.scans(bytes(forced)) + vectors.scans(post))
    return "".join(lines).encode(), b"".join(scans), bytes(wanted), offsets, total


def evaluate(path, net, names, prepared):
    program, normal, forced, index, views = prepared
    count = len(index)
    pairs = len(forced) // 108
    files, meta = simulate.sources(
        "routed",
        net,
        {
            "stopped.sv": (HERE / "simultaneous.sv").read_bytes(),
            "program.txt": program,
            "terminals.vh": terminals(registers(net)),
            "pins.vh": port_list(names),
        },
    )
    command = meta["compile"]
    command[command.index(f"-DSTEPS={simulate.STEPS}")] = f"-DCOUNT={count}"
    for name, value in files.items():
        simulate.save(path / name, value)
    for phase in ("compile", "run"):
        proc = subprocess.run(
            meta[phase],
            cwd=path,
            env={**os.environ, "TMPDIR": "."},
            capture_output=True,
            timeout=14400,
            check=False,
        )
        require(
            proc.returncode == 0,
            f"{phase} failed {(proc.stdout + proc.stderr)[-1000:]!r}",
        )
        if phase == "run":
            summary = f"PASS {count} commands {16 * count} edges {pairs} pairs {views} views {108 * (count + pairs)} bytes"
            require(
                proc.stdout.decode().splitlines().count(summary) == 1,
                "incomplete simulation",
            )
    require(
        all(v == (path / n).read_bytes() for n, v in files.items()),
        "simulator modified inputs",
    )
    observed = {
        n: (path / n).read_bytes() for n in ("normal.bin", "faults.bin", "pins.hex")
    }
    require(observed["normal.bin"] == normal, "nominal mismatch")
    require(observed["faults.bin"] == forced, "retention or release mismatch")
    return observed, {
        "unique_overrides": pairs,
        "views": views,
        "commands": count,
        "normal_bytes": len(normal),
        "fault_bytes": len(forced),
        "stimuli": digest(program),
        "sources": meta["sha256"],
        "compile": command,
        "run": meta["run"],
    }


def check_probes(group, mode, width, lines, indices):
    records = bus.ROOT / "simultaneous"
    raw = zlib.decompress((records / (group + "-" + mode + ".z")).read_bytes())
    spec = json.loads((records / "pins.json").read_bytes())[group + "/" + mode]
    require(
        len(raw) == spec["bytes"]
        and digest(raw) == spec["sha256"]
        and width == spec["width"],
        "pin source",
    )
    all_pins = scalar.transpose(raw, width, 13648)
    samples = lines.decode("ascii").splitlines()
    require(len(samples) == len(indices), "sample count")
    for s, k in zip(samples, indices, strict=True):
        require(
            s == f"{all_pins[k]:0{(width + 3) // 4}x}",
            f"pin difference {group} {mode} {k}",
        )
    return len(samples) * width


def run(args):
    verify(args.fetch)
    links, layouts, _ = scalar.load()
    if args.layout:
        require(args.layout in layouts, "unknown layout")
    args.out.mkdir(exist_ok=False, parents=True)
    version = subprocess.run(["vvp", "-V"], check=True, text=True, capture_output=True)
    simulator = (version.stdout + version.stderr).splitlines()[0]
    for group, modes in routes.GROUPS.items():
        chosen = [m for m in modes if args.layout in (None, group + "/" + m)]
        if not chosen:
            continue
        items = archive.read(group)
        for mode in chosen:
            key = group + "/" + mode
            print("loaded", key, "row", args.row, flush=True)
            record = layouts[key]
            inputs = experiment(links[group, mode], record["injections"], args.row)
            if group == "transfer" and args.transfer_root:
                net = transfer_net(args.transfer_root, mode)
            else:
                net = routes.source(group, mode, args.fetch)
            basis = (
                routes.earlier(mode)
                if group == "six"
                else json.loads(items[mode + "-basis.json"])
            )
            require(
                digest(net) == record["net"]
                and digest(formatted(basis)) == record["basis"],
                "gate identity",
            )
            names = basis["names"]
            with TemporaryDirectory(dir=args.out, ignore_cleanup_errors=True) as tmp:
                observed, stats = evaluate(Path(tmp), net, names, inputs)
            stats["probe_bits"] = check_probes(
                group, mode, len(names), observed["pins.hex"], inputs[3]
            )
            stats.update(
                group=group,
                mode=mode,
                net=digest(net),
                method="icarus-functional",
                approved=False,
                decision="HOLD",
                physical=False,
                row=args.row,
                simulator=simulator,
            )
            stats["returned"] = {n: digest(v) for n, v in observed.items()}
            destination = args.out / key
            destination.mkdir(parents=True, exist_ok=False)
            for n, v in observed.items():
                simulate.save(destination / (n + ".z"), zlib.compress(v, 6))
                require(
                    zlib.decompress((destination / (n + ".z")).read_bytes()) == v,
                    "compression",
                )
            simulate.save(destination / "record.json", formatted(stats))
            print(
                "verified",
                key,
                stats["commands"],
                "commands",
                stats["unique_overrides"],
                "overrides",
                stats["probe_bits"],
                "pin values",
                flush=True,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--layout", help="one layout key such as transfer/carrybase")
    p.add_argument(
        "--row", type=int, choices=range(99), metavar="0..98", help="smoke test only"
    )
    p.add_argument("--transfer-root", type=Path)
    run(p.parse_args())
