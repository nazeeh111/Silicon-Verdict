"""Second reader for matched ranking claims. Standard library only."""

import argparse
import base64
import csv
import gzip
import hashlib
import io
import itertools
import json
import re
import subprocess
import tarfile
import zlib
from datetime import datetime
from decimal import Decimal
from fractions import Fraction as Q
from pathlib import Path

DIR = Path(__file__).resolve().parent
ROOT = DIR.parents[1]
DATA = DIR / "records"
PREFIX = "audit/cutmap/records/"
FROZEN = "b16c73fbbdb013dac4973454ecaf37be1c1a13ee"
BEFORE = "569e57bf4a5fdc3877f1367b9a5baddd78df6393"
REGISTERED = "9178311d2f2054710aae9ed9b7802131a7d85973"
RELEASE = "467367bb045a2377dea0e55d6bba2041d537ecdc"
METHOD = "757712a6169021528ea64facbdace5809dd0e216"
METHOD_HASH = "f202cc234ef5abd5ed96c2886443bedc31014f4fa98f26f52a36725777ffc4bb"
ORDERS = "1e5f08099314b318c1577b42ced162e91d3ebc7ec88894bbf95d95a32306e0b6"
ISSUE = "ba70d7ffe2e6017f9ffd89ebbd646703078ee60bb419b8a10e291124ec3b659b"
TRACES = {
    "prepare": (
        "50524924702",
        "786ccaedb5e27b8f7a3486b4435b9044d6373d6e",
        "28dded519b666aa6cd24b2f309e3b56ec19778889f936035af19ef549d195426",
    ),
    "left": (
        "50527350329",
        "fef703fcdbfbcbc6f2e8dc180c3bb09825262f94",
        "f62da33f7e156bdf6a1c96bb70ded045fa5ce34313634dd233d597f446db5be3",
    ),
    "right": (
        "50527360992",
        "577a704d5312040ff0a16d30d1dc3d4e4b379f74",
        "66c41d8dba236c0a18dd0574afd2d892a844f3e366b90993552980d1e6d5afca",
    ),
}
METHODS = ["direct", "signed", "joint", "parity", "zero", "float", "quantized"]
SITE = "https://github.com/nazeeh111/Silicon-Verdict"
SIDE = ("left", "right")


def require(v, msg):
    if not v:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT)


def history():
    for a, b in (
        (REGISTERED, RELEASE),
        (RELEASE, BEFORE),
        (BEFORE, METHOD),
        (METHOD, FROZEN),
    ):
        git("merge-base", "--is-ancestor", a, b)
    for commit, filename in (
        (REGISTERED, "plan.md"),
        (RELEASE, "issue.json.gz"),
        (METHOD, "method.md"),
        (FROZEN, "predictions.json"),
    ):
        path = "benchmark/cutmap/" + filename
        require(
            git("show", commit + ":" + path) == (ROOT / path).read_bytes(),
            "post-issuance drift",
        )
        require(
            git("ls-tree", commit + "^", "--", path) == b"",
            "overwrote a pre-existing seal",
        )
    require(
        sha(git("show", FROZEN + ":benchmark/cutmap/method.md")) == METHOD_HASH,
        "post-registration method",
    )
    for s in SIDE:
        require(
            not git("ls-tree", FROZEN, "--", "benchmark/cutmap/records/" + s + ".json"),
            "result predated forecast",
        )


def packet(phase, raw, fetch):
    run, commit, signature = TRACES[phase]
    proof = json.loads((DATA / f"cut-{phase}.json").read_bytes())
    info = proof["manifest"]
    head = BEFORE if phase == "prepare" else FROZEN
    serialized = (json.dumps(info, sort_keys=True, indent=2) + "\n").encode()
    require(
        proof["physical"] is proof["approved"] is False
        and proof["pin"] == {"commit": commit, "manifest_sha256": signature, "run": run}
        and sha(serialized) == signature
        and info["head_sha"] == head
        and info["conclusion"] == "success"
        and info["run_attempt"] == 1
        and info["html_url"] == f"{SITE}/actions/runs/{run}"
        and info["path"] == ".github/workflows/reproduce.yml"
        and len(info["artifacts"]) == 1
        and info["artifacts"][0]["name"] == f"audit-cut-{phase}-{head}",
        "wrong provenance " + phase,
    )
    names = [phase + ".json", "separate/" + phase + ".json"]
    if phase == "prepare":
        names += [
            "fpga.json",
            "functional.json",
            "logic.json",
            "reissue.json",
            "fpga.csv",
            "separate/fpga.json",
        ]
    for name in names:
        require(
            sha((DATA / name).read_bytes()) == info["files"][PREFIX + name],
            "local record differs " + name,
        )
    blobs = {}
    if fetch:
        git("fetch", "--no-tags", SITE + ".git", commit)
    if raw or fetch:
        with tarfile.open(
            fileobj=io.BytesIO(git("archive", "--format=tar", commit))
        ) as tar:
            for member in tar:
                if member.isfile():
                    require(member.name not in blobs, "duplicate path")
                    blobs[member.name] = tar.extractfile(member).read()
        require(blobs.pop("manifest.json") == serialized, "archive identity")
        blobs.pop("README.md")
        require(
            {k: sha(v) for k, v in blobs.items()} == info["files"], "partial archive"
        )
    return info, blobs


def source():
    data = gzip.decompress((DIR / "issue.json.gz").read_bytes())
    require(sha(data) == ISSUE, "issue hash")
    book = json.loads(data)
    draw = sorted(
        itertools.combinations(range(65, 128, 2), 2),
        key=lambda q: hashlib.sha256(f"SV-cut-v1|{q[0]}|{q[1]}".encode()).digest(),
    )
    labels = [f"k{q[0]}x{q[1]}" for q in draw[:96]]
    require(len(draw) == 496 and labels[:16] == book["draw"]["sample"], "sample leaked")
    metrics = []
    for i, t in enumerate(labels[16:]):
        c = book["screen"][t]["covers"]
        da, dd = (c["quantized"][k] - c["zero"][k] for k in ("units", "depth"))
        metrics.append((int(da * dd >= 0), -abs(da), -abs(dd), i, t))
    check = [v[-1] for v in sorted(metrics)[:8]]
    require(
        book["draw"]["stress"] == check
        and sum(v[0] == 0 for v in metrics) == 9
        and book["draw"]["controls"] == ["plus", "minus"],
        "screen rule",
    )
    return book


def endpoint(report, kind):
    found = {}
    for block in report.split("Startpoint: ")[1:]:
        rows = block.splitlines()
        require(
            re.fullmatch(
                r"bank[AB][0-7] \(rising edge-triggered flip-flop clocked by core\)",
                rows[0],
            ),
            "wrong launch",
        )
        pin = [s.strip().split()[1] for s in rows if s.strip().startswith("Endpoint: ")]
        require(
            len(pin) == 1 and pin[0] not in found and "Path Type: " + kind in rows,
            "duplicate endpoint",
        )
        value = [Decimal(s.split()[0]) for s in rows if "slack (" in s]
        require(len(value) == 1, "missing slack")
        found[pin[0]] = round(value[0] * 10**6)
        u = [
            Decimal(s.split()[0])
            for s in rows
            if s.strip().endswith("clock uncertainty")
        ]
        require(
            # OpenSTA prints -0.09999999 ns in this build. Match the protocol
            # resolution of one femtosecond just as for all reported slacks.
            [round(x * 10**6) for x in u] == [-100000 if kind == "max" else 30000],
            "uncertainty mismatch",
        )
    require(set(found) == {"bankZ" + str(i) for i in range(8)}, "missing capture")
    return [found[k] for k in sorted(found)]


def read_job(blob, phase, t, m, item):
    obj = json.loads(blob)
    packed = base64.b64decode(obj["body"], validate=True)
    raw = zlib.decompress(packed)
    require(
        len(raw) == obj["uncompressed_bytes"] and sha(raw) == obj["sha256"],
        "different data block",
    )
    mark = obj["receipt"]
    require(
        (mark["task"], mark["method"], mark["stage"], mark["success"])
        == (t, m, phase, True),
        "mistagged rerun",
    )
    data = json.loads(raw)
    require(
        sha(data["dut.v"].encode()) == item["rtl"]
        and sha(data["net.v"].encode()) == item["mapped"],
        "synthesis mismatch",
    )
    prefixes = [""] if phase == "prepare" else ["", phase + "/"]
    n = 0
    for prefix in prefixes:
        lines = [
            s.strip().split()[-1]
            for s in data[prefix + "proof.log"].splitlines()
            if "SAT proof finished" in s
        ]
        require(
            lines == ["SUCCESS!", "FAIL!"], "missing positive proof or negative control"
        )
        if prefix:
            log = data[prefix + "route.log"].splitlines()
            require(
                any(
                    "DRT-0349" in s and "LEF58_ENCLOSURE with no CUTCLASS" in s
                    for s in log
                )
                and any(
                    "RCX-0514" in s and "ext_model_file option is deprecated" in s
                    for s in log
                ),
                "different deck limitations",
            )
            require(
                all(
                    log.count("PORT_CENSUS " + k + " 0") == 1
                    for k in ("antenna", "drc")
                ),
                "reported geometry issue",
            )
        for view in ["tt", "ff", "ss"] if prefix else ["tt"]:
            q = item[phase]["views"][view] if prefix else item["ideal"]
            for kind, metric in (("max", "setup_slack_fs"), ("min", "hold_slack_fs")):
                require(
                    endpoint(data[f"{prefix}{view}-{kind}.rpt"], kind) == q[metric],
                    "slack disagreement",
                )
                n += 8
            if prefix:
                require(
                    "VIOLATED" not in data[prefix + view + "-limits.rpt"],
                    "electrical limits",
                )
    return n


def physical(book, raw=False, fetch=False):
    index = {}
    meta = {}
    endpoints = 0
    for phase in TRACES:
        meta[phase], files = packet(phase, raw, fetch)
        content = json.loads((DATA / (phase + ".json")).read_bytes())
        require(
            content["approval"] is content["device_tested"] is False
            and content["stage"] == phase
            and content["issue"] == ISSUE
            and content["prediction"] == (ORDERS if phase in SIDE else None),
            "unsealed stage",
        )
        rows = {(r["task"], r["method"]): r for r in content["panel"]}
        require(
            set(rows) == set(itertools.product(book["issued"], METHODS))
            and len(content["panel"]) == 182,
            "labels",
        )
        extra = json.loads((DATA / "separate" / (phase + ".json")).read_bytes())
        require(
            extra["primary"] is extra["approval"] is extra["device_tested"] is False
            and extra["stage"] == phase,
            "control leakage",
        )
        for (t, m), item in [*rows.items(), (("k89x105", "separate"), extra["item"])]:
            other = m == "separate"
            rtl = (
                book["issued"][t]["sources"][m]["source_sha256"]
                if not other
                else "eca5be40b29b282ada24cbec4c8805bc7e73a9db10f45d2f577242dc8b5da27c"
            )
            require(item["rtl"] == rtl and item["proof"] is True, "wrong source")
            if files:
                name = "separate/k89x105_zero.json" if other else f"{t}_{m}.json"
                endpoints += read_job(
                    files[PREFIX + name], phase, t, "zero" if other else m, item
                )
            data = index.setdefault((t, m), {})
            data.setdefault("mapped", item["mapped"])
            ideal = 20_000_000 - min(item["ideal"]["setup_slack_fs"])
            data.setdefault("ideal", ideal)
            require(
                item["mapped"] == data["mapped"]
                and ideal == data["ideal"] == item["ideal"]["period_fs"],
                "drift",
            )
            if phase in SIDE:
                layout = item[phase]
                c = layout["connectivity"]
                require(
                    not any(
                        c[k]
                        for k in ("disconnected", "different_pins", "sta_exceptions")
                    )
                    and layout["antenna"] == layout["drc"] == 0
                    and c["nets"] == layout["nets"],
                    "failed qualification",
                )
                views = layout["views"]
                require(set(views) == {"tt", "ff", "ss"}, "missing corner")
                data[phase] = {}
                for k, v in views.items():
                    period = 20_000_000 - min(v["setup_slack_fs"])
                    require(
                        period == v["period_fs"]
                        and min(v["hold_slack_fs"]) >= 0
                        and 0 < period <= 20_000_000
                        and v["signal_annotation"] is True
                        and v["missing_checks"] is False
                        and v["limit_violations"] == 0,
                        "constraint",
                    )
                    data[phase][k] = period
                data[phase]["net"] = layout["net_sha256"]
        print(
            "Second reader", phase, "cumulative raw pin checks", endpoints, flush=True
        )
    require(
        all(
            datetime.fromisoformat(meta["prepare"]["updated_at"])
            < datetime.fromisoformat(meta[k]["created_at"])
            for k in SIDE
        ),
        "preparation chronology",
    )
    require(
        index["k89x105", "zero"] == index["k89x105", "separate"],
        "arithmetic perturbation survived mapping",
    )
    if raw or fetch:
        require(endpoints == 183 * 16 * 9, "missing endpoint checks")
    return index


def recount(index, forecast, verdict):
    with (DATA / "fpga.csv").open() as fp:
        ice = {(r["task"], r["method"]): r for r in csv.DictReader(fp)}
    require(
        set(ice) == set(itertools.product(forecast["orders"], METHODS)), "FPGA cohort"
    )
    corners = tuple(itertools.product((-25000, 25000), repeat=7))
    for group, tasks in forecast["draw"].items():
        summary = verdict["summary"][group]
        require(
            summary["n"] == summary["eligible_tasks"] == len(tasks)
            and summary["labels"] == summary["eligible_method_tasks"] == len(tasks) * 7
            and summary["placements"] == len(tasks) * 14
            and not summary["flags_by_route"],
            "retained eligibility",
        )
        forecasts = []
        for t in tasks:
            picks = forecast["orders"][t]
            for m in METHODS:
                src = ice[t, m]
                card = verdict["tasks"][t][m]
                require(
                    card["ideal_fs"] == index[t, m]["ideal"]
                    and card["qualified"] is True
                    and card["mapped"] == index[t, m]["mapped"]
                    and card["errors"] == {"left": [], "right": []}
                    and all(card[k] == a for k, a in picks["values"][m].items()),
                    "displayed per-method result",
                )
                require(
                    int(src["route_ps"])
                    == sorted(int(src[f"seed_{s}_ps"]) for s in (11, 29, 47))[1],
                    "median",
                )
                require(
                    index[t, m]["ideal"] == picks["values"][m]["ideal_fs"]
                    and int(src["ticks"]) == picks["values"][m]["ticks"],
                    "changed predictors",
                )
            forecasts.append(
                {
                    k: min(METHODS, key=lambda m: picks["values"][m][k])
                    for k in (
                        "ideal_fs",
                        "fpga_ps",
                        "ticks",
                        "depth",
                        "lut",
                        "mapped_gates",
                    )
                }
            )
            require(forecasts[-1] == picks["choice"], "selection changed")
        for view in ("tt", "ff", "ss", "left", "right"):
            counts = [0, 0, 0]
            flips = 0
            stable = [0, 0, 0]
            min_flips = max_flips = 0
            raw = []
            low = []
            high = []
            score = {m: [] for m in list(METHODS) + list(forecasts[0])}
            for t, choice in zip(tasks, forecasts, strict=True):
                values = []
                for m in METHODS:
                    a = index[t, m]
                    x = (
                        a[view]["tt"]
                        if view in SIDE
                        else max(a[side][view] for side in SIDE)
                    )
                    require(x == verdict["tasks"][t][m][view], "value mismatch")
                    values.append(x)
                diff = values[6] - values[4]
                counts[0 if diff < 0 else 1 if diff == 0 else 2] += 1
                flips += int(
                    diff * (index[t, "quantized"]["ideal"] - index[t, "zero"]["ideal"])
                    < 0
                )
                for k, ls in score.items():
                    ls.append(
                        Q(values[METHODS.index(choice.get(k, k))], min(values)) - 1
                    )
                raw.append(Q(diff, min(values)))
                # Unlike the analytic scorer enumerate all 128 simultaneous corners.
                box = []
                for signs in corners:
                    adj = [k + j for k, j in zip(values, signs, strict=True)]
                    box.append(Q(adj[6] - adj[4], min(adj)))
                stable[0 if max(box) < 0 else 2 if min(box) > 0 else 1] += 1
                before = index[t, "quantized"]["ideal"] - index[t, "zero"]["ideal"]
                min_flips += int(max(q * before for q in box) < 0)
                max_flips += int(min(q * before for q in box) < 0)
                low.append(min(box))
                high.append(max(box))
            expected = summary["int8_minus_zero"][view]
            require(
                expected["wins_ties_losses"] == counts
                and expected["stable_wins_ambiguous_losses"] == stable
                and expected["n"] == len(tasks),
                "wrong vote",
            )

            def mean(values):
                return sum(values) / len(values)

            def q(record):
                value = Q(record["num"], record["den"])
                require(
                    round(100 * float(value), 9) == record["percent"],
                    "different displayed percentage",
                )
                return value

            jack = [mean(raw[:i] + raw[i + 1 :]) for i in range(len(raw))]
            require(
                q(expected["mean_difference"]) == mean(raw)
                and list(map(q, expected["box_difference"])) == [mean(low), mean(high)]
                and list(map(q, expected["leave_one_out"])) == [min(jack), max(jack)],
                "sensitivity changed",
            )
            for k, ls in score.items():
                r = summary["scores"][view][k]
                require(
                    r["eligible"] == len(tasks)
                    and r["wins_including_ties"] == ls.count(0)
                    and abs(float(mean(ls)) * 100 - r["mean_pct"]) < 1e-8
                    and abs(float(max(ls)) * 100 - r["max_pct"]) < 1e-8,
                    "score changed",
                )
            if view == "tt":
                require(
                    summary["order_changes"]["ideal_fs_to_tt"]["flips"] == flips,
                    "reversal count",
                )
                print(
                    group,
                    counts,
                    round(100 * float(mean(raw)), 7),
                    flips,
                    "possible reversal range",
                    min_flips,
                    max_flips,
                )
                if group == "sample":
                    require(
                        (mean(raw) < 0)
                        is verdict["sample_lower_mean_regret_for_quantized"]
                        and (flips > 0)
                        is verdict["sample_strict_ideal_to_routed_reversal"],
                        "primary claim mismatch",
                    )


def verify(raw=False, fetch=False):
    require(
        sha((DIR / "method.md").read_bytes()) == METHOD_HASH,
        "different score definition",
    )
    book = source()
    order = (DIR / "predictions.json").read_bytes()
    require(sha(order) == ORDERS, "prediction seal")
    forecast = json.loads(order)
    require(
        forecast["draw"] == book["draw"]
        and set(forecast["orders"]) == set(book["issued"]),
        "cohort drift",
    )
    report = json.loads((DIR / "verdict.json").read_bytes())
    require(
        report["prediction"] == ORDERS
        and report["approved"] is report["physical"] is False,
        "claim type",
    )
    index = physical(book, raw, fetch)
    recount(index, forecast, report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history", action="store_true")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    if a.history:
        history()
    verify(a.raw, a.fetch)
