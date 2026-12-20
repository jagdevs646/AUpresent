import { chromium } from "playwright-core";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  executablePath: process.env.CHROME || "/usr/bin/chromium",
  args: ["--no-sandbox"],
});
try {
  const context = async () => {
    const c = await browser.newContext({
      geolocation: { latitude: 45, longitude: 10, accuracy: 4 },
      permissions: ["geolocation"],
    });
    await c.route("**/api/**", (r) =>
      r.continue({
        url: r.request().url().replace("localhost:3000", "localhost:8101"),
      }),
    );
    const p = await c.newPage();
    p.on("pageerror", console.log);
    p.setDefaultTimeout(60000);
    await p.goto("http://localhost:3000");
    await p.locator(".hero button").waitFor();
    return p;
  };
  const faculty = await context(),
    student = await context();
  await student.locator(".profile").click();
  const ready = student.waitForResponse((r) => r.url().includes("/register"));
  await student.getByText("Demo · Student").click();
  await ready;
  await faculty.getByText("Start attendance").first().click();
  await faculty.getByLabel("Headcount (optional)").fill("1");
  await faculty.getByText("Start session",{exact:true}).click();
  await faculty.locator(".qr svg").waitFor();
  await faculty.evaluate(() => document.fonts.ready);
  // Sample every animation frame, including the gap between signed challenges.
  const drift = await faculty.evaluate(async () => {
    const frame = document.querySelector(".qr-frame");
    const timer = document.querySelector(".qr-timer");
    const summary = document.querySelector(".summary");
    const original = frame.innerHTML;
    const samples = [];
    let rotated = false;
    const start = performance.now();
    while (performance.now() - start < 6500) {
      await new Promise(requestAnimationFrame);
      if (frame.querySelector("svg") && frame.innerHTML !== original) rotated = true;
      samples.push([frame.getBoundingClientRect().height, timer.getBoundingClientRect().top,
        summary.getBoundingClientRect().top]);
    }
    return {rotated, stable:samples.every(row => row.every((v,i)=>Math.abs(v-samples[0][i])<1))};
  });
  assert.deepEqual(drift,{rotated:true,stable:true});
  const png = await faculty.locator(".qr svg").screenshot();
  await student.evaluate(async (data) => {
    const image = new Image();
    image.src = "data:image/png;base64," + data;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 640;
    const ctx = canvas.getContext("2d");
    navigator.mediaDevices.getUserMedia = async () => {
      setInterval(() => ctx.drawImage(image, 0, 0, 640, 640), 100);
      return canvas.captureStream(10);
    };
  }, png.toString("base64"));
  await student.context().setOffline(true);
  await student.locator(".hero button").click();
  await student.getByText("Pending synchronization").waitFor();
  // Force the first reconnect attempt to hit a full queue. The next attempt
  // must carry the identical signed evidence and wait for a final decision.
  let firstBody;
  const statuses = [];
  student.on("response", (response) => {
    if (/\/api\/(submit|receipt)$/.test(response.url()))
      statuses.push(response.status());
  });
  await student.route("**/api/submit", (route) => {
    const body = route.request().postDataJSON();
    if (!firstBody) {
      firstBody = body;
      return route.fulfill({
        status: 503,
        json: { detail: "Temporarily busy. Retry the same scan." },
        headers: { "Retry-After": "3" },
      });
    }
    assert.deepEqual(body, firstBody);
    return route.fallback();
  });
  await student.context().setOffline(false);
  await student
    .locator(".notice")
    .filter({ hasText: "Pending verification" })
    .waitFor();
  await faculty.getByText("View roster").click();
  await faculty.getByText("Pending verification").first().waitFor();
  assert.equal(await faculty.getByText("Review",{exact:true}).count(),0);
  const admin = await context();
  await admin.locator(".profile").click();
  await admin.getByText("Demo · University admin").click();
  await admin.getByText("University management").waitFor();
  await admin.locator("nav").getByText("Review queue").click();
  await admin.locator("tbody tr").first().click();
  await admin.locator("tbody tr").filter({hasText:"Pending verification"}).getByRole("button",{name:"Review",exact:true}).click();
  admin.once("dialog", dialog=>dialog.accept("Confirmed in class"));
  await admin.getByRole("button",{name:"Manually approved"}).click();
  await faculty.getByText("Manually approved").first().waitFor();
  await faculty.getByText(/Closed automatically/).waitFor();
  assert.equal(await faculty.locator(".qr svg").count(),0);
  await student.locator("nav").getByText("History").click();
  await student.locator(".history-view").getByText("Manually approved",{exact:true}).first().waitFor();
  assert.deepEqual(statuses, [503, 202, 200]);
  console.log(
    "Signed camera scan, offline queue, busy retry, receipt and roster passed",
  );
} finally {
  await browser.close();
}
