"""Authenticate the direct electrical connection and decline incomplete comparisons."""

import argparse
import json
from itertools import pairwise, product

from asic.recurrence import archives, stage
from characterization.library import verify
from characterization.transient import cone, integrity, sampling
from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import audit, joint, pad_audit, replay, trace
from . import references as ref

HOME = trace.HOME / "joint"
PINS = {
    "ss-slice-refined": (
        "ecd06a41b8519cb38935eb72c9383cbf882668d4879783b8ade58e4aab5669c3",
        "0f2794434a6334e2cd584ce70cebf0a924dc15711c884a385c32acd6f2ec4518",
    ),
    "ff-slice-refined": (
        "e610ed6cb7b02f31cc56df5d351c4191331b06ff319fd534cc30503f15eea262",
        "f1e39f853198c80a1a3f49bfb9d98f79b7fda3a8dd340f17cb6486956f5be967",
    ),
    "ss-slice-probe": (
        "393735011073756eb9c61bbb728ebfa5619cd43b578cc9bb61924c76e9ccf628",
        "1a2514556e16c8023de26f1e5435b0414f9c6eb34df3665fa9c62d97e8401302",
    ),
    "ff-slice-probe": (
        "e235d7c0b22d6e05e41f7a34256bf09f5e99b401d85715077333bdad5fe2a640",
        "1a0f71058e0fc36e4ad0cd44bd265a86da6c9742e233518ba9fba2b67dee0a91",
    ),
    "ss-slice-guard": (
        "3f2d22b45881cca449de494cde960ef77c873bdd54c04e76b80a4f00537db2fc",
        "4914be4acb50aa972c360857d00eeba3741cade27f03e3bc658be666fdc011d7",
    ),
    "ff-slice-guard": (
        "9966bdc9d41ef5ada811b9991b3d39cbc44e165a454dc08d6a95b0313ba781e3",
        "64bdb5ea9403d5c1eb86cd94cd13247cbd7a7ee50d7be18c39de5a5b3f3391f0",
    ),
    "tt-slice-refined": (
        "56b24534029784fee6520ee323013dbf2ed2b40d5ab3fa5ff87e127bfb453835",
        "0b3ad391c4f38c9e95676d099cbde70e55968af5d2ad9d6d23dee42a1347e09d",
    ),
    "tt-slice-guard": (
        "f2141ad655390122d3e1977fabe69b99ce7c2c03d21397a28ce8bc83164f90e6",
        "f70711e7cfe302950fc74bb94dbb54e5675af65c67a95416bf3c73931b3a460a",
    ),
    "tt-slice-probe": (
        "ab253a41d074357cdf4a1f99b6bae8784e53c9af0e9fb55b7adf514ab87a178a",
        "487ce105757752b9c6736d9c68dedd667b64f8e62ece9b203f73821115ca84c1",
    ),
}
MODES = ("guard", "probe", "refined")
ANCHOR = "high-current-"
COMBINATIONS = ["-".join(k) for k in product(sim.VIEWS, joint.SIZES, MODES)]


def order(clock):
    up, down = clock["rises_fs"], clock["falls_fs"]
    series = [z for p in zip(up, down) for z in p]
    return len(up) == len(down) == 5 and all(b > a for a, b in pairwise(series))


def verify_record(result):
    """Read the bus oracle and pulse list separately from the simulator."""
    table = result["checkpoints"]
    scored = result["decision"]
    bits = (
        sorted(joint.TARGETS + joint.REFS)
        if result["size"] == "slice"
        else list(range(124))
    )
    top = table["nets"]["clk"]
    require(
        table["path"]["clk"] == table["terminal"]
        and table["period_ps"]
        == (
            5000
            if result["mode"] == "guard"
            else joint.moment.PREDICT[result["corner"]]
        )
        and set(table["idle"]) == {"idle_half", "idle_project"}
        and set(table["integral_aj"]) == {"current", "clock_current", "io_current"},
        "pulse inventory",
    )
    for r in table["nets"].values():
        require(order(r) is r["ordered"], "clock order")
    require(scored == joint.decision(table, bits), "inconsistent joint decision")
    require(
        all(
            len(row) == 4
            and all(x is None or (type(x) is int and x in (0, 1)) for x in row)
            for row in table["states"].values()
        ),
        "register levels",
    )
    ideal = [stage.words(205, 2, j) for j in range(3)]
    failed = [[], [], []]
    unresolved = []
    for bit in bits:
        want = [(row[bit // 8] >> (bit % 8)) & 1 for row in ideal]
        readings = table["states"][str(bit)]
        if readings[:2] != want[:2]:
            failed[0].append(bit)
        a, b = readings[2:]
        if bit in joint.REFS and (a, b) != (want[-1], want[-1]):
            failed[1].append(bit)
        if a is None or a != b:
            unresolved.append(bit)
        elif a != want[-1]:
            failed[2].append(bit)
    require(
        failed == [scored[k] for k in ("initial_errors", "control_errors", "wrong")]
        and unresolved == scored["ambiguous"],
        "bus reconstruction",
    )
    if scored["qualified"]:
        delivered = table["terminal"]
        require(
            top["rises_fs"][-2:] == delivered["rises_fs"]
            and top["falls_fs"][-2:] == delivered["falls_fs"]
            and top["rises_fs"][-1] + 3300000 <= (table["window_ps"][1] + 200) * 1000,
            "coverage or source mismatch",
        )
    require(
        scored["all_bits"]
        is (scored["qualified"] and not any(failed) and not unresolved)
        and replay.stable(scored) == scored["classification"],
        "invalid word or classification",
    )


def correlate(points):
    """More than the correct count is needed for one-to-one edge attribution."""
    source = points["nets"]["clk"]
    if not all(r["ordered"] for r in points["nets"].values()):
        return ["clock_count"]
    bad = []
    for k, w in points["nets"].items():
        if k == "clk":
            continue
        ref, other = (w, source) if k == "pad" else (source, w)
        for edge in ("rises_fs", "falls_fs"):
            pairs = zip(ref[edge], other[edge], strict=True)
            if not all(a < b for a, b in pairs):
                bad.append(k + "/" + edge)
    return bad


def layout(
    corner,
    size,
    mode,
    raw=False,
    fetch=False,
    create=False,
    cache=None,
    *,
    gmin_pins=None,
    clocks=False,
):
    tag = joint.tag(corner, size, mode)
    key = tag.removeprefix("joint-")
    gmin = gmin_pins is not None
    path = (HOME.parent / "gmin" if gmin else HOME) / corner / size / mode
    name = tag + "-score.json"
    file = tag + ".json"
    method = "transient-joint"
    pin, analysis = (gmin_pins if gmin else PINS).get(key, ("", ""))
    require(key in COMBINATIONS, "unknown job")
    require(create and raw or (not create and (raw or not fetch)), "raw data needed")
    receipt = path / (method + ".json")
    require(digest(receipt.read_bytes()) == pin or (create and not pin), "job pin")
    doc, r = archives.read(method, [name], prefix=integrity.PREFIX, root=path)
    scored = doc[name]
    inventory = integrity.bind(r)
    integrity.versions(scored["tools"])
    require(
        set(inventory) == {"pilot.json", file, name}
        and scored["schema"] == "sv-joint-clock-1"
        and scored["prior"] == digest(joint.PLAN.read_bytes())
        and scored["other"] == pad_audit.load()["extra_models"]
        and scored["physical"] is scored["approved"] is False
        and scored["evidence"] == joint.LABEL
        and [scored[k] for k in ("name", "corner", "size", "mode")]
        == [tag, corner, size, mode]
        and inventory[file] == scored["raw_sha256"],
        "joint claim or identity",
    )
    verify_record(scored)
    store = path / "grid.json"
    if raw:
        if cache is None:
            cache = {}
        if "base" not in cache:
            verify(fetch)
            ref.verify(fetch)
            drive = joint.drive
            drive.surface.verify()
            cache["base"] = cone.evidence.record("two", fetch)
        if size not in cache:
            cache[size] = joint.circuit(cache["base"], size)
        original = archives.raw(r, method, fetch)
        case = json.loads(original[integrity.PREFIX + file])
        deck, cols, meta = joint.configure(cache[size], corner, size, mode)
        if "recording" in case:
            require(
                case["recording"]
                == {"mode": "output-columns-only", "original": digest(deck.encode())},
                "different recording-only baseline",
            )
            deck = joint.restrict_recording(deck, cols, meta)
        if gmin:
            from . import startup

            require("recording" in case, "uncontrolled solver recording")
            deck = startup.replay(tag, deck, case)
        else:
            require(
                "matrix" not in case and "matrix_log" not in case,
                "mixed linear solvers",
            )
        require(
            case["physical"] is case["approved"] is False
            and case["evidence"] == joint.LABEL
            and case["columns"] == cols
            and case["network"] == meta
            and case["input_sha256"] == digest(deck.encode())
            and case.get("solver_messages", []) in ([], integrity.STEPS),
            "joint circuit mismatch",
        )
        rows = sim.parse(sim.unpack(case["trace"]), cols)
        require(
            len(rows) == case["rows"] == scored["rows"]
            and joint.score(rows, cols, meta)
            == {k: scored[k] for k in ("checkpoints", "decision")},
            "joint trace does not yield posted observations",
        )
        w = scored["checkpoints"]
        saved = sampling.verify(rows, cols, meta, w, joint=True)
        summary = {
            "protocol": sampling.PROTOCOL,
            "source": inventory[file],
            "solver": bool(case.get("solver_messages")),
            "sensitivity": saved,
            "deck": digest(deck.encode()),
            "physical": False,
            "approved": False,
        }
        if gmin:
            summary.update(
                initialization=case["matrix"], diagnostics=case["matrix_log"]
            )
        if create and not store.exists():
            with store.open("xb") as f:
                f.write(formatted(summary))
        require(store.read_bytes() == formatted(summary), "changed joint grid result")
    require(
        digest(store.read_bytes()) == analysis or (create and not analysis),
        "grid identity",
    )
    report = json.loads(store.read_bytes())
    if gmin:
        from . import console, matrix, recording, startup

        opt = report["initialization"]
        require(
            opt
            == {
                "protocol": matrix.PLAN,
                "selective": recording.table()[tag]["selective_sha256"],
                "message": matrix.SELECTED,
                "limit_seconds": matrix.LIMIT,
                "start": startup.PIN,
                "console": console.policy(),
            },
            "missing solver receipt",
        )
        startup.checked(report["diagnostics"])
        require(
            report["solver"] is (startup.RETRY[0] in report["diagnostics"]["sequence"]),
            "mismatched DC recovery",
        )
    else:
        require(
            "initialization" not in report and "diagnostics" not in report,
            "wrong solver",
        )
    checked = report["sensitivity"]
    require(
        report["source"] == inventory[file]
        and report["approved"] is report["physical"] is False
        and report["protocol"] == sampling.PROTOCOL
        and checked["checked"] + checked["unavailable"] == joint.SIZES[size][0] * 4,
        "incomplete sample set",
    )
    out = {
        "run": r["pin"],
        "name": file,
        "raw_sha256": inventory[file],
        "score": scored["decision"],
        "report": report,
        "terminal": scored["checkpoints"]["terminal"],
        "timing": correlate(scored["checkpoints"]),
        "states": scored["checkpoints"]["states"],
        "registers": joint.SIZES[size][0],
        "rows": scored["rows"],
    }
    if clocks:
        out["clocks"] = scored["checkpoints"]["nets"]
    if create:
        print("PIN", key, digest(receipt.read_bytes()), digest(store.read_bytes()))
        print(key, scored["rows"], out["score"], out["timing"], checked, flush=True)
    return out


def contrast(group):
    """Score the selected bits only after checking the whole guard."""
    require(not (group.keys() - set(MODES)), "unknown joint condition")
    missing = [m for m in MODES if m not in group]
    note = {
        "missing": missing,
        "decision": "withheld",
        "flags": [],
        "max_change_fs": None,
        "changed_bits": [],
    }
    if missing:
        return {**note, "flags": ["incomplete"]}
    errors = note["flags"]
    for k, v in group.items():
        result = v["score"]
        if not result["qualified"]:
            errors.append(k + "_unqualified")
        if v["timing"]:
            errors.append(k + "_timing")
        if not v["report"]["sensitivity"]["stable"]:
            errors.append(k + "_grid")
        if k == "guard" and not result["all_bits"]:
            errors.append("guard_incorrect")
    a, b = (group[m] for m in ("probe", "refined"))
    if (
        a["score"]["qualified"] != b["score"]["qualified"]
        or a["score"]["observed"] != b["score"]["observed"]
    ):
        errors.append("changed_classification")
    if all(x["terminal"]["status"] == "pair" for x in (a, b)):
        base, fine = (audit.measurements(x["terminal"]) for x in (a, b))
        shift = max(abs(k - j) for k, j in zip(base, fine, strict=True))
        note["max_change_fs"] = shift
        if shift > 10000:
            errors.append("clock_shift")
    else:
        errors.append("missing_pair")
    note["changed_bits"] = sorted(
        int(k) for k, row in a["states"].items() if row != b["states"][k]
    )
    if any(k in joint.TARGETS for k in note["changed_bits"]):
        errors.append("changed_primary_state")
    if a["score"]["classification"] in ("invalid", "ambiguous"):
        errors.append("uncertain_target")
    if not errors:
        note["decision"] = a["score"]["classification"]
    return note


def compare(corner, oneway, panels):
    """Separate the closure contrast from the simultaneous source/preparation change."""
    direct = "direct-" + corner
    match = ANCHOR + corner
    answer = {
        "direct": "withheld",
        "replay": "withheld",
        "closure": "withheld",
        "vs_replay": {},
        "groups": {},
        "input_ps": joint.moment.PREDICT[corner],
    }
    if oneway:
        require(
            direct in oneway["supported"] and match in oneway["supported"],
            "unmatched replay",
        )
        answer.update(
            direct=oneway["supported"][direct], replay=oneway["supported"][match]
        )

    def status(a, b):
        if "withheld" in (a, b):
            return "withheld"
        return "different" if a != b else "same"

    answer["direct_vs_replay"] = status(answer["direct"], answer["replay"])
    for size in joint.SIZES:
        trial = contrast(panels.get(size, {}))
        answer["groups"][size] = trial
        answer["vs_replay"][size] = status(answer["replay"], trial["decision"])
    small, big = [answer["groups"][k]["decision"] for k in ("slice", "bank")]
    answer["closure"] = status(small, big)
    return answer


def check(raw=False, fetch=False):
    verified = {}
    cache = {}
    for key in PINS:
        verified[key] = layout(*key.split("-"), raw, fetch, cache=cache)
    require(
        len({item["run"]["run"] for item in verified.values()}) == len(verified),
        "duplicate solver job",
    )
    one = replay.inspect() if replay.PINS else {}
    results = {}
    for c in sim.VIEWS:
        side = {}
        for size in joint.SIZES:
            group = {}
            for m in MODES:
                key = f"{c}-{size}-{m}"
                if key in verified:
                    group[m] = verified[key]
            side[size] = group
        results[c] = compare(c, one.get(c), side)
    return {
        "schema": "sv-joint-audit-1",
        "physical": False,
        "approved": False,
        "records": verified,
        "results": results,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--create", action="append", choices=COMBINATIONS)
    a = p.parse_args()
    if a.create:
        cases = {}
        for case in a.create:
            layout(*case.split("-"), True, a.fetch, True, cases)
    else:
        result = check(a.raw or a.fetch, a.fetch)
        for c, row in result["results"].items():
            print(c, row)
