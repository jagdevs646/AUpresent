// Drive the real faculty UI and decode its rendered QR pixels, locally only.
const { createRequire } = require("node:module");
const web = createRequire(process.cwd() + "/web/package.json");
const { chromium } = web("playwright-core");
const fs = require("node:fs");
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME || "/usr/bin/chromium",
    args: ["--no-sandbox"],
  });
  try {
    const p = await browser.newPage({
      geolocation: { latitude: 45, longitude: 10, accuracy: 4 },
      permissions: ["geolocation"],
    });
    const start = Date.now();
    let polling = false;
    p.on("response", (r) => {
      if (r.url().includes("/api/session/") && polling)
        console.error("Roster response", Date.now(), r.status());
    });
    await p.goto("http://127.0.0.1:3115");
    await p.getByText("Start attendance").first().click();
    const opened = Date.now();
    await p.getByText("Start session",{exact:true}).click();
    await p.getByText("Project QR").click({ timeout: 60000 });
    await p.addScriptTag({
      content: fs.readFileSync(web.resolve("jsqr"), "utf8"),
    });
    const qr = await p.evaluate(async () => {
      for (let n = 0; n < 200; n++) {
        const svg = document.querySelector(".qr svg");
        if (svg) {
          const image = new Image();
          image.src =
            "data:image/svg+xml;base64," +
            btoa(new XMLSerializer().serializeToString(svg));
          await image.decode();
          const canvas = document.createElement("canvas");
          canvas.width = canvas.height = 640;
          const c = canvas.getContext("2d");
          c.drawImage(image, 0, 0, 640, 640);
          const result = window.jsQR(
            c.getImageData(0, 0, 640, 640).data,
            640,
            640,
          );
          if (result && +result.data.split(".")[4] * 1000 - Date.now() > 3500)
            return result.data;
        }
        await new Promise((r) => setTimeout(r, 150));
      }
      throw Error("No fresh projected QR");
    });
    polling = true;
    console.log(
      JSON.stringify({
        qr,
        openToDecodeMs: Date.now() - opened,
        setupMs: Date.now() - start,
      }),
    );
    // Keep the faculty dashboard polling throughout the burst.
    process.stdin.resume();
    await new Promise((resolve) => {
      process.stdin.once("end", resolve);
      setTimeout(resolve, 150000).unref();
    });
    console.error(
      "Final faculty screen:",
      (await p.locator("body").innerText({ timeout: 5000 })).slice(-350),
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
