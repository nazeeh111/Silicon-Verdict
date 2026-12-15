"""Validate the complete limiting low-pulse report in the locked 20 ns test."""

import re
from decimal import Decimal

NUM = re.compile(r"-?[0-9]+\.[0-9]{6}")
RULE = "-" * 65
# The report uses ns. At six decimals the last printed place is 1 fs.
# Allow 4 fs of summation spread for the separately printed fields.
TOL = Decimal("0.000004")


def valid(raw):
    try:
        rows = [" ".join(row.split()) for row in raw.decode("ascii").splitlines()]
    except UnicodeError:
        return False
    while rows and rows[-1] == "":
        rows.pop()
    if (
        len(rows) != 20
        or not re.fullmatch(r"Pin: _[0-9]+_/CLK", rows[0])
        or rows[1:5]
        != ["Check: sequential_clock_pulse_width", "", "Delay Time Description", RULE]
        or rows[9]
        or rows[15] != RULE
        or rows[18] != RULE
    ):
        return False
    pin = rows[0].split()[1]
    headers = {
        5: (2, "clock clk (fall edge)"),
        6: (2, "clock network delay (propagated)"),
        7: (2, pin),
        8: (1, "open edge arrival time"),
        10: (2, "clock clk (rise edge)"),
        11: (2, "clock network delay (propagated)"),
        12: (2, pin),
        13: (2, "clock reconvergence pessimism"),
        14: (1, "close edge arrival time"),
        16: (1, "required pulse width (low)"),
        17: (1, "actual pulse width"),
        19: (1, "slack (MET)"),
    }
    values = {}
    for i, (count, label) in headers.items():
        fields = rows[i].split(" ", count)
        if (
            len(fields) != count + 1
            or fields[-1] != label
            or any(not NUM.fullmatch(v) for v in fields[:-1])
        ):
            return False
        values[i] = [Decimal(v) for v in fields[:-1]]
    if values[5] != [10, 10] or values[10] != [20, 20]:
        return False
    for opening, closing in ((5, 8), (10, 14)):
        total = values[opening][0]
        for i in range(opening + 1, closing):
            total += values[i][0]
            if abs(total - values[i][1]) > TOL:
                return False
        if (
            abs(total - values[closing][0]) > TOL
            or values[closing - 1][1] != values[closing][0]
        ):
            return False
    width = values[14][0] - values[8][0]
    needed, actual, slack = (values[k][0] for k in (16, 17, 19))
    return (
        needed > 0
        and min(slack, actual - needed, width - needed) > TOL
        and abs(actual - width) <= TOL
        and abs(actual - needed - slack) <= TOL
    )
