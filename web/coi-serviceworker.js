// CardioSynth v7.1 — Cross-Origin Isolation Service Worker for Static Hosting (GitHub Pages)
// Enables SharedArrayBuffer in browsers when static hosts do not emit COOP/COEP HTTP headers.
if (typeof window === "undefined") {
  self.addEventListener("install", () => self.skipWaiting());
  self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
  self.addEventListener("fetch", (event) => {
    const req = event.request;
    if (req.cache === "only-if-cached" && req.mode !== "same-origin") return;
    event.respondWith(
      fetch(req).then((resp) => {
        if (!resp || resp.status === 0 || resp.type === "opaque") return resp;
        const headers = new Headers(resp.headers);
        headers.set("Cross-Origin-Opener-Policy", "same-origin");
        headers.set("Cross-Origin-Embedder-Policy", "require-corp");
        headers.set("Cross-Origin-Resource-Policy", "same-origin");
        return new Response(resp.body, {
          status: resp.status,
          statusText: resp.statusText,
          headers,
        });
      })
    );
  });
} else if (!window.crossOriginIsolated && "serviceWorker" in navigator) {
  navigator.serviceWorker
    .register("coi-serviceworker.js")
    .then((reg) => {
      if (!sessionStorage.getItem("coiReloaded") && (reg.active || reg.installing || reg.waiting)) {
        sessionStorage.setItem("coiReloaded", "1");
        window.location.reload();
      }
    })
    .catch(() => {});
}
