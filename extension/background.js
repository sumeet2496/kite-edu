// Talks to the Kite server (so the form page never sees your Kite token), then hands values and
// your own documents to the fill script in the tab you are looking at.
async function settings() {
  const s = await chrome.storage.local.get(["server", "token"]);
  return { server: (s.server || "http://localhost:8000").replace(/\/$/, ""), token: s.token || "" };
}
async function kite(path, opts = {}) {
  const { server, token } = await settings();
  const r = await fetch(server + path, { method: opts.method || "GET", headers: { "x-kite-token": token } });
  if (opts.raw) { if (!r.ok) return null; return r; }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || r.statusText);
  return body;
}
async function fileB64(docType, portal) {
  const r = await kite(`/api/autofill/file/${docType}${portal ? "?portal=" + encodeURIComponent(portal) : ""}`, { raw: true });
  if (!r) return null;
  const buf = new Uint8Array(await r.arrayBuffer());
  let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  const name = (r.headers.get("content-disposition") || "").match(/filename="([^"]+)"/)?.[1] || `${docType}.jpg`;
  return { b64: btoa(bin), type: r.headers.get("content-type") || "application/octet-stream", name };
}
const run = (tabId, func, args) => chrome.scripting.executeScript({ target: { tabId }, func, args }).then(([r]) => r.result);

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  (async () => {
    if (msg.type === "portals") return reply({ ok: true, portals: await kite("/api/portals"), me: await kite("/api/me") });
    if (msg.type === "fill") {
      const tab = await chrome.tabs.get(msg.tabId);
      const host = new URL(tab.url).hostname;
      const portals = await kite("/api/portals");
      const portal = msg.portal || (portals.find((p) => host.endsWith(p.url_pattern)) || {}).portal_id || null;
      const map = portal ? await kite(`/api/autofill/${encodeURIComponent(portal)}`).catch(() => null) : null;
      const uni = await kite("/api/autofill/universal");
      await chrome.scripting.executeScript({ target: { tabId: msg.tabId }, files: ["fill.js"] });
      const files = {};
      if (msg.attach) {
        const want = await run(msg.tabId, (specs) => window.__kiteScan(specs), [uni.files]);
        for (const t of want) { const f = await fileB64(t, portal); if (f) files[t] = f; }
      }
      const result = await run(msg.tabId, (m, f, s, fl) => window.__kiteFill(m, f, s, fl), [map ? map.fields : [], uni.fields, uni.files, files]);
      if (portal) await kite(`/api/autofill/${encodeURIComponent(portal)}/used`, { method: "POST" }).catch(() => {});
      return reply({ ok: true, result, portal });
    }
  })().catch((e) => reply({ ok: false, error: e.message }));
  return true;
});
