"use strict";
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { mkdirSync, readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { execFileSync } = require("node:child_process");
async function test() {
  const live = process.argv.includes("--live"),
    local = resolve("docs/compare/index.html"),
    url = live
      ? "https://nazeeh111.github.io/Silicon-Verdict/compare/index.html?rev=" +
        process.env.GITHUB_SHA
      : pathToFileURL(local).href;
  const root = resolve("build/ui/compare-" + (live ? "web" : "disk"));
  mkdirSync(root, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const ctx = await browser.newContext({
        acceptDownloads: true,
        offline: !live,
        viewport: { width: 1300, height: 960 },
      }),
      p = await ctx.newPage(),
      errors = [];
    p.setDefaultTimeout(9500);
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("request", (r) => {
      if (r.url() !== url && !r.url().startsWith("blob:")) errors.push(r.url());
    });
    const res = await p.goto(url);
    if (live)
      assert(readFileSync(local).equals(await res.body()), "page differs");
    const read = (id) => p.locator("#" + id).innerText(),
      click = (id) => p.locator("#" + id).click();
    const py = (...args) =>
      execFileSync(
        "python3",
        ["-IB", resolve("output/replication/compare.pyz"), ...args],
        { cwd: root, encoding: "utf8", timeout: 65000 },
      );
    let count = 0;
    async function grab(id, name) {
      assert.deepEqual(errors, []);
      assert(await p.locator("#" + id).isEnabled(), id + " unavailable");
      const [d] = await Promise.all([p.waitForEvent("download"), click(id)]);
      await d.saveAs(resolve(root, name + ".json"));
    }
    async function proof(...args) {
      // The same specification must verify every protocol.
      if (count === 0) await grab("model", "model");
      await grab("proof", "proof");
      count++;
      return py("verify", "model.json", "proof.json", ...args);
    }
    async function fit(w) {
      await p.setViewportSize({ width: w, height: 995 });
      const bad = await p.evaluate(() =>
        [
          document.documentElement,
          ...document.querySelectorAll(
            "header, #bars,.value, #bench, #steps, button, h1, select, pre, .pair, #status, .workspace, .below",
          ),
        ]
          .filter((e) => e.offsetWidth > 0 && e.scrollWidth > e.clientWidth + 2)
          .map((e) => e.id || e.className || e.tagName),
      );
      assert.deepEqual(bad, [], "layout " + w + " " + bad.join(","));
    }
    async function snap(tag) {
      if (!live) return;
      await p.evaluate(() => scrollTo(0, 0));
      const a = await p.screenshot({
        type: "jpeg",
        quality: 73,
        path: resolve(root, tag + ".jpg"),
      });
      const b = a.toString("base64");
      console.log("::group::Public comparison preview " + tag);
      for (let i = 0; i < b.length; i += 5000)
        console.log("PUBLIC_DUEL_PREVIEW", tag, i, b.slice(i, i + 5000));
      console.log("::endgroup::");
    }
    assert.equal(await p.locator("#example option").count(), 37);
    assert.match(await read("fixed"), /18\.1179%/);
    assert.match(await read("adaptive"), /0\.2001%/);
    assert.equal(await read("reply0"), "Delta");
    assert.equal(await read("reply1"), "Direct");
    await snap("desk");
    const widths = [
      300, 320, 365, 375, 389, 390, 430, 540, 570, 571, 730, 840, 841, 900,
      1040, 1200, 1440,
    ];
    for (const w of widths) await fit(w);
    await fit(390);
    await snap("phone");
    await click("reply1");
    assert.equal(await read("reply1"), "Fold");
    await click("reply0");
    assert.equal(await read("question"), "Choose Direct");
    assert.match(await proof("--answers", "RL"), /Choose Direct/);
    await click("back");
    await click("reply1");
    assert.equal(await read("question"), "Choose Fold");
    await click("fixed");
    assert.match(await proof(), /181,179/);
    await click("guard");
    await click("reply1");
    await click("reply0");
    assert.match(await read("detail"), /0.2001%/);
    await click("reply0");
    assert.match(
      await proof("--answers", "RLL"),
      /Forecast-independent choice/,
    );
    await click("meter");
    assert.match(await proof("--ppm", "1000"), /1,000 ppm/);
    await click("loss");
    await fit(320);
    await p.fill("#reading2", "");
    assert.match(await read("computed"), /^Choose/);
    await proof("--ppm", "1000", "--lost", "1");
    await grab("values", "values");
    const given = JSON.parse(
      py(
        "read",
        "model.json",
        "proof.json",
        "values.json",
        "--ppm",
        "1000",
        "--lost",
        "1",
        "--calibrated",
      ),
    );
    assert((await read("computed")).includes(given.choice));
    await fit(1220);
    await snap("readings");
    await p.fill("#reading3", "");
    assert.match(await read("computed"), /^Hold/);
    await click("retry");
    await p.fill("#reading1", "1");
    assert.match(await read("computed"), /outside/);
    await click("adaptive");
    for (const mode of ["one-free", "shared", "separate"]) {
      await p.selectOption("#mode", mode);
      for (const value of await p
        .locator("#example option")
        .evaluateAll((a) => a.map((x) => x.value))) {
        await p.selectOption("#example", value);
        assert(!/undefined|NaN|Infinity/.test(await read("bench")));
        assert.deepEqual(errors, []);
      }
    }
    await fit(1200);
    // Labels on the paper background cannot inherit the dark-panel palette.
    const contrast = await p.evaluate(() => {
      const lum = (css) => {
        const [r, g, b] = css
          .match(/[0-9.]+/g)
          .slice(0, 3)
          .map((x) => {
            const c = Number(x) / 255;
            return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
          });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      return ["missTitle", "incident"].map((id) => {
        const label = document.getElementById(id);
        let parent = label;
        while (
          parent &&
          getComputedStyle(parent).backgroundColor === "rgba(0, 0, 0, 0)"
        )
          parent = parent.parentElement;
        const a = lum(getComputedStyle(label).color);
        const b = lum(getComputedStyle(parent).backgroundColor);
        return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      });
    });
    assert(
      contrast.every((value) => value >= 4.5),
      "historical labels " + contrast.join(","),
    );
    console.log(
      "Historical contrast",
      contrast.map((x) => x.toFixed(2)).join(" "),
    );
    assert.match(await read("verdict"), /still fit/);
    await click("pointC");
    assert.match(await read("verdict"), /forecast fails/);
    assert.match(await read("conflict"), /A \+ C, B \+ C, C \+ D/);
    if (live) {
      const pixels = await p
        .locator("#failures")
        .screenshot({ type: "jpeg", quality: 74 });
      const bytes = pixels.toString("base64");
      console.log("::group::Historical replay preview");
      for (let i = 0; i < bytes.length; i += 5000)
        console.log(
          "PUBLIC_DUEL_PREVIEW",
          "failures",
          i,
          bytes.slice(i, i + 5000),
        );
      console.log("::endgroup::");
    }
    await p.selectOption("#incident", "reference.8.8");
    await fit(320);
    assert.match(await read("verdict"), /No readings/);
    await click("pointB");
    assert.match(await read("verdict"), /still fit/);
    await click("pointA");
    assert.match(await read("conflict"), /A \+ B/);
    await click("tested");
    await click("revealAll");
    assert.match(await read("conflict"), /A \+ D/);
    await fit(1220);
    await click("reset");
    await p.locator("#reply0").press("Enter");
    assert.equal(await read("reply0"), "Delta");
    assert.deepEqual(errors, []);
    console.log(
      "Decision replay",
      live ? "public" : "offline",
      111,
      "menus",
      widths.length,
      "widths",
      count,
      "proofs and one reading verified",
    );
  } finally {
    await browser.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
