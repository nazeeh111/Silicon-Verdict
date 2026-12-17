"""Regenerate the LaTeX numerical tables from the signed integer enclosures."""

import json
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "external/anchors/records"
PIN = "334871fa32fcec10b12292eace5902d83e7f3417"
INPUTS = (
    "results.json",
    "issue.json",
    "reissue.json",
    "weighting.json",
    "sensitivity.json",
    "local-errors.json",
    "frontier.json",
    "assessment.csv",
    "fit.csv",
    "choices.csv",
)


def need(value, msg):
    if not value:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(file):
    return json.loads((DATA / file).read_bytes())


def fixed(bounds, scale=10**6, places=3):
    a, b = bounds
    need(type(a) is int and type(b) is int and 0 <= b - a <= 1, "integer enclosure")
    values = [format(Decimal(k) / scale, f".{places}f") for k in (a, b)]
    need(values[0] == values[1], "ambiguous displayed rounding")
    return values[0]


def ppm(box):
    y = fixed(box)
    return "$" + ("+" if box[0] > 0 else "") + y + "$"


def macro(name, body):
    return "\\newcommand{\\" + name + "}{" + body + "}\n"


def table(name, rows):
    return macro(
        name,
        "\n" + "\n".join(" & ".join(map(str, row)) + r" \\" for row in rows) + "\n",
    )


def within(bounds):
    need(bounds[1] - bounds[0] == 1, "bracket")
    return "(" + ",".join(format(Decimal(k) / 10**10, ".10f") for k in bounds) + ")"


def report():
    source = read("results.json")
    stages = read("frontier.json")
    local = read("local-errors.json")
    risk = read("weighting.json")
    sensitivity = read("sensitivity.json")
    hold = read("issue.json")
    previous = read("reissue.json")
    need(
        stages["source"] == "14a73c44720e9fb1b812d5e472ba77841a88e213"
        and local["gain_certificate_sha256"]
        == stages["gain_certificate_sha256"]
        == digest(DATA / "reissue.json"),
        "prior analysis",
    )
    need(
        source["paired"] == risk["comparisons"] == 2040
        and not source["project_hardware"],
        "evidence",
    )
    need(source["issue_sha256"] == digest(DATA / "issue.json"), "choices")
    for name, h in previous["input_sha256"].items():
        need(digest(DATA / name) == h, "input " + name)
    need(
        sensitivity["registered_sha256"] == digest(DATA / "results.json"),
        "selective deletion",
    )
    need(
        hold["rules"]["Decision"]["set"] == [5, 12, 13, 22]
        and hold["rules"]["Fit"]["set"] == [5, 12, 13, 24],
        "index values",
    )
    methods = ["Decision", "Fit", "Distance", "Center", "Speed", "Interpolate"]
    need(
        risk["lowest_of_six"]
        == {
            "mean_C_x1e19": "Fit",
            "mean_VC_x1e19": "Speed",
            "mean_relative_regret": "Speed",
        },
        "means",
    )
    output = macro("sourceid", PIN)
    rows = []
    for method in methods:
        s = source["scores"][method]
        need(
            s["mean"] == risk["selected_means"]["mean_relative_regret"][method],
            "relative score",
        )
        rows.append(
            [
                method,
                (1 if method == "Center" else 4),
                s["wrong"],
                fixed(s["mean"], 10**9),
                *[
                    fixed(risk["selected_means"][key][method], 10**15, 7)
                    for key in ("mean_C_x1e19", "mean_VC_x1e19")
                ],
            ]
        )
    output += table("policyrows", rows)
    rows = []
    for name, c in zip(
        [
            r"$[-0.002,u_{24}]$",
            r"$(u_{24},u_{12}]$",
            r"$(u_{12},u_{22}]$",
            r"$(u_{22},0.002]$",
        ],
        stages["cells"],
        strict=True,
    ):
        rows.append(
            [
                name,
                c["count"],
                {-1: "09", 0: "---", 1: "07"}[c["sign"]],
                *map(ppm, c["scores"]),
            ]
        )
    output += table("stagerows", rows)
    output += table(
        "rootrows",
        [
            [
                c["count"],
                *c["root"]["above_below"],
                "$" + within(c["root"]["signed_score_gain"]) + "$",
            ]
            for c in stages["cells"][1:]
        ],
    )
    need(
        stages["cells"][1]["root"]["signed_score_gain"]
        == [-x for x in reversed(sensitivity["critical_target_gain_units_1e12"])],
        "target-only crossing",
    )
    need(
        local["anchor_order"] == [24, 12, 22]
        and local["all_minimum_weak"] == [[22]]
        and local["all_minimum_strict"] == [[22, 24]],
        "control sets",
    )
    output += table(
        "localrows",
        [
            [
                r"\texttt{" + "".join(map(str, w["choose09"])) + "}",
                w["decision_07"],
                w["decision_09"],
                *[ppm(w[k]) for k in ("lower", "nominal", "upper")],
            ]
            for w in local["assignments"]
        ],
    )
    r = stages["decision_strictly_better_in_box"]
    cuts = previous["reissue"]["crossings"]
    need(
        cuts[-1]["signed_gain"] == r["calibration_threshold"]
        and r["score_threshold"] == stages["cells"][-1]["root"]["signed_score_gain"],
        "score condition",
    )
    output += macro("gainbound", within(r["calibration_threshold"]))
    output += macro("scorebound", within(r["score_threshold"]))
    for tag, item in zip(("Left", "Middle", "Right"), cuts, strict=True):
        fraction = (sum(item["signed_gain"]) / 2 + 2e9) / 4e9
        output += macro("cut" + tag, f"{336 * fraction:.3f}")
    output += macro(
        "cutScore", f"{132 * (sum(r['score_threshold']) / 2 + 2e9) / 4e9:.3f}"
    )
    return output.encode("ascii")
