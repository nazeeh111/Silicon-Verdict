"""Build the offline reader with no network access or hidden inputs."""

import json
from collections import defaultdict
from fractions import Fraction
from html import escape
from pkgutil import get_data

from .records import ps, require


def share(weight, total):
    q = Fraction(weight, total)
    if not q or q == 1:
        return str(q)
    if q.denominator <= 1000000:
        return str(q)
    return f"{float(q * 100):.5g}%" if float(q) > 0 else str(q)


def report(summary, rows, pins):
    s = summary
    protocol = s["protocol"]
    buckets = defaultdict(list)
    paths = defaultdict(list)
    for (
        case,
        _,
        run,
        _,
        _,
        method,
        lane,
        period,
        _,
        bit,
        held,
        before,
        after,
        predicted,
        extra,
    ) in pins:
        if bit is not None:
            expected = (int(after, 16) >> bit) & 1
            transition = f"bit {bit} · {1 - expected} → {expected}"
        else:
            transition = "control"
        paths[case, run].append([method, lane, transition, period, predicted, extra])
    for (
        case,
        stimulus,
        weight,
        status,
        run,
        clock,
        winner,
        tick,
        low,
        high,
        p,
        m,
        n,
        t,
        why,
    ) in rows:
        buckets[case].append(
            (
                stimulus,
                share(weight, s["total_weight"]),
                status,
                why,
                [
                    run,
                    clock,
                    winner,
                    tick,
                    low,
                    high,
                    p,
                    m,
                    n,
                    t,
                    paths.get((case, run), ()),
                ],
            )
        )
    items = [(k, *v[0][:4], [r[-1] for r in v]) for k, v in buckets.items()]
    data = json.dumps(items, ensure_ascii=True, separators=(",", ":"))
    require("<" not in data, "invalid template content")
    grid = protocol["grid"]
    menu = grid["menu"]
    detail = (
        f"{len(menu)} supplied settings"
        if menu
        else f"{ps(grid['step'])} ps steps from {ps(grid['first'])} through {ps(grid['last'])} ps"
    )
    last = s["last_delivery_fs"]
    requests = s["requests_fs"]
    boundary = (
        f"The same coverage holds through ±{ps(last)} ps of clock error. "
        f"At ±{ps(last + 1)} ps, the best {len(requests)}-setting plan covers {share(s['one_fs_more_weight'], s['total_weight'])} of the weight."
        if last is not None
        else "No complete test fits this budget and uncertainty."
    )
    why = (
        f"{s['unknown_hold_rows']} rows lack hold slack. "
        if s["unknown_hold_rows"]
        else ""
    )
    if protocol["setup_only"]:
        why += "Setup only. Missing hold values were allowed."
    else:
        why += "Missing or negative hold slack blocks the case."
    if "sample_brackets" in s:
        why += f" Ideal sampled brackets at {protocol['rate']} GSa/s, extra interval error ±{ps(protocol['guard'])} ps. All phases checked."
    replacement = ""
    if "alternative" in s:
        alt = s["alternative"]
        new_points = " / ".join(ps(t) for t in alt["requests_fs"])
        replacement = (
            f'<p class="note swap"><b>With no retained settings</b> · '
            f"Coverage {share(alt['covered_weight'], s['total_weight'])}. "
            f"New cases {len(alt['gained'])}. Lost cases {len(alt['lost'])}. "
            + (
                f"Alternative periods {new_points} ps."
                if new_points
                else "No eligible periods."
            )
            + "</p>"
        )
    if "coverage_goal" in s:
        from .targets import explain

        replacement += (
            '<p class="note swap">' + escape(explain(s["coverage_goal"])) + "</p>"
        )
    bound = s["full_cover_lower_bound"]
    witnesses = "".join(
        f"<li><b>{escape(b['case'])} · {escape(b['clock'])}</b> {ps(b['first_fs'])} – {ps(b['last_fs'])} ps</li>"
        for b in bound
    )
    template = get_data("clockplan", "report.html.in").decode()
    replacements = {
        "N": s["covered_cases"],
        "ALL": s["cases"],
        "SHARE": share(s["covered_weight"], s["total_weight"]),
        "WEIGHT": s["covered_weight"],
        "TOTAL": s["total_weight"],
        "BLOCK": s["blocked_cases"],
        "OMIT": s["budget_cases"],
        "SIZE": f"{len(requests)} setting" + ("" if len(requests) == 1 else "s"),
        "TIMES": "".join("<span>" + ps(t) + "</span>" for t in requests)
        or "No request",
        "MIN": len(s["full_cover_settings_fs"]),
        "KEPT": " / ".join(map(ps, protocol["keep"])) + " ps"
        if protocol["keep"]
        else "none",
        "BOUNDARY": boundary,
        "WHY": why,
        "ALTERNATIVE": replacement,
        "MODEL": ps(protocol["model"]),
        "TOL": ps(protocol["delivery"]),
        "BUDGET": s["budget"] if s["budget"] is not None else "unrestricted",
        "SCOPE": "One common request per case"
        if protocol["common"]
        else "One request per named clock group",
        "GOAL": "Opposite winners in two runs"
        if protocol["reversal"]
        else "Strict separation in every run",
        "DIGEST": s["input_sha256"],
        "GRID": detail,
        "WITNESSES": witnesses,
        "ROWS": data,
    }
    for key, value in replacements.items():
        marker = "%%" + key + "%%"
        require(marker in template, "missing report field " + key)
        template = template.replace(marker, str(value))
    require("%%" not in template, "unresolved template field")
    return template.encode()
