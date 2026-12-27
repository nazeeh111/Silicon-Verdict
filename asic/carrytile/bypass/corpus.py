"""Paired operands and branch settings, with no port or device access.

A target in lane 0 chooses setting bit 4. A target in lane 1 chooses
setting bit 5. The same two bits are sent to the adder and the bypass.
"""

import csv
import hashlib
import json
import zlib
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

from firmware import tile_capture
from manufacturing.records import require

ROOT = Path(__file__).resolve().parents[3] / "bench/carrytile/complement/records"
ENDPOINTS = "fd88c1a941ac4e05805320cb18b5b28707937f7e096f36199dc77daf34dc3234"
MENU = "dbf85ebf212e31bcc7d8c170c1e674127c268c75be3765eb248bbbaeb7ff8873"
MASK = (1 << 32) - 1


class Target(NamedTuple):
    origin: str
    mode: str
    corner: str
    row: int
    initial: int
    left: int
    right: int

    @property
    def setting(self):
        k = self.row % 33
        return int(self.left < k) + 2 * int(self.right < k)


class Command(NamedTuple):
    a: int
    q: int
    initial: int
    control: int

    def encode(self):
        return f"{self.a:08x} {self.q:08x} {self.initial} {self.control:02x}\n".encode(
            "ascii"
        )

    def steps(self):
        """The same low-clock scan and two-edge format as the lab adapter."""
        require(
            0 <= self.a <= MASK
            and 0 <= self.q <= MASK
            and self.initial in (0, 1)
            and 0 <= self.control <= 255
            and self.control & 15 == 15,
            "invalid command",
        )
        step = tile_capture.Step
        program = [step(0, True, 0, 0)] * 3
        for op, value in ((148, self.a), (144, self.q)):
            program.extend(
                step(1, True, op + i, b)
                for i, b in enumerate(value.to_bytes(4, "little"))
            )
        program.append(step(1, True, 152, self.initial))
        program.extend([step(1, True, 192, self.control)] * 2)
        scan = [step(1, False, j, 0) for j in tile_capture.ORDER]
        return tuple(program + scan + [step(1, True, 193, 173)] * 2 + scan)


def targets():
    raw = zlib.decompress((ROOT / "maxima.csv.z").read_bytes())
    require(hashlib.sha256(raw).hexdigest() == ENDPOINTS, "snapshot of timing targets")
    data = defaultdict(dict)
    for r in csv.DictReader(raw.decode("ascii").splitlines()):
        i = 33 * int(r["family"]) + int(r["low_ones"])
        key = (r["group"], r["mode"], r["corner"], i, int(r["initial_carry"]))
        lane = int(r["lane"])
        require(lane in (0, 1) and lane not in data[key], "duplicate lane")
        data[key][lane] = int(r["bits"]) if r["bits"] else None
    require(len(data) == 4752, "incomplete comparisons")
    result = []
    for key, bits in sorted(data.items()):
        if bits[0] is None or bits[1] is None:
            continue
        require(
            all(0 <= x <= min(31, key[3] % 33) for x in bits.values()),
            "inactive target",
        )
        result.append(Target(*key, bits[0], bits[1]))
    require(len(result) == 4536, "wrong eligibility")
    return result


def menu():
    raw = (ROOT / "margin.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == MENU, "operand schedule")
    return json.loads(raw)["schedules"]["eight"]["primary"]


def propagate(i):
    f, k = divmod(i, 33)
    return (1 << k) - 1 | ((0, 0xAAAAAAAA, MASK)[f] & ~((2 << k) - 1))


def first(t, words):
    """First member exposing both writes on addition, before inspecting any scan."""
    p = propagate(t.row)
    selected = (1 << t.left) | (1 << t.right)
    for inverse in (0, MASK):
        for base in words[t.row]:
            q = base ^ inverse
            a = p ^ q
            after = (a + q + 1 - t.initial) & MASK
            if (q ^ after) & selected == selected:
                return a, q
    raise ValueError("no jointly visible sum")


def four(a, q, initial, selector):
    require(0 <= selector <= 3, "inversion mask")
    ctrl = 15 | (selector << 4)
    return tuple(Command(a, q, initial, ctrl | arm) for arm in (0, 64, 128, 192))


def cases():
    words = menu()
    for t in targets():
        a, q = first(t, words)
        yield t, four(a, q, t.initial, t.setting)


def scans(cmd):
    """Integer oracle for the 108 dedicated-output bytes of a version E shot."""
    a, q, c, m = cmd
    t = c ^ int(not m & 64)
    lanes = [(a + q + t) & MASK] * 2
    if m & 128:
        lanes = [MASK * (t ^ ((m >> (4 + j)) & 1)) for j in (0, 1)]

    def bank(u, v, tail):
        prefix = b"".join(w.to_bytes(4, "little") for w in (u, v, 0, 0, a))
        data = prefix + bytes(tail)
        return data + data[::-1]

    return bank(q, q, [164 + c, m, 0, 0, 0, 0, 225]) + bank(
        *lanes, [164 + 2 * c + t, m, 255 * t, 255 * t, 173, 0, 228]
    )


def evaluate(t, shots, observed):
    """Read physical byte addresses directly, retaining scan-direction checks."""
    require(len(observed) == 432 and len(shots) == 4, "one quartet")
    a, q = shots[0][:2]
    require(
        a ^ q == propagate(t.row) and shots == four(a, q, t.initial, t.setting),
        "changed operands or mode",
    )
    preloads = []
    answers = []
    for cmd, offset in zip(shots, range(0, 432, 108), strict=True):
        packet = observed[offset : offset + 108]
        require(packet == scans(cmd), "unmatched register bank")
        before, after = tile_capture.banks(packet)
        for which, bank in ((preloads, before), (answers, after)):
            which.append(
                tuple(
                    (bank[lane * 4 + bit // 8] >> (bit % 8)) & 1
                    for lane, bit in enumerate((t.left, t.right))
                )
            )
    require(len(set(preloads)) == 1, "different initial values")
    old = preloads[0]
    require(
        answers[0] == answers[2] == tuple(1 - x for x in old)
        and answers[1] == answers[3] == old,
        "unmatched targets",
    )
    return answers[0]


def census():
    counts = Counter()
    for t, shots in cases():
        answers = evaluate(t, shots, b"".join(map(scans, shots)))
        counts[t.origin, t.setting] += 1
        counts["unchanged"] += answers == (1 - t.initial,) * 2
        counts["one_polarity"] += answers[0] == answers[1]
    return counts


if __name__ == "__main__":
    print(census())
    print("Arithmetic screen only. No measurements.")
