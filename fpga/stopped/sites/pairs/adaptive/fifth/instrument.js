"use strict";
// Offline arithmetic and serial data access. These functions have no
// dependency on browser state, uploaded files, board I/O or network access.
const makeInstrument = (data) => {
  const unpack = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  const need = (ok, reason) => {
    if (!ok) throw new Error(reason);
  };
  const byte = (n) => n.toString(16).toUpperCase().padStart(2, "0");
  const hex = (a) => Array.from(a, byte).join("");
  const same = (a, b) => a.length === b.length && a.every((v, k) => b[k] === v);
  const codes = unpack(data.codes);
  const masks = unpack(data.dictionary);
  const modes = ["four", "exchange4"];
  const bookNames = ["original", "exchanged", "remap", "remap_exchange"];
  const wires = Object.fromEntries(modes.map((m) => [m, unpack(data.captures[m])]));
  const slow = Object.fromEntries(modes.map((m) => [m, unpack(data.slow[m])]));
  const books = Object.fromEntries(bookNames.map((m) => [m, unpack(data.books[m].base64)]));
  const integer = (v, n) => Number.isInteger(v) && v >= 0 && v < n;
  const flips = (a, b) => Array.from(a, (v, j) => v ^ b[j]);
  const extract = (arr, i, n) => arr.subarray(i * n, (i + 1) * n);

  function read(x) {
    need(integer(x, 65536), "Input must be between 0 and 65535.");
    const a = x & 255,
      q = x >>> 8;
    const y = (21 * a + 25 * q) & 255;
    const clean = [y, y, y, y, y, y, y, y, a, a ^ 255];
    const mask = extract(masks, codes[x], 30);
    need(mask.length === 30, "Incomplete response.");
    const rows = data.cases.map((_, j) => flips(clean, extract(mask, j, 10)));
    const exposed = rows.map((row) => row.slice(0, 8).some((v) => v !== y));
    return { x, a, q, y, clean, rows, exposed, count: exposed.filter(Boolean).length };
  }

  function crc(frame) {
    let c = 0;
    for (const v of frame) {
      c ^= v;
      for (let bit = 0; bit < 8; bit++) c = (c << 1) ^ (c & 128 ? 263 : 0);
    }
    return c;
  }

  const width = [1, 1, 2, 3, 2];
  function replies(i, x, stage = 0) {
    const probe = data.steps.indexOf(x);
    need(integer(i, 3) && probe !== -1, "No serial capture at this input.");
    need(integer(stage, width.length), "Unknown capture stage.");
    const { mode, slot } = data.cases[i];
    const wire = stage ? slow[mode] : wires[mode];
    const ordinal = stage ? 4 * probe + stage - 1 : probe;
    const span = stage ? 20 : 5;
    const base = extract(wire, ordinal, 296);
    const test = extract(wire, span * slot + ordinal, 296);
    need(base.length === 296 && test.length === 296, "Damaged serial record.");
    return Array.from({ length: 8 }, (_, j) => {
      const line = extract(test, j, 37),
        clean = extract(base, j, 37);
      const tx = line.slice(0, 8),
        rx = line.slice(8);
      const differences = flips(line, clean).flatMap((v, n) => (v ? [n] : []));
      const ok =
        tx[2] === ordinal &&
        tx[5] === (j < 6 ? 1 : width[stage]) &&
        crc(tx) === 0 &&
        crc(rx) === 0 &&
        crc(clean.slice(0, 8)) === 0 &&
        crc(clean.slice(8)) === 0;
      return { tx, rx, clean, differences, ok, seal: !!(j % 2) };
    });
  }
  function firstStop(i) {
    for (const [probe, x] of data.steps.entries()) {
      for (let stage = 1; stage <= 3; stage++) {
        const frames = replies(i, x, stage);
        if (frames.some((f) => f.differences.length))
          return { x, stage, ordinal: 4 * probe + stage };
      }
    }
    return null;
  }

  function coverage(image, by, limit) {
    need(
      integer(by, 2) && integer(limit - 1, 5) && (image === "both" || modes.includes(image)),
      "Invalid budget.",
    );
    const chosen = image === "both" ? modes : [image];
    function entry(key, k) {
      const values = chosen.map((m) => data.coverage[m][key][k - 1][by]);
      const [unique, tied, missing, cost, open] = values.reduce(
        (a, b) => b.map((v, j) => a[j] + v),
        [0, 0, 0, 0, 0],
      );
      return { key, limit: k, unique, tied, missing, cost, open, n: unique + tied + missing };
    }
    const rows = ["joint", "healthy", "greedy", "short", "order", "protected"].map((key) =>
      entry(key, limit),
    );
    return { rows, extended: entry("protected", 8) };
  }

  const cache = Object.fromEntries(bookNames.map((name) => [name, []]));
  function code(name, k) {
    const base = books[name];
    need(bookNames.includes(name) && integer(k, data.books[name].groups.length), "Missing class.");
    if (!cache[name][k]) {
      const words = extract(base, k, 96);
      cache[name][k] = Object.freeze(
        Array.from({ length: 12 }, (_, i) => hex(extract(words, i, 8))),
      );
    }
    return cache[name][k];
  }

  function decode(name, observed) {
    const n = observed.length,
      erased = observed.filter((v) => v === null).length;
    need(bookNames.includes(name) && [3, 6, 8, 12].includes(n), "Wrong stop.");
    need(
      observed.every((v) => v === null || /^[0-9A-F]{16}$/.test(v)) && erased <= Number(n === 8),
      "Unsupported channel.",
    );
    const compatible = [];
    let nearest = 13;
    const book = data.books[name];
    for (let k = 0; k < book.groups.length; k++) {
      const ref = code(name, k);
      const d = observed.reduce((s, v, i) => s + Number(v !== null && v !== ref[i]), 0);
      if (d < nearest) nearest = d;
      if (d <= Number(n === 12)) compatible.push(k);
    }
    const answer = compatible.length === 1 ? compatible[0] : null;
    return { answer, nearest, compatible };
  }

  function demonstrate(name, k, scenario, where) {
    const n = { detect: 3, clean: 6, loss: 8, wrong: 12, double: 12 }[scenario];
    need(n && integer(where, n), "Select a valid position.");
    const book = data.books[name];
    if (scenario === "double") k = book.stress.true;
    const reference = code(name, k).slice(0, n);
    const observed = reference.slice();
    if (scenario === "loss") observed[where] = null;
    if (scenario === "wrong") {
      let other = null;
      for (let j = 0; j < book.groups.length; j++) {
        const alt = code(name, j)[where];
        if (alt !== reference[where]) {
          other = alt;
          break;
        }
      }
      observed[where] =
        other || byte(parseInt(reference[where].slice(0, 2), 16) ^ 1) + reference[where].slice(2);
    }
    if (scenario === "double") {
      const wrong = code(name, book.stress.false_class);
      for (const j of book.stress.changed_steps) observed[j - 1] = wrong[j - 1];
    }
    return { name, k, scenario, reference, observed, ...decode(name, observed) };
  }

  function verify() {
    need(
      codes.length === 65536 && masks.length % 30 === 0 && data.cases.length === 3,
      "Incomplete inputs.",
    );
    need(data.steps.join(",") === "79,57,107,28,266", "Unregistered probes.");
    for (const [i, x] of data.steps.entries()) {
      const result = read(x);
      need(result.count === (i === 4 ? 3 : 0), "Unexpected exposure.");
      for (const j of [0, 1, 2]) {
        const frames = replies(j, x);
        need(
          frames.every((f) => f.ok) && frames.slice(0, 7).every((f) => !f.differences.length),
          "Damaged serial frame.",
        );
        const last = frames[7].rx.slice(12, 28);
        need(
          same([...last.slice(6, 14), last[0], last[5]], result.rows[j]),
          "Serial/sweep disagreement.",
        );
        for (let stage = 1; stage <= 4; stage++) {
          const trials = replies(j, x, stage);
          need(
            trials.every((f) => f.ok) &&
              trials.slice(0, 7).every((f) => !f.differences.length) &&
              trials[7].differences.every((p) => p >= 20),
            "Damaged slow trial.",
          );
          const end = trials[7].rx.slice(12, 28);
          if (stage === 1) need(same(last, end), "One-edge payload mismatch.");
          if (stage === 4)
            need(same(replies(j, x, 2)[7].rx.slice(12, 28), end), "Repeat payload mismatch.");
        }
      }
    }
    for (const mode of modes) {
      need(slow[mode].length === 4 * wires[mode].length, "Incomplete slow stream.");
    }
    for (const name of bookNames) {
      const book = data.books[name];
      need(
        books[name].length === 96 * book.groups.length && book.groups[0][0].every((v) => v === 0),
        "Incomplete dictionary.",
      );
    }
    return true;
  }
  verify();
  return {
    data,
    modes,
    bookNames,
    read,
    byte,
    hex,
    crc,
    replies,
    firstStop,
    width,
    coverage,
    code,
    decode,
    demonstrate,
  };
};
if (typeof module !== "undefined" && module.exports) module.exports = makeInstrument;
