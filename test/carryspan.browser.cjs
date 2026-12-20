"use strict";
// Browser regression for the site's offline bundle and the GitHub Pages deployment.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { pathToFileURL } = require("node:url");
const { mkdirSync, readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const live = process.argv.includes("--live");
const url = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/carryspan/?v=" +
    process.env.GITHUB_SHA
  : pathToFileURL(resolve("docs/carryspan/index.html")).href;
const prefix = "build/ui/placement-" + (live ? "public" : "offline");

async function run() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const page = await browser.newPage({
      acceptDownloads: true,
      viewport: { width: 1440, height: 987 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.status() + " " + r.url());
    });
    mkdirSync("build/ui", { recursive: true });
    await page.goto(url, { waitUntil: "load", timeout: 45000 });
    const el = (s) => page.locator(s);
    const text = (id) => el("#" + id).textContent();
    const radio = async (key, value) =>
      el('label:has(input[name="' + key + '"][value="' + value + '"])').click();
    const capture = async (name, full = true) =>
      page.screenshot({ path: prefix + "-" + name + ".png", fullPage: full });
    await el("#grid .current").waitFor({ timeout: 10000 });
    assert.match(await text("consequence"), /634\.202/);
    await capture("desktop");
    for (const width of [
      320, 350, 375, 389, 420, 500, 560, 650, 680, 681, 768, 850, 900, 901, 920,
      960, 1000, 1024, 1090, 1091, 1180, 1320, 1440,
    ]) {
      await page.setViewportSize({ width, height: 890 });
      const faults = await page.evaluate(() => {
        const bad = [];
        for (const key of [
          "html",
          "header",
          "h1",
          ".intro",
          ".board",
          "#ranks",
          ".surface",
          ".toolbar",
          ".ranks",
          "#slope",
          ".rankList button",
          ".decision",
          ".inspect",
          "#evidence",
          ".links",
          "footer",
        ]) {
          for (const elem of document.querySelectorAll(key)) {
            if (elem.scrollWidth > elem.clientWidth + 2)
              bad.push([key, elem.scrollWidth, elem.clientWidth]);
          }
        }
        return bad;
      });
      if (width === 375) await capture("phone");
      if (width === 920) await capture("tablet", false);
      if (faults.length)
        errors.push("width=" + width + " " + JSON.stringify(faults));
    }
    for (const d of ["64", "60"]) {
      await radio("density", d);
      assert.equal((await text("status")).includes("nine loads"), d === "64");
      for (const c of ["ff", "tt", "ss"]) {
        await radio("corner", c);
        assert.equal(await el(".rankList").count(), 2);
        for (const l of [0, 1]) {
          await radio("layout", l);
          for (const s of ["rise", "fall"]) {
            await radio("sign", s);
            assert.equal(await el("#grid button").count(), 256);
            await el("#worst").click();
            assert.equal(await el("#tapScale .tick").count(), 17);
            if (await el("#gap").isEnabled()) {
              await el("#gap").click();
              assert.match(await text("bitState"), /Cofactor only/);
            }
          }
        }
      }
    }
    await el("#reset").click();
    await el("#radius").press("End");
    assert.match(await text("decisionTag"), /Unresolved/);
    await el("#radius").press("Home");
    assert.match(await text("decisionTag"), /reverses/);
    await el("#left").selectOption("skip8");
    assert.match(await text("decisionTag"), /holds/);
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      el("#csv").click(),
    ]);
    const csv = readFileSync(await download.path(), "utf8")
      .trim()
      .split(/\r?\n/);
    assert.equal(csv.length, 49);
    assert.equal(csv.filter((t) => t.includes(",true,")).length, 12);
    await page.setViewportSize({ width: 360, height: 800 });
    await el("#reset").click();
    await el("#grid [data-idx='31']").click();
    await page.keyboard.press("ArrowDown");
    assert.match(await text("bitTitle"), /Lane 1 · Bit 31/);
    await el(".wire summary").click();
    assert.equal(await el("#raw code").count(), 4);
    await capture("mobile-command", false);
    if (errors.length) {
      console.log(
        "::error title=Placement views::" +
          JSON.stringify(errors).slice(0, 950),
      );
      throw Error("layout or console errors");
    }
    console.log(
      "Verified 23 widths, 24 views, keyboard controls and the downloaded CSV",
      live ? "live" : "offline",
    );
  } finally {
    await browser.close();
  }
}
run().catch((err) => {
  console.log("::error title=Placement browser::" + String(err).slice(0, 360));
  process.exitCode = 1;
});
