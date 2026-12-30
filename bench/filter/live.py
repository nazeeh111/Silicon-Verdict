"""Run one actual nextpnr job at a time. No access to responses beyond the request."""

import argparse
import subprocess

import design as d
import freeze
import routes
import schedule
import smooth

M = d.METHODS
S = d.SEEDS
PAIRS = smooth.cases()
PICKED = d.HERE / "selective.json.z"
DECISIONS = d.HERE / "stops.json"
ALL = [(p, m, s) for p in PAIRS for m in M for s in S]
need = d.need


def tag(pair, m, seed):
    return d.code(*pair, m) + "-" + str(seed)


def path(pair, m, seed):
    return smooth.WORK / d.code(*pair, m) / f"seed-{seed}.json"


def job(pair, m, s, graphs):
    ident = d.code(*pair, m)
    dest = smooth.WORK / ident
    record = graphs[ident]
    need(
        (dest / "top.v").read_text() == record["logic"] == smooth.rtl(*pair, m),
        "RTL identity",
    )
    need((dest / "pins.pcf").read_text() == d.pcf(), "different pins")
    raw = (dest / "map.json").read_bytes()
    need(
        d.sha(raw) == record["map_sha256"] and d.compact(raw) == record["graph"],
        "different map",
    )
    receipt = path(pair, m, s)
    duration = receipt.with_suffix(".ms")
    if not receipt.exists():
        need(not duration.exists(), "incomplete attempt")
        ms = d.route(dest, s)
        with duration.open("x") as f:
            f.write(str(ms))
    need(
        b"Program finished normally" in receipt.with_suffix(".log").read_bytes(),
        "failed tool run",
    )
    raw = receipt.read_bytes()
    public = freeze.public_report(raw)
    need(
        all(x not in public for x in (b"/Users/", b"/private/", b"/home/", b".work/")),
        "unpublishable field",
    )
    period, start, end = routes.parse(public)
    return {
        "sha256": d.sha(public),
        "original_sha256": d.sha(raw),
        "text": public.decode("ascii"),
        "period": str(period),
        "start": start,
        "end": end,
        "elapsed_ms": int(duration.read_text()),
        "map_sha256": record["map_sha256"],
    }


def available():
    choices = {path(*t): tag(*t) for t in ALL}
    actual = set(smooth.WORK.glob("*/seed-*.json"))
    need(actual <= choices.keys(), "unlisted route")
    return {choices[x] for x in actual}


def request(pair, query):
    options = {m: {str(s): (1, None) for s in S} for m in M}
    steps = []
    while True:
        result = schedule.frontier(options)
        if result["choice"]:
            name = result["choice"]
            return {
                "design": name,
                "jobs": steps,
                "period": str(max(x[1] for x in options[name].values())),
                "unrouted": [
                    [m, s] for m in M for s in S if options[m][str(s)][1] is None
                ],
            }
        m, k = result["next"]
        seed = int(k)
        steps.append([m, seed, result["best_case_effort"], result["worst_case_effort"]])
        response = query(pair, m, seed)
        need(response > 0 and options[m][k][1] is None, "bad job response")
        options[m][k] = (1, response)


def choose():
    maps = freeze.read(smooth.GRAPHS)
    smooth.verify(maps, True)
    records = {}

    def next_job(pair, m, s):
        name = tag(pair, m, s)
        need(name not in records, "repeat evaluation")
        print("Request", name, flush=True)
        record = job(pair, m, s, maps)
        records[name] = record
        print("Response", name, record["sha256"], flush=True)
        return routes.parse(record["text"].encode("ascii"))[0]

    verdict = {freeze.key(pair): request(pair, next_job) for pair in PAIRS}
    need(set(records) == available(), "unrequested result present")
    freeze.package(PICKED, records, True)
    return {
        "protocol": smooth.PROTOCOL,
        "protocol_sha256": d.sha((d.HERE / "live-plan.md").read_bytes()),
        "maps_sha256": d.sha(smooth.GRAPHS.read_bytes()),
        "selected_reports_sha256": d.sha(PICKED.read_bytes()),
        "tolerance_ppm": 20100,
        "selective_jobs": len(records),
        "deferred_jobs": 72 - len(records),
        "device_measurements": 0,
        "tasks": verdict,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--execute", action="store_true", required=True)
    args = cli.parse_args()
    for f in ("live-plan.md", "freeze.py", "design.py", "orders.json", "routes.py"):
        part = "bench/filter/" + f
        need(
            (d.ROOT / part).read_bytes()
            == subprocess.check_output(
                ["git", "show", smooth.PROTOCOL + ":" + part], cwd=d.ROOT
            ),
            "prior study changed",
        )
    if not PICKED.exists():
        need(not DECISIONS.exists(), "incomplete prior snapshot")
    answer = choose()
    freeze.put(DECISIONS, d.encode(answer), True)
    print(
        "Selected",
        answer["selective_jobs"],
        "deferred",
        answer["deferred_jobs"],
        d.sha(DECISIONS.read_bytes()),
    )
