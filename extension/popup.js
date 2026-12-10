const $ = (s) => document.querySelector(s);
const out = (t) => ($("#out").textContent = t);
async function load() {
  const s = await chrome.storage.local.get(["server", "token"]);
  $("#server").value = s.server || ""; $("#token").value = s.token || "";
  if (!s.token || !s.server) { $("#setup").open = true; return; }
  chrome.runtime.sendMessage({ type: "portals" }, (r) => {
    if (!r || !r.ok) { $("#setup").open = true; return out(r ? r.error : "Could not reach Kite. Check the address and code."); }
    $("#who").textContent = `✓ Connected as ${r.me.name || "you"}`;
    $("#portal").innerHTML = `<option value="">Detect from this page (works on any form)</option>` + r.portals.map((p) => `<option value="${p.portal_id}">${p.name}</option>`).join("");
  });
}
$("#saveBtn").addEventListener("click", async () => {
  let server = $("#server").value.trim().replace(/\/$/, "");
  if (!/^https?:\/\//.test(server)) server = "https://" + server;
  const origin = new URL(server).origin + "/*";
  const ok = origin.startsWith("http://localhost") || origin.startsWith("http://127.0.0.1") || await chrome.permissions.request({ origins: [origin] });
  if (!ok) return out("Kite needs permission to talk to your Kite address.");
  await chrome.storage.local.set({ server, token: $("#token").value.trim() });
  out("Connected."); load();
});
$("#fillBtn").addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  out("Filling…");
  chrome.runtime.sendMessage({ type: "fill", portal: $("#portal").value, tabId: tab.id, attach: $("#attach").checked }, (r) => {
    if (!r || !r.ok) return out(r ? r.error : "Something went wrong.");
    const { filled, skipped } = r.result || { filled: [], skipped: [] };
    out(`✅ Filled ${filled.length}: ${filled.join(", ") || "nothing recognised on this page"}\n${skipped.length ? "⚠️ " + skipped.join(", ") + "\n" : ""}Every filled field is outlined in orange. Check each one against your documents before you continue. Kite never submits.`);
  });
});
load();
