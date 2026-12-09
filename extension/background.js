// Talks to the Kite server (so the page never sees your Kite token) and hands the
// values to the fill script in the active tab.
async function settings() {
  const s = await chrome.storage.local.get(["server", "token"]);
  return { server: (s.server || "http://localhost:8000").replace(/\/$/, ""), token: s.token || "" };
}
async function kite(path, opts = {}) {
  const { server, token } = await settings();
  const r = await fetch(server + path, { method: opts.method || "GET", headers: { "x-kite-token": token } });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || r.statusText);
  return body;
}
chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  (async () => {
    if (msg.type === "portals") return reply({ ok: true, portals: await kite("/api/portals") });
    if (msg.type === "fill") {
      const data = await kite(`/api/autofill/${encodeURIComponent(msg.portal)}`);
      const [res] = await chrome.scripting.executeScript({ target: { tabId: msg.tabId }, files: ["fill.js"] })
        .then(() => chrome.scripting.executeScript({ target: { tabId: msg.tabId }, func: (fields) => window.__kiteFill(fields), args: [data.fields] }));
      await kite(`/api/autofill/${encodeURIComponent(msg.portal)}/used`, { method: "POST" }).catch(() => {});
      return reply({ ok: true, result: res.result, missing: data.missing_in_profile, rules: data.rules });
    }
  })().catch((e) => reply({ ok: false, error: e.message }));
  return true;
});
