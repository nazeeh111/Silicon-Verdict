"""Recount every published shared-error inequality using only packed integers."""

import gzip
import hashlib
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = "486944dc8ee63b3a8fe923842bfe0c138cdb0f3d2e7544572ad0fe5424f3a1f2"
EXPECTED = {
    "mixed": "dcd70d71fc7dcf5d6bbd8db55131f596c24109939a0a54b0b29a894c8ef9d45c",
    "swapped": "e173c26546b1cd02e06f86c50832bf21ae725d7794a721d03b873b024124890f",
}
PINS = {
    "mixed": [
        "3068daf84ca083e8ea13c582e049442c78134b9e7ec44426894b7ed92ea14b1e",
        "a61f842874de5ebe6baa7c095759b5f292ad9110696a994ac83806a51b23fee6",
        "312cd8e81d9ab781c840234edb67804ba25c9407532f7d47b1ccdf50afe46b5e",
        "60f3898ae1e1862bbc6013afa135c447fcd9736f2619a71e877908d384651dae",
    ],
    "swapped": [
        "81516a1bdc9fd1ef894cf69afb2f03d1cb7ce9cdbe80f8f914fb497b73803c50",
        "d94940f9bf03ca5f20a2c0fc277b6a0afcd21f2ff4fb34dba1b79053576ccaf0",
        "a939a5c40596f3f8eb355c19e5ea0800cbb69e82e9c5646408e8860ca5b2279f",
        "4707f0de29eac46897cb852aaafce9ac1dbf069466b13d0df556db7848d9663f",
    ],
}
N = 65536
TAG = ("open", "stable", "reversible")
DEN = 10**9


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(mode):
    require(sha((HERE / "plan.md").read_bytes()) == PLAN, "new proposal")

    def read(name):
        return (HERE / (mode + "-" + name)).read_bytes()

    parent = HERE.parent / "shift" / mode / "result.json"
    require(
        [sha(read(k + ".json")) for k in ("response", "report", "direct")]
        + [sha(parent.read_bytes())]
        == PINS[mode],
        "changed study record",
    )
    report = json.loads(read("report.json"))
    direct = json.loads(read("direct.json"))
    receipt = json.loads(read("response.json"))
    raw = gzip.decompress(read("bounds.bin.gz"))
    marks = gzip.decompress(read("status.bin.gz"))
    count = receipt["inputs"]["keys"]
    grids = [10**k for k in range(8)]
    require(
        report["plan"] == receipt["plan"] == direct["plan"] == PLAN
        and report["assignment"] == mode == receipt["mode"] == direct["assignment"]
        and report["n"] == N
        and report["ppb_grid"] == grids
        and report["physical"] is receipt["physical"] is False
        and report["approval"] is receipt["approved"] is direct["approved"] is False
        and direct["measurements"] == 0
        and report["decision"] == direct["decision"] == receipt["decision"] == "HOLD",
        "evidence status",
    )
    require(
        sha(raw)
        == report["source"]
        == receipt["digest"]
        == direct["record"]
        == EXPECTED[mode]
        and len(raw) == N * 64 + count * 32
        and sha(marks) == report["status_sha256"]
        and len(marks) == N * 8,
        "changed response bytes",
    )
    earlier = HERE.parent / "shift" / mode
    words = gzip.decompress((earlier / "words.csv.gz").read_bytes())
    census = json.loads((earlier / "result.json").read_bytes())
    require(
        sha(words) == census["word_records_sha256"]
        and census["score_unit_per_fF"] == 5 * receipt["inputs"]["units_per_fF"],
        "parent",
    )
    rows = words.splitlines()
    require(
        len(rows) == N + 1
        and rows[0].split(b",")[30:32] == [b"west_full_lo", b"west_full_hi"],
        "column identity",
    )
    grouped = [0] * 8
    born = {}
    considered = []
    for w in range(N):
        bits = rows[w + 1].split(b",")
        require(int(bits[0]) == w, "corrupt ordering")
        west = tuple(map(int, bits[30:32]))
        east = tuple(map(int, bits[42:44]))
        values = struct.unpack_from("<8q", raw, w * 64)
        for k, v in enumerate(values):
            grouped[k] += v
        require(
            5 * values[0] <= west[1] - east[0] and west[0] - east[1] <= 5 * values[1],
            "margin interval",
        )
        considered.append((values, west, east))
    joint = [0, 0, 0, 0]
    for k in range(count):
        start = 64 * N + 32 * k
        left = int.from_bytes(raw[start : start + 16], "little", signed=True)
        right = int.from_bytes(raw[start + 16 : start + 32], "little", signed=True)
        require(left <= right, "sum range")
        joint[0] += left
        joint[1] += right
        joint[2] += min(abs(left), abs(right)) if left * right > 0 else 0
        joint[3] += max(abs(left), abs(right))
    require(
        grouped[:2] == joint[:2]
        and grouped[3] == report["uniform"]["summed_word_support_hi"]
        and joint[3] <= grouped[3],
        "sum before absolute value",
    )
    grouped[2:4] = joint[2:4]
    require(
        grouped == report["uniform"]["row"]
        and grouped[1] < 0
        and report["uniform"]["winner"] == "west",
        "one fixed layout",
    )
    snap = [0] * (N + 1)
    considered.append((grouped, *census["sums"]))
    for col, p in enumerate(grids):
        records = [0, 0, 0]
        old = [0, 0, 0]
        # All listed ppb divide one billion. Each radius is the
        # unit fraction r=1/h. Multiply bounds through by h(h-1).
        h = DEN // p
        for w, (row, west, east) in enumerate(considered):
            ml, mh, sl, sh, _, tw, _, te = row
            require(
                ml <= mh and ml * mh > 0 and 0 <= sl <= sh, "unsupported comparison"
            )
            if ml > 0:
                winner, loser, best, bad = te, tw, east, west
            else:
                ml, mh = -mh, -ml
                winner, loser, best, bad = tw, te, west, east
            guaranteed = (h - 1) * bad[0] > (h + 1) * best[1]
            possible = (h - 1) * bad[1] < (h + 1) * best[0]
            prev = 1 if guaranteed else 2 if possible else 0
            forced = (h * ml - sh) * (h - 1) > loser
            can_flip = (sl - h * mh) * (h - 1) > winner
            if can_flip and not snap[w]:
                snap[w] = p
            require(not (snap[w] and (forced or guaranteed)), "inconsistent box")
            label = 1 if forced or guaranteed else 2 if snap[w] else 0
            if w == N:
                expected = report["uniform"]["outcomes"][str(p)]
                require(
                    TAG[label] == expected["shared"]
                    and TAG[prev] == expected["independent"]
                    and expected["adversarial_ppb"] == (snap[w] or None),
                    "fixed workload sign",
                )
                continue
            require(
                marks[8 * w + col] == label and (not guaranteed or label == 1),
                "decision status",
            )
            records[label] += 1
            old[prev] += 1
            if label == 2:
                born.setdefault(p, w)
        item = report["counts"][str(p)]
        require(
            records == [item[k] for k in TAG]
            and old == [item["independent_" + k] for k in TAG]
            and item["rescued"] == records[1] - old[1]
            and item["inherited"] == 0,
            "stress count",
        )
    require(
        born[10**7] == direct["controls"]["reversible"]["word"]
        and report["forecasts"]
        == {
            "some_reversal_at_percent": records[2] > 0,
            "strict_over_90_at_thousand": 10 * report["counts"]["1000000"]["stable"]
            > 9 * N,
        },
        "forecast or case selection",
    )
    for key, b in direct["controls"].items():
        require(
            [b["word"], b["radius_ppb"]] == report["examples"][key],
            "witness definitions",
        )
        if key == "reversible":
            require(float(b["signed_margin"]["fF"]) < 0, "no direct reversal")
    print(
        mode,
        N * 8,
        "decisions checked at eight radii",
        records,
        "open, stable, reversible at 1%",
        "HOLD",
        flush=True,
    )


if __name__ == "__main__":
    for case in EXPECTED:
        verify(case)
