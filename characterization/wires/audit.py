"""Independently rescore sealed one-tile decisions, optionally from 55 full records."""

import argparse
import csv
import json
import re
import subprocess
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "asic/accumulator"
URL = "https://github.com/nazeeh111/Silicon-Verdict"
ARCHIVE = "ac5ee94d91fbe050a0fe5eb648e5dd44769562e7"
MANIFEST = "29caedcbfd69ac8acb812fb1d80219f0c74d56f975dea51da8502cc9513f150c"
PLAN = "660ba836e36a7e9b7a5182bc18000c39b2132937475ea5b3b6b0d18481fa43b1"
STAGES = ("area", "area1", "area2", "area3", "clock35")
CORNERS = ("ff", "tt", "ss")
NAMES = ("add_draw", "add_search", "fir_draw", "fir_search")
CHOICES = "cafa15e99160c8e53ab212706a0b451ad1340afe5f1b4f600bfe31a2676128c4"
LANES = dict(
    zip(
        NAMES,
        [(2, 7, 3, 6), (2, 7, 4, 5), (8, 13, 9, 12), (8, 13, 10, 11)],
        strict=True,
    )
)
BASELINE = "10-10-10"
CASES = {f"{r}-{c}-{c}" for r, c in product([9, 10, 11], repeat=2)} | {
    "10-9-11",
    "10-11-9",
}


def need(value, reason):
    if not value:
        raise ValueError(reason)


def sha(data):
    return sha256(data).hexdigest()


def read(commit, path):
    return subprocess.check_output(["git", "show", commit + ":" + path], cwd=ROOT)


def fetch(commit):
    subprocess.run(
        ["git", "fetch", "--no-tags", URL + ".git", commit], check=True, cwd=ROOT
    )


def expected_reports(data):
    need(
        sha(data) == MANIFEST and sha((HERE / "plan.md").read_bytes()) == PLAN,
        "changed study",
    )
    doc = json.loads(data)
    need(
        doc["conclusion"] == "success"
        and doc["head_sha"] == "582cf4b2ffb22de944a672028cd1b431bc192aee"
        and doc["html_url"] == URL + "/actions/runs/49225335067"
        and doc["path"] == ".github/workflows/wires.yml",
        "run",
    )
    files = doc["files"]
    need(
        set(files)
        == {
            "audit/summary.json",
            *(f"audit/{k}-{name}.json" for k in STAGES for name in CASES),
        },
        "missing reports",
    )
    return files


def substitute(line, number):
    match = re.search(r"\S+(\s*)$", line)
    need(match is not None, "missing numeric field")
    return line[: match.start()] + format(number, "f") + match[1]


def check_wire(source, factors, ledger):
    """Rebuild hashes from a line-oriented parser with exact sums per D_NET."""
    rr, gg, mm = [Decimal(t) / 10 for t in factors]
    rows = source.decode("ascii").splitlines(True)
    for unit in ("*C_UNIT 1 PF\n", "*R_UNIT 1 OHM\n", "*T_UNIT 1 NS\n"):
        need(rows.count(unit) == 1, "SPEF units")
    ground = mutual = resistors = nets = 0
    section = None
    mark = None
    connection = {}
    terminals = set()
    pair = {}
    for i, line in enumerate(rows):
        fields = line.split()
        if not fields:
            continue
        token = fields[0]
        if token == "*D_NET":
            need(mark is None, "unclosed network")
            nets += 1
            mark = i
            net = fields[1]
            delta = Decimal(0)
            sum_cap = Decimal(0)
        if token == "*END":
            need(mark is not None and section == "*RES", "end of net")
            total = Decimal(rows[mark].split()[-1])
            need(abs(total - sum_cap) <= sum_cap / 100000, "net capacitance")
            if delta:
                rows[mark] = substitute(rows[mark], total + delta)
            mark = None
            section = None
        elif token in ("*CAP", "*RES"):
            section = token
        elif section is not None:
            value = Decimal(fields[-1])
            need(value.is_finite() and value >= 0, "invalid element")
            if section == "*RES":
                f = rr
                resistors += 1
                terminals.update(fields[1:3])
                for node in fields[1:3]:
                    need(
                        connection.setdefault(node, net) == net,
                        "resistor outside network",
                    )
            elif len(fields) == 3:
                f = gg
                ground += 1
                terminals.add(fields[1])
                need(connection.setdefault(fields[1], net) == net, "terminal map")
            else:
                f = mm
                mutual += 1
                a, b = sorted(fields[1:3])
                pair.setdefault((a, b, value), []).append(net)
            other = f * value
            if section == "*CAP":
                sum_cap += value
                delta += other - value
            if value != other:
                rows[i] = substitute(line, other)
    need(
        mark is None
        and all(
            len(entries) == 2
            and entries[0] != entries[1]
            and sorted([connection[a], connection[b]]) == sorted(entries)
            for (a, b, _), entries in pair.items()
        ),
        "mutual pair",
    )
    need(
        ledger
        == {
            "original": sha(source),
            "variant": sha("".join(rows).encode("ascii")),
            "nets": nets,
            "nodes": len(terminals),
            "resistors": resistors,
            "ground_caps": ground,
            "mutual_copies": mutual,
            "factors_tenths": factors,
        },
        "wire reconstruction",
    )


def lead(row):
    # STA output is in seconds. The input delay is 4 ns, the period 20 ns.
    return round(Decimal(16000000) - Decimal(row["slack"]) * 10**15)


def raw_path(item, receipt, raw):
    need(sha(raw.encode()) == receipt["report_sha256"], "path digest")
    (r,) = json.loads(raw, parse_float=Decimal)["checks"]
    pins = [(name, edge) for _, edge, p, q in item["path"] for name in (p, q)]
    levels = {"^": 0, "v": 1, "rise": 0, "fall": 1, "r": 0, "f": 1}
    observed = [(x["pin"], levels[x["sv_transition"]]) for x in r["source_path"]]
    need(
        (r["type"], r["path_type"], r["startpoint"], r["endpoint"])
        == ("check", "max", "ui_in[0]", pins[-1][0])
        and pins == observed
        and lead(r) == receipt["required_fs"],
        "directed path disagreement",
    )


def controls(data, nominal, raw):
    need(
        not data["issues"]
        and set(data["max_min_slack_fs"]) == {"reg_min", "reg_max"}
        and all(v > 0 for v in data["max_min_slack_fs"].values()),
        "electrical failure",
    )
    for f in ("setup.rpt", "limits.rpt", "fanout.rpt"):
        need(data["sha256"][f] == sha(b""), "failed qualification")
    if raw is None:
        return
    need(
        set(raw)
        == {
            "annotation.rpt",
            "setup.rpt",
            "limits.rpt",
            "fanout.rpt",
            "pulse.rpt",
            "select_max.json",
        }
        and all(sha(v.encode()) == data["sha256"][k] for k, v in raw.items()),
        "control report",
    )
    lines = raw["annotation.rpt"].strip().splitlines()
    need(
        lines[-1] == "Found 0 partially unannotated drivers."
        and lines[0] == f"Found {len(nominal['dummy_outputs'])} unannotated drivers."
        and sorted(x.strip() for x in lines[1:-1]) == nominal["dummy_outputs"]
        and "slack (MET)" in raw["pulse.rpt"]
        and "VIOLATED" not in raw["pulse.rpt"],
        "annotation or pulse",
    )
    refs = {
        v["endpoint"]
        for n, v in nominal["select_max"].items()
        if int(n) // 8 in (0, 1, 14)
    }
    rows = json.loads(raw["select_max.json"], parse_float=Decimal)["checks"]
    named = {x["endpoint"] for x in rows}
    need(
        len(rows) == len(named) >= 99
        and named == {x["endpoint"] for x in nominal["select_max"].values()}
        and all(
            x["startpoint"] == "ui_in[0]" and x["path_type"] == "max" for x in rows
        ),
        "endpoint population",
    )
    need(
        max(lead(x) for x in rows if x["endpoint"] in refs)
        == data["reference_ceiling_fs"],
        "changed reference ceiling",
    )


def compare(item, tags, observations, ceilings):
    """Directly compare each ordered pair at both sites and all cell corners."""
    if not item["available"]:
        return {"status": "unavailable"}
    need(
        item["direction"] in ("direct", "challenger") and len(tags) == 4,
        "ordered pairs",
    )
    pairs = []
    refs = []
    sign = 1 if item["direction"] == "direct" else -1
    for c in CORNERS:
        times = [observations[q[c]]["required_fs"] for q in tags]
        refs.extend(t - ceilings[c] for t in times)
        pairs.extend(sign * (v - u) for u, v in zip(times[:2], times[2:], strict=True))
    enough = all(x > 50000 for x in refs)
    return {
        "gap_fs": min(pairs),
        "signed_gaps_fs": pairs,
        "reference_fs": min(refs),
        "score_fs": min(*pairs, *refs),
        "opposite_score_fs": min(-max(pairs), min(refs)),
        "pass": enough and all(x > 50000 for x in pairs),
        "opposite_pass": enough and all(x < -50000 for x in pairs),
        "status": "eligible",
    }


def bind(rows):
    # Reuse the original command serializer only for the query fingerprints.
    # The SPEF reconstruction and score arithmetic are independent.
    from asic.accumulator.timing import query

    lock = (BASE / "lock.json").read_bytes()
    need(sha(lock) == CHOICES, "changed trial lock")
    frozen = json.loads(lock)["trials"]
    for name, item in rows.items():
        need(
            all(
                item[k] == frozen[name][k] for k in ("direction", "stimulus", "target")
            ),
            "new trial",
        )
        if item["available"]:
            need(tuple(p["lane"] for p in item["paths"]) == LANES[name], "wrong pair")
            for p, signatures in zip(item["paths"], item["queries"], strict=True):
                need(
                    signatures == {c: sha(query(p, c).encode()) for c in CORNERS},
                    "command drift",
                )
        else:
            need("queries" not in item and "score_fs" not in item, "unavailable score")


def inspect(mode, scenarios, pins, raw, download, reports=None):
    need(set(scenarios) == CASES, "wire grid")
    folder = BASE / mode
    original_manifest = (folder / "manifest.json").read_bytes()
    signed = json.loads(original_manifest)["files"]

    def data(name):
        content = (folder / (name + ".json")).read_bytes()
        need(sha(content) == signed["audit/" + name + ".json"], "different original")
        return json.loads(content)

    chip = data("design")
    held = data("selection")["outcomes"]
    prior = data("paths")
    rows = {
        name: held["development"][name]["selected"]
        if mode == "area"
        else held["prospective"][name]
        for name in NAMES
    }
    bind(rows)
    queries = {
        look[c]: path
        for m in rows.values()
        if m["available"]
        for path, look in zip(m["paths"], m["queries"], strict=True)
        for c in CORNERS
    }
    source = None
    if raw:
        key = chip["run_receipt"]["evidence"]
        if download:
            fetch(key)
        source = read(key, "submission/tt_um_silicon_verdict.nom.spef")
        need(sha(source) == chip["spef_sha256"], "SPEF origin")
    seen = set()
    for pattern, job in scenarios.items():
        need(
            job["physical"] is job["postfill"] is job["approval"] is False
            and job["mode"] == mode
            and job["source"] == sha(original_manifest)
            and job["base_gds"] == chip["gds_sha256"]
            and job["plan"] == PLAN,
            "wrong decision or build",
        )
        wires = job["ledger"]
        factors = list(map(int, pattern.split("-")))
        need(
            wires["factors_tenths"] == factors
            and wires["original"] == chip["spef_sha256"]
            and (wires["variant"] == wires["original"]) == (pattern == BASELINE)
            and wires["variant"] not in seen
            and wires["nodes"] == wires["ground_caps"] > 0
            and wires["mutual_copies"] > 0
            and wires["mutual_copies"] % 2 == 0,
            "interconnect ledger",
        )
        seen.add(wires["variant"])
        obs = job["paths"]
        need(
            set(obs) == set(queries)
            and all(v["status"] == "exact" for v in obs.values()),
            "missing directed path",
        )
        body = None
        if raw:
            check_wire(source, factors, wires)
            name = f"audit/{mode}-{pattern}.json"
            blob = (
                read(ARCHIVE, name)
                if reports is None
                else (reports / Path(name).name).read_bytes()
            )
            need(sha(blob) == pins[name], "archive member")
            body = json.loads(blob)
            need(
                body["result"] == job
                and body["conditional"].keys() == obs.keys()
                and set(body["electrical"]) == set(CORNERS),
                "changed local score or incomplete raw set",
            )
            for tag, path in queries.items():
                raw_path(path, obs[tag], body["conditional"][tag])
        limits = {}
        need(
            set(job["controls"]) == set(CORNERS)
            and set(job["decisions"]) == set(NAMES),
            "missing cell view",
        )
        for c in CORNERS:
            limits[c] = job["controls"][c]["reference_ceiling_fs"]
            controls(
                job["controls"][c],
                chip["timing"][c],
                body["electrical"][c] if raw else None,
            )
            if pattern == BASELINE:
                need(
                    limits[c] == chip["timing"][c]["reference_ceiling_fs"]
                    and all(obs[k] == prior[k] for k in queries),
                    "nominal mismatch",
                )
        for arm, item in rows.items():
            out = compare(item, item.get("queries"), obs, limits)
            need(out == job["decisions"][arm], "decision drift")
            if item["available"] and pattern == BASELINE:
                need(
                    out["score_fs"] == item["score_fs"]
                    and out["pass"] is item["clears_25ps"],
                    "nominal score",
                )
    return len(queries) * len(scenarios)


def check(raw=False, download=False, reports=None):
    manifest = (HERE / "manifest.json").read_bytes()
    expected = expected_reports(manifest)
    content = (HERE / "summary.json").read_bytes()
    need(expected["audit/summary.json"] == sha(content), "summary digest")
    if download:
        fetch(ARCHIVE)
    if reports is not None:
        raw = True
        need(
            {p.name for p in reports.glob("*.json")} == {Path(s).name for s in expected}
            and (reports / "summary.json").read_bytes() == content,
            "local evidence set",
        )
    elif raw or download:
        need(
            manifest == read(ARCHIVE, "manifest.json")
            and content == read(ARCHIVE, "audit/summary.json"),
            "public tree",
        )
    values = json.loads(content)
    need(set(values) == set(STAGES), "missing stage")
    total = 0
    for mode in STAGES:
        total += inspect(
            mode, values[mode], expected, raw or download, download, reports
        )
        print(mode, len(CASES), "scenarios replayed", flush=True)
    need(total == 1584, "endpoint count")
    return values


def export(data):
    buf = StringIO()
    out = csv.writer(buf, lineterminator="\n")
    out.writerow(
        [
            "layout",
            "arm",
            "resistance_tenths",
            "ground_cap_tenths",
            "mutual_cap_tenths",
            "status",
            "signed_gap_fs",
            "control_fs",
            "worst_fs",
            "reverse_fs",
            "clears",
            "reverse_clears",
            "changed_signs",
        ]
    )
    for mode in STAGES:
        for name in NAMES:
            base = data[mode][BASELINE]["decisions"][name]
            for key in sorted(CASES):
                row = data[mode][key]["decisions"][name]
                basecols = [mode, name, *key.split("-"), row["status"]]
                if row["status"] == "unavailable":
                    out.writerow(basecols + [None] * 7)
                    continue
                changed = sum(
                    a * b < 0
                    for a, b in zip(
                        row["signed_gaps_fs"], base["signed_gaps_fs"], strict=True
                    )
                )
                out.writerow(
                    [
                        *basecols,
                        row["gap_fs"],
                        row["reference_fs"],
                        row["score_fs"],
                        row["opposite_score_fs"],
                        int(row["pass"]),
                        int(row["opposite_pass"]),
                        changed,
                    ]
                )
    return buf.getvalue().encode()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--local-objects", action="store_true")
    source.add_argument("--fetch", action="store_true")
    source.add_argument(
        "--reports",
        type=Path,
        help="check all regenerated reports using local source objects",
    )
    p.add_argument("--write", type=Path)
    o = p.parse_args()
    data = export(check(o.local_objects, o.fetch, o.reports))
    if o.write:
        with o.write.open("xb") as f:
            f.write(data)
    else:
        need((HERE / "scores.csv").read_bytes() == data, "stale contrast table")
    print(
        "PASS 55 SPEF cases, 165 control views and 1584 directed",
        "reports" if o.local_objects or o.fetch or o.reports else "receipts",
    )
