"""Census of three-input, two-output functions modulo the registered symmetries."""

import hashlib
from functools import lru_cache
from itertools import combinations, permutations, product
from pathlib import Path

from ..program import canonical, need, sha

HERE = Path(__file__).parent.resolve()
PLAN = HERE / "plan.md"
PIN = "5a953ceb9cfc77258b371428470ad825f7a01b2fa85b35a69f4666f9e90e0b5e"
FRAME = HERE / "instances.json"
AXES = (0xAA, 0xCC, 0xF0)


def norm(x):
    return min(x, x ^ 255)


def ordered(a, b):
    return tuple(sorted((norm(a), norm(b))))


def support(value):
    return sum(
        1 << i
        for i in range(3)
        if any((value >> r ^ value >> (r ^ (1 << i))) & 1 for r in range(8))
    )


def swap(order, mask):
    return tuple(
        sum(((r >> j) & 1) << i for i, j in enumerate(order)) ^ mask for r in range(8)
    )


def permute(x, rows):
    return sum(((x >> j) & 1) << i for i, j in enumerate(rows))


@lru_cache(None)
def group():
    return tuple(
        tuple(permute(value, swap(order, mask)) for value in range(256))
        for order, mask in product(permutations(range(3)), range(8))
    )


def orbit(a, b):
    return sorted({ordered(g[a], g[b]) for g in group()})


def present(key, values):
    body = f"sv-orbits-v1|{key[0]}|{key[1]}".encode("ascii")
    seed = hashlib.sha256(body).digest()
    j = int.from_bytes(seed[:16], "big") % len(values)
    outputs = [v ^ (255 if seed[16] & (1 << i) else 0) for i, v in enumerate(values[j])]
    return outputs[::-1] if seed[16] & 4 else outputs


@lru_cache(None)
def census():
    need(sha(PLAN) == PIN, "unregistered operation")
    columns = sorted(set(range(1, 128)) - set(map(norm, AXES)))
    bits = {i: support(i) for i in columns}
    population = {(a, b) for a, b in combinations(columns, 2) if bits[a] | bits[b] == 7}
    remaining = set(population)
    holdout = orbit(0x96, 0xE8)
    cases = []
    for a, b in sorted(population):
        if (a, b) not in remaining:
            continue
        values = orbit(a, b)
        need(
            values[0] == (a, b) and set(values) <= remaining and 48 % len(values) == 0,
            "overlapping classes",
        )
        remaining.difference_update(values)
        if values != holdout:
            cases.append(
                {
                    "class": [a, b],
                    "members": len(values),
                    "outputs": present((a, b), values),
                }
            )
    need(
        not remaining
        and len(holdout) + sum(r["members"] for r in cases) == len(population),
        "missing rows",
    )
    return {
        "plan": PIN,
        "classes": len(cases),
        "population": len(population),
        "excluded": holdout,
        "cases": cases,
    }


@lru_cache(None)
def checked():
    book = census()
    need(FRAME.read_bytes() == canonical(book), "different test instances")
    return book


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--lock"]:
        with FRAME.open("xb") as stream:
            stream.write(canonical(census()))
    book = checked()
    print(
        "normalized pairs",
        book["population"],
        "excluded",
        len(book["excluded"]),
        "classes tested",
        book["classes"],
        "instances",
        sha(FRAME),
    )
