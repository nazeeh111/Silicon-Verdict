// Check the pin responses again, including the arithmetic and counter sequence.
"use strict";
((root) => {
  const hex = (x) => x.toString(16).padStart(2, "0").toUpperCase();
  function assert(ok) {
    if (!ok) throw new Error("Invalid simulation record");
  }
  function bytes(s, length) {
    assert(
      typeof s === "string" && s.length === length * 2 && /^[0-9a-f]+$/.test(s),
    );
    const row = s.match(/../g).map((b) => parseInt(b, 16));
    let r = 0;
    for (const v of row) {
      r ^= v;
      for (let i = 0; i < 8; i++) r = ((r << 1) ^ (r & 128 ? 7 : 0)) & 255;
    }
    assert(r === 0);
    return row;
  }
  function advance(phase, n) {
    for (let i = 0; i < n; i++)
      phase = ((phase << 1) & 255) | (phase < 128 ? 1 : 0);
    return phase;
  }
  function next(bank, a) {
    const old = bank.slice(),
      rev = old[3];
    return [
      a,
      old[1] ^ a,
      ((old[2] << 1) & 255) | (old[2] < 128 ? 1 : 0),
      (rev >> 1) | (rev & 1 ? 0 : 128),
      old[4] ^ 255,
      255 - a,
      ...old.slice(6, 14).map((v) => (21 * a + 25 * v) & 255),
      old[14] ^ a,
      160 + (((old[15] << 1) | 1) & 7),
    ];
  }
  function trial(book, layout, key) {
    assert(
      book.physical === false && book.evidence === "decoded_image_simulation",
    );
    const chip = book.layouts[layout],
      test = chip.trials[key];
    const tag = key === "uart-6" ? 6 : 40;
    const layoutID = layout === "four" ? 196 : 197;
    const expected = [
      [0, 0],
      [31, test.start],
    ];
    if (test.slot !== 255) expected.push([16 + test.slot, test.value]);
    expected.push([48, 0], [47, test.a]);
    assert(
      test.steps.length === expected.length &&
        test.mask === 15 &&
        test.edges === 2,
    );
    // The second recorded sequence starts immediately after the first.
    let phase = tag === 6 ? 0 : 31,
      count = tag === 6 ? 0 : 15,
      mark = tag === 6 ? 0 : 3,
      token = 0;
    let values = null;
    return test.steps.map((step, i) => {
      const prior = values;
      const [cmd, operand] = expected[i],
        n = cmd === 47 ? 2 : 1;
      assert(step.command === cmd && step.count === n);
      const from = phase,
        before = count,
        prevMark = mark,
        prevToken = token;
      phase = advance(phase, n);
      token ^= 128;
      mark = (1 << n) - 1;
      count = cmd === 0 ? 0 : ((count + 1) << n) - 1;
      if (cmd === 0) values = [...Array(15).fill(0), 160];
      else if (cmd === 31) values = [...Array(15).fill(operand), 168];
      else if (cmd === 48) values = [...prior.slice(0, 15), 160];
      else if (cmd === 47) values = next(next(prior, test.a), test.a);
      else {
        values = prior.slice();
        values[cmd - 16] = operand;
      }
      for (const [pair, isSeal] of [
        [step.arm, false],
        [step.seal, true],
      ]) {
        const tx = bytes(pair[0], 8),
          rx = bytes(pair[1], 29);
        const req = [isSeal ? 183 : 182, layoutID, tag, cmd, operand, n, 211];
        assert(req.every((x, j) => tx[j] === x));
        const fields = [
          107,
          ...req.slice(0, 6),
          from,
          isSeal ? phase : from,
          before | prevToken,
          isSeal ? count | token : before | prevToken,
          isSeal ? 80 | mark : 160 | prevMark,
        ];
        assert(fields.every((x, j) => rx[j] === x));
        assert(
          rx.slice(12, 28).every((x, j) => x === (isSeal ? values[j] : 0)),
        );
      }
      return {
        values,
        prior,
        n,
        from,
        phase,
        mark,
        cmd,
        operand,
        token: token >> 7,
      };
    });
  }
  function fault(n) {
    assert([1, 17, 33].includes(n));
    const phase = advance(7, n);
    return {
      n,
      phase,
      oldPass: phase === 15,
      stamp: (1 << Math.min(4, n)) - 1,
      newPass: n === 1,
    };
  }
  root.BurstReader = { hex, bytes, trial, fault, next };
})(globalThis);
