"""Reconstruct the private-write bound and decode the pin bytes with stdlib only."""

import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

BASE = Path(__file__).resolve().parent
ORDER = {
    417: "01",
    481: "10",
    544: "12",
    608: "21",
    672: "02",
    736: "20",
    291: "01102332",
    355: "10013223",
}
PASSES = ("alias_final", "complete", "minimum", "alias_complete", "alias_minimum")
MASKS = [0, 1, 2, 4, 8, 15]
PRIOR = "a45d5685197a9920da2a9f0941c9252393428910feeacf1676a4eb93723b5997"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def inputs(i, size):
    seed = hashlib.sha256(b"sv/27a/560/" + str(i).encode()).digest()
    q = seed[4:8]
    if not i & 1:
        q = bytes(
            x ^ y
            for x, y in zip(
                seed[:4],
                bytes([255, 255, 255, 127 if i % 8 == 2 else 255]),
                strict=True,
            )
        )
    src = (13 * i + 1) % size
    return q * (size // 4), src, q[src % 4] ^ (seed[8] or 1), seed[:4], seed[9]


def bypass(i, role):
    return i % 2 == 1 and MASKS[i // 8] & (1 << int(role)) != 0


def offsets():
    rows = {}
    for addr, order in ORDER.items():
        for i in range(48):
            rows[addr, i] = 54 if len(order) == 2 else 86
    return rows


@lru_cache(maxsize=1)
def original():
    data = (BASE.parent / "evidence/routed/observed.bin").read_bytes()
    require(sha(data) == PRIOR, "wrong comparison data")
    at = 0
    parts = {}
    for key, n in offsets().items():
        b = data[at : at + n]
        at += n
        require(len(b) == n and b[: n // 2] == b[n // 2 :], "duplicate scan differs")
        parts[key] = b[: n // 2]
    require(at == len(data), "length")
    return parts


@lru_cache(maxsize=1)
def support():
    """Using the original observations, identify every bit of a destination set
    determined by a stopped output word. An unmasked word is a translation
    modulo 2**32, so subtracting the translation recovers all four input bytes.
    """
    first_pre = {}
    first_post = {}
    changes = defaultdict(int)
    for (addr, i), post in original().items():
        roles = ORDER[addr]
        q, src, value, _, _ = inputs(i, len(roles) * 4)
        for dst, old in enumerate(q):
            if value == old:
                continue
            pair = (addr, src, dst)
            first_pre.setdefault(pair, i)
            lane, k = divmod(dst, 4)
            if bypass(i, roles[lane]):
                continue
            first_post.setdefault(pair, i)
            # Translate the observed final word by the signed byte change.
            # Include secondary carry effects within the word and both scans.
            diff = (old - value if src == dst else value - old) << (8 * k)
            known = post[4 * lane : 4 * lane + 4]
            other = ((int.from_bytes(known, "little") + diff) % 4294967296).to_bytes(
                4, "little"
            )
            mismatch = sum(a != b for a, b in zip(known, other, strict=True))
            require(mismatch > 0, "translation failed")
            changes[pair] += 2 * mismatch
    universe = {
        (addr, src, dst)
        for addr, roles in ORDER.items()
        for src in range(4 * len(roles))
        for dst in range(4 * len(roles))
    }
    require(
        len(universe) == 2432 and set(first_pre) == universe,
        "a supplemental load is necessary",
    )
    hidden = universe - set(first_post)
    return first_pre, first_post, changes, frozenset(hidden)


def verify_matrix(payload=None):
    if payload is None:
        payload = (BASE / "membership.csv").read_bytes()
    first, late, deltas, hidden = support()
    witness = defaultdict(list)
    table = list(csv.reader(io.StringIO(payload.decode("ascii"))))
    require(
        table[0]
        == [
            "selector",
            "command_hex",
            "destination",
            "first_final_trial",
            "extra_read_trial",
            "changed_final_bytes",
        ],
        "schema",
    )
    for pair, row in zip(sorted(first), table[1:], strict=True):
        addr, src, dst = pair
        visible = str(late[pair]) if pair in late else ""
        pre = str(first[pair]) if pair in hidden else ""
        require(
            row
            == [
                str(addr),
                f"{128 + src:02X}",
                str(dst),
                visible,
                pre,
                str(deltas[pair]),
            ],
            "different membership " + str(pair),
        )
        if pre:
            witness[addr, int(pre)].append(dst)
    # Every such query is the only one on this list capable of observing
    # its single changed membership. Remove it and that map passes.
    labels = [
        (addr, inputs(i, len(ORDER[addr]) * 4)[1], dst)
        for (addr, i), dests in witness.items()
        for dst in dests
    ]
    require(set(labels) == hidden and len(labels) == len(hidden), "witnesses")
    require(
        sum(src == dst for _, src, dst in hidden) == 5 and len(hidden) == 192,
        "fault count",
    )
    return {k: tuple(sorted(v)) for k, v in witness.items()}


def decode(post, addr, trial, loaded, a, token):
    carry, low = divmod(trial % 8, 4)
    suppressed, copy = divmod(low, 2)
    next_bit = carry if suppressed else 1 - carry
    mask = MASKS[trial // 8]
    tag = (trial + trial // 4) & 3
    mode = mask + 16 * tag + 64 * suppressed + 128 * copy
    trailer = a + bytes(
        [
            0xA4 + 2 * carry + next_bit,
            mode,
            255 * next_bit,
            255 * next_bit,
            token,
            0,
            0xD4,
        ]
    )
    require(post[-11:] == trailer, "wrong controls")
    require(not any(post[len(loaded) : -11]), "absent lane")
    for j, c in enumerate(ORDER[addr]):
        actual = post[4 * j : 4 * j + 4]
        if copy and mask & 1 << int(c):
            require(actual == bytes([next_bit * 255]) * 4, "bad bypass")
        else:
            final = int.from_bytes(actual, "little")
            delta = int.from_bytes(a, "little") + next_bit if mask & 1 << int(c) else 0
            require(
                (final - delta) % 2**32
                == int.from_bytes(loaded[4 * j : 4 * j + 4], "little"),
                "wrong loaded word",
            )


def inspect(data):
    """Test the recorded data against the inversion, without the stimulus generator."""
    queries = verify_matrix()
    evidence = json.loads((BASE / "predictions.json").read_bytes())["passes"]
    at = 0
    decoded = {}
    totals = []
    for name in PASSES:
        full = name.endswith("complete")
        alias = name.startswith("alias_")
        errors = {}
        stats = {}
        start = at
        for (addr, i), normal in original().items():
            width = len(ORDER[addr]) * 4
            if alias and width == 8:
                continue
            q, src, value, a, token = inputs(i, width)
            target = {4: 10, 10: 4}.get(src, src) if alias else src
            expected = bytearray(q)
            expected[src] = value
            load = bytearray(q)
            load[target] = value
            jobs = queries.get((addr, i), ()) if name.endswith("minimum") else ()
            read = tuple(range(width)) if full else jobs
            n = len(read)
            length = 2 * len(normal)
            cnt = stats.setdefault(
                str(addr),
                dict.fromkeys(
                    (
                        "private_writes",
                        "pulses",
                        "guards",
                        "pre_bytes",
                        "post_bytes",
                        "swapped",
                        "pre_errors",
                        "post_errors",
                    ),
                    0,
                ),
            )
            require(
                data[at : at + 2] == bytes([128 + target, 208]),
                "receiver or idle state",
            )
            at += 2
            raw = data[at : at + n]
            require(raw == bytes(load[j] for j in read), "pre-capture mismatch")
            for k, j in enumerate(read):
                if full:
                    decoded[alias, addr, i, j] = raw[k]
                else:
                    require(
                        raw[k] == decoded[alias, addr, i, j], "inconsistent projection"
                    )
            require(
                data[at + n : at + n + 2] == bytes([209, 212]), "capture not complete"
            )
            post = data[at + n + 2 : at + n + 2 + length]
            require(
                len(post) == length and post[: length // 2] == post[length // 2 :],
                "unstable or missing",
            )
            decode(post[: length // 2], addr, i, load, a, token)
            if not alias:
                require(post == normal * 2, "new reads changed the original result")
            for lab, indices, sample, reference, position in (
                ("pre", read, raw, bytes(expected[j] for j in read), at),
                ("post", list(range(len(normal))) * 2, post, normal * 2, at + n + 2),
            ):
                for k, (x, y) in enumerate(zip(sample, reference, strict=True)):
                    if x != y:
                        errors.setdefault(
                            str(addr),
                            {
                                "phase": lab,
                                "trial": i,
                                "read": indices[k],
                                "pass_byte_offset": position + k - start,
                                "expected": y,
                                "observed": x,
                            },
                        )
                        cnt[lab + "_errors"] += 1
            cnt["private_writes"] += 1
            cnt["pulses"] += 14
            cnt["guards"] += 3
            cnt["pre_bytes"] += n
            cnt["post_bytes"] += length
            cnt["swapped"] += int(target != src)
            at += n + 2 + length
        require(
            evidence[name]
            == {
                "first_error": errors,
                "counts": stats,
                "bytes": at - start,
                "sha256": sha(data[start:at]),
            },
            "wrong pass prediction " + name,
        )
        totals.append(
            (
                name,
                at - start,
                {
                    addr: (z["pre_errors"], z["post_errors"])
                    for addr, z in stats.items()
                    if addr in ("291", "355")
                },
            )
        )
    require(at == len(data) == 85440, "trailing or incomplete data")
    return totals


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("capture", type=Path, nargs="*")
    opt = cli.parse_args()
    print(
        "Required and sufficient stopped byte queries",
        sum(map(len, verify_matrix().values())),
    )
    for file in opt.capture:
        print(file)
        for result in inspect(file.read_bytes()):
            print(*result)
    print("Conditional on the private destination-set model. HOLD")
