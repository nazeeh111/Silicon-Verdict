"""Matched mapping budgets on the unused coefficient frame."""


def load_tests(loader, tests, pattern):
    """Give the sealed script suite the same imports as a direct invocation."""
    import sys
    from pathlib import Path

    here = Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    tests.addTests(loader.discover(str(here), pattern=pattern or "test*.py"))
    return tests
