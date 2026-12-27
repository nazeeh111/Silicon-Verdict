"""Verify the finite capacity proof and compute physical union areas separately."""

import json
import os
import subprocess
from collections import Counter, defaultdict
from itertools import combinations
from tempfile import TemporaryDirectory

from manufacturing.panels.full_setback import inputs
from manufacturing.records import require

from . import arrays


def enumerate_all(wires, fill):
    with TemporaryDirectory() as work:
        src = arrays.HERE / "exhaust.cpp"
        exe = os.path.join(work, "check")
        subprocess.run(
            [
                os.environ.get("CXX", "c++"),
                "-std=c++17",
                "-O2",
                "-Wall",
                "-Wextra",
                src,
                "-o",
                exe,
            ],
            check=True,
        )
        lines = (
            subprocess.check_output([exe], input=inputs.encode(wires, fill))
            .decode()
            .splitlines()
        )
    table = {}
    for line in lines:
        x, y, limit, gain, l, b, r, t = map(int, line.split())
        require((x, y, limit) not in table, "duplicate proof")
        table[x, y, limit] = (gain, (l, b, r, t))
    return table


def proof(doc, table):
    steps = list(range(0, 76, 5))
    positions = sorted(arrays.expect())
    require(
        table.keys() == {(*site, n) for site in positions for n in steps},
        "incomplete enumeration",
    )
    expected = [
        {
            "at": list(site),
            "supply": arrays.expect()[site],
            "gains_nm2": [table[*site, k][0] for k in steps],
        }
        for site in positions
    ]
    require(
        doc["per_site"] == expected and doc["limits_nm"] == steps,
        "incorrect site capacity",
    )
    cap = {n: sum(table[*k, n][0] for k in positions) for n in steps}
    selected = doc["selection"]
    require(list(cap.values()) == selected["capacity_nm2"], "wrong global capacity")
    short = (202080 * 154980 * 35) // 100 - arrays.AMOUNT
    target = short + 1000000 if cap[75] >= short + 1000000 else min(cap[75], short)
    step = selected["peak_nm"]
    require(
        selected["threshold_gain_nm2"] == short
        and selected["target_gain_nm2"] == target
        and cap[step] >= target
        and all(cap[n] < target for n in steps if n < step),
        "nonminimal edge movement",
    )
    count = selected["count"]
    require(
        count == len(selected["edits"]) and 0 < count <= len(positions),
        "wrong number of edits",
    )
    # Sum the best gains for each cardinality, independent of any reported order.
    ranked = sorted((-table[*site, step][0], site) for site in positions)
    kminus1 = sum(-value for value, _ in ranked[: count - 1])
    attained = kminus1 - ranked[count - 1][0]
    require(
        kminus1 < target <= attained == selected["gain_nm2"], "nonminimal edit count"
    )
    for (value, site), edit in zip(ranked[:count], selected["edits"], strict=True):
        gain, box = table[*site, step]
        require(
            edit == {"at": list(site), "new": list(box), "added_nm2": gain}
            and gain == -value,
            "different edit",
        )
    require(
        selected["total_nm2"] == arrays.AMOUNT + attained
        and selected["margin_nm2"] == attained - short
        and selected["meets_area"] is (attained >= short)
        and selected["meets_reserve"] is (attained >= short + 1000000),
        "unsupported margin",
    )
    return kminus1


def union(boxes):
    """Sweep the actual drawing, retaining duplicate and overlapping rectangles."""
    events = defaultdict(Counter)
    for a, b, c, d in boxes:
        require(a < c and b < d, "wrong direction")
        events[a][b, d] += 1
        events[c][b, d] -= 1
    active = Counter()
    total = 0
    last = 0
    for x, changes in sorted(events.items()):
        length = 0
        high = None
        for l, h in sorted(active):
            if high is None or high < l:
                length += h - l
                high = h
            elif high < h:
                length += h - high
                high = h
        total += (x - last) * length
        last = x
        for interval, n in changes.items():
            active[interval] += n
            require(active[interval] >= 0, "negative multiplicity")
            if not active[interval]:
                del active[interval]
    require(not active, "unfinished scan")
    return total


def spacing(a, b, d):
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return dx * dx + dy * dy >= d * d


def geometry(wires, fill, selected):
    pads = []
    centers = set()
    for edit in selected["edits"]:
        site = tuple(edit["at"])
        require(
            site not in centers and site in arrays.expect(), "changed supply identity"
        )
        centers.add(site)
        x, y = site
        old = (x - 920, y - 145, x + 920, y + 145)
        rect = tuple(edit["new"])
        l, b, r, t = rect
        require(
            wires.count(old) == 2
            and all(v % 5 == 0 for v in rect)
            and x - 965 <= l <= old[0]
            and y - 220 <= b <= old[1]
            and x + 965 >= r >= old[2]
            and y + 220 >= t >= old[3]
            and t - b <= 390
            and r - l <= 1930
            and min(l, b, 202080 - r, 154980 - t) >= 420
            and (r - l) * (t - b) - 1840 * 290 == edit["added_nm2"] > 0,
            "incorrect enlargement",
        )
        require(all(q == old or spacing(rect, q, 240) for q in wires), "wire spacing")
        require(all(spacing(rect, q, 420) for q in fill), "fill spacing")
        pads.append(rect)
    require(
        all(spacing(a, b, 240) for a, b in combinations(pads, 2)), "power interaction"
    )
    first = union(wires)
    enlarged = union(wires + pads)
    total = union(wires + pads + fill)
    require(
        first == inputs.AREA
        and enlarged - first == selected["gain_nm2"]
        and total == selected["total_nm2"],
        "counted overlap",
    )
    return first, enlarged, total


def verify(doc, wires, fill):
    text = json.loads(json.dumps(doc))
    require(
        text["revision"] == arrays.REG
        and text["plan"] == arrays.PLAN
        and text["original"] == arrays.GDS
        and text["start"] == arrays.FRAME
        and text["approved"] is text["integrated"] is text["physical"] is False
        and text["decision"] == "HOLD",
        "scope",
    )
    check = proof(text, enumerate_all(wires, fill))
    areas = geometry(wires, fill, text["selection"])
    return {"count_minus_one_limit_nm2": check, "union_nm2": list(areas)}
