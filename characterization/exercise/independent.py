"""Separate interval evaluator and sequential gate replay, using pinned Git objects.

Run after fetching the timing records and cell libraries. This verifier does not
import the path search, its net parser, the comparison reducer, or an HDL tool.
"""

import ast
import collections
import csv
import functools
import hashlib
import json
import operator
import re
import subprocess
from pathlib import Path

if not __debug__:
    raise RuntimeError("run with assertion checks enabled, without -O")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(rev, path):
    return subprocess.check_output(["git", "show", rev + ":" + path])


root = Path("characterization/exercise")
with (root / "paths.csv").open() as stream:
    rows = list(csv.DictReader(stream))
assert len(rows) == 2304
assert (
    sha((root / "paths.csv").read_bytes())
    == json.loads((root / "summary.json").read_text())["paths_sha256"]
)
assert (
    sha((root / "paths.csv").read_bytes())
    == json.loads((root / "gates.json").read_text())["paths_sha256"]
)
results = json.loads((root / "summary.json").read_bytes())["results"]
pol = json.loads((root / "polarity.json").read_bytes())
gates = json.loads((root / "gates.json").read_bytes())["results"]
workload = json.loads(Path("manufacturing/predictions/workload.json").read_bytes())
pairs = [(a + 256 * b, c + 256 * d) for a, b, c, d in workload]
assert len(set(pairs)) == len(pairs) == 383
audit = pol["inputs"]
assert audit == "61f16161bcb0e7b9900036413412c55126f1a2dc"
assert (
    sha((root / "polarity.json").read_bytes())
    == "00c872f89b5b89b893b1d8315354e9982ed5b2efcbe9279b1aac407bf270a2f2"
)
assert (
    sha(Path("manufacturing/predictions/workload.json").read_bytes())
    == "150c74f3d438824861d8437394bf37db71af945f874eb1e98760a2c0e1eb0074"
)
manifest = git(audit, "manifest.json")
assert sha(manifest) == pol["manifest_sha256"]
files = json.loads(manifest)["files"]


def read(path):
    b = git(audit, path)
    assert sha(b) == files[path]
    return b


libs = {}
for name in ["cmos", "pdk"]:
    spec = json.loads(
        Path(
            "characterization/" + ("cmos5l" if name == "cmos" else "library") + ".json"
        ).read_text()
    )
    for p, h in spec["files"].items():
        if p.startswith(("lib/", "verilog/")):
            b = (Path(".work") / name / p).read_bytes()
            assert sha(b) == h
            if p.endswith(".lib"):
                c = next(
                    k
                    for k, v in [("tt", "typ_"), ("ff", "fast_"), ("ss", "slow_")]
                    if v in p
                )
                libs[name, c] = b
for c in ["tt", "ff", "ss"]:
    assert libs["cmos", c].replace(b"sg13cmos5l", b"sg13g2") == libs["pdk", c]
print("Liberty and Verilog hashes checked")


def gate(expr):
    # Compile only the small Boolean grammar of the hash-checked library.
    if isinstance(expr, ast.Name):
        return lambda wires: wires[expr.id]
    if isinstance(expr, ast.Constant) and expr.value in (0, 1):
        return lambda wires: expr.value
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Invert):
        a = gate(expr.operand)
        return lambda wires: ~a(wires)
    if isinstance(expr, ast.BinOp):
        a, b = gate(expr.left), gate(expr.right)
        op = {
            ast.BitAnd: operator.and_,
            ast.BitOr: operator.or_,
            ast.BitXor: operator.xor,
        }[type(expr.op)]
        return lambda wires: op(a(wires), b(wires))
    raise ValueError("unknown cell expression")


funcs = {}
for name, body in re.findall(
    r"(?ms)^  cell \((\w+)\) \{(.*?)^  \}", libs["cmos", "tt"].decode()
):
    f = re.findall(r'(?m)^      function : "(.+?)";', body)
    if len(f) != 1 or "IQ" in f[0]:
        continue
    f = f[0].translate(str.maketrans("!*+", "~&|"))
    assert re.fullmatch(r"[A-Z_0-9()&|~^]+", f)
    funcs[name] = gate(ast.parse(f, mode="eval").body)


def calc(name, bindings):
    return funcs[name](bindings)


class Range:
    def __init__(self, low, high):
        self.low, self.high = low, high

    def __and__(self, v):
        return Range(self.low & v.low, self.high & v.high)

    def __or__(self, v):
        return Range(self.low | v.low, self.high | v.high)

    def __invert__(self):
        return Range(~self.high, ~self.low)

    def __xor__(self, v):
        return (self & ~v) | (~self & v)


def packed(seq):
    data = list(seq)
    return [sum(((w >> i) & 1) << j for j, w in enumerate(data)) for i in range(16)]


def inp_mask():
    return [int.from_bytes((bytes([v]) * 8192), "little") for v in (170, 204, 240)] + [
        int.from_bytes(
            (b"\0" * (1 << (i - 3)) + b"\xff" * (1 << (i - 3))) * (1 << (15 - i)),
            "little",
        )
        for i in range(3, 16)
    ]


base = inp_mask()
arms = {
    "add_draw": [2, 7, 3, 6],
    "add_search": [2, 7, 4, 5],
    "fir_draw": [8, 13, 9, 12],
    "fir_search": [8, 13, 10, 11],
}
totals = collections.Counter()


def read_short():
    """Tie each certificate index and explicit upper witness to the archived population."""
    raw = (root / "diagnostic.json").read_bytes()
    assert (
        sha(raw) == "3989223a07343630c36b35139d09a1662b6cd78e390583c012d69dd7d5e62ff0"
    )
    data = json.loads(raw)
    assert data["hardware"] is False and data["authorization"] is False
    assert data["paths_sha256"] == sha((root / "paths.csv").read_bytes())
    cases = [
        r
        for r in rows
        if int(r["limiting"])
        and r["single_witness"]
        and not results[r["layout"]]["faults"]
    ]
    keys = ("layout", "corner", "lane", "output_bit", "endpoint")
    assert data["targets"] == [{k: r[k] for k in keys} for r in cases]
    gaps = [i for i, r in enumerate(cases) if not r["common_witness"]]
    assert len(cases) == 77 and len(gaps) == 20 and data["supplemental_indices"] == gaps
    assert {int(r["source_bit"]) for r in cases} == {0, 1, 8, 9}
    packs = []
    for title, size, scope in (("diagnostic", 11, range(77)), ("supplement", 4, gaps)):
        solution = data[title]["any_pair"]
        assert all(
            solution[k] == data[title]["one_bit"][k]
            for k in ("minimum", "hex", "coverage", "incompatible_indices")
        )
        suite = solution["hex"]
        assert size == solution["minimum"] == len(set(suite)) == len(suite)
        for h in suite:
            b = bytes.fromhex(h)
            assert (
                len(b) == 4
                and (
                    int.from_bytes(b[:2], "little") ^ int.from_bytes(b[2:], "little")
                ).bit_count()
                == 1
            )
        for i, where in zip(scope, solution["coverage"], strict=True):
            assert where == [suite.index(cases[i]["single_witness"])]
        pack = solution["incompatible_indices"]
        assert len(pack) == len(set(pack)) == size and set(pack) <= set(scope)
        packs.append(set(pack))
    assert packs[1] <= packs[0]
    return {
        (cases[i]["layout"], cases[i]["corner"], cases[i]["endpoint"]) for i in packs[0]
    }


def check_packing(chosen, drive, resolve, driver):
    # Holding unused launch changes at their final values can only narrow
    # side ranges. Check that no other path into the cone uses the first
    # operand store, and that all cones are driven by the declared inputs.
    leaves = set()

    @functools.cache
    def walk(w):
        if w in driver:
            for v in driver[w][1].values():
                walk(v)
        else:
            leaves.add(w)

    for bit, wires, side, _ in chosen:
        for w in side | {v for v, _ in wires}:
            walk(w)
    assert not any(re.fullmatch(r"[ab]0\[.\]", w) for w in leaves)
    witness = {}
    for delta in (a | b << 8 for a in range(4) for b in range(4) if a or b):
        new = [~v if (delta >> i) & 1 else v for i, v in enumerate(base)]
        before = drive(base, new, 0xD0, [0] * 8, -1)
        after = drive(new, new, 0xD0, [0] * 8, -1)
        assert leaves <= before.keys()
        left = resolve(before)
        right = resolve(after)
        bounds = resolve(
            {w: Range(v & after[w], v | after[w]) for w, v in before.items()}
        )
        used = 0
        for bit, wires, side, r in chosen:
            if not delta >> bit & 1:
                continue
            ok = (1 << 65536) - 1
            for w, fall in wires:
                ok &= (left(w) & ~right(w)) if fall else (right(w) & ~left(w))
            for w in side:
                v = bounds(w)
                if isinstance(v, Range):
                    ok &= ~(v.low ^ v.high)
            assert not (ok & used), ("within-layout collision", delta, r)
            used |= ok
        witness[delta] = used
        for f in [left, right, bounds]:
            f.cache_clear()
    return witness


def verify_design(name, pack):
    prefix = "audit/experiments/" + name + "/"
    rec = json.loads(read(prefix + "record.json"))
    raw = git(rec["tree"], "submission/tt_um_silicon_verdict.v")
    assert sha(raw) == rec["netlist"] == gates[name]["netlist_sha256"]
    cells = {}
    driver = {}
    ff = {}
    pinout = {}
    for kind, instance, body in re.findall(
        r"(sg13cmos5l_\w+)\s+(\w+)\s*\(([^;]*)\);", raw.decode()
    ):
        pins = {
            p: w.strip().lstrip("\\")
            for p, w in re.findall(r"\.(\w+)\(([^()]*)\)", body)
        }
        if "Q" in pins:
            ff[instance] = pins
        elif out := set(pins).intersection(("X", "Y", "L_HI", "L_LO")):
            (q,) = out
            driver[pins[q]] = (kind, {p: w for p, w in pins.items() if p != q})
            pinout[instance] = q
        cells[instance] = kind, pins
    assert len(ff) == rec["registers"]
    assert bool(rec["electrical_exceptions"]) == bool(results[name]["faults"])

    def resolve(inputs):
        @functools.cache
        def val(w):
            if w in inputs:
                return inputs[w]
            kind, pins = driver[w]
            v = calc(kind, {p: val(x) for p, x in pins.items()})
            if type(v) == int and not pins:
                return -v
            return v

        return val

    def drive(a, b, uio, ui, rst):
        inputs = {"rst_n": rst, "ena": -1, "clk": 0}
        for i in range(8):
            inputs[f"ui_in[{i}]"] = ui[i]
            inputs[f"uio_in[{i}]"] = -((uio >> i) & 1)
            for h, k in enumerate("ab"):
                inputs[f"{k}0[{i}]"] = a[i + 8 * h]
                inputs[f"{k}1[{i}]"] = b[i + 8 * h]
                for j in range(15):
                    inputs[f"lane_{j}.{k}_q[{i}]"] = a[i + 8 * h]
        return inputs

    index = {(r["corner"], r["endpoint"]): r for r in rows if r["layout"] == name}
    tasks = []
    limits = []
    controls = {}
    delay = {}
    scenes = collections.defaultdict(list)
    for c in ["ff", "tt", "ss"]:
        assert sha(libs["cmos", c]) == rec["timing"][c]["library_sha256"]
        report = read(prefix + c + "/held_max.json")
        assert sha(report) == pol["cases"][name][c]["json_sha256"]
        entries = json.loads(report)["checks"]
        assert len(entries) == len({r["endpoint"] for r in entries}) == len(ff)
        edge_iter = iter(pol["cases"][name][c]["edges"])
        control = []
        lanes = collections.defaultdict(list)
        for row in entries:
            ep = row["endpoint"]
            e = ff[ep[:-2]]["Q"]
            delay_fs = round(1000 * round(20000 - 1e12 * row["slack"], 3))
            m = re.fullmatch(r"lane_(\d+)\.sampled\[(\d+)\]", e)
            if not m or not 2 <= int(m[1]) <= 13:
                control.append(delay_fs)
                continue
            lane = int(m[1])
            bits = next(edge_iter)
            r = index[c, ep]
            assert (
                int(r["lane"]) == lane
                and int(r["output_bit"]) == int(m[2])
                and bits == r["edge_bits"]
            )
            assert (
                sha(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())
                == r["pin_record_sha256"]
            )
            assert delay_fs == int(r["required_fs"])
            path = row["source_path"]
            side = set()
            assert len(path) == 2 * len(bits)
            for j, p in enumerate(path):
                inst, port = p["pin"].split("/")
                kind, pins = cells[inst]
                assert p["net"] == pins[port] and kind == p["cell"]
                if j % 2:
                    assert path[j - 1]["net"] == p["net"]
                if j % 2 and j < len(path) - 1:
                    assert path[j + 1]["pin"] == inst + "/" + pinout[inst]
                    side.update(
                        w for q, w in pins.items() if q not in (port, pinout[inst])
                    )
            wires = [(v["net"], int(b)) for v, b in zip(path[::2], bits, strict=True)]
            source = int(r["source_bit"])
            assert wires[0][0] == f"lane_{lane}.{'ab'[source // 8]}_q[{source % 8}]"
            tasks.append((source, wires, side, r))
            lanes[lane].append((row["slack"], delay_fs, r))
            for pop in ["single", "common"]:
                if r[pop + "_witness"]:
                    scenes[bytes.fromhex(r[pop + "_witness"])].append((wires, side))
        assert next(edge_iter, None) is None
        controls[c] = max(control)
        for lane, entries in lanes.items():
            assert len(entries) == 8
            least = min(s for s, d, r in entries)
            for s, d, r in entries:
                assert (s == least) == bool(int(r["limiting"]))
                if s == least:
                    assert d == round(
                        1000
                        * rec["timing"][c]["held"]["paths_ps"][
                            "capture_" + str(lane).zfill(2)
                        ]["max"]
                    )
                    delay[c, lane] = d
                    limits.append(r)
    assert len(tasks) == 288 and len(limits) == 36
    assert len(scenes) == gates[name]["vectors"]
    assert len(scenes) * 48 == gates[name]["value_checks"]
    assert gates[name]["deliberate_polarity_fault"] == "detected"
    print(
        name,
        len(tasks),
        "pins and delays match",
        len(limits),
        "limiters",
        len(scenes),
        "vectors",
        flush=True,
    )
    for source in [None, *{t[0] for t in tasks}]:
        if source is None:
            old = packed(a for a, b in pairs)
            new = packed(b for a, b in pairs)
            mask = (1 << len(pairs)) - 1
            desc = "common"
        else:
            old = base
            new = base[:]
            new[source] = ~old[source]
            mask = (1 << 65536) - 1
            desc = "single"
        start = drive(old, new, 0xD0, [0] * 8, -1)
        end = drive(new, new, 0xD0, [0] * 8, -1)
        for k in list(start):
            if re.fullmatch(r"[ab]0\[.\]", k):
                end[k] = start[k]
        left = resolve(start)
        right = resolve(end)
        possible = resolve({k: Range(v & end[k], v | end[k]) for k, v in start.items()})
        for bit, wires, side, r in tasks:
            if source is not None and source != bit:
                continue
            x = mask
            for w, s in wires:
                x &= (left(w) & ~right(w)) if s else (right(w) & ~left(w))
            y = z = x
            for w in side:
                y &= ~(left(w) ^ right(w))
                possible_val = possible(w)
                if isinstance(possible_val, Range):
                    z &= ~(possible_val.low ^ possible_val.high)
            actual = [x.bit_count(), y.bit_count(), z.bit_count()]
            reported = [
                int(r[desc + "_" + k]) for k in ["direction", "settled", "robust"]
            ]
            assert actual == reported, (name, source, r, actual)
            if z:
                i = (z & -z).bit_length() - 1
                a, b = pairs[i] if source is None else (i, i ^ (1 << source))
                assert (
                    r[desc + "_witness"]
                    == (a.to_bytes(2, "little") + b.to_bytes(2, "little")).hex()
                )
        for f in [left, right, possible]:
            f.cache_clear()
    print("  all masks agree", flush=True)
    for group in ["single", "common", "either"]:

        def ok(r, group=group):
            return any(
                int(r[p + "_robust"]) > 0
                for p in (["single", "common"] if group == "either" else [group])
            )

        n = sum(ok(r) for r in limits)
        nall = sum(ok(x[-1]) for x in tasks)
        assert (
            n == results[name][group]["limiting"]
            and nall == results[name][group]["all"]
        )
        totals[group] += n
        totals[group + "all"] += nall
        qualified = []
        survive = []
        for arm, (i, j, k, l) in arms.items():
            gaps = [
                delay[c, b] - delay[c, a] for c in controls for a, b in [(i, k), (j, l)]
            ]
            margins = [
                delay[c, m] - controls[c] for c in controls for m in [i, j, k, l]
            ]
            if (
                not rec["electrical_exceptions"]
                and (min(gaps) > 50000 or max(gaps) < -50000)
                and min(margins) > 50000
            ):
                qualified.append(arm)
                lim = [r for r in limits if int(r["lane"]) in [i, j, k, l]]
                if all(ok(r) for r in lim):
                    survive.append(arm)
                print(
                    " ",
                    arm,
                    group,
                    sum(ok(r) for r in lim),
                    "of",
                    len(lim),
                    "controls",
                    controls,
                )
        assert (
            qualified == results[name]["static_25ps"]
            and survive == results[name][group]["contrasts_25ps"]
        )
    print("  screen agrees", flush=True)
    n = len(scenes)
    mask = (1 << n) - 1
    words = [packed(v[i] for v in scenes)[:8] for i in range(4)]
    zero = [0] * 8
    reg = {q["Q"]: 0 for q in ff.values()}

    def read_state(cmd, ui, rst):
        ext = {
            k: v
            for k, v in drive([0] * 16, [0] * 16, cmd, ui, rst).items()
            if k.startswith(("ui", "clk", "rst", "ena"))
        }
        return resolve(reg | ext)

    def tick(cmd, ui=zero, rst=-1):
        v = read_state(cmd, ui, rst)
        nxt = {q["Q"]: v(q["D"]) & v(q["RESET_B"]) for q in ff.values()}
        reg.update(nxt)
        v.cache_clear()

    tick(0, rst=0)
    for i in range(4):
        tick((i + 1) * 32, words[i])
    tick(0xB0)
    tick(0xB0)

    def check_bytes(after):
        for i in range(16):
            v = read_state(i, zero, -1)
            want = []
            for vec in scenes:
                a, b = vec[2 * after : 2 * after + 2]
                want.append(
                    a
                    if i == 0
                    else a ^ b
                    if i in (1, 14)
                    else a + b
                    if i < 8
                    else 3 * a + 5 * b
                    if i < 14
                    else 6 + 2 * after
                )
            for j, w in enumerate(packed(want)[:8]):
                assert (v(f"uo_out[{j}]") ^ w) & mask == 0, (name, i, j)
            v.cache_clear()

    check_bytes(0)
    v = read_state(0xD0, zero, -1)
    forces = {
        w: v(w)
        for entries in scenes.values()
        for ww, ss in entries
        for w in ss | {w for w, s in ww}
    }
    tick(0xD0)
    u = read_state(0xD0, zero, -1)
    for j, entries in enumerate(scenes.values()):
        for ww, ss in entries:
            for w, s in ww:
                assert ((forces[w] >> j) & 1) == s and ((u(w) >> j) & 1) == 1 - s
            for w in ss:
                assert ((forces[w] ^ u(w)) >> j) & 1 == 0
    tick(0xD0)
    check_bytes(1)
    print("  integrated netlist drove held pins and readback", flush=True)
    chosen = [t for t in tasks if (name, t[-1]["corner"], t[-1]["endpoint"]) in pack]
    return len(chosen), check_packing(chosen, drive, resolve, driver)


packing = read_short()
seen = collections.Counter()
checked = 0
for name in [
    "phase_four",
    "reference",
    "counter_two",
    "dual",
    "phase_two",
    "phase_four_area",
    "ring",
    "plain",
]:
    count, masks = verify_design(name, packing)
    checked += count
    for delta, covered in masks.items():
        assert not (seen[delta] & covered), ("cross-layout collision", delta, name)
        seen[delta] |= covered

assert checked == 11 and len(seen) == 15
print(
    "No two packed cases share a pair over",
    len(seen) * 65536,
    "representatives. Minima 11 and 4.",
)

assert totals == {
    "single": 95,
    "common": 63,
    "either": 95,
    "singleall": 1281,
    "commonall": 830,
    "eitherall": 1281,
}
print("Independent replay matched", dict(totals))
