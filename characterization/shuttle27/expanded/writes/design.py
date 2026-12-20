"""Classify private byte destinations that the original capture could hide."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import challenge as c
from .. import simulation as sim

ROOT = Path(__file__).resolve().parent
PLAN = "a33e51214d883d38aef44db7abf40a049617e1c486f38ade4f5bff5ee791e198"
ORIGINAL = "8226f6845bad315a72bd1f367c1d5ddf3fe23e954ea8bf3dbfff5eb582ea7a36"
REGISTERED = "88f669b65bedaf2477053e16e13ec99d2d3a5e44"
HEAD = "selector,command_hex,destination,first_final_trial,extra_read_trial,changed_final_bytes\n"


@dataclass(frozen=True)
class Setting:
    index: int
    address: int
    trial: int
    roles: tuple
    prior: bytes
    src: int
    value: int
    operand: int
    active: int
    carry: int
    truth: bytes
    actions: tuple

    def before(self, destinations):
        data = bytearray(self.prior)
        for j in destinations:
            data[j] = self.value
        return bytes(data)

    def final(self, destinations):
        data = bytearray(self.before(destinations))
        for j, role in enumerate(self.roles):
            if self.active & 1 << role:
                p = 4 * j
                q = int.from_bytes(data[p : p + 4], "little")
                if self.active >= 128:
                    next_word = 0xFFFFFFFF * self.carry
                else:
                    next_word = (q + self.operand + self.carry) % 2**32
                data[p : p + 4] = next_word.to_bytes(4, "little")
        half = len(self.truth) // 2
        return (bytes(data) + self.truth[len(data) : half]) * 2

    @property
    def swapped(self):
        return {4: 10, 10: 4}.get(self.src, self.src)


def make(i, idx):
    roles = c.LANES[i]
    actions, truth = c.trial(idx, roles)
    _, _, cmd, value, _ = actions[6]
    q = bytes(row[3] for row in actions[2:6]) * len(roles)
    a = int.from_bytes(bytes(row[3] for row in actions[7:11]), "little")
    active = actions[13][3]
    carry = actions[11][3] ^ int(not (active & 64))
    s = Setting(
        i,
        sim.panel.ADDRESSES[i],
        idx,
        roles,
        q,
        cmd - 128,
        value,
        a,
        active,
        carry,
        truth,
        tuple(actions),
    )
    require(
        s.prior[s.src] != value and s.final({s.src}) == truth, "load interpretation"
    )
    return s


@lru_cache(maxsize=1)
def cases():
    require(
        digest((ROOT / "plan.md").read_bytes()) == PLAN
        and digest((ROOT.parent / "evidence/index.json").read_bytes()) == ORIGINAL,
        "changed specification or original evidence",
    )
    rows = tuple(make(i, j) for i in range(8) for j in range(48))
    source, expected = c.generate()
    require(
        digest(source) == sim.PROGRAM
        and digest(expected) == sim.READS
        and b"".join(q.truth for q in rows)
        == expected
        == (ROOT.parent / "evidence/routed/observed.bin").read_bytes(),
        "not original observations",
    )
    return rows


def changed(a, b):
    return sum(x != y for x, y in zip(a, b, strict=True))


def classify(series, dst):
    """Flip exactly one membership and re-run the affected captures."""
    changed_bytes = 0
    first = None
    pre = None
    for x in series:
        observed = x.final({x.src} ^ {dst})
        delta = changed(observed, x.truth)
        changed_bytes += delta
        if delta and first is None:
            first = x.trial
        if x.prior[dst] != x.value and pre is None:
            pre = x.trial
    return first, pre, changed_bytes


def derive():
    groups = defaultdict(list)
    for x in cases():
        groups[x.address, x.src].append(x)
    require(len(groups) == 112, "incomplete command coverage")
    totals = defaultdict(Counter)
    matrix = [HEAD]
    schedule = defaultdict(list)
    for (addr, src), batch in sorted(groups.items()):
        for dest in range(len(batch[0].prior)):
            first, pre, delta = classify(batch, dest)
            extra = None
            if first is None:
                extra = pre if pre is not None else 48 + src
                schedule[addr, extra].append(dest)
            row = (addr, f"{src + 128:02X}", dest, first, extra, delta)
            matrix.append(",".join("" if v is None else str(v) for v in row) + "\n")
            totals[addr][
                "seen" if first is not None else ("drop" if src == dest else "copy")
            ] += 1
    require(len(matrix) == 2433, "byte membership census")
    for x in cases():
        t = totals[x.address]
        t["full"] += len(x.prior)
        t["minimum"] += len(schedule.get((x.address, x.trial), ()))
        t["swap_differences"] += (
            changed(x.final({x.swapped}), x.truth) if x.index >= 6 else 0
        )
    for (addr, trial), dsts in schedule.items():
        if trial >= 48:
            totals[addr]["extra_trials"] += 1
            totals[addr]["extra_reads"] += len(dsts)
    for t in totals.values():
        require(t["minimum"] + t["extra_reads"] == t["copy"] + t["drop"], "bound gap")
    sums = sum(totals.values(), Counter())
    return (
        "".join(matrix).encode(),
        dict(schedule),
        {
            "plan": PLAN,
            "registration": REGISTERED,
            "original": ORIGINAL,
            "post_bytes": sim.READS,
            "selectors": {str(k): dict(v) for k, v in totals.items()},
            "total": dict(sums),
            "physical": False,
            "approved": False,
            "assigned": False,
            "decision": "HOLD",
        },
    )


def series():
    data, schedule, summary = derive()
    summary["matrix_sha256"] = digest(data)
    return {"membership.csv": data, "counts.json": formatted(summary)}, schedule


def run(record):
    products, queries = series()
    for name, raw in products.items():
        p = ROOT / name
        if record:
            with p.open("xb") as f:
                f.write(raw)
        require(p.read_bytes() == raw, "changed inventory " + name)
    print(products["counts.json"].decode())
    print(sum(map(len, queries.values())), "supplementary reads. HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    run(cli.parse_args().record)
