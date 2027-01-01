// Réseau d'abord ; sans réseau, dernière copie enregistrée.
const CACHE = "matchs-tele-1";
const FICHIERS = ["./", "index.html", "style.css", "app.js", "logique.js", "manifest.webmanifest", "icones/icone-180.png", "matches.json"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FICHIERS)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((n) => Promise.all(n.filter((x) => x.startsWith("matchs-tele-") && x !== CACHE).map((x) => caches.delete(x)))).then(() => self.clients.claim())));

async function repondre(req) {
  const cache = await caches.open(CACHE);
  const stop = new AbortController(), minuteur = setTimeout(() => stop.abort(), 6000);
  try {
    const rep = await fetch(req.url, { cache: "no-cache", signal: stop.signal });
    if (!rep.ok) throw new Error(rep.status);
    await cache.put(req.url, rep.clone());
    return rep;
  } catch {
    const copie = await cache.match(req.url, { ignoreSearch: true });
    if (!copie) return Response.error();
    const h = new Headers(copie.headers);
    h.set("X-Hors-Ligne", "1");
    return new Response(copie.body, { status: 200, headers: h });
  } finally { clearTimeout(minuteur); }
}
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method === "GET" && u.origin === location.origin && !u.pathname.endsWith(".ics")) e.respondWith(repondre(e.request));
});
