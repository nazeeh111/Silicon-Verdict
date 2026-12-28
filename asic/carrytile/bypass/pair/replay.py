"""Check and optionally simulate the two proposed RTL projects entirely offline."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK = "8cdaa40565a92c5a0aff37ec83d9c92f1c70c393586829d44aafeecf7983cc20"
# Commits both slot assignments and the historical, unmodified view hashes.
BINDING = "836d31f9e0f7239dce33446c17571312618594e0d03b620997638505a6aca15f"
OLD = "tt_um_silicon_verdict"
SLOTS = ("carrytile-matched", "carryfliptile-matched")
TOPS = ("tt_um_sv_e_dn", "tt_um_sv_e_nd")
HELPERS = ("sv_default", "sv_neural", "sv_skip8", "sv_stagger")
SHOTS = 1200
STEPS = 124
READS = 108
PER_REQUEST = 6 * STEPS
# The original host requests and responses, one pair of digests per slot.
STREAMS = (
    (
        "c3913be4db0e55f7aaa9c21e6a5fb70b7fd55fcb68aa89c65a3230af079e9772",
        "c4725773a300183adc14ef1d962f6041b47d28534cfa602c1847d2b986362a51",
    ),
    (
        "54a9b7a196ebbf6cb809332e260fbd452d718b09bc6a863bccb7ef6be29f3228",
        "592d92902ff0d3b2f09b0fc56749a43bca33ed7de95ec059b77ab636cefa0333",
    ),
)
# First position differing from the independent record. Zero-based byte
# offsets span the interleaved forward and reverse reads of both slots.
FAULTS = (
    ("baseline", None, None),
    ("crossed", 4 * READS + 54, None),
    ("both on slot 0", 5 * READS + 54, None),
    ("both on slot 1", 4 * READS + 54, None),
    ("third C1", 54 + 25, 69),
    ("clock on stopped read", None, 70),
)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def rename(raw, slot, name, *, reverse=False):
    """Substitute complete identifiers. All other bytes must survive round trip."""
    if name not in ("src/project.v", "info.yaml", "test/tb.sv"):
        return raw
    top = TOPS[slot]
    pairs = [(OLD, top, 1)]
    if name == "src/project.v":
        pairs += [
            (token, top + token[2:], count)
            for token, count in zip(HELPERS, (2, 2, 1, 1), strict=True)
        ]
    for old, new, count in pairs:
        if reverse:
            new, old = old, new
        check(new.encode() not in raw, "name collision " + new)
        pattern = rb"(?<![\w$])" + old.encode() + rb"(?![\w$])"
        raw, n = re.subn(pattern, new.encode(), raw)
        check(n == count, "identifier count for " + old)
    return raw


# Bits 17 and 16 of each host word are reset_n and "request an edge".
# The low two bytes are opcode and data. Each stopped scan reads 00..1A
# and then 1A..00 without another edge.
ADDRESSES = tuple(range(27)) + tuple(reversed(range(27)))
SCAN = [0x20000 | (address << 8) for address in ADDRESSES]
LOAD = [0x94, 0x95, 0x96, 0x97, 0x90, 0x91, 0x92, 0x93, 0x98, 0xC0, 0xC0]


def reference(slot, request):
    """Decode one guard with integer arithmetic, independent of the HDL and corpus."""
    steps = [int(s, 16) for s in request.splitlines()]
    check(len(steps) == STEPS and steps[:3] == [0x10000] * 3, "reset")
    check(steps[14:68] == SCAN and steps[70:] == SCAN, "stopped scan")
    check(steps[68:70] == [0x3C1AD] * 2, "launch and capture")
    check(
        [x >> 8 for x in steps[3:14]] == [0x300 + code for code in LOAD],
        "load addresses",
    )
    data = bytes(x & 255 for x in steps[3:14])
    a, q, initial, setting = data[:4], data[4:8], data[8], data[9]
    check(initial in (0, 1) and data[10] == setting, "arming")
    carry = initial ^ int(not (setting & 0x40))
    total = (int.from_bytes(a, "little") + int.from_bytes(q, "little") + carry) % (
        1 << 32
    )
    result = bytearray()
    for lane in (0, 1):
        enabled = setting & (1 << (lane ^ slot))
        if not enabled:
            result.extend(q)
        elif setting & 0x80:
            value = carry ^ ((setting >> (4 + lane)) & 1)
            result.extend(bytes([255 * value]) * 4)
        else:
            result.extend(total.to_bytes(4, "little"))
    pre = q + q + bytes(8) + a + bytes([0xA4 | initial, setting, 0, 0, 0, 0, 0xE1])
    taps = 255 * carry
    post = (
        bytes(result)
        + bytes(8)
        + a
        + bytes([0xA4 | (initial << 1) | carry, setting, taps, taps, 0xAD, 0, 0xE4])
    )
    return pre + pre[::-1] + post + post[::-1]


def validate_stream(slot, requests, expected):
    check(len(requests) == SHOTS * PER_REQUEST, "request length")
    check(len(expected) == SHOTS * READS, "reply length")
    check((sha(requests), sha(expected)) == STREAMS[slot], "changed reference stream")
    for i in range(SHOTS):
        program = requests[i * PER_REQUEST : (i + 1) * PER_REQUEST]
        reply = expected[i * READS : (i + 1) * READS]
        check(reference(slot, program) == reply, f"slot {slot}, guard {i}")


def interleave(blocks, size):
    a, b = blocks
    check(len(a) == len(b) == size * SHOTS, "incomplete slot")
    return b"".join(x[i : i + size] for i in range(0, len(a), size) for x in blocks)


def verify(root):
    raw = (root / "projects.json").read_bytes()
    check(sha(raw) == LOCK, "project registry")
    original = json.loads(raw)["inputs"]
    manifest = json.loads((root / "pair.json").read_bytes())
    check(
        manifest["decision"] == "HOLD"
        and manifest["approved"] is manifest["physical"] is False
        and manifest["evidence"] == "rtl_fixture"
        and manifest["integrated_views"] is None,
        "unsupported claim",
    )
    check(
        manifest["order"] == list(SLOTS) and set(manifest["sources"]) == set(SLOTS),
        "slot assignment",
    )
    check(
        set(manifest)
        == {
            "schema",
            "files",
            "sources",
            "decision",
            "physical",
            "approved",
            "order",
            "evidence",
            "integrated_views",
        }
        and manifest["schema"] == "sv-e-pair-1",
        "manifest fields",
    )
    binding = json.dumps(
        manifest["sources"], sort_keys=True, separators=(",", ":")
    ).encode()
    check(sha(binding) == BINDING, "historical or proposed identity changed")
    names = {
        "LICENSE",
        "NOTICE",
        "benchmark/trace/upstream/LICENSE",
        "README.md",
        "projects.json",
        "pair_tb.sv",
        "replay.py",
    }
    for mode in SLOTS:
        names.update(mode + "/" + name for name in original[mode]["files"])
        names.update("streams/" + mode + ext for ext in (".txt", ".bin"))
    check(set(manifest["files"]) == names, "incomplete file inventory")
    for name, digest in manifest["files"].items():
        path = root / name
        check(path.resolve() == path and root in path.parents, "unsafe path")
        check(sha(path.read_bytes()) == digest, "changed " + name)
    sources, requests, expected = [], [], []
    for slot, mode in enumerate(SLOTS):
        record = manifest["sources"][mode]
        check(
            record["top"] == TOPS[slot]
            and record["slot"] == slot
            and record["methods"] == original[mode]["methods"],
            "identity",
        )
        for name, digest in original[mode]["files"].items():
            proposed = (root / mode / name).read_bytes()
            restored = rename(proposed, slot, name, reverse=True)
            check(sha(restored) == digest, "cannot restore " + mode + "/" + name)
            if name == "src/project.v":
                sources.append((restored, proposed))
        requests.append((root / "streams" / (mode + ".txt")).read_bytes())
        expected.append((root / "streams" / (mode + ".bin")).read_bytes())
        validate_stream(slot, requests[-1], expected[-1])
    print("Both designs restored. Integer replay matches all 259,200 archived bytes.")
    return sources, interleave(requests, PER_REQUEST), interleave(expected, READS)


def command(args, folder):
    result = subprocess.run(
        args,
        cwd=folder,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=180,
    )
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed\n" + result.stdout[-1000:])
    return result.stdout


STATE = {
    "armed": 1,
    "pending": 1,
    "done": 1,
    "invalid": 1,
    "setting": 8,
    "extra": 8,
    "token": 8,
    "operand": 32,
    "carry": 1,
    "previous": 1,
    "captured": 16,
    "q0": 32,
    "q1": 32,
}
PINS = {
    "ui_in": 8,
    "uio_in": 8,
    "rst_n": 1,
    "ena": 1,
    "clk": 1,
    "uo_out": -8,
    "uio_out": -8,
    "uio_oe": -8,
}


def expose_state(module):
    """Cut each D flip-flop once, keeping all aliases on the original Q net."""
    ports = module["ports"]
    check(
        {
            k: len(p["bits"]) * (1 if p["direction"] == "input" else -1)
            for k, p in ports.items()
        }
        == PINS,
        "unexpected interface",
    )
    clock = ports["clk"]["bits"]
    nets, cells = module["netnames"], module["cells"]
    next_bits = {}
    for k, cell in list(cells.items()):
        if cell["type"] != "$dff":
            check(
                "ff" not in cell["type"].lower()
                and "latch" not in cell["type"].lower()
                and "mem" not in cell["type"].lower(),
                "unsupported storage",
            )
            continue
        pins = cell["connections"]
        check(
            pins["CLK"] == clock and int(cell["parameters"]["CLK_POLARITY"], 2) == 1,
            "unexpected register clock",
        )
        for q, d in zip(pins["Q"], pins["D"], strict=True):
            check(type(q) is int and q not in next_bits, "duplicate register driver")
            next_bits[q] = d
        del cells[k]
    current = []
    for name, width in STATE.items():
        bits = nets[name]["bits"]
        check(len(bits) == width, "register width " + name)
        current.extend(bits)
    check(
        len(current) == len(set(current)) == len(next_bits) == 142
        and set(current) == set(next_bits),
        "register inventory",
    )
    following = [next_bits[q] for q in current]
    for name, direction, bits in (
        ("sv_current", "input", current),
        ("sv_next", "output", following),
    ):
        check(name not in nets and name not in ports, "state name collision")
        ports[name] = {"direction": direction, "bits": bits}
        nets[name] = {"hide_name": 0, "bits": bits, "attributes": {}}


def transition(tmp, top, *, reject=False):
    # Avoid matching internal aliases and arbitrary, unrelated initial states.
    extract = f"""read_verilog -DSV_CARRY_LOGIC original.v proposed.v
proc
flatten {OLD} {top}
opt_clean
write_json state.json"""
    command(["yosys", "-Q", "-T", "-p", extract], tmp)
    modules = json.loads((tmp / "state.json").read_bytes())["modules"]
    pair = {k: modules[k] for k in (OLD, top)}
    for mod in pair.values():
        expose_state(mod)
    (tmp / "transition.json").write_text(json.dumps({"modules": pair}))
    # Reset establishes equality from arbitrary power-up state. The miter then
    # compares all 142 next bits and all 24 output bits at every common state.
    # A failed -verify exits before printing the model on older Yosys.
    # Ask for the actual counterexample on the negative control instead.
    goal = (
        "sat -prove trigger 0 -show trigger"
        if reject
        else "sat -verify -prove trigger 0"
    )
    script = f"""read_json transition.json
sat -verify -set rst_n 0 -prove sv_next 0 {OLD}
miter -equiv -flatten {OLD} {top} comparison
hierarchy -check -top comparison
opt_clean
{goal} comparison"""
    log = command(["yosys", "-Q", "-T", "-p", script], tmp)
    check(
        log.count("no model found: SUCCESS!") == (1 if reject else 2),
        "expected a reset proof and a separate transition check",
    )
    check(
        log.count("model found: FAIL!") == int(reject),
        "expected a counterexample only for the enable swap " + log[-480:],
    )


def prove(sources, tmp):
    for slot, (original, proposed) in enumerate(sources):
        top = TOPS[slot]
        (tmp / "original.v").write_bytes(original)
        (tmp / "proposed.v").write_bytes(proposed)
        transition(tmp, top)
        broken, count = re.subn(
            rb"capture && setting\[([01])\]",
            lambda m: b"capture && setting[%d]" % (1 - int(m[1])),
            proposed,
        )
        check(count == 2 and broken != proposed, "enable mutation")
        (tmp / "proposed.v").write_bytes(broken)
        transition(tmp, top, reject=True)
        print(
            top,
            "reset, 142 next-state bits and 24 outputs proved. Enable swap rejected.",
        )


def first_difference(a, b):
    check(len(a) == len(b), "lost or excess samples")
    return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)


def compare(fault, actual, expected, edges):
    check(0 <= fault < len(FAULTS), "unknown fault")
    name, byte, tick = FAULTS[fault]
    count = 2 * SHOTS if fault == 0 else 8
    target = bytes(int(i < 14 or i in (68, 69)) for i in range(STEPS)) * count
    check(len(expected) == count * READS, "reply count")
    obs = (first_difference(actual, expected), first_difference(edges, target))
    check(obs == (byte, tick), f"{name} unexpected discrepancy {obs}")
    if tick is not None:
        check(
            edges == target[:tick] + bytes([target[tick] + 1]) + target[tick + 1 :],
            "unexpected edge shape",
        )
    if fault in (1, 2, 3):
        # Crossed or aliased enable maps change only the two captured words
        # on each affected post-fire scan. They leave the polarity checks intact.
        swapped = bytearray(expected)
        for i in range(4, 8):
            alternate = 1 - i % 2 if fault == 1 else fault - 2
            other = (i - i % 2 + alternate) * READS
            swapped[i * READS : (i + 1) * READS] = expected[other : other + READS]
        check(actual == swapped, "unexpected selector response")
    elif fault == 4:
        third = bytearray(expected)
        third[54 + 25] = third[54 + 53 - 25] = 1
        check(actual == third, "unexpected C1 response")
    return (
        f"{name} | first differing reply byte {byte if byte is not None else 'none'} | "
        f"first differing clock step {tick if tick is not None else 'none'}"
    )


def simulate(root, fixture, tmp):
    _, requests, expected = fixture
    inputs = []
    for i, mode in enumerate(SLOTS):
        # Each staged project also has to pass its own original scoreboard.
        folder = tmp / mode
        folder.mkdir()
        for rel in ("src/project.v", "test/tb.sv", "test/xunit.py"):
            (folder / Path(rel).name).write_bytes((root / mode / rel).read_bytes())
        log = command(
            [sys.executable, "-B", "xunit.py", "-DSV_CARRY_LOGIC", "project.v"], folder
        )
        check("PASS trials=576 checks=16704 guards=18" in log, "project scoreboard")
        print(TOPS[i], "576 individual trials passed.")
        inputs.append(mode + "/project.v")
    (tmp / "pair_tb.sv").write_bytes((root / "pair_tb.sv").read_bytes())
    command(
        [
            "iverilog",
            "-g2012",
            "-DSV_CARRY_LOGIC",
            "-s",
            "pair_tb",
            "-o",
            "pair.vvp",
            *inputs,
            "pair_tb.sv",
        ],
        tmp,
    )
    for fault in range(len(FAULTS)):
        shots = 2 * SHOTS if fault == 0 else 8
        folder = tmp / ("case-" + str(fault))
        folder.mkdir()
        (folder / "requests.txt").write_bytes(requests[: shots * PER_REQUEST])
        log = command(["vvp", "../pair.vvp", f"+fault={fault}"], folder)
        check(
            f"PASS shots={shots} sampled={shots * READS} clocks=" in log,
            "fixture stopped",
        )
        actual = (folder / "actual.bin").read_bytes()
        edges = (folder / "clocks.bin").read_bytes()
        result = compare(fault, actual, expected[: shots * READS], edges)
        if fault == 0:
            print(
                f"{shots} alternating transactions, {sum(edges)} rising edges,",
                len(actual),
                "reply bytes verified.",
                sha(actual),
            )
        else:
            print(result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--prove",
        action="store_true",
        help="compare pre- and post-rename RTL with Yosys",
    )
    p.add_argument(
        "--simulate",
        action="store_true",
        help="run both projects and the pair with Icarus Verilog",
    )
    args = p.parse_args()
    fixture = verify(HERE)
    if args.prove or args.simulate:
        with tempfile.TemporaryDirectory(prefix="sv-e-pair-") as work:
            tmp = Path(work).resolve()
            if args.prove:
                prove(fixture[0], tmp)
            if args.simulate:
                simulate(HERE, fixture, tmp)
    print(
        "HOLD. Logic fixture only. No device access, layout approval or measured timing."
    )


if __name__ == "__main__":
    main()
