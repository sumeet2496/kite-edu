const $ = (s) => document.querySelector(s);
const out = (t) => ($("#out").textContent = t);
async function load() {
  const s = await chrome.storage.local.get(["server", "token"]);
  $("#server").value = s.server || "http://localhost:8000"; $("#token").value = s.token || "";
  if (!s.token) $("#setup").open = true;
  chrome.runtime.sendMessage({ type: "portals" }, (r) => {
    if (!r || !r.ok) return out(r ? r.error : "Could not reach Kite.");
    $("#portal").innerHTML = r.portals.map((p) => `<option value="${p.portal_id}">${p.name}</option>`).join("");
  });
}
$("#saveBtn").addEventListener("click", async () => { await chrome.storage.local.set({ server: $("#server").value.trim(), token: $("#token").value.trim() }); out("Saved."); load(); });
$("#fillBtn").addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  out("Filling…");
  chrome.runtime.sendMessage({ type: "fill", portal: $("#portal").value, tabId: tab.id }, (r) => {
    if (!r || !r.ok) return out(r ? r.error : "Something went wrong.");
    const { filled, skipped } = r.result || { filled: [], skipped: [] };
    out(`✅ Filled ${filled.length}: ${filled.join(", ") || "none"}\n${skipped.length ? "⚠️ Skipped: " + skipped.join(", ") + "\n" : ""}Check every highlighted field before you continue.`);
  });
});
load();
