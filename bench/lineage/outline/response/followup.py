"""Replay the three registered OpenRCX options against the original and first fresh networks."""

import argparse

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import audit, run
from . import inputs as p

STAGE = "outline-lef"
RECORD = (
    "49477932378",
    "9ea306f6c7a21edd69e6bce9ee5b6a5b89f9c543",
    "c547f181f0e73e75afef66b9513627907a46e291",
    "973be29ce44df1bcc0a9aee36487b3b96518ef60a67ee6b3ae9af34f1207b6a3",
)
HASHES = {
    "setter": "46df3e0907a0a7cffb5466a9d0441faaf33f68e701eeaf39a4fc1419fa4a3ddb",
    "lef": "3d669748de337252b9383433137537e362783e15d0f240c3b52e8feed55477c1",
    "via": "4b70eccefe9c7bca273db34a1233179fa8c44a44f798094347dc8df027f318b8",
}
ROOT = audit.BASE / "followup"
PREFIXES = [audit.PREFIX + k + "/" for k in run.EXPERIMENTS]
NAMES = [k + "/" + name for k in run.EXPERIMENTS for name in audit.NAMES]


def fingerprint(summary, label):
    """Match every byte of each endpoint report, including ordered pins, and all diagnostics."""
    path, other = {}, {}
    for c in p.VIEWS:
        view = summary["reports"][label + "/" + c]
        require(not view["flagged"], "failed timing gate")
        for name, data in view["endpoints"].items():
            path[c, name] = data["path_sha256"]
        for name, sha in view["diagnostic_sha256"].items():
            other[c, name] = sha
    return summary["electrical"]["inventories"][label]["stable_sha256"], path, other


def compare_to_initial(reference, runs):
    require(set(runs) == set(HASHES) == set(run.EXPERIMENTS), "treatment roster")
    targets = {k: fingerprint(reference, k) for k in ("bare", "archive")}
    require(targets["bare"][0] != targets["archive"][0], "indistinct targets")
    result = {}
    for k, entry in runs.items():
        require(entry["qualified_fresh_comparison"], "unqualified fresh comparison")
        require(fingerprint(entry, "archive") == targets["archive"], "changed archive")
        match = [
            name for name, tag in targets.items() if fingerprint(entry, "bare") == tag
        ]
        require(len(match) == 1, "network or report mismatch")
        for name in ("filler", "repeat"):
            require(
                fingerprint(entry, name) == targets[match[0]], "changed repeat or fill"
            )
        require(
            entry["comparisons"]["scaled"]["different_slacks"] > 0
            and entry["electrical"]["inventories"]["scaled"]["stable_sha256"]
            != targets[match[0]][0],
            "unresponsive control",
        )
        result[k] = match[0]
    return result


def replay(raw=False, fetch=False, write=False):
    original = audit.replay(raw=raw, fetch=fetch)
    files = None
    if write:
        require(raw or fetch, "raw archive required")
        meta, files = archives.seal(*RECORD[:2], STAGE)
        audit.pin(meta, STAGE, RECORD, PREFIXES)
        for key in run.EXPERIMENTS:
            (ROOT / key).mkdir(parents=True, exist_ok=True)
        archives.retain(meta, STAGE, files, NAMES, prefix=audit.PREFIX, root=ROOT)
    data, meta = archives.read(STAGE, NAMES, prefix=audit.PREFIX, root=ROOT)
    audit.pin(meta, STAGE, RECORD, PREFIXES)
    if raw or fetch:
        if files is None:
            files = archives.raw(meta, STAGE, fetch)
        system = p.material(fetch)
    summaries = {}
    for k, pin in HASHES.items():
        summary = data[k + "/summary.json"]
        record = data[k + "/process.json"]
        require(digest(formatted(summary)) == pin, "different summary")
        audit.validate(record, summary, run.script(k), run.FOLLOWUP)
        if raw or fetch:
            require(record["inputs"] == system[1], "different extraction inputs")
            audit.rebuild(files, audit.PREFIX + k + "/", system, run.FOLLOWUP)
        summaries[k] = summary
        print(k, summary["comparisons"]["scaled"], flush=True)
    result = compare_to_initial(original, summaries)
    print("Fresh bare, repeat and filled matches to initial controls", result)
    print("HOLD. Model sensitivity only. No qualified post-fill signoff.")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("raw", "fetch", "write"):
        parser.add_argument("--" + flag, action="store_true")
    replay(**vars(parser.parse_args()))
