"""Use the frozen 420 nm search results, including both winning copies."""

from ..density78 import process_check as common
from . import delivery

SOURCE = "4502288746507dfd450f788f5ec4141fe8b6f20a"
PINS = {
    "carrybase": {
        "run": "51949718061",
        "commit": "c84acbd50cf6ceaf2d67974eb2294874397396a8",
        "manifest_sha256": "e98704c281cd385e319616aa54182effed29e3c2c82367b174ffc3c610387f96",
    },
    "carryflipbase": {
        "run": "51949731546",
        "commit": "5e45bad78035146e1c4672db6d668649f5191feb",
        "manifest_sha256": "222d484be2b0bee09826ebc28abff274fa5898e6bd83df0f9a33ac2cf0d254db",
    },
}


def read(mode):
    a, doc, sel = common.load(delivery, mode, PINS[mode], SOURCE)
    common.validate(doc, sel, delivery, mode)
    return a, doc, sel


if __name__ == "__main__":
    common.main(delivery, PINS, SOURCE)
