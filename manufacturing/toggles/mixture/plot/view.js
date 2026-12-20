"use strict";
(() => {
  const N = 65536,
    MAX = 4 * N;
  const modes = ["mixed", "swapped"];
  const caption = { mixed: "Mixed", swapped: "Swapped" };
  const defaults = { r: 10000, d: 25, k: N / 4 };
  const fmt = (n) => n.toLocaleString("en-US");
  const ratio = (k) => k / (N + k);
  const budget = (x) => Number.isSafeInteger(x) && x >= 0 && x <= MAX;
  const setting = (s) => "?" + new URLSearchParams({ r: s.r, d: s.d, k: s.k });
  function parse(query) {
    const u = new URLSearchParams(query);
    const int = (name, allowed) => {
      const raw = u.get(name);
      if (u.getAll(name).length !== 1 || !/^(0|[1-9][0-9]{0,5})$/.test(raw))
        return defaults[name];
      return allowed(Number(raw)) ? Number(raw) : defaults[name];
    };
    return {
      r: int("r", (v) => [0, 1000, 10000].includes(v)),
      d: int("d", (v) => [0, 25, 50, 75, 100].includes(v)),
      k: int("k", budget),
    };
  }
  function choose(records, s) {
    if (!budget(s.k)) throw new Error("Invalid extra-launch limit");
    const rows = modes.map((m) => {
      const matches = records.filter(
        (row) => row.m === m && row.r === s.r && row.d === s.d,
      );
      if (matches.length !== 1) throw new Error("Incomplete comparison");
      const row = matches[0];
      const rule = "?pair=" + m + "&mode=winner&word=" + row.w;
      return {
        ...row,
        reversing: s.k >= row.k,
        title: caption[m],
        link: row.k ? "../toggles/index.html" + rule : null,
      };
    });
    const risk = rows.filter((x) => x.reversing);
    const title = [
      "West stays ahead in both assignments",
      risk.length ? "East can win in " + risk[0].title : "",
      "East can win in both assignments",
    ][risk.length];
    const detail = [
      "Every permitted mix keeps West’s score lower. The first possible reversal needs " +
        fmt(Math.min(...rows.map((x) => x.k))) +
        " extra launches.",
      "One assignment admits a reversal within your limit. West keeps the lower score in " +
        (rows.find((x) => !x.reversing)?.title || "") +
        " for every permitted mix.",
      "Each assignment has a reversing example within your limit. The examples can use different errors and different inputs.",
    ][risk.length];
    return { rows, title, detail };
  }
  function marks(width, rows, k) {
    const widthPx = Math.max(240, Math.round(width));
    const pad = 17,
      span = widthPx - 2 * pad;
    const pos = (f) => pad + (span * f) / ratio(MAX);
    const marker = pos(ratio(k));
    const ink = "#102b3e",
      muted = "#4c6570";
    const marks = [];
    function label(x, y, txt, side, font, weight, fill) {
      marks.push([
        "text",
        {
          x,
          y,
          "text-anchor": side,
          "font-size": font,
          "font-weight": weight,
          fill,
        },
        txt,
      ]);
    }
    for (let i = 0; i <= 4; i++) {
      const x = pos(i / 5);
      label(x, 173, i * 20 + "%", "middle", 12, 500, muted);
    }
    rows.forEach((row, i) => {
      const y = i * 76 + 36;
      const x = pos(ratio(row.k));
      label(0, y - 14, row.title, "start", 14, 680, ink);
      label(
        widthPx,
        y - 14,
        row.k ? row.share + " at " + fmt(row.k) : "Possible at zero",
        "end",
        13,
        620,
        muted,
      );
      marks.push([
        "rect",
        {
          x: pad,
          y,
          width: span,
          height: 27,
          fill: "url(#slant)",
          stroke: "#bacac4",
          "stroke-width": 0.8,
        },
      ]);
      marks.push([
        "rect",
        { x: pad, y, width: x - pad, height: 27, fill: "#007467" },
      ]);
      for (let n = 1; n <= 3; n++) {
        const a = pos(n / 5);
        marks.push([
          "line",
          {
            x1: a,
            x2: a,
            y1: y,
            y2: y + 27,
            stroke: "white",
            "stroke-width": 1,
            "stroke-opacity": 0.65,
          },
        ]);
      }
      for (const [stroke, w] of [
        ["white", 4],
        [ink, 2.4],
      ]) {
        marks.push([
          "line",
          {
            x1: marker,
            x2: marker,
            y1: y - 6,
            y2: y + 33,
            stroke,
            "stroke-width": w,
            "stroke-dasharray": "5 3",
          },
        ]);
      }
    });
    return { width: widthPx, marks };
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { choose, parse, budget, marks, setting, ratio };
    return;
  }
  const by = (id) => document.getElementById(id);
  const records = JSON.parse(by("records").textContent);
  const form = by("controls"),
    slider = by("repetitions"),
    num = by("number");
  const svg = by("scale"),
    root = by("marks");
  const state = parse(location.search);
  let current;
  function paint() {
    const g = marks(svg.getBoundingClientRect().width, current.rows, state.k);
    svg.setAttribute("viewBox", "0 0 " + g.width + " 190");
    root.replaceChildren(
      ...g.marks.map(([tag, attrs, label]) => {
        const node = document.createElementNS(svg.namespaceURI, tag);
        for (const [name, value] of Object.entries(attrs))
          node.setAttribute(name, value);
        if (label) node.textContent = label;
        return node;
      }),
    );
  }
  function append(parent, name, txt = "", cls = "") {
    const n = document.createElement(name);
    n.textContent = txt;
    if (cls) n.className = cls;
    parent.append(n);
    return n;
  }
  const witnesses = modes.map((m, i) => {
    const el = append(by("witnesses"), "article", "", "proof");
    const heading = append(el, "h3", caption[m] + " ");
    const status = append(heading, "span");
    const count = append(el, "p", "", "count");
    const example = append(el, "p");
    const controls = append(el, "div", "", "btns");
    function jump(title, delta) {
      const b = append(controls, "button", title);
      b.type = "button";
      b.setAttribute("aria-label", title + " for " + caption[m]);
      b.addEventListener("click", () => update(current.rows[i].k + delta));
      return b;
    }
    const previous = jump("Last guarantee", -1);
    jump("First reversal", 0);
    return (row) => {
      status.className = row.reversing ? "risk" : "";
      status.textContent = row.reversing
        ? "Reversal possible"
        : "West guaranteed";
      count.textContent = fmt(row.k) + " ";
      append(
        count,
        "span",
        row.k ? "extras to first reversal" : "extras needed",
      );
      example.replaceChildren();
      if (row.link) {
        append(example, "a", "Word " + fmt(row.w)).href = row.link;
        example.append(" repeated at this boundary");
      } else example.append("The uniform sweep alone");
      example.append(
        " can give East a lead of at least " + row.advantage + " summed fF.",
      );
      previous.disabled = row.k === 0;
    };
  });
  function update(k, editing = false) {
    if (!budget(k)) return;
    state.k = k;
    current = choose(records, state);
    form.elements.r.value = state.r;
    form.elements.d.value = state.d;
    slider.value = k;
    if (!editing) num.value = k;
    const percent = (ratio(k) * 100).toFixed(2) + "%";
    by("percent").value = percent;
    const limit = fmt(k) + " extras (" + percent + ")";
    by("example").textContent =
      fmt(state.r) +
      " ppm common · " +
      state.d +
      " ppm separate · " +
      fmt(k) +
      " extras";
    by("conclusion").textContent = current.title;
    by("interpret").textContent = current.detail;
    by("repeats-desc").textContent =
      "Your limit is " +
      limit +
      ". " +
      current.rows
        .map(
          (r) =>
            r.title + " first admits a reversal at " + fmt(r.k) + " extras.",
        )
        .join(" ");
    slider.setAttribute("aria-valuetext", limit);
    current.rows.forEach((r, i) => witnesses[i](r));
    by("permalink").href = setting(state);
    for (const tr of document.querySelectorAll("#all tbody tr")) {
      const active = +tr.dataset.r === state.r && +tr.dataset.d === state.d;
      tr.classList.toggle("current", active);
      if (active) tr.setAttribute("aria-current", "true");
      else tr.removeAttribute("aria-current");
    }
    paint();
  }
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    update(state.k);
  });
  form.addEventListener("reset", (e) => {
    e.preventDefault();
    Object.assign(state, defaults);
    update(state.k);
  });
  form.addEventListener("change", (e) => {
    if (e.target.type === "radio") {
      state[e.target.name] = Number(e.target.value);
      update(state.k);
    }
  });
  num.addEventListener("input", () => update(num.valueAsNumber, true));
  num.addEventListener("blur", () => update(state.k));
  slider.addEventListener("input", () => update(slider.valueAsNumber));
  document.querySelector(".work").hidden = false;
  update(state.k);
  if ("ResizeObserver" in window) new ResizeObserver(paint).observe(svg);
  else window.addEventListener("resize", paint);
})();
