"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const { families, parse, compute, octet, hex, propagate, csv, bounds } =
    globalThis.marginModel;
  const num = (n) => n.toLocaleString("en-US");
  const pad = (n) => String(n).padStart(2, "0");
  const set = (id, value) => {
    $(id).textContent = value;
  };
  const make = (tag, cls, txt) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (txt !== undefined) el.textContent = txt;
    return el;
  };
  const columns = [],
    buttons = [];
  let [name, budget, row, byte] = parse(location.hash);
  let plan;
  const wording = {
    universal: "Every pair of changing positions, without a timing list",
    eight: "All 4,536 eligible comparisons on eight layouts",
    six: "All 3,411 eligible comparisons on the first six layouts. The other two still have 96 misses.",
  };
  function choose(i, focus = false) {
    row = i;
    byte = Math.min(3, Math.floor((row % 33) / 8));
    renderRow();
    if (focus) columns[i].focus();
  }
  for (const [f, title] of families.entries()) {
    const section = make("div", "byte-strip");
    section.append(make("div", "label", title));
    const line = make("div", "cells");
    for (let k = 0; k < 33; k++) {
      const i = 33 * f + k,
        button = make("button", "column");
      button.type = "button";
      button.dataset.row = i;
      button.addEventListener("click", () => choose(i));
      button.addEventListener("keydown", (e) => {
        const stride =
          getComputedStyle(line).gridTemplateColumns.split(" ").length;
        const move = {
          ArrowLeft: i - 1,
          ArrowRight: i + 1,
          ArrowUp: i - stride,
          ArrowDown: i + stride,
          Home: 33 * f,
          End: 33 * f + 32,
        };
        if (Object.hasOwn(move, e.key)) {
          e.preventDefault();
          const next = move[e.key];
          if (next >= 0 && next < 99) choose(next, true);
        }
      });
      for (let j = 3; j >= 0; j--) {
        const slot = make("i");
        slot.setAttribute("aria-hidden", "true");
        button.append(slot);
      }
      button.append(make("span", null, pad(k)));
      line.append(button);
      columns.push(button);
    }
    section.append(line);
    $("map").append(section);
  }
  for (let j = 0; j < 4; j++) {
    const b = make("button");
    b.type = "button";
    b.addEventListener("click", () => {
      byte = j;
      renderRow();
    });
    buttons.push(b);
    $("bytes").append(b);
  }
  function drawWords(w) {
    const root = $("words");
    root.replaceChildren();
    for (const [name, n] of [
      ["Stored Q", w.q],
      ["Answer", w.result],
    ]) {
      const line = make("div", "digits");
      const v = octet(n, byte);
      line.append(make("span", "digit-name", name));
      for (let b = 7; b >= 0; b--) {
        const el = make(
          "span",
          (w.changed >> b) & 1 ? "flip" : "same",
          (v >> b) & 1,
        );
        line.append(el);
      }
      line.append(make("span", "hex", hex(v).slice(-2)));
      root.append(line);
    }
  }
  function renderRow() {
    for (let i = 0; i < 99; i++) {
      columns[i].setAttribute("aria-pressed", i === row);
      columns[i].tabIndex = i === row ? 0 : -1;
    }
    const record = plan.rows[row],
      w = record.after[byte];
    const old = record.before[byte].n,
      k = row % 33;
    set("family", "Row " + pad(row) + " · " + families[Math.floor(row / 33)]);
    set(
      "rowName",
      k === 32 ? "The carry crosses every bit" : "The carry stops at bit " + k,
    );
    const q = record.upgrade;
    const changed = record.cells.includes("three");
    set(
      "step",
      q
        ? q > budget
          ? "This row reaches four in every byte at a budget of " +
            q +
            " pairs."
          : "The extra input choices bring every byte in this row to four."
        : changed
          ? "No number of pairs can bring this row to four in every byte under the selected rule."
          : "Every byte here reaches four at the minimum pair budget.",
    );
    for (let j = 0; j < 4; j++) {
      const btn = buttons[j];
      btn.replaceChildren(
        make("span", null, "Byte " + j),
        make("b", null, record.before[j].n + " → " + record.after[j].n),
      );
      btn.setAttribute("aria-pressed", j === byte);
      btn.setAttribute(
        "aria-label",
        "Byte " +
          j +
          ", earlier minimum " +
          record.before[j].n +
          ", new minimum " +
          record.after[j].n,
      );
    }
    set(
      "change",
      "Byte " +
        byte +
        " covers bits " +
        8 * byte +
        "–" +
        (8 * byte + 7) +
        ". " +
        (old === w.n
          ? "The minimum stays at " + w.n + " bits."
          : "The minimum rises from " + old + " to " + w.n + " bits."),
    );
    set("mode", w.branch + " · Carry " + w.t);
    drawWords(w);
    set("pWord", "P " + hex(propagate(row)));
    set("aWord", "A " + hex(w.a));
    set("qWord", "Q " + hex(w.q));
    set(
      "explain",
      "Pair " +
        (w.pair + 1) +
        " of " +
        record.words.length +
        ", " +
        (w.inverse ? "complemented inputs" : "original member") +
        ". The " +
        w.n +
        " highlighted bits change in this answer. No answer for the selected byte changes fewer.",
    );
    const hash = "#" + [name, budget, row, byte].join(".");
    if (location.hash !== hash) history.replaceState(null, "", hash);
  }
  function render() {
    plan = compute(name, budget);
    $("rule").value = name;
    Object.assign($("budget"), { min: plan.min, max: plan.max, value: budget });
    $("less").disabled = budget === plan.min;
    $("more").disabled = budget === plan.max;
    set("cap", budget);
    set("used", num(16 * plan.used));
    set(
      "slack",
      plan.used +
        " pairs used" +
        (plan.used < budget ? " · " + (budget - plan.used) + " unused" : ""),
    );
    set("strong", plan.strong);
    set(
      "difference",
      "+" + plan.totals.gain + " vs. the earlier " + plan.totals.kept,
    );
    set("ruleNote", wording[name]);
    for (const type of ["gain", "kept", "three"]) set(type, plan.totals[type]);
    set("full", plan.full + " rows reach four in all bytes");
    for (const [i, r] of plan.rows.entries()) {
      const btn = columns[i];
      const t =
        "Row " +
        pad(i) +
        ", " +
        families[Math.floor(i / 33)].toLowerCase() +
        ", " +
        (i % 33) +
        " low ones. Bytes 0 to 3 change at least " +
        r.after.map((v) => v.n).join(", ") +
        " bits.";
      btn.title = t;
      btn.setAttribute("aria-label", t);
      r.cells.forEach((kind, j) => {
        btn.children[3 - j].className = kind;
      });
    }
    renderRow();
  }
  $("rule").addEventListener("change", (e) => {
    name = e.target.value;
    budget = bounds(name)[0];
    render();
  });
  $("budget").addEventListener("input", (e) => {
    budget = Number(e.target.value);
    render();
  });
  for (const [id, delta] of [
    ["less", -1],
    ["more", 1],
  ]) {
    $(id).addEventListener("click", () => {
      const prior = plan.rows;
      budget = Math.max(plan.min, Math.min(plan.max, budget + delta));
      const next = compute(name, budget);
      const changed = next.rows.findIndex((r, i) => r.words !== prior[i].words);
      if (changed >= 0) {
        row = changed;
        byte = Math.min(3, Math.floor((row % 33) / 8));
      }
      render();
    });
  }
  $("save").addEventListener("click", () => {
    const a = make("a");
    const url = URL.createObjectURL(
      new Blob([csv(plan)], { type: "text/csv;charset=utf-8" }),
    );
    a.download = "silicon-verdict-" + name + "-" + budget + "-pairs.csv";
    a.href = url;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  });
  window.addEventListener("hashchange", () => {
    [name, budget, row, byte] = parse(location.hash);
    render();
  });
  render();
})();
