"""Validate the public analysis chain without distributing individual observations."""

import argparse
import json
import re

from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from . import analysis as a
from . import issue as i
from . import rule as r
from . import source as src

FRAME = (
    "49410873850",
    "387f445d7723cb9280552bb8a6dc31cf1d37914b",
    "8d662a6af567cfc4005db906d7eed6af7b2a3aa1",
    "c78ce57e2b53286ac72945684a3df606b4536917796ac52da0b873f1c1301772",
    r.FRAME,
)
ISSUE = (
    "49415754891",
    "172455cc94f4feff55f8eaec1e7110f703624113",
    "f2ccbf30c6a7c9ec7c54278d4e20c10eacd89fab",
    "49a70c8a47f455ade5b62234f93db0a53671154458d8468701a314a788eed380",
    "c27e75f917f113c6a55c78ac745be196e90869bbc905b59be5773d1c7e06e9f1",
)
ASSESSMENT = (
    "49419656492",
    "c8e53f0dedbffb1005970252c63d4bcd95122c60",
    "3a0e8bd0f7bbc91043968636f543122f5cc9a055",
    "9730cfbcd9b7e598636f6f76b96bfbe4d819742869b0ec46d24e46084abbf1ca",
    "4df9c43de43138a429ad39a007df75db708c1a8cf3e26fb41fca9152b4e701bb",
)


def load(name, pin, remote=False, fetch=False):
    require(pin is not None, "no sealed " + name)
    run, head, sha, manifest, report = pin
    require(
        all(re.fullmatch(r"[a-f0-9]{40}", k) for k in (head, sha)), "invalid revision"
    )
    buf = (src.HERE / name).read_bytes()
    require(
        digest(buf) == report and formatted(json.loads(buf)) == buf, "altered " + name
    )
    if remote or fetch:
        f = tree(sha, fetch)
        require(
            set(f) == {"manifest.json", "README.md", "audit/" + name}
            and digest(f["manifest.json"]) == manifest
            and f["audit/" + name] == buf,
            "archive mismatch",
        )
        d = json.loads(f["manifest.json"])
        (item,) = d["artifacts"]
        require(
            d["head_sha"] == head
            and d["run_attempt"] == 1
            and d["path"] == ".github/workflows/thermal.yml"
            and d["html_url"] == REPOSITORY + "/actions/runs/" + run
            and d["files"] == {"audit/" + name: report}
            and d["conclusion"] == "success"
            and item["name"] == "audit-thermal-" + head
            and item["selected"] == 1,
            "wrong run",
        )
    return json.loads(buf)


def axes(remote=False, fetch=False):
    src.catalog()
    d = load("frame.json", FRAME, remote, fetch)
    require(
        d["same_50_boards"]
        and d["complete_axes"]
        and d["read_counter_values"] is False
        and d["catalog"] == src.LOCK
        and digest((src.HERE / "plan.md").read_bytes()) == r.PLAN
        and digest((src.HERE / "source.py").read_bytes()) == r.READER,
        "unexpected metadata",
    )
    for name, width in r.WIDTHS.items():
        row = d["metadata"][name]
        require(
            row["data_shape"] == [1, 50, 6, width, 101]
            and row["counts_dtype"] == "uint32"
            and row["axes"]["temperatures"]["values"]
            == [str(float(t)) for t in r.TEMPERATURES]
            and row["axes"]["ro_ids"]["unique"] == width,
            "axes mismatch",
        )
    return d


def issued(remote=False, fetch=False):
    axes(remote, fetch)
    doc = load("issue.json", ISSUE, remote, fetch)
    i.audit(doc)
    return doc


def verify(remote=False, fetch=False):
    issued(remote, fetch)
    result = load("assessment.json", ASSESSMENT, remote, fetch)
    q = result["held_out_quality"]
    require(
        result["forecast_receipt"] == ISSUE[-1]
        and result["schema"] == "sv-temperature-assessment-1"
        and result["complete"] is True
        and r.valid(q)
        and q["read"] == sum(r.WIDTHS.values()) * r.N * 5 * 101
        and set(result["records"]) == set(map(str, r.TARGETS))
        and all(result[k] == v for k, v in r.bounds().items())
        and result["counts_order"] == list(a.COLUMNS)
        and result["regret_scale"] == r.SCALE
        and result["method_order"] == {str(t): list(a.methods(t)) for t in r.TARGETS},
        "temperature scope",
    )
    for t in r.TARGETS:
        calc = a.summary(result["records"][str(t)], t)
        require(calc == result["summary"][str(t)], "changed board summary")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--phase", choices=("frame", "issue", "assessment"), default="assessment"
    )
    opts = cli.parse_args()
    value = {"frame": axes, "issue": issued, "assessment": verify}[opts.phase](
        opts.raw, opts.fetch
    )
    print("Verified", opts.phase, digest(formatted(value)), "external FPGA only")
    if opts.phase == "assessment":
        print(json.dumps(value["summary"][str(r.PRIMARY)], indent=2))
