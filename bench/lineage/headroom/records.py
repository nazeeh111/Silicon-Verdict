"""Authenticate the run roster, assigned deck, model and independently read traces."""

import argparse
import json

from asic.recurrence import archives
from characterization.transient import integrity
from manufacturing.records import digest, formatted, require

from ..capture import records as original
from . import protocol as p

DEST = p.HERE / "records"
INDEX = "60a4da488a78dd37ce1202eaed84da10f199eca683f96db1a1db85b7e31dde28"
PREFIX = integrity.PREFIX + "headroom/"
JOBS = "7b38c4b11049767582fd0041e8b6a086be92ed98fd8bc498744f5f04bfe14e5a"
FILES = [k + ".json" for k in p.STIMULI]


def launches():
    require(JOBS is not None, "jobs not sealed")
    d = p.src.check.document(p.HERE / "runs.json", JOBS)
    roster = d["runs"]
    require(
        set(roster) == {c + "/" + s for c in p.VIEWS for s in p.CONDITIONS}
        and len({r["run"] for r in roster.values()}) == 18
        and {r["head"] for r in roster.values()} == d["workflows"].keys()
        and d["bound_inputs"]["bench/lineage/headroom/frozen.json"] == p.LOCK
        and d["bound_inputs"]["bench/lineage/headroom/plan.md"] == p.PLAN
        and d["stage"] == p.STAGE
        and d["approved"] is d["physical"] is False,
        "wrong assignments",
    )
    return roster


def binding(doc, code, c, mode, item):
    """A valid historical observation is still inadmissible in this trial."""
    key = f"{code}/{c}/{mode}"
    require(
        key in doc["decks"]
        and c in p.VIEWS
        and mode in p.CONDITIONS
        and code in p.STIMULI,
        "unregistered waveform",
    )
    idx = doc["decks"][key]
    meta = item["model"]
    require(
        item["record"]["input_sha256"] == idx["deck"]
        and digest(formatted(meta)) == idx["model"]
        and meta["condition"] == mode
        and meta["program"] == code
        and meta["plan"] == p.PLAN
        and meta["period_ps"] == idx["period_ps"]
        and meta["stimulus"] == p.STIMULI[code]
        and meta["corner"] == c,
        "not the assigned headroom observation",
    )
    return idx


def evaluate(tag, receipt, summaries, doc, files=None, retained=None):
    assignment = launches()[tag]
    run = archives.check(receipt, p.STAGE)
    require(
        run["head_sha"] == assignment["head"]
        and receipt["pin"]["run"] == assignment["run"]
        and run["created_at"] == assignment["launched"],
        "different solver job",
    )
    manifest = integrity.bind(receipt)
    c, mode = tag.split("/")
    expected = {"pilot.json"}
    groups = {}
    for code in p.STIMULI:
        case = doc["cases"][code]
        item = summaries[code + ".json"]
        idx = binding(doc, code, c, mode, item)
        expected.add("headroom/" + code + ".json")
        expected.update(f"headroom/{code}-{n:03}.json" for n in range(item["chunks"]))
        groups[code] = original.accept(
            item,
            case,
            None if retained is None else retained[code],
            case["arm"],
            c,
            p.src.solver_mode(mode),
            files,
            idx,
            doc["widths"][c],
            plan=p.PLAN,
            prefix=PREFIX,
            channel=code,
        )
        print(code + "/" + tag, groups[code]["state"], groups[code]["bits"], flush=True)
    require(
        expected == set(manifest)
        and (retained is None or set(retained) == set(groups)),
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
        "wrong retained files",
    )
    raw = formatted({key: q["strict"] for key, q in groups.items()})
    if not saved.exists():
        with saved.open("xb") as f:
            f.write(raw)
    require(saved.read_bytes() == raw, "changed diagnostics")


def identities():
    return {
        tag: {
            k: digest((DEST / tag / k).read_bytes())
            for k in (p.STAGE + ".json", "waveform.json")
        }
        for tag in launches()
    }


def replay(book, raw=False, fetch=False):
    require(
        INDEX is not None and digest(formatted(book)) == p.LOCK,
        "unsealed observation set",
    )
    buf = (DEST / "index.json").read_bytes()
    require(
        digest(buf) == INDEX and buf == formatted(identities()), "wrong evidence index"
    )
    out = {}
    for tag in launches():
        root = DEST / tag
        data, meta = archives.read(p.STAGE, FILES, root=root, prefix=PREFIX)
        memo = json.loads((root / "waveform.json").read_bytes())
        files = archives.raw(meta, p.STAGE, fetch) if raw or fetch else None
        out[tag] = evaluate(tag, meta, data, book, files, memo)
        del files
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--retain", nargs=2, required=True, metavar=("TAG", "COMMIT"))
    retain(*ap.parse_args().retain)
