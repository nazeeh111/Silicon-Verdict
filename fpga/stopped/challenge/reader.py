"""Read the captured UART bytes without the command generator or the RTL.

Each received SEAL returns a single 16-byte snapshot. The two internal scans
are a hardware control. An ARM acknowledgement has no arithmetic payload.
"""

from collections import Counter

NAMES = ("direct", "signed", "binary", "skew")
IDENTIFIERS = {"four": 0xC4, "exchange4": 0xC5}
ASSIGNMENT = {
    "four": (0, 1, 1, 0, 2, 3, 3, 2),
    "exchange4": (1, 0, 0, 1, 3, 2, 2, 3),
}
MASKS = bytes.fromhex("0f 03 03 0c 05 0a 06 09 0c")
CTRL = {
    1: (205, 207, 5, 129, 253, 50),
    2: (205, 2, 11, 64, 2, 50),
    3: (205, 207, 23, 160, 253, 50),
}
BURSTS = (1, 2, 3, 2)
STRIDE = 8 + 29
FRAMES = 288


def check(ok, fault):
    if not ok:
        raise ValueError(fault)


def parity(body):
    """CRC-8/SMBUS on the unprotected bytes."""
    n = 0
    for x in body:
        n ^= x
        for _ in range(8):
            n = (n << 1) ^ (0x107 if n & 0x80 else 0)
    return n


def capture(assignment, mask, edges):
    # Closed-form composition of the recurrence over one to three steps.
    a = (2 * 25**edges + 21 * 205 * ((25**edges - 1) // 24)) % 256
    ctrl = CTRL[edges]
    return bytes(
        [
            *ctrl,
            *[a if mask >> j & 1 else 2 for j in ASSIGNMENT[assignment]],
            ctrl[1],
            159 + (1 << edges),
        ]
    )


def transport(raw, controller):
    """Check all orders, echoes, witnesses and zero acknowledgements first."""
    check(controller in IDENTIFIERS, "controller")
    check(type(raw) is bytes and len(raw) == STRIDE * FRAMES, "frame count")
    phase = edges = since_reset = token = stamp = 0
    states = []
    for ordinal in range(FRAMES):
        tag, i = divmod(ordinal, 8)
        op, sealed = divmod(i, 2)
        slot, exposure = divmod(tag, 4)
        command, value, count = (
            (0, 0, 1),
            (31, 2, 1),
            (48, 0, 1),
            (32 + MASKS[slot], 205, BURSTS[exposure]),
        )[op]
        line = raw[ordinal * STRIDE : (ordinal + 1) * STRIDE]
        send, received = line[:8], line[8:]
        check(
            send[:-1]
            == bytes(
                [
                    0xB6 + sealed,
                    IDENTIFIERS[controller],
                    tag,
                    command,
                    value,
                    count,
                    211,
                ]
            )
            and not parity(send),
            f"request {ordinal + 1}",
        )
        check(
            not parity(received) and received[:7] == b"\x6b" + send[:6],
            f"response {ordinal + 1}",
        )
        p0, t0 = phase, (1 << since_reset) - 1 + 128 * token
        if sealed:
            for _ in range(count):
                phase = ((phase * 2) & 255) | (phase < 128)
            edges += count
            since_reset = 0 if command == 0 else since_reset + count
            token = 1 - token
            stamp = (1 << count) - 1
        t1 = (1 << since_reset) - 1 + 128 * token
        check(
            received[7:12]
            == bytes([p0, phase, t0, t1, (80 if sealed else 160) + stamp]),
            f"edge witnesses {ordinal + 1}",
        )
        fields = received[12:28]
        if sealed:
            states.append(fields)
        else:
            check(fields == bytes(16), "acknowledgement payload")
    check(len(states) == 144 and edges == 180, "coverage")
    return states


def infer(states):
    """Only the last capture of each partial mask participates."""
    words = {
        bytes(28 if mask >> j & 1 else 2 for mask in MASKS[1:]): j for j in range(4)
    }
    observed = []
    for lane in range(6, 14):
        code = bytes(states[16 * m + 15][lane] for m in range(1, 9))
        check(code in words, "unrecognized enable response")
        observed.append(words[code])
    check(Counter(observed) == {j: 2 for j in range(4)}, "duplicate count")
    return tuple(observed)


def analyze(raw, controller):
    """Accept only exact matches. A coherent other bank is a rejection."""
    states = transport(raw, controller)
    labels = infer(states)
    modes = [k for k, vec in ASSIGNMENT.items() if vec == labels]
    check(len(modes) == 1, "unsupported effective assignment")
    effective = modes[0]
    reads, changes = [], {}
    for tag in range(36):
        start = tag * 4
        reset, loaded, armed, actual = states[start : start + 4]
        check(reset == bytes(15) + b"\xa0", "uncleared state")
        check(loaded == bytes([2] * 15 + [168]), "bad preload")
        check(armed == bytes([2] * 15 + [160]), "arming")
        mask, n = MASKS[tag // 4], BURSTS[tag % 4]
        check(actual == capture(effective, mask, n), "uncorroborated inference")
        declared = capture(controller, mask, n)
        diff = [i for i in range(16) if actual[i] != declared[i]]
        if diff:
            changes[str(8 * (tag + 1))] = diff
        reads.extend((armed, actual))
    cut = b"".join(reads)
    check(len(cut) == 1152, "wrong retained volume")
    return {
        "effective": effective,
        "roles": [NAMES[i] for i in labels],
        "assignment_agrees": not changes,
        "first_difference": int(next(iter(changes))) if changes else None,
        "changed_snapshots": len(changes),
        "changed_payload_bytes": sum(map(len, changes.values())),
        "frames_with_changed_lanes": changes,
        "arm_acknowledgements": 144,
        "captured_snapshots": 144,
        "bank_edges": 180,
        "comparable_bytes": 1152,
    }, cut


def compare_scans(cut, scans):
    """Compare one transmitted state to both independent read positions."""
    check(
        type(scans) is bytes
        and type(cut) is bytes
        and len(scans) == 2304
        and len(cut) == 1152,
        "incomplete scan pair",
    )
    for i in range(72):
        tx = cut[i * 16 : (i + 1) * 16]
        j = i * 32
        check(tx == scans[j : j + 16] == scans[j + 16 : j + 32], "snapshot mismatch")
