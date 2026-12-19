"""Make a compact, offline view of two registered ngspice studies."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/probes/data.js"
MON = ROOT / "characterization/monitor"
VAR = ROOT / "characterization/variation"
LAYOUTS = ("four", "exchange4")
NAMES = (
    ("direct", "signed", "signed", "direct", "binary", "skew", "skew", "binary"),
    ("signed", "direct", "direct", "signed", "skew", "binary", "binary", "skew"),
)
RULES = ("conservative", "nominal", "fitted")
SPACINGS = ("low", "middle", "high", "guard", "sham")
MI = "4a650c2fdccfe5cc2c4eb7bcda527272692b8c290b1f16b0e95f3d468c2f6c05"
MS = "560f6dd8720d943dc91e78190dde78ef074707e02ef7f37317df6a148a8e666d"
VI = "3f25f279d31ba438ba2138167002676e5de814b6ce30cf0c40f2fcbd9a5ef171"
VS = "ef8a2a84af917eddb5d9fd20c4abd607df083e7615fe37f04edda5388425ca83"


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read(path, pin):
    blob = path.read_bytes()
    need(sha256(blob).hexdigest() == pin, str(path))
    return json.loads(blob)


def bits(row, lane):
    last = [x["states"][8 * lane : 8 * lane + 8] for x in row["samples"][-3:]]
    need(len(last) == 3 and row["valid"] and not any(row["veto"].values()), "control")
    return "".join(
        str(a) if a == b == c and a in (0, 1) else "?"
        for a, b, c in zip(*last, strict=True)
    )[::-1]


def captures():
    schedule = read(MON / "schedule.json", MS)
    records = read(MON / "records/index.json", MI)
    experiments = []
    for no, mode in enumerate(LAYOUTS):
        predict = schedule["forecasts"]["assignments"][mode]
        for letter, probe in zip("abcde", sorted(predict["probes"]), strict=True):
            spec = predict["probes"][probe]
            batches = {}
            for name in ("check", "rank"):
                path = MON / "records" / mode / letter / name
                rec = records[f"{mode}/{letter}/{name}"]
                manifest = read(path / "transient-preload.json", rec["receipt"])[
                    "manifest"
                ]["files"]
                source = read(
                    path / "monitor-readings.json",
                    manifest["audit/transient/reports/monitor-readings.json"],
                )
                need(
                    source["physical"] is source["approved"] is False
                    and rec["schedule"] == MS,
                    "monitor evidence",
                )
                batches[name] = (rec, source["records"])
            for trial in SPACINGS:
                record, obs = batches[
                    "rank" if trial in ("middle", "high") else "check"
                ]
                expected = (546 * spec["a"] + 625 * spec["b"]) % 256
                lanes = record["responses"][trial]["lanes"]
                waves = [
                    obs[f"mon-{mode}-{probe}-{trial}-{quality}"]
                    for quality in ("base", "fine")
                ]
                readings = []
                for j, entry in enumerate(lanes):
                    x, y = [bits(t, j + 6) for t in waves]
                    check = "".join(
                        a if a == b else "?" for a, b in zip(x, y, strict=True)
                    )
                    value = None if "?" in check else int(check, 2)
                    need(
                        value == entry["observed"]
                        and entry["lane"] == j + 6
                        and entry["expected"] == expected,
                        "lane recovery",
                    )
                    readings.append([x, y])
                experiments.append(
                    {
                        "layout": mode,
                        "id": probe,
                        "trial": trial,
                        "word": spec["a"],
                        "initial": spec["b"],
                        "bit": spec["bit"],
                        "period": spec["periods_ps"][trial],
                        "write": waves[0]["source"]["monitor"],
                        "expected": expected,
                        "lanes": readings,
                        "run": record["run"],
                        "archive": record["archive"],
                        "rail": [row["rail_aJ"] for row in waves],
                        "thresholds": {k: spec["thresholds_fs"][k] for k in RULES},
                        "choice": {k: predict["choices"][k]["pick"] for k in RULES},
                    }
                )
    need(len(experiments) == 50, "inputs")
    return experiments


def paths():
    plan = read(VAR / "schedule.json", VS)
    index = read(VAR / "records/paths/index.json", VI)
    groups = []
    for arm in "abc":
        layouts = {}
        for no, mode in enumerate(LAYOUTS):
            key = mode + "/" + arm
            src = index[key]
            meta = plan["panels"][key]
            need(
                src["physical"] is src["approved"] is False
                and src["schedule"] == VS
                and src["vetoes"] == 0,
                "path evidence",
            )
            need(tuple(z["method"] for z in meta["lanes"]) == NAMES[no], "assignment")
            series = {}
            for row in src["draws"]:
                need(
                    row["qualified"]
                    and row["index"] == len(series.setdefault(row["card"], [])),
                    "missing input",
                )
                series[row["card"]].append(
                    {"seed": row["seed"], "limits": row["intervals_fs"]}
                )
            layouts[mode] = {
                "run": src["run"],
                "archive": src["archive"],
                "draws": series,
                "predictions": meta["predictions"],
            }
        groups.append(
            {
                "arm": arm,
                "id": plan["selection"]["profiles"][arm]["name"],
                "layouts": layouts,
            }
        )
    return groups


def content():
    return {
        "schema": 1,
        "physical": False,
        "approved": False,
        "evidence": "ngspice",
        "training": False,
        "sources": {"captures": [MS, MI], "paths": [VS, VI]},
        "methods": dict(zip(LAYOUTS, NAMES, strict=True)),
        "captures": captures(),
        "paths": paths(),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    data = json.dumps(content(), separators=(",", ":"), sort_keys=True)
    script = ("globalThis.SV_PROBES=" + data + ";\n").encode()
    if a.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_bytes(script)
    need(OUT.read_bytes() == script, "rerun with --write after reviewing the sources")
    print("Probe records", len(script), sha256(data.encode()).hexdigest())
