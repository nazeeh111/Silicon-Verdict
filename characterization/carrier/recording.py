"""Bound solver failures and rerun the exact capture with fewer saved vectors."""

import argparse
import csv
import json

from asic.recurrence import archives
from characterization.transient import integrity, journal, simulator
from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from . import composite, joint

HOME = composite.HOME.parent
RECORDINGS = joint.PLAN.with_name("recording.csv")
FAILURES = {
    "joint-ff-bank-refined": "d6df08e906f0f03bf70e7caa5f411bb00fc0866775fba4b183705e35dce65d37",
    "joint-ss-bank-refined": "2b781c009f4f2d366b9001db1f43d40458e5348637481fcd69e169eed1012974",
    "joint-tt-bank-refined": "ece6cea8b92903002f7f5d8f7617900f3aff2dcf36e01b0ef4ca34e26927df1e",
}
CONTROL = "09d3910ac16dfd966eb362268904dbd501bc1877a22813a89847d947da5877ef"
CONTROL_REPORT = "3b9186d5d9d17bc1ba5ddee6d9a038db64eb04dbab716c1a67a4ba654f17bdef"
MODE = "transient-joint"
TEST = "joint-tt-slice-refined"


def table():
    require(
        digest(RECORDINGS.read_bytes())
        == "851eec55ad395c5d0733f656cd374db131083875f6c8eae811c7b0935485cd00",
        "recording schedule",
    )
    with RECORDINGS.open() as f:
        cases = {
            "joint-" + r["corner"] + "-" + r["size"] + "-" + r["mode"]: r
            for r in csv.DictReader(f)
        }
    require(
        set(cases) == {"joint-" + s for s in composite.COMBINATIONS}, "recording frame"
    )
    return cases


def aborted(raw=False, fetch=False):
    cases = table()
    for name, h in FAILURES.items():
        f = HOME / "aborted" / (name + ".json")
        require(digest(f.read_bytes()) == h, "interrupted run changed")
        r = json.loads(f.read_bytes())
        pin = r["pin"]
        m = r["manifest"]
        row = cases[name]
        first = " ".join(
            [
                "Begin",
                name,
                digest(joint.PLAN.read_bytes()),
                row["original_sha256"],
                row["signals"],
            ]
        )
        require(
            m["conclusion"] == "failure"
            and m["path"] == ".github/workflows/reproduce.yml"
            and m["html_url"] == REPOSITORY + "/actions/runs/" + pin["run"]
            and m["artifacts"][0]["name"] == "audit-transient-joint-" + m["head_sha"]
            and r["physical"] is r["approved"] is False
            and r["outcome"] is None
            and r["log_extract"][0] == first
            and r["log_extract"][-1] == "ERROR: fatal error in ngspice, exit(1)",
            "interrupted result misclassified",
        )
        contents = integrity.bind(r)
        require(
            name + ".json" not in contents and name + "-score.json" not in contents,
            "unexpected solver output",
        )
        if raw or fetch:
            files = tree(pin["commit"], fetch)
            require(
                digest(files.pop("manifest.json")) == pin["manifest_sha256"],
                "different failure manifest",
            )
            files.pop("README.md")
            require(
                {k: digest(v) for k, v in files.items()} == m["files"],
                "interrupted run inventory",
            )
            partial = "partial-" + name + ".json"
            if pin["run"] != "49251083632":
                raw_record = json.loads(files[integrity.PREFIX + partial])
                stat = raw_record["inventory"]
                require(
                    contents.keys() == {"pilot.json", partial}
                    and journal.interrupted(raw_record["snapshot"]) == stat
                    and stat["decision"] == "withheld"
                    and set(stat["calls"]) == {name}
                    and stat["calls"][name]["disposition"] == "solver_diagnostic",
                    "wrong failure journal",
                )
            else:
                require(contents.keys() == {"pilot.json"}, "pre-journal attempt")
        print(name, pin["run"], r["log_extract"][1], list(contents))


def control(raw=False, fetch=False, admit=False):
    cases = table()
    row = cases[TEST]
    path = HOME / "recording"
    original = composite.HOME / "tt/slice/refined"
    name = TEST + "-score.json"
    source = TEST + ".json"
    sealed = path / (MODE + ".json")
    report = path / "comparison.json"
    allowed = admit and raw and CONTROL is None
    require(digest(sealed.read_bytes()) == CONTROL or allowed, "control identity")
    first, a = archives.read(MODE, [name], prefix=integrity.PREFIX, root=original)
    again, b = archives.read(MODE, [name], prefix=integrity.PREFIX, root=path)
    require(
        digest((original / (MODE + ".json")).read_bytes())
        == composite.PINS["tt-slice-refined"][0]
        and a["pin"]["run"] != b["pin"]["run"],
        "reused run",
    )
    for case, r in [(first, a), (again, b)]:
        require(
            integrity.bind(r)[source] == case[name]["raw_sha256"],
            "solver trace identity",
        )
        composite.verify_record(case[name])

    def stable(body):
        return {k: v for k, v in body.items() if k != "raw_sha256"}

    require(
        stable(first[name]) == stable(again[name]),
        "different checkpoint or solver record",
    )
    if raw or fetch:

        def extract(r):
            files = archives.raw(r, MODE, fetch)
            return json.loads(files[integrity.PREFIX + source])

        start = extract(a)
        finish = extract(b)
        require(
            start["input_sha256"] == row["original_sha256"]
            and finish["input_sha256"] == row["selective_sha256"]
            and finish["recording"]
            == {"mode": "output-columns-only", "original": start["input_sha256"]},
            "wrong recording control",
        )
        out = {}
        for case in (start, finish):
            trace = simulator.unpack(case["trace"])
            data = simulator.parse(trace, case["columns"])
            require(
                len(data) == case["rows"] == first[name]["rows"]
                and len(case["columns"]) == int(row["signals"])
                and joint.score(data, case["columns"], case["network"])
                == {k: first[name][k] for k in ("decision", "checkpoints")},
                "grid score mismatch",
            )
            out[case["input_sha256"]] = digest(trace.encode())
        require(
            len(set(out.values())) == 1
            and all(
                finish[k] == v
                for k, v in start.items()
                if k not in ("input_sha256", "trace")
            ),
            "different exported waveform",
        )
        result = formatted(
            {
                "original": a["pin"],
                "repeat": b["pin"],
                "rows": start["rows"],
                "signals": len(start["columns"]),
                "grids": out,
                "exported_values_equal": True,
                "checkpoints_equal": True,
                "physical": False,
                "approved": False,
            }
        )
        if allowed and not report.exists():
            with report.open("xb") as f:
                f.write(result)
        require(result == report.read_bytes(), "control report drift")
    require(
        digest(report.read_bytes()) == CONTROL_REPORT or allowed,
        "unverified comparison",
    )
    if allowed:
        print("RECORDING", digest(sealed.read_bytes()), digest(report.read_bytes()))
    return json.loads(report.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("--raw", "--fetch", "--admit", "--failures-only"):
        parser.add_argument(arg, action="store_true")
    opt = parser.parse_args()
    aborted(opt.raw, opt.fetch)
    if not opt.failures_only:
        print(control(opt.raw, opt.fetch, opt.admit))
