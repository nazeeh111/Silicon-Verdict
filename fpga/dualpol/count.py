"""Score one-clock and paired-trial E-series port observations from saved bits."""

import argparse
import json
import zlib
from collections import Counter
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import endpoints, replay
from . import protocol as wire

HOME = Path(__file__).resolve().parent
ARCHIVE = HOME / "edges"
BRANCHES = ("original", "selected", "bypass")
FREEZE = "f6e5d5abb2009da4d580a04ca1f2e7b22d1ce850"
PLAN = "30fdad95fc153b51f3385713e27ccd6e619b8341e446c82f06fe2e9eeff83ad1"


def decode(file):
    decompressor = zlib.decompressobj()
    raw = decompressor.decompress(file.read_bytes(), 20_000_000)
    require(decompressor.eof and not decompressor.unused_data, "gate record boundary")
    entry = json.loads(raw)
    require(formatted(entry) == raw, "noncanonical gate record")
    return entry


def levels(data, spec):
    """A simulator prints the highest port number first in each half."""
    names = data["ports"]
    n = len(names)
    active = data["samples"][spec["active"]]
    held = data["samples"][spec["held"]]

    def read(row):
        return dict(zip(names, map(int, reversed(row)), strict=True))

    return read(active[:n]), read(active[n:]), read(held[n:])


def trace(spec, before, after):
    edges = spec["path"]
    side = spec["side"]
    wrong = [name for name, c in edges if (before[name], after[name]) != (c, 1 - c)]
    moved = [name for name in side if before[name] != after[name]]
    return {
        "all_edges": not wrong,
        "strict": not wrong and not moved,
        "wrong_pins": len(wrong),
        "first_wrong": wrong[0] if wrong else None,
        "moving_side_inputs": moved,
    }


def verify_banks(mode, data, frames):
    banks = data["banks"]
    samples = data["samples"]
    pins = data["ports"]
    require(
        data["layout"] == mode
        and data["evidence"] == "asic_gate_simulation"
        and data["physical"] is data["approved"] is data["delay_annotation"] is False
        and data["freeze"] == FREEZE
        and data["plan"] == PLAN
        and digest((HOME / "internal.md").read_bytes()) == PLAN,
        "wrong protocol or evidence",
    )
    require(
        len(samples) == len(banks) == 2415
        and len(frames) == 2409
        and pins == sorted(set(pins))
        and len(pins) > 250
        and all(
            len(raw) == 2 * len(pins) and not set(raw) - {"0", "1"} for raw in samples
        ),
        "incomplete or nonbinary data",
    )
    require(
        banks[:2409] == [response[38:76] for _, response in frames], "FPGA difference"
    )
    for i in range(6):
        # The extra unselected control differs from the original shot in
        # setting bit 6. Its bank can be read from the selected hold shot,
        # after clearing only the selector bits at address 15 hexadecimal.
        raw = bytearray.fromhex(banks[7 + 5 * i + 2])
        raw[13] &= ~48
        require(banks[2409 + i] == raw.hex(), "wrong additional hold response")


def score(mode, data, frames):
    verify_banks(mode, data, frames)
    rows = []
    require(len(data["paths"]) == 36, "path count")
    for j, (info, shots) in enumerate(endpoints.schedule(mode)):
        i = 7 + 5 * j
        for k, command in enumerate(shots):
            tx = bytes.fromhex(frames[i + k][0])
            require(tx == wire.request(mode, i + k, *command), "wrong endpoint command")
        for b, branch in enumerate(BRANCHES):
            active, held = ((i, 2409 + j), (i + 1, i + 2), (i + 3, i + 4))[b]
            for lane, (period, bit, preload) in enumerate(info["peaks"]):
                spec = data["paths"][6 * j + 2 * b + lane]
                sign = info["carry"]
                polarity = (
                    preload if branch != "bypass" or mode.endswith("-matched") else sign
                )
                expected = {
                    "branch": branch,
                    "corner": info["corner"],
                    "lane": lane,
                    "bit": bit,
                    "preload": preload,
                    "initial": polarity,
                    "carry": sign,
                    "active": active,
                    "held": held,
                    "peak_fs": period,
                    "view": "bypass-" + str(info["selector"])
                    if b == 2
                    else "arithmetic-0",
                }
                path = spec["path"]
                require(
                    all(spec[k] == v for k, v in expected.items())
                    and len(path) >= 4
                    and len(path) % 2 == 0
                    and path[0] == [spec["source"], sign]
                    and path[-1] == [spec["target"], polarity]
                    and all(d in (0, 1) for _, d in path)
                    and len({n for n, _ in path}) == len(path)
                    and spec["side"] == sorted(set(spec["side"])),
                    "changed query or port list",
                )
                early, late, fixed = levels(data, spec)
                src = spec["source"]
                require(
                    (early[src], late[src], fixed[src]) == (sign, 1 - sign, sign),
                    "missing launch or incorrect held trial",
                )
                dest = spec["target"]

                def bank(index, pos=4 * lane + bit // 8, offset=bit % 8):
                    return (bytes.fromhex(data["banks"][index])[pos] >> offset) & 1

                require(
                    late[dest] == bank(active) and fixed[dest] == bank(held),
                    "D pin disagrees with captured bank",
                )
                rows.append(
                    {
                        "mode": mode,
                        **expected,
                        "split": bool(info["different_bits"]),
                        "target_match": (late[dest], fixed[dest])
                        == (1 - preload, preload),
                        "single": trace(spec, early, late),
                        "paired": trace(spec, fixed, late),
                        "before": early[dest],
                        "active_value": late[dest],
                        "held_value": fixed[dest],
                    }
                )
    return rows


def summarize(rows):
    counts = Counter()
    for i in range(0, len(rows), 2):
        a, b = rows[i : i + 2]
        require(
            (a["lane"], b["lane"]) == (0, 1)
            and all(
                a[k] == b[k]
                for k in ("mode", "carry", "branch", "corner", "active", "split")
            ),
            "mispaired lanes",
        )
        match = a["target_match"] and b["target_match"]
        peak = a["branch"]
        for group in (
            "all",
            "split" if a["split"] else "shared",
            "tagged" if a["mode"].endswith("-tagged") else "matched",
        ):
            key = group + "/" + peak + "/"
            counts[key + "cases"] += 1
            counts[key + "target"] += int(match)
            for scope in ("single", "paired"):
                counts[key + scope + "_edges"] += int(
                    a[scope]["all_edges"] and b[scope]["all_edges"]
                )
                counts[key + scope + "_strict"] += int(
                    a[scope]["strict"] and b[scope]["strict"]
                )
            counts[key + "overstates_strict"] += int(
                a["paired"]["strict"]
                and b["paired"]["strict"]
                and not (a["single"]["strict"] and b["single"]["strict"])
            )
    return dict(sorted(counts.items()))


def compare(root, mode, full=False):
    path = root / mode / "ports.json.z"
    data = decode(path)
    if full:
        from . import probes

        expected, *_ = probes.prepare(mode)
        require(
            {k: v for k, v in data.items() if k not in ("banks", "samples")}
            == expected,
            "changed paths, circuit, commands or probes",
        )
    _, frames = replay.audit(mode, replay.material(mode))
    values = score(mode, data, frames["sessions"])
    return {"record": digest(formatted(data)), "results": values}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ARCHIVE)
    parser.add_argument("--mode", choices=(*wire.LAYOUTS, "all"), default="all")
    parser.add_argument("--full", action="store_true")
    opt = parser.parse_args()
    results = []
    for key in wire.LAYOUTS if opt.mode == "all" else [opt.mode]:
        item = compare(opt.root, key, opt.full)
        print(key, item["record"], flush=True)
        results.extend(item["results"])
    for name, count in summarize(results).items():
        if name.startswith("all/"):
            print(name, count)
