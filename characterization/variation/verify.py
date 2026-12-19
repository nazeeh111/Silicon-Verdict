"""Validate registered variation experiments and recover every saved transient."""

import argparse
import json
import subprocess
from decimal import Decimal as D
from functools import lru_cache
from itertools import product

from asic.recurrence import archives
from characterization.transient import integrity
from manufacturing.records import digest, formatted, require

from . import audit, readout, run, slices, spice
from . import cohort as c

ROOT = spice.HERE / "records" / "paths"
INDEX = ROOT / "index.json"
PIN = "3f25f279d31ba438ba2138167002676e5de814b6ce30cf0c40f2fcbd9a5ef171"
FREEZE = "4a1737dfc15efa4273e4877fd9e874e9150fe6e0"
PATHS = [
    ".github/workflows/reproduce.yml",
    "characterization/variation/paths.md",
    "characterization/variation/schedule.json",
    "characterization/variation/records/generator.json",
    *[
        "characterization/variation/" + name + ".py"
        for name in ("spice", "twins", "cohort", "run", "audit", "slices", "readout")
    ],
    *[
        x + ".py"
        for x in (
            "asic/accumulator/study",
            "asic/fourway/queries",
            "asic/fourway/delivery",
            "asic/fourway/support",
            "asic/recurrence/archives",
            "asic/recurrence/paths",
            "bench/fourpair/certificate",
            "bench/fourway/catalog",
            "firmware/fourway",
            "characterization/library",
            "characterization/transient/reduce",
            "characterization/transient/integrity",
            "characterization/transient/simulator",
            "manufacturing/records",
        )
    ],
]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=spice.HERE.parents[1])


@lru_cache(maxsize=8)
def code(commit):
    git("merge-base", "--is-ancestor", FREEZE, commit)
    reference = git("ls-tree", "-r", FREEZE, "--", *PATHS)
    require(
        len(reference.splitlines()) == len(PATHS)
        and git("ls-tree", "-r", commit, "--", *PATHS) == reference,
        "changed experiment",
    )


def independent(values, meta, observed):
    """Locate the old- and new-side samples using monotone side membership."""
    for lane, reference, answer in zip(
        c.LANES, meta["lanes"], observed["lanes_fs"], strict=True
    ):
        for label in ("q", "d"):
            col = 1 + meta["columns"].index(label + str(lane))
            initial = reference[label + "_before"]
            senses = [(z[col] > 0.6) - (z[col] < 0.6) for z in values]
            if initial:
                senses = [-s for s in senses]
            require(
                senses == sorted(senses)
                and senses[0] == -1
                and senses[-1] == 1
                and senses.count(0) <= 1,
                "crossing count",
            )
            old = senses.count(-1) - 1
            new = senses.index(1)
            times = [D(str(values[i][0])) * 10**15 for i in (old, new)]
            lo = int(times[0])
            hi = int(times[1]) + int(times[1] != int(times[1]))
            if new != old + 1:
                center = D(str(values[old + 1][0])) * 10**15
            else:
                u, v = [abs(D(str(values[i][col])) - D("0.6")) for i in (old, new)]
                center = (v * times[0] + u * times[1]) / (u + v)
            if label == "q":
                require(
                    lo <= 600000 <= hi and abs(round(center) - 600000) <= 1,
                    "source time",
                )
            else:
                require(
                    [lo - 600000, hi - 600000, round(center) - 600000] == answer,
                    "independent D arrival",
                )


def controls(result, card):
    cells = result["lanes_fs"]
    checks = result["checks_fs"]
    require(
        len(cells) == 8
        and all(
            len(row) == 3
            and all(type(t) is int for t in row)
            and 0 < row[0] <= row[2] <= row[1] < 3600000
            for row in cells
        ),
        "D sample order",
    )
    require(
        len(checks) == 2
        and all(
            len(case) == 2 and all(type(t) is int and 0 < t < 920000 for t in case)
            for case in checks
        ),
        "control delays",
    )
    spread = max(abs(a - b) for a, b in zip(*checks, strict=True))
    require(
        type(result["spread_fs"]) is int
        and result["spread_fs"] == spread
        and result["qualified"] is ((spread > 1) == (card == "local")),
        "control veto",
    )


def check(mode, level, receipt, report, files=None, fetch=False):
    key = f"{mode}/{level}"
    manifest = archives.check(receipt, c.STAGE)
    bound = integrity.bind(receipt)
    plan = slices.read()["panels"][key]
    if files is not None:
        code(manifest["head_sha"])
        require(run.configuration(mode, level, fetch) == plan, "reconstructed paths")
    control = audit.read()["both"]
    require(
        report["physical"] is report["approved"] is False
        and report["schema"] == "sv-path-draws-1"
        and report["evidence"] == "simulated_path_slices"
        and (report["mode"], report["level"]) == (mode, level)
        and report["schedule"] == c.PIN
        and report["models"] == control["models"]
        and report["tools"] == control["tools"],
        "experiment identity",
    )
    integrity.versions(report["tools"])
    require(
        len(report["terms"]) == 102
        and report["terms"].keys() == plan["jobs"].keys()
        and set(bound)
        == {"pilot.json", run.FILE, *(k + ".json" for k in plan["jobs"])},
        "unregistered or missing files",
    )
    terms = {}
    for card, n, seed, q in c.tags():
        name = slices.identifier(mode, level, card, n, q)
        job = plan["jobs"][name]
        entry = report["terms"][name]
        require(
            (job["card"], job["index"], job["seed"], job["quality"])
            == (card, n, seed, q)
            and bound[name + ".json"] == entry["trace"]
            and type(entry["rows"]) is int
            and entry["rows"] > 0,
            "wrong trace identity",
        )
        item = {k: v for k, v in entry.items() if k != "trace"}
        controls(item, card)
        if files is not None:
            body = files[integrity.PREFIX + name + ".json"]
            packet = json.loads(body)
            require(
                body == formatted(packet)
                and job["program"] == packet["program"]
                and job["init"] == packet["init"],
                "circuit or initialization",
            )
            program, names = slices.circuit(mode, level, card, q, fetch)
            data = spice.replay(packet, program, names, seed)
            current = readout.read(data, plan, job, packet)
            require(formatted(current) == formatted(item), "published label drift")
            independent(data, plan, item)
        terms[card, n, q] = item
    draws = readout.merge(terms)
    require(formatted(draws) == formatted(report["draws"]), "wrong numerical hulls")
    return {
        "mode": mode,
        "level": level,
        "source": manifest["head_sha"],
        "archive": receipt["pin"]["commit"],
        "run": receipt["pin"]["run"],
        "receipt": digest(formatted(receipt)),
        "summary": bound[run.FILE],
        "physical": False,
        "approved": False,
        "schedule": c.PIN,
        "simulations": len(terms),
        "rows": sum(v["rows"] for v in terms.values()),
        "draws": draws,
        "vetoes": sum(not v["qualified"] for v in terms.values()),
    }


def panel(mode, level, raw=False, fetch=False):
    folder = ROOT / mode / level
    reports, receipt = archives.read(
        c.STAGE, [run.FILE], prefix=integrity.PREFIX, root=folder
    )
    require(
        (folder / (c.STAGE + ".json")).read_bytes() == formatted(receipt),
        "receipt format",
    )
    material = archives.raw(receipt, c.STAGE, fetch) if (raw or fetch) else None
    result = check(mode, level, receipt, reports[run.FILE], material, fetch)
    print(
        "VERIFIED",
        mode,
        level,
        result["run"],
        result["simulations"],
        "traces",
        result["rows"],
        "samples",
        result["vetoes"],
        "vetoes",
        flush=True,
    )
    return result


def retain(mode, level, num, commit):
    require(PIN is None and not INDEX.exists(), "experiment locked")
    require(mode in c.LAYOUTS and level in c.LEVELS, "unknown arm")
    folder = ROOT / mode / level
    require(not folder.exists(), "already retained")
    receipt, files = archives.seal(num, commit, c.STAGE)
    report = json.loads(files[integrity.PREFIX + run.FILE])
    expected = check(mode, level, receipt, report, files)
    archives.retain(
        receipt, c.STAGE, files, [run.FILE], prefix=integrity.PREFIX, root=folder
    )
    require(
        formatted(panel(mode, level)) == formatted(expected),
        "unrepeatable data projection",
    )


def read():
    b = INDEX.read_bytes()
    require(PIN and digest(b) == PIN, "unrecognized study")
    return json.loads(b)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--record", action="store_true")
    group.add_argument("--retain", nargs=4)
    group.add_argument("--layout", choices=c.LAYOUTS)
    a = cli.parse_args()
    if a.retain:
        retain(*a.retain)
        return
    records = {}
    for mode, arm in product((a.layout,) if a.layout else c.LAYOUTS, c.LEVELS):
        key = f"{mode}/{arm}"
        result = panel(mode, arm, a.raw, a.fetch)
        records[key] = result
        if PIN is not None:
            require(formatted(read()[key]) == formatted(result), "changed draw set")
    if a.layout:
        return
    require(
        len(records) == len({r["run"] for r in records.values()}) == 6
        and sum(r["simulations"] for r in records.values()) == 612,
        "lost panel",
    )
    raw = formatted(records)
    if a.record:
        require(PIN is None, "fixed index")
        with INDEX.open("xb") as f:
            f.write(raw)
    else:
        require(PIN == digest(raw), "unexpected index")
    require(INDEX.read_bytes() == raw, "saved matrix differs")
    print("MATRIX", digest(raw))


if __name__ == "__main__":
    main()
