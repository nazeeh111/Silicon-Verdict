"""Contrast the same two fully replicated multiplier implementations, retaining ties."""

from benchmark.product.rank import classify, order
from benchmark.product.sources import need
from manufacturing.comparison import CORNERS

from . import chains

RADIUS_FS = 25000
SIGNS = {"first": -1, "second": 1, "tie": 0, "unresolved": None}


def loss(a, b, decision):
    if decision not in (-1, 1):
        return {"excess_fs": None, "excess_pct": None}
    better = min(a, b)
    penalty = (a if decision < 0 else b) - better
    return {"excess_fs": penalty, "excess_pct": 100 * penalty / better}


def contrast(left, right, control, pred):
    need(
        len(left) == len(right) == 2
        and all(type(t) is int and t > 0 for t in [*left, *right, control]),
        "incomplete two-copy comparison",
    )
    first, second = max(left), max(right)
    decision = order(first, second)
    gap = first - second
    repeated = [a - b for a, b in zip(left, right, strict=True)]
    margin = min(*left, *right) - control
    offsets = [a - b for a in left for b in right]
    separation = (
        min(decision * delta for delta in offsets) if decision else min(0, *offsets)
    )
    outcomes = {}
    for key, prior in pred.items():
        predicted = SIGNS[prior["decision"]]
        need(predicted == order(prior["first"], prior["second"]), "prediction sign")
        outcomes[key] = {
            "order": predicted,
            "test": classify(predicted, decision),
            **loss(first, second, predicted),
        }
    return {
        "copies_fs": [left, right],
        "larger_fs": [first, second],
        "order": decision,
        "first_minus_second_fs": gap,
        "paired_difference_fs": repeated,
        "all_combinations_fs": offsets,
        "separation_fs": separation,
        "control_fs": control,
        "clearance_fs": margin,
        "above_control": margin > 0,
        "larger_clears_25ps": margin > 2 * RADIUS_FS and abs(gap) > 2 * RADIUS_FS,
        "all_copies_clear_25ps": margin > 2 * RADIUS_FS and separation > 2 * RADIUS_FS,
        "predictions": outcomes,
    }


def compare(book, bounds):
    names = chains.labels()
    need(
        book["assignment"] == names + names[::-1]
        and book["sensitivity_radius_fs"] == RADIUS_FS
        and set(bounds) == set(CORNERS),
        "conditions",
    )
    answers = {}
    for i, j in chains.COMPARISONS:
        a, b = names[i], names[j]
        label = a + "/" + b
        pred = book["predictions"][label]
        views = {}
        for c in CORNERS:
            item = bounds[c]
            words = item["data_fs"]
            views[c] = contrast(
                [words[str(n)] for n in chains.banks(i)],
                [words[str(n)] for n in chains.banks(j)],
                item["ceiling_fs"],
                pred,
            )
        directions = {v["order"] for v in views.values()}
        robust = (
            len(directions) == 1
            and 0 not in directions
            and all(v["all_copies_clear_25ps"] for v in views.values())
        )
        answers[label] = {
            "views": views,
            "primary": views["tt"]["predictions"]["worse_tt_fs"],
            "ideal": views["tt"]["predictions"]["mapped_fs"],
            "all_corners_all_copies_25ps": robust,
            "weakest_clearance_fs": min(v["clearance_fs"] for v in views.values()),
        }
    return answers
