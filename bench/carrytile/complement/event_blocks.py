"""Replay event tests in restartable, reset-isolated blocks.

The official full-run receipt remains the reference. Every stored block must
match its command range, local simulator version, source hashes, register
scans, and corresponding internal pin values before it can be reused.
"""

import argparse
import json
import os
import subprocess
import tempfile
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import check_event as check
from . import event_simultaneous as ev

STREAMS = ("normal.bin", "faults.bin", "pins.hex")


def split(prepared, size):
    """Rebase only the sequential command numbers consumed by the testbench."""
    program, normal, faults, indices, views = prepared
    require(size > 0 and len(normal) == 108 * len(indices), "invalid batch dimensions")
    lines = iter(program.splitlines())
    weight = consumed = 0
    for start in range(0, len(indices), size):
        stop = min(start + size, len(indices))
        src = bytearray()
        first, old_weight = consumed, weight
        for pos in range(start, stop):
            line = next(lines, b"")
            fields = line.split()
            require(
                len(fields) == 3 and fields[0] == str(pos).encode(),
                "missing or reordered command",
            )
            count = int(fields[2])
            require(0 <= count <= 3, "invalid override count")
            src.extend(
                str(pos - start).encode() + b" " + line.partition(b" ")[2] + b"\n"
            )
            for _ in range(count):
                detail = next(lines, b"")
                xyz = detail.split()
                require(
                    len(xyz) == 3 and xyz[2] in (b"1", b"2", b"3"), "missing override"
                )
                weight += int(xyz[2])
                consumed += 108
                src.extend(detail + b"\n")
        require(consumed <= len(faults), "truncated fault scan")
        yield (
            start,
            (
                bytes(src),
                normal[108 * start : 108 * stop],
                faults[first:consumed],
                indices[start:stop],
                weight - old_weight,
            ),
        )
    require(
        next(lines, None) is None and consumed == len(faults) and weight == views,
        "trailing or missing data",
    )


def publish(path, raw):
    """Install a finished result without replacing any prior file."""
    require(not path.is_symlink(), "unexpected output symlink")
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(raw)
            tmp.flush()
            os.fsync(tmp.fileno())
        try:
            os.link(tmp.name, path)
        finally:
            Path(tmp.name).unlink()
    require(path.read_bytes() == raw, "conflicting result " + path.name)


def unpack(blob, meta, expected):
    """Accept exactly one compressed record. Reject truncation and extra bytes."""
    header = formatted(meta)
    limit = len(header) + sum(map(len, expected))
    stream = zlib.decompressobj()
    data = stream.decompress(blob, limit + 1)
    require(
        stream.eof and not stream.unused_data and len(data) == limit,
        "invalid block size",
    )
    require(data.startswith(header), "different simulator, input or offset")
    begin = len(header)
    observed = []
    for key, reference in zip(STREAMS, expected, strict=True):
        end = begin + len(reference)
        part = data[begin:end]
        require(part == reference, "block mismatch " + key)
        observed.append(part)
        begin = end
    return observed


def identity(entry, version, start, args):
    program, normal, faults, indices, views = args
    commands = len(indices)
    require(indices == list(range(start, start + commands)), "nonconsecutive commands")
    flag = f"-DCOUNT={entry['commands']}"
    require(entry["compile"].count(flag) == 1, "reference command")
    return {
        "schema": "sv-event-block-1",
        "layout": entry["group"] + "/" + entry["mode"],
        "first": start,
        "commands": commands,
        "normal_bytes": len(normal),
        "fault_bytes": len(faults),
        "unique_overrides": len(faults) // 108,
        "views": views,
        "simulator": version,
        "sources": {**entry["sources"], "program.txt": digest(program)},
        "stimuli": digest(program),
        "compile": [
            f"-DCOUNT={commands}" if k == flag else k for k in entry["compile"]
        ],
        "run": entry["run"],
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def replay(folder, entry, version, prepared, pins, net, names, size, limit=None):
    key = entry["group"] + "/" + entry["mode"]
    require(
        digest(prepared[0]) == entry["stimuli"]
        and len(prepared[3]) == entry["commands"],
        "full stimulus",
    )
    pin_width = (len(names) + 3) // 4 + 1
    require(
        len(pins) == pin_width * entry["commands"]
        and digest(pins) == entry["returned"]["pins.hex"],
        "full pin reference",
    )
    blocks = folder / ("blocks-" + str(size))
    blocks.mkdir(parents=True, exist_ok=True)
    require(blocks.resolve() == blocks.absolute(), "unsafe checkpoint path")
    streams = [bytearray() for _ in STREAMS]
    ranges = []
    fresh = 0
    for start, part in split(prepared, size):
        spec = identity(entry, version, start, part)
        stop = start + spec["commands"]
        name = blocks / f"{start:05d}.z"
        require(not name.is_symlink(), "unexpected checkpoint symlink")
        expected = part[1], part[2], pins[start * pin_width : stop * pin_width]
        new = not name.exists()
        if new:
            if limit is not None and fresh >= limit:
                print("Partial replay only", key, "through", start - 1, flush=True)
                return False
            print("running", key, start, stop, flush=True)
            with tempfile.TemporaryDirectory(
                dir=blocks, ignore_cleanup_errors=True
            ) as tmp:
                actual, stats = ev.evaluate(Path(tmp), net, names, part)
            require(
                all(stats[k] == spec[k] for k in stats)
                and stats["sources"] == spec["sources"],
                "different gate build",
            )
            payload = zlib.compress(
                formatted(spec) + b"".join(actual[k] for k in STREAMS)
            )
            unpack(payload, spec, expected)
            publish(name, payload)
            fresh += 1
        raw = name.read_bytes()
        observed = unpack(raw, spec, expected)
        for store, value in zip(streams, observed, strict=True):
            store.extend(value)
        ranges.append(
            {
                "first": start,
                "stop": stop,
                "sha256": digest(raw),
                "input": spec["stimuli"],
                "views": part[4],
            }
        )
        print("simulated" if new else "rechecked", key, start, stop, flush=True)
    actual = {k: bytes(b) for k, b in zip(STREAMS, streams, strict=True)}
    hashes = {k: digest(v) for k, v in actual.items()}
    require(
        hashes == entry["returned"]
        and sum(r["views"] for r in ranges) == entry["views"],
        "incomplete replay",
    )
    for k, b in actual.items():
        publish(folder / (k + ".z"), zlib.compress(b, 6))
    # Do not attribute the remote monolithic compiler invocation to these blocks.
    receipt = {
        k: v
        for k, v in entry.items()
        if k not in ("compile", "run", "simulator", "sources", "returned", "method")
    }
    receipt.update(
        method="icarus-functional-blocks",
        simulator=version,
        returned=hashes,
        blocks=ranges,
        reference_sources=entry["sources"],
        block_size=size,
    )
    publish(folder / "record.json", formatted(receipt))
    return True


def run(opt):
    require(
        opt.size > 0 and (opt.limit is None or opt.limit > 0), "positive block count"
    )
    require(opt.layout or opt.limit is None, "a partial run requires one layout")
    records = check.source(json.loads(check.EVENTS.read_bytes()))
    require(not opt.layout or opt.layout in records, "unknown layout")
    ev.verify(opt.fetch)
    version = subprocess.run(["vvp", "-V"], check=True, capture_output=True, text=True)
    banner = (version.stdout + version.stderr).splitlines()[0]
    specs = json.loads((check.ROOT / "simultaneous/pins.json").read_bytes())
    links, layouts, _ = ev.scalar.load()
    opt.out.mkdir(exist_ok=True, parents=True)
    require(opt.out.resolve() == opt.out.absolute(), "nonlocal output path")
    for group, modes in ev.routes.GROUPS.items():
        for mode in modes:
            key = group + "/" + mode
            if opt.layout and key != opt.layout:
                continue
            folder = opt.out / key
            require(folder.resolve() == folder.absolute(), "nonlocal layout path")
            entry = records[key]
            ready = folder / "record.json"
            if (
                ready.is_file()
                and json.loads(ready.read_bytes()).get("method") == "icarus-functional"
            ):
                check.run(key, opt.out)
                continue
            layout = layouts[key]
            prepared = ev.experiment(links[group, mode], layout["injections"], None)
            if group == "transfer" and opt.transfer_root:
                net = ev.transfer_net(opt.transfer_root, mode)
            else:
                net = ev.routes.source(group, mode, opt.fetch)
            basis = (
                ev.routes.earlier(mode)
                if group == "six"
                else json.loads(ev.archive.read(group)[mode + "-basis.json"])
            )
            require(
                digest(net) == entry["net"] == layout["net"]
                and digest(formatted(basis)) == layout["basis"],
                "layout mismatch",
            )
            pins = check.pin_data(key, specs[key])
            if not replay(
                folder,
                entry,
                banner,
                prepared,
                pins,
                net,
                basis["names"],
                opt.size,
                opt.limit,
            ):
                return
            check.run(key, opt.out)
    if not opt.layout:
        check.run(folder=opt.out)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--layout")
    cli.add_argument(
        "--size", type=int, default=512, help="transactions per independent simulation"
    )
    cli.add_argument(
        "--limit", type=int, help="pause after this many new blocks on a single layout"
    )
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--transfer-root", type=Path)
    run(cli.parse_args())
