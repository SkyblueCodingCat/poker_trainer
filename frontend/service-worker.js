const CACHE_PREFIX = "poker-trainer-shell-";
const CACHE_VERSION = "v5";
const CACHE = `${CACHE_PREFIX}${CACHE_VERSION}`;

const CORE_SHELL = [
  "/",
  "/index.html",
  "/style.css",
  "/i18n.js",
  "/ui-safety.js",
  "/app.js",
];
const OPTIONAL_SHELL = [
  "/manifest.webmanifest",
  "/icon.svg",
  "/icon-192.svg",
  "/icon-512.svg",
];

function isApiPath(pathname) {
  return pathname === "/api" || pathname.startsWith("/api/")
    || pathname === "/v1" || pathname.startsWith("/v1/");
}

async function cacheOne(cache, path) {
  const response = await fetch(new Request(path, { cache: "reload" }));
  if (!response.ok) throw new Error("shell asset unavailable");
  await cache.put(path, response);
}

async function warmShell() {
  const cache = await caches.open(CACHE);
  // Best effort per resource: one optional icon or transient response cannot
  // reject the complete install and strand an older worker forever.
  await Promise.allSettled(CORE_SHELL.map(path => cacheOne(cache, path)));
  await Promise.allSettled(OPTIONAL_SHELL.map(path => cacheOne(cache, path)));
}

self.addEventListener("install", event => {
  event.waitUntil(warmShell());
  self.skipWaiting();
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter(key => key.startsWith(CACHE_PREFIX) && key !== CACHE)
      .map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});

async function navigationResponse(request) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(CACHE);
      await cache.put("/index.html", response.clone());
    }
    return response;
  } catch (error) {
    return (await caches.match("/index.html"))
      || (await caches.match("/"))
      || Response.error();
  }
}

async function shellResponse(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  try {
    const response = await fetch(request);
    if (response.ok && new URL(request.url).origin === self.location.origin) {
      const cache = await caches.open(CACHE);
      await cache.put(request, response.clone());
    }
    return response;
  } catch (error) {
    return Response.error();
  }
}

self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || isApiPath(url.pathname)) return;
  if (event.request.mode === "navigate") {
    event.respondWith(navigationResponse(event.request));
    return;
  }
  if (url.origin === self.location.origin) event.respondWith(shellResponse(event.request));
});
