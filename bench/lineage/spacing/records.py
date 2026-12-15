"""Bind the assigned solver run, exact source, time grid and every stored bit."""

import argparse
import json

from asic.recurrence import archives
from characterization.transient import integrity
from manufacturing.records import digest, formatted, require

from ..capture import records as original
from . import protocol as p

DEST = p.HERE / "records"
INDEX = "3cb2c1524e8f8963bdd8e15318c0631679be76015dbe409260ce01ef42454a66"
PREFIX = integrity.PREFIX + "spacing/"
JOBS = "fbed4d55a2a0d84b29a82caacf2abf412b12c32c925589a677cc61950f824298"
FILES = [k + ".json" for k in p.STIMULI]


def launches():
    d = p.check.document(p.HERE / "runs.json", JOBS)
    records = d["runs"]
    require(
        set(records) == {c + "/" + s for c in p.VIEWS for s in p.CONDITIONS}
        and len({r["run"] for r in records.values()}) == 24
        and {r["head"] for r in records.values()} == d["workflows"].keys()
        and d["bound_inputs"]["bench/lineage/spacing/frozen.json"] == p.LOCK
        and d["stage"] == p.STAGE
        and d["approved"] is d["physical"] is False,
        "wrong run assignments",
    )
    return records


def evaluate(tag, pin, summaries, doc, files=None, saved=None):
    launch = launches()[tag]
    run = archives.check(pin, p.STAGE)
    require(
        run["head_sha"] == launch["head"]
        and pin["pin"]["run"] == launch["run"]
        and run["created_at"] == launch["launched"],
        "incorrect run",
    )
    members = integrity.bind(pin)
    c, s = tag.split("/")
    index = {"pilot.json"}
    groups = {}
    for code in p.STIMULI:
        case = doc["cases"][code]
        key = code + "/" + tag
        q = summaries[code + ".json"]
        idx = doc["decks"][key]
        require(
            q["model"]["condition"] == s
            and q["model"]["program"] == code
            and q["model"]["period_ps"] == idx["period_ps"],
            "wrong choice",
        )
        index.add("spacing/" + code + ".json")
        index.update(f"spacing/{code}-{n:03}.json" for n in range(q["chunks"]))
        groups[code] = original.accept(
            q,
            case,
            None if saved is None else saved[code],
            case["arm"],
            c,
            p.solver_mode(s),
            files,
            idx,
            doc["widths"][c],
            plan=p.PLAN,
            prefix=PREFIX,
            channel=code,
        )
        print(key, groups[code]["state"], groups[code]["bits"], flush=True)
    require(
        index == set(members) and (saved is None or set(saved) == set(groups)),
        "incomplete archive",
    )
    return groups


def retain(tag, commit):
    run = launches()[tag]["run"]
    meta, files = archives.seal(run, commit, p.STAGE)
    data = {k: json.loads(files[PREFIX + k]) for k in FILES}
    groups = evaluate(tag, meta, data, p.fixed(), files=files)
    path = DEST / tag
    saved = path / "waveform.json"
    if not (path / (p.STAGE + ".json")).exists():
        archives.retain(meta, p.STAGE, files, FILES, root=path, prefix=PREFIX)
    require(
        archives.read(p.STAGE, FILES, root=path, prefix=PREFIX) == (data, meta),
        "different summaries",
    )
    raw = formatted({k: v["strict"] for k, v in groups.items()})
    if not saved.exists():
        with saved.open("xb") as f:
            f.write(raw)
    require(saved.read_bytes() == raw, "different diagnostics")


def identities():
    return {
        tag: {
            name: digest((DEST / tag / name).read_bytes())
            for name in (p.STAGE + ".json", "waveform.json")
        }
        for tag in launches()
    }


def replay(raw=False, fetch=False):
    buf = (DEST / "index.json").read_bytes()
    require(digest(buf) == INDEX and buf == formatted(identities()), "unsealed records")
    frozen = p.fixed()
    out = {}
    for key in launches():
        root = DEST / key
        data, meta = archives.read(p.STAGE, FILES, root=root, prefix=PREFIX)
        memo = json.loads((root / "waveform.json").read_bytes())
        files = archives.raw(meta, p.STAGE, fetch) if raw or fetch else None
        out[key] = evaluate(key, meta, data, frozen, files, memo)
        del files
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--retain", nargs=2, metavar=("TAG", "COMMIT"))
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--fetch", action="store_true")
    opts = ap.parse_args()
    if opts.retain:
        retain(*opts.retain)
    else:
        replay(opts.raw, opts.fetch)
