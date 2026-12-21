"""Decode simulated eight-byte responses. No equipment, timing or device claims."""

import argparse
import json
import re
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from . import minimum as m

OUT = m.DIR / "decoding.json"
RANGES = (1, 2, 3)


def schedule(distance):
    m.need(type(distance) is int and distance in RANGES, "distance")
    spec = m.record()
    if distance == 1:
        return spec["objectives"]["diagnose"]["inputs"]
    return spec["diagnosis_multicover"][distance - 2]["inputs"]


def token(symbol):
    return symbol is None or (type(symbol) is bytes and len(symbol) == 8)


def select(code, keep):
    return b"".join(code[i] for i in keep)


class Decoder:
    def __init__(self, image, distance):
        self.mode = image.mode
        self.points = schedule(distance)
        self.distance = distance
        self.addresses = tuple(range(len(self.points)))
        self.codes = image.words(self.points)
        self.groups = image.groups
        self.sites = image.labels
        self.tables = {}
        for n in range(distance):
            for removed in combinations(self.addresses, n):
                keep = tuple(i for i in self.addresses if i not in removed)
                pairs = {select(code, keep): j for j, code in enumerate(self.codes)}
                m.need(
                    len(pairs) == len(self.codes), "undecodable after permitted loss"
                )
                self.tables[removed] = (keep, pairs)

    def find(self, word, removed):
        keep, table = self.tables[removed]
        return table.get(select(word, keep))

    def classify(self, word):
        m.need(
            len(word) == len(self.addresses) and all(map(token, word)),
            "arithmetic vectors",
        )
        losses = tuple(i for i, t in enumerate(word) if t is None)
        if len(losses) >= self.distance:
            return None, "loss_budget"
        candidate = self.find(word, losses)
        if candidate is not None:
            return candidate, "erased" if losses else "exact"
        if self.distance != 3 or losses:
            return None, "outside_model"
        choices = {self.find(word, (j,)) for j in self.addresses} - {None}
        if len(choices) != 1:
            return None, "outside_model"
        return next(iter(choices)), "corrected"

    def export(self, key):
        valid = key is None or (type(key) is int and 0 <= key < len(self.codes))
        m.need(valid, "unknown class")
        return {
            "mode": self.mode,
            "distance": self.distance,
            "probes": [
                {
                    "a": x & 255,
                    "q": x >> 8,
                    "observed": None if key is None else self.codes[key][j].hex(),
                }
                for j, x in enumerate(self.points)
            ],
        }

    def analyze(self, report):
        m.need(
            isinstance(report, dict)
            and set(report) == {"mode", "distance", "probes"}
            and report["mode"] == self.mode
            and type(report["distance"]) is int
            and report["distance"] == self.distance
            and type(report["probes"]) is list
            and len(report["probes"]) == len(self.points),
            "schema",
        )
        code = []
        for item, i in zip(report["probes"], self.points, strict=True):
            m.need(
                type(item) is dict
                and set(item) == {"a", "q", "observed"}
                and type(item["a"]) is type(item["q"]) is int
                and item["a"] == i % 256
                and item["q"] == i // 256,
                "input order",
            )
            hexword = item["observed"]
            m.need(
                hexword is None
                or type(hexword) is str
                and re.fullmatch("[a-f0-9]{16}", hexword),
                "eight canonical bytes or null",
            )
            code.append(None if hexword is None else bytes.fromhex(hexword))
        index, reason = self.classify(code)
        cases = self.groups[index] if index is not None else []
        changes = (
            []
            if index is None
            else [
                self.points[i]
                for i, x in enumerate(code)
                if x is not None and x != self.codes[index][i]
            ]
        )
        return {
            "mode": self.mode,
            "distance": self.distance,
            "scope": "conditional digital class only",
            "match": reason,
            "representative": cases[0] if cases else None,
            "compatible_sites": [[k for k in self.sites[case] if k] for case in cases],
            "correction_addresses": changes,
            "erased_addresses": [
                i for i, x in zip(self.points, code, strict=True) if x is None
            ],
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }


def nearest(codes):
    # Match every message to a closest other row by complete symbol distance.
    neighbors = [(len(codes[0]) + 1, None)] * len(codes)
    for i, x in enumerate(codes):
        for j in range(i):
            h = sum(a != b for a, b in zip(x, codes[j], strict=True))
            if h < neighbors[i][0]:
                neighbors[i] = (h, j)
            if h < neighbors[j][0]:
                neighbors[j] = (h, i)
    return neighbors


def adversarial(dec):
    nword = len(dec.codes)
    changes = defaultdict(int)
    for case, code in enumerate(dec.codes):
        m.need(dec.classify(code) == (case, "exact"), "clean decoder")
        for lost in dec.tables:
            if not lost:
                continue
            mutated = list(code)
            for index in lost:
                mutated[index] = None
            m.need(dec.classify(mutated) == (case, "erased"), "erasure confusion")
            changes["erased_" + str(len(lost))] += 1
    result = {
        "distance": dec.distance,
        "inputs": dec.points,
        "classes": nword,
        "erasure_trials": dict(changes),
        "exact_trials": nword,
    }
    if dec.distance != 3:
        return result
    others = nearest(dec.codes)
    m.need(min(z for z, _ in others) >= 3, "nearest rival")
    unseen = []
    for position in dec.addresses:
        taken = {code[position] for code in dec.codes}
        unseen.append(
            next(
                x for j in range(nword + 1) if (x := j.to_bytes(8, "big")) not in taken
            )
        )
    witness = None
    stale = first = second = 0
    distinct = 0
    for case, code in enumerate(dec.codes):
        distance, j = others[case]
        rival = dec.codes[j]
        for i in dec.addresses:
            # A nearest class can agree at this particular position. Count
            # that case and use a new distinct vector in the other control.
            copy = list(code)
            copy[i] = rival[i]
            same = copy[i] == code[i]
            m.need(
                dec.classify(copy) == (case, "exact" if same else "corrected"),
                "near class substitution",
            )
            first += 1
            stale += same
            copy[i] = unseen[i]
            m.need(dec.classify(copy) == (case, "corrected"), "novel symbol")
            second += 1
            distinct += not same
        if witness is None and distance == 3:
            diff = [k for k in dec.addresses if code[k] != rival[k]]
            copy = list(code)
            for i in diff[:2]:
                copy[i] = rival[i]
            m.need(
                dec.classify(copy) == (j, "corrected"),
                "two errors must demonstrate ambiguity",
            )
            witness = {
                "original": dec.groups[case][0],
                "rival": dec.groups[j][0],
                "changed": [dec.points[i] for i in diff[:2]],
                "misassigned_at": dec.points[diff[2]],
                "observed": [x.hex() for x in copy],
            }
    m.need(
        first == second == 12 * nword == stale + distinct and witness,
        "adversary accounting",
    )
    return {
        **result,
        "nearest_rival": first,
        "same_symbol": stale,
        "different_symbol": distinct,
        "unseen_symbol": second,
        "double_fault_confusion": witness,
    }


def exercise():
    total = {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "model": "persistent simulated class",
    }
    for mode in m.IMAGES:
        image = m.Image(mode)
        total[mode] = [adversarial(Decoder(image, k)) for k in RANGES]
        print(
            mode,
            total[mode][-1]["erasure_trials"],
            total[mode][-1]["different_symbol"],
            total[mode][-1]["unseen_symbol"],
            "one double substitution escapes.",
            flush=True,
        )
    return (json.dumps(total, indent=2, sort_keys=True) + "\n").encode("ascii")


def unique(pairs):
    data = dict(pairs)
    m.need(len(data) == len(pairs), "duplicate JSON key")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--record", action="store_true")
    mode.add_argument(
        "--input", type=Path, help="simulated comparison in the exact template format"
    )
    mode.add_argument("--template", action="store_true")
    cli.add_argument("--mode", choices=m.IMAGES, default="four")
    cli.add_argument("--distance", choices=RANGES, type=int, default=3)
    args = cli.parse_args()
    if args.input or args.template:
        decoder = Decoder(m.Image(args.mode), args.distance)
        if args.template:
            result = decoder.export(None)
        else:
            with args.input.open("rb") as source:
                raw = source.read(16385)
            m.need(len(raw) <= 16384, "file length")
            result = decoder.analyze(json.loads(raw, object_pairs_hook=unique))
        print(json.dumps(result, indent=2))
    else:
        payload = exercise()
        if args.record:
            with OUT.open("xb") as file:
                file.write(payload)
        m.need(OUT.read_bytes() == payload, "decoder summary")
