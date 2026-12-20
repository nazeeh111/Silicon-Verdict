// Run inside the project’s existing manual verification workflow.
"use strict";
const assert = require("node:assert/strict");
const { readFileSync, mkdirSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

async function main() {
  const live = process.argv.includes("--live");
  const base = "https://nazeeh111.github.io/Silicon-Verdict/shared/";
  const url = live
    ? base + "?sha=" + process.env.GITHUB_SHA
    : pathToFileURL(resolve("docs/shared/index.html")).href;
  const engine = await chromium.launch({
    executablePath: process.env.SV_CHROMIUM,
    headless: true,
  });
  try {
    const context = await engine.newContext({
      viewport: { width: 1440, height: 1024 },
    });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (res) => {
      if (res.status() >= 400) errors.push(res.url());
    });
    if (live) {
      const response = await context.request.get(url);
      assert.equal(response.status(), 200);
      assert(
        (await response.body()).equals(readFileSync("docs/shared/index.html")),
        "deployed file changed",
      );
    }
    await page.goto(url);
    const txt = (sel) => page.locator(sel).innerText();
    await page.waitForSelector("#tool", { state: "visible", timeout: 15000 });
    assert.match(await txt("#headline"), /All eight agree and are wrong/);
    assert.equal(await txt("#expected"), "143");
    assert.match(await txt("#status"), /^0xA9/);
    assert.equal(await page.locator(".lanerow").count(), 8);
    assert.equal(await page.locator(".lanerow .cell").count(), 64);
    assert.equal(await page.locator("#site option").count(), 43);
    const root = resolve("build/ui");
    mkdirSync(root, { recursive: true });
    async function check(width, label) {
      await page.setViewportSize({ width, height: width < 550 ? 860 : 1010 });
      const result = await page.evaluate(() => ({
        width: document.documentElement.scrollWidth,
        svg: document.querySelector("#graphic svg").getBoundingClientRect()
          .width,
        clipped: [
          ...document.querySelectorAll(
            "button,.score,.stats,.byte,.echo p,.group,.verdict,#found,.lanerow,.map,.pairline",
          ),
        ]
          .filter(
            (x) =>
              x.getBoundingClientRect().width > 0 &&
              x.scrollWidth > x.clientWidth + 2,
          )
          .map((n) => n.textContent.slice(0, 65)),
        hidden: document.querySelectorAll(".lanerow[aria-pressed=true]").length,
        h1: document.querySelectorAll("h1").length,
      }));
      assert.equal(result.width, width, "horizontal scroll at " + width);
      assert.equal(result.h1, 1);
      assert.equal(result.hidden, 1);
      assert(result.svg >= 240 && result.svg <= 800);
      assert.deepEqual(
        result.clipped,
        [],
        "clipped text at " + width + " " + JSON.stringify(result.clipped),
      );
      assert.doesNotMatch(await txt("main"), /NaN|undefined|\[object Object\]/);
      if ((width === 1440 || width === 390) && !live)
        await page.screenshot({
          path: resolve(root, "shared-" + label + "-" + width + ".png"),
          fullPage: true,
        });
    }
    for (const width of [1440, 1024, 820, 768, 420, 390, 360, 320])
      await check(width, "original");
    for (const mode of ["four", "exchange4"]) {
      await page.click('[data-mode="' + mode + '"]');
      await page.click("#missed");
      await page.click("#mask");
      assert.match(await txt("#headline"), /correct/);
      await page.click("#isolated");
      assert.match(await txt("#headline"), /1 of 8/);
      await page.click("#healthy");
      assert.match(await txt("#status"), /^0xA1/);
      await page.click("#missed");
      await page.selectOption("#series", "remove");
      assert.match(await txt("#identified"), /32/);
      await page.selectOption("#series", "weaker");
      await page.selectOption("#bit", mode === "four" ? "2" : "1");
      await page.click('[data-lane="8"]');
      assert.match(await txt("#found"), /registers match/);
      assert.match(await txt("#identified"), /40/);
      assert.match(await txt("#distinct"), /64/);
      await page.selectOption("#series", "original");
      assert.match(await txt("#found"), /Only the register/);
      await page.fill("#a", "256");
      assert(await page.isVisible("#invalid"));
      await page.fill("#a", "255");
      await page.fill("#q", "233");
      assert.equal(await txt("#expected"), String((21 * 255 + 25 * 233) % 256));
      assert.match(await txt("#status"), /No trial/);
      await page.selectOption("#site", mode === "four" ? "41" : "36");
      await page.fill("#q", "0");
      await page.fill("#a", "30");
      assert.match(await txt("#status"), /^0xA8/);
      await page.locator("#diagnose").click();
      assert.match(await txt("#distances"), /993 .*993/);
      await page.click("#none");
      assert.match(await txt("#distances"), /^0 /);
      await page.click("#detect");
      assert.match(await txt("#foundCount"), /All shared/);
      await page.click("#diagnose");
      await page.click('[data-input="30"]');
      assert.doesNotMatch(await txt("#distances"), /^993/);
      await page.locator('[data-input="30"]').press("Space");
      assert.match(await txt("#distances"), /^993/);
      for (const w of [1440, 390, 320]) await check(w, mode);
      const [dl] = await Promise.all([
        page.waitForEvent("download"),
        page.click("#save"),
      ]);
      const record = JSON.parse(readFileSync(await dl.path(), "utf8"));
      assert.equal(record.physical, false);
      assert.equal(record.approved, false);
      assert.equal(record.selection.mode, mode);
      assert.equal(record.projection.serial.grade, "rejected");
      assert.equal(record.coverage.left, 0);
    }
    await page.click("#reset");
    assert.equal(await page.inputValue("#a"), "19");
    assert.equal(await page.inputValue("#site"), "17");
    assert.deepEqual(errors, []);
    console.log(
      "::notice title=Shared logic explorer::" +
        JSON.stringify({
          live,
          widths: [320, 360, 390, 420, 768, 820, 1024, 1440],
          images: 2,
          downloads: 2,
          errors: errors.length,
        }),
    );
  } finally {
    await engine.close();
  }
}
main().catch((e) => {
  console.error(e);
  console.log("::error::" + String(e).replaceAll("\n", " ").slice(0, 530));
  process.exitCode = 1;
});
