"""Run each distinct Tcl in a fresh process, preserving every answer and every trial."""

import argparse
import json
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import batched
from pathlib import Path

from asic.accumulator.study import pack, unpack
from asic.deployment.conditional import inspect
from asic.recurrence import archives, gates, replay
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import chains as c
from . import delivery, logic, score
from . import stage as s
from . import support as u

JOBS = {"four": "feedback-set-primary", "exchange4": "feedback-set-exchange"}
ROOT = c.ROOT / "queries"
PREFIX = "audit/fourway/reports/"
PINS = {
    "exchange4": "95d71be66adec7f5358f6d8b1cccfa18fe0c1693cd4ffd4f7b678dab236d00a2",
    "four": "748c28a94bb00ff0fd7ad09daaf9f235ee34688fc8d9afade9abef9b0e8efe9d",
}
BATCH = 128


def stimuli(book, mode):
    paths = book["paths"][mode]
    words = defaultdict(list)
    for row in book["rows"]:
        items = [paths[uid] for uid in row["links"][mode]]
        require([p["lane"] for p in items] == list(c.LANES), "lane census")
        b, q, r = row["states"]
        j = row["bit"]
        launch = (b ^ q).bit_length() - 1
        for item in items:
            steps = item["path"]
            require(
                item["output"] == j
                and steps[0][1] == (b >> launch & 1)
                and steps[-1][1] == (q >> j & 1)
                and ((q ^ r) >> j & 1),
                "wrong transition",
            )
        words[row["a"], b].extend(items)
    require(len(words) == book["summary"]["words"], "unique trial count")
    return words


def batches(book, mode, net_hash, network=None, prior=None, root=s.OUT):
    require((network is None) != (prior is None), "choose one replay")
    src = {"arms": {}, "net": net_hash, "panel": "dsp"}
    words = stimuli(book, mode)
    results = []
    for j, batch in enumerate(batched(sorted(words), 24)):
        kwargs = {
            "extra": {q: words[q] for q in batch},
            "words": lambda a, b, n: logic.answer(mode, a, b, n),
        }
        tb, counts = gates.build(src, src, **kwargs)
        expected = {
            **counts,
            "testbench": digest(tb.encode()),
            "netlist": net_hash,
            "mutations": {
                "bad_data": "direction mismatch snapshot 1",
                "extra_pulse": "sel=0f expected=a3 actual=a7",
            },
            "evidence": "functional_gate_simulation",
            "device_tested": False,
        }
        if network is not None:
            result = gates.simulate(
                root / mode / f"gate-{j}", network, src, src, **kwargs
            )
        else:
            result = prior[j]
        require(result == expected, "missing edges, bus checks or bad-pin controls")
        results.append(result)
        if network is not None:
            print(
                mode,
                "gate",
                j,
                counts["bus_reads"],
                counts["internal_pin_checks"],
                flush=True,
            )
    require(
        (prior is None or prior == results)
        and sum(r["directed_snapshots"] for r in results) == 16 * len(book["rows"]),
        "gate accounting",
    )
    return results


def commands(book, mode):
    requests = {}
    owners = defaultdict(list)
    paths = book["paths"][mode]
    used = {p for row in book["rows"] for p in row["links"][mode]}
    require(used == set(paths), "unbound paths")
    for name, item in paths.items():
        require(
            name
            == digest(formatted({k: v for k, v in item.items() if k != "scripts"})),
            "edited path",
        )
        for k in CORNERS:
            script = replay.command(item, k)
            uid = digest(script.encode())
            require(
                uid == item["scripts"][k]
                and requests.setdefault(uid, (item, script))[1] == script,
                "changed Tcl",
            )
            owners[uid].append(name)
    require(len(requests) == book["summary"]["queries"][mode], "wrong query census")
    return requests, owners


def solve(mode, book, sta=None, fetch=False, saved=None):
    require((saved is None) != (sta is None), "one evidence source required")
    claims = score.read()["layouts"][mode]
    run = s.OUT / "reports"
    files = None
    if saved is None:
        verify(fetch)
        files = delivery.record(mode, fetch)
        require(
            digest(files[1]) == claims["net"]
            and files[0]["gds_sha256"] == claims["gds"],
            "different layout",
        )
    else:
        saved = saved.copy()

    def store(name, value=None):
        key = mode + "-" + name + ".json"
        if saved is None:
            delivery.save(run / key, formatted(value), True)
            return value
        return json.loads(saved.pop(PREFIX + key))

    if saved is None:
        checked = batches(book, mode, claims["net"], network=files[1])
        store("gates", checked)
    else:
        checked = batches(book, mode, claims["net"], prior=store("gates"))
    commands_by_hash, owners = commands(book, mode)
    answers = {}
    errors = []
    for i, subset in enumerate(batched(sorted(commands_by_hash), BATCH)):
        fn = f"batch-{i:03d}"
        if saved is None:
            calls = {k: commands_by_hash[k] for k in subset}
            results = replay.run(sta, s.OUT / mode / fn, files, calls, 2)
            body = pack(results)
            require(unpack(body) == results, "lossy answers")
            store(fn, body)
        else:
            results = unpack(store(fn))
        require(set(results) == set(subset), "incomplete reply set")
        for uid, body in results.items():
            interpretations = [
                inspect(book["paths"][mode][k], body) for k in owners[uid]
            ]
            require(
                all(r == interpretations[0] for r in interpretations),
                "ambiguous shared command",
            )
            reply = interpretations[0]
            if reply["status"] == "exact":
                (point,) = json.loads(body, parse_float=Decimal)["checks"]
                error, delay = score.arithmetic(point, "max")
                require(abs(delay - reply["required_fs"]) <= 6, "timing reconstruction")
                errors.append(round(error * 1000))
            answers[uid] = {
                "status": reply["status"],
                "period_fs": reply.get("required_fs"),
                "reply": digest(body.encode()),
            }
        print(mode, fn, len(answers), len(commands_by_hash), flush=True)
    tally = {
        k: sum(batch[k] for batch in checked)
        for k in ("bus_reads", "trials", "internal_pin_checks", "directed_snapshots")
    }
    packet = {
        "mode": mode,
        "run": JOBS[mode],
        "seal": u.PIN,
        "net": claims["net"],
        "gds": claims["gds"],
        "physical": False,
        "approved": False,
        "evidence": "asic_gate_and_path_simulation",
        "schema": "sv-common-replies-1",
        "coverage": dict(Counter(x["status"] for x in answers.values())),
        "max_residual_attoseconds": max(errors, default=None),
        "gates": tally,
        "answers": answers,
    }
    require(store("result", packet) == packet and not saved, "recounted data differ")
    print(mode, tally, packet["coverage"])
    return packet


def audit(mode, book, raw=False, fetch=False, admit=False):
    job = JOBS[mode]
    name = mode + "-result.json"
    root = ROOT / mode
    rows, receipt = archives.read(job, [name], root=root, prefix=PREFIX)
    h = digest((root / (job + ".json")).read_bytes())
    require(
        PINS.get(mode) == h or (raw and admit and mode not in PINS),
        "unrecognized timing run",
    )
    doc = rows[name]
    paths, owners = commands(book, mode)
    meta = receipt["manifest"]
    summary = score.read()["layouts"][mode]
    keys = {
        PREFIX + mode + "-" + key + ".json"
        for key in [
            "result",
            "gates",
            *(f"batch-{i:03d}" for i, _ in enumerate(batched(paths, BATCH))),
        ]
    }
    require(
        set(meta["files"]) == keys
        and doc["mode"] == mode
        and doc["run"] == job
        and doc["seal"] == u.PIN
        and doc["physical"] is doc["approved"] is False
        and doc["net"] == summary["net"]
        and doc["gds"] == summary["gds"]
        and set(doc["answers"]) == set(paths) == set(owners)
        and doc["coverage"]
        == dict(Counter(q["status"] for q in doc["answers"].values())),
        "source or scope mismatch",
    )
    if raw or fetch:
        require(
            solve(mode, book, saved=archives.raw(receipt, job, fetch)) == doc,
            "different evaluation",
        )
    print(mode, h, doc["coverage"], doc["gates"])
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=JOBS)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--admit", action="store_true")
    cli.add_argument("--sta", type=Path)
    a = cli.parse_args()
    data = u.read()
    if a.sta:
        require(not a.raw and not a.admit, "new run")
        solve(a.mode, data, sta=a.sta.resolve(), fetch=a.fetch)
    else:
        audit(a.mode, data, a.raw, a.fetch, a.admit)
