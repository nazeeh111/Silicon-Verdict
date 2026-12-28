"""Retry transient transport errors while preserving the frozen library verifier."""

from http.client import IncompleteRead, RemoteDisconnected
from time import sleep
from urllib.error import HTTPError, URLError

from characterization import library

DELAYS = (2, 5, 12)
TRANSIENT = {408, 429, 500, 502, 503, 504}
INTERRUPTED = (TimeoutError, ConnectionResetError, IncompleteRead, RemoteDisconnected)


def prime():
    for attempt in range(len(DELAYS) + 1):
        try:
            # Re-enter the pinned reader. It checks all prior bytes before
            # fetching the next missing file, and writes only after hashing.
            library.verify(fetch=True)
            return
        except HTTPError as exc:
            if exc.code not in TRANSIENT or attempt == len(DELAYS):
                raise
            hint = exc.headers.get("Retry-After") if exc.headers else None
            if hint is not None and (not hint.isdecimal() or int(hint) > 60):
                raise
            wait = max(DELAYS[attempt], int(hint or 0))
            exc.close()
        except (URLError, *INTERRUPTED) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            if not isinstance(reason, INTERRUPTED) or attempt == len(DELAYS):
                raise
            wait = DELAYS[attempt]
        print(
            f"Transient library download failure. Recheck in {wait} seconds.",
            flush=True,
        )
        sleep(wait)


if __name__ == "__main__":
    prime()
