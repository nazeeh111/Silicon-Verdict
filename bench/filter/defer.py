"""Second-stage audit. Only jobs explicitly deferred in the public selective snapshot."""

import argparse
import subprocess
from fractions import Fraction as Q

import design as d
import freeze
import live
import selected
import verify

STOP = "d58cdac07ce6b24746c5a8f3349ed6ae65ba5e7a"
SHA = "930eab66944d1ec66ce146daccc75de04fe6303142aedfb3fb127df12af00ef2"
AUDIT = d.HERE / "deferred.json.z"
need = d.need


def fill():
    need(d.sha(live.DECISIONS.read_bytes()) == SHA, "choice record")
    for f in (
        "stops.json",
        "selective.json.z",
        "symmetric.json.z",
        "live-plan.md",
        "schedule.py",
        "live.py",
        "smooth.py",
        "selected.py",
    ):
        name = "bench/filter/" + f
        need(
            (d.ROOT / name).read_bytes()
            == subprocess.check_output(["git", "show", STOP + ":" + name], cwd=d.ROOT),
            "pre-audit identity",
        )
    stops, observed, graphs = selected.load()
    # Verify the original outcomes before resuming any partially completed run.
    for pair in live.PAIRS:
        for m, s, *_ in stops["tasks"][freeze.key(pair)]["jobs"]:
            r = observed[live.tag(pair, m, s)]
            need(
                d.sha(live.path(pair, m, s).read_bytes()) == r["original_sha256"],
                "changed selective report",
            )
    backlog = {}
    for pair in live.PAIRS:
        verdict = stops["tasks"][freeze.key(pair)]
        for name, seed in verdict["unrouted"]:
            item = live.tag(pair, name, seed)
            need(item not in observed and item not in backlog, "unlisted job")
            print("Deferred job", item, flush=True)
            r = live.job(pair, name, seed, graphs)
            score = verify.inspect(r)
            need(
                score * 10201 >= Q(verdict["period"]) * 10000
                or any(
                    Q(observed[live.tag(pair, name, k)]["period"]) * 10201
                    >= Q(verdict["period"]) * 10000
                    for k in d.SEEDS
                    if live.tag(pair, name, k) in observed
                ),
                "invalid earlier bound",
            )
            backlog[item] = r
    need(
        set(observed) | set(backlog) == live.available()
        and len(live.available()) == 72,
        "job census",
    )
    return backlog


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--execute", required=True, action="store_true")
    p.parse_args()
    data = fill()
    freeze.package(AUDIT, data, True)
    print("Audited", len(data), "additional jobs.", d.sha(AUDIT.read_bytes()))
