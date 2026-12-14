"""A second oracle for every possible retained flip-flop, independent of the generator."""


def states(first, second, last):
    out = {}

    def bits(base, value, width=8):
        for i in range(width):
            out[base + "[" + str(i) + "]"] = int(bool(value & (1 << i)))

    for root, value in zip(("a0", "b0", "a1", "b1"), [*first, *second], strict=True):
        bits(root, value)
    a, b = second if last else first
    for i in range(15):
        root = f"lane_{i}."
        if i == 0:
            y = a
        elif i in (1, 14):
            y = (a | b) & ~(a & b)
        elif i < 8:
            y = a + (255 - b) + 1
        else:
            y = a + (a << 1) + b + (b << 2)
        for gate, val in (("a_q", a), ("b_q", b), ("sampled", y)):
            bits(root + gate, val)
    bits("monitor.hi", 0, 7)
    bits("monitor.lo", 127 if last else 63, 7)
    out["edges[3]"] = int(last)
    out["edges[7]"] = 0
    return out
