"""Walk the delivered netlist backwards, independently of the selection tracer."""

import re
from functools import cache

from characterization.crossmap.independent import (
    FULL,
    OPS,
    State,
    mask_hash,
    population,
)
from manufacturing.records import digest, formatted, require

from ..period import backwards
from .check import groups


def expect(w, bit):
    """Old/new Q and D at the second edge of a held 0xd0 transaction."""
    p = re.fullmatch(r"(?:(lane_\d+)\.)?([.a-z0-9_]+)\[(\d)\]", w)
    require(p and int(p[3]) < 8, "unknown storage signal " + w)
    bank, key, k = p[1], p[2], int(p[3])
    if bank is None:
        if key.startswith("monitor.") or key == "edges":
            if key == "edges":
                require(k in (3, 7), "unexpected carry")
                code = (int(k == 7), 7)
            else:
                require(key in ("monitor.lo", "monitor.hi"), "unrecognized monitor")
                code = (int(key.endswith("hi")), k)
            high, index = code
            return tuple(
                FULL * ((n >> (index + high * 8)) & 1) for n in (0x3F, 0x7F, 0xFF)
            )
        require(key in ("a0", "a1", "b0", "b1"), "wrong data register")
        j = k + 8 * (key[0] == "b")
        mask = population(j).before ^ (FULL if key[1] == "1" and j == bit else 0)
        return (mask,) * 3
    lane = int(bank[5:])
    if key in ("a_q", "b_q"):
        j = k + 8 * (key == "b_q")
        src = population(j).before
        dest = src ^ (FULL if bit == j else 0)
        return src, dest, dest
    require(key == "sampled" and 0 <= lane <= 14, "unexpected lane")
    if 2 <= lane <= 13:
        return None
    shared = population(k).before
    if lane in (1, 14):
        shared ^= population(k + 8).before
    change = bit == k or lane != 0 and bit == k + 8
    return shared, shared, shared ^ (FULL if change else 0)


def verify_control(path, mask, value, driver):
    """Prove a path and its side inputs over every old word represented by mask."""
    _, reg, op, pins = driver[path["register"]]
    require(op == "Q" and path["capture_d"] == reg + "/D", "wrong control capture")
    wire = pins["D"]
    sink = reg + "/D"
    sides = {}
    cases = {}
    for j in reversed(range(len(path["path"]))):
        name, old, start, end = path["path"][j]
        _, cell, port, inputs = driver[wire]
        state = value(wire)
        require(
            name == wire
            and old in (0, 1)
            and start == cell + "/" + port
            and end == sink
            and (state.before & mask) == old * mask
            and (state.after & mask) == (1 - old) * mask,
            "wrong control transition",
        )
        if j == 0:
            require(port == "Q" and start == path["launch_q"], "wrong control launch")
            break
        arc, pin = path["path"][j - 1][3].split("/")
        require(port != "Q" and arc == cell and pin in inputs, "wrong arc")
        for key, peer in inputs.items():
            if key == pin:
                continue
            u = value(peer)
            require(
                (u.hi ^ u.lo) & mask == 0 and (u.before & mask) in (0, mask),
                "control side not constant on class",
            )
            sides[cell + "/" + key] = peer
            cases[cell + "/" + key] = int(bool(u.before & mask))
        wire = inputs[pin]
        sink = arc + "/" + pin
    require(
        path["path"] and sides == path["side"] and cases == path["case"],
        "wrong pin cases",
    )


def logic_check(raw, logic):
    driver = backwards.design(raw)
    for bit, row in enumerate(logic["census"]):
        states = {w: expect(w, bit) for w, (_, _, q, _) in driver.items() if q == "Q"}
        refs = {k: v for k, v in states.items() if v is not None}
        gates = set()

        @cache
        def value(w, refs=refs, gates=gates):
            if w in ("rst_n", "ena"):
                return State(FULL)
            if p := re.fullmatch(r"(ui|uio)_in\[(\d)\]", w):
                return State(FULL if p[1] == "uio" and (0xD0 >> int(p[2])) & 1 else 0)
            kind, cell, out, pins = driver[w]
            if out == "Q":
                require(w in refs, "arithmetic capture dependency")
                a, b, _ = refs[w]
                return State(a, b)
            gates.add(cell)
            if kind in ("tiehi", "tielo"):
                return State(FULL if kind == "tiehi" else 0)
            require(kind in OPS, "unknown primitive")
            return OPS[kind](**{k: value(v) for k, v in pins.items()})

        log = []
        moves = []
        for w in sorted(refs):
            data = driver[w][3]["D"]
            state = value(data)
            active = state.before ^ state.after
            require(
                (state.before, state.after) == refs[w][1:]
                and (state.hi ^ state.lo) == active
                and active in (0, FULL),
                "uncertified stable register or wrong value " + w,
            )
            if active:
                moves.append(w)
            log.append(
                [
                    w,
                    data,
                    65536 - active.bit_count(),
                    active.bit_count(),
                    mask_hash(FULL),
                ]
            )
        require(
            len(log) == 304
            and row["switching"] == moves
            and row["gates"] == len(gates)
            and digest(formatted(log)) == row["endpoint_sha256"],
            "different register census",
        )
        for mask, cls in zip(groups(bit), row["classes"], strict=True):
            for k in cls["controls"]:
                verify_control(logic["controls"][k], mask, value, driver)
        value.cache_clear()


def audit(files, raw, prior, plan, parts, census, name):
    def verify_mask(k, o, b, mask):
        out = []
        for i, g in enumerate(groups(b)):
            active = g & mask
            if not active:
                continue
            out.append(
                [
                    i,
                    (active & -active).bit_length() - 1,
                    active.bit_count(),
                    mask_hash(active),
                ]
            )
        require(
            out == parts[k][f"{o}_{b}_{mask_hash(mask)}"], "incorrect control stratum"
        )

    from ..period.model import LAYOUTS
    from . import delay

    require(digest(raw) == prior["netlist_sha256"], "different netlist")
    logic_check(raw, plan["logic"])
    print(name, "304 controls verified on all 16 launch bits", flush=True)
    backwards.recount(
        raw, LAYOUTS[name], plan["comparisons"], census, verify_mask=verify_mask
    )
    delay.audit(files, raw, prior, plan)
