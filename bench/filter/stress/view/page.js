"use strict";
(() => {
  const M = Margins;
  const get = (id) => document.getElementById(id),
    set = (id, v) => (get(id).textContent = v);
  const examples = JSON.parse(get("samples").textContent),
    main = "reserve-11-15",
    firstSelect = get("case");
  const inputs = ["common", "radius", "allow"];
  const frac = (s) => M.num(M.parse(s));
  const fmt = (x, d = 3) =>
    Number(x).toLocaleString("en-US", { maximumFractionDigits: d });
  const percent = (x, n = 3) =>
    x !== 0 && Math.abs(x) < 10 ** -n / 100
      ? "<" + (10 ** -n).toFixed(n) + "%"
      : fmt(x * 100, n) + "%";
  // Round guarantees outwards, even for large local files.
  function ppmText(ticks) {
    const tail = (ticks % 10000n)
      .toString()
      .padStart(4, "0")
      .replace(/0+$/, "");
    return (
      (ticks / 10000n).toLocaleString("en-US") + (tail ? "." + tail : "") + "%"
    );
  }
  const lossPct = (x) => ppmText(upM(x));
  const ps = (x) => fmt(x / 1000, 4) + " ns";
  const sorted = (a) => [...a].sort((x, y) => x - y);
  const same = (a, b) =>
    a.length === b.length && sorted(a).every((x, i) => x === sorted(b)[i]);
  const obj = (tag, text, props = {}) =>
    Object.assign(document.createElement(tag), { textContent: text }, props);
  const clear = (elem) => elem.replaceChildren();
  function signal(text) {
    get("notice").hidden = !text;
    set("notice", text);
  }
  let key, source, prefix, stop, keep, pins, report, showRow, plot, lastPreset;
  let openId = 0;
  function fromHash() {
    const hash = location.hash.slice(1);
    return Object.hasOwn(examples, hash) && hash !== "private" ? hash : main;
  }
  function init() {
    const groups = new Map();
    for (const [id, [cohort, label]] of Object.entries(examples)) {
      if (!groups.has(cohort)) {
        const section = document.createElement("optgroup");
        section.label = cohort;
        groups.set(cohort, section);
        firstSelect.append(section);
      }
      groups.get(cohort).append(new Option(cohort + " · " + label, id));
    }
    select(fromHash());
  }
  function select(name) {
    openId++;
    const entry = examples[name];
    const data = M.validate(entry[2]);
    key = name;
    source = data;
    firstSelect.value = name;
    [prefix, stop] = data[4];
    pins = data[5].slice();
    lastPreset = stop;
    keep = sorted(prefix.slice(0, stop));
    showRow = null;
    signal("");
    const kind = key.split("-")[0];
    const origins = {
      reserve:
        "These four filters had archived maps and no prior placements. The first reports come from the registered variation-aware queue.",
      phase:
        "Each switchable filter exchanges its coefficients under a phase input. The first reports come from the registered variation-aware queue.",
      smoothing:
        "The historical stop used a 2.01% allowance on modeled scalar periods. Here the same reports are reassessed under your settings.",
      rtl: "The first stop considered exact scalar timing only. The effect of wire variation was evaluated later.",
      panel:
        "These earlier filter reports were already available for analysis. The displayed order is illustrative. No early decision was registered.",
      private:
        "This comparison uses the paths and sequence in your file. Verify them against your own source, mapping and placement receipts.",
    };
    set("provenance", origins[kind]);
    if (key === "private")
      signal(
        "Local comparison opened. The evidence stays in this tab. Save a decision before closing it.",
      );
    get("first").disabled = kind === "panel";
    get("all").disabled = prefix.length !== source[3].length;
    set("all", get("all").disabled ? "No audit" : "Full audit");
    get("count").max = String(prefix.length);
    draw();
  }
  function restore(n) {
    keep = sorted(prefix.slice(0, n));
    lastPreset = n;
    showRow = null;
    draw();
  }
  function controls() {
    const matches = same(prefix.slice(0, keep.length), keep);
    get("first").setAttribute(
      "aria-pressed",
      String(!get("first").disabled && matches && keep.length === stop),
    );
    get("all").setAttribute(
      "aria-pressed",
      String(
        !get("all").disabled &&
          matches &&
          keep.length === source[3].length &&
          (get("first").disabled || stop !== source[3].length),
      ),
    );
    set("countlabel", keep.length + " / " + source[3].length);
    get("count").value = String(keep.length);
    get("prev").disabled = keep.length === 0;
    get("more").disabled = keep.length === prefix.length;
    get("count").setAttribute(
      "aria-valuetext",
      keep.length + " of " + source[3].length + " required reports",
    );
    get("resume").hidden = matches;
    inputs.forEach((id, i) => {
      const x = pins[i],
        bar = get(id);
      const quantum = i === 0 ? 10000 : 100;
      bar.step = x % quantum === 0 ? String(quantum) : "1";
      bar.max = String(
        Math.max(i === 0 ? 500000 : 50000, Math.ceil(x / quantum) * quantum),
      );
      bar.value = String(x);
      const text = (i < 2 && x !== 0 ? "±" : "") + percent(x / 1e6, 4);
      set(id + "Out", text);
      bar.setAttribute("aria-valuetext", text);
    });
  }
  function rowIndex(name) {
    return source[1].indexOf(name);
  }
  function seed(id) {
    return source[2][id % source[2].length];
  }
  function action(label, func) {
    const e = obj("button", label);
    e.onclick = () => {
      func();
      get("verdict").focus({ preventScroll: true });
    };
    get("actions").append(e);
  }
  function upM(s) {
    const [n, d] = M.parse(s);
    return (n * 1000000n + d - 1n) / d;
  }
  function remaining(r) {
    const know = new Set(keep);
    const p = r.next;
    const m = p
      ? source[2].length * rowIndex(p[0]) + source[2].indexOf(Number(p[1]))
      : -1;
    return { m, know };
  }
  function summary(r) {
    const area = get("verdict"),
      full = keep.length === source[3].length;
    const settings = M.options(pins);
    const ceiling = percent(pins[2] / 1e6, 4);
    area.dataset.type = r.status;
    const amount = r.excess === null ? "" : lossPct(r.excess);
    clear(get("actions"));
    const certified = r.status === "certified";
    const dead = r.status === "impossible";
    const proof = r.proof.length;
    set(
      "tag",
      certified
        ? "Certified · " + proof + " reports needed"
        : dead
          ? "No fixed winner · " + proof + " reports needed"
          : "Decision open",
    );
    set(
      "title",
      certified
        ? "Choose " + r.choice
        : dead
          ? "No design meets the limit"
          : "Run " + r.next[0] + " at seed " + r.next[1],
    );
    let detail;
    if (certified) {
      detail =
        r.excess === "0"
          ? "This design is optimal throughout the tested range."
          : "This design stays within " +
            ceiling +
            " of the best option in every allowed scenario.";
      if (!full)
        detail += " The missing placements cannot overturn that guarantee.";
    } else if (dead) {
      detail = "Every design can lose by more than the allowance. ";
      detail += !full
        ? "Even perfect remaining placements cannot rescue a fixed choice."
        : r.best + " has the smallest worst loss.";
    } else {
      detail =
        "Some designs can still qualify. This is the next placement under the current rule.";
      if (!prefix.includes(remaining(r).m))
        detail += " The report is absent from this file.";
    }
    set("detail", detail);
    set("bound", r.status === "continue" ? String(r.eligible.length) : amount);
    set(
      "qualifier",
      r.status === "continue"
        ? r.eligible.length === 1
          ? "option still possible"
          : "options still possible"
        : certified
          ? "worst excess"
          : full
            ? "smallest worst excess"
            : "best proven upper bound",
    );
    set(
      "changehead",
      dead
        ? "What would change the result?"
        : certified
          ? "How much variation is safe?"
          : "What would settle this?",
    );
    if (certified || dead) {
      const w = r.outcomes[rowIndex(r.best)];
      const safe = w.radius;
      let answer;
      if (safe !== null) {
        const [n, d] = M.parse(safe);
        const limit = Number((1000000n * n) / d);
        answer =
          r.best +
          " qualifies at local variation up to " +
          ppmText(BigInt(limit)) +
          " with the shared range and allowance fixed.";
        if (n > 0n && limit === 0)
          answer = "The safe radius is below one part per million.";
        if (limit < 500000 && limit !== pins[1])
          action("Try " + percent(limit / 1e6, 4) + " local", () => {
            pins[1] = limit;
            draw();
          });
        if (certified && limit < 500000)
          action("Test just above", () => {
            pins[1] = limit + 1;
            draw();
          });
      } else
        answer =
          r.best +
          " fails even with no local error. Narrow the shared range or change your tolerance.";
      if (dead && r.excess !== null) {
        const th = Number(upM(r.excess));
        if (th <= 1000000)
          action("Allow " + percent(th / 1e6, 4), () => {
            pins[2] = th;
            draw();
          });
      }
      set("change", answer);
    } else {
      const { m } = remaining(r);
      set(
        "change",
        r.eligible.length === 1
          ? "One candidate remains. Its guarantee still needs more evidence."
          : "Reveal the next placement, or restore all reports to check the complete comparison.",
      );
      if (prefix.includes(m))
        action("Reveal " + r.next.join(" · "), () => {
          keep = sorted([...keep, m]);
          draw();
        });
      else
        action("How to run it", () => {
          get("instructions").open = true;
          get("instructions").scrollIntoView({ block: "start" });
        });
    }
    const bounded = source[1].filter((_, i) => r.outcomes[i]);
    if (!bounded.includes(showRow)) showRow = r.best;
    const inspect = get("inspect");
    clear(inspect);
    for (const m of bounded) inspect.append(new Option(m, m));
    inspect.disabled = bounded.length < 2;
    get("figure").hidden = !showRow;
    get("pending").hidden = Boolean(showRow);
    if (showRow) {
      inspect.value = showRow;
      graph(r, settings);
    } else {
      plot = null;
      get("pending").querySelector("p").textContent =
        "The chart needs every seed for one design and one seed from every rival. Open more reports above or toggle them below.";
      clear(get("math"));
    }
  }
  function graph(r, settings) {
    const rows = M.columns(source, keep);
    const i = rowIndex(showRow),
      v = r.outcomes[i];
    const chosen = rows[i],
      other = rows[rowIndex(v.rival)];
    const a = showRow,
      b = v.rival;
    const t = frac(v.scale),
      y = frac(v.high[3]) - frac(v.low[3]);
    const [num, den] = M.parse(v.factor);
    const diff = Number(num - den) / Number(den);
    const lines = M.margin(chosen.lines, other.lines, settings);
    plot = { left: a, right: b, lines, t, y };
    set("pair", a + " versus " + b);
    set("pairinfo", "Period difference in ns · Below zero favors " + a);
    const comparison = diff > 0 ? "longer" : diff < 0 ? "shorter" : "equal";
    const leads =
      "At " +
      fmt(t, 5) +
      "× wire delay, " +
      a +
      " at seed " +
      seed(v.high[0]) +
      " needs " +
      ps(frac(v.high[3])) +
      " and " +
      b +
      " at seed " +
      seed(v.low[0]) +
      " needs " +
      ps(frac(v.low[3])) +
      ". ";
    set(
      "explain",
      leads +
        (diff === 0
          ? "These two paths tie."
          : a +
            " is " +
            percent(Math.abs(diff), 4) +
            " " +
            comparison +
            " at this limiting comparison.") +
        (!other.complete
          ? " Unseen " + b + " placements could increase its period."
          : ""),
    );
    const math = get("math");
    clear(math);
    const line = (name, values, x) =>
      name +
      " · seed " +
      seed(values[0]) +
      " · " +
      values[1] +
      " + " +
      values[2] +
      " × " +
      v.scale +
      " × " +
      M.show(x) +
      " = " +
      values[3] +
      " ps";
    math.append(
      obj(
        "pre",
        [
          line(a, v.high, settings.up),
          line(b, v.low, settings.down),
          "Exact ratio " + v.factor,
          "Local radius " + (v.radius === null ? "fails at zero" : v.radius),
        ].join("\n"),
      ),
    );
    chart();
  }
  function chart() {
    if (!plot) return;
    const { t, y, lines, left, right } = plot;
    const box = get("chart"),
      w = Math.max(230, Math.round(box.clientWidth) || 600),
      h = w < 470 ? 230 : 252;
    const small = w < 420;
    const two = lines.length > 1;
    let raw = lines.map(([x, a, b, c]) => [x, a / 1000, b / 1000, c / 1000]);
    let max = Math.max(0.001, ...raw.flatMap((v) => v.slice(1).map(Math.abs)));
    const decimals = Math.min(8, Math.max(0, 1 - Math.floor(Math.log10(max))));
    const step = Math.pow(10, Math.floor(Math.log10(max / 2)));
    const tick =
      [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]
        .map((n) => n * step)
        .find((v) => 2 * v >= max) ?? max / 2;
    const limit = 2 * tick;
    let x0 = raw[0][0],
      x1 = raw.at(-1)[0];
    const pad = small ? 42 : 55,
      W = w - pad - 21,
      Y = (h - 46) / 2;
    const X = (n) => (two ? pad + (W * (n - x0)) / (x1 - x0) : pad + W / 2);
    const xy = (z) => 13 + Y * (1 - z / limit);
    const root = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const el = (k, att, text) => {
      const item = document.createElementNS(root.namespaceURI, k);
      for (const [a, b] of Object.entries(att)) item.setAttribute(a, b);
      if (text != null) item.textContent = text;
      root.append(item);
    };
    root.setAttribute("viewBox", "0 0 " + w + " " + h);
    root.setAttribute("aria-hidden", "true");
    const label = (x, y, text, color = "#4b655e", anchor = "middle") =>
      el(
        "text",
        {
          x,
          y,
          fill: color,
          "font-size": small ? 11 : 12,
          "text-anchor": anchor,
          "font-family": "Arial,sans-serif",
        },
        text,
      );
    const line = (a, b, c, d, stroke, dash = "") =>
      el("line", {
        x1: a,
        y1: b,
        x2: c,
        y2: d,
        stroke,
        "stroke-dasharray": dash,
      });
    for (let i = -2; i <= 2; i++) {
      const at = xy(i * tick);
      line(
        pad,
        at,
        pad + W,
        at,
        i === 0 ? "#5b716b" : "#dde3dd",
        i ? "" : "5 3",
      );
      label(
        pad - 8,
        at + 4,
        fmt(i * tick, decimals),
        i === 0 ? "#0a3f37" : undefined,
        "end",
      );
    }
    const steps = small ? 2 : 4;
    for (let i = 0; i <= (two ? steps : 0); i++) {
      const v = x0 + ((x1 - x0) * i) / steps,
        x = X(v);
      label(x, h - 10, fmt(v, Math.abs(x1 - x0) < 0.004 ? 7 : 3) + "×");
      line(x, xy(-limit) + 1, x, xy(-limit) + 5, "#82938d");
    }
    const coords = (arr, j) =>
      arr.map((v) => X(v[0]) + "," + xy(v[j])).join(" ");
    if (two) {
      el("polygon", {
        points: coords(raw, 2) + " " + coords(raw.slice().reverse(), 3),
        fill: "#75b69e",
        "fill-opacity": 0.28,
      });
      for (let i of [2, 3, 1])
        el("polyline", {
          points: coords(raw, i),
          fill: "none",
          stroke: i === 1 ? "#00634f" : "#5b9e85",
          "stroke-width": i === 1 ? 2.8 : 1.25,
        });
    } else {
      const v = raw[0];
      el("rect", {
        x: X(t) - 23,
        y: xy(v[2]),
        width: 46,
        height: xy(v[3]) - xy(v[2]),
        fill: "#c3e1d5",
        stroke: "#80b5a0",
      });
      el("rect", {
        x: X(t) - 23,
        y: xy(v[1]) - 1.5,
        width: 46,
        height: 3,
        fill: "#00634f",
      });
    }
    const intended = xy(y / 1000);
    line(X(t), intended, X(t), xy(-limit), "#ad542b", "3 3");
    el("circle", {
      cx: X(t),
      cy: intended,
      r: 5.1,
      fill: "#a13c12",
      stroke: "white",
      "stroke-width": 1.4,
    });
    box.setAttribute(
      "aria-label",
      left +
        " period minus " +
        right +
        " in nanoseconds over shared wire scales " +
        fmt(x0, 6) +
        " to " +
        fmt(x1, 6) +
        ". At the largest ratio the difference is " +
        fmt(y / 1000, 6) +
        " ns.",
    );
    box.replaceChildren(root);
  }
  function grid(r) {
    const current = get("grid"),
      seeds = source[2],
      selected = new Set(keep);
    const scroll = current.scrollLeft;
    const active = document.activeElement?.dataset?.job;
    const table = document.createElement("table");
    table.setAttribute(
      "aria-label",
      "Modeled periods at nominal wire delay, in nanoseconds",
    );
    table.style.minWidth = 248 + seeds.length * 99 + "px";
    const head = table.createTHead().insertRow();
    for (const label of [
      "Design",
      ...seeds.map((s) => "Seed " + s),
      "Worst excess",
    ])
      head.append(obj("th", label, { scope: "col" }));
    const body = table.createTBody();
    const asked = remaining(r).m;
    source[1].forEach((name, i) => {
      const tr = body.insertRow();
      tr.append(obj("th", name, { scope: "row" }));
      seeds.forEach((s, j) => {
        const id = i * seeds.length + j,
          known = prefix.includes(id),
          used = selected.has(id),
          support = r.proof.includes(id);
        const v = used
          ? Math.max(...source[3][id].map(([a, b]) => a + b)) / 1000
          : null;
        const button = obj(
          "button",
          used
            ? v.toFixed(3)
            : known
              ? asked === id
                ? "Reveal"
                : "Hidden"
              : "Missing",
          { disabled: !known },
        );
        button.dataset.job = String(id);
        button.dataset.request = String(asked === id);
        button.setAttribute("aria-pressed", String(used));
        const description =
          name +
          " seed " +
          s +
          " · " +
          (used
            ? v.toFixed(3) + " ns" + (support ? " · proof" : "")
            : "unknown") +
          (known ? (used ? " · hide" : " · reveal") : " · not provided");
        button.setAttribute("aria-label", description);
        button.title = description;
        button.classList.toggle("proven", support);
        button.onclick = () => {
          keep = sorted(used ? keep.filter((n) => n !== id) : [...keep, id]);
          draw();
        };
        tr.insertCell().append(button);
      });
      const row = r.outcomes[i];
      tr.insertCell().textContent = row ? lossPct(row.loss) : "Unbounded";
    });
    current.replaceChildren(table);
    current.scrollLeft = scroll;
    if (active != null)
      current
        .querySelector('[data-job="' + active + '"]')
        ?.focus({ preventScroll: true });
    set(
      "manual",
      "Cells show clock periods in ns at nominal wire delay. Toggle a report to change the evidence. A missing value remains unknown.",
    );
    get("hide").disabled = r.proof.length === 0 || same(keep, r.proof);
    set(
      "gridhelp",
      r.proof.length
        ? "Green cells form a minimum proof of this conclusion. The right column uses your full uncertainty range."
        : "The right column uses your full uncertainty range. Incomplete rows have no finite upper bound.",
    );
  }
  function draw() {
    report = null;
    get("export").disabled = true;
    try {
      const r = M.certificate(source, pins, keep);
      controls();
      summary(r);
      grid(r);
      report = {
        version: "margin-check-1",
        case: key,
        settings: pins.slice(),
        keep: keep.slice(),
        result: r,
      };
      get("export").disabled = false;
    } catch (err) {
      signal("Cannot certify this comparison. " + err.message);
      get("figure").hidden = true;
      get("pending").hidden = true;
      set("title", "Check the input");
      set("detail", "No decision available.");
      for (const k of ["tag", "bound", "qualifier", "change", "gridhelp"])
        set(k, "");
      clear(get("actions"));
      clear(get("grid"));
      throw err;
    }
  }
  firstSelect.onchange = () => select(firstSelect.value);
  get("first").onclick = () => restore(stop);
  get("all").onclick = () => restore(prefix.length);
  get("count").oninput = (e) => restore(Number(e.target.value));
  get("prev").onclick = () => restore(keep.length - 1);
  get("more").onclick = () => restore(keep.length + 1);
  get("resume").onclick = () => restore(lastPreset);
  get("reset").onclick = () => select(key);
  get("nominal").onclick = () => {
    pins = [0, 0, 0];
    draw();
  };
  inputs.forEach(
    (id, i) =>
      (get(id).oninput = (e) => {
        pins[i] = Number(e.target.value);
        draw();
      }),
  );
  get("inspect").onchange = (e) => {
    showRow = e.target.value;
    graph(report.result, M.options(pins));
  };
  get("hide").onclick = () => {
    keep = report.result.proof.slice();
    draw();
  };
  get("load").onclick = () => get("local").click();
  get("local").onchange = async (e) => {
    const file = e.target.files[0],
      id = ++openId;
    e.target.value = "";
    if (!file) return;
    try {
      if (file.size > 1000000) throw new Error("Use a comparison under 1 MB");
      const raw = await file.text();
      if (id !== openId) return;
      const data = M.validate(JSON.parse(raw));
      if (!examples.private)
        firstSelect.append(new Option("My local run", "private"));
      examples.private = ["Private", "Local comparison", data];
      select("private");
    } catch (err) {
      if (id === openId)
        signal(
          "File rejected. The current case is unchanged. Choose a wire-1 comparison from examples.py.",
        );
    }
  };
  get("export").onclick = () => {
    if (!report) return;
    const href = URL.createObjectURL(
      new Blob([JSON.stringify(report, null, 2) + "\n"], {
        type: "application/json",
      }),
    );
    const a = obj("a", "", { download: "decision.json", href });
    a.click();
    setTimeout(() => URL.revokeObjectURL(href), 20000);
  };
  window.addEventListener("hashchange", () => {
    const x = location.hash.slice(1);
    if (x !== "private" && Object.hasOwn(examples, x)) select(x);
  });
  window.addEventListener("resize", chart);
  init();
})();
