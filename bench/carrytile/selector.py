"""Pretest and stopped-bank checks for the two 82% E matched controls.

Use the actual selected endpoints and launch signs from each layout.
The signed arithmetic estimate always comes from the zero-mask view.
No device interaction, power authorization or fabrication is provided.
"""

import json
from collections import Counter, defaultdict

from asic.carrytile.bypass import corpus, review
from asic.carrytile.bypass import population as pop
from bench.model import digest, require
from firmware.tile_capture import banks

from . import analysis
from . import protocol as p

VERSION = p.SELECTOR
# Deliberately outside the legacy D trial IDs.
FIRST = 10000
MODES = p.SELECTOR_MODES
METHODS = ("default", "neural")
ARMS = (*p.BRANCHES, "masked_addition", "masked_addition_held")
POLARITY = ("left_challenge", "right_challenge")
ENABLE = ("direct_only", "neural_only")
IDENTITY = POLARITY + ENABLE
MENU = "57889090daf6330e86637393bf05e905355eca7211619c486acba40b77d7eaf3"
SOURCE = "7d9e4c3df46c94e9dc7bdf0709c72e87d9b1f709"


def target(mode, corner, c, menu):
    """Minimize the larger loss with shared operands, respecting the two writes."""
    lanes = pop.sources()[mode, corner, c, "arithmetic-0"]
    maxima = [max(p.fs for p in lane) for lane in lanes]
    candidates = []
    for k in range(33):
        row = pop.row(mode, corner, c, k)
        if not row:
            continue
        pair, joint = row
        require(joint, "unmatched selector")
        loss = [m - t.fs for t, m in zip(pair[:2], maxima, strict=True)]
        candidates.append((max(loss), sum(loss), k, pair))
    require(candidates, "no common target")
    loss, _, k, pair = min(candidates)
    for complement in (0, corpus.MASK):
        for selector, word in menu[k]:
            q = word ^ complement
            if selector == pair.selector and pop.seen(pair, q):
                return q ^ ((1 << k) - 1), q, c, loss
    raise ValueError("missing shared witness")


def predict(mode, corner, methods, a, q, c, loss=None):
    z = a ^ q
    k = (z ^ (z + 1)).bit_length() - 1
    record = pop.row(mode, corner, c, k)
    require(not record or record[1], "missing matching bypass view")
    pair = record[0] if record else None
    sel = pair.selector if pair else 0
    lanes = []
    for lane, m in enumerate(methods):
        t = pair[lane] if pair else None
        active = t is not None and (q >> t.bit) & 1 == t.initial
        if t:
            require(
                ((a + q + c) >> t.bit) & 1
                == t.initial
                != ((a + q + 1 - c) >> t.bit) & 1,
                "inconsistent sum direction",
            )
        b = pop.sources()[mode, corner, c, f"bypass-{sel}"][lane][t.bit] if t else None
        lanes.append(
            {
                "lane": lane,
                "method": m,
                "target_bits": [t.bit] if active else [],
                "nominated": t.bit if t else None,
                "initial": t.initial if t else None,
                "selected_fs": t.fs if t else None,
                "bypass_fs": b.fs if b else None,
            }
        )
    visible = all(t["target_bits"] for t in lanes)
    by_name = {z["method"]: z["selected_fs"] for z in lanes}
    gap = by_name["default"] - by_name["neural"] if pair else None
    ordinal = (
        (0 if abs(gap) <= pop.MARGIN else (1 if gap > 0 else -1)) if visible else None
    )
    require(loss is None or visible, "designed witness missing")
    return {
        "arm": "reference" if loss is None else "targeted",
        "a": a,
        "q": q,
        "carry": c,
        "ones": k,
        "selector": sel,
        "lanes": lanes,
        "methods": list(METHODS),
        "gap_fs": gap,
        "ordinal": ordinal,
        "shortfall_fs": loss,
        "eligibility": "visible" if visible else ("hidden" if pair else "unranked"),
    }


def forecasts(cfg):
    mode, corner = cfg["layout"], cfg["corner"]
    require(mode in MODES and corner in review.LABELS, "E layout or timing corner")
    doc = review.delivered(mode)
    data = (review.HOME / "schedules.json").read_bytes()
    require(digest(data) == MENU, "selector inputs")
    menu = json.loads(data)["portable"]
    cases = [target(mode, corner, c, menu) for c in (0, 1)]
    cases.extend(pop.inputs(cfg["sample_count"]))
    return {
        "scope": "bare_macro_endpoint_directions",
        "source_revision": SOURCE,
        "timing_sha256": pop.TABLE,
        "menu_sha256": MENU,
        "gds_sha256": doc["gds_sha256"],
        "net_sha256": doc["net_sha256"],
        "spef_sha256": doc["spef_sha256"],
        "corner": corner,
        "comparison_limit_fs": pop.MARGIN,
        "cases": {
            str(i): predict(mode, corner, doc["methods"], *t)
            for i, t in enumerate(cases, FIRST)
        },
    }


def schedule(cfg, indices):
    reference = cfg["calibration"]["reference_ps"]
    yield ["before", None, None, 0, reference]
    for side in (0, 1):
        if side == 1:
            for rep in range(cfg["repeats"]):

                def order(value, rep=rep):
                    return digest(p.canonical([cfg["seed"], rep // 2, value]))

                blocks = [(i, v) for i in indices for v in cfg["sweep_ps"]]
                for i, v in sorted(blocks, key=order, reverse=bool(rep % 2)):
                    arms = sorted(
                        ARMS,
                        key=lambda b, i=i, v=v, order=order: order((i, v, b)),
                        reverse=bool(rep % 2),
                    )
                    for arm in arms:
                        yield ["sample", i, arm, rep, v]
        guards = [(None, k) for k in IDENTITY] + [(i, b) for i in indices for b in ARMS]
        for i, b in reversed(guards) if side else guards:
            yield ["guard", i, b, side, cfg["guard_ps"]]
    yield ["after", None, None, 0, reference]


def command(case, arm):
    if arm in POLARITY:
        return corpus.Command(0, 0, 1, (0x9F, 0xAF)[POLARITY.index(arm)])
    require(arm in ARMS, "E arm")
    mask = case["selector"] << 4 if arm.startswith(("bypass", "masked_addition")) else 0
    return corpus.Command(
        case["a"],
        case["q"],
        case["carry"],
        15
        | mask
        | (128 if arm.startswith("bypass") else 0)
        | (64 if arm.endswith("_held") else 0),
    )


def steps(case, arm):
    if arm not in ENABLE:
        return command(case, arm).steps()
    # Keep the original all-lane corpus immutable. For an identity guard
    # change only the two writes to setting C0, once per enabled method.
    ctrl = (0x81, 0x82)[ENABLE.index(arm)]
    seq = corpus.Command(0, 0, 0, 0x8F).steps()
    require(
        [i for i, q in enumerate(seq) if q.op == 192] == [12, 13], "arming sequence"
    )
    return tuple(q._replace(data=ctrl) if q.op == 192 else q for q in seq)


def answers(layout, case, arm):
    if arm not in ENABLE:
        return banks(corpus.scans(command(case, arm)))
    require(layout in MODES, "wrong lane order")
    method = ENABLE.index(arm)
    # Starting at zero, only the named method's register captures ones.
    lane = method ^ MODES.index(layout)
    mask = 0x80 | (1 << method)
    pre = bytes(20) + bytes([0xA4, mask, 0, 0, 0, 0, 0xE1])
    words = bytes(4 * lane) + b"\xff" * 4 + bytes(4 * (1 - lane))
    post = words + bytes(12) + bytes([0xA5, mask, 255, 255, 0xAD, 0, 0xE4])
    return pre, post


def action(event, pretest):
    kind, i, arm, _, period = event
    if kind in ("before", "after"):
        return {"reference_ps": period}
    case = pretest["predictions"]["cases"].get(str(i))
    require((i is None and kind == "guard") == (arm in IDENTITY), "challenge routing")
    sequence = steps(case, arm)
    require(
        len(sequence) == 124 and sum(s.edge for s in sequence) == 16, "program shape"
    )
    return {
        "layout": pretest["config"]["layout"],
        "case": i,
        "arm": arm,
        "period_ps": period,
        "steps": "".join(s.encode() for s in sequence),
    }


def plan(cfg, documents):
    n = cfg.get("sample_count")
    require(
        type(n) is int and 0 <= n <= pop.N and "preload_comparison" not in cfg,
        "E reference count or policy",
    )
    p.validate_instrument(cfg, len(ARMS) * (2 + n))
    require(cfg["repeats"] % 2 == 0, "balanced order requires even repeats")
    forecast = forecasts(cfg)
    attached = p.attachments(cfg, documents, forecast["gds_sha256"])
    events = list(schedule(cfg, range(FIRST, FIRST + 2 + n)))
    pretest = {
        "schema": VERSION,
        "config": cfg,
        "events": events,
        "attachments": attached,
        "predictions": forecast,
        "decision": "HOLD",
        "device_verified": False,
        "approved": False,
        "protocol": "E1/E4 stopped banks, two C1 AD edges, indexed arming commands",
    }
    # One signature per guard, including coincident programs. Only the pulse spacing changes in a sweep.
    pretest["procedure"] = [
        digest(p.canonical(action(e, pretest)))
        for e in events
        if e[0] == "guard" and e[3] == 0
    ]
    require(
        len(pretest["procedure"]) == len(IDENTITY) + len(ARMS) * (n + 2),
        "missing procedures",
    )
    return pretest


def observe(raw, event, plan):
    kind, i, arm, _, _ = event
    case = plan["predictions"]["cases"].get(str(i))
    require(
        kind in ("guard", "sample") and ((i is None) == (arm in IDENTITY)),
        "unknown device event",
    )
    pre, want = answers(plan["config"]["layout"], case, arm)
    actual, post = banks(raw)
    require(actual == pre, "wrong E preload or tag")
    require(
        post[8:22] == want[8:22] and post[24:] == want[24:], "wrong E control or status"
    )
    if kind == "guard" or arm.endswith("_held"):
        require(post == want, "E challenge, guard or held capture")
    xor = [
        int.from_bytes(post[j : j + 4], "little")
        ^ int.from_bytes(want[j : j + 4], "little")
        for j in (0, 4)
    ]

    def ref(r):
        return int.from_bytes(r[22:24], "little")

    failed = []
    for lane in (0, 1):
        bits = case["lanes"][lane]["target_bits"] if case else []
        failed.append(bool(xor[lane] & (1 << bits[0])) if bits else None)
    return {
        "raw": raw.hex(),
        "word_xor": xor,
        "target_failed": failed,
        "reference": ref(post),
        "reference_xor": ref(post) ^ ref(want),
    }


def summarize(plan, rows):
    cfg, forecasts = plan["config"], plan["predictions"]
    require(
        plan["schema"] == VERSION and len(rows) == len(plan["events"]),
        "incomplete E experiment",
    )
    groups = defaultdict(list)
    refs = Counter()
    for r in rows:
        kind, i, arm, _, _ = r["event"]
        if kind == "sample":
            groups[i, arm].append(r)
            refs[f"{r['reference']:04X}"] += 1
    cases, counts = analysis.groups_report(cfg, forecasts, groups)
    for index, out in cases.items():
        info = forecasts["cases"][index]
        out.update(
            eligibility=info["eligibility"],
            selector=info["selector"],
            shortfall_fs=info["shortfall_fs"],
        )
        i = int(index)
        for key, branch in (
            ("masked_selected", "masked_addition"),
            ("bypass_selected", "bypass"),
        ):
            active = groups[i, branch]
            require(
                len(active) == len(cfg["sweep_ps"]) * cfg["repeats"],
                "missing selector measurements",
            )
            estimates = {
                t["method"]: analysis.interval(active, t["lane"], "selected")
                for t in info["lanes"]
            }
            out["endpoints"][key] = {
                "methods": estimates,
                **analysis.ordering(METHODS, estimates, None),
            }
        out["rail"]["masked_addition"] = analysis.energy(
            groups[i, "masked_addition"], groups[i, "masked_addition_held"], cfg
        )
    return {
        "schema": "sv-selector-analysis-1",
        "decision": "HOLD",
        "device_verified": False,
        "physical_claim": False,
        "approved": False,
        "source": cfg["source"],
        "layout": cfg["layout"],
        "chip": cfg["device_id"],
        "condition": cfg["condition_id"],
        "pretest": digest(p.canonical(plan)),
        "events": len(rows),
        "cases": cases,
        "counts": counts,
        "sample_reference_bitmaps": dict(refs),
        "notes": [
            "Only arithmetic at selector zero is compared to the archived arithmetic forecast.",
            "A hidden or unavailable endpoint has no scored order.",
            "Both branches include the measurement circuit. No energy is assigned to an individual adder.",
            "Individual repeats are not independent devices.",
        ],
    }


def artificial(plan, event):
    """Inject asymmetric thresholds only in a synthetic recording."""
    require(plan["config"]["source"] == p.SIM, "synthetic only")
    kind, i, arm, _, period = event
    c = plan["predictions"]["cases"].get(str(i))
    before, correct = answers(plan["config"]["layout"], c, arm)
    out = bytearray(correct)
    held = arm.endswith("_held")
    current = 100 if held else (106 if arm == "bypass" else 111)
    if kind == "sample" and not held:
        for lane, x in enumerate(c["lanes"]):
            threshold = (44000, 56000)[lane] if arm != "bypass" else 42000
            if period < threshold:
                bit = x["nominated"]
                if bit is None:
                    continue
                pos = 4 * lane + bit // 8
                mask = 1 << (bit % 8)
                out[pos] = (out[pos] & ~mask) | (before[pos] & mask)
        if period <= 47000:
            out[22:24] = b"\x2d\x81"
    return before, bytes(out), current
