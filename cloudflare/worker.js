// Cloudflare Worker: gives PackCheck a short address (https://packcheck.<you>.workers.dev or your own domain)
// and passes every request through, unchanged, to the Azure app.
// Paste this into a Worker (Cloudflare dashboard > Workers & Pages > Create > Hello World > Edit code > Deploy).

const ORIGIN = "https://packcheck.ambitiousocean-6e83b5cb.centralindia.azurecontainerapps.io";  // your Azure address

export default {
  async fetch(request) {
    const url = new URL(request.url);
    const target = ORIGIN + url.pathname + url.search;
    // Same method, headers and body (photo uploads included); the Host header becomes Azure's automatically.
    const res = await fetch(new Request(target, request), { redirect: "manual" });
    // If the app ever redirects to its Azure address, point the redirect back at the short address.
    const loc = res.headers.get("Location");
    if (loc && loc.startsWith(ORIGIN)) {
      const r = new Response(res.body, res);
      r.headers.set("Location", url.origin + loc.slice(ORIGIN.length));
      return r;
    }
    return res;
  },
};
