"""Worst-case coverage when a target may also depend on operand values.

The primary result uses one fixed position per carry class and lane. The
second result permits the positions to depend on the actual Q word. The
two control bits are then set for that nominated pair, never in advance.
"""

from fractions import Fraction
from itertools import product

from manufacturing.records import require

from .visibility import lower_bound

THRESHOLD = Fraction(199, 200)


def fixed(width, size=32):
    """Exact infimum over all class-to-position maps for contiguous low masks."""
    require(0 <= width <= size, "mask width")
    if width == size:
        return Fraction(1)
    if width == size - 1:
        return 1 - Fraction(1, 1 << size)
    return 1 - Fraction(5, 8 << width)


def adaptive(width, size=32):
    """Both positions can follow a retention-sensitive bit of the current Q."""
    require(0 <= width <= size, "mask width")
    n = size - width
    return 1 - Fraction(2, 3 << width) * (1 - Fraction(1, 4**n))


def brute_force(size, width):
    """Independent small-word census. Use only sums, physically stored values and XOR."""
    require(1 <= size <= 6 and 0 <= width <= size, "small census only")
    n = 1 << size
    mask = (1 << width) - 1
    by_class = {}
    all_visible = 0
    for a, q, c in product(range(n), range(n), (0, 1)):
        k = 0
        while k < size and ((a ^ q) >> k) & 1:
            k += 1
        before = (a + q + c) % n
        after = (a + q + 1 - c) % n
        changed = tuple(i for i in range(size) if ((before ^ after) >> i) & 1)
        require(changed == tuple(range(min(k + 1, size))), "transition identity")
        table = by_class.setdefault(
            (c, k), {pair: 0 for pair in product(changed, repeat=2)}
        )
        # Each physical lane independently chooses either encoding. If an
        # unprotected bit cannot be distinguished, neither encoding fixes it.
        ok = {
            i for i in changed if any(((raw ^ after) >> i) & 1 for raw in (q, q ^ mask))
        }
        for pair in table:
            table[pair] += int(pair[0] in ok and pair[1] in ok)
        all_visible += int(len(changed) == len(ok))
    return (
        Fraction(sum(min(t.values()) for t in by_class.values()), 2 * n * n),
        Fraction(all_visible, 2 * n * n),
    )


def certify():
    for n in range(1, 7):
        for w in range(n + 1):
            require(
                brute_force(n, w) == (fixed(w, n), adaptive(w, n)),
                "enumeration disagrees",
            )
    for n in range(1, 33):
        for w in range(n + 1):
            require(lower_bound(w, n) == fixed(w, n), "class census disagrees")
    # Skipping any position below bit 7 admits a fixed choice j whenever
    # k >= j. One half of those inputs retain their old value at j. This
    # lower bound on failures rules out all smaller, noncontiguous masks.
    require(
        all(Fraction(1, 2 << j) > 1 - THRESHOLD for j in range(7)), "necessary low bits"
    )
    for label, fn in (("fixed", fixed), ("adaptive", adaptive)):
        width = min(w for w in range(33) if fn(w) >= THRESHOLD)
        print(
            label,
            "minimum low bits per lane",
            width,
            "previous",
            float(fn(width - 1) * 100),
            "at minimum",
            float(fn(width) * 100),
        )


if __name__ == "__main__":
    certify()
