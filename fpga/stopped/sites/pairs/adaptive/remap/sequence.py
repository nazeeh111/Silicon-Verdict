"""One read-only diagnostic order for four calibrated digital images.

Input is eight-byte arithmetic words captured at the stated inputs. The
last two modes are separate channels. Neither covers another intervention,
a timing error or a failed hardware preflight.
"""

import argparse
import csv
import io
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from ....check import formatted, need, sha
from . import fixed

HERE = Path(__file__).resolve().parent
PLAN = "7dbfea8de9c9f120b45d185477fa68a6e507f1df"
NAMES = ("original", "exchanged", "remap", "remap_exchange")
INPUTS = (826, 8543, 8710, 8986, 8989, 8981, 333, 8254, 8283, 55, 9087, 9074)
TARGETS = {"detect": 3, "clean": 6, "loss": 8, "wrong": 12}
PRICE = {1: 6, 2: 8, 3: 12}


def observed(row, x):
    return bytes(col[x] for col in row)


def skip(seq, i):
    return seq[:i] + seq[i + 1 :]


def table(words):
    indexes = {}
    for i, word in enumerate(words):
        need(word not in indexes, "collision")
        indexes[word] = i
    return indexes


class Dictionary:
    """Match only the listed configuration and report all aliases."""

    def __init__(self, name):
        need(name in NAMES, "unknown image")
        image = NAMES.index(name)
        self.name = name
        rows = fixed.data(image)
        self.codes = [tuple(observed(row, x) for x in INPUTS) for row in rows]
        original = json.loads((fixed.FOLDERS[image][0] / "index.json").read_bytes())[
            "rows"
        ]
        groups = {}
        for j, row in enumerate(original):
            if image >= 2 or j != 42:
                groups.setdefault(tuple(row[2:10]), []).append(tuple(row[:2]))
        self.groups = list(groups.values())
        need(
            len(self.groups) == len(self.codes) and self.groups[0][0] == (0, 0),
            "membership",
        )
        self.decisions = table(code[:6] for code in self.codes)
        self.loss = [table(skip(code[:8], j) for code in self.codes) for j in range(8)]
        self.wrong = [table(skip(code, j) for code in self.codes) for j in range(12)]
        need(
            all(code[:3] != self.codes[0][:3] for code in self.codes[1:]),
            "uncovered healthy prefix",
        )

    def read(self, kind, trace):
        """A trace contains ordered (input, bytes or None) entries."""
        need(kind in TARGETS and len(trace) == TARGETS[kind], "wrong stopping point")
        need(
            all(
                type(x) is int
                and x == INPUTS[i]
                and (v is None or (type(v) is bytes and len(v) == 8))
                for i, (x, v) in enumerate(trace)
            ),
            "wrong query or malformed word",
        )
        words = tuple(v for x, v in trace)
        need(words.count(None) <= int(kind == "loss"), "loss outside channel")
        if kind == "detect":
            need(any(row[:3] == words for row in self.codes), "unsupported prefix")
            return (
                "healthy function"
                if words == self.codes[0][:3]
                else "different function"
            )
        if kind == "clean":
            result = self.decisions.get(words)
        elif kind == "loss":
            j = words.index(None) if None in words else 0
            result = self.loss[j].get(skip(words, j))
            need(
                result is not None
                and (None in words or words == self.codes[result][:8]),
                "unsupported loss history",
            )
        else:
            matches = {d.get(skip(words, j)) for j, d in enumerate(self.wrong)} - {None}
            need(len(matches) == 1, "inconsistent correction")
            result = next(iter(matches))
        need(result is not None, "unknown transcript")
        return tuple(self.groups[result])


def schedule():
    text = io.StringIO()
    rows = csv.writer(text, lineterminator="\n")
    rows.writerow(
        ["step", "input", "A", "Q", "healthy_hex_at_each_lane", "stopping_rule"]
    )
    for i, x in enumerate(INPUTS, 1):
        a, q = x % 256, x // 256
        rows.writerow(
            [
                i,
                x,
                a,
                q,
                f"{(21 * a + 25 * q) % 256:02x}",
                next((k for k, v in TARGETS.items() if v == i), ""),
            ]
        )
    return text.getvalue().encode("ascii")


def cases(book):
    n = len(book.codes)
    observed_counts = Counter()
    examples = {}
    for k, code in enumerate(book.codes):
        matches = tuple(book.groups[k])

        def trace(z):
            return tuple(zip(INPUTS[: len(z)], z, strict=True))

        for method, stop in TARGETS.items():
            answer = book.read(method, trace(code[:stop]))
            expected = (
                ("healthy function" if not k else "different function")
                if method == "detect"
                else matches
            )
            need(answer == expected, "uncorrupted path")
            observed_counts["clean_" + method] += 1
        for j in range(8):
            z = list(code[:8])
            z[j] = None
            need(book.read("loss", trace(z)) == matches, "erased answer")
            observed_counts["loss_trials"] += 1
        for j in range(12):
            z = list(code)
            # Prefer a valid word from another class at that specific input.
            z[j] = next((other[j] for other in book.codes if other[j] != code[j]), None)
            if z[j] is None:
                z[j] = bytes([code[j][0] ^ 1]) + code[j][1:]
                observed_counts["outside_alphabet"] += 1
            need(book.read("wrong", trace(z)) == matches, "accepted substitution")
            observed_counts["wrong_trials"] += 1
    hist = [Counter() for _ in INPUTS]
    healthy = [Counter() for _ in INPUTS]
    for a, b in combinations(range(n), 2):
        diff = []
        for j, (u, v) in enumerate(zip(book.codes[a], book.codes[b], strict=True)):
            if u != v:
                diff.append(j)
            hist[j][len(diff)] += 1
            if a == 0:
                healthy[j][len(diff)] += 1
        if len(diff) == 3 and "outside" not in examples:
            attacked = list(book.codes[a])
            for j in diff[:2]:
                attacked[j] = book.codes[b][j]
            guess = book.read("wrong", list(zip(INPUTS, attacked, strict=True)))
            need(guess == tuple(book.groups[b]), "double error control")
            examples["outside"] = {
                "true": a,
                "changed_steps": [j + 1 for j in diff[:2]],
                "false_class": b,
            }
    need("outside" in examples, "missing stress case")
    for j, minimum in PRICE.items():
        need(min(hist[minimum - 1]) >= j, "distance threshold")
    need(min(healthy[2]) >= 1, "detection")
    return {
        "classes": n,
        "labels": sum(map(len, book.groups)),
        "trials": dict(observed_counts),
        "distances": [
            [counts[k] for k in range(j + 2)] for j, counts in enumerate(hist)
        ],
        "healthy_distances": [
            [counts[k] for k in range(j + 2)] for j, counts in enumerate(healthy)
        ],
        "two_accepted_substitutions": examples["outside"],
    }


def check():
    need(len(set(INPUTS)) == 12 and all(0 <= x < 65536 for x in INPUTS), "inputs")
    # Three of the four disjoint lower-bound requirements include the
    # healthy function. This also limits an adaptive healthy transcript.
    original = json.loads((HERE / "fixed.json").read_bytes())
    packing = original["disjoint"]
    healthy = [item for item in packing if item[1] == 0]
    images = [fixed.data(i) for i in range(4)]
    masks = fixed.requirements(images, packing)
    extras = fixed.requirements(images, original["obstructions"])
    need(fixed.lower(masks, extras) == 131072 and len(healthy) == 3, "lower endpoints")
    facts = {}
    for name in NAMES:
        result = cases(Dictionary(name))
        facts[name] = result
        print(name, result["classes"], "classes", result["trials"], flush=True)
    clean = [sum(info["distances"][j][0] for info in facts.values()) for j in range(12)]
    need(clean[4] > 0 and clean[5] == 0, "clean threshold")
    return formatted(
        {
            "plan": PLAN,
            "inputs": list(INPUTS),
            "detection_lower": healthy,
            "costs": TARGETS,
            "results": facts,
            "pairs_tied": clean,
            "schedule_sha256": sha(schedule()),
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--image", choices=NAMES)
    ap.add_argument("--channel", choices=TARGETS)
    ap.add_argument(
        "--trace", type=Path, help="JSON list of [input, hex or null] entries"
    )
    args = ap.parse_args()
    if args.trace or args.channel or args.image:
        need(
            args.image and args.trace and args.channel and not args.record,
            "supply image, channel and trace",
        )
        src = json.loads(args.trace.read_bytes())
        trace = [
            (x, None if value is None else bytes.fromhex(value)) for x, value in src
        ]
        answer = Dictionary(args.image).read(args.channel, trace)
        print(json.dumps({"result": answer, "physical": False, "decision": "HOLD"}))
        return
    for name, raw in (("sequence.json", check()), ("sequence.csv", schedule())):
        if args.record:
            with (HERE / name).open("xb") as f:
                f.write(raw)
        need((HERE / name).read_bytes() == raw, "changed prefix study")
        print(name, sha(raw))


if __name__ == "__main__":
    main()
