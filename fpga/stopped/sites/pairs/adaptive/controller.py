"""Read-only diagnostic controller. The query interface accepts no case or image.

This models digital arithmetic decisions only. A physical preflight rejection is
always grounds to stop and investigate, independent of a modeled classification.
"""

import struct
import zlib
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from ..minimum import Image

HERE = Path(__file__).resolve().parent
MODES = ("four", "exchange4")
FIRST, COUNT = 486, 912
LIMITS = {
    "joint": (0, COUNT, 5, 5),
    "healthy": (0, COUNT, 5, 3),
    "original": (0, FIRST, 5, 5),
    "exchange": (FIRST, COUNT, 4, 4),
}
FIXED = {
    "short": (17, 31, 61, 77, 122),
    "order": (13, 17, 95, 125, 123),
    "protected": (17, 26, 53, 61, 77, 94, 109, 127),
}
DOMAIN = 65536
CHOICES = "3a83397c16ea36ac4c67968fca77d904ef61ad2da03a93c34bf0bf29acbb3175"
SCAN = "7b3b0aee3dc70291ff44d9e31c48803be4ddc5ab7d5a444796bda6fbe2a90a2a"
TABLE = "6d2f260b3167df62c99d1d26f3b89f18194b291cddb7cf0578cf74dd615993d9"


def need(ok, reason):
    if not ok:
        raise ValueError("adaptive controller: " + reason)


def ready(state):
    return len(state) == 1 or (len(state) == 2 and state[0] < FIRST <= state[1])


def initial(name):
    if name in LIMITS:
        lo, hi = LIMITS[name][:2]
    else:
        need(name in FIXED or name == "greedy", "unknown policy")
        lo, hi = 0, COUNT
    return tuple(range(lo, hi))


def catalog():
    return tuple(Image(mode) for mode in MODES)


def rows(images):
    return tuple(im.samples[group[0]][:8] for im in images for group in im.groups)


def read_map(raw):
    need(sha256(raw).hexdigest() == SCAN, "full address map")
    codes = struct.unpack("<65536H", raw)
    reps = {}
    for x, r in enumerate(codes):
        need(r <= x and codes[r] == r, "noncanonical query")
        reps.setdefault(r, []).append(x)
    need(len(reps) == 781, "distinct queries")
    return codes, reps


def from_disk():
    dec = zlib.decompressobj()
    data = dec.decompress((HERE / "address-map.z").read_bytes(), 2 * DOMAIN + 1)
    need(dec.eof and not dec.unused_data and not dec.unconsumed_tail, "map archive")
    return data


def responses(classes, reps):
    output = bytearray(struct.pack("<H", len(reps)))
    codes = {}
    for r in reps:
        seen = {}
        row = tuple(
            seen.setdefault(bytes(col[r] for col in cols), i)
            for i, cols in enumerate(classes)
        )
        output.extend(struct.pack("<913H", r, *row))
        codes[r] = row
    need(sha256(output).hexdigest() == TABLE, "representative responses")
    return codes, output


def parse(raw):
    policies = {}
    lines = iter(raw.decode("ascii").splitlines())
    for line in lines:
        key, name, price, root = line.split()
        need(key == "POLICY" and name in LIMITS and name not in policies, "policy name")
        tree = {}
        for item in lines:
            if item == "END":
                break
            x, *group = map(int, item.split())
            state = tuple(group)
            need(
                0 <= x < DOMAIN
                and state
                and state not in tree
                and 0 <= state[0] <= state[-1] < COUNT
                and sorted(set(state)) == group
                and not ready(state),
                "query record",
            )
            tree[state] = x
        else:
            raise ValueError("unterminated policy")
        need(tree.get(initial(name)) == int(root), "root")
        need(sum(map(len, tree)) == int(price), "path sum")
        policies[name] = tree
    need(tuple(policies) == tuple(LIMITS), "missing policy")
    return policies


def serialize(policies):
    data = []
    for name in LIMITS:
        tree = policies[name]
        root = tree[initial(name)]
        data.append(f"POLICY {name} {sum(map(len, tree))} {root}")
        for s in sorted(tree, key=lambda t: (-len(t), t)):
            data.append(" ".join(map(str, (tree[s], *s))))
        data.append("END")
    return ("\n".join(data) + "\n").encode("ascii")


def signature(keys, alive):
    codes = {}
    return tuple(codes.setdefault(keys[i], len(codes)) for i in alive)


def tied(keys, alive):
    counts = Counter((i < FIRST, keys[i]) for i in alive)
    return sum(n * (n - 1) // 2 for n in counts.values())


class Library:
    """An in-memory dictionary of all supported digital responses."""

    def __init__(self):
        self.images = catalog()
        self.classes = rows(self.images)
        packet = (HERE / "choices.txt").read_bytes()
        need(sha256(packet).hexdigest() == CHOICES, "policy identity")
        self.policies = parse(packet)
        self.canonical, self.addresses = read_map(from_disk())
        self.ids, _ = responses(self.classes, self.addresses)
        # Keep caches local to this library so repeated studies can release it.
        self.answers = lru_cache(maxsize=8192)(self._answers)
        self.options = lru_cache(maxsize=4096)(self._options)
        self.substitute = lru_cache(maxsize=4096)(self._substitute)

    def _answers(self, state, x):
        by_word = {}
        for i in state:
            word = bytes(c[x] for c in self.classes[i])
            by_word.setdefault(word, []).append(i)
        return {key: tuple(value) for key, value in by_word.items()}

    def _options(self, state):
        return tuple(sorted((tied(row, state), r) for r, row in self.ids.items()))

    def greedy(self, state, spent):
        best = None
        for score, r in self.options(state):
            if best is not None and best[0] < score:
                break
            x = next((v for v in self.addresses[r] if v not in spent), None)
            if x is not None and (best is None or (score, x) < best):
                best = score, x
        need(best is not None and best[0] < tied([0] * COUNT, state), "greedy stalled")
        return best[1]

    def _substitute(self, state, x):
        # Any earlier successful input is constant on the surviving set.
        # A valid replacement splits it, so cannot reuse such an address.
        target = signature(self.ids[self.canonical[x]], state)
        need(len(set(target)) >= 2, "constant question")
        best = DOMAIN
        for r, choices in self.addresses.items():
            if r >= best:
                break
            if signature(self.ids[r], state) == target:
                best = min(best, next((k for k in choices if k != x), DOMAIN))
        need(best < DOMAIN, "no equivalent unspent input")
        return best

    def session(self, name="joint"):
        return Session(self, name)


class Session:
    """Query, then consume exactly eight bytes or a single flagged erasure."""

    def __init__(self, library, name):
        self.library = library
        self.name = name
        self.state = initial(name)
        self.spent = []
        self.lost = False
        self.replacement = None
        self.failed = False

    @property
    def decided(self):
        return not self.failed and ready(self.state)

    def query(self):
        need(not self.failed, "abstain")
        if self.decided:
            return None
        k = len(self.spent)
        if self.replacement is not None:
            x = self.replacement
        elif self.name in FIXED:
            order = FIXED[self.name]
            if k == len(order):
                return None  # A fixed list can run out without resolving the case.
            x = order[k]
        elif self.name == "greedy":
            x = self.library.greedy(self.state, self.spent)
        else:
            x = self.library.policies[self.name].get(self.state)
            need(x is not None, "uncovered branch")
        need(x not in self.spent and 0 <= x < DOMAIN, "invalid or repeated input")
        return x

    def consume(self, address, word):
        x = self.query()
        self.failed = True
        need(x is not None and type(address) is int and address == x, "wrong probe")
        self.replacement = None
        if word is None:
            need(not self.lost, "second erasure")
            self.lost = True
            if self.name in LIMITS:
                self.replacement = self.library.substitute(self.state, x)
        else:
            need(type(word) is bytes and len(word) == 8, "symbol")
            next_state = self.library.answers(self.state, x).get(word)
            need(next_state, "unsupported response")
            self.state = next_state
        self.spent.append(x)
        self.failed = False

    def finish(self, mode):
        """Return every compatible intervention label, or refuse to decode."""
        need(self.decided and mode in MODES, "unresolved or invalid image")
        exchange = mode == MODES[1]
        ids = [i - FIRST * exchange for i in self.state if (i >= FIRST) == exchange]
        need(len(ids) == 1, "impossible on this image")
        image = self.library.images[int(exchange)]
        return tuple(image.labels[j] for j in image.groups[ids[0]])
