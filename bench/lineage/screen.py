"""Inventory predicted control limits and paired contrasts in integer femtoseconds."""

from decimal import Decimal
import math

from ..model import LANES, require, number
from ..study import BANKS, FEATURES

CORNERS = ("ff", "tt", "ss")
CLASSES = {"inputs", "counter"} | {
    f"{name}_{n:02d}" for n in range(15) for name in ("launch", "capture")
}
KEYS = {str(lane): f"capture_{lane:02d}" for lane in LANES}
CONTROLS = CLASSES - set(KEYS.values())
RADII = (0, 25, 50)
ARMS = ("direct", "conventional", "graph")


def fs(value):
    require(number(value), "nonfinite estimate")
    exact = Decimal(str(value)) * 1000
    require(exact == int(exact), "times must be on the published femtosecond grid")
    return int(exact)


def signs(t):
    """Reconstruct the reported comparisons directly from the per-class timings."""
    paths = t["paths_ps"]
    require(
        t["endpoint"] == "register_period"
        and set(paths) == set(t["worst_pins"]) == CLASSES,
        "unexpected endpoints",
    )
    maximum, minimum = {}, {}
    for name, extremes in paths.items():
        require(
            set(extremes) == set(t["worst_pins"][name]) == {"min", "max"},
            "incomplete timing pair",
        )
        maximum[name] = fs(extremes["max"])
        minimum[name] = fs(extremes["min"])
        for pins in t["worst_pins"][name].values():
            require(
                len(pins) == 2 and pins[0].endswith("/Q") and pins[1].endswith("/D"),
                "unexpected register pair",
            )
    require(
        0 < min(maximum.values())
        and max(maximum.values()) < 20_000_000
        and min(minimum.values()) > 0,
        "timing failure",
    )
    control = max(maximum[key] for key in CONTROLS)
    require(
        control == fs(t["control_ps"])
        and t["limiting"] in CONTROLS
        and maximum[t["limiting"]] == control,
        "control path",
    )
    table = {int(k): maximum[v] for k, v in KEYS.items()}
    missing = [lane for lane in LANES if table[lane] <= control]
    require(t["possible_veto"] == missing, "unreported control veto")
    comparisons = {}
    for direct, conventional, graph in BANKS:
        for pair in (conventional, graph):
            delta = [table[i] - table[j] for i, j in zip(pair, direct, strict=True)]
            comparisons["%d/%d" % tuple(pair)] = dict(
                challenger_minus_direct_ps=[v / 1000 for v in delta],
                strict_same_order=math.prod(delta) > 0,
                any_veto=not set(missing).isdisjoint((*direct, *pair)),
            )
    require(comparisons == t["comparisons"], "reported contrast")
    return table, control


def one_view(record, view):
    require(set(record["timing"]) == set(CORNERS), "missing view")
    timings = {corner: signs(record["timing"][corner][view]) for corner in CORNERS}
    clearances = {
        lane: min(table[lane] - limit for table, limit in timings.values())
        for lane in LANES
    }
    banks = []
    for task, bank in zip(record["tasks"], BANKS, strict=True):
        lanes = sorted(lane for pair in bank for lane in pair)
        trials = []
        for radius in RADII:
            margin = 2 * radius * 1000
            missing = [n for n in lanes if clearances[n] <= margin]
            comparisons = {}
            for name, pair in zip(ARMS[1:], bank[1:], strict=True):
                gap = [
                    table[a] - table[b]
                    for table, _ in timings.values()
                    for a, b in zip(pair, bank[0], strict=True)
                ]
                veto = not set(missing).isdisjoint((*bank[0], *pair))
                winner = None
                if not veto:
                    if max(gap) < -margin:
                        winner = name
                    elif min(gap) > margin:
                        winner = "direct"
                comparisons[name] = dict(
                    min_delta_fs=min(gap),
                    max_delta_fs=max(gap),
                    control_veto=veto,
                    winner=winner,
                )
            trials.append(
                dict(
                    radius_ps=radius,
                    blocked=missing,
                    complete=not missing,
                    comparisons=comparisons,
                )
            )
        banks.append(
            dict(
                task=task,
                worst_gap_fs=min(clearances[n] for n in lanes),
                screens=trials,
            )
        )
    return dict(
        operating_mode=view,
        banks=banks,
        worst_control_gap_fs={str(k): v for k, v in clearances.items()},
        controls={
            c: dict(role=record["timing"][c][view]["limiting"], period_fs=limit)
            for c, (_, limit) in timings.items()
        },
    )


def outline(data, *, shape="1x2"):
    """This record cannot be loaded as a bench layout or a signoff."""
    require(
        data["role"] == "practice"
        and data["submission_allowed"] is data["physical"] is False
        and data["evidence"] == "asic_implementation"
        and data["tiles"] == shape
        and shape in {"1x2", "2x1", "3x1", "2x2", "4x1"}
        and data["synthesis"] == "AREA 0"
        and data["firmware_model_reads"] == 14688
        and len(data["prechecks"]) == len(set(data["prechecks"])) == 10,
        "unqualified rehearsal",
    )
    proof = data["transition"]
    require(
        proof["registers"] in (392, 400)
        and proof["one_transition"] == "equivalent"
        and proof["negative_controls"] == ["d", "clock", "reset", "out"]
        and data["gate_checks"] == {392: 15180, 400: 16717}[proof["registers"]],
        "insufficient proof",
    )
    tt = data["timing"]["tt"]
    features = tt["held_features"]
    require(
        set(features) == set(KEYS)
        and all(
            set(v) == set(FEATURES)
            and all(map(number, v.values()))
            and min(v["logic_stages"], v["fanout"]) >= 0
            and 0 <= v["wire_fraction"] <= 1
            for v in features.values()
        ),
        "incomplete features",
    )
    require(
        not any(v["fanout_report"] for v in data["timing"].values()), "fanout exception"
    )
    diagnostics = {view: one_view(data, view) for view in ("held", "reg")}
    return dict(
        schema="sv-practice-screen-1",
        evidence="asic_implementation",
        eligible_for_device_fit=False,
        physical=False,
        submission_allowed=False,
        gds_sha256=data["gds_sha256"],
        vehicle_sha256=data["vehicle_sha256"],
        features_tt=features,
        held_periods_tt_ps={
            k: tt["held"]["paths_ps"][name]["max"] for k, name in KEYS.items()
        },
        diagnostics=diagnostics,
    )


def paired(old, new):
    require(
        old["gds_sha256"] != new["gds_sha256"]
        and old["vehicle_sha256"] != new["vehicle_sha256"],
        "identical designs",
    )
    rows = []
    for view in ("held", "reg"):
        first = old["diagnostics"][view]["banks"]
        last = new["diagnostics"][view]["banks"]
        require([b["task"] for b in first] == [b["task"] for b in last], "task drift")
        for j, radius in enumerate(RADII):
            complete = []
            for group in (first, last):
                complete.append(
                    [b["task"] for b in group if b["screens"][j]["complete"]]
                )
            dual = {}
            for a, b in zip(first, last, strict=True):
                for arm in ARMS[1:]:
                    names = [
                        v["screens"][j]["comparisons"][arm]["winner"] for v in (a, b)
                    ]
                    key = a["task"] + "/" + arm
                    dual[key] = dict(
                        binary=names[0],
                        johnson=names[1],
                        reversal=(None if None in names else names[0] != names[1]),
                    )
            rows.append(
                dict(
                    endpoint=view,
                    radius_ps=radius,
                    complete_binary=complete[0],
                    complete_johnson=complete[1],
                    complete_bank_change=len(complete[1]) - len(complete[0]),
                    full_binary=len(complete[0]) == 2,
                    full_johnson=len(complete[1]) == 2,
                    contrasts=dual,
                )
            )
    return rows
