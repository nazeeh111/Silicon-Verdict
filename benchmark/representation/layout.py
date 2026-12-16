"""Use the frozen placement code with the SPEF checker's own digest helper.

Every execution here is a diagnostic reproduction, never an additional member
of the original cohort or a replacement for the first trial.
"""

import argparse

import recovery as audit


def main(phase):
    run = audit.run
    audit.attempts()
    book = run.full()
    with run.register(book) as jobs, audit.reader():
        run.execute(book, jobs, phase)
    print("Diagnostic reproduction only. The original run remains failed.", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=audit.STAGES)
    main(cli.parse_args().phase)
