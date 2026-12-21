"""Build the article's quantitative tables and vector figures from pinned records."""

import argparse
import gzip
import hashlib
import json
from decimal import Decimal as Dec
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CORNERS = {"ff": "Fast", "tt": "Typical", "ss": "Slow"}
NAMES = ("default", "neural", "skip8", "stagger")
REPEATS = ("carryjoint", "carryflipjoint", "carryjoint60", "carryflipjoint60")
SINGLE = (
    "carrytile",
    "carryfliptile",
    "carryrace",
    "carryfliprace",
    "carrybase",
    "carryflipbase",
)


def require(value, msg):
    if not value:
        raise ValueError(msg)


def read(name):
    return json.loads((ROOT / name).read_bytes())


def num(v, divisor=1000, places=3):
    q = Fraction(v) / divisor
    return f"{Dec(q.numerator) / Dec(q.denominator):.{places}f}"


def ps(v, places=3):
    return "$" + num(v, 1000, places) + r"\ps$"


def percent(v, places=4):
    return num(Fraction(v) * 100, 1, places) + r"\%"


def row(*items):
    return " & ".join(map(str, items)) + r" \\"


def command(k, value):
    return "\\newcommand{\\" + k + "}{" + str(value) + "}\n"


def load_study():
    study = read("asic/carrytile/records/comparison.json")
    joint = {
        k: read(f"asic/carryjoint/records/{k}/assessment.json") for k in ("64", "60")
    }
    wire = read("manufacturing/loading/fill-comparison.json")
    trace = read("benchmark/trace/scores.json")
    for q in [study, *joint.values(), wire, trace]:
        require(q["physical"] is q["approved"] is False, "evidence class")
    require(
        joint["64"]["summary"]["all_electrically_eligible"] is False
        and joint["60"]["summary"]["all_electrically_eligible"] is True,
        "exclusion changed",
    )
    for name in SINGLE:
        t = study["layouts"][name]
        folder = ROOT / "asic/carrytile/records/timing" / name.replace("flip", "")
        for c, info in t["corners"].items():
            raw = gzip.decompress((folder / f"{name}-{c}.rpt.gz").read_bytes())
            require(hashlib.sha256(raw).hexdigest() == info["source"], "path digest")
            body = json.loads(raw)
            for i, method in enumerate(t["methods"]):
                endpoints = [
                    r
                    for v in body["arithmetic"].values()
                    for r in v
                    if 32 * i <= r["end"] < 32 * (i + 1)
                ]
                require(
                    len(endpoints) == 64
                    and max(r["period_fs"] for r in endpoints)
                    == info["scores"]["period_fs"][method],
                    "changed program score",
                )
    return study, joint, wire, trace


def policies(trace, macros):
    labels = {
        "default": "Direct synthesis",
        "neural": "Neural proposal",
        "skip8": "Fixed Skip 8",
        "ticks": "Unit-delay settling",
        "period": "Mapped period",
        "product": "Mapped product",
        "fitted": "Fitted product",
    }

    def figures(k):
        return trace["arms"][k]["all"]["policy"]

    ref = trace["arms"]["reference"]
    require(
        ref["all"]["same_choice"] == 12
        and Fraction(ref["all"]["mean_change"]) == 0
        and ref["eligible"]["size"] == 10,
        "prediction comparison",
    )
    pair = ref["all"]["pairs"]
    for key, n, ties in (("product/cost", 32, 11), ("fitted/cost", 31, 8)):
        q = pair[key]
        require(
            q["opposite"] == n
            and sum(q.values()) == 613
            and sum(v for k, v in q.items() if k.startswith("tie")) == ties,
            "reference pairs",
        )
    pc = figures("reference")
    ec = ref["eligible"]["policy"]
    a23 = trace["cases"]["addsub-23"]["decisions"]
    macros.update(
        mappedMean=percent(pc["product"]["mean"]),
        periodMean=percent(pc["period"]["mean"]),
        exceptionCost=percent(a23["product"]["regret"], 3),
        exceptionPeriod=percent(a23["period"]["regret"], 3),
        eligibleMean=percent(ec["product"]["mean"]),
        eligiblePeriod=percent(ec["period"]["mean"]),
    )
    require(
        Fraction(pc["product"]["mean"]) * 12 == Fraction(a23["product"]["regret"]),
        "cost attribution",
    )
    macros["policyRows"] = "\n".join(
        row(
            name,
            *(
                num(Fraction(figures(g)[k]["mean"]) * 100, 1, 4)
                for g in ("reference", "stress", "remainder")
            ),
            pc[k]["optimal"],
        )
        for k, name in labels.items()
    )


def repeated(joint, macros):
    rows = []
    labels = ("64\\% primary", "64\\% exchange$^*$", "60\\% primary", "60\\% exchange")
    for name, label in zip(REPEATS, labels, strict=True):
        study = joint["60" if name.endswith("60") else "64"]
        doc = study["layouts"][name]
        if rows:
            rows.append(r"\addlinespace[2.5pt]")
        for j, (c, corner) in enumerate(CORNERS.items()):
            ranked = doc["corners"][c]["rank"]
            cost = ranked["cost_fs"]
            require(
                ranked["winners"] == ["skip8"]
                and ranked["neural_minus_skip8_fs"] == cost["neural"] - cost["skip8"],
                "repeated decision",
            )
            rows.append(
                row(
                    label if not j else "",
                    corner,
                    *(num(cost[k], 10**6) for k in NAMES),
                    "$" + num(cost["neural"] - cost["default"]) + "$",
                )
            )
    macros["jointRows"] = "\n".join(rows)
    retry = joint["60"]
    t = retry["exchanges"]["tt"]["default vs neural"]
    high = retry["exchanges"]["ss"]["neural vs stagger"]
    require(
        t["primary_fs"] > 0 > t["exchange_fs"]
        and not high["resolved"]
        and high["reversal"],
        "direction of reversal",
    )
    coverage = retry["summary"]["paths"]
    margins = [
        v
        for layout in retry["layouts"].values()
        for corner in layout["corners"].values()
        for view in corner["views"].values()
        for v in view["headroom_fs"].values()
    ]
    require(len(margins) == 48 and min(margins) > 50000, "calibration range")
    macros.update(
        jointLead=ps(t["primary_fs"]),
        jointLoss=ps(-t["exchange_fs"]),
        closeGap=ps(abs(high["primary_fs"])),
        copySpread=ps(retry["summary"]["max_copy_spread_fs"]),
        refGuard=ps(min(margins)),
        retryMissing=coverage["no_pair"],
        refWitness=coverage["reference_endpoints"],
        allWitness=f"{coverage['either_panel']:,}",
    )
    require(
        coverage["paths"] == 3072
        and coverage["stress_endpoints"] == 2211
        and coverage["taps_strict"] == 12
        and coverage["within_range"] == 48,
        "path census",
    )
    for key, n in (("64", 3), ("60", 4)):
        results = joint[key]["summary"]
        require(
            results["exchange_reversals"] == n and results["resolved_reversals"] == 3,
            "carried decisions",
        )


def single(study, macros):
    rows = []
    fits = []
    for c, label in CORNERS.items():
        values = study["corners"][c]
        fit = values["position"]
        if rows:
            rows.append(r"\addlinespace[2.5pt]")
        for j, (p, edge) in enumerate(
            zip(values["contrasts"], ("D--N", "N--S", "D--S"), strict=True)
        ):
            i, k = p["methods"]
            a, b = (
                study["layouts"][SINGLE[2 * j + offset]]["corners"][c]["scores"][
                    "period_fs"
                ]
                for offset in range(2)
            )
            u, v = a[i] - a[k], b[i] - b[k]
            require(
                [u, v] == fit["oriented_fs"][j]
                and [u, v] == [p["primary_fs"], p["exchange_fs"]],
                "lane order",
            )
            require(
                p["reversal"] == (j == 0) and p["resolved"], "unexpected sign change"
            )
            rows.append(
                row(
                    label if not j else "",
                    edge,
                    *(
                        "$" + num(y) + "$"
                        for y in (u, v, Fraction(u + v, 2), Fraction(u - v, 2))
                    ),
                )
            )
        require(
            Fraction(fit["minimum_fs"]) > 25000
            and Fraction(fit["minimum_fs"]) < Fraction(fit["without_slot_fs"]),
            "position result",
        )
        fits.append(
            row(
                label,
                *(
                    "$" + num(fit[k]) + "$"
                    for k in (
                        "cycle_fs",
                        "without_slot_fs",
                        "slot_cost_fs",
                        "minimum_fs",
                    )
                ),
            )
        )
    corner = study["corners"]["tt"]
    dn = corner["contrasts"][0]
    role = corner["position"]
    require(Fraction(role["minimum_fs"]) == Fraction(1403429, 8), "typical fit")
    documents = [read(f"asic/carrytile/records/{name}.json") for name in SINGLE]
    util = [d["cell_utilization"] for d in documents]
    fractions = read("asic/carrytile/records/logic/tile-screen.json")["rows"]
    require(all(x["same_area"] for x in fractions.values()), "inconsistent sizing")
    require(
        study["statistics"]["increasing"] == 36
        and study["statistics"]["skip8_wins"] == 12,
        "instrument results",
    )
    macros.update(
        twoArea=percent(fractions["01"]["gross_fraction"], 1),
        threeArea=percent(fractions["012"]["gross_fraction"], 1),
        lowUtil=percent(min(util), 2),
        highUtil=percent(max(util), 2),
        minHold=ps(round(min(x["hold_slack_ns"] for x in documents) * 1e6)),
        tileRows="\n".join(rows),
        modelRows="\n".join(fits),
        tileFirst=num(dn["primary_fs"]) + r"\ps",
        tileSecond=num(dn["exchange_fs"]) + r"\ps",
        tileLoss=ps(dn["primary_to_exchange_loss_fs"]),
        tileReverseLoss=ps(dn["exchange_to_primary_loss_fs"]),
        tileResidual=ps(role["minimum_fs"], 6),
    )
    for label, x in zip(("roleDN", "roleNS", "roleDS"), role["role_fs"], strict=True):
        macros[label] = num(x, 1000, 4) + r"\ps"
    for key, name in (
        ("arithmetic", "tileArithmeticMargin"),
        ("bypass", "tileBypassMargin"),
    ):
        margins = [
            v[key][k]["margin_fs"]
            for m in study["layouts"].values()
            for s in m["corners"].values()
            for v in s["views"].values()
            for k in m["methods"]
        ]
        require(len(margins) == 72 and min(margins) > 50000, "unbracketed maximum")
        macros[name] = "$" + num(min(margins), 10**6, 3) + r"\ns$"
    return documents


def wires(wire, macros):
    data = wire["pooled_by_layout_wire"]["data"]
    excl = wire["layouts"]["carryflipjoint"]["populations"]["data"]
    m = data["first_by_strict"]
    require(
        sum(map(sum, m)) == data["count"] and data["opposite"] == m[0][-1] + m[-1][0],
        "opposite signs",
    )
    require(
        all(
            s["identity"]["strict_sign_forecast"]
            and s["identity"]["different_fill_multisets"]
            for s in wire["layouts"].values()
        ),
        "changed fill comparison",
    )
    macros.update(
        wireOpposite=data["opposite"],
        wireCount=f"{data['count']:,}",
        wireTies=data["ties_changed"],
        wireEligibleOpposite=data["opposite"] - excl["opposite"],
        wireEligibleCount=f"{data['count'] - excl['count']:,}",
    )


def put(x, y, contents):
    return f"\\put({x:.2f},{y:.2f})" + "{" + contents + "}"


def label(x, y, t, align=""):
    return put(
        x, y, r"\makebox(0,0)" + ("[" + align + "]" if align else "") + "{" + t + "}"
    )


def contrast(study, joint):
    # Axis is Neural minus Direct throughout. The underlying single-tile
    # record uses the inverse convention. Read the raw scores again here.
    a = [
        r"\begingroup\setlength{\unitlength}{1pt}\footnotesize",
        r"\begin{picture}(454,213)",
    ]

    def scale(x):
        return 275 + x / 1000 * 0.123

    a.append(put(scale(-50000), 35, r"\color{rulegray!42}\rule{12.3pt}{153pt}"))
    for v in range(-1200, 1201, 400):
        x = scale(v * 1000)
        a.append(
            put(
                x,
                35,
                r"\color{"
                + ("black!65" if v == 0 else "rulegray")
                + r"}\linethickness{0.35pt}\line(0,1){153}",
            )
        )
        a.append(label(x, 25, f"${v}~".replace("~", "$")))
    a.append(label(275, 8, "Neural minus Direct (ps)"))
    a.append(label(1, 201, r"\textbf{Assignment}", "l"))
    a.append(label(127, 201, r"\textcolor{navy}{\textbf{Primary}}", "l"))
    a.append(put(118, 201, r"\color{navy}\makebox(0,0){\large$\bullet$}"))
    a.append(
        put(
            196,
            201,
            r"\color{rust}\linethickness{0.85pt}\makebox(0,0){\framebox(5,5){}}",
        )
    )
    a.append(label(205, 201, r"\textcolor{rust}{\textbf{Exchanged}}", "l"))
    a.append(label(447, 201, r"\scriptsize Center band $\pm50\ps$", "r"))
    for pos, key in enumerate(("64", "60", "tile")):
        y = 181 - 53 * pos
        title = ("4 tiles, 64\\%*", "4 tiles, 60\\%", "1 tile, 76\\%")[pos]
        a.append(label(1, y - 16, r"\textbf{" + title + "}", "l"))
        if pos:
            a.append(
                put(0, y + 10, r"\color{rulegray}\linethickness{0.35pt}\line(1,0){449}")
            )
        for j, (c, name) in enumerate(CORNERS.items()):
            y0 = y - 16 * j
            a.append(label(79, y0, name, "l"))
            if key == "tile":
                pair = [
                    study["layouts"][name]["corners"][c]["scores"]["period_fs"]
                    for name in SINGLE[:2]
                ]
            else:
                pair = [
                    joint[key]["layouts"][name]["corners"][c]["rank"]["cost_fs"]
                    for name in (REPEATS[:2] if key == "64" else REPEATS[2:])
                ]
            values = [v["neural"] - v["default"] for v in pair]
            require(
                all(abs(x) < 1200000 for x in values) and min(values) < 0 < max(values),
                "figure scope",
            )
            p, q = map(scale, values)
            a.append(
                put(
                    min(p, q),
                    y0,
                    r"\color{black!65}\linethickness{0.75pt}\line(1,0){"
                    + f"{abs(q - p):.2f}"
                    + "}",
                )
            )
            a.append(put(p, y0, r"\color{navy}\makebox(0,0){\large$\bullet$}"))
            a.append(put(q, y0, r"\color{white}\makebox(0,0){\rule{5pt}{5pt}}"))
            a.append(
                put(
                    q,
                    y0,
                    r"\color{rust}\linethickness{0.85pt}\makebox(0,0){\framebox(5,5){}}",
                )
            )
    return "\n".join(a + [r"\end{picture}\endgroup", ""])


def placement(docs):
    a = [
        r"\begingroup\setlength{\unitlength}{1pt}\footnotesize",
        r"\begin{picture}(454,200)",
    ]
    marks = {
        "default": r"\color{navy}\makebox(0,0){$\bullet$}",
        "neural": r"\color{rust}\rule{2.6pt}{2.6pt}",
    }
    for i, d in enumerate(docs[:2]):
        x0 = 10 + 230 * i
        y0 = 34
        a.append(
            label(x0 + 101, 196, r"\textbf{" + ("Exchanged" if i else "Primary") + "}")
        )
        sites = d["placement"]
        require(
            sites["extent_nm"] == [202080, 154980]
            and len(sites["state_origins_nm"]) == 142,
            "floorplan",
        )
        a.append(put(x0, y0, r"\color{black!70}\framebox(202.08,154.98){}"))
        points = sites["state_origins_nm"]
        for x, y, _ in [*points[64:], *sites["calibration_origins_nm"].values()]:
            a.append(
                put(
                    x0 + x / 1000,
                    y0 + y / 1000,
                    r"\color{black!34}\makebox(0,0){\rule{1.15pt}{1.15pt}}",
                )
            )
        for j, (x, y, _) in enumerate(points[:64]):
            name = d["methods"][j // 32]
            adj = 1.30 if name == "neural" else 0
            a.append(put(x0 + x / 1000 - adj, y0 + y / 1000 - adj, marks[name]))
    a.append(put(21, 15, marks["default"]))
    a.append(label(29, 15, "Direct", "l"))
    a.append(put(92, 13.7, marks["neural"]))
    a.append(label(102, 15, "Neural", "l"))
    a.append(put(172, 15, r"\color{black!34}\makebox(0,0){\rule{1.8pt}{1.8pt}}"))
    a.append(label(180, 15, "Other registers and reference cells", "l"))
    a.append(put(362, 15, r"\linethickness{1pt}\line(1,0){40}"))
    a.append(label(410, 15, r"$40\,\mu$m", "l"))
    return "\n".join(a + [r"\end{picture}\endgroup", ""])


def common_inputs(study, macros):
    """Verify the link from signed branch reports to the matched-input table."""
    base = ROOT / "asic/carrytile/records"
    raw = (base / "common-input.json.gz").read_bytes()
    require(
        hashlib.sha256(raw).hexdigest()
        == "662a7c1861f9c8105b2ef2a59c0bc1c0e45ae3b1e1d61db693a7182d8da75905",
        "conditional records",
    )
    common = json.loads(gzip.decompress(raw))
    direct = read("asic/carrytile/records/direct/results.json")
    for body in (common, direct):
        require(
            body["physical"] is body["approved"] is False
            and body["decision"] == "HOLD",
            "simulation evidence",
        )
    require(common["threshold_fs"] == 50000, "changed resolution")
    total = 0
    words = 0
    simultaneous = 0
    visible = 0
    for name, rows in common["results"].items():
        for corner, record in rows.items():
            for p in record["peaks"]:
                orig = study["layouts"][p["mode"]]["corners"][corner]["scores"]
                require(
                    p["score_fs"] == orig["period_fs"][p["method"]]
                    and p["assignment_strict"]
                    and p["loss_fs"] == 0,
                    "a peak lost its stable witness",
                )
                visible += 1
            cases = record["strict"]["classes"]
            require(
                {(i[0], i[1]) for i in cases}
                == {(a, k) for a in range(2) for k in range(33)}
                and len(cases) == 66
                and all(i[2] == (1 << (64 - min(i[1] + 1, 32))) for i in cases)
                and sum(i[2] for i in cases) == 1 << 65,
                "launch space",
            )
            costs = [v[6] for v in cases if v[6] is not None]
            require(
                min(costs) == record["strict"]["closest"]["max_loss_fs"], "bad minimum"
            )
            simultaneous += int(min(costs) == 0)
            total += 1
            if (name, corner) == ("carrytile", "tt"):
                words = sum(v[2] for v in cases if v[6] is None)
                require(words == 2**64, "incomplete class weight")
    require((total, simultaneous, visible) == (9, 5, 36), "conditioned census")
    pair = common["results"]["carrytile"]["tt"]["strict"]
    require(
        pair["closest"]["carry"] == 1 and pair["closest"]["ones"] == 32, "closest class"
    )
    require(not pair["maxima"]["joint"]["classes"] and words == 2**64, "simultaneity")
    pins = direct["totals"]
    require(
        all(
            not body["differences"] and not body["missing"]
            for body in direct["reports"].values()
        )
        and len(direct["examples"]) == 12
        and pins["predicted"] == pins["matched"]
        and pins["control_differences"] == pins["strict_violations"] == 0,
        "port observation mismatch",
    )
    blocks = []
    for k in (31, 32):
        (obs,) = [r for r in pair["classes"] if r[:2] == [1, k]]
        gaps = obs[4:6]
        for m, value in zip(("carrytile", "carryfliptile"), gaps, strict=True):
            check = [
                (idx, g, ok)
                for design, idx, count, g, ok in direct["examples"]
                if m == design and count == k
            ]
            require(
                sorted(check) == [(j, value, True) for j in range(3)], "port example"
            )
        require(all(len(b) == 1 for b in obs[8]), "unique matched maximizer")
        bits = [v[0] for v in obs[8]]
        blocks.append(
            row(
                r"\code{" + f"{(1 << k) - 1:08X}" + "}",
                k,
                f"{bits[0]}/{bits[1]}",
                f"{bits[2]}/{bits[3]}",
                *[f"${num(g)}$" for g in gaps],
                f"${num(obs[6])}$",
            )
        )
        if k == 32:
            require(gaps[0] < -50000 and gaps[1] > 50000, "common reversal changed")
            macros["commonLead"] = ps(abs(gaps[0]))
            macros["commonLoss"] = ps(gaps[1])
            macros["commonMiss"] = ps(obs[6])
    macros["commonRows"] = "\n".join(blocks)
    for key, attr in [
        ("portTests", "paired_paths"),
        ("rawBytes", "read_bytes"),
        ("heldBits", "control_bits"),
        ("inputHits", "predicted"),
        ("strictHits", "strict"),
    ]:
        macros[key] = f"{pins[attr]:,}"
    macros["classShort"] = pair["counts"]["incomplete"]
    macros["jointClasses"] = simultaneous
    macros["allExtrema"] = visible


def stopped(macros):
    """Recount Table 6 from the byte stream and check its two links to Table 5."""

    base = ROOT / "bench/carrytile/records"
    raw = gzip.decompress((base / "banks.bin.gz").read_bytes())
    proof = (base / "symbolic.json").read_bytes()
    require(
        hashlib.sha256(raw).hexdigest()
        == "da4d7b6b81641d33d20330a13ff4018e245869f98072e18917ccf9c679053e13"
        and hashlib.sha256(proof).hexdigest()
        == "8171e75e52944de16ac7b110a34e82462050631c1fc69a670baa3433d8361e6d",
        "stopped-bus data changed",
    )
    symbolic = json.loads(proof)
    require(
        len(raw) == 792 * 5 * 108
        and symbolic["physical"] is symbolic["approved"] is False
        and symbolic["starting_bits"] == 142
        and symbolic["trial_bits"] == 67
        and set(symbolic["cases"]) == set(SINGLE)
        and symbolic["read_pulse_cases_per_layout"]
        == {
            "unchanged_after_arming": 27,
            "unchanged_after_capture": 27,
            "invalidated_after_launch": 27,
        },
        "state domain or missing histories",
    )
    for mode in SINGLE:
        case = symbolic["cases"][mode]
        results = case["conditions"]
        block = json.loads((base / (mode + ".json")).read_bytes())
        require(
            block["physical"] is block["approved"] is False
            and set(block["views"]) == {"alias", "cells", "routed"}
            and all(
                v["answer"] == hashlib.sha256(raw).hexdigest()
                for v in block["views"].values()
            )
            and block["views"]["routed"]["sha256"]["chip.v"] == case["net_sha256"]
            and sum(x["assignments"] for x in results.values()) == 1 << 67
            and all(
                results[k + "_hidden"]["assignments"] == 1 << 34
                for k in ("add", "bypass")
            ),
            "proof or functional view mismatch",
        )

    scans = [raw[k : k + 108] for k in range(0, len(raw), 108)]
    require(
        all(x[:27] == x[27:54][::-1] and x[54:81] == x[81:][::-1] for x in scans),
        "scan direction",
    )
    before = [x[:27] for x in scans[::5]]
    after = [[x[54:81] for x in scans[k::5]] for k in range(5)]
    for idx, ones in ((253, 31), (261, 32)):
        word = ((1 << ones) - 1).to_bytes(4, "little")
        require(
            before[idx][:8] == word * 2
            and before[idx][16:22] == bytes([0, 0, 0, 0, 165, 15])
            and all(seq[idx][:8] == word * 2 for seq in after)
            and after[2][idx][20] == 166,
            "different paired examples",
        )
    hidden = [i for i in range(792) if before[i][:8] == after[2][i][:8]]
    bypass = [i for i in hidden if before[i][21] & 128]
    require(len(hidden) == 70 and bypass == [2, 7, 259, 262], "hidden captures")
    for key, n in (
        ("hiddenCaptures", len(hidden)),
        ("hiddenAdd", len(hidden) - len(bypass)),
        ("hiddenBypass", len(bypass)),
        ("clockSettings", len(before)),
    ):
        macros[key] = n
    labels = (
        "No edge",
        "Launch only",
        "Launch and capture",
        "Three pulses under C1",
        "Read pulse after launch",
    )
    rows = []
    for k, (label, seq) in enumerate(zip(labels, after, strict=True)):
        (status,) = {x[26] for x in seq}
        (extra,) = {x[25] for x in seq}
        matches = [x for x, y in zip(seq, after[2], strict=True) if x[:8] == y[:8]]
        done = sum(x[26] == 0xD4 for x in matches)
        valid = sum(x[26] == 0xD4 and x[25] == 0 for x in matches)
        require(valid == (792 if k == 2 else 0), "incomplete check")
        rows.append(row(label, f"{status:02X}", extra, len(matches), done, valid))
    macros["clockRows"] = "\n".join(rows)


def density_check(macros):
    """The routine shuttle precheck and the complete standalone deck are distinct."""
    upper = []
    nmos = []
    for name in SINGLE:
        prefix = f"asic/carryline/devices/{name}"
        inv = read(prefix + "/inventory.json")
        check = read(prefix + "/drc.json")
        lvs = read(prefix + "/deep.json")
        panel = read(f"manufacturing/panels/{name}/density.json")
        require(
            check["gds"] == inv["gds_sha256"] == panel["gds"]
            and check["markers"] == 4
            and set(check["violations"]) == {"M2.j", "M3.j", "M4.j", "TM1.c"}
            and {k: r["match"] for k, r in lvs["results"].items()}
            == {"reference": True, "width": False, "flipflop": False},
            "separate deck checks",
        )
        b = panel["bounds"]["strict"]
        w, h = panel["original"]["width_nm"], panel["original"]["height_nm"]
        require(
            b["decision"] == "insufficient"
            and b["upper_nm2"] == b["drawn_nm2"] + min(b["columns_nm2"], b["rows_nm2"]),
            "density bound",
        )
        upper.append(Fraction(b["upper_nm2"], w * h))
        nmos.append(
            sum(inv["devices_with_multiplicity"][f"sg13_lv_{t}mos"] for t in ("n", "p"))
        )
    macros.update(
        lowCoverage=percent(min(upper), 2),
        highCoverage=percent(max(upper), 2),
        minDevices=f"{min(nmos):,}",
        maxDevices=f"{max(nmos):,}",
    )


def products():
    study, joint, wire, trace = load_study()
    m = {}
    policies(trace, m)
    repeated(joint, m)
    docs = single(study, m)
    common_inputs(study, m)
    stopped(m)
    density_check(m)
    wires(wire, m)
    vals = "% Generated by paper/outcomes.py from the retained experimental records.\n"
    vals += "".join(command(k, v) for k, v in m.items())
    return {
        "values.tex": vals,
        "contrasts.tex": contrast(study, joint),
        "placement.tex": placement(docs),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--record", action="store_true", help="write the three generated TeX inputs"
    )
    cli.add_argument("--out", type=Path, default=HERE)
    args = cli.parse_args()
    for name, body in products().items():
        target = args.out / name
        if args.record:
            target.write_bytes(body.encode("ascii"))
        require(
            target.read_bytes() == body.encode("ascii"),
            "changed preprint input " + name,
        )
        print("Verified", name, len(body))
