"""Publish actual stopped reads and the selected raw voltage samples for the bit lab."""

import argparse
import json
import math
from itertools import pairwise
from pathlib import Path

from asic.recurrence import archives
from bench.carrytile import protocol
from characterization.transient import integrity, simulator
from characterization.transient.preload_exchange import evidence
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


def samples(record, fetch=False):
    """Read saved values near the selected D crossings, without fitting a curve."""
    mode, corner = record["mode"], record["corner"]
    files = archives.raw(record["receipt"], evidence.STAGE, fetch)
    result = {}
    for row in record["comparison"]["rows"]:
        k = row["ones"]
        for policy in ("original", "coupled"):
            tag = f"operands-{mode}-{corner}-{k}-{policy}-fine"
            raw = json.loads(files[integrity.PREFIX + tag + ".json"])["observation"]
            printed = simulator.unpack(raw["trace"])
            obs = record["observations"][tag]
            require(
                digest(printed.encode()) == obs["printed_sha256"],
                "different printed waveform",
            )
            values = simulator.parse(printed, raw["columns"])
            for method, pin in row["selected"].items():
                i = raw["columns"].index("d" + str(pin)) + 1
                point = obs["summary"]["endpoints"][str(pin)]
                trigger = obs["summary"]["trigger_fs"]
                delay = point["last_delay_fs"]
                series = []
                for v in values:
                    t = round(v[0] * 1e15) - trigger
                    if abs(t - delay) <= 140000:
                        series.append([t, round(v[i] * 1e6)])
                require(
                    len(series) > 90 and point["monotone_threshold"],
                    "insufficient local trace",
                )
                result[f"{k}/{method}/{policy}"] = {
                    "delay": delay,
                    "bit": pin % 32,
                    "samples": series,
                    "bracket": [t - trigger for t in obs["brackets_fs"][str(pin)][-1]],
                    "fallback": bool(obs["solver_messages"]),
                    "printed": obs["printed_sha256"],
                }
    return {
        "mode": mode,
        "corner": corner,
        "source": record["receipt"]["pin"]["commit"],
        "evidence": "simulated_branch_segment",
        "physical": False,
        "volts": float(simulator.VIEWS[corner][0]),
        "temperature": simulator.VIEWS[corner][1],
        "series": result,
    }


def verify_windows(block, record):
    """Confirm every quantized point list still recovers its reported crossing."""
    require(
        block["source"] == record["receipt"]["pin"]["commit"]
        and block["physical"] is False
        and len(block["series"]) == 8,
        "wrong model or archive",
    )
    midpoint = round(block["volts"] * 500000)
    for selection, item in block["series"].items():
        k, method, policy = selection.split("/")
        target = next(
            r["selected"][method]
            for r in record["comparison"]["rows"]
            if str(r["ones"]) == k
        )
        name = f"operands-{block['mode']}-{block['corner']}-{k}-{policy}-fine"
        obs = record["observations"][name]
        bit = obs["summary"]["endpoints"][str(target)]
        require(
            item["delay"] == bit["last_delay_fs"]
            and item["bit"] == target % 32
            and item["fallback"] is bool(obs["solver_messages"])
            and item["printed"] == obs["printed_sha256"],
            "crossing record",
        )
        window = item["samples"]
        require(
            len(window) > 90
            and all(0 < b[0] - a[0] <= 2001 for a, b in pairwise(window)),
            "sample continuity",
        )
        times = []
        for (u, a), (v, b) in pairwise(window):
            if a < midpoint <= b or b <= midpoint < a:
                t = u + (v - u) * (midpoint - a) / (b - a)
                times.append(t)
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
    args = cli.parse_args()
    raw = args.raw or args.fetch or args.record
    destination = OUT / "readbacks.js"
    window = OUT / "signals.js"
    main_data = encode("SV_READS", gate())
    views = [("carrytile", "tt")]
    traces = []
    if not raw:
        stored = (
            window.read_text()
            .removeprefix("globalThis.SV_SIGNALS = ")
            .removesuffix(";\n")
        )
        traces = json.loads(stored)
    for index, (mode, c) in enumerate(views):
        item = evidence.load(mode, c)
        if raw:
            traces.append(samples(item, args.fetch))
        verify_windows(traces[index], item)
    require(len(views) == len(traces), "unexpected electrical model")
    for path, data in [
        (destination, main_data),
        (window, encode("SV_SIGNALS", traces)),
    ]:
        if args.record:
            OUT.mkdir(exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
        require(path.read_bytes() == data, "different asset " + path.name)
        print(path.name, len(data), digest(data))


if __name__ == "__main__":
    main()
