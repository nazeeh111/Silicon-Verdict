"use strict";
const PairLab = (() => {
  const hex = (v) => v.toString(16).padStart(2, "0").toUpperCase();
  const imageNames = ["four", "exchange4"];
  const title = (k) => (k === "four" ? "Original" : "Exchanged");
  const check = (v) => {
    if (!v) throw Error("Unsupported input or incomplete recording.");
  };
  function integer(n, lo, hi) {
    check(Number.isInteger(n) && n >= lo && n <= hi);
    return n;
  }
  function pair(left, right) {
    integer(left, 1, 40);
    integer(right, left + 1, 41);
    return 43 + ((left - 1) * (82 - left)) / 2 + right - left - 1;
  }
  function decode(file, col, addr) {
    return file[col * 65536 + addr];
  }
  function response(img, raw, j, addr) {
    integer(j, 0, 862);
    integer(addr, 0, 65535);
    check(j !== 42);
    const r = img.map[j];
    check(raw.length === img.columns * 65536 && r.length === 12);
    return r.slice(2).map((k) => decode(raw, k, addr));
  }
  function expected(addr) {
    return (21 * (addr % 256) + 25 * (addr >> 8)) & 255;
  }
  function sample(img, raw, index, a, q, arm) {
    integer(index, 43, 862);
    integer(a, 0, 255);
    integer(q, 0, 255);
    check(["healthy", "first", "second", "both"].includes(arm));
    const [left, right] = img.map[index];
    check(pair(left, right) === index);
    const active = { healthy: 0, first: left, second: right, both: index }[arm];
    const address = q * 256 + a,
      gold = expected(address),
      bytes = response(img, raw, active, address);
    const arithmetic = bytes.slice(0, 8),
      unanimous = arithmetic.every((v) => v === bytes[0]);
    const wrong = arithmetic.filter((v) => v !== gold).length;
    const echoes = bytes[8] === a && bytes[9] === 255 - a;
    const missed = unanimous && !!wrong && echoes;
    const cancelled =
      arm === "both" &&
      !wrong &&
      [left, right].every((j) =>
        response(img, raw, j, address)
          .slice(0, 8)
          .some((v) => v !== gold),
      );
    return {
      address,
      left,
      right,
      a,
      q,
      index,
      active,
      arm,
      gold,
      bytes,
      arithmetic,
      unanimous,
      wrong,
      echoes,
      missed,
      cancelled,
    };
  }
  function readClass(img, j) {
    const members = img.codes.find((row) => row.includes(j));
    check(members);
    return members;
  }
  function program(plans, key, n) {
    integer(n, 1, 32768);
    check(["detect", "diagnose"].includes(key));
    return Array.from(
      { length: n },
      (_, i) => 128 * (i >> 6) + plans[i < 64 ? key : "repeat"][i % 64],
    );
  }
  function costs(key, n) {
    integer(n, 1, 32768);
    check(["detect", "diagnose"].includes(key));
    const early = key === "detect";
    const d = n < 8 ? Number(n >= (early ? 6 : 5)) : Math.floor(n / 4);
    return {
      detected: n >= (early ? 3 : 4),
      distance: d,
      losses: d ? d - 1 : null,
      bad: d ? Math.floor((d - 1) / 2) : null,
    };
  }
  function download(plans, key, n) {
    const rows = ["index,address,a,q,detect,diagnostic_distance"];
    program(plans, key, n).forEach((i, j) => {
      const c = costs(key, j + 1);
      rows.push(
        [j + 1, i, i & 255, i >> 8, Number(c.detected), c.distance].join(","),
      );
    });
    return rows.join("\n") + "\n";
  }
  function book(img, raw, probes) {
    return img.codes.map((group) => {
      const words = probes.map((addr) =>
        response(img, raw, group[0], addr).slice(0, 8).map(hex).join(""),
      );
      return { id: group[0], members: group, words };
    });
  }
  function mismatch(a, b) {
    check(a.length === b.length);
    return a.reduce((n, w, i) => n + Number(w !== null && w !== b[i]), 0);
  }
  function nearest(codes, j) {
    const own = codes.find((c) => c.members.includes(j));
    check(own);
    let distance = Infinity,
      rival;
    for (const alt of codes) {
      if (alt.id === own.id) continue;
      const h = mismatch(own.words, alt.words);
      if (h < distance) {
        distance = h;
        rival = alt;
      }
    }
    const positions = own.words.flatMap((v, i) =>
      rival.words[i] === v ? [] : [i],
    );
    return { own, rival, positions, distance };
  }
  function challenge(codes, start, mutations) {
    const { own, rival, positions, distance } = nearest(codes, start);
    check(own.words.length === 12 && mutations.length === 12);
    const seen = own.words.map((v, i) => {
      const t = mutations[i];
      check(["ok", "lost", "swap"].includes(t));
      check(t !== "swap" || positions.includes(i));
      return t === "ok" ? v : t === "lost" ? null : rival.words[i];
    });
    const s = seen.filter((x) => x === null).length;
    const changed = mismatch(seen, own.words);
    const candidates = codes.filter((c) => s + 2 * mismatch(seen, c.words) < 3);
    check(candidates.length <= 1);
    const picked = candidates.length ? candidates[0] : null;
    return {
      own,
      rival,
      positions,
      distance,
      seen,
      changed,
      s,
      picked,
      guarantee: s + 2 * changed < 3,
    };
  }
  function statusWord(v) {
    return v.missed
      ? "Both echoes pass. All eight answers are wrong."
      : v.cancelled
        ? "The two changes cancel in the arithmetic."
        : !v.wrong
          ? "The eight answers match the reference."
          : v.unanimous
            ? "The answers agree. An echo reveals the fault."
            : "The arithmetic outputs disagree.";
  }
  return {
    pair,
    expected,
    hex,
    sample,
    response,
    program,
    costs,
    title,
    imageNames,
    download,
    readClass,
    book,
    nearest,
    challenge,
    statusWord,
  };
})();
if (typeof module !== "undefined" && module.exports) module.exports = PairLab;
