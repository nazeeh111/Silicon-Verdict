"""Check the predicted paths directly from the column archives and group tree."""

import csv
import json
import zlib
from functools import lru_cache
from hashlib import sha256
from itertools import groupby
from pathlib import Path

from .. import lower, replay

HERE = Path(__file__).resolve().parent
SCHEDULE = "dea783abbd4718b50542f993e886a39fb46c065d14c085e03a3056d1ad38d589"
RAW = "106a3221f9169a4e763ac32bbf0353f5131218b2634489d1c590ad215b83a0d9"
need = lower.need


def rows():
    manifest = (HERE / "schedule.json").read_bytes()
    need(sha256(manifest).hexdigest() == SCHEDULE, "panel specification")
    source = (HERE / "expected.csv.z").read_bytes()
    dec = zlib.decompressobj()
    raw = dec.decompress(source, 1767170)
    need(
        dec.eof
        and not dec.unused_data
        and not dec.unconsumed_tail
        and sha256(raw).hexdigest() == RAW,
        "CSV",
    )
    return list(csv.DictReader(raw.decode("ascii").splitlines()))


def samples(mode):
    folder = lower.ROOT / "recordings" / mode
    record = json.loads((folder / "index.json").read_bytes())
    source = zlib.decompress((folder / "columns.bin.gz").read_bytes(), 31)
    cols = [source[j : j + 65536] for j in range(0, len(source), 65536)]
    # lower.columns separately verifies the two archive digests and label sequence.
    arithmetic = lower.columns(mode)
    for case, (a, b, *fields) in enumerate(record["rows"]):
        data = tuple(cols[i] for i in fields)
        need(data[:8] == arithmetic[case] and len(data) == 10, "case")
        if case != 42:
            yield case, a, b, data


def verify():
    oracle = replay.Reader()
    spare = lru_cache(maxsize=None)(oracle.spare)
    partition = lru_cache(maxsize=None)(oracle.branch)
    all_rows = rows()
    lines = iter(all_rows)
    run = 0
    counts = {}
    for mode, offset in (("four", 0), ("exchange4", 486)):
        for case, a, b, items in samples(mode):
            local = oracle.rows.index(items[:8], offset, 912 if offset else 486)
            for policy in ("joint", "healthy"):
                # Discover the path before using its length for the loss tests.
                def path(loss, policy=policy, local=local):
                    state = tuple(range(912))
                    history = []
                    while not replay.separated(state):
                        question = oracle.orders[policy][state]
                        blocks = partition(state, question)
                        history.append(question)
                        if len(history) == loss:
                            y = spare(state, tuple(history), blocks)
                            need(partition(state, y) == blocks, "changed decision")
                            history.append(y)
                        state = next(g for g in blocks if local in g)
                    need(len(history) == len(set(history)) <= 6, "bad length")
                    return history

                clean = path(0)
                for erased in range(len(clean) + 1):
                    run += 1
                    group = counts.setdefault(
                        f"{mode}.{case % 3}",
                        {
                            "paths": 0,
                            "erasures": 0,
                            "total": 0,
                            "healthy": 0,
                            "joint": 0,
                        },
                    )
                    group["paths"] += 1
                    group["erasures"] += int(erased > 0)
                    for j, x in enumerate(path(erased), 1):
                        pred = [
                            run,
                            mode,
                            case % 3,
                            policy,
                            case,
                            a,
                            b,
                            erased,
                            j,
                            x,
                            replay.word(items, x).hex(),
                        ]
                        need(
                            list(next(lines).values()) == list(map(str, pred)),
                            "predicted path or bytes",
                        )
                        group[policy] += 1
                        group["total"] += 1
    need(
        next(lines, None) is None and run == 10318 and len(all_rows) == 30168,
        "trial count",
    )
    need(
        counts == json.loads((HERE / "schedule.json").read_bytes())["panels"],
        "shard counts",
    )
    print(
        "Verified 10,318 predicted paths, 6,870 loss positions and all 301,680 projected bytes."
    )


def sequences(mode, part):
    need(mode in ("four", "exchange4") and type(part) is int and 0 <= part < 3, "part")
    selected = (r for r in rows() if r["image"] == mode and int(r["part"]) == part)
    return [
        (int(number), list(g))
        for number, g in groupby(selected, key=lambda r: r["path"])
    ]


if __name__ == "__main__":
    verify()
