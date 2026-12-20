"""Commit signed endpoint schedules before evaluating their internal pin coverage."""

import argparse
import json

from asic.carryline import repaired
from asic.carryline import timing as sta
from asic.recurrence import archives
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import assay, cover, delivery, holdout, masking, sidecheck

ROOT = delivery.RECORDS / "coverage"
LOCK = ROOT / "trials.json"
JOB = "feedback-carry-seven"
RUN = "50602732126"
ARCHIVE = "8bf683fd9f97ecf0d761ef71a718a82da05ca268"
SOURCE = "7f634a1dee9786dce9624b9c426136cc1eb42aa5"
PREFIX = assay.PREFIX
GROUPS = {**masking.GROUPS, "seven": tuple(holdout.TARGETS)}


def holdout_paths(record=False, raw=False, fetch=False):
    names = [m + "-" + c + ".rpt" for m in GROUPS["seven"] for c in CORNERS]
    if record:
        receipt, files = archives.seal(RUN, ARCHIVE, JOB)
        require(receipt["manifest"]["head_sha"] == SOURCE, "source mismatch")
        archives.retain(receipt, JOB, files, names, prefix=PREFIX, root=ROOT)
    summaries, receipt = archives.read(JOB, names, prefix=PREFIX, root=ROOT)
    index = receipt["manifest"]
    require(
        receipt["pin"]["commit"] == ARCHIVE
        and receipt["pin"]["run"] == RUN
        and index["head_sha"] == SOURCE
        and set(index["files"])
        == {
            PREFIX + k.removesuffix(".rpt") + e
            for k in names
            for e in (".json", ".rpt")
        },
        "different holdout",
    )
    if raw or fetch:
        verify(fetch)
        source = archives.raw(receipt, JOB, fetch)
    output = {}
    for mode in GROUPS["seven"]:
        doc = json.loads((repaired.RECORDS / (mode + ".json")).read_bytes())
        holdout.bind(mode, doc)
        output[mode] = {}
        for c in CORNERS:
            key = mode + "-" + c
            result = summaries[key + ".rpt"]
            base = result["unrestricted"]
            expect = mode == "carryflipseven"
            faults = base["fanout_violations"]
            require(
                len(faults) == int(expect)
                and all(sta.fanout_row(line, True) for line in faults)
                and base["setup_slack_fs"] > 0
                and base["hold_slack_fs"] > 0,
                "electrical record",
            )
            if raw or fetch:
                full = json.loads(source[PREFIX + key + ".json"])
                require(
                    sta.decode(full, mode, c, doc) == result,
                    "different timing interpretation",
                )
            output[mode][c] = result
    return output, receipt


def command_rows(q, initial, setting, token, broadcast):
    """Commands on the ASIC pins. Reinitialize every Q before each view."""
    width = len(q)
    require(width in (4, 8) and initial in (0, 1) and setting in (15, 143), "control")
    if broadcast:
        require(len(set(q)) == 1, "not one broadcast word")
    base = 0x80 + width * 4
    writes = []
    for j, w in enumerate(q[:1] if broadcast else q):
        value = w.to_bytes(4, "little")
        first = base if broadcast else 0x80 + j * 4
        writes.extend((first + i, x) for i, x in enumerate(value))
    writes.extend((base + 4 + i, 0) for i in range(4))
    writes.extend([(base + 8, initial), (0xC0, setting)])
    writes.extend([(0xC1, token)] * 4)
    return bytes(x for row in writes for x in row).hex()


def commands(table):
    rows = []
    for sign, plan in table.items():
        for policy in ("broadcast", "private"):
            for index, q in enumerate(plan[policy]["q"]):
                for setting in plan["settings"]:
                    number = len(rows)
                    token = (number & 255) ^ 0xC1
                    rows.append(
                        {
                            "index": number,
                            "token": token,
                            "launch": sign,
                            "trial": index,
                            "policy": policy,
                            "setting": setting,
                            "command_data": command_rows(
                                q,
                                plan["initial_carry"],
                                setting,
                                token,
                                policy == "broadcast",
                            ),
                        }
                    )
    return rows


def derive(holdouts):
    output = {}
    for group, modes in GROUPS.items():
        for mode in modes:
            data = (
                holdouts[mode]
                if group == "seven"
                else {c: sidecheck.frame(group, mode, c)[2] for c in CORNERS}
            )
            signs = {
                s: cover.plan(data, 4 if group == "span" else 8, s) for s in cover.SIGNS
            }
            counts = {s: cover.describe(mode, s, trial) for s, trial in signs.items()}
            output[mode] = {
                "group": group,
                "electrical_exclusion": any(
                    d["unrestricted"]["fanout_violations"] for d in data.values()
                ),
                "timing": {k: digest(formatted(v)) for k, v in data.items()},
                "signs": signs,
                "counts": counts,
                "transactions": commands(signs),
            }
    return {
        "schema": "sv-carry-stimuli-1",
        "plan": holdout.PLAN,
        "holdout_timing": ARCHIVE,
        "physical": False,
        "approved": False,
        "qualified": False,
        "layouts": output,
    }


def read(record=False, raw=False, fetch=False):
    paths, _ = holdout_paths(record, raw, fetch)
    trial = derive(paths)
    if record:
        with LOCK.open("xb") as out:
            out.write(formatted(trial))
    data = LOCK.read_bytes()
    require(data == formatted(trial), "changed operand schedule")
    print("Schedules", digest(data), flush=True)
    return json.loads(data)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    read(**vars(cli.parse_args()))
