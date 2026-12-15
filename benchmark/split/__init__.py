"""Second coefficient cohort. The first 32 pairs are training inputs only."""


def load_tests(loader, tests, pattern):
    """Discover the sealed script tests with their direct-invocation import path."""
    import sys
    from pathlib import Path

    here = Path(__file__).resolve().parent
    original = sys.path[:]
    try:
        sys.path.insert(0, str(here))
        tests.addTests(loader.discover(str(here), pattern=pattern or "test*.py"))
    finally:
        sys.path[:] = original
    return tests
