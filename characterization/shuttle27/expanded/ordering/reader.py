"""Read the two experiments from the actual received commands and returned words."""

import argparse
import hashlib
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

if __package__:
    from . import minimum
else:
    import minimum

ROOT = Path(__file__).resolve().parent
INFO = {
    "panel": (
        (417, 481, 544, 608, 672, 736, 291, 355),
        minimum.ROLES,
        ("selected", "selected_swap"),
    ),
    "strips": (
        (289, 353),
        ("0123", "3210"),
        ("initial", "initial_swap", "selected", "selected_swap"),
    ),
}
PIN = "49c5bc0c5163736f2e5ea9d0a913019a93e02d0508d532926d35b96d1af7f0d4"
PROJECT = "a1e186d0d16697aedcfb29a443b9a70b7792688d699d2ff7a32ccc4e5ae0fa22"


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=1)
def program():
    blob = (ROOT / "selection.json").read_bytes()
    report = (ROOT / "transfer.json").read_bytes()
    minimum.need(sha(blob) == PIN and sha(report) == PROJECT, "changed predictions")
    choices = json.loads(blob)
    minimum.check(choices)
    return choices, json.loads(report)["studies"]


def payload(i):
    seed = hashlib.sha256(f"sv/27a/560/{i}".encode()).digest()
    if i % 2:
        prior = seed[4:8]
    else:
        mask = 0x7FFFFFFF if i % 8 == 2 else 0xFFFFFFFF
        prior = (int.from_bytes(seed[:4], "little") ^ mask).to_bytes(4, "little")
    # Frozen private data, independent of the new address.
    value = prior[(13 * i + 1) % 4] ^ (seed[8] or 1)
    ctrl = (
        (0, 1, 2, 4, 8, 15)[i // 8]
        | (((i + i // 4) % 4) << 4)
        | ((i % 4) // 2 << 6)
        | ((i % 2) << 7)
    )
    old = i // 4 % 2
    new = old if ctrl & 64 else old ^ 1
    return prior, value, seed[:4], seed[9], ctrl, old, new


def check_trial(order, trial, source, rx, state):
    n = len(order) * 4
    prior, value, a, token, mode, old, carry = payload(trial)
    tail = a + bytes(
        (164 + old * 2 + carry, mode, carry * 255, carry * 255, token, 0, 212)
    )
    minimum.need(
        state[-11:] == tail and not any(state[n:-11]), "controls or unused lanes"
    )
    q = bytearray(prior * (n // 4))
    q[rx] = value
    visible = set()
    for j, method in enumerate(order):
        word = state[4 * j : 4 * j + 4]
        enabled = mode & (1 << int(method))
        if enabled and mode & 128:
            minimum.need(word == bytes([carry * 255]) * 4, "bypass")
        else:
            delta = int.from_bytes(a, "little") + carry if enabled else 0
            before = (int.from_bytes(word, "little") - delta) % (1 << 32)
            minimum.need(
                before == int.from_bytes(q[4 * j : 4 * j + 4], "little"), "loaded word"
            )
            for k, p in enumerate(prior):
                if p != value:
                    visible.add((source, 4 * j + k))
    return visible


def inspect(study, data):
    choices, projections = program()
    positions, roles, labels = INFO[study]
    archives = {}
    entries = {}
    cursor = 0
    for label in labels:
        fault = label.endswith("_swap")
        order = choices["solution" if label.startswith("selected") else "initial"][
            "index"
        ]
        expected = projections[study]["passes"][label]
        pass_start = cursor
        misses = {}
        first = {}
        differences = Counter()
        for addr, lanes in zip(positions, roles, strict=True):
            if study == "panel" and fault and len(lanes) < 8:
                continue
            length = 2 * (max(16, 4 * len(lanes)) + 11)
            witnesses = set()
            if fault:
                first[str(addr)] = None
            for trial, index in enumerate(order):
                source = index % (4 * len(lanes))
                rx = {4: 10, 10: 4}.get(source, source) if fault else source
                minimum.need(
                    data[cursor : cursor + 4] == bytes((rx + 128, 208, 209, 212)),
                    "receiver or guard",
                )
                cursor += 4
                bytes_read = data[cursor : cursor + length]
                cursor += length
                half = bytes_read[: length // 2]
                minimum.need(
                    len(bytes_read) == length and half == bytes_read[length // 2 :],
                    "unstable scan",
                )
                witnesses.update(check_trial(lanes, trial, source, rx, half))
                key = label.split("_")[0], addr, trial
                if fault:
                    for j, (a, b) in enumerate(
                        zip(archives[key], bytes_read, strict=True)
                    ):
                        if a != b:
                            if first[str(addr)] is None:
                                first[str(addr)] = [trial, j, a, b]
                            differences[str(addr)] += 1
                else:
                    archives[key] = bytes_read
            if not fault:
                misses[str(addr)] = (4 * len(lanes)) ** 2 - len(witnesses)
        fields = (
            {"first_errors": first, "changed_bytes": dict(differences)}
            if fault
            else {"missed": misses}
        )
        minimum.need(
            {
                **fields,
                "bytes": cursor - pass_start,
                "sha256": sha(data[pass_start:cursor]),
            }
            == expected,
            "disagrees with forecast " + label,
        )
        entries[label] = fields
    minimum.need(
        cursor == len(data) and sha(data) == projections[study]["response"],
        "unexpected length or data",
    )
    return entries


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("paths", type=Path, nargs="*")
    opt = cli.parse_args()
    for folder in opt.paths or [
        ROOT / "records" / k for k in ("ideal", "cells", "routed")
    ]:
        for case in INFO:
            print(
                folder.name,
                case,
                inspect(case, (folder / case / "captures.bin").read_bytes()),
            )
    print("Simulated pin replay. HOLD")
