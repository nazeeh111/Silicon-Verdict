"""Publish actual stopped reads and all six D-pin voltage windows for the bit lab."""

import argparse
import json
import math
from itertools import pairwise
from pathlib import Path

from asic.recurrence import archives
from bench.carrytile import protocol
from characterization.transient import integrity, simulator
from characterization.transient.preload_exchange import (
    circuit,
    evidence,
    metric,
    monitor,
    panel,
    retained,
)
from manufacturing.records import digest, require

from . import archive, check, observe, search, stimulus

OUT = Path(__file__).resolve().parents[3] / "docs/bit-lab"
MODES = (
    "carrytile",
    "carryfliptile",
    "carryrace",
    "carryfliprace",
    "carrybase",
    "carryflipbase",
)
CORNERS = ("tt", "ff", "ss")
POLICIES = stimulus.POLICIES


def stable(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def encode(name, body):
    data = stable(body)
    require("<" not in data, "unsafe literal")
    return ("globalThis." + name + " = " + data + ";\n").encode("ascii")


def gate():
    receipt, saved = archive.contents()
    normal, injected = saved["normal.bin.gz"], saved["forced.bin.gz"]
    rows = {}
    paths, _ = check.read_paths()
    for i in search.ORDER:
        carry, length = i // 4 % 2, i // 8 % 33
        bits = sorted(set().union(*paths[carry, length]))
        rows[i] = {"bits": bits, "policies": {}}
    cursor = 0
    detected = []
    for pos, name in enumerate(POLICIES):
        hits = 0
        for i in search.ORDER:
            start = (792 * pos + i) * 108
            original = normal[start : start + 108]
            pre, post = original[:27], original[54:81]
            require(
                original == observe.both(pre) + observe.both(post), "normal scan order"
            )
            fields = {"before": pre.hex(), "after": post.hex(), "retained": []}
            for lane in range(2):
                bytes_seen = bytearray()
                for bit in rows[i]["bits"]:
                    section = injected[cursor : cursor + 108]
                    cursor += 108
                    register = lane * 32 + bit
                    hits += observe.force_one(section, pre, post, register)
                    addr = register // 8
                    # All other bytes, both directions and the whole recovery
                    # are equal to the ordinary post bank. Check losslessness.
                    value = section[addr]
                    witness = post[:addr] + bytes([value]) + post[addr + 1 :]
                    require(
                        observe.both(witness) + observe.both(post) == section,
                        "lost fault bytes",
                    )
                    bytes_seen.append(value)
                fields["retained"].append(bytes_seen.hex())
            rows[i]["policies"][name] = fields
        detected.append(hits)
    require(
        cursor == len(injected) and detected == [756, 718, 1240], "injection census"
    )
    views = []
    first = list(search.ORDER[:66])
    # The selected static path depends on class and carry. Confirm across families.
    for mode in MODES:
        layout = {
            "mode": mode,
            "methods": protocol.circuit(mode)["methods"],
            "targets": {},
        }
        for c in CORNERS:
            cases = protocol.estimates(mode, c, search.ORDER)["cases"]
            picks = [
                [lane["target_bits"] for lane in cases[str(i)]["lanes"]]
                for i in search.ORDER
            ]
            require(picks == picks[: len(first)] * 3, "family changed target")
            layout["targets"][c] = picks[: len(first)]
        views.append(layout)
    report = json.loads(search.REPORT.read_bytes())
    return {
        "source": receipt["pin"]["commit"],
        "run": receipt["pin"]["run"],
        "manifest": receipt["pin"]["manifest_sha256"],
        "raw": digest(injected),
        "frozen": stimulus.FROZEN,
        "physical": False,
        "word_table": check.WORDS,
        "choices": list(POLICIES),
        "rows": rows,
        "layouts": views,
        "counts": {
            k: [v["exposed_bits"], v["exposed_occurrences"], v["word_unchanged"]]
            for k, v in report["rules"].items()
            if k
            in (*POLICIES, "strict_protected", "modular_0", "swapped", "alternating")
        },
    }


def bank(mode, corner, fetch):
    result = {}
    for read, stage in (
        (evidence.load, evidence.STAGE),
        (monitor.load, retained.STAGE),
    ):
        rec = read(mode, corner)
        for name, file in archives.raw(rec["receipt"], stage, fetch).items():
            if name.endswith("-fine.json"):
                require(name not in result, "duplicate simulation")
                result[name] = json.loads(file)["observation"]
    require(len(result) == 6, "waveform coverage")
    return result


def samples(mode, corner, fetch=False, stored=None):
    """Read every saved fine-grid sample in a common window around each D edge."""
    views = panel.load(mode, corner)
    raw = bank(mode, corner, fetch) if stored is None else None
    summary = json.loads(panel.OUT.read_bytes())
    sources = {
        "base": evidence.load(mode, corner)["receipt"]["pin"]["commit"],
        "follow": monitor.ARCHIVES[mode + "-" + corner][1],
    }
    result = {}
    cases = {}
    volts = float(simulator.VIEWS[corner][0])
    for k in (31, 32):
        row = summary["endpoint_selection"][f"{mode}-{corner}-{k}"]
        fixed, current = row["fixed"], row["corner"]
        cases[str(k)] = {"fixed": fixed, "current": current, "score": row["static_fs"]}
        for policy in POLICIES:
            obs = views[k, policy, "fine"]
            printed = obs["printed_sha256"]
            if raw is not None:
                tag = f"operands-{mode}-{corner}-{k}-{policy}-fine"
                data = raw[integrity.PREFIX + tag + ".json"]
                raw_text = simulator.unpack(data["trace"])
                require(
                    digest(raw_text.encode()) == printed
                    and data["columns"] == metric.columns(),
                    "different printed waveform",
                )
                values = simulator.parse(raw_text, data["columns"])
            for j, pin in enumerate(circuit.BITS, start=2):
                key = f"{k}/{pin}/{policy}"
                point = obs["summary"]["endpoints"][str(pin)]
                trigger = obs["summary"]["trigger_fs"]
                delay = point["last_delay_fs"]
                if raw is None:
                    window = stored["series"][key]["samples"]
                else:
                    window = []
                    for v in values:
                        time = round(v[0] * 1e15) - trigger
                        if abs(time - delay) <= 142000:
                            window.append([time, round(v[j] * 1e6)])
                entry = {
                    "delay": delay,
                    "previous": views[k, policy, "coarse"]["summary"]["endpoints"][
                        str(pin)
                    ]["last_delay_fs"],
                    "bit": pin % 32,
                    "samples": window,
                    "bracket": [t - trigger for t in obs["brackets_fs"][str(pin)][-1]],
                    "fallback": bool(obs["solver_messages"]),
                    "printed": printed,
                }
                require(point["monotone_threshold"], "multiple crossings")
                verify_window(entry, round(volts * 500000))
                result[key] = entry
    return {
        "mode": mode,
        "corner": corner,
        "sources": sources,
        "cases": cases,
        "evidence": "simulated_branch_segment",
        "physical": False,
        "volts": volts,
        "temperature": simulator.VIEWS[corner][1],
        "series": result,
    }


def verify_window(item, midpoint):
    """The display file must retain each crossing, interval and original time order."""
    window = item["samples"]
    require(
        len(window) > 126
        and all(type(v) is int for r in window for v in r)
        and all(0 < b[0] - a[0] <= 2001 for a, b in pairwise(window)),
        "sample continuity",
    )
    require(
        item["delay"] - window[0][0] >= 139000
        and window[-1][0] - item["delay"] >= 139000,
        "window too short",
    )
    times = []
    for (u, a), (v, b) in pairwise(window):
        if a < midpoint <= b or b <= midpoint < a:
            times.append(u + (v - u) * (midpoint - a) / (b - a))
            require([u, v] == item["bracket"], "different two samples")
    require(
        len(times) == 1 and math.isclose(times[0], item["delay"], abs_tol=1.5),
        "plot resolution",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--new-signals", type=Path, help="write a fresh signal display file for review"
    )
    args = cli.parse_args()
    require(not (args.record and args.new_signals), "choose one output mode")
    raw = args.raw or args.fetch or args.record or args.new_signals is not None
    destination = OUT / "readbacks.js"
    window = args.new_signals or OUT / "signals.js"
    main_data = encode("SV_READS", gate())
    if not raw:
        stored = json.loads(
            window.read_text()
            .removeprefix("globalThis.SV_SIGNALS = ")
            .removesuffix(";\n")
        )
        require(len(stored) == len(evidence.VIEWS), "model coverage")
    traces = [
        samples(m, c, args.fetch, None if raw else stored[i])
        for i, (m, c) in enumerate(evidence.VIEWS)
    ]
    require(sum(len(block["series"]) for block in traces) == 216, "endpoint coverage")
    for path, data in (
        (destination, main_data),
        (window, encode("SV_SIGNALS", traces)),
    ):
        if path == window and not args.new_signals:
            require(
                digest(data)
                == "fd6cbf3355c8a6b082d7385df64d71221d6888d7c0ca1d85534318a94d35c542",
                "changed bound display samples",
            )
        if args.record or (args.new_signals and path == window):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
        require(path.read_bytes() == data, "different asset " + path.name)
        print(path.name, len(data), digest(data))


if __name__ == "__main__":
    main()
