"""Recover the wide and short-spacing controls including complete arithmetic bytes."""

import json
from pathlib import Path

from characterization.carrier import matrix_audit as audit
from characterization.carrier import replay
from manufacturing.records import digest, formatted, require

PIN = "a5f407f2d2a6ab7128ef2d0e6d0f9016e6a8473b54404d47a2190356e24f2fb4"
HERE = Path(__file__).resolve().parent
CONTROL = HERE / "prior.json"
LANES = (10, 11, 12, 13)
BYTES = range(80, 112)


def words(states):
    """Decode the last two stopped values independently. An unresolved bit vetoes a byte."""
    values = {}
    for lane in LANES:
        row = []
        for i in (2, 3):
            parts = [states[str(8 * lane + b)][i] for b in range(8)]
            row.append(
                None if None in parts else sum(x << j for j, x in enumerate(parts))
            )
        values[str(lane)] = row
    return values


def summarize(records, one, get_states):
    require(
        not records["missing"]
        and len(records["records"]) == 18
        and len(records["paired_controls"]) == 9
        and records["approved"] is records["physical"] is False,
        "solver contrast incomplete",
    )
    controls = list(records["paired_controls"].values())
    require(
        all(not x["flags"] and not x["changes"] for x in controls), "paired controls"
    )
    results = {}
    for c in ("tt", "ff", "ss"):
        got = records["results"][c]
        require(
            got["load_contrast"] == "same"
            and not got["solver_controls_withheld"]
            and all(
                v["decision"] == "skew" and not v["flags"] and not v["changed_bits"]
                for v in got["within_klu"].values()
            ),
            "unresolved two-bit control",
        )
        cascade = one[c]["supported"]
        short = {}
        for k in ("guard", "probe", "refined"):
            key = c + "-bank-" + k
            small = records["records"][c + "-slice-" + k]
            big = records["records"][key]
            s = get_states(key)
            d = big["decision"]
            expected = "both" if k == "guard" else "skew"
            require(
                d["qualified"]
                and d["classification"]
                == small["decision"]["classification"]
                == expected
                and not d["ambiguous"]
                and big["grid"]
                and small["grid"]
                and big["checked_states"] == 496
                and small["checked_states"] == 144
                and not (big["timing"] or small["timing"]),
                "invalid guard or probe",
            )
            values = words(s)
            for lane in LANES:
                errors = [i % 8 for i in d["wrong"] if i // 8 == lane]
                want = 28 ^ sum(1 << i for i in errors)
                require(
                    values[str(lane)] == [want, want]
                    and d["observed"][str(lane)]["both"] == ((want & 3) == 0),
                    "word or paired read mismatch",
                )
            short[k] = {
                "values": values,
                "excess_bits": len([i for i in d["wrong"] if i not in BYTES]),
                "errors": d["wrong"],
                "run": big["run"],
                "pin_period_fs": big["terminal"]["period_fs"],
                "slice_period_fs": small["terminal"]["period_fs"],
                "low_two_choice": expected,
            }
        require(
            all(v == [28, 28] for v in short["guard"]["values"].values())
            and short["probe"]["values"] == short["refined"]["values"]
            and all(v[0] != 28 for v in short["probe"]["values"].values()),
            "changed reference point",
        )
        results[c] = {
            "old_short_ps": got["nominal_ps"],
            "direct": cascade["direct-" + c],
            "one_way": cascade["high-current-" + c],
            "one_way_run": one[c]["run"]["run"],
            "closure": got["load_contrast"],
            "coupled": short,
            "max_refinement_fs": {
                k: v["max_change_fs"] for k, v in got["within_klu"].items()
            },
        }
    return {
        "evidence": "circuit_simulation",
        "physical": False,
        "approved": False,
        "prior_controls": PIN,
        "comparisons": results,
        "rows": sum(x["rows"] for x in records["records"].values()),
        "sampled_states": sum(x["checked_states"] for x in records["records"].values()),
        "matched_states": sum(x["samples"] for x in controls),
        "matched_clock_edges": sum(x["local_edges"] for x in controls),
        "max_local_change_fs": max(x["max_local_delta_fs"] for x in controls),
        "max_terminal_change_fs": max(
            abs(v) for x in controls for v in x["signed_terminal_delta_fs"].values()
        ),
    }


def verify():
    records = audit.verify()
    require(
        formatted(records) == audit.OUT.read_bytes()
        and digest(audit.OUT.read_bytes()) == PIN,
        "control record",
    )
    one = replay.inspect()
    return summarize(records, one, lambda key: audit.read(key)["states"])


def locked():
    raw = CONTROL.read_bytes()
    result = json.loads(raw)
    require(
        result["prior_controls"] == PIN
        and result["approved"] is result["physical"] is False,
        "prior identity",
    )
    return result


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    data = verify()
    if a.record:
        with CONTROL.open("xb") as handle:
            handle.write(formatted(data))
    require(
        data == locked() and CONTROL.read_bytes() == formatted(data),
        "prior audit changed",
    )
    print(
        digest(CONTROL.read_bytes()),
        "controls",
        data["matched_states"],
        data["sampled_states"],
    )
    for view, v in data["comparisons"].items():
        print(view, v["coupled"]["probe"]["values"], v["one_way"], v["direct"])
