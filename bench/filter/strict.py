"""Do the sealed requests force a unique winner? Never open deferred results."""

from fractions import Fraction

import selected
import verify


def gap(costs, design):
    """Return a strictly positive period margin or reject the stronger claim."""
    verify.need(set(costs) == set(verify.M) and design in costs, "menu")
    for m, observations in costs.items():
        verify.need(
            bool(observations)
            and observations.keys() <= set(verify.S)
            and all(v > 0 for v in observations.values()),
            "incomplete or invalid lower bound for " + m,
        )
    verify.need(set(costs[design]) == set(verify.S), "unfinished candidate")
    score = max(costs[design].values())
    rival = min(max(values.values()) for m, values in costs.items() if m != design)
    verify.need(rival > score, "uniqueness is not established")
    return rival - score


def margins():
    ledger, reports, _ = selected.load()
    result = {}
    for task, record in ledger["tasks"].items():
        observations = {m: {} for m in verify.M}
        for m, seed, _, _ in record["jobs"]:
            observations[m][seed] = verify.inspect(reports[f"{task}-{m}-{seed}"])
        result[task] = gap(observations, record["design"])
    verify.need(len(result) == 6, "six cases")
    return result


if __name__ == "__main__":
    for label, margin in margins().items():
        print(label, "strict gap at least", int(Fraction(margin)), "ps (rounded down)")
