"""Data-only replay of the compact capture lab. Requires only the standard library."""

import hashlib
import json
from collections import Counter
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VIEW = ROOT / "docs/bit-lab"
HERE = Path(__file__).resolve().parent
TIMING = ROOT / "characterization/transient/preload_exchange/outcomes.json"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def script(name, variable, sha):
    raw = (VIEW / name).read_bytes()
    prefix = f"globalThis.{variable} = ".encode()
    require(
        hashlib.sha256(raw).hexdigest() == sha
        and raw.startswith(prefix)
        and raw.endswith(b";\n"),
        "unexpected data envelope " + name,
    )
    # No evaluation, including of the code surrounding a JSON value.
    return json.loads(raw[len(prefix) : -2])


def replay_bank(data, manifest):
    require(
        data["physical"] is False
        and data["choices"] == ["original", "coupled", "applied"],
        "experiment type",
    )
    require(
        set(data["rows"]) == {str(i) for i in range(1, 792, 4)}
        and len(data["layouts"]) == 6,
        "input coverage",
    )
    require(
        manifest["pin"]
        == {
            "commit": data["source"],
            "run": data["run"],
            "manifest_sha256": data["manifest"],
        },
        "archive",
    )
    require(
        hashlib.sha256(
            (json.dumps(manifest["manifest"], sort_keys=True, indent=2) + "\n").encode()
        ).hexdigest()
        == data["manifest"],
        "manifest drift",
    )
    stream = hashlib.sha256()
    answer = {}
    for policy in data["choices"]:
        unique = target = eligible = injected = hits = 0
        for i in range(1, 792, 4):
            query = data["rows"][str(i)]
            obs = query["policies"][policy]
            pre, post = bytes.fromhex(obs["before"]), bytes.fromhex(obs["after"])
            require(
                len(pre) == len(post) == 27 and pre[16:20] == post[16:20], "bank fields"
            )
            a = int.from_bytes(pre[16:20], "little")
            up = 1 - (i // 4 % 2)
            targets = [
                indices
                for layout in data["layouts"]
                for view in ("tt", "ff", "ss")
                for indices in layout["targets"][view][i // 4 % 66]
            ]
            bits = query["bits"]
            require(
                sorted(set().union(*targets)) == bits and len(targets) == 36,
                "nomination union",
            )
            eligible += sum(bool(r) for r in targets)
            for lane in range(2):
                address = 4 * lane
                q = int.from_bytes(pre[address : address + 4], "little")
                final = int.from_bytes(post[address : address + 4], "little")
                require(
                    final == (a + q + up) % 2**32 and pre[:4] == pre[4:8], "addition"
                )
                if lane == 0:
                    unique += sum((final ^ q) >> b & 1 for b in bits)
                    target += sum(
                        all((final ^ q) >> b & 1 for b in r) for r in targets if r
                    )
                observed = bytes.fromhex(obs["retained"][lane])
                for b, value in zip(bits, observed, strict=True):
                    j = address + b // 8
                    altered = (final & ~(1 << b)) | (q & (1 << b))
                    expected = (
                        post[:address]
                        + altered.to_bytes(4, "little")
                        + post[address + 4 :]
                    )
                    got = post[:j] + bytes([value]) + post[j + 1 :]
                    require(
                        expected == got,
                        f"incorrect retained bit in {policy}, input {i}, lane {lane}, bit {b}",
                    )
                    hits += got != post
                    stream.update(got + got[::-1] + post + post[::-1])
                    injected += 1
        require(
            [unique, target] == data["counts"][policy][:2]
            and (injected, eligible) == (1440, 6885)
            and hits == unique * 2,
            "counts",
        )
        answer[policy] = (unique, target)
    modes = {layout["mode"] for layout in data["layouts"]}
    require(
        len(modes) == 6
        and stream.hexdigest() == data["raw"]
        and all(
            manifest["manifest"]["files"][f"audit/carryline-reports/{mode}-faults.bin"]
            == data["raw"]
            for mode in modes
        ),
        "different fault scan bytes",
    )
    return answer


def waveform(item, v):
    buf = item["samples"]
    threshold = round(v * 500000)
    require(
        len(buf) == 142 and all(b[0] - a[0] == 2000 for a, b in pairwise(buf)),
        "sample grid",
    )
    ((a, b),) = [
        (a, b) for a, b in pairwise(buf) if (a[1] < threshold) != (b[1] < threshold)
    ]
    crossing = a[0] + (b[0] - a[0]) * (threshold - a[1]) / (b[1] - a[1])
    require(
        abs(crossing - item["delay"]) <= 1.5 and [a[0], b[0]] == item["bracket"],
        "threshold or bracket",
    )


def electrical(views, outcomes):
    order = ["original", "coupled", "applied"]
    counts = Counter()
    flags = []
    require(len(views) == 6 and outcomes["physical"] is False, "study size")
    seen = set()
    for m in views:
        mode, c = m["mode"], m["corner"]
        require(
            (mode, c) not in seen
            and len(m["series"]) == 36
            and m["physical"] is False
            and m["evidence"] == "simulated_branch_segment",
            "waveform coverage",
        )
        seen.add((mode, c))
        for k in (31, 32):
            a = m["cases"][str(k)]
            row = outcomes["endpoint_selection"][f"{mode}-{c}-{k}"]
            for p in order:
                for name, field in (("fixed", "fixed"), ("current", "corner")):
                    pins = a[name]
                    arrivals = [m["series"][f"{k}/{bit}/{p}"]["delay"] for bit in pins]
                    require(
                        pins == row[field]
                        and arrivals[0] - arrivals[1]
                        == row["gaps_fs"][field][order.index(p)],
                        "pair choice",
                    )
            for bit in (29, 30, 31, 61, 62, 63):
                original, byte, mod = [m["series"][f"{k}/{bit}/{p}"] for p in order]
                for item in (original, byte, mod):
                    waveform(item, m["volts"])
                    counts["points"] += len(item["samples"])
                    counts["curves"] += 1
                for label, new in (("byte", byte), ("modular", mod)):
                    delta = new["delay"] - original["delay"]
                    prior = new["previous"] - original["previous"]
                    margin = 5 + 2 * abs(prior - delta)
                    if abs(delta) + margin < 5000:
                        continue
                    require(
                        abs(delta) - margin >= 5000 and bit not in a["fixed"],
                        "ambiguous or selected endpoint",
                    )
                    flags.append((mode, c, k, bit, label))
    require(
        set(flags)
        == {
            ("carryfliptile", c, k, 29, "modular")
            for c in ("tt", "ff", "ss")
            for k in (31, 32)
        },
        "unexpected shifts",
    )
    return counts


def receiver():
    # The sample windows come from the 60 fine-grid experiments. Compare
    # their plotted transitions independently with the full trace timings.
    view = script(
        "cell-data.js",
        "SV_CELLS",
        "92c7bc1abee408aa37c532154e9f9845dd2b449d70ab548ab08ed9d3fb062512",
    )
    folder = TIMING.parent / "side_input" / "receiver"
    buf = (folder / "timing.json").read_bytes()
    require(
        hashlib.sha256(buf).hexdigest()
        == "df7bd73bba2de76c6f06267615840a3e27f8b1de36fc76d00634ef0f26977802",
        "changed isolated records",
    )
    data = json.loads(buf)
    require(
        view["source"] == data["receipt"]["pin"]["commit"]
        and view["physical"] is data["physical"] is False
        and view["decision"] == data["decision"] == "HOLD"
        and len(data["observations"]) == 120
        and len(view["cases"]) == 10
        and view["scale"] == 100000,
        "isolated panel",
    )
    rows = 0
    for name, q in view["cases"].items():
        require(set(q["runs"]) == {"00", "01", "10", "11", "r0", "r1"}, "case coverage")
        for kind, curve in q["runs"].items():
            tag = f"shape-{name}-{kind}-half"
            obs = data["observations"][tag]
            require(
                curve["delay"] == obs["delay_fs"]
                and curve["bracket"] == obs["delay_interval_fs"]
                and obs["slew_fs"] == q["slew"][int(kind[1])],
                "observations",
            )
            for column, direction, target, n in (
                ("input", -1, 0, 49),
                ("output", 1, curve["delay"], 41),
            ):
                samples = curve[column]
                times = []
                for (a, x), (b, y) in pairwise(samples):
                    require(a < b, "sample order")
                    if (x - 50000) * direction < 0 <= (y - 50000) * direction:
                        times.append(a + (b - a) * (50000 - x) / (y - x))
                # These deliberately thinned plots are a second, less
                # precise representation. The paper uses the full series.
                require(
                    len(samples) == n
                    and len(times) == 1
                    and abs(times[0] - target) < 50,
                    "plot timing",
                )
                rows += n
        for label, i, j in [
            ("short", "00", "10"),
            ("long", "01", "11"),
            ("ramp", "r0", "r1"),
            ("original", "00", "11"),
        ]:
            delta = q["runs"][i]["delay"] - q["runs"][j]["delay"]
            require(abs(delta - q["change"][label]) <= 1, "replay contrast")
    print(
        "Verified",
        rows,
        "plotted samples from 60 receiver runs and all 40 comparisons.",
    )
    return rows


def audit():
    gate = script(
        "readbacks.js",
        "SV_READS",
        "7a0fed6236d5a5ea90053613fa78f54eb19726141580a9b3cd67e48d19634f83",
    )
    curves = script(
        "signals.js",
        "SV_SIGNALS",
        "fd6cbf3355c8a6b082d7385df64d71221d6888d7c0ca1d85534318a94d35c542",
    )
    a = replay_bank(gate, json.loads((HERE / "records/manifest.json").read_bytes()))
    b = electrical(curves, json.loads(TIMING.read_bytes()))
    print("Unique of 720, occurrence count of 6,885", a)
    print("Matched 4,320 fault transactions in each of six layouts.")
    print(
        "Fine-grid samples",
        b["points"],
        "curves",
        b["curves"],
        "out-of-band modular shifts 6 of 72",
    )
    receiver()
    print("Gate readouts and isolated transistor simulations. No physical results.")
    return a, b


if __name__ == "__main__":
    audit()
