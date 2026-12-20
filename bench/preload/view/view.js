"use strict";
(() => {
  const n = 65536,
    max = 262144;
  const fmt = (value) => value.toLocaleString("en-US");
  const hex = (v) => v.toString(16).padStart(2, "0").toUpperCase();
  const labels = ["Product low", "Product high", "Filter"];
  const cmds = [64, 65, 80];
  const safe = (x, lo, hi) => Number.isSafeInteger(x) && x >= lo && x <= hi;
  const ensure = (test, why) => {
    if (!test) throw Error(why);
  };
  function read(doc, query) {
    const p = new URLSearchParams(query);
    const value = (k) => (p.getAll(k).length === 1 ? p.get(k) : "");
    function number(k, lo, hi, d) {
      const r = value(k);
      return /^(0|[1-9][0-9]{0,5})$/.test(r) && safe(Number(r), lo, hi)
        ? Number(r)
        : d;
    }
    const w = number("word", 0, n - 1, 65357),
      k = number("extra", 0, max, 0);
    return {
      word: Object.hasOwn(doc.words, w) ? w : 65357,
      extra: k,
      mode: value("mode") === "group" ? "group" : "spread",
      step: number("step", 1, n + k, 1),
    };
  }
  const link = (s) => "?" + new URLSearchParams(s);
  function base(encoded) {
    const source = atob(encoded);
    ensure(source.length === 2 * n, "Missing schedule bytes");
    const order = new Uint16Array(n);
    for (let i = 0; i < n; i++)
      order[i] = source.charCodeAt(2 * i) + 256 * source.charCodeAt(2 * i + 1);
    ensure(order[0] === 0 && new Set(order).size === n, "Invalid uniform pass");
    return order;
  }
  function saveOrder(order) {
    const bytes = new Uint8Array(2 * order.length);
    for (let i = 0; i < order.length; i++) {
      bytes[2 * i] = order[i] & 255;
      bytes[2 * i + 1] = order[i] >> 8;
    }
    return bytes;
  }
  function diff(rec, k) {
    return Math.min(...rec.lines.map(([c, p]) => c + p * k)) - 97869;
  }
  function materialize(order, rec, k, grouped) {
    const w = rec.word;
    ensure(safe(k, 0, max), "Invalid copy count");
    if (!k) return order;
    const made = new Uint16Array(n + k);
    if (grouped) {
      const pivot = order.indexOf(w);
      made.set(order.subarray(0, pivot));
      made.fill(w, pivot, pivot + k);
      made.set(order.subarray(pivot), pivot + k);
      return made;
    }
    // Replace single-visit transitions according to the proof. Only the
    // repeated word can have multiple successors. Iterate them in numeric order.
    const to = new Uint16Array(n);
    const roots = new Set();
    function add(a, b) {
      if (a === w) roots.add(b);
      else to[a] = b;
    }
    for (let i = 0; i < n; i++) add(order[i], order[(i + 1) % n]);
    const many = Math.min(k, rec.changes.length);
    for (let i = 0; i < many; i++) {
      const [path, swaps] = rec.changes[i];
      let from = w;
      for (const j of path) {
        add(from, to[j]);
        from = j;
      }
      add(from, w);
      for (const [a, b, t] of swaps) {
        const u = to[a];
        if (b === w) ensure(roots.delete(t), "Missing launch edge");
        add(a, t);
        add(b, u);
      }
    }
    let next = k - many;
    made.fill(w, 0, next);
    ensure(roots.size === many + 1, "Wrong copy count");
    for (const root of Array.from(roots).sort((a, b) => a - b)) {
      made[next++] = w;
      for (let a = root; a !== w; a = to[a]) {
        ensure(next < made.length, "Detached cycle");
        made[next++] = a;
      }
    }
    const start = made.indexOf(0);
    ensure(start !== -1 && next === made.length, "Incomplete sweep");
    const cycle = new Uint16Array(next);
    cycle.set(made.subarray(start));
    cycle.set(made.subarray(0, start), next - start);
    return cycle;
  }
  function cost(x, y) {
    const p = ((x & 255) * (x >>> 8)) ^ 53257;
    return (
      Number((p & 255) !== (y & 255)) +
      Number(p >>> 8 !== y >>> 8) +
      Number(((37 * x + 45 * (x >>> 8)) & 255) !== y >>> 8)
    );
  }
  function arrange(doc, uniform, s) {
    const rec = doc.words[s.word],
      k = s.extra,
      grouped = s.mode === "group";
    ensure(rec && ["group", "spread"].includes(s.mode), "Invalid workload");
    const order = materialize(uniform, rec, k, grouped);
    const predicted = 98739 + 3 * k - (grouped ? 0 : diff(rec, k));
    const hist = [0, 0, 0, 0];
    let total = 0,
      repeats = 0;
    const seen = new Uint8Array(n);
    for (let i = 0; i < order.length; i++) {
      const u = order[i],
        v = order[(i + 1) % order.length];
      const count = cost(u, v);
      if (u === s.word) repeats++;
      else {
        ensure(!seen[u], "Repeated different input");
        seen[u] = 1;
      }
      total += count;
      hist[count]++;
    }
    ensure(
      order[0] === 0 && total === predicted && repeats === k + 1,
      "Unverified order",
    );
    const ref = doc.examples.find((v) =>
      k === 0 ? v.k === 0 : !grouped && v.word === s.word && v.k === k,
    );
    const reads = order.length * 64 + 32,
      edges = total + 3 * order.length;
    if (ref)
      ensure(
        ref.edges === edges + 4 && ref.reads === reads,
        "Different simulation workload",
      );
    return { order, hist, writes: total, edges, reads, ref };
  }
  function observation(x, y) {
    const a = x & 255,
      b = x >>> 8;
    const p = (a * b) ^ 53257,
      f = (37 * a + 45 * b) & 255;
    const old = [p & 255, p >>> 8, f],
      wanted = [y & 255, y >>> 8, y >>> 8];
    const writes = cmds.flatMap((command, i) =>
      old[i] === wanted[i] ? [] : [[command, wanted[i]]],
    );
    function scan(u, v, q, r, s) {
      return [u, v, u, v, u, v, u, v, q, q, q, q, 9, 208, r, s];
    }
    const before = scan(a, b, b, 0, 160),
      after = scan(...old, a | 128, 161);
    const tail = [...writes, [30, 0], [48, 0]];
    return { a, b, old, wanted, writes, before, after, tail, pulse: [47, a] };
  }
  function lookup(order, idx, accept) {
    for (let j = 1; j <= order.length; j++) {
      const i = (idx + j) % order.length;
      if (accept(order[i], order[(i + 1) % order.length])) return i;
    }
    return -1;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      base,
      read,
      link,
      saveOrder,
      diff,
      arrange,
      cost,
      observation,
      lookup,
    };
    return;
  }

  const $ = (id) => document.getElementById(id);
  const put = (id, value) => {
    $(id).textContent = value;
  };
  const data = JSON.parse($("data").textContent),
    uniform = base(data.next);
  let state = read(data, location.search),
    current;
  const teal = "#006d60",
    muted = "#4c626e",
    ink = "#102b3e",
    rust = "#95400a";
  function chart(id, group, h) {
    const svg = $(id),
      target = $(group);
    const w = Math.max(228, Math.round(svg.getBoundingClientRect().width));
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    target.replaceChildren();
    function add(tag, attrs, text) {
      const el = document.createElementNS(svg.namespaceURI, tag);
      for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
      if (text !== undefined) el.textContent = text;
      target.append(el);
    }
    const label = (
      x,
      y,
      txt,
      anchor = "start",
      size = 13,
      fill = muted,
      weight = 550,
      mono = false,
    ) =>
      add(
        "text",
        {
          x,
          y,
          "font-size": size,
          "text-anchor": anchor,
          fill,
          "font-weight": weight,
          class: mono ? "hex" : "",
        },
        txt,
      );
    const line = (x1, x2, y1, y2, stroke, sw = 1, dash = "none") =>
      add("line", {
        x1,
        x2,
        y1,
        y2,
        stroke,
        "stroke-width": sw,
        "stroke-dasharray": dash,
      });
    return { w, add, label, line };
  }
  function paint() {
    const { order } = current,
      i = state.step - 1;
    const v = observation(order[i], order[(i + 1) % order.length]);
    const { w, add, label, line } = chart("bytes", "lanes", 188);
    const tiny = w < 340,
      short = w < 444;
    const a = w * (tiny ? 0.352 : short ? 0.36 : 0.325),
      b = w * (short ? 0.676 : 0.69);
    const r = tiny ? 16 : short ? 21 : 29;
    const f = tiny ? 11.5 : short ? 12.5 : 14;
    label(0, 16, "Register", "start", f);
    label(a, 16, short ? "Result" : "After launch", "middle", f);
    label(b, 16, short ? "Next" : "Next input", "middle", f);
    label(w, 16, "Action", "end", f);
    const desc = [];
    for (let j = 0; j < 3; j++) {
      const y = 50 + j * 52,
        x = v.old[j],
        z = v.wanted[j],
        same = x === z;
      const color = same ? teal : rust;
      const tag = same ? "Keep" : "Write";
      const name = tiny
        ? ["Low", "High", "Filter"][j]
        : short
          ? ["Product L", "Product H", "Filter"][j]
          : labels[j];
      line(0, w, y - 25, y - 25, "#dce6e3");
      label(0, y + 5, name, "start", f, ink, 620);
      for (const [px, val] of [
        [a, x],
        [b, z],
      ]) {
        add("rect", {
          x: px - r,
          y: y - 17,
          width: 2 * r,
          height: 34,
          rx: 4,
          fill: px === a ? "#f5f8f7" : same ? "#e1f2e9" : "#faeade",
          stroke: px === a ? "#c4d3cf" : same ? "#a1ccbe" : "#e5b992",
        });
        label(
          px,
          y + 5,
          hex(val),
          "middle",
          short ? 14 : 16,
          px === a ? ink : color,
          650,
          true,
        );
      }
      const end = b - r - 5;
      line(a + r + 4, end, y, y, color, 1.7, same ? "none" : "4 3");
      add("path", {
        d: "M" + (end - 5) + " " + (y - 4) + "l6 4-6 4",
        stroke: color,
        "stroke-width": 1.8,
        fill: "none",
      });
      if (w > 440)
        label(
          (a + b) / 2,
          y - 7,
          same ? "unchanged" : "0x" + hex(cmds[j]),
          "middle",
          12,
          color,
          590,
        );
      label(w, y + 5, tag, "end", f, color, 680);
      desc.push(labels[j] + ", " + hex(x) + " to " + hex(z) + ". " + tag + ".");
    }
    put("byte-desc", desc.join(" "));
  }
  function curve() {
    const rec = data.words[state.word];
    const { w, add, label, line } = chart("gain", "gain-marks", 215);
    const pad = 36,
      last = w - 19;
    const x = (k) => pad + ((last - pad) * k) / 500;
    const y = (d) => 179 - (d * 140) / 450;
    const k = Math.min(state.extra, 500),
      d = diff(rec, k);
    label(0, 15, "Writes saved over grouping", "start", 13, ink, 640);
    for (const j of [0, 150, 300, 450]) {
      line(pad, last, y(j), y(j), j ? "#d6e2df" : "#9ab2aa");
      label(pad - 7, y(j) + 4, String(j), "end", 12);
    }
    for (let j = 0; j <= 5; j++)
      label(x(100 * j), 201, String(100 * j), "middle", 12);
    // Every integer knot is used, including the change at just eight repeats.
    const knots = [];
    for (let j = 0; j <= 500; j++) knots.push(x(j) + "," + y(diff(rec, j)));
    const trace = knots.join(" ");
    add("polygon", {
      points: pad + ",179 " + trace + " " + last + ",179",
      fill: "#dcefe8",
    });
    add("polyline", {
      points: trace,
      fill: "none",
      stroke: teal,
      "stroke-width": 2.8,
      "stroke-linejoin": "round",
    });
    line(x(k), x(k), y(d), 179, ink, 1.6, "4 3");
    add("circle", {
      cx: x(k),
      cy: y(d),
      r: 5.2,
      fill: ink,
      stroke: "#fff",
      "stroke-width": 1.5,
    });
    const center = rec.changes.length,
      cap = rec.peak;
    label(
      x(center) + (center > 353 ? -6 : 6),
      y(cap) - 11,
      fmt(cap) + " saved",
      center > 353 ? "end" : "start",
      12,
      teal,
      650,
    );
    put(
      "gain-desc",
      "For input " +
        state.word +
        " the benefit reaches " +
        cap +
        " writes at " +
        center +
        " extra copies. At the selected count it saves " +
        diff(rec, state.extra) +
        ".",
    );
  }
  function showPosition(value, editing = false) {
    const { order } = current;
    if (!safe(value, 1, order.length)) return;
    state.step = value;
    const i = value - 1,
      u = order[i],
      v = order[(i + 1) % order.length],
      t = observation(u, v);
    if (!editing) $("index").value = value;
    $("seek").value = value;
    $("seek").setAttribute(
      "aria-valuetext",
      fmt(value) + " of " + fmt(order.length),
    );
    put("position", "Launch " + fmt(value) + " of " + fmt(order.length));
    const num = t.writes.length;
    put(
      "heading",
      "Keep " +
        (3 - num) +
        " " +
        (num === 2 ? "byte" : "bytes") +
        ", write " +
        num,
    );
    put(
      "pairs",
      "Word " +
        fmt(u) +
        "  →  " +
        fmt(v) +
        (value === order.length ? "  ·  Return to zero" : "") +
        "  ·  A = " +
        t.a +
        " and B = " +
        t.b,
    );
    const paired = (pair) => "0x" + hex(pair[0]) + " 0x" + hex(pair[1]);
    put("commands", [t.pulse, ...t.tail].map(paired).join("   →   "));
    const scan = (bytes) =>
      bytes.slice(0, 8).map(hex).join(" ") +
      "\n" +
      bytes.slice(8).map(hex).join(" ");
    put("before", scan(t.before));
    put("after", scan(t.after));
    $("share").href = link(state);
    paint();
  }
  function refresh(editing = false) {
    current = arrange(data, uniform, state);
    const { order, ref, edges, reads, writes, hist } = current;
    const rec = data.words[state.word];
    $("example").value = ref ? ref.label : "custom";
    $("repeat").value = state.word;
    if (!editing) $("extra").value = state.extra;
    $("low").value = Math.min(500, state.extra);
    $("low").setAttribute(
      "aria-valuetext",
      fmt(Math.min(state.extra, 500)) + " extra copies on chart",
    );
    for (const b of document.querySelectorAll("[name=mode]"))
      b.checked = b.value === state.mode;
    for (const b of document.querySelectorAll("[data-count]")) {
      const count = hist[+b.dataset.count];
      b.disabled = count === 0;
      b.title = fmt(count) + " transitions in this order";
    }
    $("find").disabled = state.extra === 0;
    $("seek").max = $("index").max = order.length;
    put("writes", fmt(writes));
    put("edges", fmt(edges));
    put("reads", fmt(reads));
    put("gap", state.mode === "group" ? "0 · grouped" : "0 · interleaved");
    put(
      "evidence",
      ref
        ? ref.label === "uniform"
          ? "Simulated on both assignments at source and gate level."
          : "Simulated on the Swapped gate model. All stopped bytes agreed."
        : "Computed order. No archived gate test for this exact setting.",
    );
    const saved = diff(rec, state.extra),
      den = data.edges + 6 * state.extra;
    put("gained", fmt(state.word) + " · " + fmt(state.extra) + " extra copies");
    put(
      "saturated",
      fmt(saved) +
        " " +
        (saved === 1 ? "write" : "writes") +
        " saved by interleaving",
    );
    put(
      "detail",
      "Grouped copies take " +
        fmt(den) +
        " cyclic edges. Interleaving takes " +
        fmt(den - saved) +
        ". Savings stop growing after " +
        fmt(rec.changes.length) +
        " extra copies of this word.",
    );
    showPosition(Math.min(state.step, order.length));
    curve();
  }
  function jump(test) {
    const idx = lookup(current.order, state.step - 1, test);
    if (idx >= 0) showPosition(idx + 1);
  }
  function shift(dir) {
    return (
      1 + ((state.step - 1 + dir + current.order.length) % current.order.length)
    );
  }
  $("reset").onclick = () => {
    state = read(data, "");
    refresh();
  };
  $("example").onchange = (e) => {
    const ref = data.examples.find((x) => x.label === e.target.value);
    if (!ref) return;
    state = { word: ref.word || 65357, extra: ref.k, mode: "spread", step: 1 };
    refresh();
  };
  $("repeat").onchange = (e) => {
    state.word = Number(e.target.value);
    state.step = 1;
    refresh();
  };
  function numeric(id, apply, reset) {
    const el = $(id);
    el.addEventListener("input", () => {
      if (el.validity.valid) apply(el.valueAsNumber);
    });
    el.addEventListener("blur", reset);
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter") reset();
    });
  }
  function adjust(k, editing) {
    if (!safe(k, 0, max)) return;
    state.extra = k;
    state.step = 1;
    refresh(editing);
  }
  numeric(
    "extra",
    (k) => adjust(k, true),
    () => {
      $("extra").value = state.extra;
    },
  );
  numeric(
    "index",
    (i) => showPosition(i, true),
    () => {
      $("index").value = state.step;
    },
  );
  $("low").oninput = (e) => adjust(e.target.valueAsNumber, false);
  $("seek").oninput = (e) => showPosition(e.target.valueAsNumber);
  $("back").onclick = () => showPosition(shift(-1));
  $("forward").onclick = () => showPosition(shift(1));
  $("find").onclick = () => jump((word) => word === state.word);
  for (const el of document.querySelectorAll("[name=mode]"))
    el.onchange = () => {
      if (el.checked) {
        state.mode = el.value;
        state.step = 1;
        refresh();
      }
    };
  for (const el of document.querySelectorAll("[data-count]"))
    el.onclick = () => jump((a, b) => cost(a, b) === Number(el.dataset.count));
  $("export").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([saveOrder(current.order)], {
        type: "application/octet-stream",
      }),
    );
    a.download =
      "order-" + state.mode + "-" + state.word + "-" + state.extra + ".bin";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  $("demo").hidden = false;
  refresh();
  if ("ResizeObserver" in window) {
    new ResizeObserver(paint).observe($("bytes"));
    new ResizeObserver(curve).observe($("gain"));
  } else
    window.addEventListener("resize", () => {
      paint();
      curve();
    });
})();
