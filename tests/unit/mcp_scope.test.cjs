// Exercise the trusted page initializer with synthetic Playwright interfaces only.
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const initialize = require("../../src/ai_qa/mcp_integration/login_scope.cjs").default;

test("allow only scoped GETs and never follow a redirect", async t => {
  const home = "https://www.saucedemo.com/";
  const events = {};
  let handle;
  let closed = 0;
  const context = {
    pages: () => [page],
    close: async () => { closed++; },
    on: (name, fn) => { events[name] = fn; },
    route: async (_, fn) => { handle = fn; },
    routeWebSocket: async () => {},
  };
  const page = { context: () => context, on: context.on, mainFrame: () => frame };
  const frame = { url: () => home };
  t.mock.method(fs, "existsSync", () => false);
  t.mock.method(fs, "writeFileSync", () => {});
  await initialize({ page });

  async function check(url, method, status, navigation = true) {
    const calls = [];
    await handle({
      request: () => ({ url: () => url, method: () => method, isNavigationRequest: () => navigation }),
      abort: async () => calls.push("abort"),
      fetch: async options => {
        calls.push(options.maxRedirects);
        return { status: () => status };
      },
      fulfill: async () => calls.push("fulfill"),
    });
    return calls;
  }

  assert.deepEqual(await check(home, "GET", 200), [0, "fulfill"]);
  assert.deepEqual(await check(home, "GET", 302), [0, "abort"]);
  assert.deepEqual(await check(home, "POST", 200), ["abort"]);
  assert.deepEqual(await check(home + "cart.html", "GET", 200), [0, "fulfill"]);
  assert.deepEqual(await check(home + "main.js", "GET", 200, false), [0, "fulfill"]);
  assert.deepEqual(await check("https://example.invalid/", "GET", 200, false), ["abort"]);
  for (const path of ["inventory.html", "inventory-item.html?id=5", "checkout-step-one.html",
    "checkout-step-two.html", "checkout-complete.html"]) {
    assert.deepEqual(await check(home + path, "GET", 200), [0, "fulfill"]);
  }
  for (const path of ["inventory-item.html?id=6", "inventory-item.html?id=0&next=x",
    "cart.html?extra", "admin.html"]) {
    assert.deepEqual(await check(home + path, "GET", 200), ["abort"]);
  }
  events.framenavigated(frame);
  assert.equal(closed, 0);
  events.framenavigated({ url: () => home });
  events.page();
  events.download();
  assert.equal(closed, 3);
});
