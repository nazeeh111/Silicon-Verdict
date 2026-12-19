"""Select from certified score intervals in a fixed candidate order."""

import json
from fractions import Fraction as Q
from itertools import combinations

from manufacturing.records import digest, formatted, require

from . import forms, gates, sources
from . import workload as w

FULL = forms.NAMES.index("full")
LOW = forms.NAMES.index("lower")
HIGH = forms.NAMES.index("upper")
K = len(forms.NAMES)


def choose(intervals):
    """Return the verified argmin set. Never choose using midpoint rounding."""
    require(
        intervals and all(lo <= hi for lo, hi in intervals), "inverted or empty bounds"
    )
    best = min(range(len(intervals)), key=lambda k: intervals[k][1])
    lo, hi = intervals[best]
    matches = []
    for k, (a, b) in enumerate(intervals):
        if k == best or lo == hi == a == b:
            matches.append(k)
        elif a <= hi:
            return None
    return tuple(matches)


def blend(records, m):
    require(type(m) is int and 0 <= m <= 16, "weight outside grid")
    return [
        ((16 - m) * r[LOW] + m * r[HIGH], (16 - m) * r[LOW + K] + m * r[HIGH + K])
        for r in records
    ]


def column(records, j):
    return [(r[j], r[j + K]) for r in records]


def exact(values):
    best = min(values)
    return tuple(k for k, v in enumerate(values) if v == best)


class Slice:
    def __init__(self, mode, phase, folder):
        if phase == "test":
            from . import fitting

            fitting.verify_seal()
        self.keys = sources.FAMILY[mode]
        self.mode = mode
        self.phase = phase
        self.words = w.words(phase)
        self.data = w.info(mode)
        self.meta = {}
        self.rows = []
        self._planes = None
        self._forms = None
        self._exact = {}
        self.fallbacks = 0
        source = digest((gates.HERE / "census.cpp").read_bytes())
        for key in self.keys:
            tag = w.filename(mode, phase, key)
            raw = (folder / (tag + ".bin")).read_bytes()
            report = json.loads((folder / (tag + ".json")).read_bytes())
            require(
                report["digest"] == digest(raw)
                and report["source"] == source
                and report["rows"] == len(self.words) == len(raw) // w.ROW.size
                and report["key"] == key
                and report["scale"] == w.SCALE
                and report["model_order"] == list(forms.NAMES)
                and report["model"] == w.PINS[mode]
                and report["phase"] == phase
                and report["input_hash"] == digest(formatted(self.words))
                and report["planes"] == self.data["gate_response"],
                "invalid scoring metadata",
            )
            self.meta[key] = report
            self.rows.append(list(w.ROW.iter_unpack(raw)))
        self.by_word = list(zip(*self.rows, strict=True))
        require(
            all(
                not any(v) if w.flips(word) == 0 else all(row[FULL] > 0 for row in rec)
                for word, rec in zip(self.words, self.by_word, strict=True)
                for v in rec
            ),
            "zero-change control",
        )
        for records in self.by_word:
            for row in records:
                require(
                    all(0 <= row[k] <= row[k + K] for k in range(K))
                    and row[LOW] <= row[FULL + K]
                    and row[FULL] <= row[HIGH + K],
                    "bad score enclosure",
                )

    def model(self):
        if self._forms is None:
            self._planes = w.planes_for(self.mode, self.data)
            self._forms = w.matrices(self.data)
        return self._planes, self._forms

    def value(self, index, kind):
        """Exact evaluation, used only if intervals cannot distinguish candidates."""
        if (index, kind) not in self._exact:
            planes, matrices = self.model()
            word = self.words[index]
            x = [((a >> word) & 1) - ((b >> word) & 1) for b, a in planes.values()]
            v = [
                forms.evaluate(matrices[key][forms.NAMES[kind]], x) * w.SCALE
                for key in self.keys
            ]
            require(
                all(
                    r[kind] <= q <= r[kind + K]
                    for r, q in zip(self.by_word[index], v, strict=True)
                ),
                "point envelope",
            )
            self._exact[index, kind] = v
        return self._exact[index, kind]

    def select(self, index, kind=None, m=None):
        require((kind is None) != (m is None), "choose exactly one model")
        rows = self.by_word[index]
        votes = choose(column(rows, kind) if m is None else blend(rows, m))
        if votes is None:
            self.fallbacks += 1
            values = (
                self.value(index, kind)
                if m is None
                else [
                    a * (16 - m) + b * m
                    for a, b in zip(
                        self.value(index, LOW), self.value(index, HIGH), strict=True
                    )
                ]
            )
            return exact(values)
        return votes

    def gap(self, i, choice, winner):
        if choice == winner:
            return 0, 0
        rows = self.by_word[i]
        x, y = rows[choice], rows[winner]
        return max(0, x[FULL] - y[FULL + K]), x[FULL + K] - y[FULL]

    def regret(self, path, oracle):
        require(len(path) == len(oracle) == len(self.words), "incomplete policy")
        low = high = 0
        wrong = 0
        for i, (picked, best) in enumerate(zip(path, oracle, strict=True)):
            if picked not in best:
                lo, hi = self.gap(i, picked, best[0])
                require(0 <= lo <= hi, "regret interval")
                low += lo
                high += hi
                wrong += 1
        return {"wrong": wrong, "total": [low, high], "choices": digest(bytes(path))}

    def best_policy(self, policies, reports, oracle):
        answer = choose([r["total"] for r in reports])
        if answer is not None:
            return answer
        # First cancel all equal decisions, including exact truth ties.
        signatures = [
            tuple(
                win[0] if k in win else k for k, win in zip(path, oracle, strict=True)
            )
            for path in policies
        ]
        threshold = min(v["total"][1] for v in reports)
        finalists = [k for k, r in enumerate(reports) if r["total"][0] <= threshold]
        base = signatures[finalists[0]]
        diff = []
        for key in finalists:
            total = Q(0)
            for i, (a, b) in enumerate(zip(signatures[key], base, strict=True)):
                if a != b:
                    values = self.value(i, FULL)
                    total += values[a] - values[b]
            diff.append(total)
        return tuple(finalists[k] for k in exact(diff))

    def full_winners(self):
        return [self.select(i, kind=FULL) for i in range(len(self.words))]

    def pair_signs(self, index, j):
        """Direction is the score on the first layout minus that on the second."""
        rows = self.by_word[index]
        result = []
        for a, b in combinations(range(len(self.keys)), 2):
            left, right = rows[a], rows[b]
            if left[j + K] < right[j]:
                sign = -1
            elif right[j + K] < left[j]:
                sign = 1
            elif left[j] == left[j + K] == right[j] == right[j + K]:
                sign = 0
            else:
                vals = self.value(index, j)
                sign = (vals[a] > vals[b]) - (vals[a] < vals[b])
            result.append(sign)
        return tuple(result)
