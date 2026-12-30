"""Exercise all stage 108 separators and their timing-matched hidden-write controls.

Only digital logic is simulated. The period estimates select the roster but
never drive a Verilog delay. The simulator receives no expected output bytes.
"""

import argparse
import struct
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from asic.carrytile.early import delivery, mapping, proof, stage
from asic.carrytile.encoded import pins, visibility
from asic.carrytile.proof import Network
from bench.carrytile.targets.drive import terminals
from manufacturing.records import digest, formatted

from . import audit, examples, solve
from .records import Grid, Protocol, parse, predict, require

MODES = {"direct-first": "carrytile-b108", "neural-first": "carryfliptile-b108"}
PHASES = ("rtl", "mapped", "routed")
MASK = (1 << 32) - 1
DEST = Path(__file__).resolve().with_name("simulation.json")


def roster():
    data = examples.encode(examples.adder())
    p = Protocol(Grid(), reversal=True)
    panel = [predict(t, p) for t in parse(data)]
    eligible = audit.check(panel, p, None, solve.optimize(panel, p))
    population = []
    hidden = Counter()
    for line in panel:
        if any(msg != "hidden missed write" for _, msg in line.problems):
            continue
        # Include every case that would qualify if observability were ignored.
        if not all(
            p.grid.clip(b.low + p.delivery, b.high - p.delivery) for b in line.bounds
        ):
            continue
        require(
            (line.trial.id in eligible) == (not line.problems),
            "classification disagreement",
        )
        hidden[len(line.problems)] += 1
        population.append(line)
    require(
        set(eligible) == {v.trial.id for v in population if not v.problems},
        "missing eligible program",
    )
    return digest(data), population, dict(sorted(hidden.items()))


def stimulus(case, run):
    a, q, c = (int(part[1:], 16) for part in case.stimulus.split("-"))
    require(0 <= a <= MASK and 0 <= q <= MASK and c in (0, 1), "operands")
    before = (a + q + c) & MASK
    after = (a + q + 1 - c) & MASK
    bits, pre = [], []
    config = 15
    data = [l for l in run.lanes if l.method != "control"]
    require(
        len(data) == 2 and {l.method for l in data} == {"direct", "neural"},
        "wrong methods",
    )
    for lane, slot in enumerate(data):
        require(
            slot.lane == f"sum{lane}" and slot.before == before and slot.after == after,
            "lane or arithmetic mismatch",
        )
        j = slot.bit
        require(
            0 <= j < 32 and ((before ^ after) >> j) & 1 and slot.held ^ q in (0, 255),
            "word coding",
        )
        if slot.held != q:
            config &= ~(4 << lane)
        if (before >> j) & 1 != c:
            config |= 16 << lane
        pre.append(slot.held)
        bits.append(j)
    return visibility.Trial(a, q, c, tuple(bits), tuple(pre), config)


def expected(t, phase):
    """Compute the two 27-byte snapshots directly from the bus specification."""
    held = phase.endswith("_held")
    bypass = phase.startswith("bypass")
    advanced = t.carry if held else 1 - t.carry
    mode = t.control | (12 + 128 if bypass else 0) | (64 if held else 0)
    result = (t.a + t.q + advanced) & MASK
    sums = []
    for lane, bit in enumerate(t.indices):
        decoded = t.loaded[lane] ^ (0 if t.control & (4 << lane) else 255)
        require(decoded == t.q, "wrong complement")
        expected_bit = (result >> bit) & 1
        require(
            (advanced ^ ((mode >> (4 + lane)) & 1)) == expected_bit, "wrong bypass mask"
        )
        sums.append(MASK * expected_bit if bypass else result)

    def body(words):
        return struct.pack("<II8xI", *words, t.a)

    before = body(t.loaded) + bytes((164 + t.carry, mode, 0, 0, 0, 0, 241))
    after = body(sums) + bytes(
        (
            164 + t.carry * 2 + advanced,
            mode,
            255 * advanced,
            255 * advanced,
            173,
            0,
            244,
        )
    )
    return mode, before + before[::-1] + after + after[::-1]


def batches(population):
    out = {k: [] for k in MODES.values()}
    for row in population:
        for run in row.trial.runs:
            trial = stimulus(row.trial, run)
            missed = tuple(
                (run.label + f"/sum{i}", "hidden missed write") in row.problems
                for i in range(2)
            )
            require(
                missed == tuple(not v for v in trial.visible), "visible disagreement"
            )
            for phase in visibility.ARMS:
                actual = (
                    trial._replace(control=trial.control | 12)
                    if phase.startswith("bypass")
                    else trial
                )
                code, reply = actual.transaction(phase)
                mode, correct = expected(trial, phase)
                require(
                    len(code) == 128
                    and code[16:18] == [0x3C000 | mode] * 2
                    and code[72:74] == [0x3C1AD] * 2
                    and correct == reply,
                    "reference mismatch",
                )
                command = (
                    f"{trial.indices[0]} {trial.indices[1]}\n"
                    + "".join(f"{v:05x}\n" for v in code)
                ).encode()
                out[MODES[run.label]].append(
                    (row.trial.id, phase, command, correct, trial.indices, missed)
                )
    for batch in out.values():
        require(
            len(batch) == 4 * len(population)
            and len({(a, b) for a, b, *_ in batch}) == len(batch),
            "program count",
        )
    return out


def inspect(batch, raw, injected):
    span = 324 if injected else 108
    require(len(raw) == span * len(batch), "incomplete response")
    counters = Counter()
    for i, (_, phase, _, correct, indices, hidden) in enumerate(batch):
        row = raw[i * span : (i + 1) * span]
        require(row[:108] == correct, "ordinary pin mismatch")
        if not injected:
            continue
        for lane, bit in enumerate(indices):
            addr = 4 * lane + bit // 8
            diff = (row[addr] ^ row[54 + addr]) & (1 << (bit % 8))
            perturbed = bytearray(row[54:81])
            perturbed[addr] ^= diff
            start = 108 + 108 * lane
            observed = row[start : start + 54]
            require(observed == perturbed + perturbed[::-1], "different forced read")
            require(row[start + 54 : start + 108] == row[54:108], "release mismatch")
            changed = observed != row[54:108]
            require(
                changed == (hidden[lane] == phase.endswith("_held")),
                "wrong retention signature",
            )
            counters[phase + ("/visible" if changed else "/hidden")] += 1
    return dict(counters)


def setup(mode, level, count):
    files = {"pins.sv": (pins.HERE / "pins.sv").read_bytes()}
    if level == "rtl":
        files["dut.v"] = stage.files(mode)["src/project.v"]
        require(
            digest(files["dut.v"]) == mapping.recover(mode)[1]["rtl"], "source identity"
        )
        return files, pins.compile_command("rtl", count)
    if level == "mapped":
        net, tag = mapping.recover(mode)
        order = proof.topology(Network(net.decode("ascii")), 108)
        require(
            digest(formatted(order)) == tag["proof"]["topology_sha256"],
            "mapped pin map",
        )
    else:
        require(level == "routed", "unknown tier")
        tag, net, _, _ = delivery.package(mode)
        order = tag["registers"]
        require(
            digest(net) == tag["net_sha256"] and order["direct_bypass_stage"] == 108,
            "wrong layout",
        )
    require(len(order["state"]) == 142, "state count")
    files["dut.v"] = net
    files["terminals.vh"] = terminals(order["state"][:64])
    for model in pins.CELLS:
        raw = (pins.CMOS / "verilog" / model).read_bytes()
        require(
            digest(raw) == pins.FIVE["files"]["verilog/" + model],
            "functional cell identity",
        )
        files[model] = raw
    return files, pins.compile_command("mapped", count)


def simulate(mode, level, batch):
    inputs, cmd = setup(mode, level, len(batch))
    inputs["commands.txt"] = b"".join(r[2] for r in batch)
    injections = 0 if level == "rtl" else 2 * len(batch)
    with tempfile.TemporaryDirectory(prefix="sv-clock-replay-") as d:
        folder = Path(d)
        for name, raw in inputs.items():
            with (folder / name).open("xb") as f:
                f.write(raw)
        for command in [cmd, ["vvp", "sim.vvp"]]:
            run = subprocess.run(
                command, cwd=folder, capture_output=True, timeout=7200, check=False
            )
            require(
                run.returncode == 0,
                (run.stdout + run.stderr)[-700:].decode(errors="replace"),
            )
        signature = (
            f"PASS shots={len(batch)} clocks={20 * len(batch)} injections={injections}"
        )
        require(
            run.stdout.splitlines().count(signature.encode()) == 1,
            "missing completion marker",
        )
        require(
            all((folder / n).read_bytes() == b for n, b in inputs.items()),
            "mutated fixture",
        )
        observed = (folder / "pins.bin").read_bytes()
    counts = inspect(batch, observed, level != "rtl")
    print(
        mode,
        level,
        "shots",
        len(batch),
        "injections",
        injections,
        "bytes",
        len(observed),
        flush=True,
    )
    return {
        "source_sha256": {name: digest(data) for name, data in inputs.items()},
        "n_bytes": len(observed),
        "response_sha256": digest(observed),
        "injections": injections,
        "counts": counts,
        "shots": len(batch),
    }


def run():
    sha, entries, histogram = roster()
    book = batches(entries)
    result = {}
    for mode, batch in book.items():
        phases = {step: simulate(mode, step, batch) for step in PHASES}
        require(
            phases["mapped"]["response_sha256"] == phases["routed"]["response_sha256"],
            "gate tiers disagree",
        )
        result[mode] = phases
    return {
        "schema": "silicon-verdict-108-visibility-1",
        "decision": "HOLD",
        "measurements": 0,
        "physical": False,
        "approved": False,
        "evidence": "functional_digital_simulation",
        "timing_simulation": False,
        "stimulus_csv_sha256": sha,
        "cases": len(entries),
        "cases_by_hidden_bits": histogram,
        "selected": [c.trial.id for c in entries if not c.problems],
        "negative_controls": [c.trial.id for c in entries if c.problems],
        "tiers": result,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--record",
        action="store_true",
        help="create the initial summary at a fresh path",
    )
    cli.add_argument(
        "--roster",
        action="store_true",
        help="check the commands without running Icarus",
    )
    args = cli.parse_args()
    if args.roster:
        require(not args.record, "roster alone cannot produce evidence")
        sha, entries, totals = roster()
        for mode, seq in batches(entries).items():
            print(mode, len(seq), "commands", totals, "input", sha)
        return
    summary = run()
    raw = formatted(summary)
    if args.record:
        with DEST.open("xb") as f:
            f.write(raw)
    require(DEST.read_bytes() == raw, "different simulation")
    print("Replayed both stage 108 orders and the visibility controls", digest(raw))


if __name__ == "__main__":
    main()
