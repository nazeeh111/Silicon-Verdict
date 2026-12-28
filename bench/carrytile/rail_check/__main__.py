"""Rehearse both E pretests in memory. No adapter, capture files or hardware."""

import json

from .. import selector
from .check import rehearse

if __name__ == "__main__":
    print(json.dumps([rehearse(mode) for mode in selector.MODES], indent=2))
