/* Each plot uses the archived time coordinates. The scorers run in Python.
   A failure to load the data leaves the static trial and public links intact. */
(() => {
  "use strict";
  const d = globalThis.SV_PULSES;
  if (!d || d.schema !== "sv5-pulse-inspector-1" || d.physical !== false || d.approved !== false) return;
  const $ = (s) => document.querySelector(s),
    all = (s) => Array.from(document.querySelectorAll(s));
  const node = $("#stage"),
    filters = $("#filters"),
    tabs = $(".views");
  const repo = "https://github.com/nazeeh111/Silicon-Verdict";
  const dir = "audit/transient/reports";
  const lanes = [
      [10, 11],
      [13, 12],
    ],
    names = ["Binary", "Skew"],
    pick = (o, k, alt) => (Object.hasOwn(o, k) ? k : alt);
  const cornerNames = { ff: "Fast", tt: "Typical", ss: "Slow" },
    namesOf = { original: "Original", extended: "Delayed launch", patient: "8 ns lead" };
  const runsOf = {
    base: "Nominal",
    fine: "Finer mesh",
    ideal: "No wire RC",
    light: "Half load",
    heavy: "Double load",
  };
  const views = { capture: "Capture", preload: "Preload", rank: "Rankings", clock: "Clock path" };
  const receiver = globalThis.SV_RECEIVER;
  if (receiver) {
    views.receiver = "Receiver";
    $('[data-view="receiver"]').hidden = false;
  }
  const uart = globalThis.SV_UART;
  if (uart) {
    views.uart = "UART";
    $('[data-view="uart"]').hidden = false;
  }
  const fresh = (view) => ({
    view,
    corner: view === "preload" ? "ss" : "tt",
    prep: "original",
    copy: "1",
    pulse: "base-1380",
    site: "low",
    pad: "legacy",
    run: "base",
    grid: "10",
    extra: "0",
    zoom: "full",
    focus: "project",
    byte: "25",
    speed: "0",
    drive: "high-current",
    mesh: "base",
  });
  const formats = new Map();
  function n(value, digits = 3) {
    if (value == null || !Number.isFinite(value)) return "—";
    if (!formats.has(digits))
      formats.set(digits, new Intl.NumberFormat("en-US", { maximumFractionDigits: digits }));
    return formats
      .get(digits)
      .format(value === 0 ? 0 : value)
      .replace("-", "−");
  }
  const absent = "—";
  const ps = (v, k = 3) => (v == null ? absent : n(v / 1000, k));
  const bit = (k) => k * 8 + 1;
  const voice = { good: "Correct", wrong: "Wrong", invalid: "Invalid", ambiguous: "Unclear" };
  const groups = {
    capture: ["corner", "prep", "copy", "pulse", "zoom"],
    preload: ["corner", "prep", "copy"],
    rank: ["corner", "copy", "prep", "grid", "extra"],
    receiver: ["corner", "drive", "copy", "mesh", "zoom"],
    uart: ["speed", "byte"],
    clock: ["corner", "pad", "site", "run", "focus"],
  };
  function urlState() {
    const fields = new URLSearchParams(location.hash.slice(1));
    const v = pick(views, fields.get("view"), "capture");
    const s = fresh(v);
    for (const key of groups[v]) if (fields.has(key)) s[key] = fields.get(key);
    return s;
  }
  let s = urlState(),
    current,
    move,
    download,
    summary,
    frame;
  const pair = () => lanes[+s.copy - 1];
  const key = () => s.corner + (s.prep === "patient" ? "-capture" : "");
  const clkKey = () => [s.site, s.pad, s.corner].join("-");
  function normalize() {
    s.view = pick(views, s.view, "capture");
    for (const [field, dict] of Object.entries({
      corner: cornerNames,
      prep: namesOf,
      copy: { 1: 1, 2: 1 },
      pad: { legacy: 1, current: 1 },
      site: d.paths.sites,
      run: runsOf,
      grid: d.grid.grids["0"],
      extra: d.grid.grids,
      zoom: { full: 1, edge: 1, read: 1 },
      focus: stageNames,
      byte: uart?.slots ?? {},
      speed: uart?.speeds ?? {},
      mesh: receiver?.meshes ?? {},
      drive: receiver?.sources(pick(cornerNames, s.corner, "tt")) ?? {},
    })) {
      s[field] = pick(dict, s[field], fresh(s.view)[field]);
    }
    if (s.view === "capture" || s.view === "rank") {
      if (s.prep === "extended" || !(key() in d.capture)) s.prep = "original";
      const group = d.capture[key()].trials;
      const fallback = {
        tt: "base-1380",
        ff: "base-0940",
        ss: s.prep === "original" ? "base-5000" : "base-2360",
      }[s.corner];
      s.pulse = pick(group, s.pulse, pick(group, fallback, "base-5000"));
    }
  }
  function save() {
    const part = new URLSearchParams({ view: s.view });
    for (const k of groups[s.view]) part.set(k, s[k]);
    const hash = "#" + part;
    if (location.hash !== hash) history.replaceState(null, "", hash);
  }
  const pill = (k, val, txt) =>
    `<button type="button" data-choose="${k}" data-pick="${val}" aria-pressed="${s[k] === val}">${txt}</button>`;
  const option = (field, title, dict) =>
    `<label>${title}<select id="${field}" data-field="${field}">${Object.entries(dict)
      .map(
        ([value, label]) =>
          `<option value="${value}" ${value === s[field] ? "selected" : ""}>${label}</option>`,
      )
      .join("")}</select></label>`;
  const smallLink = (url, text) => `<a class="go" href="${url}">${text} ↗</a>`;
  const source = (run, name, hash) =>
    `<div class="ledger">${smallLink(`${repo}/blob/${run.commit}/${dir}/${name}`, "Raw waveform")}${smallLink(`${repo}/actions/runs/${run.run}`, "Build log")}<span title="${hash}">SHA-256&nbsp; ${hash.slice(0, 12)}…</span></div>`;
  const button = (target, text, attrs = "") =>
    `<button type="button" data-open="${target}" ${attrs} class="linkButton">${text} →</button>`;
  const meta = (title, rows) =>
    `<h3>${title}</h3><dl>${rows.map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`).join("")}</dl>`;
  const prepOptions = () =>
    Object.fromEntries(
      Object.entries(namesOf).filter(
        ([k]) =>
          k === "original" ||
          s.view === "preload" ||
          (k === "patient" && d.capture[s.corner + "-capture"]),
      ),
    );
  function toolbar(extras, showCopy = true) {
    const corner = option(
      "corner",
      "Corner",
      Object.fromEntries(Object.entries(cornerNames).map(([k, v]) => [k, `${v} · ${k.toUpperCase()}`])),
    );
    const copy = showCopy ? option("copy", "Replicas", { 1: "Pair 1", 2: "Pair 2" }) : "";
    const prep =
      ["clock", "receiver"].includes(s.view) || Object.keys(prepOptions()).length < 2
        ? ""
        : option("prep", "Preparation", prepOptions());
    filters.innerHTML = `<div class="rowFilters">${corner}${prep}${copy}${extras}
   <div class="actions"><button class="primary" type="button" id="download" title="Export all ${views[s.view].toLowerCase()} records"><svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1v9M4 6l4 4 4-4M2 10v4h12v-4"/></svg>Export CSV</button><button class="reset" type="button" id="reset">Reset</button></div></div>`;
  }
  const strip = (items) =>
    `<section aria-label="Selected result" class="facts">${items.map(([k, v, h]) => `<div><span>${k}</span><strong>${v}</strong><small>${h}</small></div>`).join("")}</section>`;
  const table = (head, rows, label, cls = "") =>
    `<table aria-label="${label}" class="${cls}"><thead><tr>${head.map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows
      .map(
        (row) =>
          `<tr><th scope="row">${row[0]}</th>${row
            .slice(1)
            .map((v) => `<td>${v}</td>`)
            .join("")}</tr>`,
      )
      .join("")}</tbody></table>`;
  const keyColor = (i, text) => `<span class="${i ? "skew" : "binary"}">${text}</span>`;
  function buildPlot(title, sub, channels, domain, initial, markers, scale, context, extra = "") {
    current = { channels, domain, initial, markers, scale, context };
    return `<section class="card plot">
 <div class="sectionTitle"><div><h2>${title}</h2><p>${sub}</p></div>${extra}</div>
 <div id="scope"></div><div class="timeRead"><label for="cursor">Time</label><input type="range" id="cursor" step="1" aria-label="Time cursor in picoseconds"><output id="at" for="cursor"></output></div>
 <p class="hint">${context}</p>
 </section>`;
  }
  function at(x, points) {
    let a = 0,
      b = points.length - 1;
    if (x < points[a][0] || x > points[b][0]) return null;
    while (b - a > 1) {
      const mid = Math.floor((a + b) / 2);
      if (points[mid][0] <= x) a = mid;
      else b = mid;
    }
    const [t, u] = points[a],
      [v, w] = points[b];
    return u + ((w - u) * (x - t)) / (v - t);
  }
  function tickStep(start, end, count) {
    const rough = (end - start) / count,
      unit = 10 ** Math.floor(Math.log10(rough));
    return [1, 2, 2.5, 5, 10].map((t) => t * unit).find((t) => t >= rough);
  }
  function draw() {
    if (!current || !$("#scope")) return;
    const {
      channels,
      domain: [start, end],
      scale,
      markers,
    } = current;
    const scope = $("#scope"),
      slider = $("#cursor");
    const width = Math.floor(scope.clientWidth);
    if (width < 100) return;
    const compact = width < 540,
      small = width < 355;
    const left = small ? 59 : compact ? 73 : 97,
      right = small ? 31 : compact ? 44 : 60;
    const top = 30,
      pitch = compact ? 48 : 52,
      height = top + pitch * channels.length + 24;
    const xw = width - left - right,
      x = (t) => left + ((t - start) * xw) / (end - start);
    const base = (i) => top + pitch * i + pitch - 9,
      y = (i, v) => base(i) - ((pitch - 17) * v) / scale;
    const step = tickStep(start, end, Math.max(4, Math.floor(xw / (compact ? 49 : 69))));
    const grid = [];
    for (let tick = Math.ceil(start / step) * step; tick <= end; tick += step) {
      grid.push(
        `<line class="vert" x1="${x(tick)}" y1="${top - 3}" x2="${x(tick)}" y2="${height - 23}"/><text x="${x(tick)}" y="${height - 6}" text-anchor="middle">${n(tick, 1)}</text>`,
      );
    }
    const controls = channels.map(([name, short, pts, highlight], i) => {
      const coords = pts.map(([t, v]) => `${x(t / 1000).toFixed(2)},${y(i, v).toFixed(2)}`).join(" ");
      return `<g class="${highlight ? "focusSeries" : "trace"}">
    <text class="channel" x="0" y="${base(i) - 12}">${compact ? short : name}</text>
    ${[0, 1].map((f) => `<text class="level" x="${left - 6}" y="${y(i, f * scale) + 4}" text-anchor="end">${f}</text><line class="guide" x1="${left}" x2="${width - right}" y1="${y(i, f * scale)}" y2="${y(i, f * scale)}"/>`).join("")}
    <polyline class="voltage" points="${coords}" clip-path="url(#window)"/>
    <text data-read="${i}" x="${width}" y="${base(i) - 12}" text-anchor="end"></text>
    <circle data-point="${i}" r="3.25"/>
    </g>`;
    });
    const notes = markers
      .filter(([time]) => start <= time && time <= end)
      .map(
        ([time, name, abbrev]) =>
          `<line class="edge" x1="${x(time)}" x2="${x(time)}" y1="19" y2="${height - 23}"/><text class="pinLabel" x="${x(time)}" y="13" text-anchor="${x(time) < left + 35 ? "start" : x(time) > width - right - 35 ? "end" : "middle"}">${compact ? abbrev : name}</text>`,
      )
      .join("");
    scope.innerHTML = `<svg width="${width}" height="${height}" role="img" aria-label="Normalized pin voltages versus time in picoseconds, from ${n(start)} to ${n(end)}. ${channels.map((c) => c[0]).join(", ")}."><defs><clipPath id="window"><rect x="${left}" y="${top - 3}" width="${xw}" height="${height - top - 20}"/></clipPath></defs>${grid.join("")}${notes}<line id="needle" y1="${top - 4}" y2="${height - 23}"/>${controls.join("")}<text x="0" y="${height - 6}">ps</text></svg>`;
    slider.min = Math.ceil(start);
    slider.max = Math.floor(end);
    const spots = all("[data-point]"),
      values = all("[data-read]"),
      needle = $("#needle");
    move = (t) => {
      t = Math.max(+slider.min, Math.min(+slider.max, Math.round(t)));
      current.initial = t;
      slider.value = t;
      needle.setAttribute("x1", x(t));
      needle.setAttribute("x2", x(t));
      const levels = [];
      channels.forEach(([k, short, points], i) => {
        const v = at(t * 1000, points);
        const value = v == null ? absent : (v / scale).toFixed(2).replace("-0.00", "0.00");
        values[i].textContent = value;
        spots[i].style.display = v == null ? "none" : "";
        spots[i].setAttribute("cx", x(t));
        spots[i].setAttribute("cy", y(i, v));
        levels.push(k + " " + value);
      });
      slider.setAttribute("aria-valuetext", n(t) + " ps, " + levels.join(", "));
      $("#at").textContent = n(t) + " ps";
    };
    slider.oninput = () => move(+slider.value);
    function pointer(ev) {
      const px = ev.clientX - scope.getBoundingClientRect().left - left;
      move(start + ((end - start) * px) / xw);
    }
    scope.onpointerdown = (ev) => {
      scope.setPointerCapture(ev.pointerId);
      pointer(ev);
    };
    scope.onpointermove = (ev) => {
      if (ev.pointerType === "mouse" || scope.hasPointerCapture(ev.pointerId)) pointer(ev);
    };
    move(current.initial);
  }
  const showCode = (status) => `<span class="state ${status}">${voice[status] ?? status}</span>`;
  const stageNames = {
    pad: "External pin",
    p2c: "Level shifter",
    ctrl_input: "Controller",
    ctrl_gate: "Half select",
    spine_drive: "Spine driver",
    mux_input: "Mux input",
    mux_gate: "Mux gate",
    mux_drive: "Local buffer",
    slot_input: "Slot input",
    slot_gate: "Slot gate",
    project: "Project pin",
  };

  function readings(group) {
    return Object.entries(group.trials).sort(
      (a, b) => a[1].period_ps - b[1].period_ps || a[1].quality.localeCompare(b[1].quality),
    );
  }
  function observation(trial, lane) {
    const label = trial.outcomes[lane].target;
    const [, , one, two] = trial.states[bit(lane)];
    return !trial.qualified
      ? "Invalid"
      : one === two && one != null
        ? `${one} · ${voice[label].toLowerCase()}`
        : "Ambiguous";
  }
  function bound(v) {
    return v.status === "resolved"
      ? `${n(v.last_failure_ps)}–${n(v.first_pass_ps)}`
      : v.status === "bad_guard"
        ? "Guard failed"
        : "Unresolved";
  }
  function interval(v) {
    const pair = v.binary_minus_skew_ps;
    return pair ? pair.map((x) => n(x)).join("–") + " ps" : "Unresolved";
  }
  function scopeTrial(r, title, initial, extra = "") {
    const [lo, hi] = pair(),
      p = r.period_ps;
    const signals = r.traces;
    const channels = [["Input clock", "CLK", signals.clk, false]];
    for (const [i, l] of [lo, hi].entries()) {
      const label = i ? "S" : "B";
      for (const [key, word] of [
        ["CLK", "clk"],
        ["D", "D₁"],
        ["Q", "Q₁"],
      ]) {
        channels.push([names[i] + " " + word, label + " " + word, signals[bit(l) + "_" + key], !!i]);
      }
    }
    const limits = { full: [-450, p + 3440], edge: [p - 520, p + 1280], read: [p + 2450, p + 3440] };
    const markers = [
      [0, "Launch", "1st"],
      [p, "Capture", "2nd"],
      [p + 2700, "Read 1", "R1"],
      [p + 3300, "Read 2", "R2"],
    ];
    return buildPlot(
      title,
      "Voltage / VDD · Time from the first project edge",
      channels,
      limits[s.zoom],
      s.zoom === "read" ? p + 2700 : s.zoom === "edge" ? p + 440 : initial,
      markers,
      10000,
      "B is Binary. S is Skew. D is the data input and Q is the stored bit. Move the cursor or use the arrow keys. Values between display points are interpolated.",
      extra ||
        `<div class="segment" role="group" aria-label="Time window">${pill("zoom", "full", "Full")}${pill("zoom", "edge", "Edge")}${pill("zoom", "read", "Reads")}</div>`,
    );
  }
  function capture() {
    const group = d.capture[key()],
      raw = group.trials,
      r = raw[s.pulse],
      p = r.period_ps;
    const v = group.verdict,
      compare = v.pairs[+s.copy - 1];
    const chosen = pair(),
      [b, h] = chosen;
    const gap = interval(compare);
    const split = r.outcomes[h].target === "good" && r.outcomes[b].target === "wrong";
    const ok = r.qualified,
      check = ok ? "Qualified" : "Excluded";
    const nav = Object.fromEntries(
      readings(group).map(([k, v]) => [
        k,
        `${n(v.period_ps)} ps${v.quality === "fine" ? " · tight" : ""}${v.period_ps === 5000 ? " · guard" : ""}`,
      ]),
    );
    toolbar(option("pulse", "Pulse spacing", nav));
    const corrected = key().endsWith("-capture");
    summary =
      "Compare two implementations of the same update. Bit 1 should go from 1 to 0 on the second pulse.";
    const guardFail = !raw["base-5000"].qualified;
    const failed = guardFail && s.corner === "ss" && !corrected;
    const status = failed
      ? "The 5,000 ps guard failed. Three of four target registers missed the initial load."
      : !ok
        ? "Initial, reference or clock checks failed. Both outcomes are excluded."
        : split
          ? "Skew stored the required zero. Binary held a one."
          : chosen.every((l) => r.outcomes[l].target === "good")
            ? "Both circuits stored the expected zero."
            : chosen.every((l) => r.outcomes[l].target === "wrong")
              ? "Both circuits held a one."
              : "The two stored bits require separate interpretation.";
    const lanesNow = chosen.map((l, i) => [
      keyColor(i, names[i] + " " + l),
      ...r.states[bit(l)].map((x) => x ?? absent),
    ]);
    const bounds = chosen.map((l, i) => [
      keyColor(i, names[i]),
      bound(v.lanes[l]),
      showCode(r.outcomes[l].low),
    ]);
    const errors = [
      [r.preload_or_launch, "Preload or launch"],
      [r.controls, "Reference"],
      [r.malformed, "Clock"],
    ]
      .filter(([a]) => a.length)
      .map(([a, name]) => `<p class="hint">${name} errors at ${a.join(", ")}.</p>`)
      .join("");
    const stats = strip([
      ["Binary · lane " + b, observation(r, b), "Bit 1 at both reads"],
      ["Skew · lane " + h, observation(r, h), "Bit 1 at both reads"],
      ["Binary minus Skew", gap, "Failure boundary · pair " + s.copy],
    ]);
    const side = `<section class="card aside">
 <h2>What the registers stored</h2><p>${status}</p>
 ${table(["Bit 1", "Start", "First", "R1", "R2"], [["Expected", 1, 1, 0, 0], ...lanesNow], "Expected and observed states")}
 <p class="hint">R1 and R2 are 2,700 and 3,300 ps after the second input edge.</p>
 ${meta("Trial checks", [
   ["Eligibility", check],
   ["Local clocks", r.malformed.length ? "Failed" : "36 ordered"],
   ["Reference states", ok ? "28 passed" : "See errors"],
   ["DC recovery", r.solver ? "True GMIN" : "None"],
 ])}
 ${errors}
 ${failed ? button("preload", "Inspect the missed load") : ""}
 <h3>Period boundary and low bit</h3>${table(["Circuit", "Bracket (ps)", "Bit 0"], bounds, "Period boundary and low bit")}
 <p class="hint">Each bracket spans the last failure to the first pass. A low-bit error defeats a two-bit claim.</p>
 </section>`;
    const steps = readings(group)
      .map(
        ([
          k,
          t,
        ]) => `<button type="button" data-trial="${k}" aria-pressed="${s.pulse === k}" aria-label="${n(t.period_ps)} ps, ${t.quality}, Binary ${t.outcomes[b].target}, Skew ${t.outcomes[h].target}">
 <span>${n(t.period_ps)}${t.quality === "base" ? "" : "*"}</span>
 ${chosen.map((lane, i) => `<i class="${t.outcomes[lane].target} ${i ? "alt" : ""}">${{ good: "Pass", wrong: "Fail", ambiguous: "Unclear", invalid: "Invalid" }[t.outcomes[lane].target]}</i>`).join("")}</button>`,
      )
      .join("");
    const panel = `<section class="card below">
 <div class="sectionTitle"><h2>All ${readings(group).length} trials at this corner</h2>${button("rank", "Compare timing models")}</div>
 <p class="hint">Choose a spacing in ps. Each column shows Binary above Skew. The two rows show the bit-1 verdict. * marks the tighter solver.</p>
 <div class="trials">${steps}</div>
 ${source(group.run, r.name, r.source)}
 </section>`;
    const notes = `<section class="card below"><h2>What this tests</h2>
 <p>With A = 205 and a preload of 2, the low byte of 21 × A + 25 × Q advances from 2 to 3 to 28. This 458-cell simulation keeps 36 registers, including four low-bit paths and four bit-1 outputs. The test observes two bits of each answer.</p>
 <p>The project input uses ideal ramps. The ${corrected ? "revised sequence gives each command an 8 ns lead" : "original load command has a 2.5 ns lead"}. The clock path outside the project is a separate experiment. ${button("clock", "Follow the clock")}</p>
 <details><summary>Supply integral and display precision</summary><p>The retained core drew ${n(r.rail_aj / 1e6, 6)} pJ during ${n(r.window_ps[1] - r.window_ps[0])} ps. This is a simulation integral over the whole retained circuit. It cannot identify per-lane energy or support comparisons between unequal windows.</p><p>Every display point uses time in fs and the local supply. The piecewise linear display stays within 0.17% of VDD at the saved time grid. Full precision traces determine every decision.</p></details>
 </section>`;
    node.innerHTML =
      stats +
      `<div class="pair">${scopeTrial(r, "Two pulses, " + n(p) + " ps apart", p + 760)}${side}</div>` +
      panel +
      notes;
    download = () => [
      [
        "group",
        "corner",
        "prep",
        "period_ps",
        "solver",
        "lane",
        "method",
        "qualified",
        "b1_pre",
        "b1_first",
        "b1_read1",
        "b1_read2",
        "target",
        "low",
        "rail_aj",
        "window_ps",
        "source_sha256",
        "run",
        "evidence",
      ],
      ...Object.entries(d.capture).flatMap(([name, g]) =>
        readings(g).flatMap(([, t]) =>
          Object.keys(t.outcomes).map((l) => [
            name,
            name.slice(0, 2),
            name.includes("-") ? "patient" : "original",
            t.period_ps,
            t.quality,
            l,
            [10, 13].includes(+l) ? "binary" : "skew",
            t.qualified,
            ...t.states[bit(l)],
            t.outcomes[l].target,
            t.outcomes[l].low,
            t.rail_aj,
            t.window_ps[1] - t.window_ps[0],
            t.source,
            g.run.run,
            "reduced_circuit_simulation",
          ]),
        ),
      ),
    ];
  }

  function preload() {
    toolbar("");
    const id = s.prep + "-" + s.corner + "-base";
    const r = d.preload[id],
      refs = Object.values(r.lanes).map((g) => g.stored);
    const count = refs.filter((v) => v === 1).length;
    const fail = count < 4;
    const desc = fail
      ? "The initial word was wrong before the short pulses began."
      : "All four target registers held the intended one before launch.";
    const note =
      s.prep === "extended"
        ? "This version moved the final launch alone. It kept the short load lead."
        : s.prep === "patient"
          ? "This version allows 8 ns before each command’s own edge."
          : "The original load command precedes its edge by 2.5 ns.";
    summary =
      "Check the initial load of bit 1. The intended word is 2, so all four target bits should be one.";
    const channels = pair().flatMap((k, i) =>
      ["clk", "D₁", "Q₁"].map((m, j) => [
        names[i] + " " + m,
        (i ? "S " : "B ") + m,
        r.lanes[k].samples.map((v) => [v[0], v[j + 1]]),
        !!i,
      ]),
    );
    const lead = r.load_ps - 3000;
    const plot = buildPlot(
      "Loading the starting word",
      "Voltage / VDD · Time from the load edge at the project input",
      channels,
      [-lead - 200, 1550],
      Math.round(r.lanes[pair()[0]].local_clock_fs / 1000 - r.load_ps),
      [
        [-lead, "Load command", "Data"],
        [0, "Load clock", "CLK"],
      ],
      1000,
      "B is Binary. S is Skew. Each trace uses the nearest saved sample to a 25 ps grid. The initial and delayed versions have identical load timing.",
    );
    const rows = Object.entries(r.lanes).map(([lane, y]) => [
      keyColor([11, 12].includes(+lane), `${[10, 13].includes(+lane) ? "Binary" : "Skew"} ${lane}`),
      ps(y.lead_fs),
      y.stored ?? absent,
    ]);
    const side = `<section class="card aside"><h2>${fail ? "Initial state failed" : "Initial state passed"}</h2><p>${desc} ${note}</p>
 ${table(["Lane", "D lead (ps)", "Bit 1"], rows, "Lead relative to each local clock and stored bits")}
 <p class="hint">Positive lead means D crossed half supply before the local clock. A crossing alone cannot establish setup.</p>
 ${meta("Checkpoints", [
   ["Present data", "3,000 ps"],
   ["Load edge", n(r.load_ps) + " ps"],
   ["Read stored Q", n(r.preload_check_ps) + " ps"],
   ["Launch", n(r.launch_ps) + " ps"],
 ])}
 <p>This separate eight-register check uses 50 ps ramps. The capture sweep uses 36 registers and a 250 ps ramp.</p>
 ${s.prep === "patient" ? button("preload", "Compare original timing", 'data-prep="original"') : button("preload", "Give each command 8 ns", 'data-prep="patient"')}
 </section>`;
    const groups = Object.keys(namesOf).map((pr) => {
      const x = d.preload[pr + "-" + s.corner + "-base"];
      return [
        pill("prep", pr, namesOf[pr]),
        ...[10, 11, 12, 13].map((k) => x.lanes[k].stored ?? absent),
      ];
    });
    node.innerHTML =
      strip([
        ["Stored a one", count + " of 4", "Across all four targets"],
        ["Load lead", n(lead / 1000) + " ns", "Data to project clock"],
        ["Final launch", n(r.launch_ps / 1000) + " ns", "From reset start"],
      ]) +
      `<div class="pair">${plot}${side}</div><section class="card below">
    <h2>Preload under each preparation</h2>${table(["Preparation", "10", "11", "12", "13"], groups, "Stored bit by lane and preparation", "preparations")}
    ${source(r.run, r.name, r.source_sha256)}
  </section>`;
    download = () => [
      [
        "preparation",
        "corner",
        "lane",
        "input_load_ps",
        "local_clock_fs",
        "lead_fs",
        "stored",
        "preload_check_ps",
        "launch_ps",
        "source_sha256",
        "run",
        "evidence",
      ],
      ...Object.entries(d.preload).flatMap(([id, t]) =>
        Object.entries(t.lanes).map(([k, z]) => [
          ...id.split("-").slice(0, 2),
          k,
          t.load_ps,
          z.local_clock_fs,
          z.lead_fs,
          z.stored,
          t.preload_check_ps,
          t.launch_ps,
          t.source_sha256,
          t.run.run,
          "reduced_circuit_simulation",
        ]),
      ),
    ];
  }
  function ranking() {
    const g = d.grid;
    const choices = (o) => Object.fromEntries(Object.keys(o).map((x) => [x, x + " ps"]));
    toolbar(
      option("extra", "Added error", choices(g.grids)) +
        option("grid", "Grid step", choices(g.grids["0"])),
    );
    const idx = +s.copy - 1;
    const r = d.timing[s.corner + "-" + s.copy],
      b = d.capture[key()].verdict.pairs[idx];
    const t = pair().map((k) => d.delays[s.corner][k]);
    const limit = g.grids[s.extra][s.grid],
      room = g.room_after_25ps_fs[s.corner],
      left = room - 2000 * +s.extra;
    const gridData = limit.feasible
      ? `${limit.minimum} settings cover all twelve intervals on this grid. The additional margin is ${ps(limit.additional_slack_fs)} ps.`
      : `This grid cannot reach ${limit.outside.length} of the twelve intervals. No complete set exists.`;
    summary =
      "Compare the worst held path with one reachable transition. Shorter modeled periods are better.";
    const max =
      Math.ceil(
        Math.max(r.held_first_fs, r.held_second_fs, r.directed_first_fs, r.directed_second_fs) / 500000,
      ) * 500000;
    const bars = [
      ["Held command", "held"],
      ["Selected transition", "directed"],
    ]
      .map(([group, k]) => {
        const series = ["first", "second"].map((s, i) => {
          const fs = r[k + "_" + s + "_fs"];
          return `<div class="barItem">${keyColor(i, names[i])}<div><span style="width:${(100 * fs) / max}%" class="${i ? "blueBar" : "inkBar"}"></span></div><span>${ps(fs)}</span></div>`;
        });
        return `<div class="barSet"><h3>${group}</h3>${series.join("")}</div>`;
      })
      .join("");
    const describe =
      r.held_pick === r.directed_pick
        ? "The two questions give the same winner."
        : "The choice reverses. Different paths limit the two tests.";
    const rows = names.map((name, i) => [
      keyColor(i, name),
      t[i].sdf_d_fs.map((x) => ps(x)).join("–"),
      ps(t[i].transient_d_fs),
    ]);
    const margin = g.intersection_fs[s.corner];
    const winner = (v) => (v === "first" ? "Binary" : v === "second" ? "Skew" : "Tie");
    const candidateEvidence = `<section class="card">
  <h2>Required period (ps)</h2><p class="hint">${describe}</p>${bars}
  <div class="axis"><span>0</span><span>${ps(max / 2)}</span><span>${ps(max)} ps</span></div>
  <p>Choosing ${winner(r.held_pick)} for the directed path adds ${ps(Math.abs(r.directed_gap_fs))} ps. Choosing ${winner(r.directed_pick)} for the held maximum adds ${ps(Math.abs(r.held_gap_fs))} ps.</p>
  <p class="hint">OpenSTA timing at pair ${s.copy} includes setup and 250 ps uncertainty. Capture uses actual modeled Q under a specified pulse shape. These endpoints have different meanings.</p>
  ${smallLink(repo + "/blob/main/asic/recurrence/records/contrasts.csv", "All timing contrasts")}</section>`;
    const other = `<section class="card aside"><h2>Check the data arrival</h2>
 <p>Compare propagation to D after removing setup and clock uncertainty from the SDF interval.</p>
 ${table(["Circuit", "SDF (ps)", "D (ps)"], rows, "Data arrival from SDF and transistor simulation")}
 <p class="hint">The transistor values use the eight-register model with a wide pulse pair and matched clock ramp.</p>
 <h3>Second-edge outcome</h3><p>${b.order === "unresolved" ? "The guard failed in this preparation. No order can be inferred." : `The capture boundary favors ${b.order === "skew" ? "Skew" : "Binary"} by ${interval(b)} in this pair.`}</p>
 ${button("capture", "View stored values")}
 </section>`;
    node.innerHTML =
      strip([
        ["Held timing", winner(r.held_pick), "Worst setup path"],
        ["Directed timing", winner(r.directed_pick), "Bit 0 to bit 1"],
        ["Boundary difference", interval(b), "Binary minus Skew"],
      ]) +
      `<div class="pair">${candidateEvidence}${other}</div>
  <div class="pair">
   <section class="card"><h2>Is there a common test spacing?</h2>
    <p>Both copies and both static estimates at this corner overlap from ${ps(margin[0])} to ${ps(margin[1])} ps before allowances. A 25 ps radius plus ${s.extra} ps of acquisition error on each side leaves ${ps(left)} ps. ${left <= 0 ? "No common spacing remains." : "A positive interval remains before rounding to a grid."}</p>
    ${table(
      ["Condition", "Intersection (ps)", "Room (ps)"],
      Object.keys(cornerNames).map((c) => [
        cornerNames[c],
        g.intersection_fs[c].map((t) => ps(t)).join("–"),
        ps(g.room_after_25ps_fs[c] - 2000 * +s.extra),
      ]),
      "Simulated shared intervals and allowance",
    )}
    <p class="hint">Static estimates for an ideal clock include setup and uncertainty. These calculations do not account for external pulse distortion.</p>
   </section>
   <section class="card aside"><h2>Multiple spacings</h2><p>${gridData}</p>
   ${limit.feasible ? `<p class="numbers">${limit.settings_ps.map((v) => n(v)).join(" · ")} ps</p>` : ""}
   <p class="hint">Each interval needs one member of the set. The twelve intervals cover three corners, two copies and two timing models. These are simulation inputs only.</p>
   ${smallLink(repo + "/blob/main/bench/feedback/windows.json", "Complete sensitivity grid")}
   </section>
  </div>`;
    const labels = Object.keys(r);
    download = () => [
      [...labels, "evidence"],
      ...Object.values(d.timing).map((x) => [...labels.map((k) => x[k]), "asic_model"]),
    ];
  }

  const transmitted = (z) =>
    z.status === "pair"
      ? "Pair"
      : z.status === "incomplete_swing"
        ? "Partial swing"
        : z.rises_fs.length === 1
          ? "One rise"
          : z.rises_fs.length + " rises";
  function clock() {
    const group = clkKey(),
      key = "route-" + group + "-" + s.run,
      v = d.paths.cases[key];
    const report = d.paths.comparisons[group],
      site = d.paths.sites[s.site];
    const terminal = v.probe.project,
      pad = v.probe.pad;
    toolbar(
      option("pad", "Input cell", { legacy: "Earlier", current: "Project era" }) +
        option("site", "Site score", { low: "Low · stub 26", high: "High · stub 34" }) +
        option("run", "Model", runsOf),
      false,
    );
    summary =
      "Follow two input pulses through a historical Tiny Tapeout clock path with a hypothetical SV5 load.";
    const pins = ["pad", "p2c", "ctrl_input", "ctrl_gate", "spine_drive", "project"];
    if (!pins.includes(s.focus)) pins.splice(4, 0, s.focus);
    const tracks = pins.map((pin) => [
      stageNames[pin],
      {
        pad: "Pad",
        p2c: "P2C",
        ctrl_input: "Ctrl in",
        ctrl_gate: "AND",
        spine_drive: "Spine",
        project: "End",
        mux_input: "Mux in",
        mux_gate: "Mux",
        mux_drive: "Buf",
        slot_gate: "Slot",
        slot_input: "Slot in",
      }[pin],
      v.traces[pin],
      pin === s.focus,
    ]);
    const first = (t) => (t.rises_fs[0] - 16500000) / 1000;
    const p = pad.period_fs / 1000;
    const cursor = first(v.probe[s.focus]);
    const scope = buildPlot(
      "Clock delivery to " + site.wire,
      "Fraction of local supply · Time from the first pad edge",
      tracks,
      [-500, Math.ceil((terminal.falls_fs.at(-1) - 16500000) / 1000) + 650],
      Number.isFinite(cursor) ? cursor : p,
      [
        [0, "Pad 1", "1st"],
        [p, "Pad 2", "2nd"],
      ],
      10000,
      "P2C is the pad output. The AND gate selects one half of the carrier. End is the loaded project pin. Select a stage to follow its voltage.",
      option("focus", "Trace", stageNames),
    );
    const firstIssue = Object.keys(stageNames).find((k) => v.probe[k].status !== "pair");
    const fail = firstIssue !== undefined;
    const gap = v.probe.ctrl_input.levels_per_mille?.[1];
    const code = terminal.status === "pair";
    const prefix = code ? "Both pulses arrived" : "Pulse pair lost";
    const reason = fail
      ? `The first incomplete pair is at the ${stageNames[firstIssue].toLowerCase()}.${gap > 200 ? " Between pulses the voltage falls to " + n(gap / 10) + "% of supply. The required low is 20% or less." : ""}`
      : "Every monitored stage shows two ordered cycles and sufficient swing. Register capture is a separate check.";
    const spacing = terminal.period_fs;
    const stats = strip([
      ["At the pad", ps(pad.period_fs) + " ps", "Rising-edge separation"],
      [
        "At the project pin",
        code ? ps(spacing) + " ps" : transmitted(terminal),
        code ? "Rising-edge separation" : "No usable interval",
      ],
      [
        "Difference",
        code ? ps(spacing - pad.period_fs) + " ps" : "Unresolved",
        code ? "Project minus pad" : "Two rises required",
      ],
    ]);
    const tableRows = Object.keys(runsOf).map((k) => {
      const a = d.paths.cases["route-" + group + "-" + k].probe.project;
      return [pill("run", k, runsOf[k]), transmitted(a), ps(a.period_fs)];
    });
    const side = `<section class="card aside"><h2>${prefix}</h2><p>${reason}</p>
 ${meta("At the project pin", [
   ["Wide-pulse guard", v.guard ? "Passed" : "Failed"],
   ["Rise / fall count", terminal.rises_fs.length + " / " + terminal.falls_fs.length],
   ["First high", terminal.highs_fs ? ps(terminal.highs_fs[0]) + " ps" : absent],
   ["Between highs", code ? ps(terminal.low_fs) + " ps" : absent],
   ["Second high", terminal.highs_fs ? ps(terminal.highs_fs[1]) + " ps" : absent],
 ])}
 <h3>Same input, changed path</h3>${table(["Model", "Arrival", "Gap (ps)"], tableRows, "Timing at the project terminal", "models")}
 <p class="hint">The nominal and finer runs ${report.stable ? "agree" : "disagree"} on delivery.${report.eligible ? " Maximum interval shift is " + ps(report.biggest_shift_fs) + " ps." : ""}</p>
 </section>`;
    const pathTable = Object.entries(stageNames).map(([k, m]) => {
      const x = v.probe[k];
      return [
        pill("focus", k, m),
        transmitted(x),
        x.rises_fs.length,
        x.levels_per_mille ? n(x.levels_per_mille[1] / 10) + "%" : absent,
      ];
    });
    node.innerHTML =
      stats +
      `<div class="pair">${scope}${side}</div>
  <div class="pair"><section class="card"><h2>Where the pulse changed</h2>
    ${table(["Stage", "Shape", "Rises", "Valley"], pathTable, "Pulse survival by stage", "stages")}
    <p class="hint">Valley is the lowest level between detected highs. No valley is reported for a single rise.</p>${source(v.run, v.name, v.source)}
   </section><section class="card aside">
    <h2>How to read this comparison</h2><p>Eight of twelve primary cases delivered a pair at both resolutions. The other four used the earlier pad at fast or typical conditions. Across all five settings, 44 of 60 traces carried a pair.</p>
    <p>The path follows TT0004 geometry. The two locations have the lowest and highest passive wire scores among 40 populated sites. The hypothetical project load and two pad schematics are diagnostic choices.</p>
    <p>The circuit omits the package, board and supply noise. A later shuttle can have different routing, pin cells and selection logic. This model cannot set a laboratory clock.</p>
    ${smallLink(repo + "/blob/main/characterization/carrier/delivery.md", "Selection and pulse rules")}
    ${receiver ? "<br>" + button("receiver", "Inspect register outcomes") : ""}
   </section></div>`;
    download = () => [
      [
        "trial",
        "stage",
        "guard",
        "status",
        "rise_count",
        "fall_count",
        "period_fs",
        "high1_fs",
        "low_fs",
        "high2_fs",
        "valley_per_mille",
        "source_sha256",
        "run",
        "evidence",
      ],
      ...Object.entries(d.paths.cases).flatMap(([k, z]) =>
        Object.entries(z.probe).map(([j, x]) => [
          k,
          j,
          z.guard,
          x.status,
          x.rises_fs.length,
          x.falls_fs.length,
          x.period_fs,
          x.highs_fs?.[0],
          x.low_fs,
          x.highs_fs?.[1],
          x.levels_per_mille?.[1],
          z.source,
          z.run.run,
          "historical_carrier_simulation",
        ]),
      ),
    ];
  }
  function render() {
    normalize();
    current = null;
    move = null;
    const open = {
      capture,
      preload,
      rank: ranking,
      clock,
      receiver: () => {
        summary =
          "Compare an imposed clock waveform with a connected circuit at the same external spacing.";
        download = receiver.show({
          s,
          node,
          n,
          ps,
          toolbar,
          option,
          strip,
          table,
          meta,
          source,
          smallLink,
          repo,
          scopeTrial,
          showCode,
          button,
        });
      },
      uart: () => {
        summary = "Decode the 12 MHz FPGA demonstration from its simulated serial pin transitions.";
        download = uart.serial({
          s,
          n,
          filters,
          node,
          option,
          pill,
          strip,
          table,
          meta,
          smallLink,
          repo,
        });
      },
    };
    open[s.view]();
    $("#finding").textContent = summary;
    $(".title .subtle").href =
      repo +
      "/blob/main/characterization/" +
      {
        capture: key().endsWith("-capture") ? "transient/preflight.md" : "transient/capture-plan.md",
        preload: "transient/preflight.md",
        receiver: "carrier/joint.md",
        clock: "carrier/delivery.md",
        uart: "../fpga/scope/protocol.md",
        rank: "../asic/recurrence/extension.md",
      }[s.view];
    for (const e of all("[data-view]")) e.setAttribute("aria-pressed", e.dataset.view === s.view);
    tabs.hidden = false;
    const r = d.corners[s.corner];
    $(".foot span").textContent = `SV5 · SG13CMOS5L · ${r[0]} V · ${n(r[1])} °C`;
    if (s.view === "uart") $(".foot span").textContent = "SV5 · iCE40UP5K · 12 MHz";
    $(".foot a").href =
      repo +
      (s.view === "uart"
        ? "/tree/main/fpga/scope"
        : ["clock", "receiver"].includes(s.view)
          ? "/tree/main/characterization/carrier"
          : "/tree/main/characterization/transient");
    document.title = views[s.view] + " · Pulse inspector · Silicon Verdict";
    save();
    draw();
  }
  const refocus = (selector) => document.querySelector(selector)?.focus({ preventScroll: true });
  function navigate(view, prep) {
    const from = s;
    const next = fresh(view);
    next.corner = from.corner;
    next.copy = from.copy;
    next.prep = prep || from.prep;
    s = next;
    render();
  }
  function csv() {
    const rows = download();
    const string = (x) => '"' + String(x ?? "").replaceAll('"', '""') + '"';
    const payload = rows.map((r) => r.map(string).join(",")).join("\r\n") + "\r\n";
    const blob = new Blob([payload], { type: "text/csv;charset=utf-8" });
    const el = document.createElement("a");
    el.href = URL.createObjectURL(blob);
    el.download = "sv5-" + s.view + ".csv";
    document.body.append(el);
    el.click();
    el.remove();
    setTimeout(() => URL.revokeObjectURL(el.href), 1500);
  }
  document.addEventListener("change", (event) => {
    const el = event.target.closest("select[data-field]");
    if (!el) return;
    const field = el.dataset.field;
    s[field] = el.value;
    if (field === "corner") s.pulse = "";
    render();
    refocus("#" + field);
  });
  document.addEventListener("click", (event) => {
    const b = event.target.closest("button");
    if (!b) return;
    const { view, choose, pick, trial, open, prep } = b.dataset;
    if (view) {
      if (s.view !== view) {
        s = fresh(view);
        render();
      }
      return;
    }
    if (b.id === "download") {
      csv();
      return;
    }
    if (b.id === "reset") {
      s = fresh(s.view);
      render();
      refocus("#reset");
      return;
    }
    if (choose) {
      s[choose] = pick;
      render();
      refocus(`[data-choose="${choose}"][data-pick="${pick}"]`);
      if (choose === "byte" && !b.closest(".octets"))
        $(".uart-trace").scrollIntoView({ block: "center" });
    } else if (trial) {
      s.pulse = trial;
      render();
      refocus(`[data-trial="${trial}"]`);
    } else if (open) {
      navigate(open, prep);
      refocus(`[data-view="${open}"]`);
      tabs.scrollIntoView({ block: "start" });
    }
  });
  window.addEventListener("resize", () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(draw);
  });
  window.addEventListener("hashchange", () => {
    if (location.hash === "#main") return;
    s = urlState();
    render();
  });
  render();
})();
