"use strict";

(() => {
  const model = svOrders;
  const el = (id) => document.getElementById(id);
  const names = ["Direct first", "Neural first"];
  const newTag = (tag, cls, text) => {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text !== undefined) item.textContent = text;
    return item;
  };
  const digits = (v, n = 3) => Math.abs(v).toFixed(n);
  const sign = (v) => (v > 0 ? "+" : v < 0 ? "−" : "");
  const tone = (v) => (v < 0 ? "direct" : v > 0 ? "neural" : "tie");
  const ps = (v, signed = true) =>
    (signed ? sign(v) : "") +
    (v !== 0 && Math.abs(v) < 0.0005 ? "<0.001" : digits(v)) +
    " ps";
  const pct = (v, n = 2) =>
    v !== 0 && v < 0.000001
      ? (v * 100).toExponential(2) + "%"
      : v === 1
        ? "100%"
        : v === 0
          ? "0%"
          : v * 100 < 0.01
            ? (v * 100).toPrecision(3) + "%"
            : v * 100 > 99.99
              ? ">99.99%"
              : digits(v * 100, n) + "%";
  let s = model.parse(location.hash);
  const buttons = model.widths.map((w) => {
    const button = newTag("button", "choice");
    button.type = "button";
    button.dataset.width = w;
    button.addEventListener("click", () => change({ width: w }));
    el("plots").append(button);
    return button;
  });

  function chart(data) {
    const all = data.rows.flatMap((row) =>
      row.orders.map((x) => Math.abs(x.gap)),
    );
    const top = Math.max(...all);
    const step =
      [
        10, 25, 50, 100, 150, 200, 300, 400, 500, 750, 1000, 1500, 2000, 3000,
        5000,
      ].find((v) => v >= top * 1.03) || Math.ceil(top / 1000) * 1000;
    el("min").textContent = "−" + step;
    el("max").textContent = "+" + step + " ps";
    const single = s.population === "single";
    const what = single
      ? "this class"
      : s.population === "uniform"
        ? "uniform inputs"
        : "equal class weights";
    el("result").textContent =
      data.flipped +
      " of 3 pairs change winner with " +
      what +
      " at the " +
      model.corners[s.corner].toLowerCase() +
      " corner.";
    data.rows.forEach((row, i) => {
      const b = buttons[i];
      b.setAttribute("aria-pressed", String(row.width === s.width));
      const plot = newTag("span", "rail");
      const offsets = row.orders.map((a) => 50 + (50 * a.gap) / step);
      const path = newTag("span", "path");
      path.style.left = Math.min(...offsets) + "%";
      path.style.width = Math.abs(offsets[0] - offsets[1]) + "%";
      plot.append(path);
      const values = newTag("span", "values");
      const description = [];
      row.orders.forEach((a, j) => {
        const shape = j === 0 ? "circle" : "square";
        const mark = newTag("i", shape + " " + tone(a.gap));
        mark.style.left = offsets[j] + "%";
        if (Math.abs(offsets[0] - offsets[1]) < 7) mark.classList.add("near");
        plot.append(mark);
        const label = newTag("span", tone(a.gap));
        label.append(newTag("i", shape), document.createTextNode(ps(a.gap)));
        // Keep the numeric labels in the same spatial order as the marks.
        if (j === 1 && offsets[1] < offsets[0]) values.prepend(label);
        else values.append(label);
        description.push(
          names[j] +
            ", " +
            ps(a.gap) +
            ", " +
            (a.winner === "Tie" ? "tie" : a.winner + " leads"),
        );
      });
      const pick = newTag("span", "label", row.width + " bits");
      b.setAttribute(
        "aria-label",
        row.width + " protected bits. " + description.join(". "),
      );
      b.replaceChildren(pick, plot, values);
    });
  }

  function costs({ orders, width }) {
    el("chosen").textContent = width + " bits";
    const parts = orders.map((row, i) => {
      const group = newTag("section", "outcome");
      const top = newTag("h3", null, names[i]);
      const value = newTag("strong", null, ps(row.cost, false));
      const amount = newTag("span", "amount");
      amount.append(value, document.createTextNode(" excess"));
      const decision =
        row.forecast === null
          ? row.choice + " selected"
          : "Forecast gap " + ps(row.forecast) + " favors " + row.choice;
      const right =
        row.winner === "Tie"
          ? "routed tie"
          : row.winner + " leads after routing";
      group.append(
        top,
        amount,
        newTag("p", null, decision + ". " + right + "."),
      );
      return group;
    });
    el("prediction").replaceChildren(...parts);
    el("cost-note").textContent =
      "Excess is the added mean period from choosing one adder over the better one for this input population.";
  }

  function trace(data) {
    const row = data.selected;
    const idx = s.carry * 33 + s.k;
    el("share").textContent =
      pct(row.switched) +
      " of the selected input mass switches winner. " +
      pct(row.strict) +
      " also clears both 50 ps margins.";
    el("track").replaceChildren(
      ...row.states.slice(33 * s.carry, 33 * s.carry + 33).map((v, i) => {
        const mark = newTag(
          "span",
          ["same", "minor", "major"][v] + (i === s.k ? " current" : ""),
        );
        return mark;
      }),
    );
    el("k").textContent = String(s.k);
    const a = row.orders[0].values[idx],
      b = row.orders[1].values[idx];
    el("case").textContent =
      "This class has " +
      pct(data.probability, 4) +
      " probability under uniform inputs. Direct first gives " +
      ps(a.gap) +
      " and Neural first gives " +
      ps(b.gap) +
      ". " +
      [
        "The winner stays the same or there is a tie.",
        "The winner changes within at least one 50 ps margin.",
        "The winner changes with both gaps over 50 ps.",
      ][row.states[idx]];
    el("isolate").textContent =
      s.population === "single" ? "Use uniform inputs" : "Use this class above";
  }

  function targets(data) {
    const { bits, flags, old, missing, fraction, average } = data.coverage;
    el("targets").replaceChildren(
      ...bits.map((bit, j) => {
        const tr = newTag("tr");
        const title = newTag("th", null, j < 2 ? "Direct" : "Neural");
        title.scope = "row";
        tr.append(
          title,
          newTag("td", null, j % 2),
          newTag("td", null, old[j]),
          newTag("td", old[j] !== bit ? "changed" : "", bit),
          newTag("td", flags[j] ? "direct" : "neural", flags[j] ? "Yes" : "No"),
        );
        return tr;
      }),
    );
    el("target-title").textContent =
      "Bit positions at carry " +
      s.carry +
      ", length " +
      s.k +
      " and width " +
      s.width;
    el("probability").textContent =
      "Joint visibility is " +
      pct(average, 4) +
      " for the selected population and " +
      pct(fraction) +
      " in this class.";
    el("why").textContent =
      missing.length === 0
        ? "All four targets are protected in this class."
        : "Visibility requires " +
          missing
            .map((bit) => "Q[" + bit + "] = " + (s.carry ^ Number(bit < s.k)))
            .join(" and ") +
          ". " +
          (missing.length === 1
            ? "That leaves half the class visible."
            : "Each distinct requirement halves visibility.");
  }

  function render() {
    for (const name of ["corner", "carry"]) {
      for (const radio of document.getElementsByName(name))
        radio.checked = radio.value === String(s[name]);
    }
    for (const key of ["population", "rule", "mask"]) el(key).value = s[key];
    el("length").value = s.k;
    const data = model.evaluate(svOrderData, s);
    chart(data);
    costs(data.selected);
    trace(data);
    targets(data);
    const fragment = model.hash(s);
    if (location.hash !== fragment) history.replaceState(null, "", fragment);
    el("permalink").value = location.href;
  }
  function change(fix) {
    s = { ...s, ...fix };
    render();
  }
  for (const name of ["corner", "carry"]) {
    for (const radio of document.getElementsByName(name)) {
      radio.addEventListener("change", () =>
        change({
          [name]: name === "carry" ? Number(radio.value) : radio.value,
        }),
      );
    }
  }
  for (const key of ["population", "rule", "mask"])
    el(key).addEventListener("change", () => change({ [key]: el(key).value }));
  el("length").addEventListener("input", (e) =>
    change({ k: Number(e.target.value) }),
  );
  function move(id) {
    const node = el(id);
    node.setAttribute("tabindex", "-1");
    node.focus({ preventScroll: true });
    node.scrollIntoView({ block: "start" });
  }
  el("isolate").addEventListener("click", () => {
    change({ population: s.population === "single" ? "uniform" : "single" });
    move("plot");
  });
  el("witness").addEventListener("click", () => {
    change({ ...model.initial, width: 0 });
    move("target-title");
  });
  el("link").addEventListener("click", () => {
    const show = el("share-url").hidden;
    el("link").setAttribute("aria-expanded", String(show));
    el("share-url").hidden = !show;
    if (show) {
      el("permalink").focus();
      el("permalink").select();
    }
  });
  el("permalink").addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      el("link").click();
      el("link").focus();
    }
  });
  el("reset").addEventListener("click", () => change(model.initial));
  for (const link of document.querySelectorAll(
    'a[href="#plot"],a[href="#trace"]',
  )) {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      move(e.currentTarget.getAttribute("href").slice(1));
    });
  }
  window.addEventListener("hashchange", () => {
    s = model.parse(location.hash);
    render();
  });
  render();
})();
