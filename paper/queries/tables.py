"""Generate exact manuscript numbers from the independently checked results."""

import hashlib
import json
import math
import re
from decimal import Decimal, localcontext
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "benchmark/cutoff/records"
OLD = ROOT / "benchmark/representation/records"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(name, folder=DATA):
    return json.loads((folder / (name + ".json")).read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dec(value, precision=3):
    q = Q(value)
    with localcontext() as ctx:
        ctx.prec = 70
        return format(Decimal(q.numerator) / Decimal(q.denominator), f".{precision}f")


def metric(name, body):
    return "\\newcommand{\\" + name + "}{" + body + "}\n"


def interval(s):
    return "$[" + dec(s[0]) + "," + dec(s[1]) + "]$"


def audit_old():
    obj = read("recovered/results", OLD)
    repeat = read("repeats/comparison", OLD)
    top = read("recovered/decomposition", OLD)
    need(
        obj["diagnostic_only"] is True
        and obj["official"] == "withheld"
        and repeat["totals"]["exact_parsed_match"]
        and repeat["totals"]["matched"] == 1280
        and repeat["totals"]["equal_envelopes"] == 0,
        "repeat changed",
    )
    a = obj["cohorts"]["sample"]["tt"]["cohort"]
    v = top["sample"]["tt"]
    need(
        a["n"] == 24
        and a["paired"]["changed_label"] == 0
        and v["decreased"] == 118
        and v["increased"] == 122
        and abs(v["max_abs_delta"][-1]) == 88083
        and not v["order_changed_routed"]
        and v["within_side_moved_tasks"] == 7
        and len(v["changed_best"]) == 3
        and len(v["within_side_moves"]) == 8
        and len(v["pair_context_reversals"]) == 9,
        "development totals",
    )
    checks = {
        "signed": ("4.160", 7),
        "fold": ("4.482", 14),
        "signed+fold": ("0.929", 20),
        "split+fold": ("0.864", 17),
        "fpga": ("2.255", 17),
        "ideal": ("0.248", 22),
        "calibrated": ("0.248", 22),
    }
    for label, expected in checks.items():
        x = a["strategies"][label]
        need(
            (dec(x["mean"]), x["attains_minimum"]) == expected,
            "development row " + label,
        )
    b = obj["cohorts"]["stress"]["tt"]["cohort"]
    need(
        b["n"] == 8
        and b["paired"]["changed_label"] == 0
        and b["strategies"]["ideal"]["attains_minimum"] == 8,
        "stress",
    )


def export(revision):
    need(re.fullmatch("[a-f0-9]{40}", revision), "published result commit required")
    audit_old()
    book = read("programs")
    forecast = read("forecast")
    obj = read("results")
    proofs = read("proofs")["proofs"]
    need(
        obj["physical"] is obj["approved"] is False
        and obj["all_layouts_collected"] is True
        and obj["proofs_sha256"] == digest(DATA / "proofs.json")
        and obj["evidence_sha256"] == digest(DATA / "index.json"),
        "missing or changed outcomes",
    )
    n = obj["eligible"]
    need(
        n == len(proofs) == 88 and not obj["withheld"],
        "partial census. Adapt the manuscript and suppress the claim.",
    )
    manifest = DATA.parent / "inputs.json"
    pin = digest(manifest)
    pdk = "characterization/cmos5l.json"
    need(
        pin == "4c6b985e6de6bf28ea902c1f7e6bb44c2556d64e8680cbae9f1bf9d330f480ea"
        and all(read(stage)["inputs"] == pin for stage in
                ("map", "base-left", "base-right", "names-left", "names-right"))
        and digest(ROOT / pdk) == json.loads(manifest.read_bytes())[pdk]
        and json.loads((ROOT / pdk).read_bytes())["path"]
        == "ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell",
        "mapping and routing PDK identity",
    )
    tools = read("map")["tools"]
    need(
        tools["openroad"] == "lln-26.4.post5"
        and tools["yosys"].startswith("Yosys 0.71 ")
        and tools["sta"] == "3.1.0",
        "tool version",
    )
    stats = obj["census"]
    calls = stats["policies"]
    fits = stats["fixed"]
    adaptive = calls["adaptive"]["total"]
    hist = calls["historical"]["total"]
    contrast = stats["contrasts"]["historical"]
    need(
        contrast["total"] == adaptive - hist
        and obj["hypothesis_met"] == (adaptive < hist),
        "prediction",
    )
    body = metric(
        "abstractresult",
        "The adaptive policy used "
        + str(adaptive)
        + " calls and a fixed order fitted separately for each program used "
        + str(hist)
        + ". The prediction of fewer calls "
        + ("held" if adaptive < hist else "failed")
        + " on this finite test set. The paired resampling interval includes zero, and some equally good training orders tied the adaptive result.",
    )
    body += metric("eligibility", "All 88 functions passed the eligibility gate.")
    entries = {
        "Adaptive": adaptive,
        "One-shot": calls["one_shot"]["total"],
        "Historical": hist,
        "Canonical": calls["canonical"]["total"],
        "Uniform": Q(stats["random"]["mean"]) * n,
        "Hindsight fixed": fits["test_hindsight_total"],
        "Witness floor": stats["floor"],
        "Full search": stats["full_search"],
    }
    lines = []
    for name, count in entries.items():
        total = dec(count, 2) if name == "Uniform" else str(count)
        extra = dec(count - 8 * n, 2) if name == "Uniform" else str(count - 8 * n)
        lines.append(
            f"{name} & {total} & {dec(Q(count, n), 2)} & {extra} & "
            + r"\barline{"
            + dec(Q(count) * 120 / (20 * n), 2)
            + r"} \\"
        )
    body += metric("costrows", "\n".join(lines))
    body += metric(
        "primaryresult",
        "Adaptive minus historical averaged $"
        + dec(contrast["mean"])
        + "$ calls per function. Adaptive used fewer on "
        + str(contrast["lower"])
        + ", the same number on "
        + str(contrast["equal"])
        + ", and more on "
        + str(contrast["higher"])
        + ". The paired resampling interval was "
        + interval(contrast["resampled"])
        + " and the delete-one range was "
        + interval(contrast["delete_one"])
        + ". Updating after an observation changed the total relative to one-shot by $"
        + str(stats["contrasts"]["one_shot"]["total"])
        + "$ calls.",
    )
    largest = max(
        book["sample"], key=lambda k: proofs[k]["formal"]["adaptive"]["calls"]
    )
    challenge = proofs[largest]["formal"]["adaptive"]
    x, z = largest[1:].split("x")
    selected = challenge["winner"]
    visited = {
        (m, i): (p, j) for j, (m, i, p) in enumerate(challenge["trace"], start=1)
    }
    body += metric(
        "tracelead",
        f"We display the first task with the largest adaptive count, $({x}A+{z}B)\\bmod 256$. This example was selected after scoring.",
    )
    table = []
    for name in book["tie_order"]:
        label = ("\\textbf{" + name.title() + "}") if name == selected else name.title()
        cells = []
        for k in range(4):
            if (name, k) in visited:
                t, j = visited[name, k]
                cells.append("$" + dec(Q(t, 1000)) + "^{" + str(j) + "}$")
            else:
                cells.append(r"\textemdash")
        table.append(" & ".join([label, *cells]) + r" \\")
    body += metric("tracerows", "\n".join(table))
    body += metric(
        "traceresult",
        "All four periods for "
        + selected.title()
        + " are visible. Its maximum is "
        + dec(Q(challenge["optimum"], 1000))
        + " ps. Each rival has a visible period at least this large. The trace uses "
        + str(challenge["calls"])
        + " calls.",
    )
    tie_counts = {int(k): v for k, v in fits["tied_totals"].items()}
    need(
        fits["train_total"] == 262
        and math.prod(len(v) for v in fits["minimizing_orders"].values())
        == sum(tie_counts.values())
        == 124416,
        "training ties",
    )
    body += metric(
        "tieresult",
        f"Their totals range from {min(tie_counts)} to {max(tie_counts)} on the 88 new tasks. "
        + f"The published choice used {hist}. Among the training minimizers, {tie_counts.get(adaptive, 0):,} tied adaptive and "
        + (
            "none"
            if min(tie_counts) >= adaptive
            else str(sum(v for j, v in tie_counts.items() if j < adaptive))
        )
        + f" used fewer calls. The best fixed order chosen in hindsight used {fits['test_hindsight_total']}. "
        + "This comparison assigns no probabilities to orders.",
    )
    lines = []
    for key, title in (
        ("ideal", "Ideal wires"),
        ("calibrated", "Corrected ideal wires"),
        ("signed", "Signed"),
        ("fold", "Fold"),
        ("signed+fold", "Signed with Fold"),
        ("split+fold", "Split with Fold"),
        ("fpga", "FPGA estimate"),
    ):
        row = stats["excess_percent"][key]
        lines.append(
            title
            + " & "
            + dec(row["mean"])
            + r"\% & "
            + dec(row["maximum"])
            + r"\% & "
            + str(row["optima"])
            + r" \\"
        )
    body += metric("rankrows", "\n".join(lines))
    changed = [
        k
        for k, z in forecast["selected"].items()
        if z["pick"]["ideal"] != z["pick"]["calibrated"]
    ]
    need(len(changed) == 7, "different decisions")
    delta = [
        Q(proofs[k]["excess_percent"]["calibrated"])
        - Q(proofs[k]["excess_percent"]["ideal"])
        for k in changed
    ]
    body += metric(
        "selectionresult",
        "The correction changed seven choices. Among these it reduced loss on "
        + str(sum(d < 0 for d in delta))
        + (f", tied on {delta.count(0)}" if delta.count(0) else "")
        + " and increased loss on "
        + str(sum(d > 0 for d in delta))
        + ". Over the 88 tasks the mean change was $"
        + dec(sum(delta, Q()) / 88, 4)
        + "$ percentage points.",
    )
    body += metric(
        "prooflink",
        r"\source{https://github.com/nazeeh111/Silicon-Verdict/commit/"
        + revision
        + "}{"
        + revision[:8]
        + "}",
    )
    return body.encode("ascii")
