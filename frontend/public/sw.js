self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
// Only handle page navigations. Never cache private reviews, OAuth or API data.
self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.mode !== "navigate" || request.method !== "GET" ||
      url.origin !== self.location.origin ||
      !/^\/(?:dashboard(?:\/.*)?|login)?$/.test(url.pathname)) return;

  event.respondWith(fetch(request).catch(() => new Response(`<!doctype html>
    <html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>PR Reviewer · Offline</title>
    <body style="background:#09090b;color:white;font:16px system-ui;text-align:center;padding:20vh 24px">
    <h1>You're offline</h1><p>Reconnect to load your pull requests.</p>
    <a style="color:#48edb1" href="/dashboard">Try again</a></body></html>`,
    { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } }
  )));
});
