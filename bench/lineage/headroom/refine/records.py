"""Match numerical settings to pinned runs and independent voltage replays."""

import argparse
import json

from asic.recurrence import archives
from characterization.transient import integrity
from manufacturing.records import digest, formatted, require

from ...capture import records as measurement
from .. import records as old
from . import protocol as p

JOBS = "19b29ea1dacba50f0466a811d075b81bda13b26263d452cf1716fb9335a9198e"
INDEX = "0270c5144acca9ca4057740e5a41235d16adacd6d5200d75e45b34fdbcfbed31"
DEST = p.HERE / "records"
FILES = [k + ".json" for k in p.PERIODS]
PREFIX = integrity.PREFIX + "refine/"


def assignments():
    r = p.prior.src.check.document(p.HERE / "runs.json", JOBS)
    jobs = r["runs"]
    require(
        set(jobs) == set(p.NEW)
        and len({v["run"] for v in jobs.values()}) == 4
        and r["inputs"]["bench/lineage/headroom/refine/frozen.json"] == p.LOCK
        and r["inputs"]["bench/lineage/headroom/frozen.json"] == p.prior.LOCK
        and r["stage"] == p.STAGE
        and r["physical"] is r["approved"] is False,
        "incomplete design",
    )
    return jobs


def sources():
    doc = p.fixed()
    hist = p.prior.src.check.document(p.prior.FROZEN, p.prior.LOCK)
    require(
        digest(formatted(old.identities())) == old.INDEX, "earlier record set changed"
    )
    return doc, hist


def bind(code, key, obj, docs):
    doc, hist = docs
    require(code in p.PERIODS and key in p.NEW, "unknown treatment")
    ref = doc["decks"][code + "/" + key]
    model = obj["model"]
    require(
        model["program"] == code
        and model["condition"] == model["which"] == key
        and model["plan"] == p.PLAN
        and model["period_ps"] == p.PERIODS[code]
        and model["corner"] == "ss"
        and model["stimulus"] == p.prior.STIMULI[code]
        and model["development_deck"]
        == ref["development"]
        == hist["decks"][code + "/ss/h175"]["deck"]
        and (model["step_ps"], model["reltol"]) == p.ALL[key]
        and digest(formatted(model)) == ref["model"]
        and obj["record"]["input_sha256"] == ref["deck"],
        "not the assigned numerical setting",
    )
    return ref


def evaluate(key, receipt, data, docs, files=None, memo=None):
    schedule = assignments()[key]
    m = archives.check(receipt, p.STAGE)
    require(
        receipt["pin"]["run"] == schedule["run"]
        and m["head_sha"] == schedule["head"]
        and m["created_at"] == schedule["created"],
        "different experiment",
    )
    manifest = integrity.bind(receipt)
    result = {}
    names = {"pilot.json"}
    for code in p.PERIODS:
        record = data[code + ".json"]
        idx = bind(code, key, record, docs)
        case = docs[1]["cases"][code]
        names.add("refine/" + code + ".json")
        names.update(f"refine/{code}-{j:03}.json" for j in range(record["chunks"]))
        result[code] = measurement.accept(
            record,
            case,
            None if memo is None else memo[code],
            case["arm"],
            "ss",
            key,
            files,
            idx,
            docs[1]["widths"]["ss"],
            plan=p.PLAN,
            prefix=PREFIX,
            channel=code,
        )
        print(code, key, result[code]["state"], result[code]["bits"], flush=True)
    require(
        set(manifest) == names and (memo is None or memo.keys() == result.keys()),
        "incomplete archive",
    )
    return result


def retain(key, sha):
    receipt, files = archives.seal(assignments()[key]["run"], sha, p.STAGE)
    data = {f: json.loads(files[PREFIX + f]) for f in FILES}
    outcome = evaluate(key, receipt, data, sources(), files)
    root = DEST / key
    if not (root / (p.STAGE + ".json")).exists():
        archives.retain(receipt, p.STAGE, files, FILES, prefix=PREFIX, root=root)
    require(
        archives.read(p.STAGE, FILES, prefix=PREFIX, root=root) == (data, receipt),
        "changed source",
    )
    body = formatted({k: r["strict"] for k, r in outcome.items()})
    memo = root / "waveform.json"
    if not memo.exists():
        with memo.open("xb") as f:
            f.write(body)
    require(memo.read_bytes() == body, "different waveform")


def identities():
    return {
        key: {
            f: digest((DEST / key / f).read_bytes())
            for f in ("waveform.json", p.STAGE + ".json")
        }
        for key in p.NEW
    }


def replay(raw=False, fetch=False, only_old=False):
    docs = sources()
    results = {}
    for key, mode in p.HISTORICAL.items():
        tag = "ss/" + mode
        root = old.DEST / tag
        data, meta = archives.read(
            p.prior.STAGE, old.FILES, root=root, prefix=old.PREFIX
        )
        memo = json.loads((root / "waveform.json").read_bytes())
        files = archives.raw(meta, p.prior.STAGE, fetch) if raw or fetch else None
        results[key] = old.evaluate(tag, meta, data, docs[1], files, memo)
        del files
    if only_old:
        return results
    require(
        INDEX and digest(formatted(identities())) == INDEX,
        "unverified numerical matrix",
    )
    require(
        (DEST / "index.json").read_bytes() == formatted(identities()),
        "different receipts",
    )
    for key in p.NEW:
        root = DEST / key
        data, meta = archives.read(p.STAGE, FILES, root=root, prefix=PREFIX)
        memo = json.loads((root / "waveform.json").read_bytes())
        files = archives.raw(meta, p.STAGE, fetch) if raw or fetch else None
        results[key] = evaluate(key, meta, data, docs, files, memo)
        del files
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("key", choices=p.NEW)
    cli.add_argument("sha")
    opts = cli.parse_args()
    retain(opts.key, opts.sha)
