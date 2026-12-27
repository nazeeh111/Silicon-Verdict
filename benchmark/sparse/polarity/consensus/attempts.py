"""Admit the earliest verified side per source and reject competing outcomes."""

from ...program import canonical, need, sha


def reconcile(jobs, attempts):
    """Each attempt supplies verified side records, never estimated replacements.

    A known preflight stop has an empty inventory. Missing provenance (None)
    is fatal. A captured side includes its flags even if it disqualifies the
    menu. Complete downstream replays must preserve the first normalized side.
    """
    keys = {(j, side) for j in jobs for side in ("left", "right")}
    first, owner = {}, {}
    previous = (0, 0)
    for run, attempt, observations in attempts:
        token = (int(run), int(attempt))
        need(min(token) > 0 and token > previous, "duplicate or out-of-order attempt")
        previous = token
        need(observations is not None, "unrecoverable attempt")
        need(observations.keys() <= keys, "unexpected observation")
        for key, row in observations.items():
            need(
                set(row["views"]) == {"tt", "ss", "ff"}
                and row["proof"] is True
                and isinstance(row["issues"], list),
                "invalid side record",
            )
            digest = sha(canonical(row))
            need(first.setdefault(key, digest) == digest, "conflicting verified side")
            owner.setdefault(key, token)
    need(first.keys() == keys and bool(keys), "incomplete placement coverage")
    return owner
