"""Maximize the worst slice distance for one freely chosen operand pair.

A slice may have any positive width. The same stored bits Q and
propagate bits P must work for both incoming carries and both bypasses.
This is a local criterion. It imposes no multi-position requirements.
"""

import argparse
import json


def full(width, p):
    if type(width) is not int or width < 1:
        raise ValueError("positive slice width required")
    if type(p) is not int or p < 0 or p.bit_length() > width:
        raise ValueError("propagate word does not fit")
    return (1 << width) - 1


def optimum(width, p):
    """Exact minimum-distance optimum across all possible preloads."""
    full(width, p)
    return width // 2 - int(width % 2 == 0 and p.bit_count() == width - 1)


def construct(width, p):
    """Return an optimal preload. Visit each position at most once."""
    mask = full(width, p)
    if width == 1:
        return 0
    if width % 2:
        top = 1 << (width - 1)
        low = construct(width - 1, p & (top - 1))
        # If the low slice has exactly one stop, its outgoing carry is
        # zero for either input. This last bit repairs the one-bit loss.
        return low | (top & ~p)
    m = width // 2
    stops = mask ^ p
    if not stops:
        return (1 << m) - 1
    r = (stops & -stops).bit_length() - 1
    if stops == 1 << r:
        u = (r + 1) // 2
        return ((1 << u) - 1) | (((1 << (m - u)) - 1) << (r + 1))
    # Exchange pair members to take Q[r] = 0. Above r choose every bit
    # opposite the local sum. The outgoing carry then equals that bit.
    free = [[], []]
    carry = 0
    w = 0
    q = 0
    for i in range(r + 1, width):
        if (p >> i) & 1:
            free[carry].append(i)
        else:
            carry ^= 1
        w += carry
        q |= carry << i

    # Fill the low r positions first. Any residual imbalance can be
    # corrected on propagate positions without changing higher carries.
    u = min(r, max(0, m - w))
    q |= (1 << u) - 1
    change = m - u - w
    available = free[int(change < 0)]
    if len(available) < abs(change):
        raise ArithmeticError("insufficient adjustable positions")
    for i in available[: abs(change)]:
        q ^= 1 << i
    return q


def distances(width, p, q):
    """Independent specification in the order S(0), S(1), B(0), B(1)."""
    mask = full(width, p)
    if type(q) is not int or not 0 <= q <= mask:
        raise ValueError("preload does not fit")
    s = q + (p ^ q)
    return tuple((q ^ t).bit_count() for t in (s & mask, (s + 1) & mask, 0, mask))


def check(width):
    """Check every mask, including both full complements of each solution."""
    if width > 20:
        raise ValueError("use --propagate for individual wide inputs")
    mask = full(width, 0)
    losses = 0
    for p in range(mask + 1):
        q = construct(width, p)
        best = optimum(width, p)
        if any(min(distances(width, p, x)) != best for x in (q, mask ^ q)):
            raise ArithmeticError("invalid preload")
        losses += best < width // 2
    if losses != (0 if width % 2 else width):
        raise ArithmeticError("wrong population")
    return {"width": width, "masks": mask + 1, "one_bit_loss": losses}


def octets():
    """Count normalized legal octets and impossible constant-bypass pairs."""
    table = []
    for family, upper in enumerate((0, 170, 255)):
        for r in range(8):
            p = (1 << r) - 1 | (upper & ~((2 << r) - 1))
            qs = [
                q
                for q in range(256)
                if not (q >> r) & 1 and min(distances(8, p, q)) == 4
            ]
            if bool(qs) != (optimum(8, p) == 4):
                raise ArithmeticError("byte census")
            conflicts = [
                (i, j)
                for i in range(8)
                for j in range(i + 1, 8)
                if qs and all((q >> i ^ q >> j) & 1 for q in qs)
            ]
            table.append(
                {
                    "family": family,
                    "stop": r,
                    "P": p,
                    "candidates": len(qs),
                    "opposed_bits": conflicts,
                }
            )
    return table


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--width", type=int, default=8)
    case = cli.add_mutually_exclusive_group()
    case.add_argument("--propagate", type=lambda s: int(s, 0))
    case.add_argument("--octets", action="store_true")
    args = cli.parse_args()
    if args.octets:
        if args.width != 8:
            cli.error("octet table is for width 8")
        result = octets()
    elif args.propagate is None:
        result = check(args.width)
    else:
        preload = construct(args.width, args.propagate)
        result = {"width": args.width, "P": args.propagate, "Q": preload}
        result.update(
            A=preload ^ args.propagate,
            distances=distances(args.width, args.propagate, preload),
            optimum=optimum(args.width, args.propagate),
        )
    print(json.dumps(result, indent=2))
