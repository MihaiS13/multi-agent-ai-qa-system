// Trusted SauceDemo page initializer. Never accept scripts from tool callers.
const fs = require("node:fs");
const root = "https://www.saucedemo.com/";
const routes = new Set(["", "inventory.html", "cart.html", "checkout-step-one.html",
  "checkout-step-two.html", "checkout-complete.html",
  ...Array.from({ length: 6 }, (_, id) => "inventory-item.html?id=" + id)
].map(path => root + path));

exports.default = async ({ page }) => {
  const context = page.context();
  const stop = () => context.close().catch(() => {});
  if (context.pages().length !== 1 || fs.existsSync("scope-ready")) {
    await stop();
    throw new Error("unexpected_page");
  }
  context.on("page", stop);
  page.on("framenavigated", frame => {
    if (frame !== page.mainFrame() || !routes.has(frame.url())) void stop();
  });
  page.on("download", stop);
  await context.routeWebSocket("**/*", socket => socket.close());
  await context.route("**/*", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (request.method() !== "GET" || url.origin !== new URL(root).origin ||
        url.username || url.password ||
        (request.isNavigationRequest() && !routes.has(url.href))) {
      return route.abort("blockedbyclient");
    }
    try {
      const response = await route.fetch({ maxRedirects: 0, timeout: 10000 });
      if (response.status() >= 300 && response.status() < 400)
        return await route.abort("blockedbyclient");
      await route.fulfill({ response });
    } catch {
      await route.abort("failed").catch(() => {});
    }
  });
  fs.writeFileSync("scope-ready", "", { flag: "wx" });
};
