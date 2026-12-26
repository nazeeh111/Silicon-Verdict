"""Verify the distinct 82% pair and its matched comparison, without pooling repeats."""

from ..density78.audit import main
from . import delivery

PIN = {
    "run": "51949704677",
    "commit": "99d8cde5cf0350c2439dfe11c511d54ff9145fba",
    "manifest_sha256": "6af7285da38a80bda86699cd8ebf3f461b65f78523645d2a2fb78af3bd92dca6",
}
SOURCE = "4502288746507dfd450f788f5ec4141fe8b6f20a"

if __name__ == "__main__":
    main(delivery, PIN, SOURCE)
