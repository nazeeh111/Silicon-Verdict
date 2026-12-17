"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const data = window.edgeEvidence,
    audit = window.edgeReplay;
  const gh = "https://github.com/nazeeh111/Silicon-Verdict/";
  const fields = ["layout", "input", "command", "setting", "channel"];
  const defaults = {
    layout: "four",
    input: "original",
    command: "c",
    setting: "fine",
    channel: "pad",
    rate: 16,
    side: 1,
  };
  const text = (id, value) => {
    $(id).textContent = value;
  };
  const ps = (fs, n = 3) =>
    (fs / 1000).toLocaleString("en-US", {
      maximumFractionDigits: n,
      minimumFractionDigits: n,
    });
  const short = (fs) =>
    (fs / 1000).toLocaleString("en-US", { maximumFractionDigits: 3 });
  const sign = (fs) => (fs > 0 ? "+" : fs < 0 ? "−" : "") + short(Math.abs(fs));
  const interval = (arr) => arr.map(short).join(" – ") + " ps";
  const select = (id, val) =>
    Array.from($(id).options).some((o) => o.value === val);
  const key = (s) => fields.map((k) => s[k]).join("/");
  const label = (k) =>
    k === 19 ? "Below 20%" : k === 80 ? "80% or more" : k + "–" + (k + 1) + "%";
  const xs = (list, f) => list.map(f).join("");
  const line = (x1, y1, x2, y2, c) =>
    '<line class="' +
    c +
    '" x1="' +
    x1 +
    '" y1="' +
    y1 +
    '" x2="' +
    x2 +
    '" y2="' +
    y2 +
    '"/>';
  const tick = (x, y, value, position = "middle", c = "") =>
    '<text x="' +
    x +
    '" y="' +
    y +
    '" class="' +
    c +
    '" text-anchor="' +
    position +
    '">' +
    value +
    "</text>";
  const svg = (w, h, name, body) =>
    '<svg viewBox="0 0 ' +
    w +
    " " +
    h +
    '" role="img" aria-label="' +
    name +
    '">' +
    body +
    "</svg>";
  let state, record, tally, download;
  function plot(k) {
    const host = $(k ? "capture" : "launch"),
      title = k ? "Second rise" : "First rise";
    const edge = record.edges[k * 2],
      base = record.saved.reference[k];
    const w = Math.max(
      270,
      Math.round(
        host.getBoundingClientRect().width -
          parseFloat(getComputedStyle(host).paddingInlineStart) -
          parseFloat(getComputedStyle(host).paddingInlineEnd),
      ),
    );
    const h = w >= 430 ? 201 : 175,
      x = (v) => 37 + ((w - 54) * (v + 105000)) / 210000,
      y = (p) => 12 + ((h - 50) * (98 - p)) / 96;
    const samples = record.saved.samples[k];
    let g = xs(
      [20, 50, 80],
      (v) =>
        line(38, y(v), w - 17, y(v), v === 50 ? "half" : "grid") +
        tick(28, y(v) + 4, v + "%", "end"),
    );
    g += xs(
      [-80000, -40000, 0, 40000, 80000],
      (i) =>
        line(x(i), y(97), x(i), y(0), i ? "grid" : "zero") +
        tick(x(i), h - 17, i === 0 ? "0 ps" : sign(i)),
    );
    const left = x(edge.low - base),
      right = x(edge.high - base);
    g +=
      '<rect class="bound" x="' +
      left +
      '" y="' +
      y(97) +
      '" width="' +
      (right - left) +
      '" height="' +
      (y(0) - y(97)) +
      '"/>';
    g +=
      '<polyline class="curve" points="' +
      record.item.shapes[k].map((v, i) => x(v) + "," + y(19 + i)).join(" ") +
      '"/>';
    for (const [i] of samples) {
      const v = record.labels[i],
        kept = v > 19 && v < 80;
      const xx = x(i * record.h - base),
        yy = y(kept ? v + 0.5 : v === 19 ? 19 : 81);
      g += line(xx, yy, xx, y(0), "guide");
      g +=
        '<circle class="chosen" cx="' +
        xx +
        '" cy="' +
        yy +
        '" r="' +
        (record.rate === 64 ? 4 : 5) +
        '" ' +
        (kept ? "" : 'style="fill:#0c263b"') +
        "><title>Sample " +
        i +
        " · " +
        label(v) +
        "</title></circle>";
      if (record.rate === 16 && w > 300) {
        let note = kept ? v + "%" : v === 19 ? "&lt;20%" : "≥80%";
        g += tick(xx, yy + (v >= 78 ? 23 : -12), note, "middle", "sample");
      }
    }
    const width = short(edge.high - edge.low);
    host.innerHTML =
      '<div class="plotname">' +
      title +
      "<span>" +
      width +
      " ps crossing window</span></div>" +
      svg(
        w,
        h,
        title +
          " in ps relative to its simulated crossing. Window width " +
          width +
          " ps.",
        g,
      );
  }
  function ruler() {
    const host = $("ruler"),
      w = Math.max(252, host.clientWidth),
      target = record.item.target;
    const r = record.table.interval;
    const error = Math.max(...r.map((z) => Math.abs(z - target)));
    const span = error <= 25000 ? 35000 : 70000;
    const x = (v) => 13 + ((w - 26) * (1 + (v - target) / span)) / 2;
    const x1 = x(target - 25000),
      x2 = x(target + 25000),
      a = x(r[0]),
      b = x(r[1]);
    let g =
      '<rect x="' +
      x1 +
      '" y="26" width="' +
      (x2 - x1) +
      '" height="24" rx="3" fill="#d1e8dc"/>';
    g += line(12, 38, w - 12, 38, "ruler");
    const pen = error <= 25000 ? "#006552" : "#9d421b";
    g +=
      '<path d="M' +
      a +
      " 31v14 M" +
      a +
      " 38H" +
      b +
      " M" +
      b +
      ' 31v14" fill="none" stroke-width="3.5" stroke="' +
      pen +
      '"/>';
    g +=
      '<path d="M' +
      x(target) +
      ' 18V54" stroke="#444e63" stroke-width="1.5" stroke-dasharray="3 3"/>';
    g += tick(x(target), 12, "Target " + short(target) + " ps");
    g += tick(x1, 67, "−25", "middle") + tick(x2, 67, "+25", "middle");
    g += tick(x(target), 67, "0");
    host.innerHTML = svg(
      w,
      74,
      "All-phase interval " + interval(r) + ", against a 25 ps tolerance.",
      g,
    );
    text(
      "meets",
      short(error) + " ps · " + (error > 25000 ? "outside" : "within") + " ±25",
    );
    $("meets").classList.toggle("outside", error > 25000);
  }
  function labels() {
    let q = 0;
    const output = [];
    record.saved.samples.forEach((list, k) => {
      let html =
        '<div class="set"><div class="sethead"><h3>' +
        (k ? "Second" : "First") +
        ' rise</h3><span id="n' +
        k +
        '"></span></div><div class="pair head"><span>Sample</span><span>Voltage bin</span><span>Time limit</span></div>';
      for (const [i, lo, hi] of list) {
        const id = "sample" + q;
        html +=
          '<div class="pair"><label for="' +
          id +
          '">' +
          sign(i * record.h - record.saved.reference[k]) +
          ' ps</label><select aria-label="' +
          (k ? "Second" : "First") +
          " rise, sample " +
          i +
          '" id="' +
          id +
          '" data-n="' +
          q +
          '">';
        for (let v = lo; v <= hi; v++)
          html +=
            '<option value="' +
            v +
            '" ' +
            (v === record.labels[i] ? "selected" : "") +
            ">" +
            label(v) +
            "</option>";
        html += '</select><small id="bound' + q + '"></small></div>';
        q++;
      }
      output.push(html + "</div>");
    });
    $("pickers").innerHTML = output.join("");
  }
  function detail() {
    let n = 0;
    for (const [k, list] of record.saved.samples.entries()) {
      const e = record.edges[k * 2];
      text(
        "n" + k,
        e.cells.length + " of " + list.length + " constrain the edge",
      );
      for (const [i] of list) {
        const c = e.cells.find((a) => a.index === i);
        const active = c && (c.low === e.low || c.high === e.high);
        const value = !c
          ? "Omitted"
          : c.low === e.low && c.high === e.high
            ? "Both ends"
            : c.low === e.low
              ? "Earliest"
              : c.high === e.high
                ? "Latest"
                : "Interior";
        $("bound" + n).innerHTML = active ? "<b>" + value + "</b>" : value;
        $("sample" + n).value = record.labels[i];
        n++;
      }
    }
  }
  function setUrl() {
    const params = new URLSearchParams();
    for (const k of [...fields, "rate", "side"]) params.set(k, state[k]);
    if (state.bits) params.set("bins", state.bits.join("-"));
    const url = "#" + params.toString();
    if (location.hash !== url) history.replaceState(null, "", url);
  }
  function fromUrl() {
    const p = new URLSearchParams(location.hash.slice(1));
    state = { ...defaults };
    for (const k of fields) if (select(k, p.get(k))) state[k] = p.get(k);
    if (["16", "32", "64"].includes(p.get("rate")))
      state.rate = Number(p.get("rate"));
    if (p.get("side") === "0") state.side = 0;
    const raw = p.get("bins");
    if (raw && /^\d{2}(-\d{2}){0,42}$/.test(raw)) {
      const z = raw.split("-").map(Number);
      const bounds =
        data.trials[key(state)].rates[state.rate].attempts[
          state.side
        ].samples.flat();
      if (
        z.length === bounds.length &&
        z.every((x, i) => bounds[i][1] <= x && x <= bounds[i][2])
      )
        state.bits = z;
    }
    render(true);
  }
  function render(fresh) {
    const baseline = audit.run(data, key(state), state.rate, state.side);
    if (state.bits && state.bits.join() === baseline.values.join())
      delete state.bits;
    record = state.bits
      ? audit.run(data, key(state), state.rate, state.side, state.bits)
      : baseline;
    $("reset").disabled = !state.bits;
    for (const k of fields) $(k).value = state[k];
    for (const button of document.querySelectorAll(".buttons button")) {
      const [k, v] = Object.entries(button.dataset)[0];
      button.setAttribute("aria-pressed", String(+v === state[k]));
    }
    text(
      "sample-title",
      short(record.h) +
        " ps sample spacing · " +
        (state.channel === "pad" ? "input pad" : "internal clock"),
    );
    text("phase", "Sample phase " + short(record.saved.phase) + " ps");
    const range = record.interval;
    text("current", interval(range));
    text(
      "delta",
      "Simulated separation " +
        short(record.item.actual) +
        " ps. The interval spans " +
        short(range[1] - range[0]) +
        " ps.",
    );
    text(
      "read-title",
      state.bits ? "Your edited sample sequence" : "This sample sequence",
    );
    if (fresh) labels();
    detail();
    plot(0);
    plot(1);
    ruler();
    const row = tally[state.channel + "/" + state.rate];
    text(
      "aggregate",
      "At " +
        state.rate +
        " GSa/s, " +
        row.passed +
        " of " +
        row.total +
        " " +
        (state.channel === "pad" ? "pad" : "internal clock") +
        " cases meet the timing requirement. The largest error bound is " +
        ps(row.worst) +
        " ps.",
    );
    $("counts").innerHTML = xs(
      [16, 32, 64],
      (r) =>
        '<tr class="' +
        (state.rate === r ? "active" : "") +
        '"><th scope="row">' +
        r +
        "</th>" +
        xs(
          ["pad", "clk"],
          (c) => "<td>" + tally[c + "/" + r].passed + " / 24</td>",
        ) +
        "</tr>",
    );
    const src = data.sources[key(state).split("/").slice(0, 4).join("/")];
    $("raw").href =
      gh + "blob/" + src.commit + "/audit/transient/reports/" + src.file;
    $("receipt").href = gh + "actions/runs/" + src.run;
    if (download) URL.revokeObjectURL(download);
    download = URL.createObjectURL(
      new Blob([JSON.stringify(audit.exportPacket(data, record)) + "\n"], {
        type: "application/json",
      }),
    );
    $("export").href = download;
    setUrl();
  }
  try {
    tally = audit.summary(data);
    $("loading").hidden = true;
    $("lab").hidden = false;
    fromUrl();
    for (const k of fields)
      $(k).addEventListener("change", () => {
        state[k] = $(k).value;
        delete state.bits;
        render(true);
      });
    for (const button of document.querySelectorAll(".buttons button")) {
      button.addEventListener("click", () => {
        const [k, v] = Object.entries(button.dataset)[0];
        state[k] = +v;
        delete state.bits;
        render(true);
      });
    }
    $("pickers").addEventListener("change", (e) => {
      if (e.target.dataset.n === undefined) return;
      state.bits = record.values.slice();
      state.bits[+e.target.dataset.n] = +e.target.value;
      render(false);
    });
    $("reset").addEventListener("click", () => {
      delete state.bits;
      render(false);
      $("sample0").focus();
    });
    window.addEventListener("hashchange", fromUrl);
    let frame;
    window.addEventListener("resize", () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        plot(0);
        plot(1);
        ruler();
      });
    });
  } catch (e) {
    console.error(e);
    $("lab").hidden = true;
    $("loading").hidden = false;
    text(
      "loading",
      "The saved examples could not be verified. Open the linked study for the original records.",
    );
  }
})();
