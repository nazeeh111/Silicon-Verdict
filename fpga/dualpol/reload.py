"""Decode the actual routed bus file and replay its three resets and preloads."""

from manufacturing.records import digest, require

from . import endpoints, truth


def cycle(net, state, reset_n, address, payload):
    read = truth.evaluate(net, state, reset_n=reset_n, command=address, payload=payload)
    result = {}
    for j, n in net.state.items():
        enabled = read(n + "/RESET_B")
        require(enabled in (0, 1), "indeterminate reset")
        result[j] = read(n + "/D") if enabled else 0
    return result


def decode(line, index, expected):
    i, length, word, bank = line.split()
    data = bytes.fromhex(word)
    require(
        int(i) == index
        and len(data) == 2 * int(length)
        and 15 <= int(length) <= 19
        and bank == expected,
        "bad endpoint program",
    )
    require(data[-8:] == b"\xc1\xad" * 4, "all four launch bytes must be AD")
    return tuple(zip(data[::2], data[1::2], strict=True))


def trials(mode):
    for j, (_, shots) in enumerate(endpoints.schedule(mode)):
        yield from enumerate(shots, start=7 + 5 * j)
        a, x, y, c, m = shots[0]
        yield 2409 + j, (a, x, y, c, m | 64)


def verify(mode, net, data, program):
    require(data["input_sha256"] == digest(program), "different bus file")
    lines = program.decode("ascii").splitlines()
    active = {p[k] for p in data["paths"] for k in ("active", "held")}
    shots = dict(trials(mode))
    require(
        len(lines) == 2415 and active == set(shots) and len(shots) == 36,
        "probe identity",
    )
    state = {j: truth.X for j in net.state}
    for _ in range(3):
        state = cycle(net, state, 0, 0, 0)
    require(len(state) == 142 and not any(state.values()), "incomplete reset")
    # Each independent trial starts with the same three reset cycles.
    # A shared prefix is deterministic, so replay it once per layout.
    prefixes = {(): state}
    changed = set()
    samples = []
    for index, args in sorted(shots.items()):
        words = decode(lines[index], index, data["banks"][index])
        prefix = ()
        for address, payload in words[:-4]:
            nxt = (*prefix, (address, payload))
            if nxt not in prefixes:
                prefixes[nxt] = cycle(net, prefixes[prefix], 1, address, payload)
            prefix = nxt
        prior = prefixes[prefix]
        require(prior == truth.launch(*args), "incorrect pre-launch contents")
        _, actual = truth.first_edge(net, prior)
        changed.update(j for j in actual if actual[j] != prior[j])
        samples.append(bytes(s[k] for s in (prior, actual) for k in sorted(s)))
    require(changed == {288, 289, 330, 331}, "launching register population")
    return {
        "trials": len(samples),
        "registers": len(state),
        "switching": sorted(changed),
        "state_sha256": digest(b"".join(samples)),
    }
