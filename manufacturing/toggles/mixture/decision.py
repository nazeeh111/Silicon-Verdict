"""Fixed-geometry adversary for a complete sweep with extra operand launches."""

from .screen import PPM, N, digest, require, simple


def support(scores, baseline, word, k, d):
    """Return a norm enclosure and a single realizable signed corner.

    Labels in both edge streams follow the same documented endpoint order.
    0 selects no shared change, 1 selects +r, and 2 selects -r.
    Use +r on every omitted identical component, including all its anchors.
    """
    low = high = retained_min = retained_max = 0
    signs = bytearray()
    left = PPM - d
    right = PPM + d
    for (w0, w1, e0, e1), (x0, x1, y0, y1) in zip(baseline, word, strict=True):
        w0 += k * x0
        w1 += k * x1
        e0 += k * y0
        e1 += k * y1
        a, b = left * e0 - right * w1, left * e1 - right * w0
        low += max(0, a, -b)
        high += max(-a, b)
        retained_min += w0 + e0
        retained_max += w1 + e1
        signs.append(2 if a > 0 else int(b < 0))
    # The coefficient of the omitted sum W+E in the norm is d, not zero.
    omitted_max = scores.w1 + scores.e1 - retained_min
    omitted_min = max(0, scores.w0 + scores.e0 - retained_max)
    require(0 <= omitted_min <= omitted_max, "missing identical component")
    low += d * omitted_min
    high += d * omitted_max
    require(0 <= low <= high, "empty support")
    return low, high, bytes(signs)


def check_rows(box, rows):
    """Check the zero differential identity against the previous calculation."""
    sums = [0, 0, 0, 0]
    for row in rows:
        require(
            len(row) == 4
            and all(type(k) is int for k in row)
            and 0 <= row[0] <= row[1]
            and 0 <= row[2] <= row[3],
            "invalid branch",
        )
        for j, v in enumerate(row):
            sums[j] += v
    a, b, c, d = sums
    require(
        a <= box.w1
        and c <= box.e1
        and c - b <= box.e1 - box.w0
        and d - a >= box.e0 - box.w1,
        "wrong total gradient",
    )
    l, h, _ = support(box, rows, rows, 0, 0)
    require(
        l <= PPM * box.norm1 and h >= PPM * box.norm0, "wrong support at zero drift"
    )


def bracket(total, base, point, vector, k, r, d):
    """Strict lower certificate and feasible upper witness on the same scale."""
    require(0 <= r < PPM and 0 <= d < PPM, "invalid box")
    s = total.add(point, k)
    a, b = s.margin(d)
    unit = PPM * (PPM - r)
    if not r:
        return unit * a, unit * b, None
    lo, hi, signs = support(s, base, vector, k, d)
    lower = unit * a - (PPM - r) * r * hi - r * r * (PPM - d) * s.te
    witness = unit * b - (PPM - r) * r * lo + r * r * (PPM + d) * s.tw
    if unit * b <= witness:
        witness = unit * b
        signs = None
    require(lower <= witness, "contradictory signs")
    return lower, witness, signs


def first(test, end):
    """First predicate hit in a terminal interval, or end+1 if absent."""
    if not test(end):
        return end + 1
    a, b = -1, end
    while b - a > 1:
        k = (a + b) // 2
        if test(k):
            b = k
        else:
            a = k
    return b


def analyze(total, rows, vector, r, d):
    """Prune by a triangle bound, then bisect the concave edge margin."""
    require(len(rows) == N, "population")
    plain, budget, seed = simple(total, rows, d)
    base = vector(None) if r else []
    initial, initial_high, initial_corner = bracket(total, base, total, base, 0, r, d)

    def at(i, k):
        terms = vector(i) if r else []
        return bracket(total, base, rows[i], terms, k, r, d)

    gap = PPM * (PPM - r)
    active = []
    floor_word = None
    winning_word = None
    supported = -1
    protected = None
    if initial_high < 0:
        upper = 0
        cost = initial_high
        certificate = initial_corner
        cut = 0
    elif initial <= 0:
        # Even a single uniform sweep has no sufficient lower certificate.
        cut = upper = first(lambda k: at(seed, k)[1] < 0, budget)
        winning_word = seed
        _, cost, certificate = at(seed, upper)
    else:
        cut = first(lambda k: at(seed, k)[1] < 0, budget)
        require(0 < cut <= budget, "lost nominal witness")
        if r:
            slopes = [row.coarse(r, d) for row in rows]
        else:
            slopes = [gap * row.margin(d)[0] for row in rows]
        active = [i for i, slope in enumerate(slopes) if initial + cut * slope <= 0]
        require(seed in active, "missing anchor")
        upper = cut
        supported = cut - 1
        for i in active:
            # A finite minimum of affine functions is concave. Thus if the
            # strict lower test holds at zero, it holds on an initial interval.
            a = first(lambda k, i=i: at(i, k)[0] <= 0, supported)
            if a <= supported:
                supported = a - 1
            z = first(lambda k, i=i: at(i, k)[1] < 0, upper)
            if z < upper or (z == upper and winning_word is None):
                upper = z
                winning_word = i
                supported = min(supported, z - 1)
        require(winning_word is not None, "no reversing direction")
        _, cost, certificate = at(winning_word, upper)
        checked = {i: at(i, supported)[0] for i in active}
        # For all omitted rows, the additive bound alone suffices.
        protected, floor_word = min(
            (checked.get(i, initial + supported * s), i) for i, s in enumerate(slopes)
        )
        require(protected > 0 and initial > 0, "unsafe budget")
    require(-1 <= supported < upper <= budget and cost < 0, "no opposite strict sign")
    if r == 0:
        require((supported, upper) == (plain, budget), "independent limit")
    return {
        "common_ppm": r,
        "differential_ppm": d,
        "uniform_lower": initial,
        "uniform_upper": initial_high,
        "nominal_common_zero_upper": budget,
        "anchor_word": seed,
        "anchor_upper": cut,
        "retained": active,
        "strict_through": supported if supported >= 0 else None,
        "strict_word": floor_word,
        "strict_lower": protected,
        "reversed_at": upper,
        "repeated_word": winning_word,
        "reversed_upper": cost,
        "open_integers": upper - supported - 1,
        "common_corner": None if certificate is None else digest(certificate),
        "precision": gap * PPM,
    }
