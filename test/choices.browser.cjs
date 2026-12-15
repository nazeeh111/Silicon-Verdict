const assert = require("node:assert/strict");
const { mkdirSync, readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

async function main() {
  const live = process.argv.includes("--live");
  const root = live
    ? "https://nazeeh111.github.io/Silicon-Verdict/"
    : pathToFileURL(resolve("docs") + "/").href;
  const key = live ? "?rev=" + process.env.GITHUB_SHA : "";
  const url = root + "compiler/index.html" + key,
    shots = resolve("build/ui");
  mkdirSync(shots, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const context = await browser.newContext({
      offline: !live,
      acceptDownloads: true,
    });
    if (live)
      for (const path of [
        "compiler/index.html",
        "compiler/trace.css",
        "compiler/choices.js",
        "compiler/trace.js",
        "compiler/logic.js",
      ]) {
        const got = await context.request.get(root + path + key);
        assert.equal(got.status(), 200, path);
        assert.deepEqual(await got.body(), readFileSync("docs/" + path));
      }
    const page = await context.newPage();
    const failures = [];
    page.on("pageerror", (e) => failures.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) failures.push(r.status() + " " + r.url());
    });
    page.setDefaultTimeout(8000);
    await page.goto(url);
    await page.waitForSelector(".diverge");
    const text = (selector) => page.locator(selector).innerText();
    async function check(view, width, save) {
      await page.setViewportSize({ width, height: width < 500 ? 870 : 960 });
      const size = await page.evaluate(() => [
        window.innerWidth,
        document.documentElement.scrollWidth,
        document.querySelectorAll("h1").length,
        document.querySelectorAll(".views button[aria-pressed=true]").length,
      ]);
      assert.deepEqual(size, [width, width, 1, 1], view + " " + size);
      assert.doesNotMatch(
        await text("#results"),
        /undefined|Infinity|NaN|object Object/,
      );
      if (save)
        await page.screenshot({
          path: resolve(shots, "choices-" + view + "-" + width + ".png"),
          fullPage: true,
        });
    }
    async function download(view) {
      const [file] = await Promise.all([
        page.waitForEvent("download"),
        page.click("#save"),
      ]);
      const body = JSON.parse(readFileSync(await file.path(), "utf8"));
      assert.equal(body.physical, false);
      assert.equal(body.measured, false);
      assert.equal(body.approved, false);
      assert.equal(body.scope, view);
      assert(Object.keys(body.inputs).length >= 24);
      assert.match(
        file.suggestedFilename(),
        new RegExp("verdict-" + view + "[.]json"),
      );
      return body.results;
    }
    for (const tab of [
      "integration",
      "filters",
      "products",
      "capture",
      "clock",
      "schedule",
    ]) {
      await page.click("#view-" + tab);
      for (const width of [1440, 1024, 768, 390, 320])
        await check(tab, width, width === 1440 || width === 390);
      await page.setViewportSize({ width: 1360, height: 930 });
      const data = await download(tab);
      if (tab === "integration") {
        assert.equal(data.forecast.delta, -310852);
        assert.deepEqual(data.loss_fs, [194739, 292486]);
        await page.selectOption("#arm", "ordinary");
        await page.selectOption("#corner", "ss");
        assert.equal(
          (await download(tab)).base[2].first_minus_second_fs,
          "-724860",
        );
        await page.reload();
        assert.equal(await page.inputValue("#corner"), "ss");
        await page.click("#reset");
      } else if (tab === "filters") {
        assert.equal(data.rows.length, 24);
        assert.equal(data.selection.task, "k39x45");
        await page.click("#pick-k39x51");
        assert.equal(await page.inputValue("#task"), "k39x51");
        await page.selectOption("#rule", "mapped_fs");
        await page.selectOption("#sample", "stress");
        await page.selectOption("#reference", "signed");
        assert.equal((await download(tab)).rows.length, 8);
        await page.locator("#operandQ").fill("250");
        await page.press("#operandQ", "Enter");
        const current = await download(tab);
        assert.equal(current.inputs[1], 250);
        await check(tab, 320, false);
        await page.click("#reset");
      } else if (tab === "products") {
        assert.equal(data.rows[2].againstTarget, "reversed");
        await page.click("#swap");
        assert.equal((await download(tab)).first, data.second);
        await page.click("#nextPair");
        assert.equal((await download(tab)).rows[2].againstTarget, "reversed");
        await page.selectOption("#corner", "ff");
        await page.reload();
        assert.equal(await page.inputValue("#corner"), "ff");
        await check(tab, 320, false);
        await page.click("#reset");
      } else if (tab === "clock") {
        assert.equal(data.order, "opposite");
        assert.equal(data.active.unconditional.difference, 279211);
        assert.equal(data.active.directed.difference, -825738);
        assert.equal(data.input.room, 334746);
        await page.selectOption("#trial", "compiler");
        assert.equal(await page.inputValue("#layout"), "base");
        await page.selectOption("#layout", "exchange");
        await page.selectOption("#corner", "ss");
        await page.selectOption("#stimulus", "6");
        await page.reload();
        const comp = await download(tab);
        assert.equal(comp.input.name, "compiler-draw5");
        assert.equal(comp.active.key, "ss");
        assert.equal(comp.layout, "exchange");
        await check(tab, 320, false);
        await page.click("#reset");
      } else if (tab === "schedule") {
        assert.equal(data.groups, 46);
        assert.equal(data.total, 799);
        await page.selectOption("#suite", "directed");
        await page.click("#burst-15");
        const trial = await download(tab);
        assert.equal(trial.groups, 182);
        assert.equal(trial.launch, 15);
        await page.selectOption("#power", "off");
        await page.selectOption("#repeat", "4");
        await page.selectOption("#levels", "7");
        await page.reload();
        assert.equal((await download(tab)).total, 5462);
        await check(tab, 320, false);
        await page.locator("[data-inspect]").first().click();
        const choice = await download("capture");
        assert.equal(choice.stage, "routed");
        assert.equal(choice.launch, 15);
        await page.goBack();
        await page.click("#reset");
      } else {
        assert.equal(data.witness.q2, 515);
        assert.equal(data.stage, "mapped");
        assert.equal(await page.locator(".matrix button").count(), 256);
        await page.click("#change-17");
        const added = await download(tab);
        assert.equal(added.stage, "routed");
        assert.deepEqual(added.allSix, { mapped: 0, routed: 24576 });
        assert.equal(added.registration, "p02-1-1");
        await page.reload();
        assert.equal(await page.inputValue("#stage"), "routed");
        await check("routing", 390, true);
        await check("routing", 1440, true);
        await page.click("#change-204");
        const removed = await download(tab);
        assert.deepEqual(removed.allSix, { mapped: 788, routed: 0 });
        assert.equal(removed.witness, null);
        await check("lost", 320, false);
        await page.selectOption("#stage", "mapped");
        assert.equal((await download(tab)).strict, 788);
        await page.click("#c-0");
        await page.keyboard.press("ArrowDown");
        assert.equal(await page.inputValue("#launch"), "1");
        await page.selectOption("#support", "pair01");
        await page.locator("#c-240").click();
        assert.equal((await download(tab)).witness, null);
        await page.click("#nextVector");
        assert.notEqual((await download(tab)).witness, null);
        await page.goBack();
        await page.goto(url + "#view=capture&launch=15&bit=0&support=pair12");
        assert.equal((await download(tab)).witness, null);
        await page.click("#reset");
      }
    }
    await page.goto(url + "#view=integration&arm=unsupported&task=unknown");
    assert.equal(await page.inputValue("#arm"), "compiler");
    await page.click("#view-filters");
    await page.click("#share");
    await page.waitForFunction(
      () =>
        document.querySelector(".manualLink") ||
        document.getElementById("share")?.textContent === "Copied",
    );
    assert.deepEqual(failures, []);
    await context.close();
    const offline = await browser.newContext({
      offline: !live,
      javaScriptEnabled: false,
    });
    const staticPage = await offline.newPage();
    await staticPage.goto(url);
    assert.match(await staticPage.innerText("#results"), /310.852 ps/);
    await offline.close();
    console.log(
      "PASS",
      live ? "published" : "offline",
      "4 views, 5 widths, navigation, controls, export, source and fallback checks",
    );
  } finally {
    await browser.close();
  }
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
