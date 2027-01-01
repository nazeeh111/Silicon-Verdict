"use strict";
// Standalone, network-free explorer and round trips from public test fixtures.
const assert = require("node:assert/strict");
const { mkdirSync, readFileSync, writeFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { execFileSync } = require("node:child_process");
const { chromium } = require("playwright");

async function review() {
  const live = process.argv.includes("--live");
  const file = resolve("docs/margins/index.html");
  const url = live
    ? "https://nazeeh111.github.io/Silicon-Verdict/margins/index.html?rev=" +
      process.env.GITHUB_SHA
    : pathToFileURL(file).href;
  const out = resolve("build/ui/margins-" + (live ? "live" : "local"));
  mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const ctx = await browser.newContext({
      offline: !live,
      viewport: { width: 1340, height: 975 },
      acceptDownloads: true,
    });
    const page = await ctx.newPage();
    page.setDefaultTimeout(13000);
    const errors = [],
      requests = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("request", (r) => {
      if (r.url() !== url && !r.url().startsWith("blob:"))
        requests.push(r.url());
    });
    const response = await page.goto(url);
    if (live) {
      assert.equal(response.status(), 200);
      assert(
        readFileSync(file).equals(await response.body()),
        "published content",
      );
    }
    const read = (id) => page.locator("#" + id).innerText();
    const title = async (t) => assert.equal(await read("title"), t);
    const click = (selector) => page.locator(selector).click();
    const select = (code) => page.selectOption("#case", code);
    const states = async () => [
      await read("tag"),
      await read("title"),
      await read("bound"),
    ];
    const snap = async (key) => {
      await page.evaluate(() => scrollTo(0, 0));
      const pixels = await page.screenshot({
        path: resolve(out, key + ".jpg"),
        type: "jpeg",
        quality: 73,
      });
      if (live) {
        const b = pixels.toString("base64");
        console.log("::group::Public placement preview " + key);
        for (let i = 0; i < b.length; i += 5000)
          console.log("PUBLIC_MARGIN_PREVIEW", key, i, b.slice(i, i + 5000));
        console.log("::endgroup::");
      }
    };
    const widths = [
      300, 320, 350, 365, 390, 430, 540, 639, 640, 641, 760, 865, 866, 970,
      1000, 1001, 1060, 1200, 1440,
    ];
    async function fit(width) {
      await page.setViewportSize({ width, height: 960 });
      const failures = await page.evaluate(() => {
        const bad = [];
        if (document.documentElement.scrollWidth > innerWidth + 1)
          bad.push("document");
        for (const el of document.querySelectorAll(
          "header, main, .workspace, #verdict, aside, .plotblock, #chart, h1, h2, .setup, .step, .tabs, .control, button, footer, #method, #explain",
        )) {
          if (!el.getBoundingClientRect().width) continue;
          if (el.scrollWidth - el.clientWidth > 3)
            bad.push([
              el.id || el.className || el.tagName,
              el.scrollWidth,
              el.clientWidth,
            ]);
        }
        const chart = document.querySelector("#chart svg");
        if (chart && chart.getBoundingClientRect().width) {
          const c = chart.getBoundingClientRect();
          for (const t of chart.querySelectorAll("text")) {
            const r = t.getBoundingClientRect();
            if (r.left < c.left - 6 || r.right > c.right + 6)
              bad.push([t.textContent, r.left, r.right]);
          }
        }
        return bad;
      });
      assert.deepEqual(
        failures,
        [],
        "overflow at " + width + " " + JSON.stringify(failures),
      );
    }
    let exports = 0;
    async function verify(extra = []) {
      const [download] = await Promise.all([
        page.waitForEvent("download"),
        click("#export"),
      ]);
      const path = resolve(out, "saved-" + ++exports + ".json");
      await download.saveAs(path);
      const text = execFileSync(
        "python3",
        ["-IB", "bench/filter/stress/view/check_view.py", path, ...extra],
        { encoding: "utf8", timeout: 60000 },
      );
      assert.match(text, /Verified/);
      return JSON.parse(readFileSync(path, "utf8"));
    }
    assert.deepEqual(errors, []);
    await title("No design meets the limit");
    assert.equal(await page.locator("#case option").count(), 37);
    assert.equal(await read("countlabel"), "8 / 12");
    assert.equal(await read("bound"), "1.0469%");
    assert.equal((await verify()).result.proof.length, 8);
    await snap("blocked");
    for (const width of widths) await fit(width);
    await fit(390);
    await snap("phone");
    await fit(1340);
    await click("#prev");
    await title("Run Direct at seed 97");
    assert.equal((await verify()).result.status, "continue");
    await click("#actions button");
    await title("No design meets the limit");
    await click("#actions button:first-child");
    await title("Choose Delta");
    assert.equal((await verify()).result.choice, "Delta");
    await click("#reset");
    await click("#actions button:last-child");
    await title("Choose Delta");
    await select("reserve-09-27");
    await title("Choose Direct");
    assert.match(await read("change"), /up to 3\.4773%/);
    await click("#actions button:first-child");
    assert.equal(await read("radiusOut"), "±3.4773%");
    await title("Choose Direct");
    await verify();
    await click("#actions button:last-child");
    assert.equal(await read("radiusOut"), "±3.4774%");
    assert.notEqual(await read("title"), "Choose Direct");
    await verify();
    await select("smoothing-05-15");
    assert.equal(await read("countlabel"), "6 / 12");
    await title("Run Fold at seed 53");
    await click("#grid [data-job='5']");
    await title("Choose Butterfly");
    await click("#hide");
    await title("Choose Butterfly");
    assert.equal(await read("countlabel"), "6 / 12");
    await verify();
    await select("phase-07-31");
    await title("Choose Delta");
    await click("#all");
    await title("Choose Delta");
    await page.selectOption("#inspect", "Direct");
    assert.match(await read("pair"), /^Direct versus /);
    await verify();
    await click("#first");
    await snap("winner");
    await select("panel-13-31");
    await click("#nominal");
    await title("Choose Delta");
    await page.locator("#common").press("End");
    await title("No design meets the limit");
    await verify();
    for (const tag of await page
      .locator("#case option")
      .evaluateAll((list) => list.map((v) => v.value))) {
      await select(tag);
      await click("#all");
      assert(!(await page.locator("#export").isDisabled()));
      assert.match(await read("explain"), /\bns\b/);
      assert(
        !(await page
          .locator("#chart")
          .evaluate((e) => /NaN|Infinity/.test(e.innerHTML))),
      );
      assert.deepEqual(errors, []);
    }
    await select("reserve-11-15");
    const before = await states();
    await page.setInputFiles("#local", {
      name: "broken.json",
      mimeType: "application/json",
      buffer: Buffer.from('["wire-1",["<img src=x>"]]'),
    });
    await page.waitForFunction(() =>
      document.querySelector("#notice").innerText.includes("rejected"),
    );
    assert.deepEqual(await states(), before);
    const local = await page.evaluate(
      () =>
        JSON.parse(document.querySelector("#samples").textContent)[
          "rtl-clamp"
        ][2],
    );
    local[1][0] = "UnfamiliarNameForTheFirstCircuit001";
    const saved = resolve(out, "local.json");
    writeFileSync(saved, JSON.stringify(local));
    await page.setInputFiles("#local", saved);
    await page.waitForFunction(
      () => document.querySelector("#case").value === "private",
    );
    await title("Choose Signs");
    await fit(320);
    await verify(["--input", saved]);
    await select("phase-03-11");
    await page.locator("#count").press("Home");
    assert.equal(await read("countlabel"), "0 / 12");
    await title("Run Direct at seed 17");
    await verify();
    await page.locator("#count").press("End");
    await title("Choose Delta");
    assert.deepEqual(requests, []);
    assert.deepEqual(errors, []);
    console.log(
      "Placement margins",
      live ? "published" : "offline",
      "37 cases,",
      widths.length,
      "widths,",
      exports,
      "verified exports. No external requests.",
    );
  } finally {
    await browser.close();
  }
}
review().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
