"use strict";
// Match the compact export before rendering or reusing any value.
globalThis.SV_probes = (() => {
  const expectedDigest =
    "2593562afffe71286b63d4a9b3b8784ecc8918be63ff7fe1811500175a2c3b2f";
  const names = ["direct", "signed", "binary", "skew"];
  const layouts = ["four", "exchange4"];
  const rules = ["conservative", "nominal", "fitted"];
  const expectedBits = (n) => n.toString(2).padStart(8, "0");
  function need(x) {
    if (!x) throw Error("Inconsistent probe data");
  }
  async function validate(db) {
    const h = await globalThis.crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(JSON.stringify(db)),
    );
    need(
      Array.from(new Uint8Array(h), (n) =>
        n.toString(16).padStart(2, "0"),
      ).join("") === expectedDigest,
    );
    need(
      db.schema === 1 &&
        db.physical === false &&
        db.approved === false &&
        db.training === false &&
        db.evidence === "ngspice",
    );
    need(db.captures.length === 50 && db.paths.length === 3);
    return expectedDigest;
  }
  function decode(db, entry) {
    const expected = expectedBits(
      (546 * entry.word + 625 * entry.initial) & 255,
    );
    need(expectedBits(entry.expected) === expected);
    return entry.lanes.map(([base, fine], j) => {
      const bits = [...base].map((c, i) => (c === fine[i] ? c : "?")).join("");
      const changed = [],
        unknown = [];
      [...bits].forEach((digit, i) => {
        if (digit === "?") unknown.push(7 - i);
        else if (digit !== expected[i]) changed.push(7 - i);
      });
      const bit = unknown.includes(entry.bit)
        ? null
        : !changed.includes(entry.bit);
      const byte = unknown.length ? null : changed.length === 0;
      return {
        lane: j + 6,
        method: db.methods[entry.layout][j],
        expected,
        base,
        fine,
        bits,
        bit,
        byte,
        changed,
        unknown,
        predictions: Object.fromEntries(
          rules.map((rule) => [
            rule,
            entry.period * 1000 >= entry.thresholds[rule][j],
          ]),
        ),
      };
    });
  }
  function slowerCopy(db, mode, draw) {
    return Object.fromEntries(
      names.map((m) => {
        const site = db.methods[mode].flatMap((method, i) =>
          method === m ? [draw.limits[i]] : [],
        );
        need(site.length === 2);
        return [m, [0, 1].map((j) => Math.max(site[0][j], site[1][j]))];
      }),
    );
  }
  function evaluate(db, arm, card, i, rule) {
    const a = db.paths.find((g) => g.arm === arm);
    const both = layouts.map((mode) => {
      const panel = a.layouts[mode];
      const draw = panel.draws[card][i];
      const bounds = slowerCopy(db, mode, draw);
      let pick = rule;
      if (rule === "pair_only") pick = mode === "four" ? "skew" : "binary";
      if (["propagation_fs", "setup_period_fs"].includes(rule)) {
        const s = panel.predictions[rule];
        const winners = names.filter(
          (n) => s[n] === Math.min(...Object.values(s)),
        );
        need(winners.length === 1);
        pick = winners[0];
      }
      need(names.includes(pick));
      const rivals = names.filter((n) => n !== pick);
      const excess = [0, 1].map((j) =>
        Math.max(
          0,
          bounds[pick][j] - Math.min(...rivals.map((n) => bounds[n][1 - j])),
        ),
      );
      const best = names.filter((n) =>
        names.every((k) => k === n || bounds[n][0] <= bounds[k][1]),
      );
      const gap = [0, 1].map((j) => bounds.binary[j] - bounds.skew[1 - j]);
      return {
        mode,
        pick,
        excess,
        bounds,
        best,
        gap,
        seed: draw.seed,
        lanes: draw.limits,
        run: panel.run,
        archive: panel.archive,
        predictions: panel.predictions,
      };
    });
    need(both[0].seed === both[1].seed);
    const excess = [0, 1].map((j) => both[0].excess[j] + both[1].excess[j]);
    return {
      arm,
      card,
      index: i,
      rule,
      probe: a.id,
      seed: both[0].seed,
      both,
      excess,
    };
  }
  function summary(db) {
    const held = db.captures
      .filter((e) => ["low", "middle", "high"].includes(e.trial))
      .map((e) => ({ ...e, view: decode(db, e) }));
    const all = held.flatMap((e) => e.view);
    const correct = all.filter((l) => l.bit === true);
    const misleading = correct.filter((l) => l.byte === false);
    const scores = rules.map((rule) => {
      const loss = { bit: 0, byte: 0 };
      const errors = { bit: [0, 0], byte: [0, 0] };
      const choices = [];
      for (const layout of layouts) {
        const records = held.filter(
          (e) => e.layout === layout && e.id !== "w00061-3",
        );
        need(records.length === 12);
        const pick = records[0].choice[rule];
        choices.push(pick);
        need(records.every((e) => e.choice[rule] === pick));
        for (const outcome of ["bit", "byte"]) {
          for (const v of records.flatMap((e) => e.view)) {
            const wrong = v[outcome] !== v.predictions[rule];
            if (wrong && v[outcome] !== null) errors[outcome][0]++;
            if (wrong) errors[outcome][1]++;
          }
          const tally = names.map(
            (n) =>
              records.filter((e) => {
                const row = e.view.filter((v) => v.method === n);
                if (row.some((v) => v[outcome] === false)) return true;
                need(row.length === 2 && row.every((v) => v[outcome] === true));
                return false;
              }).length,
          );
          loss[outcome] += tally[names.indexOf(pick)] - Math.min(...tally);
        }
      }
      return { rule, choices, loss, errors };
    });
    return {
      total: all.length,
      correct: correct.length,
      misleading: misleading.length,
      scores,
    };
  }
  return { names, layouts, rules, decode, evaluate, validate, summary };
})();
