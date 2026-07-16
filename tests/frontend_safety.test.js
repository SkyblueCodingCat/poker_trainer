"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.resolve(__dirname, "..");
const safety = require(path.join(ROOT, "frontend", "ui-safety.js"));
const i18n = require(path.join(ROOT, "frontend", "i18n.js"));

function startTagById(html, id) {
  const match = html.match(new RegExp(`<[^>]+\\bid="${id}"[^>]*>`));
  assert.ok(match, `missing start tag for #${id}`);
  return match[0];
}

function assertAttribute(tag, name, value) {
  assert.match(tag, new RegExp(`\\b${name}="${value}"(?:\\s|>)`));
}

function testI18nPolicy() {
  const enKeys = Object.keys(i18n.dictionaries.en).sort();
  const zhKeys = Object.keys(i18n.dictionaries["zh-CN"]).sort();
  assert.deepEqual(zhKeys, enKeys);
  for (const key of enKeys) {
    assert.ok(i18n.t(key, {}, "en"), `empty English translation: ${key}`);
    assert.ok(i18n.t(key, {}, "zh-CN"), `empty Chinese translation: ${key}`);
    assert.notEqual(i18n.t(key, {}, "zh-CN"), key);
  }
  assert.equal(i18n.detectLocale({ stored: "zh-CN", languages: ["en-US"] }), "zh-CN");
  assert.equal(i18n.detectLocale({ languages: ["zh-Hans-CN", "en-US"] }), "zh-CN");
  assert.equal(i18n.detectLocale({ languages: ["en-US"] }), "en");
  assert.equal(i18n.normalizeLocale("zh-TW"), "zh-CN");
  assert.match(fs.readFileSync(path.join(ROOT, "frontend", "i18n.js"), "utf8"), /button\[data-locale\]/);
  for (const key of [
    "nav.dashboard", "dashboard.startBaseline", "table.fold", "table.actionLogAria",
    "errors.capacity", "abandon.description", "paywall.join", "leaks.excessive_limp.name",
  ]) {
    assert.notEqual(i18n.t(key, {}, "zh-CN"), i18n.t(key, {}, "en"), `missing Chinese override: ${key}`);
  }

  const html = fs.readFileSync(path.join(ROOT, "frontend", "index.html"), "utf8");
  const declared = [...html.matchAll(/data-i18n(?:-html|-aria|-title)?="([^"]+)"/g)].map(match => match[1]);
  assert.ok(declared.length > 50);
  for (const key of declared) assert.ok(enKeys.includes(key), `unknown data-i18n key: ${key}`);

  const actionLog = startTagById(html, "action-log");
  assertAttribute(actionLog, "id", "action-log");
  assertAttribute(actionLog, "role", "log");
  assertAttribute(actionLog, "aria-label", "Hand action log");
  assertAttribute(actionLog, "data-i18n-aria", "table.actionLogAria");
  assertAttribute(actionLog, "tabindex", "0");

  const reasoning = startTagById(html, "ai-reasoning");
  assertAttribute(reasoning, "id", "ai-reasoning");
  assertAttribute(reasoning, "role", "region");
  assertAttribute(reasoning, "aria-label", "Opponent notes");
  assertAttribute(reasoning, "data-i18n-aria", "table.opponentNotesAria");
  assertAttribute(reasoning, "tabindex", "0");

  const app = fs.readFileSync(path.join(ROOT, "frontend", "app.js"), "utf8");
  const dynamicKeys = [...app.matchAll(/\bt\("([^"]+)"/g)].map(match => match[1]);
  for (const key of dynamicKeys) assert.ok(enKeys.includes(key), `unknown app i18n key: ${key}`);
  const localeHandler = app.slice(
    app.indexOf('document.addEventListener("poker:localechange"'),
    app.indexOf("// keyboard shortcuts"),
  );
  assert.equal(localeHandler.includes("loadTable("), false);
  assert.equal(localeHandler.includes("newGame("), false);
  assert.equal(localeHandler.includes("api("), false);
  assert.match(app, /raiseBtn\.dataset\.actionType = "bet"/);
  assert.match(app, /raiseBtn\.dataset\.actionType = "raise"/);
  assert.match(app, /const action = raiseBtn\.dataset\.actionType \|\| "raise"/);
  assert.match(app, /const reasonKeys = state\.ai_reasoning_keys \|\| \{\}/);
  for (const key of ["reason.open", "reason.fold", "reason.call", "reason.threeBet", "reason.cbet", "reason.value"]) {
    assert.notEqual(i18n.t(key, {}, "zh-CN"), i18n.t(key, {}, "en"), `missing localized bot reason: ${key}`);
  }
}

function testUiSafetyPolicy() {
  assert.equal(safety.shouldConfirmAbandon(null), false);
  assert.equal(safety.shouldConfirmAbandon({ street: "hand_over" }), false);
  assert.equal(safety.shouldConfirmAbandon({ street: "preflop" }), true);

  const body = safety.buildNewGameBody({
    opponents: ["nit"], playerCount: 8, abandonCurrentHand: true,
  });
  assert.equal(body.abandon_current_hand, true);
  assert.equal(body.player_count, 8);

  const sentinel = "synthetic-secret-owner-path";
  const incomplete = safety.classifyApiFailure({
    status: 409,
    path: "/api/new-game",
    code: safety.ERROR_CODES.incompleteHandConflict,
    detail: sentinel,
  });
  assert.equal(incomplete.message, safety.MESSAGES.unfinished);
  assert.equal(incomplete.publicCode, safety.ERROR_CODES.incompleteHandConflict);

  for (const code of [null, "UNKNOWN_OWNER_SENTINEL", " incomplete_hand_conflict "]) {
    const unrelated = safety.classifyApiFailure({
      status: 409, path: "/api/new-game", code, detail: sentinel,
    });
    assert.equal(unrelated.message, safety.MESSAGES.conflict);
    assert.equal(unrelated.publicCode, null);
    assert.equal(unrelated.message.includes(sentinel), false);
  }
  assert.equal(safety.allowPublicErrorCode("UNKNOWN_OWNER_SENTINEL"), null);
  assert.equal(safety.shouldRecoverIncompleteHand({
    status: 409,
    publicCode: safety.ERROR_CODES.incompleteHandConflict,
    hasState: false,
  }), true);
  assert.equal(safety.shouldRecoverIncompleteHand({
    status: 409, publicCode: "UNKNOWN_OWNER_SENTINEL", hasState: false,
  }), false);
  assert.equal(safety.shouldRecoverIncompleteHand({
    status: 409,
    publicCode: safety.ERROR_CODES.incompleteHandConflict,
    hasState: true,
  }), false);

  const expected = [
    [409, "/api/action", safety.MESSAGES.conflict],
    [503, "/api/state", safety.MESSAGES.capacity],
    [500, "/api/ai-act", safety.MESSAGES.ai],
    [500, "/api/coach", safety.MESSAGES.review],
  ];
  for (const [status, apiPath, message] of expected) {
    const failure = safety.classifyApiFailure({ status, path: apiPath, detail: sentinel });
    assert.equal(failure.message, message);
    assert.equal(failure.message.includes(sentinel), false);
  }
  assert.equal(safety.classifyApiFailure({
    path: "/v1/dashboard", network: true, offline: true,
  }).message, safety.MESSAGES.offlineCloud);

  const trigger = { id: "trigger" };
  const dialog = { id: "dialog" };
  const game = { id: "game" };
  const fallback = { id: "fallback" };
  const usable = new Set([trigger, dialog, game, fallback]);
  const select = values => safety.selectToastReturnTarget(values, element => usable.has(element));
  assert.equal(select({ returnFocus: trigger, gameTarget: game, fallbackTarget: fallback }), trigger);
  usable.delete(trigger);
  assert.equal(select({ returnFocus: trigger, gameTarget: game, fallbackTarget: fallback }), game);
  usable.delete(game);
  assert.equal(select({ returnFocus: trigger, gameTarget: game, fallbackTarget: fallback }), fallback);
  assert.equal(select({ dialogTarget: dialog, returnFocus: trigger, gameTarget: game, fallbackTarget: fallback }), dialog);

  assert.equal(safety.shouldFollowLog({ scrollTop: 0, scrollHeight: 200, clientHeight: 200 }), true);
  assert.equal(safety.shouldFollowLog({ scrollTop: 568, scrollHeight: 1000, clientHeight: 400 }), true);
  assert.equal(safety.shouldFollowLog({ scrollTop: 300, scrollHeight: 1000, clientHeight: 400 }), false);
  assert.equal(safety.shouldFollowLog({ scrollTop: 560, scrollHeight: 1000, clientHeight: 400, threshold: 8 }), false);
}

function testFrontendFocusContracts() {
  const html = fs.readFileSync(path.join(ROOT, "frontend", "index.html"), "utf8");
  const app = fs.readFileSync(path.join(ROOT, "frontend", "app.js"), "utf8");
  const css = fs.readFileSync(path.join(ROOT, "frontend", "style.css"), "utf8");

  assert.match(html, /class="modal-content paywall-modal" role="dialog" aria-modal="true"/);
  assert.match(html, /id="abandon-error"[^>]*role="alert"[^>]*aria-live="assertive"/);
  assert.match(html, /id="btn-dismiss-abandon-error"/);
  assert.match(app, /paywallDialog\.open\(button\)/);
  assert.match(app, /paywallDialog\.open\(\$\("#btn-upgrade"\)\)/);
  assert.match(app, /if \(event\.target === modal\(\)\) close\(\)/);
  assert.match(app, /event\.key === "Escape"/);
  assert.match(app, /canReceiveFocus\(returnFocus\) \? returnFocus : \$\("#nav-home"\)/);

  assert.match(app, /humanAction\("fold", 0, btn\)/);
  assert.match(app, /humanAction\("call", callAct\.amount, btn\)/);
  assert.match(app, /humanAction\(action, amt, raiseBtn\)/);
  assert.match(app, /showApiError\(error, \{ returnFocus \}\)/);
  assert.match(app, /const followNewestAction = shouldFollowLog\(log\)/);
  assert.match(app, /followNewestAction \? log\.scrollHeight : previousActionScrollTop/);
  assert.match(css, /grid-template-rows: repeat\(2, minmax\(0, 1fr\)\)/);
  assert.match(css, /\.panel-scroll \{[^}]*overflow-y: auto/s);
  assert.match(css, /#game-view \{[^}]*max-height: calc\(100vh - 72px\)[^}]*overflow: hidden/s);
  assert.match(css, /grid-auto-rows: clamp\(220px, 32vh, 300px\)/);
  assert.match(css, /@media \(max-width: 900px\)[\s\S]*?\.top-bar \{[^}]*backdrop-filter: none/s);

  const confirmFailure = app.slice(app.indexOf("async function confirm()"), app.indexOf("function cancel()"));
  assert.match(confirmFailure, /showError\(error\)/);
  assert.equal(confirmFailure.includes("showApiError(error)"), false);
  assert.match(app, /dismissErrorButton\(\)\.addEventListener\("click"/);
}

async function testServiceWorkerPolicy() {
  const source = fs.readFileSync(path.join(ROOT, "frontend", "service-worker.js"), "utf8");
  assert.match(source, /CACHE_VERSION = "v5"/);
  assert.match(source, /"\/i18n\.js"/);
  assert.equal(source.includes("cache.addAll"), false);

  const handlers = {};
  const deleted = [];
  const stored = new Map();
  const cache = { put: async (key, value) => stored.set(String(key.url || key), value) };
  const context = {
    URL,
    Request,
    Response,
    Promise,
    fetch: async request => new Response(`asset:${request.url}`, { status: 200 }),
    caches: {
      open: async () => cache,
      keys: async () => ["poker-trainer-shell-v2", "poker-trainer-shell-v3", "poker-trainer-shell-v4", "unrelated-cache"],
      delete: async key => { deleted.push(key); return true; },
      match: async key => stored.get(String(key.url || key)),
    },
    self: {
      location: { origin: "https://trainer.test" },
      clients: { claim: async () => {} },
      skipWaiting: () => {},
      addEventListener: (name, handler) => { handlers[name] = handler; },
    },
  };
  vm.runInNewContext(source, context, { filename: "service-worker.js" });

  let activation;
  handlers.activate({ waitUntil: promise => { activation = promise; } });
  await activation;
  assert.deepEqual(deleted.sort(), ["poker-trainer-shell-v2", "poker-trainer-shell-v3", "poker-trainer-shell-v4"]);

  let apiWasIntercepted = false;
  handlers.fetch({
    request: new Request("https://trainer.test/api/state"),
    respondWith: () => { apiWasIntercepted = true; },
  });
  assert.equal(apiWasIntercepted, false);

  stored.set("/index.html", new Response("offline shell", { status: 200 }));
  context.fetch = async () => { throw new TypeError("offline"); };
  let navigation;
  handlers.fetch({
    request: { method: "GET", mode: "navigate", url: "https://trainer.test/train" },
    respondWith: promise => { navigation = promise; },
  });
  const offline = await navigation;
  assert.equal(await offline.text(), "offline shell");
}

(async () => {
  testI18nPolicy();
  testUiSafetyPolicy();
  testFrontendFocusContracts();
  await testServiceWorkerPolicy();
  process.stdout.write("frontend safety tests passed\n");
})().catch(error => {
  process.stderr.write(`${error.stack}\n`);
  process.exitCode = 1;
});
