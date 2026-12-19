"use strict";
(() => {
  const lib = window.FillAtlas;
  const el = (k) => document.getElementById(k);
  const text = (k, v) => {
    el(k).textContent = v;
  };
  const num = (n) => n.toLocaleString("en-US");
  const colors = ["#87a1ac", "#4bd6ba", "#204869", "#ffc76b", "#9aafbe"];
  const choiceColors = ["#00735e", "#1c4e72"];
  const canvas = el("pixels"),
    ctx = canvas.getContext("2d");
  let panel,
    stat,
    request = 0;
  const state = lib.state(location.search);
  const format = (x, digits = 3) => Number(x.toPrecision(digits)).toString();
  const difference = (x) =>
    x === 0
      ? "0"
      : (x < 0 ? "−" : "+") +
        (Math.abs(x) < 0.0001
          ? Math.abs(x).toExponential(2).replace("e-", "e−")
          : format(Math.abs(x), 4));
  const margin = (ppm) =>
    ppm === 0
      ? "No margin"
      : ppm < 0.1
        ? format(ppm * 1000, 4) + " ppb"
        : format(ppm, 4) + " ppm";
  const arrows = {
    ArrowUp: 256,
    ArrowDown: -256,
    ArrowLeft: -1,
    ArrowRight: 1,
  };
  const modes = document.querySelectorAll("[data-mode]");
  for (const [k, names] of [
    ["rule", lib.names.slice(0, 7)],
    ["step", lib.stages],
    ["limit", lib.levels],
  ]) {
    for (const [i, label] of names.entries())
      el(k).add(new Option(label, String(i)));
    el(k).addEventListener("change", () => {
      state[k] = Number(el(k).value);
      render();
    });
  }
  function label(sign) {
    return sign === 2
      ? "Unresolved"
      : sign === 0
        ? "Tie"
        : panel.p.labels[sign < 0 ? 0 : 1];
  }
  function direction(id, sign) {
    text(id, label(sign));
    el(id).style.color = choiceColors[sign < 0 ? 0 : 1];
  }
  function plain(tag, cls, label) {
    const n = document.createElement(tag);
    n.className = cls;
    if (label !== undefined) n.textContent = label;
    return n;
  }
  function readout() {
    const v = panel.detail(state.word);
    for (const k of ["a", "b"]) {
      if (document.activeElement !== el(k) || Number(el(k).value) !== v[k])
        el(k).value = v[k];
    }
    text("word", num(v.w));
    text("phase", ["Training word", "Held-out word", "Transfer word"][v.phase]);
    const view = el("cursor");
    view.style.left = (100 * (v.a + 0.5)) / 256 + "%";
    view.style.top = (100 * (255.5 - v.b)) / 256 + "%";
    const goal = v.sign[7],
      fast = v.sign[state.rule];
    const flip = goal * fast === -1,
      idle = !goal;
    direction("proxy", fast);
    direction("winner", goal);
    text("chosen-rule", lib.names[state.rule]);
    let verdict = idle
      ? "No change"
      : flip
        ? "Reversal"
        : !fast || fast === 2
          ? "Open"
          : "Agree";
    if (state.mode === "proof")
      verdict = idle ? "No change" : v.proof[state.step] ? "Proved" : "Open";
    if (state.mode === "stress")
      verdict = idle
        ? "No change"
        : { 1: "Stable", "-1": "At risk", 2: "Open" }[
            panel.robust(v.w, state.limit)
          ];
    text("verdict", verdict);
    el("verdict").dataset.flag = ["Open", "Reversal", "At risk"].includes(
      verdict,
    )
      ? "alert"
      : "ok";
    text("polarity", panel.p.labels[0] + " − " + panel.p.labels[1]);
    const list = el("bars");
    list.replaceChildren();
    const scaled = (x) => Math.log1p(Math.abs(x) * 1e6);
    const max = Math.max(1, ...v.delta.map(scaled));
    for (const [i, value] of v.delta.entries()) {
      const row = plain(
        "div",
        "bar" +
          (i === state.rule ? " selected" : "") +
          (i === 7 ? " reference" : ""),
      );
      const track = plain("span", "track");
      const fill = plain("span", "amount");
      fill.style.width = (49 * scaled(value)) / max + "%";
      fill.style[value < 0 ? "right" : "left"] = "50%";
      fill.style.backgroundColor = choiceColors[value < 0 ? 0 : 1];
      if (value) fill.style.minWidth = "1px";
      track.append(fill);
      const title = plain("span", "method", lib.names[i]);
      row.append(
        title,
        track,
        plain("span", "num", v.sign[i] === 2 ? "open" : difference(value)),
      );
      row.title = lib.names[i] + " favors " + label(v.sign[i]);
      list.append(row);
    }
    const proof = [0, 1, 6, 7, 8, 9].find((i) => v.proof[i]);
    text(
      "proof",
      idle
        ? "No change"
        : {
            0: "Already separate",
            1: "Cancellation",
            6: "Initial bound",
            7: "1 update",
            8: "2 updates",
            9: "4 updates",
          }[proof] || "Unresolved",
    );
    text("threshold", margin(v.ppm));
    let extra = "";
    if (panel.doc.assignment === "four")
      extra =
        " Across all three patterns the full model " +
        (idle ? "ties." : "favors " + ["210", "285", "325"][v.global] + ".");
    let note;
    if (idle)
      note =
        "No driven signal in the test changes. Neither pattern has a unique advantage.";
    else if (state.mode === "proof")
      note =
        lib.stages[state.step] +
        (v.proof[state.step]
          ? " certifies the same winner as the full solve."
          : " leaves the two scores unresolved.");
    else if (state.mode === "stress")
      note =
        {
          1: "The winner survives",
          "-1": "A tie or reversal is possible under",
          2: "The bounds overlap at",
        }[panel.robust(v.w, state.limit)] +
        " " +
        (state.limit ? lib.levels[state.limit] : "zero") +
        " independent variation.";
    else if (flip)
      note =
        lib.names[state.rule] +
        " favors " +
        label(fast) +
        ". The full model favors " +
        label(goal) +
        " by " +
        difference(Math.abs(v.delta[7])).slice(1) +
        " fF.";
    else if (!fast || fast === 2)
      note = "The shortcut cannot establish a unique winner here.";
    else
      note =
        "Both rules favor " +
        label(goal) +
        ". The full score difference is " +
        difference(v.delta[7]) +
        " fF.";
    text("context", note + extra);
    canvas.setAttribute(
      "aria-label",
      "Word map, A " +
        v.a +
        ", B " +
        v.b +
        ". " +
        note +
        " Use the arrow keys or number fields.",
    );
    const url = new URL(location.href);
    url.hash = "";
    url.search = new URLSearchParams({ ...state }).toString();
    el("link").href = url.href;
    if (location.protocol !== "file:") history.replaceState(null, "", url.href);
  }
  function move(w) {
    if (Number.isInteger(w) && w >= 0 && w < 65536) {
      state.word = w;
      readout();
    }
  }
  function next(mark, origin = state.word) {
    for (let k = 1; k <= 65536; k++) {
      const candidate = (origin + k) % 65536;
      if (mark(stat.colors[candidate], candidate)) return candidate;
    }
    return null;
  }
  function target(code) {
    return state.mode === "proof"
      ? code === 4
      : state.mode === "winner"
        ? code === 1
        : code === 3;
  }
  function render() {
    stat = panel.tally(state);
    for (const b of modes)
      b.setAttribute("aria-pressed", String(b.dataset.mode === state.mode));
    for (const [k, mode] of [
      ["rule", "reversal"],
      ["step", "proof"],
      ["limit", "stress"],
      ["winner", "winner"],
    ]) {
      el(k + "-line").hidden = mode !== state.mode;
      if (k !== "winner") el(k).value = state[k];
    }
    const [off, one, two, alt, gray] = stat.by;
    const [a, b] = panel.p.labels;
    const what = {
      winner: [
        stat.totals[0],
        a + " wins",
        "Each color marks the lower full-model score.",
        a,
        b,
      ],
      reversal: [
        stat.flips,
        "reversals",
        "Gold marks opposite strict choices. The other colored pixels show agreement.",
        a,
        b,
      ],
      proof: [
        stat.proved,
        "proved",
        "A gray pixel means the selected bound cannot certify a sign.",
        a,
        b,
      ],
      stress: [
        one + two,
        "stable",
        "Gold marks a possible tie or reversal within the chosen variation range.",
        a,
        b,
      ],
    }[state.mode];
    text(
      "map-head",
      num(what[0]) +
        " " +
        (what[0] === 1 && state.mode === "reversal" ? "reversal" : what[1]),
    );
    text(
      "fraction",
      ((100 * what[0]) / stat.n).toLocaleString("en-US", {
        maximumFractionDigits: 3,
      }) +
        "% of " +
        num(stat.n),
    );
    text(
      "description",
      what[2] +
        " " +
        (off
          ? num(off) + " unchanged words are excluded from this percentage."
          : "All words cause a change."),
    );
    const legend = el("legend");
    legend.replaceChildren();
    const groups = [
      [1, a, one],
      [2, b, two],
      [3, state.mode === "stress" ? "At risk" : "Flip", alt],
      [4, "Open", gray],
      [0, "Still", off],
    ];
    for (const [i, title, n] of groups) {
      if (n === 0 && i !== 1 && i !== 2) continue;
      const item = plain("li", "");
      const mark = plain("i", "");
      mark.style.backgroundColor = colors[i];
      item.append(mark, document.createTextNode(title + " " + num(n)));
      legend.append(item);
    }
    const image = ctx.createImageData(256, 256);
    const palette = colors.map((c) => [
      parseInt(c.slice(1, 3), 16),
      parseInt(c.slice(3, 5), 16),
      parseInt(c.slice(5, 7), 16),
      255,
    ]);
    for (let w = 0; w < 65536; w++)
      image.data.set(palette[stat.colors[w]], 4 * (w ^ 0xff00));
    ctx.putImageData(image, 0, 0);
    const action = {
      winner: "Next " + a,
      reversal: "Next reversal",
      proof: "Next open",
      stress: "Next at risk",
    }[state.mode];
    text("next", action + " →");
    el("next").disabled =
      stat.by.reduce((n, c, i) => n + (target(i) ? c : 0), 0) === 0;
    if (state.word === null)
      state.word = panel.p.start ?? next(target, -1) ?? stat.weak;
    readout();
  }
  function loadOne(key) {
    if (globalThis.signedChoiceData?.[key]) return Promise.resolve();
    return new Promise((ok, fail) => {
      const script = document.createElement("script");
      script.src = key + ".js";
      script.onload = ok;
      script.onerror = () => fail(new Error("Layout data are unavailable."));
      document.head.append(script);
    });
  }
  async function change() {
    const key = state.pair,
      serial = ++request;
    el("pair").value = key;
    el("tool").hidden = true;
    el("load").hidden = false;
    text("load", "Reading the recorded bounds…");
    try {
      await loadOne(key);
      const data = await lib.unpack(globalThis.signedChoiceData[key]);
      if (serial !== request) return;
      panel = data;
      const mode = panel.doc.assignment;
      const fresh = mode === "mixed" || mode === "swapped";
      const path =
        "https://github.com/nazeeh111/Silicon-Verdict/tree/main/manufacturing/toggles/";
      el("source").href = path + (fresh ? "shift/" + mode + "/" : "records/");
      text(
        "equation",
        fresh
          ? "West and east move the Metal2 fill by −5 nm and +5 nm. A + 256B drives four products, and the same bytes drive four filters."
          : "The two bytes start a feedback update, with A held fixed and B replaced by the low byte of 21A + 25B. Training and held-out inputs share this map.",
      );
      el("tool").hidden = false;
      el("load").hidden = true;
      render();
    } catch (error) {
      if (serial !== request) return;
      el("tool").hidden = true;
      el("load").hidden = false;
      text(
        "load",
        "Unable to verify this layout. Check the local data files and use a browser with gzip stream support. " +
          error.message,
      );
    }
  }
  el("pair").onchange = () => {
    state.pair = el("pair").value;
    state.rule = lib.pairs[state.pair].compare;
    state.word = null;
    change();
  };
  for (const b of modes)
    b.onclick = () => {
      state.mode = b.dataset.mode;
      render();
    };
  for (const k of ["a", "b"]) {
    const field = el(k);
    field.oninput = () => {
      const q = field.valueAsNumber;
      if (!Number.isInteger(q) || q < 0 || q > 255) return;
      move(k === "a" ? q + (state.word & 65280) : (state.word & 255) + 256 * q);
    };
    field.onchange = field.onblur = () => {
      field.value = k === "a" ? state.word % 256 : state.word >> 8;
    };
  }
  canvas.addEventListener("pointerdown", (e) => {
    const r = canvas.getBoundingClientRect();
    const snap = (x) => Math.max(0, Math.min(255, Math.floor(x * 256)));
    move(
      snap((e.clientX - r.left) / r.width) +
        256 * (255 - snap((e.clientY - r.top) / r.height)),
    );
    canvas.focus({ preventScroll: true });
  });
  canvas.addEventListener("keydown", (e) => {
    if (!Object.hasOwn(arrows, e.key)) return;
    e.preventDefault();
    const d = arrows[e.key],
      x = state.word % 256;
    if (Math.abs(d) === 1 && (x + d < 0 || x + d > 255)) return;
    move(state.word + d);
  });
  el("next").onclick = () => {
    const w = next(target);
    if (w !== null) move(w);
  };
  el("weak").onclick = () => move(stat.weak);
  el("example").onclick = () => {
    Object.assign(state, {
      word: null,
      mode: "reversal",
      rule: panel.p.compare,
      step: 0,
      limit: 5,
    });
    render();
  };
  change();
})();
