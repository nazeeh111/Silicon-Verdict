"""Freeze one two-lane device and condition. This module cannot access equipment."""

import argparse
import gzip
from itertools import pairwise
from pathlib import Path

from bench.feedback import protocol as shared
from bench.model import digest, dumps, label, loads, names, positive, require, sha, utc
from firmware import tile_capture
from firmware.carrytile import trials

from . import read

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RECORDS = ROOT / "asic/carrytile/records"
COMMON = "6a7cfc0d88408afd118d7a0121cddd3acad8afbef53fa9a7a71fa9065bb7ca9b"
MODES = {
    "carryflipbase": "d4ea19cf6562b6d68d2d0df5db09f0a69b75d0e870fbec989a37fd296b712902",
    "carryfliptile": "f4463e9862e91203837a6c451a5c4d196f728971cdffd6dd2b904e4f911a7216",
    "carryrace": "89adda956a75189c0573df5f2283c2be962c9e32f0f06c2f5ec8e6b5afdaa55a",
    "carrybase": "f4718c7b1bb3841170f2715e260ccb92b10847acfc5c13f2f1843dc596579258",
    "carrytile": "56f864383941e3bb1cf02dcd4b54b52088d60541a54ed30006c22b6a93995723",
    "carryfliprace": "33770a92f2340c9030d1c6c8961940ae957a9aaf19a240007c36b8fb41d06363",
}
SIM = "synthetic_fixture"
DECLARED = "operator_declaration"
FILES = (
    "integrated.gds",
    "interface.md",
    "calibration.pdf",
    "timing.rpt",
    "signoff.md",
    "procedure.md",
)
FIELDS = (
    shared.SETTINGS
    + " source corner carrier_id registered_utc sample_count scan_settle_ps scan_hold_ps"
)
EXAMPLES = (249, 253, 257, 261)
TRIALS = tuple(trials())
BRANCHES = ("addition", "addition_held", "bypass", "bypass_held")
DIRECTIONS = ("rise", "fall")
COMPLEMENT = "complementary_pair"
SELECTOR = "sv-selector-pretest-1"
SELECTOR_MODES = ("carrytile-matched", "carryfliptile-matched")
PRELOADS = ("first", "second")


def canonical(doc):
    return (dumps(doc) + "\n").encode("ascii")


def strict(path):
    require(path.is_file() and not path.is_symlink(), "missing or linked " + path.name)
    return path.read_bytes()


def write(path, data):
    with path.open("xb") as f:
        f.write(data)


def controls(index):
    """Each index denotes an active arithmetic case with three matched controls."""
    require(
        type(index) is int and 0 <= index < len(TRIALS) and index % 4 == 1, "base trial"
    )
    return dict(zip(BRANCHES, (index, index - 1, index + 2, index + 1), strict=True))


def select(n):
    """Fixed finite reference frame. Scores do not enter the sampling key."""
    require(type(n) is int and 0 <= n <= 194, "reference sample size")
    frame = [i for i in range(1, 792, 4) if i not in EXAMPLES]
    order = sorted(frame, key=lambda i: digest(f"sv-stopped-ref-1/{i}".encode("ascii")))
    return [*EXAMPLES, *order[:n]]


def circuit(mode):
    require(type(mode) is str and mode in MODES, "layout")
    body = strict(RECORDS / (mode + ".json"))
    require(digest(body) == MODES[mode], "different routed circuit")
    return loads(body)


def estimates(mode, corner, indices):
    """Retain unavailable cases. Keep positions distinct from method identity."""
    require(corner in ("ff", "tt", "ss"), "library corner")
    doc = circuit(mode)
    common = gzip.decompress(strict(RECORDS / "common-input.json.gz"))
    require(digest(common) == COMMON, "common-input record changed")
    group = mode.replace("flip", "")
    side = read.GROUPS[group].index(mode)
    case = loads(common)["results"][group][corner]
    records = {tuple(row[:2]): row for row in case["strict"]["classes"]}
    require(len(records) == 66, "class population")
    result = {}
    for i in indices:
        indices_by_branch = controls(i)
        t = TRIALS[i]
        a, q = t.operands()
        row = records[t.carry, t.ones]
        forecasts = []
        for lane, method in enumerate(doc["methods"]):
            j = side * 2 + case["methods"].index(method)
            peak = case["peaks"][j]
            bits = row[8][j]
            loss = row[7][j]
            require(
                peak["mode"] == mode
                and peak["method"] == method
                and bool(bits) == (loss is not None),
                "target ordering",
            )
            forecasts.append(
                {
                    "lane": lane,
                    "method": method,
                    "target_bits": bits,
                    "selected_fs": None if loss is None else peak["score_fs"] - loss,
                }
            )
        gap = row[4 + side]
        if gap is not None:
            values = {p["method"]: p["selected_fs"] for p in forecasts}
            require(
                gap == values[case["methods"][0]] - values[case["methods"][1]],
                "signed estimate",
            )
        result[str(i)] = {
            "arm": "targeted" if i in EXAMPLES else "reference",
            "commands": indices_by_branch,
            "a": a,
            "q": q,
            "carry": t.carry,
            "ones": t.ones,
            "sign": DIRECTIONS[t.carry],
            "lanes": forecasts,
            "methods": case["methods"],
            "gap_fs": gap,
            "ordinal": None
            if gap is None
            else (0 if abs(gap) <= 50000 else (1 if gap > 0 else -1)),
        }
    return {
        "gds_sha256": doc["gds_sha256"],
        "net_sha256": doc["net_sha256"],
        "corner": corner,
        "class_data": COMMON,
        "comparison_limit_fs": 50000,
        "cases": result,
    }


def paired(cfg):
    if "preload_comparison" not in cfg:
        return False
    from .paired import SETTING

    require(cfg["preload_comparison"] in (SETTING, COMPLEMENT), "preload comparison")
    return True


def trial(event):
    if event[2] in BRANCHES:
        return controls(event[1])[event[2]], "original"
    from .paired import identify

    policy, branch = identify(event[2])
    return controls(event[1])[branch], policy


def validate(cfg):
    active = select(cfg.get("sample_count"))
    multiplier = 3 if paired(cfg) else 1
    if cfg.get("preload_comparison") == COMPLEMENT:
        multiplier = len(PRELOADS)
    validate_instrument(cfg, len(active) * len(BRANCHES) * multiplier)
    return active


def validate_instrument(cfg, arms):
    names(cfg, FIELDS + (" preload_comparison" if paired(cfg) else ""))
    require(
        cfg["source"] in (SIM, DECLARED) and label(cfg["carrier_id"]), "evidence class"
    )
    shared.validate_conditions(cfg, arms)
    if cfg.get("preload_comparison") == COMPLEMENT:
        require(
            cfg["repeats"] % 2 == 0, "complement requires balanced repetition pairs"
        )
    c = cfg["calibration"]
    require(
        utc(c["valid_from"]) <= utc(cfg["registered_utc"]) < utc(c["valid_until"]),
        "registration time",
    )
    require(
        all(
            type(cfg[k]) is int and cfg[k] > 0
            for k in ("scan_settle_ps", "scan_hold_ps")
        ),
        "scan aperture",
    )
    require(
        c["min_clock_mv"] + c["u_clock_mv"] <= c["low_max_mv"] - c["u_clock_mv"]
        and c["high_min_mv"] + c["u_clock_mv"] <= c["max_clock_mv"] - c["u_clock_mv"]
        and positive(c["max_sample_ps"])
        and c["max_sample_ps"] + c["u_ps"]
        <= min(cfg["scan_settle_ps"], cfg["scan_hold_ps"]),
        "unresolvable scope envelope",
    )
    levels = cfg["sweep_ps"]
    require(
        all(b - a > 2 * c["tolerance_ps"] for a, b in pairwise(levels)),
        "overlapping planned levels",
    )
    require(cfg["voltage_mv"] > cfg["tolerance_mv"], "supply interval")


def schedule(cfg, active):
    """Keep paired branches together. Randomize blocks and order within each block."""
    if paired(cfg):
        from .paired import schedule as schedule_matched

        if cfg["preload_comparison"] == COMPLEMENT:
            yield from schedule_matched(cfg, active, PRELOADS)
        else:
            yield from schedule_matched(cfg, active)
        return
    ref = cfg["calibration"]["reference_ps"]
    yield ["before", None, None, 0, ref]
    for side in (0, 1):
        for i in active if not side else reversed(active):
            for branch in BRANCHES if not side else reversed(BRANCHES):
                yield ["guard", i, branch, side, cfg["guard_ps"]]
        if side:
            break
        for rep in range(cfg["repeats"]):
            blocks = [(i, p) for i in active for p in cfg["sweep_ps"]]

            def key(data, rep=rep):
                return digest(canonical([cfg["seed"], rep, data]))

            for i, p in sorted(blocks, key=key):
                for branch in sorted(
                    BRANCHES, key=lambda k, i=i, p=p, key=key: key((i, p, k))
                ):
                    yield ["sample", i, branch, rep, p]
    yield ["after", None, None, 0, ref]


def action(event, plan=None):
    if plan is not None and plan.get("schema") == SELECTOR:
        from .selector import action as selector_action

        return selector_action(event, plan)
    if event[0] in ("before", "after"):
        return {"reference_ps": event[4]}
    i, policy = trial(event)
    if policy == "original":
        steps = tile_capture.sequence(TRIALS[i])
    elif policy in PRELOADS:
        from .complement.capture import program as complementary

        steps = complementary(i, policy)
    else:
        from .targets.stimulus import program

        steps = program(i, policy)
    require(len(steps) == 124 and sum(s.edge for s in steps) == 16, "driver shape")
    return {
        "trial": i,
        "period_ps": event[4],
        "steps": "".join(s.encode() for s in steps),
    }


def attachments(cfg, documents, gds_sha256):
    attached = {}
    if cfg["source"] == DECLARED:
        require(
            documents is not None and documents.is_dir() and not documents.is_symlink(),
            "integration documents",
        )
        for name in FILES:
            p = documents / name
            require(
                p.is_file() and not p.is_symlink() and p.stat().st_size > 0,
                "integration file " + name,
            )
            attached[name] = sha(p)
        require(
            len(set(attached.values())) == len(FILES)
            and attached["integrated.gds"] != gds_sha256,
            "distinct integrated evidence",
        )
    else:
        require(documents is None, "fixture must not bind an actual integration")
    return attached


def plan(cfg, documents=None):
    if cfg.get("layout") in SELECTOR_MODES:
        from .selector import plan as selector_plan

        return selector_plan(cfg, documents)
    active = validate(cfg)
    table = estimates(cfg["layout"], cfg["corner"], active)
    attached = attachments(cfg, documents, table["gds_sha256"])
    events = list(schedule(cfg, active))
    programs = {
        str(i): digest(
            "".join(s.encode() for s in tile_capture.sequence(TRIALS[i])).encode()
        )
        for j in active
        for i in controls(j).values()
    }
    require(len(programs) == 4 * len(active), "stimulus coverage")
    record = {
        "schema": "sv-tile-pretest-1",
        "approved": False,
        "device_verified": False,
        "config": cfg,
        "attachments": attached,
        "predictions": table,
        "protocol": "two edges, C1 AD, forward and reverse scans of both banks",
        "procedure": programs,
        "events": events,
        "decision": "HOLD",
    }
    if paired(cfg):
        if cfg["preload_comparison"] == COMPLEMENT:
            from .complement.capture import forecasts
        else:
            from .paired import forecasts
        return forecasts(record)
    return record


def open_plan(path, stamp, documents=None):
    body = strict(path)
    require(digest(body) == stamp, "wrong pretest hash")
    data = loads(body)
    require(
        body == canonical(plan(data["config"], documents)), "changed pretest record"
    )
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("settings", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--documents", type=Path)
    options = cli.parse_args()
    result = plan(loads(strict(options.settings)), options.documents)
    raw = canonical(result)
    write(options.out, raw)
    open_plan(options.out, digest(raw), options.documents)
    print(
        digest(raw),
        len(result["events"]),
        "events. HOLD. This file alone does not prove prior publication.",
    )
