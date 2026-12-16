const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { readFileSync, mkdirSync } = require("node:fs");
const { pathToFileURL } = require("node:url");
const { resolve } = require("node:path");
async function main() {
  const live = process.argv.includes("--live"),
    root = live
      ? "https://nazeeh111.github.io/Silicon-Verdict/"
      : pathToFileURL(resolve("docs") + "/").href;
  const url =
    root + "lab/index.html" + (live ? "?rev=" + process.env.GITHUB_SHA : "");
  const shots = resolve("build/ui");
  mkdirSync(shots, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  let surface;
  const errors = [];
  try {
    const context = await browser.newContext({ acceptDownloads: true });
    if (live)
      for (const file of [
        "lab/index.html",
        "lab/lab.css",
        "lab/analysis.js",
        "lab/trials.js",
        "lab/lab.js",
        "research.css",
        "feedback/pulse.css",
      ]) {
        const data = await context.request.get(
          root + file + "?rev=" + process.env.GITHUB_SHA,
        );
        assert.equal(data.status(), 200);
        assert.deepEqual(await data.body(), readFileSync("docs/" + file), file);
      }
    const page = await context.newPage();
    surface = page;
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.url() + " " + r.status());
    });
    page.setDefaultTimeout(7000);
    await page.goto(url);
    await page.waitForSelector(".mapping");
    async function text() {
      return page.locator("#results").innerText();
    }
    async function view(name) {
      await page.locator('#views [value="' + name + '"]').click();
    }
    async function check(name, width, picture = false) {
      await page.setViewportSize({ width, height: width < 700 ? 880 : 970 });
      await page.evaluate(() => window.scrollTo(0, 0));
      const m = await page.evaluate(() => [
        document.documentElement.scrollWidth,
        document.querySelectorAll("h1").length,
        document.querySelectorAll(".views [aria-pressed=true]").length,
        new Set(
          [...document.querySelectorAll("#views button")].map(
            (e) => e.offsetTop,
          ),
        ).size,
        [...document.querySelectorAll("#filters select")].every(
          (el) => !!el.labels?.length,
        ),
        [
          ...document.querySelectorAll(
            ".bits span,.costline b,.metric strong,.signedrow b",
          ),
        ]
          .filter((el) => el.scrollWidth > el.clientWidth + 2)
          .map((e) => e.textContent),
      ]);
      assert.deepEqual(
        m,
        [width, 1, 1, 1, true, []],
        name + " " + width + " " + JSON.stringify(m),
      );
      assert.doesNotMatch(await text(), /undefined|Infinity|NaN|object Object/);
      if (picture && !live)
        await (
          name === "physical"
            ? page
                .locator(".panelLab")
                .filter({ has: page.locator(".mapGrid") })
            : page
        ).screenshot({
          path: resolve(shots, "lab-" + name + "-" + width + ".png"),
        });
    }
    async function downloads() {
      for (const id of ["save", "table"]) {
        const [file] = await Promise.all([
          page.waitForEvent("download"),
          page.click("#" + id),
        ]);
        const raw = readFileSync(await file.path(), "utf8");
        if (id === "save") {
          const item = JSON.parse(raw);
          assert.equal(item.physical, false);
          assert.equal(item.approved, false);
          assert.ok(item.parameters.view);
          assert.ok(Object.keys(item.source_sha256).length >= 14);
        } else {
          assert.ok(raw.startsWith('"evidence",'));
          const rows = raw.trimEnd().split(/\r?\n/).slice(1);
          const view = await page
            .locator("#views [aria-pressed=true]")
            .getAttribute("value");
          assert.equal(
            rows.length,
            {
              cost:
                view === "cost" && (await page.inputValue("#set")) !== "future"
                  ? 88
                  : 32,
              layout: 6,
              ties: 256,
              word:
                view === "word"
                  ? { bank: 9, single: 96, width: 14, rail: 12 }[
                      await page.inputValue("#study")
                    ]
                  : 9,
              loads: 111,
            }[view],
          );
          assert.ok(rows.every((line) => line.startsWith('"pre_silicon",')));
        }
      }
    }
    async function sizes(key) {
      await downloads();
      for (const width of [320, 390, 768, 1024, 1440])
        await check(key, width, width === 390 || width === 1440);
    }
    assert.equal(await page.inputValue("#task"), "k77x95");
    assert.match(await text(), /17.305/);
    await sizes("cost");
    await page.selectOption("#set", "initial");
    assert.match(await text(), /87 \/ 88/);
    assert.match(await text(), /Withheld/);
    await page.selectOption("#set", "repeat");
    assert.match(await text(), /88 \/ 88/);
    await page.selectOption("#policy", "oracle");
    await page.selectOption("#reference", "signed");
    await page.click(".strip button:nth-child(2)");
    const linked = page.url(),
      selected = await page.inputValue("#task");
    await page.click('[data-change="1"]');
    assert.notEqual(await page.inputValue("#task"), selected);
    await page.goBack();
    assert.equal(await page.inputValue("#task"), selected);
    await page.goto(linked);
    await page.reload();
    assert.equal(await page.inputValue("#task"), selected);
    await page.selectOption("#set", "extension");
    assert.equal(await page.inputValue("#task"), "k75x77");
    assert.equal(await page.inputValue("#policy"), "split");
    assert.equal(await page.inputValue("#reference"), "learned");
    assert.match(await text(), /12\.306/);
    assert.match(await text(), /41 · 28 · 19/);
    assert.match(await text(), /47 of 88/);
    await sizes("extension");
    await page.selectOption("#policy", "adaptive");
    await page.selectOption("#reference", "split");
    await page.selectOption("#task", "k67x75");
    assert.match(await text(), /18\.986/);
    await check("adaptive", 390);
    await view("layout");
    assert.match(await text(), /62.230/);
    assert.equal(await page.locator(".mapGrid svg").count(), 2);
    assert.equal(await page.locator("#copy").count(), 1);
    await sizes("layout");
    await page.selectOption("#case", "draw0");
    assert.match(await text(), /Unresolved/);
    await page.selectOption("#family", "filter");
    await page.selectOption("#case", "target");
    await check("flip", 390);
    await page.selectOption("#highlight", "0");
    assert.equal(await page.locator(".mapGrid circle").count(), 2);
    assert.equal(await page.locator(".mapGrid g rect").count(), 2);
    assert.match(await text(), /Resolved · \d+ cells/);
    const sizesOfViews = await page
      .locator(".insetLab svg")
      .evaluateAll((s) => s.map((x) => x.viewBox.baseVal.width));
    assert.equal(sizesOfViews.length, 2);
    assert.equal(sizesOfViews[0], sizesOfViews[1]);
    assert.ok(sizesOfViews[0] < 202080);
    await page.locator(".mapGrid").scrollIntoViewIfNeeded();
    await check("physical", 390, true);
    await check("physical", 1440, true);
    await downloads();
    await view("ties");
    assert.match(await text(), /197|59/);
    await sizes("ties");
    await page.selectOption("#repeat", "once");
    assert.match(await text(), /233/);
    await page.selectOption("#sample", "stress");
    assert.equal(await page.inputValue("#family"), "filter");
    await page.selectOption("#estimator", "interval");
    await check("interval", 320);
    await view("word");
    assert.match(await text(), /0 \/ 4/);
    await sizes("word");
    await page.selectOption("#test", "low");
    assert.match(await text(), /2 \/ 4/);
    await page.click("[data-value=guard]");
    assert.match(await text(), /4 \/ 4/);
    await page.selectOption("#corner", "ff");
    await page.selectOption("#level", "a");
    await check("point", 390);
    await page.selectOption("#study", "single");
    assert.equal(await page.inputValue("#trial"), "original");
    assert.equal(await page.inputValue("#level"), "b");
    assert.match(await text(), /8 \/ 8/);
    assert.match(await text(), /3 \/ 8/);
    await sizes("single");
    await page.selectOption("#focus", "bit");
    assert.equal(await page.locator(".oneBank .probeBit.pass").count(), 4);
    await page.selectOption("#level", "a");
    assert.match(await text(), /Excluded by the controls/);
    assert.doesNotMatch(await text(), /0 \/ 8/);
    await page.click('[data-select="trial"][data-value="full"]');
    await page.selectOption("#level", "c");
    assert.match(await text(), /State bit 54/);
    await page.selectOption("#site", "exchange4");
    await page.selectOption("#trial", "original");
    assert.match(await text(), /State bit 109/);
    await page.reload();
    assert.match(await text(), /State bit 109/);
    await check("unknown", 320);
    await page.selectOption("#study", "width");
    assert.equal(await page.inputValue("#spacing"), "1575");
    assert.equal(await page.locator(".tracePair svg").count(), 2);
    assert.match(await text(), /−11\.750/);
    await sizes("width");
    await page.selectOption("#solver", "refined");
    assert.match(await text(), /−11\.699/);
    await page.click('[data-value="1700"]');
    assert.match(await text(), /same 850 ps pulse/);
    await page.selectOption("#study", "rail");
    assert.equal(await page.locator(".powerBar").count(), 8);
    assert.match(await text(), /24\.425/);
    await sizes("rail");
    await page.selectOption("#amount", "total");
    await page.selectOption("#solver", "fine");
    assert.match(await text(), /24\.408/);
    await check("totals", 320);
    await view("loads");
    assert.equal(await page.inputValue("#wire"), "bank0.z131");
    assert.match(await text(), /Opposite signs/);
    assert.match(await text(), /−2\.789/);
    await sizes("loads");
    await page.selectOption("#boundary", "grounded");
    assert.match(await text(), /0 \/ 111/);
    await page.selectOption("#layout", "swapped");
    await page.selectOption("#wire", "net526");
    assert.match(await text(), /interval touched zero/);
    await check("zero", 320);
    await page.selectOption("#population", "draws_data");
    assert.equal(await page.locator(".capChart g").count(), 461);
    await check("reference", 390);
    await page.selectOption("#population", "target_clocks");
    await page.locator(".capChart g").last().click();
    assert.equal(
      await page.inputValue("#wire"),
      await page.locator(".capChart g").last().getAttribute("data-value"),
    );
    await check("wire", 390);

    await page.goto(
      url + "#view=ties&family=invalid&sample=stress&command=invalid",
    );
    await page.reload();
    assert.equal(await page.inputValue("#family"), "filter");
    await page.goto(url + "#view=not-a-view&policy=constructor&task=invalid");
    await page.reload();
    assert.equal(await page.inputValue("#task"), "k77x95");
    assert.deepEqual(errors, []);
    console.log(
      "VERIFIED",
      live ? "public" : "local",
      "Five views, four waveform experiments, navigation, exclusions and exports",
    );
  } catch (error) {
    const detail = [
      error.name,
      String(error.message).slice(0, 460),
      ...errors.slice(0, 2),
    ].join(" ");
    console.error(
      "::error title=Timing Lab check::" +
        detail
          .replaceAll("%", "%25")
          .replaceAll("\n", " ")
          .replaceAll("\r", " "),
    );
    if (surface && !live)
      await surface
        .screenshot({ path: resolve(shots, "lab-failure.png") })
        .catch(() => {});
    throw error;
  } finally {
    await browser.close();
  }
}
main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
