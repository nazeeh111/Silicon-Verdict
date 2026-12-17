"use strict";
(() => {
  const $ = (id) => document.getElementById(id),
    data = globalThis.ClockEvidence,
    calc = globalThis.ClockReader;
  const menus = {
    layout: ["four", "exchange4"],
    trial: ["original", "draw0"],
    level: ["a", "b", "c", "d"],
    setting: ["base", "fine"],
    channel: ["clk", "pad"],
    rate: ["16", "32", "40", "64", "80", "100", "160", "320"],
  };
  const initial = {
    layout: "four",
    trial: "original",
    level: "c",
    setting: "fine",
    channel: "clk",
    rate: 16,
    phase: 0,
  };
  const names = { a: "Direct", b: "Fixed offset", c: "Inverse" };
  let state = { ...initial },
    now = null;
  const ps = (v) =>
    Number(v).toLocaleString("en-US", {
      minimumFractionDigits: 3,
      maximumFractionDigits: 3,
    });
  const pp = (v) =>
    Number(v).toLocaleString("en-US", { maximumFractionDigits: 4 });
  const signed = (x) => (x > 0 ? "+" + ps(x) : ps(x).replace("-", "−"));
  const N = calc?.numeric;
  const svg = (w, h, label, content) =>
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="${label}">${content}</svg>`;
  const line = (x, y, a, b, kind = "guide") =>
    `<line x1="${x}" y1="${y}" x2="${a}" y2="${b}" class="${kind}"/>`;
  const label = (x, y, s, anchor = "middle", kind = "") =>
    `<text x="${x}" y="${y}" text-anchor="${anchor}" class="${kind}">${s}</text>`;
  const format = (x) => Number(x.toFixed(2));
  function fail(e) {
    $("results").hidden = true;
    $("error").hidden = false;
    $("error").textContent =
      "This case could not be verified. Reload the full folder or use the linked study records.";
    console.error(e);
  }
  function voltage(series, index, t) {
    let a = 0,
      b = series.length - 1;
    while (b - a > 1) {
      const m = (a + b) >> 1;
      if (series[m][0] / 1e6 < t) a = m;
      else b = m;
    }
    const lo = series[a],
      hi = series[b],
      weight = (t * 1e6 - lo[0]) / (hi[0] - lo[0]);
    return (
      (lo[index] + (hi[index] - lo[index]) * weight) /
      (index === 1 ? 3300000 : 1200000)
    );
  }
  function trace(series, index, left, right, toX, toY, kind) {
    const pair = (x, y) => format(toX(x)) + "," + format(toY(y));
    let points = pair(left, voltage(series, index, left));
    for (const row of series) {
      const x = row[0] / 1e6;
      if (x <= left || x >= right) continue;
      points += " " + pair(x, row[index] / (index === 1 ? 3300000 : 1200000));
    }
    points += " " + pair(right, voltage(series, index, right));
    return `<polyline class="path ${kind}" points="${points}"/>`;
  }
  function plot() {
    const w = Math.max(240, $("wave").clientWidth),
      left = w < 480 ? 39 : 62,
      end = w - 14;
    const { record, sample, launch, capture, pin } = now;
    const zero = N(sample.pad.wave.crossings[50][0]);
    const step = record.command === 5000 ? 2000 : 1000;
    const begin = zero - 330,
      finish = zero + (record.command === 5000 ? 8150 : 4350);
    const x = (t) => left + ((end - left) * (t - begin)) / (finish - begin);
    const h = w < 505 ? 234 : 202,
      ypad = (v) => 86 - v * 57,
      ypin = (v) => h - 41 - v * 57;
    let g = "";
    const count = w < 450 ? 2 : 1;
    for (let t = 0; t <= finish - zero; t += step) {
      g += line(x(zero + t), 15, x(zero + t), h - 32, "guide");
      if ((t / step) % count === 0)
        g += label(x(zero + t), h - 13, String(t / 1000));
    }
    for (const [f, full] of [
      [ypad, "3.3 V"],
      [ypin, "1.2 V"],
    ]) {
      g += line(left, f(1), end, f(1), "minor") + line(left, f(0), end, f(0));
      g +=
        label(left - 6, f(1) + 3, full, "end") +
        label(left - 6, f(0) + 3, "0", "end");
    }
    g += trace(sample.plot, 1, begin, finish, x, ypad, "pad");
    g += trace(sample.plot, 2, begin, finish, x, ypin, "chip");
    const a = x(launch),
      b = x(capture),
      bar = (ypad(0) + ypin(1)) / 2;
    g += line(a, bar, a, ypin(0), "vline") + line(b, bar, b, ypin(0), "vline");
    g +=
      line(a, bar, b, bar, "target") +
      line(a, bar - 4, a, bar + 4, "target") +
      line(b, bar - 4, b, bar + 4, "target");
    if (b - a > 106)
      g +=
        `<rect x="${(a + b) / 2 - 46}" y="${bar - 9}" width="92" height="18" fill="#f4f7fb"/>` +
        label((a + b) / 2, bar + 4, ps(pin) + " ps", "middle", "guideText");
    for (const [k, t] of [
      ["Launch", a],
      ["Capture", b],
    ]) {
      g += `<circle cx="${t}" cy="${ypin(0.5)}" r="4" fill="#1756ae" stroke="#fff" stroke-width="1.6"/>`;
      if (w >= 660) g += label(t - 10, ypin(0.48) + 3, k, "end", "label");
    }
    $("wave").innerHTML = svg(
      w,
      h,
      "Pad and project clock voltages. Two rising edges arrive " +
        ps(pin) +
        " picoseconds apart.",
      g,
    );
  }
  function edges() {
    const { bracket, sample } = now;
    const index = state.channel === "pad" ? 1 : 2,
      pin = index === 2;
    const w = Math.max(
        140,
        ($("edges").firstElementChild?.clientWidth || 300) - 24,
      ),
      h = 146;
    for (const [i, k] of [
      [0, "launch"],
      [2, "capture"],
    ]) {
      const group = bracket.bands[i],
        t = group.rise;
      const range = 130;
      const x = (stamp) => 8 + ((w - 16) * (stamp - t + range)) / (2 * range),
        y = (v) => 110 - v * 88;
      let g = `<rect class="bound" x="${x(group.lo)}" width="${x(group.hi) - x(group.lo)}" y="8" height="111"/>`;
      g +=
        line(8, y(0.5), w - 8, y(0.5), "guide") +
        line(x(t), 9, x(t), 119, "vline");
      g += trace(
        sample.plot,
        index,
        t - range,
        t + range,
        x,
        y,
        pin ? "chip" : "pad",
      );
      const { origin, pitch } = bracket;
      const end = Math.floor((t + range - origin) / pitch);
      for (let j = Math.ceil((t - range - origin) / pitch); j <= end; j++) {
        const stamp = origin + j * pitch,
          ambiguous = j > group.l && j < group.r;
        const cy = y(voltage(sample.plot, index, stamp)),
          r = Math.min(3.8, Math.max(1.2, (w * pitch) / 580));
        g += `<circle cx="${x(stamp)}" cy="${cy}" r="${ambiguous ? Math.max(r, 3.5) : r}" stroke-width="0.9" class="${ambiguous ? "uncertain" : "ult"}"/>`;
      }
      g +=
        label(8, h - 9, "−130", "start") +
        label(x(t), h - 9, "0") +
        label(w - 8, h - 9, "+130 ps", "end");
      $(k + "Edge").innerHTML = svg(
        w,
        h,
        "Samples within 130 picoseconds of the " + k + " edge",
        g,
      );
    }
  }
  function adjust() {
    const { record, pin, delta, sample, byteResults } = now;
    $("spacing").textContent = ps(pin);
    $("errorPs").innerHTML =
      `<b>${signed(delta)} ps</b> from the ${pp(sample.clk.target)} ps target`;
    const intervals = sample.clk.wave.crossings[50].map(N);
    const falls = [intervals[1] - intervals[0], intervals[3] - intervals[2]];
    $("caption").innerHTML =
      `Time in ns from the first pad rise. The local high times are <b>${ps(falls[0])}</b> and <b>${ps(falls[1])} ps</b>. Each trace has its own voltage scale.`;
    const idx = state.setting === "fine" ? 1 : 0;
    for (const k of ["a", "b", "c"]) {
      const v = data.records[[state.layout, state.trial, k].join("/")],
        error = Math.abs(v.pin[idx] - 1532000) / 1000;
      const button = $("policy-" + k);
      button.setAttribute("aria-pressed", String(k === state.level));
      button.querySelector(".track span").style.width =
        Math.min(100, (error * 100) / 45) + "%";
      button.querySelector("strong").textContent = ps(error) + " ps";
    }
    const a = data.records[[state.layout, state.trial, "b"].join("/")],
      c = data.records[[state.layout, state.trial, "c"].join("/")];
    const sensitivity =
      (Math.min(...a.pin.map((t) => Math.abs(t - 1532000))) -
        Math.max(...c.pin.map((t) => Math.abs(t - 1532000)))) /
      2000;
    $("sensitivity").innerHTML =
      state.level === "d"
        ? "The wide guard checks a 5,000 ps interval. It is excluded from the policy comparison."
        : `Opposing errors of <b>${pp(sensitivity)} ps</b> per policy could erase the inverse estimate’s lead over the fixed offset across both settings.`;
    $("goal").textContent = "Target byte " + record.target;
    const bits = byteResults.filter((x) => x.bit).length,
      words = byteResults.filter((x) => x.byte).length;
    $("readSummary").textContent =
      `${bits} of 8 correct on bit 3 · ${words} of 8 correct on all bits`;
    $("lanes").innerHTML = byteResults
      .map(
        (r) =>
          `<div class="lane ${r.byte ? "good" : r.bit ? "partial" : "wrong"}"><div class="laneName">${r.role}<span aria-label="Address ${r.address}">${r.address}</span></div><b>${r.value}</b><small>${r.byte ? "Byte correct" : r.bit ? "Bit 3 only" : "Bit 3 wrong"}</small></div>`,
      )
      .join("");
    const hits = byteResults.filter((r) => r.forecast === r.bit).length;
    const direct = byteResults.filter(
      (r, i) => r.value === data.reference[state.layout][i],
    ).length;
    $("laneNote").innerHTML =
      state.level === "d"
        ? "Wide guard. Every arithmetic lane and all control registers passed at both numerical settings."
        : state.trial === "draw0"
          ? "The reference returns to 131 after two updates. Reading 3 after launch distinguishes it from zero clocks. No bit forecast was assigned."
          : `<b>${hits} of 8 bit forecasts matched</b>, including forecast errors. ${direct} stored bytes matched direct drive. A correct bit 3 can hide errors in other bits.`;
    $("run").href =
      "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/" + record.run;
    $("raw").href =
      "https://github.com/nazeeh111/Silicon-Verdict/tree/" +
      record.archive +
      "/audit/transient/reports";
    plot();
  }
  function sampling() {
    const { bracket: b, coverage: q, channelData: ch } = now;
    $("offset").textContent =
      pp(state.phase / state.rate) + " ps of " + pp(b.pitch) + " ps";
    $("phase").setAttribute("aria-valuetext", $("offset").textContent);
    $("period").textContent =
      b.lo == null ? "No usable bracket" : pp(b.lo) + " – " + pp(b.hi) + " ps";
    const explanations = {
      ambiguous: "Consecutive uncertain samples",
      plateau: "Plateau too short",
      minimum: "Period below the allowed minimum",
      inside: "Fits the target window",
      outside: "Outside the target window",
    };
    $("verdict").textContent =
      explanations[b.state] + " · " + pp(ch.target) + " ±25 ps";
    $("verdict").classList.toggle("good", b.state === "inside");
    const f = N(q.fraction);
    const pc =
      f > 0 && f < 0.001
        ? "<0.1"
        : f < 1 && f > 0.999
          ? ">99.9"
          : pp(Number((f * 100).toFixed(1)));
    $("overall").textContent = q.inside
      ? "The interval qualifies at every sample phase. This is a statement about the model."
      : `${pc}% of the phase range qualifies. ${q.admitted ? "Every phase admits a bracket." : "At least one phase has no usable bracket."} The guarantee fails.`;
    for (const n of data.rates) {
      const info = ch.rates[n],
        button = $("rate-" + n),
        status = info.inside
          ? "all"
          : N(info.fraction) > 0 || info.knots.inside
            ? "some"
            : "none";
      button.className = status;
      button.setAttribute("aria-pressed", String(n === state.rate));
      button.innerHTML = `<b>${n}</b>${{ all: "All phases", some: "Some", none: "None" }[status]}`;
      button.setAttribute(
        "aria-label",
        n + " GSa/s, " + status + " phases qualify",
      );
    }
    edges();
  }
  function separation() {
    const result = calc.compare(data, state);
    const area = $("range-list");
    area.replaceChildren();
    $("range-condition").textContent =
      "Absolute error at the modeled project pin for this layout and input at " +
      state.rate +
      " GSa/s. Each range covers all phases and both solver settings for the 1,532 ps target.";
    if (!result) {
      $("range-result").textContent =
        "Comparison withheld because a command or its wide guard has an invalid phase.";
      return;
    }
    const { errors_ps: range, decisions } = result;
    const max = Math.max(...Object.values(range).map((pair) => pair[1]));
    for (const key of ["a", "b", "c"]) {
      const [low, high] = range[key];
      const row = document.createElement("div");
      row.className = "range-row";
      const title = document.createElement("span"),
        meter = document.createElement("div"),
        band = document.createElement("i"),
        label = document.createElement("span");
      title.textContent = names[key];
      meter.className = "universe";
      meter.setAttribute("aria-hidden", "true");
      band.style.left = (100 * low) / max + "%";
      band.style.width = (100 * (high - low)) / max + "%";
      meter.append(band);
      label.textContent = pp(low) + " – " + pp(high) + " ps";
      row.append(title, meter, label);
      area.append(row);
    }
    const direct = decisions.a,
      fixed = decisions.b;
    let verdict;
    if (direct.status === "better" && fixed.status === "overlap") {
      verdict =
        "Inverse is closer than direct by at least " +
        pp(direct.guaranteed_advantage_ps) +
        " ps. Its range overlaps the fixed offset.";
    } else if (direct.status === "overlap" && fixed.status === "overlap") {
      verdict =
        "The inverse range overlaps both alternatives. These brackets cannot certify a winner.";
    } else throw Error("Unexpected policy comparison");
    $("range-result").textContent = verdict;
  }

  function parameters() {
    const args = new URLSearchParams(location.hash.slice(1)),
      s = { ...initial };
    for (const [k, allowed] of Object.entries(menus))
      if (allowed.includes(args.get(k)))
        s[k] = k === "rate" ? Number(args.get(k)) : args.get(k);
    const step = args.get("phase");
    if (/^(0|[1-9][0-9]{0,2})$/.test(step)) s.phase = Number(step);
    return s;
  }
  function render(justPhase = false) {
    try {
      now = calc.inspect(data, state);
      $("results").hidden = false;
      $("address").hidden = true;
      if (!justPhase) {
        for (const [k, v] of Object.entries(state)) $(k).value = String(v);
        adjust();
        separation();
      }
      sampling();
      $("live").textContent =
        ps(now.pin) +
        " ps delivered. " +
        $("readSummary").textContent +
        ". " +
        $("period").textContent +
        ". " +
        $("verdict").textContent;
    } catch (e) {
      fail(e);
    }
  }
  function change(fields, drag = false) {
    state = { ...state, ...fields };
    const hash = "#" + new URLSearchParams(state).toString();
    if (location.hash !== hash)
      history[drag ? "replaceState" : "pushState"](null, "", hash);
    render(drag);
  }
  function initialize() {
    if (
      !data ||
      !calc ||
      !data.simulation ||
      data.device !== false ||
      Object.keys(data.records).length !== 16
    )
      throw Error("Missing clock evidence");
    for (const n of data.rates) {
      $("rate").add(new Option(n + " GSa/s", String(n)));
      const b = document.createElement("button");
      b.type = "button";
      b.id = "rate-" + n;
      b.onclick = () => change({ rate: n });
      $("rates").append(b);
    }
    for (const [level, caption] of Object.entries(names)) {
      const b = document.createElement("button");
      b.type = "button";
      b.id = "policy-" + level;
      b.className = "policy";
      b.innerHTML = `<span>${caption}<br><small>${pp(data.commands[level])} ps</small></span><span class="track"><span></span></span><strong></strong>`;
      b.onclick = () => change({ level });
      $("policies").append(b);
    }
    $("edges").innerHTML =
      `<div class="edge"><h3>Launch rise</h3><div id="launchEdge"></div></div><div class="edge"><h3>Capture rise</h3><div id="captureEdge"></div></div>`;
    for (const k of Object.keys(menus))
      $(k).addEventListener("change", () =>
        change({ [k]: k === "rate" ? Number($(k).value) : $(k).value }),
      );
    $("phase").addEventListener("input", () =>
      change({ phase: Number($("phase").value) }, true),
    );
    $("clear").onclick = () => change(initial);
    $("copy").onclick = async () => {
      const url = new URL(location.href);
      url.hash = new URLSearchParams(state);
      try {
        await navigator.clipboard.writeText(url.href);
        $("copy").textContent = "Link copied";
        setTimeout(() => ($("copy").textContent = "Copy link"), 1400);
      } catch {
        $("address").value = url.href;
        $("address").hidden = false;
        $("address").select();
      }
    };
    $("download").onclick = () => {
      const obj = {
        evidence: "simulation_only",
        device: false,
        approved: false,
        selection: state,
        raw: now.sample.raw,
        run: now.record.run,
        archive: now.record.archive,
        plan: data.plan,
        sampling: data.sampling,
        transfer: data.transfer,
        period_ps: now.pin,
        request_ps: now.record.command,
        scored_target_ps: now.channelData.target,
        lanes: now.byteResults,
        sampled: now.bracket,
        policy_comparison: calc.compare(data, state),
        all_phase: now.coverage,
        threshold_times_ps: now.channelData.wave,
      };
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob([JSON.stringify(obj, null, 2) + "\n"], {
          type: "application/json",
        }),
      );
      a.download = `clock-${Object.values(state).join("-")}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2500);
    };
    window.addEventListener("hashchange", () => {
      state = parameters();
      render();
    });
    let prev;
    const size = new ResizeObserver(() => {
      const w = $("wave").clientWidth;
      if (prev !== w && now) {
        prev = w;
        plot();
        edges();
      }
    });
    state = parameters();
    render();
    size.observe($("wave"));
  }
  try {
    initialize();
  } catch (e) {
    fail(e);
  }
})();
