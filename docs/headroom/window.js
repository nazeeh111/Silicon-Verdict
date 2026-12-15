/* All periods and edges are integer half-femtoseconds until display. */
"use strict";
(function () {
  const names = ["paired-instrumented", "paired-image", "scaled"];
  const labels = ["Detailed build", "Image build", "RC stress ×1.25"];
  const units = n => String(n / 2000).replace("-", "−");
  const time = n => units(n) + " ps";
  const ticks = text => Math.round(Number(text) * 2000);
  const margin = (at, [a, b, h]) => Math.min(at - a, b - at, h);
  const source = "https://github.com/nazeeh111/Silicon-Verdict/tree/";
  const lane = ["Direct 2", "Direct 7", "Prefix 3", "Prefix 6"];

  function check(data) {
    if (data?.physical !== false || data.decision !== "HOLD" ||
        data.digital !== "f33c4e4df6cc38174382a6ece6136385ab7e9f1596686bc95d41223144e1eae3" ||
        data.electrical !== "7e51226a83133e01567942198d8826058566867eb608a870d012136f523e6084" ||
        data.paired !== "38866da2292dafaa315cf904b31bb168985da614defb81429994930b7771d2e9" ||
        data.rows?.length !== 6) return false;
    const keys = new Set();
    let paired = 0, gaps = 0;
    function intersection(a,b,z) {
      return z[0] === Math.max(a[0],b[0]) && z[1] === Math.min(a[1],b[1]) && z[2] === Math.min(a[2],b[2]);
    }
    let matched = 0, preferred = 0, unresolved = 0, stress = 0, differences = 0;
    for (const row of data.rows) {
      if (!["ff","ss","tt"].includes(row.corner) || !["executed","stored"].includes(row.code) ||
          row.target !== (row.code === "stored" ? "1100" : "0011") ||
          row.tests?.length !== 3 || !Number.isSafeInteger(row.fixed)) return false;
      keys.add(row.code + "/" + row.corner);
      const {nominal:a, default:b, common:z, scaled} = row.times;
      const t = row.times, joint = t["paired-common"];
      const builds = ["paired-instrumented","paired-image"];
      const names = ["nominal","default","common","scaled","paired-common",...builds,
        ...builds.flatMap(n => [n+"/nominal", n+"/default"])];
      if (Object.keys(t).length !== names.length ||
          !names.every(n => t[n]?.length === 3 && t[n].every(v => Number.isSafeInteger(v) && v > 0 && v % 2 === 0)) ||
          !intersection(a,b,z) || margin(row.fixed,z) <= 0 ||
          !builds.every(n => intersection(t[n+"/nominal"],t[n+"/default"],t[n])) ||
          !intersection(t[builds[0]],t[builds[1]],joint) || margin(row.fixed,t[builds[0]]) <= 0 ||
          row.fixed * 2 !== a[0] + a[1]) return false;
      paired += Number(margin(row.fixed,joint) > 0);
      gaps += Number(joint[0] >= joint[1]);
      stress += Number(margin(row.fixed,scaled) > 0);
      for (const [i,t] of row.tests.entries()) {
        const {central:u, fine:v} = t.waves;
        if (t.extra !== [50,100,175][i] || (u.bits === v.bits) !== t.eligible ||
            ![u,v].every(d => /^[0-9a-f]{40}$/.test(d.source) &&
              d.lead?.length === 4 && d.lead.every(Number.isFinite)) ||
            ![t.scaled,t.common,u.bits,v.bits].every(s => /^[01]{4}$/.test(s)) ||
            !(ticks(t.spacing) > 0 && margin(ticks(t.spacing),a) <= 0)) return false;
        if (t.eligible) {
          matched += Number(u.bits === t.common);
          preferred += Number(u.bits === t.scaled);
        } else unresolved++;
        differences += Number(t.scaled !== t.common);
      }
    }
    return keys.size === 6 && matched === 12 && preferred === 16 && differences === 4 &&
      unresolved === 1 && stress === 4 && paired === 4 && gaps === 1;
  }
  if (typeof module !== "undefined") module.exports = {check, margin, ticks, units};
  if (typeof document === "undefined") return;
  const data = window.svWindowStudy;
  if (!check(data)) return;
  const el = id => document.getElementById(id);
  const set = (id, value) => {el(id).textContent = value;};
  const make = (tag, value, css) => {
    const n = document.createElement(tag);
    if (value !== undefined) n.textContent = value;
    if (css) n.className = css;
    return n;
  };
  const clock = el("clock");
  let row, pick, bars, low, high;

  function choose(t) {
    pick = t;
    const {central:a, fine:b} = t.waves;
    const disagree = lane.filter((v,i) => a.bits[i] !== b.bits[i]);
    set("chosen", t.spacing + " ps");
    const split = a.bits[0] !== a.bits[1] || a.bits[2] !== a.bits[3];
    const correct = ["Common","Scaled"].filter(k => t[k.toLowerCase()] === a.bits);
    const msg = !t.eligible
      ? "Unresolved. " + disagree.join(" and ") + " changed between solver settings. Neither forecast receives credit."
      : (row.target === a.bits ? "All four lanes hit the target. " :
         split ? "The two replicas disagree. " : "All four lanes retained the old bit. ") +
        (correct.length === 0 ? "Neither rule predicted this reading." :
         correct.length === 2 ? "Both rules predicted this reading." :
         "Only " + correct[0] + " predicted this reading.");
    set("description", msg);
    el("signals").replaceChildren();
    const display = x => (x > 0 ? "+" : "") + x.toFixed(2).replace("-", "−");
    for (const [i,name] of lane.entries()) {
      const tr = make("tr"), th = make("th",name);
      th.scope = "row";
      const mark = a.bits[i] === b.bits[i] ? "" : "differ";
      tr.append(th,make("td",display(a.lead[i])),make("td",display(b.lead[i])),
        make("td",a.bits[i],mark),make("td",b.bits[i],mark));
      el("signals").append(tr);
    }
    for (const [i,tr] of Array.from(el("settings").rows).entries()) {
      tr.classList.toggle("active",row.tests[i] === t);
      tr.querySelector("button").setAttribute("aria-pressed",String(row.tests[i] === t));
    }
    el("coarse").href = source + a.source + "/audit/transient/reports/headroom";
    el("fine").href = source + b.source + "/audit/transient/reports/headroom";
  }

  function signal() {
    set("target", "Target " + row.target);
    el("settings").replaceChildren();
    for (const trial of row.tests) {
      const tr = make("tr"), th = make("th"), button = make("button",trial.extra + " ps");
      th.scope = "row";
      button.type = "button";
      button.addEventListener("click", () => choose(trial));
      th.append(button);
      const bit = trial.waves.central.bits;
      const cls = name => trial.eligible ? (bit === trial[name] ? "hit" : "miss") : "";
      tr.append(th,make("td",trial.common,cls("common")),make("td",trial.scaled,cls("scaled")),
        make("td",trial.eligible ? bit : "Unclear",trial.eligible ? "" : "unresolved"));
      el("settings").append(tr);
    }
    choose(row.tests.find(s => !s.eligible) || row.tests.find(s => s.common !== s.scaled) ||
      row.tests.find(s => s.waves.central.bits !== row.target) || row.tests[1]);
  }

  function position(v) { return 100 * (v-low)/(high-low); }

  function render() {
    const at = clock.valueAsNumber;
    set("period",time(at));
    clock.setAttribute("aria-valuetext",time(at));
    set("change", at === row.fixed ? "Original period" :
      time(Math.abs(at-row.fixed)) + (at < row.fixed ? " earlier" : " later"));
    const m = margin(at,row.times["paired-common"]);
    set("joint",time(m));
    el("joint").className = m > 0 ? "hit" : "miss";
    const [a,b] = row.times["paired-common"];
    set("center", a < b ? "Joint midpoint" : "Gap center");
    if (a >= b) {
      set("verdict", "No common period. The lower limit exceeds the upper by " +
        time(a-b) + ". The strict test fails for every setting at ±25 ps.");
    } else {
      set("verdict", (m > 0 ? "Inside both builds. " :
        m === 0 ? "At a limit. The strict test fails. " : "Outside the joint interval. ") +
        "Both require a period above " + units(a) + " and below " + units(b) + " ps.");
    }
    const before = margin(row.fixed,row.times.common);
    const now = margin(row.fixed,row.times["paired-common"]);
    set("comparison","At the original " + time(row.fixed) + ", the first study gave " +
      time(before) + " of margin. Across both builds the margin is " + time(now) + ".");
    for (const {key, marker, value} of bars) {
      marker.style.left = position(at) + "%";
      const distance = margin(at,row.times[key]);
      value.textContent = (distance > 0 ? "Pass · " : "Fail · ") + time(distance);
      value.className = distance > 0 ? "hit" : "miss";
    }
  }

  function draw(at) {
    const limits = names.flatMap(k => row.times[k].slice(0,2));
    const left = Math.min(at,...limits), right = Math.max(at,...limits);
    const pad = Math.max(2000, Math.ceil((right-left)/9));
    low = left-pad;
    high = right+pad;
    clock.min = low; clock.max = high; clock.value = at;
    set("start",time(low)); set("end",time(high));
    bars = [];
    el("bars").replaceChildren();
    for (const [i,key] of names.entries()) {
      const [a,b] = row.times[key], blank = a >= b;
      const bar = make("div",undefined,"bar"), line = make("div",undefined,"line");
      const desc = blank ? "Closed · " + time(a-b) + " gap" :
        "(" + units(a) + ", " + units(b) + ") ps";
      const value = make("strong");
      line.append(make("strong",labels[i]), make("span",desc,"bounds"), value);
      const area = make("div",undefined,"rail"), marker = make("b");
      area.setAttribute("aria-hidden","true");
      const fill = make("i",undefined, blank ? "empty" : i === 2 ? "stress" : "");
      fill.style.left = position(Math.min(a,b)) + "%";
      fill.style.width = (Math.abs(a-b)/(high-low)*100) + "%";
      area.append(fill,marker);
      bar.append(line,area);
      el("bars").append(bar);
      bars.push({key,marker,value});
    }
    render();
  }

  function select() {
    row = data.rows.find(s => s.code === el("input").value && s.corner === el("view").value);
    draw(row.fixed);
    signal();
  }
  clock.addEventListener("input",render);
  for (const name of ["input","view"]) el(name).addEventListener("change",select);
  for (const [id,calc] of [
    ["earliest",a => a],["latest",(a,b) => b],["center",(a,b) => (a+b)/2]
  ]) {
    el(id).addEventListener("click",() => draw(calc(...row.times["paired-common"])));
  }
  el("restore").addEventListener("click",() => draw(row.fixed));
  el("try").addEventListener("click",() => {
    draw(ticks(pick.spacing));
    clock.focus({preventScroll:true});
    el("timing").scrollIntoView({block:"nearest"});
  });
  el("unstable").addEventListener("click",() => {
    el("input").value = "executed"; el("view").value = "ss"; select();
    el("settings").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
    el("transistor").scrollIntoView({block:"nearest"});
  });
  select();
  el("app").hidden = false;
  el("fallback").hidden = true;
})();
