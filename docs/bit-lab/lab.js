"use strict";
(() => {
  const e = globalThis.SV_LAB,
    data = globalThis.SV_READS,
    waves = globalThis.SV_SIGNALS;
  const el = (name) => document.getElementById(name);
  const all = (parent, selector) =>
    Array.from(el(parent).querySelectorAll(selector));
  const root = "https://github.com/nazeeh111/Silicon-Verdict/tree/";
  const corner = { tt: "Typical", ff: "Fast", ss: "Slow" };
  const fam = ["Zero", "Mixed", "Dense"];
  const layoutName = (layout) =>
    layout.methods.map((k) => e.method[k]).join(" / ");
  const options = (node, values) => {
    node.replaceChildren(
      ...values.map(([id, label]) => new Option(label, String(id))),
    );
  };
  const pressed = (node, on) => node.setAttribute("aria-pressed", String(on));
  const fmt = (n) => n.toLocaleString("en-US");
  const signed = (n) =>
    (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n / 1000).toFixed(3);
  const tag = (content, cls = "") =>
    '<span class="mono ' + cls + '">' + content + "</span>";
  const fromURL = () =>
    e.normalize(
      Object.fromEntries(new URLSearchParams(location.hash.slice(1))),
    );
  let v = fromURL(),
    windowData = null;
  const panel = e.listing();
  let turn = 0,
    unit = "unique",
    messageTimeout;
  function say(text) {
    el("message").textContent = text;
    clearTimeout(messageTimeout);
    messageTimeout = setTimeout(() => {
      el("message").textContent = "";
    }, 2800);
  }
  function set(next) {
    const prev = v.page;
    v = e.normalize({ ...v, ...next });
    const q = new URLSearchParams(
      Object.entries(v).filter(([k, x]) => x !== e.defaults[k] && x !== null),
    );
    const url = "#" + q;
    if (location.hash !== url) {
      try {
        history.replaceState(null, "", url);
      } catch {
        location.hash = url;
      }
    }
    render();
    if (prev !== v.page && el("pages").getBoundingClientRect().top < 0)
      el("pages").scrollIntoView();
  }
  function setCase(values) {
    const { f, n, carry } = { ...e.parts(v.i), ...values };
    set({ i: e.index(f, n, carry), b: -1 });
  }
  function pinFocus(name, attr) {
    const focused = el(name).contains(document.activeElement);
    const match = focused && document.activeElement.getAttribute(attr);
    return () => {
      if (match)
        all(name, "button")
          .find((b) => b.getAttribute(attr) === match)
          ?.focus({ preventScroll: true });
    };
  }
  function controls() {
    const { f, n, carry } = e.parts(v.i),
      layout = data.layouts[v.m];
    el("layout").value = String(v.m);
    if (el("lane").dataset.placement !== String(v.m)) {
      options(
        el("lane"),
        layout.methods.map((k, j) => [j, e.method[k] + " · " + (j + 1)]),
      );
      el("lane").dataset.placement = v.m;
    }
    el("lane").value = v.l;
    el("family").value = f;
    el("ones").value = n;
    el("edge").value = carry;
    el("corner").value = v.c;
    all("length", "button").forEach((b) =>
      pressed(b, Number(b.dataset.length) === n),
    );
    const restore = pinFocus("policies", "data-policy");
    el("policies").innerHTML = data.choices
      .map((k) => {
        const r = e.read(v, k);
        return (
          '<button data-policy="' +
          k +
          '" aria-pressed="' +
          (v.p === k) +
          '"><span class="radio"></span>' +
          e.labels[k] +
          tag(r.arm) +
          "</button>"
        );
      })
      .join("");
    restore();
    if (f !== 0 || !carry || n < 31 || v.c !== "tt") el("more").open = true;
  }
  function register(x) {
    const id =
      "Test " +
      v.i +
      " &nbsp; / &nbsp; " +
      x.method +
      " &nbsp; / &nbsp; Lane " +
      (v.l + 1);
    el("selection").innerHTML =
      "<span>" +
      id +
      '</span><span class="read-id">' +
      (v.b === null ? "NO TARGET" : "ADDRESS 0x" + e.hex(x.address)) +
      "</span>";
    el("result").className =
      x.hit === null ? "empty" : x.hit ? "seen" : "hidden-fault";
    el("register").className = el("result").className;
    const hint = x.bits.length
      ? "Path target " + x.bits.join(", ")
      : "No selected path here";
    if (v.b === null) {
      el("result").innerHTML =
        "<h2>No bit was nominated</h2><p>The timing records have no selected result bit for this input under any layout or view. No fault was injected.</p>";
      el("register").innerHTML =
        '<div class="blank"><button data-example="253">Open the 31-bit example</button></div>';
      el("bitbar").textContent = "Input retained in the panel.";
      return;
    }
    const [before, answer] = x.states;
    const status = x.hit
      ? "The readout catches it"
      : "The missed write is hidden";
    const detail = x.hit
      ? "Bit " +
        v.b +
        " should change from " +
        before +
        " to " +
        answer +
        ". Holding " +
        before +
        " makes the sum wrong."
      : "Bit " +
        v.b +
        " already holds " +
        answer +
        ". Keeping that value returns the correct sum.";
    el("result").innerHTML =
      '<h2><span class="badge-icon" aria-hidden="true">' +
      (x.hit ? "≠" : "=") +
      "</span>" +
      status +
      "</h2><p>" +
      detail +
      "</p>";
    const bits = Array.from({ length: 8 }, (_, n) => x.j * 8 + 7 - n);
    const labels = ["Preload Q", "Correct sum", "Bit held", "Released"];
    const matrix = x.bytes
      .map((b, j) => {
        return (
          '<div role="row" class="regrow r' +
          j +
          '"><span role="rowheader">' +
          labels[j] +
          "</span>" +
          bits
            .map((bit) => {
              const value = (b >> (bit % 8)) & 1;
              const cls = bit === v.b ? "active" : value ? "high" : "";
              return (
                '<span role="cell" class="' + cls + '">' + value + "</span>"
              );
            })
            .join("") +
          '<strong role="cell">' +
          e.hex(b) +
          "</strong></div>"
        );
      })
      .join("");
    el("register").innerHTML =
      '<div role="table" aria-label="Byte at address ' +
      e.hex(x.address) +
      " with bit " +
      v.b +
      ' held"><div role="row" class="regrow rhead"><span role="columnheader">Bit index</span>' +
      bits
        .map(
          (b) =>
            '<span role="columnheader" class="' +
            (b === v.b ? "active" : "") +
            '">' +
            b +
            "</span>",
        )
        .join("") +
      '<span role="columnheader">Hex</span></div>' +
      matrix +
      "</div>";
    const restore = pinFocus("bitbar", "data-bit");
    el("bitbar").innerHTML =
      '<div class="bitlist"><span>Hold bit</span>' +
      data.rows[v.i].bits
        .slice()
        .reverse()
        .map(
          (b) =>
            '<button data-bit="' +
            b +
            '" aria-pressed="' +
            (v.b === b) +
            '">' +
            b +
            "</button>",
        )
        .join("") +
      '</div><span class="target">' +
      hint +
      (x.target ? " · selected" : " · stress test") +
      "</span>";
    restore();
  }
  function showRead() {
    controls();
    const r = e.read(v),
      { carry } = e.parts(v.i);
    el("context").textContent = "Routed logic · " + corner[v.c] + " paths";
    register(r);
    el("words").innerHTML = [
      ["Operand A", r.a],
      ["Preload Q", r.arm],
      ["Sum with carry " + (1 - carry), r.sum],
      ["With bit held", r.retained ?? "—"],
    ]
      .map(
        ([label, val], j) =>
          "<div><span>" +
          label +
          "</span>" +
          tag(val, j === 3 && r.hit ? "highlight" : "") +
          "</div>",
      )
      .join("");
    el("devices").textContent =
      layoutName(data.layouts[v.m]) +
      " · " +
      (carry ? "Falling" : "Rising") +
      " carry";
    const restore = pinFocus("compare", "data-policy");
    el("compare").innerHTML =
      '<div class="subhead compareline"><span>Rule</span><span>Preload Q</span><span>Bits changed</span><span>Held word</span><span>Fault</span></div>' +
      data.choices
        .map((policy) => {
          const x = e.read(v, policy);
          const badge =
            x.hit === null ? "Untested" : x.hit ? "Detected" : "Hidden";
          return (
            '<button class="compareline" data-policy="' +
            policy +
            '" aria-pressed="' +
            (v.p === policy) +
            '"><span>' +
            e.labels[policy] +
            "</span>" +
            tag(x.arm) +
            '<span class="bits-changed"><span style="--amount:' +
            (x.changed / 32) * 100 +
            '%"></span>' +
            x.changed +
            " / 32</span>" +
            tag(x.retained ?? "—") +
            '<span class="verdict ' +
            (x.hit === null ? "missing" : x.hit ? "detected" : "alias") +
            '">' +
            badge +
            "</span></button>"
          );
        })
        .join("");
    restore();
    el("explain").textContent =
      v.b === null
        ? "This input contributes no forced bits. All three preload rules still have ordinary gate readouts."
        : "Bits changed counts the positions where the correct sum differs from the preload. Holding one specified bit is detectable only if that position changes. A full result and a done flag alone cannot validate the clock.";
    const banks = [r.pre, r.post, r.held, r.post];
    el("scan").innerHTML =
      "<table><thead><tr><th>Address</th><th>Preload</th><th>Sum</th><th>Held</th><th>Released</th></tr></thead><tbody>" +
      Array.from(
        { length: 27 },
        (_, i) =>
          '<tr class="' +
          (i === r.address ? "selected" : "") +
          '"><th>0x' +
          e.hex(i) +
          "</th>" +
          banks
            .map(
              (b) =>
                "<td>" +
                (b ? b.slice(2 * i, 2 * i + 2).toUpperCase() : "—") +
                "</td>",
            )
            .join("") +
          "</tr>",
      ).join("") +
      "</tbody></table>";
  }
  function showSignals(keep = false) {
    const result = e.signals(v),
      {
        series,
        model,
        delta,
        drift,
        limit,
        inside,
        outside,
        interval,
        choice,
        pin,
      } = result,
      a = series[0],
      b = series[1];
    el("model").value = v.view;
    el("signal-ones").value = v.k;
    el("adder").value = v.d;
    el("end-bit").value = v.pin;
    el("compare-policy").value = v.pair;
    const fixed = choice.fixed.includes(pin);
    el("view-id").textContent =
      e.method[v.d] +
      " " +
      a.bit +
      (fixed
        ? " · fixed"
        : choice.current.includes(pin)
          ? " · current view"
          : " · other");
    el("context").textContent =
      "Transistor model · " +
      model.volts.toFixed(2) +
      " V · " +
      model.temperature +
      " °C";
    all("timescale", "button").forEach((b) =>
      pressed(b, b.dataset.zoom === v.z),
    );
    const leg = series.map(
      (s) =>
        '<span class="swatch ' + s.name + '">' + e.labels[s.name] + "</span>",
    );
    el("legend").innerHTML = leg.join("");
    // Draw only real samples in a common window. Straight segments aid reading.
    const w = Math.max(
        236,
        Math.round(el("chart").getBoundingClientRect().width) || 605,
      ),
      h = w < 500 ? 224 : 260;
    const left = 54,
      right = w - 23,
      top = 16,
      bottom = h - 38;
    const scale = v.z === "zoom" ? 14000 : 120000;
    const middle = Math.round((a.delay + b.delay) / 2 / 2000) * 2000;
    const lo = middle - scale,
      hi = middle + scale;
    const xs = (t) => left + ((t - lo) / (hi - lo)) * (right - left);
    const vmax = model.volts * 1e6;
    const level = vmax / 2;
    const table = series.map((s) =>
      s.samples.filter(([x]) => lo <= x && x <= hi),
    );
    const samples = table[0];
    const magnitude = Math.max(
      ...table.flatMap((values) => values.map(([, y]) => Math.abs(y - level))),
    );
    const span = Math.max(v.z === "zoom" ? 35000 : level, magnitude) * 1.12;
    const ys = (y) =>
      bottom - ((y - level + span) / (2 * span)) * (bottom - top);
    const tick =
      v.z === "zoom"
        ? Math.max(10000, Math.floor(span / 20000) * 10000)
        : vmax / 4;
    let parts = [];
    for (let i = 0; i <= 4; i++) {
      const y = level + (i - 2) * tick;
      const py = ys(y);
      parts.push(
        '<path class="guide ' +
          (i === 2 ? "middle" : "") +
          '" d="M' +
          left +
          " " +
          py +
          "H" +
          right +
          '"/><text x="' +
          (left - 9) +
          '" y="' +
          (py + 4) +
          '" text-anchor="end">' +
          (y / 1e6).toFixed(2) +
          " V" +
          "</text>",
      );
    }
    const divisions = w < 480 ? 2 : 4;
    for (let i = 0; i <= divisions; i++) {
      const t = lo + ((hi - lo) * i) / divisions;
      parts.push(
        '<path class="guide" d="M' +
          xs(t) +
          " " +
          top +
          "V" +
          bottom +
          '"/><text x="' +
          xs(t) +
          '" y="' +
          (bottom + 20) +
          '" text-anchor="middle">' +
          t / 1000 +
          "</text>",
      );
    }
    for (const trace of series) {
      const [lo, hi] = trace.bracket.map(xs);
      parts.push(
        '<rect class="band ' +
          trace.name +
          '" x="' +
          lo +
          '" y="' +
          top +
          '" width="' +
          (hi - lo) +
          '" height="' +
          (bottom - top) +
          '"/>',
      );
    }
    for (let j = 0; j < table.length; j++) {
      const path = table[j]
        .map(
          ([x, y], k) =>
            (k ? "L" : "M") + xs(x).toFixed(2) + " " + ys(y).toFixed(2),
        )
        .join("");
      parts.push(
        '<path class="trace ' + series[j].name + '" d="' + path + '"/>',
      );
      if (v.z === "zoom")
        for (const [x, y] of table[j])
          parts.push(
            '<circle class="point ' +
              series[j].name +
              '" r="' +
              (j ? 2.1 : 4) +
              '" cx="' +
              xs(x) +
              '" cy="' +
              ys(y) +
              '"/>',
          );
    }
    parts.push(
      '<path id="cursor-line" d="M0 ' +
        top +
        "V" +
        bottom +
        '"/><circle id="cursor-dot" r="4.5" cx="0" cy="' +
        ys(level) +
        '"/>',
    );
    el("chart").innerHTML =
      '<svg width="100%" viewBox="0 0 ' +
      w +
      " " +
      h +
      '" role="img" aria-label="Simulated D voltage for ' +
      e.method[v.d] +
      " bit " +
      a.bit +
      ". Horizontal axis in picoseconds, vertical in volts. Shift " +
      signed(delta) +
      ' picoseconds.">' +
      parts.join("") +
      '</svg><div class="axis-title">Time from branch transition (ps)</div>';
    const slider = el("point");
    const previous =
      keep && windowData ? windowData.samples[Number(slider.value)]?.[0] : null;
    slider.max = String(samples.length - 1);
    const wanted = previous ?? a.delay;
    slider.value = String(
      samples.reduce(
        (best, r, j) =>
          Math.abs(r[0] - wanted) < Math.abs(samples[best][0] - wanted)
            ? j
            : best,
        0,
      ),
    );
    windowData = { w, left, right, lo, hi, xs, ys, samples, table, series };
    const same = a.bracket.join() === b.bracket.join();
    const fallback = series
      .filter((s) => s.fallback)
      .map((s) => e.labels[s.name]);
    const spanText = (bounds) =>
      bounds.map((x) => signed(x)).join(" to ") + " ps";
    const verdict = inside
      ? "Within 5 ps"
      : outside
        ? "Outside 5 ps"
        : "Unresolved at 5 ps";
    const label = outside ? "edge-flag" : "edge-ok";
    const pairName =
      e.labels[b.name] + " minus " + e.labels[a.name].toLowerCase();
    el("deltas").innerHTML =
      '<div class="shift-summary"><div class="delta">' +
      signed(delta) +
      ' <span>ps</span></div><span class="' +
      label +
      '">' +
      verdict +
      "</span></div>" +
      "<p>" +
      pairName +
      ". " +
      (delta < 0
        ? "Negative means earlier."
        : delta > 0
          ? "Positive means later."
          : "Both rounded delays agree.") +
      "</p><dl>" +
      series
        .map(
          (s) =>
            "<div><dt>" +
            e.labels[s.name] +
            "</dt><dd>" +
            (s.delay / 1000).toFixed(3) +
            " ps</dd></div>",
        )
        .join("") +
      "<div><dt>Sample interval for shift</dt><dd>" +
      spanText(interval) +
      "</dd></div>" +
      "<div><dt>Grid sensitivity</dt><dd>" +
      (drift / 1000).toFixed(3) +
      " ps</dd></div>" +
      "<div><dt>With allowance</dt><dd>" +
      ((Math.abs(delta) + limit) / 1000).toFixed(3) +
      " ps</dd></div></dl>";
    el("precision").textContent =
      (same
        ? "Both estimates lie between the same two saved samples. "
        : interval[0] <= 0 && interval[1] >= 0
          ? "The sampled intervals touch or overlap. "
          : "The sampled intervals are disjoint. ") +
      "The finer run used a 2 ps step ceiling." +
      (fallback.length
        ? " DC initialization needed a second method for " +
          fallback.join(" and ") +
          "."
        : "");
    el("archive").href = root + model.sources.base + "/audit/transient/reports";
    el("mod-archive").href =
      root + model.sources.follow + "/audit/transient/reports";
    showPins(result);
    moveCursor();
  }
  function showPins({ model, series, pin, choice, gaps }) {
    const restore = pinFocus("pin-matrix", "data-pin");
    const bits = [29, 30, 31];
    const heading =
      "<span></span>" + bits.map((b) => "<span>Bit " + b + "</span>").join("");
    const buttons = ["default", "neural"]
      .map(
        (d, i) =>
          "<strong>" +
          e.method[d] +
          "</strong>" +
          bits
            .map((b) => {
              const index = (choice.fixed[i] & 32) + b;
              const [a, z] = e.contrasts[v.pair].map(
                (k) => model.series[[v.k, index, k].join("/")],
              );
              const amount = z.delay - a.delay;
              const nominate = choice.fixed.includes(index);
              return (
                '<button type="button" aria-label="' +
                e.method[d] +
                " bit " +
                b +
                ", " +
                signed(amount) +
                " ps" +
                (nominate ? ", fixed target" : "") +
                '" data-pin="' +
                index +
                '" data-design="' +
                d +
                '" aria-pressed="' +
                (index === pin) +
                '" class="' +
                (Math.abs(amount) > 5000 ? "extreme" : "") +
                '">' +
                (nominate ? '<i aria-hidden="true">◆</i>' : "") +
                signed(amount) +
                "</button>"
              );
            })
            .join(""),
      )
      .join("");
    el("pin-matrix").innerHTML = heading + buttons;
    restore();
    const chosen = e.labels[series[1].name];
    el("pin-explain").textContent =
      "Choose a cell to see its trace. Each value is the shift in ps for " +
      chosen.toLowerCase() +
      " versus " +
      e.labels[series[0].name].toLowerCase() +
      ".";
    el("gap-policy").textContent =
      chosen +
      " preload. Direct minus Neural in ps. Negative values favor Direct.";
    el("gap-rows").innerHTML = gaps
      .map(
        (q, i) =>
          "<div><span>" +
          (i ? "This view" : "Fixed targets") +
          "</span><span>D" +
          q.first +
          " − N" +
          q.second +
          "</span><b>" +
          signed(q.delta) +
          "</b></div>",
      )
      .join("");
    const [fixed, current] = gaps;
    const sign = fixed.delta * current.delta < 0;
    const tie = fixed.interval[0] <= 0 && fixed.interval[1] >= 0;
    el("gap-note").textContent =
      (sign
        ? "The sign changes when the endpoint changes. "
        : choice.fixed.join() === choice.current.join()
          ? "Both selections use the same bits. "
          : "Different bits give the same ordering here. ") +
      (tie ? "The fixed-pair sample interval includes zero. " : "") +
      "Static timing includes a longer path and setup time.";
  }
  function moveCursor() {
    const i = Number(el("point").value);
    const { samples, table, xs, ys, series } = windowData;
    const [t, y] = samples[i];
    el("prev").disabled = i === 0;
    el("next").disabled = i === samples.length - 1;
    el("cursor-line").setAttribute("transform", "translate(" + xs(t) + ",0)");
    el("cursor-dot").setAttribute("cx", xs(t));
    el("cursor-dot").setAttribute("cy", ys(y));
    el("point").setAttribute("aria-valuetext", t / 1000 + " ps");
    el("crossing").innerHTML =
      "<span>" +
      t / 1000 +
      " ps</span>" +
      table
        .map((seriesValues, j) => {
          const item = seriesValues.find((row) => row[0] === t);
          return (
            '<span class="swatch ' +
            series[j].name +
            '">' +
            e.labels[series[j].name] +
            " " +
            (item ? (item[1] / 1e6).toFixed(6) + " V" : "no point") +
            "</span>"
          );
        })
        .join("");
  }
  function showPanel() {
    el("context").textContent = "Finite panel · 198 additions";
    const j = unit === "unique" ? 0 : 1,
      max = j ? 6885 : 720;
    all("unit", "button").forEach((b) => pressed(b, b.dataset.unit === unit));
    el("denom").textContent = j
      ? "Count each lane nomination at each of the three timing views. Of 7,128 slots, 243 have no eligible target."
      : "Count each nominated bit once per input, even when several lanes and timing views select it.";
    el("bars").innerHTML = data.choices
      .map((k) => {
        const value = data.counts[k][j],
          fraction = (100 * value) / max;
        return (
          '<button data-open="' +
          k +
          '" class="coverage-row"><span>' +
          e.labels[k] +
          '</span><span class="rail"><span style="width:' +
          fraction +
          '%"></span></span><strong>' +
          fmt(value) +
          " / " +
          fmt(max) +
          "</strong><span>" +
          fraction.toFixed(1) +
          "%</span></button>"
        );
      })
      .join("");
    const query = el("query").value.trim(),
      f = el("filter").value;
    const rows = panel.filter(
      (row) =>
        String(row.i).includes(query) &&
        (f === "all" ||
          (f === "missing" && row.targets === 0) ||
          (f === "partial" && row.applied < row.targets) ||
          (f === "full" && row.applied === row.targets && row.targets > 0) ||
          (f === "gain" && row.applied > row.coupled)),
    );
    const size = 12,
      n = Math.ceil(rows.length / size);
    turn = Math.max(0, Math.min(turn, n - 1));
    el("found").textContent = rows.length + " of 198";
    el("back").disabled = turn === 0;
    el("forward").disabled = turn + 1 >= n;
    el("rows").innerHTML =
      rows
        .slice(turn * size, (turn + 1) * size)
        .map(
          (r) =>
            '<tr><th><button class="link" data-example="' +
            r.i +
            '">' +
            r.i +
            " →</button></th><td>" +
            fam[r.f] +
            "</td><td>" +
            r.n +
            "</td><td>" +
            (r.carry ? "Falling" : "Rising") +
            "</td>" +
            data.choices
              .map(
                (k) =>
                  "<td>" +
                  (r.targets ? r[k] + " / " + r.targets : "—") +
                  "</td>",
              )
              .join("") +
            "</tr>",
        )
        .join("") ||
      '<tr><td colspan="7">No matching input. Clear the search or choose a different filter.</td></tr>';
    el("page-info").textContent = n
      ? "Page " + (turn + 1) + " of " + n
      : "No matches";
  }
  const heading = document.querySelector("h1"),
    originalHeading = heading.textContent,
    originalLead = el("intro-text").textContent;
  const cellNames = {
    "clamp-byte": "Clamped A1 · Byte distance",
    "clamp-modular": "Clamped A1 · Modular",
    "natural-byte": "Operand swap · Byte distance",
    "natural-modular": "Operand swap · Modular",
    "typical-31": "Typical · 31 low ones",
    "typical-32": "Typical · 32 low ones",
    "fast-31": "Fast · 31 low ones",
    "fast-32": "Fast · 32 low ones",
    "slow-31": "Slow · 31 low ones",
    "slow-32": "Slow · 32 low ones",
  };
  function cellPlot(curves, pin, desc) {
    const target = el(pin === "input" ? "cell-in" : "cell-out");
    const output = pin === "output",
      yMin = output ? 0.25 : -0.06,
      yMax = output ? 0.75 : 1.07;
    const width = Math.max(
      240,
      Math.round(target.getBoundingClientRect().width) || 440,
    );
    const height = width > 480 ? 245 : 218,
      plot = width - 59;
    const times = curves.flatMap((r) => r[pin].map((p) => p[0]));
    const center = output
      ? 5 * Math.round((Math.min(...times) + Math.max(...times)) / 10000)
      : 0;
    const span =
      10 *
      Math.ceil(
        Math.max(...times.map((t) => Math.abs(t / 1000 - center))) / 10,
      );
    const left = center - span;
    const right = center + span;
    const px = (t) => 40 + (plot * (t / 1000 - left)) / (right - left);
    const py = (y) => 10 + ((height - 49) * (yMax - y)) / (yMax - yMin);
    const grid = [];
    for (const y of output
      ? [0.3, 0.4, 0.5, 0.6, 0.7]
      : [0, 0.2, 0.5, 0.8, 1]) {
      const line = py(y);
      grid.push(
        `<path class="cell-grid ${y === 0.5 ? "half" : ""}" d="M40 ${line}h${plot}" /><text x="33" y="${line + 4}" text-anchor="end">${Math.round(100 * y)}%</text>`,
      );
    }
    const count = width > 360 ? 4 : 2;
    for (let n = 0; n <= count; n++) {
      const t = Math.round(left + ((right - left) * n) / count);
      const x = px(t * 1000);
      grid.push(
        `<text x="${x}" y="${height - 21}" text-anchor="middle">${String(t).replace("-", "−")}</text>`,
      );
    }
    grid.push(
      `<text x="${40 + plot / 2}" y="${height - 2}" text-anchor="middle">Time from input midpoint (ps)</text>`,
    );
    const paths = curves.map((r, i) => {
      const nodes = r[pin].map(([t, y]) => [
        px(t),
        py(y / globalThis.SV_CELLS.scale),
      ]);
      const x = px(output ? r.delay : 0);
      const markers = nodes
        .filter((_, j) => j % 4 === 0)
        .map(([a, b]) =>
          i
            ? `<rect x="${a - 2.5}" y="${b - 2.5}" width="5" height="5" />`
            : `<circle cx="${a}" cy="${b}" r="2.9"/>`,
        );
      const ref = output
        ? `<path class="cell-time" d="M${x} ${py(0.5)}V${height - 39}"/><circle cx="${x}" cy="${py(0.5)}" r="4"/>`
        : "";
      return `<g class="cell-line ${i ? "high" : "low"}"><path class="cell-curve" d="M${nodes.map((p) => p.map((q) => q.toFixed(2)).join(" ")).join("L")}"/>${markers.join("")}${ref}</g>`;
    });
    target.innerHTML = `<svg role="img" aria-label="${desc}" viewBox="0 0 ${width} ${height}">${grid.join("")}${paths.join("")}</svg>`;
  }

  function showGate() {
    const { pair, keys, curves, delta } = e.gate(v);
    const short = v.mode === "short",
      long = v.mode === "long",
      matched = short || long,
      ramp = v.mode === "ramp",
      ps = (x) => (x / 1000).toFixed(3);
    const transition = pair.slew[short ? 0 : 1];
    const setting =
      corner[pair.corner] +
      " · " +
      (pair.mv / 1000).toFixed(2) +
      " V · " +
      pair.temp +
      " °C";
    el("context").textContent = "Isolated NOR · 0.5 ps grid";
    el("cell-case").value = v.cell;
    all("cell-modes", "button").forEach((b) =>
      pressed(b, b.dataset.compare === v.mode),
    );
    el("cell-heading").textContent = matched
      ? "Same transition time, different output times"
      : ramp
        ? "Two straight ramps at the observed speeds"
        : "Both the shape and the transition time change";
    el("cell-rule").textContent = matched
      ? "Both inputs take " +
        ps(transition) +
        " ps to fall from 80% to 20% of supply. Only their shapes differ."
      : "The inputs take " +
        ps(pair.slew[0]) +
        " and " +
        ps(pair.slew[1]) +
        " ps to fall from 80% to 20% of supply.";
    el("cell-gap").textContent = signed(delta) + " ps";
    el("cell-inset").textContent = setting;
    const names = ramp
      ? ["Ramp · shorter", "Ramp · longer"]
      : ["A1 low shape", "A1 high shape"];
    const fmt = curves.map((r, i) => names[i] + " · " + ps(r.delay) + " ps");
    el("cell-legend").innerHTML = fmt
      .map((s, j) => `<span class="${j ? "high" : "low"}">${s}</span>`)
      .join("");
    cellPlot(curves, "input", el("cell-rule").textContent);
    cellPlot(curves, "output", "NOR propagation intervals. " + fmt.join(". "));
    let rows = [
      ["Recorded low", "00", "01"],
      ["Recorded high", "10", "11"],
      ["Linear ramp", "r0", "r1"],
    ];
    el("cell-matrix").innerHTML =
      `<table aria-label="Propagation intervals in picoseconds"><thead><tr><th scope="col">Shape</th>
          ${pair.slew.map((t) => `<th scope="col">${ps(t)} ps</th>`).join("")}</tr></thead>
          <tbody>${rows
            .map(
              ([n, ...params]) =>
                `<tr><th scope="row">${n}</th>${params
                  .map((k) => {
                    const pos = keys.indexOf(k),
                      cl = pos === 0 ? "low" : pos === 1 ? "high" : "";
                    return `<td class="${cl}">${pos >= 0 ? '<span class="cell-sr">Selected </span>' : ""}${ps(pair.runs[k].delay)}</td>`;
                  })
                  .join("")}</tr>`,
            )
            .join("")}</tbody></table>`;
    el("cell-readout").textContent =
      "Averaged over the two settings, shape contributes " +
      signed(pair.shape) +
      " ps and transition time contributes " +
      signed(pair.time) +
      " ps. Terms are rounded separately.";
    el("cell-branch").textContent =
      "A1 is a masked pin on the preceding gate. In the simulated branch its two states shifted the next NOR interval by " +
      signed(pair.nor) +
      " ps.";
    const trials = [
      ["Liberty lookup", "liberty"],
      ["Linear ramps", "ramps"],
      ["Recorded shapes", "replay"],
    ];
    el("cell-estimates").innerHTML = trials
      .map(
        ([label, k]) =>
          `<div><span>${label}</span><strong>${signed(pair.estimates[k])} ps</strong></div>`,
      )
      .join("");
    el("cell-source").href =
      root + globalThis.SV_CELLS.source + "/audit/transient/reports";
  }

  function render() {
    heading.textContent =
      v.page === "gate"
        ? "Can equal transition times give different delays?"
        : v.page === "signals"
          ? "Does the test input change delay?"
          : originalHeading;
    el("intro-text").textContent =
      v.page === "gate"
        ? "Replay two input shapes at the same NOR gate. Keep their transition times equal or restore the original pair."
        : v.page === "signals"
          ? "Compare two preloads on the same path. Inspect each saved voltage sample or change the bit being timed."
          : originalLead;
    for (const k of ["read", "signals", "gate", "panel"])
      el(k).hidden = v.page !== k;
    all("pages", "button").forEach((b) => {
      if (b.dataset.page === v.page) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    });
    if (v.page === "read") showRead();
    else if (v.page === "signals") showSignals();
    else if (v.page === "gate") showGate();
    else showPanel();
  }
  options(
    el("layout"),
    data.layouts.map((l, i) => [i, layoutName(l)]),
  );
  options(
    el("ones"),
    Array.from({ length: 33 }, (_, n) => [n, n]),
  );
  options(
    el("model"),
    waves.map((x, i) => [
      i,
      (x.mode === "carrytile" ? "Primary" : "Exchanged") +
        " · " +
        corner[x.corner],
    ]),
  );
  options(el("cell-case"), Object.entries(cellNames));
  el("cell-case").onchange = () => set({ cell: el("cell-case").value });
  el("cell-tour").onclick = () =>
    set({ page: "gate", cell: "natural-modular", mode: "original" });
  el("source").href = root + data.source + "/audit/carryline-reports";
  el("family").onchange = () => setCase({ f: +el("family").value });
  el("ones").onchange = () => setCase({ n: +el("ones").value });
  el("edge").onchange = () => setCase({ carry: +el("edge").value });
  el("layout").onchange = () => set({ m: +el("layout").value, b: -1 });
  el("lane").onchange = () => set({ l: +el("lane").value, b: -1 });
  el("corner").onchange = () => set({ c: el("corner").value, b: -1 });
  el("end-bit").onchange = () => set({ pin: +el("end-bit").value });
  el("compare-policy").onchange = () =>
    set({ pair: el("compare-policy").value });
  el("original-example").onclick = () =>
    set({ d: "default", k: 31, pin: 0, pair: "byte", view: 0, z: "wide" });
  el("tie-example").onclick = () =>
    set({ d: "neural", k: 31, pin: 0, pair: "modular", view: 5, z: "zoom" });
  el("outlier-example").onclick = () =>
    set({ d: "neural", k: 31, pin: 29, pair: "modular", view: 1, z: "zoom" });
  el("pin-matrix").onclick = (event) => {
    const pick = event.target.closest("button[data-pin]");
    if (!pick) return;
    set({ pin: Number(pick.dataset.pin) % 32, d: pick.dataset.design });
    if (event.detail > 0 && el("chart").getBoundingClientRect().top < 0)
      el("chart").scrollIntoView({ block: "center" });
  };
  el("model").onchange = () => set({ view: +el("model").value });
  el("adder").onchange = () => set({ d: el("adder").value });
  el("signal-ones").onchange = () => set({ k: +el("signal-ones").value });
  el("point").oninput = moveCursor;
  el("chart").onclick = (event) => {
    const g = windowData,
      r = el("chart").querySelector("svg").getBoundingClientRect();
    const t =
      g.lo +
      ((g.hi - g.lo) * (((event.clientX - r.left) * g.w) / r.width - g.left)) /
        (g.right - g.left);
    el("point").value = String(
      g.samples.reduce(
        (n, p, j) =>
          Math.abs(p[0] - t) < Math.abs(g.samples[n][0] - t) ? j : n,
        0,
      ),
    );
    moveCursor();
  };
  el("prev").onclick = () => {
    el("point").stepDown();
    moveCursor();
  };
  el("next").onclick = () => {
    el("point").stepUp();
    moveCursor();
  };
  el("query").oninput = el("filter").onchange = () => {
    turn = 0;
    showPanel();
  };
  el("back").onclick = () => {
    turn--;
    showPanel();
  };
  el("forward").onclick = () => {
    turn++;
    showPanel();
  };
  el("reset").onclick = () => {
    el("more").open = false;
    set({ ...e.defaults });
  };
  el("main").addEventListener("click", (event) => {
    const b = event.target.closest("button");
    if (!b) return;
    const a = b.dataset;
    if (a.example) set({ page: "read", i: +a.example, b: -1 });
    else if (a.open) set({ page: "read", p: a.open });
    else if (a.page) set({ page: a.page });
    else if (a.compare) set({ mode: a.compare });
    else if (a.length) setCase({ n: +a.length });
    else if (a.policy) set({ p: a.policy });
    else if (a.bit) set({ b: +a.bit });
    else if (a.zoom) set({ z: a.zoom });
    else if (a.unit) {
      unit = a.unit;
      showPanel();
    }
  });
  el("link").onclick = async () => {
    const url =
      (location.protocol === "file:"
        ? "https://nazeeh111.github.io/Silicon-Verdict/bit-lab/"
        : location.origin + location.pathname) + location.hash;
    try {
      await navigator.clipboard.writeText(url);
      say("Link copied");
    } catch {
      const box = document.createElement("input");
      box.readOnly = true;
      box.value = url;
      box.setAttribute("aria-label", "Copy the experiment link");
      el("message").replaceChildren(box);
      box.select();
    }
  };
  el("export").onclick = () => {
    const csv =
      e
        .csv(v)
        .map((row) => row.join(","))
        .join("\r\n") + "\r\n";
    const url = URL.createObjectURL(
      new Blob([csv], { type: "text/csv;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download =
      "silicon-verdict-" +
      v.page +
      (v.page === "read"
        ? "-test-" + v.i + (v.b === null ? "-nominal" : "-bit-" + v.b)
        : "") +
      ".csv";
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  window.addEventListener("hashchange", () => {
    v = fromURL();
    render();
  });
  let resize;
  window.addEventListener("resize", () => {
    clearTimeout(resize);
    if (v.page === "gate")
      resize = setTimeout(() => {
        if (v.page === "gate") showGate();
      }, 75);
    if (v.page === "signals")
      resize = setTimeout(() => {
        if (v.page === "signals") showSignals(true);
      }, 75);
  });
  render();
})();
