"""Revisit a single timed-out route. Preserve all original labels and failures on disk."""

import argparse
import json
import subprocess
from pathlib import Path

import acquisition as act
import control
from generate import encoded, hashfile, issue, require

from asic.recurrence import archives

KEY = ("k33x49", "digits")
STAGE = "budget-blue-repair"
BLOB = "_".join(KEY) + ".json"
ROOT = act.directory("blue")
AUDIT = ROOT / "repeat"
PREFIX = "audit/budget/blue/records/"
HOLDOUT = "4de1966cf14589939a4b722d20b6045cf272b5c220dc39fb1c4b07ef5ebda245"
PIN = "c434ca390355e7df353dd78363cd056b9c0e070194bedfe80794be1ac51c6515"


class Process:
    """Only the wall-clock deadline on this one OpenROAD call changes."""

    STDOUT = subprocess.STDOUT
    routes = 0

    @classmethod
    def run(cls, argv, **kwargs):
        if argv[0] == "openroad":
            require(
                kwargs["timeout"] == 600
                and cls.routes == 0
                and argv[1:5] == ["-no_init", "-threads", "1", "-exit"],
                "route mismatch",
            )
            kwargs["timeout"] = 2400
            cls.routes += 1
        return subprocess.run(argv, check=False, **kwargs)


def original(ledger, p):
    require(hashfile(ROOT.parent / "holdout.json") == HOLDOUT, "original report")
    before = json.loads((ROOT / "prepare.json").read_bytes())
    prior = act.validate_sheet(before, "prepare", ledger, p)
    act.verify_prior(ledger, p)
    failed = act.validate_sheet(
        json.loads((ROOT / "right.json").read_bytes()), "right", ledger, p
    )
    require(
        [k for k, v in failed.items() if v["right"].get("missing")] == [KEY]
        and "timed out after" in failed[KEY]["right"]["reason"],
        "unexpected recomputation",
    )
    receipt = json.loads((ROOT / "budget-blue-right.json").read_bytes())
    require(
        archives.check(receipt, "budget-blue-right")["files"][PREFIX + BLOB]
        == failed[KEY]["right"]["archive_sha256"],
        "lost failure",
    )
    return prior, before["tools"]


def verify(body, prior):
    act.recipe(body, *KEY, "right")
    row = act.original.report(body, *KEY, "right")
    require(
        {k: v for k, v in row.items() if k != "right"} == prior[KEY],
        "mapped data changed",
    )
    return row


def run():
    frame, ledger = control.verify()
    with act.linked("blue", frame, ledger) as p:
        p.flow.pdk(False)
        prior, versions = original(ledger, p)
        require(act.engine.versions() == versions, "different engine versions")
        issue.OUT.mkdir(exist_ok=False, parents=True)
        act.engine.prior = prior
        require(p.flow.subprocess is subprocess, "process binding")
        try:
            p.flow.subprocess = Process
            ok = act.engine.operate(KEY, "right")
        finally:
            p.flow.subprocess = subprocess
        result = verify((issue.OUT / BLOB).read_bytes(), prior)
        require(
            Process.routes == 1 and ok is (result["right"].get("missing") is not True),
            "status",
        )
        print("Second attempt", ok)
        (issue.OUT / "repeat.json").write_bytes(
            encoded(
                {
                    "evidence": "simulated_asic_layout",
                    "original": HOLDOUT,
                    "tools": versions,
                    "physical": False,
                    "approved": False,
                    "row": result,
                    "deadline_seconds": 2400,
                    "plan": hashfile(Path(__file__).with_name("repeat.md")),
                }
            )
        )


def read(raw=False, fetch=False, admit=False):
    doc, receipt = archives.read(
        STAGE, [BLOB, "repeat.json"], prefix=PREFIX, root=AUDIT
    )
    h = hashfile(AUDIT / (STAGE + ".json"))
    require(h == PIN or (PIN is None and admit and raw), "repeat receipt")
    require(
        set(receipt["manifest"]["files"]) == {PREFIX + BLOB, PREFIX + "repeat.json"},
        "unexpected files",
    )
    if raw or fetch:
        archives.raw(receipt, STAGE, fetch)
    frame, ledger = control.verify()
    with act.linked("blue", frame, ledger) as p:
        prior, versions = original(ledger, p)
        result = verify((AUDIT / BLOB).read_bytes(), prior)
        require(
            doc["repeat.json"]
            == {
                "evidence": "simulated_asic_layout",
                "original": HOLDOUT,
                "tools": versions,
                "physical": False,
                "approved": False,
                "row": result,
                "deadline_seconds": 2400,
                "plan": hashfile(Path(__file__).with_name("repeat.md")),
            },
            "different repeat",
        )
    print("REPEAT", h, "missing", result["right"].get("missing", False))
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ("run", "raw", "fetch", "admit"):
        cli.add_argument("--" + option, action="store_true")
    a = cli.parse_args()
    if a.run:
        run()
    else:
        read(a.raw or a.fetch, a.fetch, a.admit)
