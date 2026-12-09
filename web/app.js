// Kite web app (PWA). Plain JS, no build step.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const linkify = (s) => esc(s).replace(/https?:\/\/[^\s<)]+/g, (u) => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`).replace(/\*([^*\n]+)\*/g, "<b>$1</b>");
const GOALS = ["engineering", "medicine", "law", "design", "management", "liberal-arts", "science", "commerce"];
const fmtDate = (d) => d ? new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "";

let TOKEN = localStorage.getItem("kiteToken");
const hashTok = location.hash.match(/t=([\w-]+)/);
if (hashTok) { TOKEN = hashTok[1]; localStorage.setItem("kiteToken", TOKEN); history.replaceState(null, "", "/"); }
let ME = null, EXAMS = [];

function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.add("hidden"), 3500); }

async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (TOKEN) headers["X-Kite-Token"] = TOKEN;
  if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(opts.json); }
  const r = await fetch(path, { ...opts, headers });
  if (!r.ok) {
    let msg = r.statusText; try { msg = (await r.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r;
}

// ---------- onboarding ----------
const STREAM_INFO = { PCM: ["📐", "Physics, Chemistry, Maths"], PCB: ["🧬", "Physics, Chemistry, Biology"], PCMB: ["🔬", "Maths and Biology"],
  Commerce: ["📊", "Accounts, Business, Economics"], Humanities: ["📚", "Arts / Humanities"] };
let wPage = 0;
function showLanding() { $("#landing").classList.remove("hidden"); }
function showOnboarding(stream) {
  $("#landing").classList.add("hidden");
  $("#onboard").classList.remove("hidden");
  $("#streamChoices").innerHTML = Object.entries(STREAM_INFO).map(([k, [i, d]]) => `<button type="button" class="choice" data-stream="${k}">${i} <b>${k}</b><div class="muted">${d}</div></button>`).join("");
  $("#goalChecks").innerHTML = GOALS.map((g) => `<label><input type="checkbox" name="goals" value="${g}"> ${g}</label>`).join("");
  if (stream) pickStream(stream);
  setPage(0);
}
function pickStream(k) { $("#wStream").value = k; $$("#streamChoices .choice").forEach((c) => c.classList.toggle("sel", c.dataset.stream === k)); }
function setPage(n) {
  wPage = n;
  $$(".wpage").forEach((p) => p.classList.toggle("on", +p.dataset.p === n));
  $$(".wsteps span").forEach((sp, i) => sp.classList.toggle("on", i <= n));
  $("#wBack").style.visibility = n ? "visible" : "hidden";
  $("#wNext").classList.toggle("hidden", n === 3); $("#wDone").classList.toggle("hidden", n !== 3);
  window.scrollTo(0, 0);
}
document.addEventListener("click", (e) => {
  const st = e.target.closest("[data-start]"); if (st) { showOnboarding(st.dataset.stream); return; }
  const ch = e.target.closest("#streamChoices .choice"); if (ch) pickStream(ch.dataset.stream);
});
$("#wNext").addEventListener("click", () => {
  if (wPage === 0 && !$("#wStream").value) return toast("Pick your stream");
  if (wPage === 2) { for (const n of ["name", "dob"]) if (!$(`[name=${n}]`).value) return toast("Please fill your name and date of birth"); }
  setPage(wPage + 1);
});
$("#wBack").addEventListener("click", () => setPage(Math.max(0, wPage - 1)));
$("#onboardForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target), body = {};
  for (const [k, v] of f.entries()) if (k !== "goals" && v !== "") body[k] = v;
  body.goals = f.getAll("goals");
  body.pwd = f.get("pwd") ? 1 : 0; body.whatsapp_opt_in = !!f.get("whatsapp_opt_in");
  ["class_level"].forEach((k) => body[k] && (body[k] = +body[k]));
  ["marks_10", "marks_12", "budget_lakh"].forEach((k) => body[k] && (body[k] = +body[k]));
  try {
    const r = await api("/api/signup", { method: "POST", json: body });
    TOKEN = r.token; localStorage.setItem("kiteToken", TOKEN);
    $("#onboard").classList.add("hidden");
    localStorage.setItem("kiteTab", "home");
    toast(r.consent.status === "granted" ? "Welcome to Kite!" : "We've asked your parent for consent on WhatsApp.");
    await boot();
  } catch (err) { toast(err.message); }
});

// ---------- tabs ----------
const loaders = {};
function openTab(name) {
  $$(".tab").forEach((t) => t.classList.add("hidden"));
  $(`#tab-${name}`).classList.remove("hidden");
  $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  localStorage.setItem("kiteTab", name);
  const run = { explore: ["explore", "plan"], apply: ["forms", "docs", "apps"], counsel: ["counsel", "tickets"], me: ["profile"] }[name] || [name];
  run.forEach((l) => loaders[l] && loaders[l]().catch((e) => toast(e.message)));
}
$$("#tabs button").forEach((b) => b.addEventListener("click", () => openTab(b.dataset.tab)));
document.addEventListener("click", (e) => { const a = e.target.closest("[data-ask]"); if (a) { openTab("chat"); send(a.dataset.ask); } });

function consentGate(el) {
  if (ME.consent_status === "granted") return false;
  el.innerHTML = `<div class="banner">Waiting for your parent's consent. We sent them a WhatsApp link.
    Parent not on WhatsApp? Share this link with them: <a href="${ME.consent_link}" target="_blank">${location.origin}${ME.consent_link}</a></div>`;
  return true;
}

// ---------- chat ----------
function addMsg(role, text, meta) {
  const d = document.createElement("div");
  d.className = `msg ${role}`;
  d.innerHTML = linkify(text) + (meta ? `<div class="meta">${esc(meta)}</div>` : "");
  $("#msgs").appendChild(d); $("#msgs").scrollTop = 1e9;
  return d;
}
function setQuick(list) { $("#quick").innerHTML = (list || []).map((q) => `<button data-q="${esc(q)}">${esc(q)}</button>`).join(""); }
$("#quick").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) send(b.dataset.q); });
async function send(text) {
  text = (text || "").trim(); if (!text) return;
  addMsg("user", text); $("#chatInput").value = ""; setQuick([]);
  const wait = addMsg("assistant", "…");
  $("#sendBtn").disabled = true;
  try {
    const r = await api("/api/chat", { method: "POST", json: { message: text } });
    wait.remove();
    addMsg("assistant", r.reply, `${r.agent} agent${r.llm ? " · natural-language layer" : ""}`);
    setQuick(r.quick_replies);
    if (r.saved && r.saved.length) refreshMe();
    speakIfVoice(r.reply);
  } catch (e) { wait.remove(); addMsg("assistant", "Sorry — " + e.message); }
  $("#sendBtn").disabled = false;
}
$("#chatForm").addEventListener("submit", (e) => { e.preventDefault(); send($("#chatInput").value); });
$("#chatInput").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send($("#chatInput").value); } });
loaders.chat = async () => {
  if ($("#msgs").childElementCount) return;
  const h = await api("/api/chat/history");
  if (!h.length) {
    addMsg("assistant", `Hi${ME.name ? " " + ME.name.split(" ")[0] : ""}! 🪁 I'm Kite, your companion from Class 11 to your college seat. Ask me anything — options after 12th, study plans, dates, forms, colleges or counselling.`);
    setQuick(["What are my options after 12th?", "Make my study plan", "Which exams am I eligible for?", "How do I fill the JEE Main form?"]);
  }
  h.forEach((m) => addMsg(m.role, m.content, m.meta && m.meta.agent ? `${m.meta.agent} agent` : ""));
};

// ---------- plan ----------
const STATUS = { eligible: ["ok", "Eligible"], eligible_with_conditions: ["warn", "Eligible with conditions"], likely: ["ok", "Likely eligible"], unknown: ["", "Need more info"], not_eligible: ["bad", "Not eligible"] };
loaders.plan = async () => {
  if (consentGate($("#planBody"))) return;
  const p = await api("/api/plan");
  const elig = p.eligibility.filter((e) => e.matches_goals);
  $("#planBody").innerHTML = `
    <p>Joining college in <b>${p.admission_year}</b>. ${elig.some((e) => e.data_is_sample) ? '<span class="pill warn">Some data awaiting official 2027 verification</span>' : ""}</p>
    <h3>Exams for your goals</h3>
    <table><tbody>${elig.map((e) => `<tr><td><b>${esc(e.name)}</b><div class="muted">${esc(e.reasons.join("; "))}</div></td>
      <td><span class="pill ${STATUS[e.status][0]}">${STATUS[e.status][1]}</span></td>
      <td>${ME.my_exams.includes(e.exam_id) ? '<span class="pill ok">Tracking</span>' : e.status !== "not_eligible" ? `<button class="btn secondary" data-add="${e.exam_id}">Track</button>` : ""}</td></tr>`).join("")}</tbody></table>
    <h3>Milestones</h3><ul class="list">${p.milestones.map((m) => `<li><span class="date">${esc(m.when)}</span> — ${esc(m.title)} <div class="muted">${esc(m.why)}</div></li>`).join("")}</ul>`;
  $("#goalFilter").innerHTML = `<option value="">All my goals</option>` + GOALS.map((g) => `<option>${g}</option>`).join("");
  loadColleges(); loadSchol();
};
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-add]"); if (!b) return;
  try { const r = await api(`/api/my-exams/${b.dataset.add}`, { method: "POST" }); toast(`Tracking — ${r.reminders_scheduled} reminders scheduled`); await refreshMe(); b.outerHTML = '<span class="pill ok">Tracking</span>'; } catch (err) { toast(err.message); }
});
async function loadColleges() {
  const g = $("#goalFilter").value;
  const rows = await api("/api/colleges" + (g ? `?goal=${g}` : ""));
  const n = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
  $("#collegeBody").innerHTML = rows.length ? `<table><thead><tr><th>College / course</th><th>Route</th><th>Chance</th><th>Closing rank (latest)</th><th>Fee/yr</th></tr></thead><tbody>
    ${rows.map((c) => `<tr><td><b>${esc(c.college)}</b><div class="muted">${esc(c.course)} · ${esc(c.city)}</div></td><td>${esc(c.route)}</td>
    <td class="band-${c.chance}">${c.chance !== "unknown" ? c.chance : c.closing_last_round != null && c.your_value == null ? '<a href="#" data-go="me">add your rank</a>' : "no data yet"}</td>
    <td class="muted">${c.metric === "holistic" ? "holistic" : c.closing_last_round == null ? "not published yet" :
      `${n(c.closing_last_round)} <span title="year">(${c.last_year})</span>${c.your_value != null ? `<br>you: ${n(c.your_value)}` : ""}<br><a href="${esc(c.cutoff_source)}" target="_blank">source</a>`}</td>
    <td>${c.fee_lakh_per_year != null ? `<span title="${esc(c.fee_note || "")}">₹${c.fee_lakh_per_year < 0.1 ? Math.round(c.fee_lakh_per_year * 100000).toLocaleString("en-IN") : c.fee_lakh_per_year + "L"}</span>${c.fee_source ? ` <a href="${esc(c.fee_source)}" target="_blank">ⓘ</a>` : ""}` : "–"}${c.over_budget ? ' <span class="pill warn">over budget</span>' : ""}</td></tr>`).join("")}</tbody></table>
    <p class="muted">Closing ranks are the latest final-round figures (JoSAA, MCC, CLAT) as republished by education portals — each links to its source; confirm on the official site. Hover a fee for what it includes. A chance band is an estimate, never a guarantee.</p>` : "No matches yet — add your marks and scores in Profile or tell Ask Kite.";
}
$("#loadColleges").addEventListener("click", () => loadColleges().catch((e) => toast(e.message)));
async function loadSchol() {
  const s = await api("/api/scholarships");
  $("#scholBody").innerHTML = s.length ? `<ul class="list">${s.map((x) => `<li><b>${esc(x.name)}</b> — ${esc(x.amount)}<div class="muted">${esc(x.eligibility_text)}</div>
    <div class="muted">Deadline ${fmtDate(x.deadline)}${x.confirmed ? "" : " (expected)"} · <a href="${x.official_url}" target="_blank">official site</a></div></li>`).join("")}</ul>` : "No matches yet.";
}

// ---------- calendar ----------
loaders.calendar = async () => {
  const ev = await api("/api/calendar");
  const today = new Date().toISOString().slice(0, 10);
  $("#icsLink").href = `/api/calendar.ics?token=${TOKEN}`;
  $("#calBody").innerHTML = ev.filter((e) => (e.end_date || e.date) >= today).map((e) => `<li><span class="date">${fmtDate(e.date)}${e.end_date ? " – " + fmtDate(e.end_date) : ""}</span>
    <span class="pill ${e.confirmed ? "ok" : "warn"}">${e.confirmed ? "confirmed" : "expected"}</span><br>${esc(e.title)}
    <div class="muted"><a href="${e.source_url}" target="_blank">official source</a></div></li>`).join("") || "<li class='muted'>No upcoming dates.</li>";
  EXAMS = EXAMS.length ? EXAMS : await api("/api/exams");
  $("#myExams").innerHTML = `<div class="row">${EXAMS.map((x) => ME.my_exams.includes(x.id)
    ? `<span class="pill ok">✓ ${esc(x.name)}</span>` : `<button class="btn ghost" data-add="${x.id}">+ ${esc(x.name)}</button>`).join("")}</div>`;
  const rem = await api("/api/reminders");
  $("#remBody").innerHTML = rem.slice(0, 40).map((r) => `<li><span class="date">${esc(r.send_at.replace("T", " ").slice(0, 16))}</span> <span class="pill ${r.status === "sent" ? "ok" : ""}">${r.status}</span>
    <div class="muted">${esc(r.message.split("\n")[0])}</div>${r.status === "sent" && !r.acted_on ? `<button class="btn ghost" data-done="${r.id}">Mark done</button>` : ""}</li>`).join("") || "<li class='muted'>No reminders yet — track an exam.</li>";
};
document.addEventListener("click", async (e) => { const b = e.target.closest("[data-done]"); if (b) { await api(`/api/reminders/${b.dataset.done}/done`, { method: "POST" }); b.remove(); } });

// ---------- forms ----------
loaders.forms = async () => {
  EXAMS = EXAMS.length ? EXAMS : await api("/api/exams");
  if (!$("#guideExam").options.length) $("#guideExam").innerHTML = EXAMS.map((x) => `<option value="${x.id}">${esc(x.name)}</option>`).join("");
  const portals = await api("/api/portals");
  $("#autofillBody").innerHTML = `<p>Autofill is ready for: ${portals.map((p) => `<b>${esc(p.name)}</b>`).join(", ")}.</p>
    <ol><li>Install the Kite extension (folder <code>extension/</code> → chrome://extensions → Developer mode → Load unpacked).</li>
    <li>Open the extension and paste your Kite code: <code style="user-select:all">${TOKEN}</code></li>
    <li>Open the official portal, click the Kite icon → <b>Fill this page</b>, and check every field. You submit, enter OTPs, solve captchas and pay yourself.</li></ol>`;
};
$("#loadGuide").addEventListener("click", async () => {
  try {
    const g = await api(`/api/form-guide/${$("#guideExam").value}`);
    $("#guideBody").innerHTML = `<p><b>${esc(g.exam)}</b> · <a href="${g.portal_url}" target="_blank">official portal</a> ${g.is_sample ? '<span class="pill warn">based on the 2026 form</span>' : ""}</p>
      <ol class="steps">${g.steps.map((s) => `<li><b>${esc(s.title)}</b>${s.student_must_do_themselves ? ' <span class="pill">you do this yourself</span>' : ""}
        <div class="muted">${esc(s.fields.join(" · "))}</div><ul>${(s.tips || []).map((t) => `<li>${esc(t)}</li>`).join("")}</ul></li>`).join("")}</ol>
      <h3>Common mistakes</h3><ul>${g.common_mistakes.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
      ${g.photo_spec ? `<p class="muted">Uploads: photo ${g.photo_spec.photo.min_kb}–${g.photo_spec.photo.max_kb} KB, signature ${g.photo_spec.signature.min_kb}–${g.photo_spec.signature.max_kb} KB (JPG). Use the Apply tab to resize.</p>` : ""}`;
  } catch (e) { $("#guideBody").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
});
$("#chatGuide").addEventListener("click", () => { openTab("chat"); send(`How do I fill the ${$("#guideExam").selectedOptions[0].text} form?`); });

// ---------- documents ----------
loaders.docs = async () => {
  if (consentGate($("#docChecklist"))) return;
  EXAMS = EXAMS.length ? EXAMS : await api("/api/exams");
  if (!$("#docPortal").options.length) $("#docPortal").innerHTML = EXAMS.map((x) => `<option value="${x.id}">${esc(x.name)}</option>`).join("");
  const d = await api("/api/documents");
  $("#docChecklist").innerHTML = d.checklist.map((c) => `<li>${c.uploaded ? (c.issues.length ? "⚠️" : "✅") : "⬜"} <b>${esc(c.label)}</b>
    ${c.issues.map((i) => `<div class="muted" style="color:var(--bad)">${esc(i)}</div>`).join("")}</li>`).join("");
};
$("#docForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/documents", { method: "POST", body: new FormData(e.target) });
    $("#docResult").innerHTML = `<div class="card" style="margin:0"><b>${r.issues.length ? "⚠️ Problems found" : "✅ Looks good"}</b> <span class="muted">(${r.size_kb} KB${r.image ? `, ${r.image.width}×${r.image.height}` : ""})</span>
      <ul>${r.issues.map((i) => `<li style="color:var(--bad)">${esc(i)}</li>`).join("")}${r.notes.map((i) => `<li class="muted">${esc(i)}</li>`).join("")}</ul></div>`;
    loaders.docs();
  } catch (err) { toast(err.message); }
});
$("#resizeBtn").addEventListener("click", async () => {
  const f = new FormData($("#docForm"));
  if (!["photo", "signature"].includes(f.get("doc_type"))) return toast("Choose Photo or Signature first");
  if (!f.get("file") || !f.get("file").size) return toast("Choose a file first");
  const fd = new FormData(); fd.append("doc_type", f.get("doc_type")); fd.append("portal", f.get("portal")); fd.append("file", f.get("file"));
  try {
    const r = await api("/api/documents/resize", { method: "POST", body: fd });
    const blob = await r.blob(); const url = URL.createObjectURL(blob);
    $("#docResult").innerHTML = `<div class="card" style="margin:0">✅ Resized to ${r.headers.get("X-Size-KB")} KB for ${esc($("#docPortal").selectedOptions[0].text)}.
      <div class="row" style="margin-top:8px"><img src="${url}" style="max-height:140px;border-radius:8px;border:1px solid var(--line)">
      <a class="btn" href="${url}" download="${f.get("doc_type")}_${f.get("portal")}.jpg" style="text-decoration:none">Download</a></div></div>`;
  } catch (err) { toast(err.message); }
});

// ---------- applications ----------
loaders.apps = async () => {
  if (consentGate($("#appBody"))) return;
  const a = await api("/api/applications");
  $("#appBody").innerHTML = a.map((x) => `<tr><td><b>${esc(x.target)}</b></td><td><span class="pill">${esc(x.status)}</span></td><td>${fmtDate(x.next_deadline)}</td><td>${esc(x.application_no || "")}</td></tr>`).join("")
    || `<tr><td colspan="4" class="muted">Nothing yet — track an exam in Plan or Calendar.</td></tr>`;
};
loaders.tickets = async () => {
  const t = await api("/api/expert");
  $("#ticketBody").innerHTML = t.length ? `<ul class="list">${t.map((x) => `<li>#${x.id} · ${esc(x.reason)} <span class="pill ${x.status === "answered" ? "ok" : ""}">${x.status}</span>
    ${x.expert_reply ? `<div>${esc(x.expert_reply)}</div>` : ""}</li>`).join("")}</ul>` : "No requests. Ask Kite to 'connect me to a counsellor' anytime.";
};
$("#appForm").addEventListener("submit", async (e) => {
  e.preventDefault(); const b = Object.fromEntries([...new FormData(e.target)].filter(([, v]) => v));
  try { await api("/api/applications", { method: "POST", json: b }); e.target.reset(); loaders.apps(); } catch (err) { toast(err.message); }
});

// ---------- counselling ----------
let lastList = null;
loaders.counsel = async () => { if (ME.consent_status !== "granted") consentGate($("#cBody")); };
$("#cBuild").addEventListener("click", async () => {
  const exam = $("#cExam").value, v = $("#cValue").value, route = $("#cRoute").value;
  try {
    if (v) {
      const metric = exam === "mht-cet" ? "percentile" : (exam === "cuet-ug" ? "score" : "rank");
      const sc = { [exam]: { [metric]: +v } }; if ($("#cCatRank").value) sc[exam].category_rank = +$("#cCatRank").value;
      await api("/api/me", { method: "PATCH", json: { scores: sc } });
    }
    const split = (s) => s.split(",").map((x) => x.trim()).filter(Boolean);
    const r = await api("/api/counselling", { method: "POST", json: { route, preferences: { cities: split($("#cCities").value), branches: split($("#cBranches").value) } } });
    lastList = r;
    $("#cExpert").classList.toggle("hidden", !r.items.length);
    $("#cBody").innerHTML = `${r.warnings.map((w) => `<div class="banner">${esc(w)}</div>`).join("")}
      <table><thead><tr><th>#</th><th>College / course</th><th>Chance</th><th>Why</th></tr></thead><tbody>
      ${r.items.map((i) => `<tr><td>${i.order}</td><td><b>${esc(i.college)}</b><div class="muted">${esc(i.course)}</div></td><td class="band-${i.chance}">${i.chance}</td><td class="muted">${esc(i.why)}</td></tr>`).join("")}</tbody></table>
      ${r.simulation ? `<h3>Round by round (replaying last year)</h3><ul class="list">${r.simulation.rounds.map((x) => `<li><b>Round ${x.round}:</b> ${esc(x.allotted || "No seat likely")}<div class="muted">${esc(x.advice)}</div></li>`).join("")}</ul>` : ""}
      <p class="muted">${esc(r.rules)} ${esc(r.disclaimer)}</p>`;
  } catch (e) { toast(e.message); }
});
$("#cExpert").addEventListener("click", async () => {
  try { const r = await api("/api/expert", { method: "POST", json: { reason: "choice_list_review", summary: `${lastList.route} choice list review`, choice_list_id: lastList.choice_list_id } }); toast(r.message); } catch (e) { toast(e.message); }
});

// ---------- profile & plans ----------
loaders.profile = async () => {
  const p = ME;
  const fields = [["name", "Name"], ["dob", "Date of birth", "date"], ["class_level", "Class", "number"], ["board", "Board"], ["stream", "Stream"],
    ["marks_10", "Class 10 %", "number"], ["marks_12", "Class 12 %", "number"], ["marks_pcm", "PCM %", "number"], ["marks_pcb", "PCB %", "number"],
    ["category", "Category"], ["domicile_state", "Domicile state"], ["budget_lakh", "Budget (₹ lakh/yr)", "number"], ["language", "Language (en/hi/mr)"],
    ["parent_name", "Parent's name"]];
  $("#profileBody").innerHTML = `<form id="profForm"><div class="grid">${fields.map(([k, l, t]) => `<div><label>${l}</label><input name="${k}" type="${t || "text"}" step="any" value="${esc(p[k] ?? "")}"></div>`).join("")}</div>
    <label>Goals</label><div class="checks">${GOALS.map((g) => `<label><input type="checkbox" name="goals" value="${g}" ${(p.goals || []).includes(g) ? "checked" : ""}> ${g}</label>`).join("")}</div>
    <p class="muted">Scores: ${esc(JSON.stringify(p.scores || {}))} · Aadhaar: ${esc(p.aadhaar || "not added")} · <a href="${p.parent_link}" target="_blank">Parent view link</a></p>
    <button class="btn">Save</button></form>`;
  $("#profForm").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = new FormData(e.target), b = {};
    for (const [k, v] of f.entries()) if (k !== "goals" && v !== "") b[k] = ["class_level", "marks_10", "marks_12", "marks_pcm", "marks_pcb", "budget_lakh"].includes(k) ? +v : v;
    b.goals = f.getAll("goals");
    try { ME = await api("/api/me", { method: "PATCH", json: b }); toast("Saved"); } catch (err) { toast(err.message); }
  });
  const pl = await api("/api/plans");
  $("#plansBody").innerHTML = Object.entries(pl.plans).map(([k, v]) => `<div class="card" style="margin:0"><h3>${esc(v.name)} ${ME.plan === k ? '<span class="pill ok">current</span>' : ""}</h3>
    <div style="font-size:22px;font-weight:800">${v.price_inr ? "₹" + v.price_inr.toLocaleString("en-IN") : "Free"}</div>
    <ul>${v.features.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>${v.price_inr && ME.plan !== k ? `<button class="btn" data-buy="${k}">Upgrade</button>` : ""}</div>`).join("")
    + (pl.test_mode ? `<p class="muted">Payments are in test mode until Razorpay keys are configured.</p>` : "");
};
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-buy]"); if (!b) return;
  try {
    const o = await api("/api/payments/order", { method: "POST", json: { plan: b.dataset.buy } });
    const finish = async (resp) => { await api("/api/payments/verify", { method: "POST", json: resp }); await refreshMe(); toast("Plan activated 🎉"); loaders.profile(); };
    if (o.test_mode) {
      if (confirm(`Test mode: simulate paying ₹${o.amount / 100} for ${o.description}?`)) finish({ razorpay_order_id: o.order_id, razorpay_payment_id: "pay_test", razorpay_signature: "test_signature" });
    } else {
      await new Promise((res) => { const s = document.createElement("script"); s.src = "https://checkout.razorpay.com/v1/checkout.js"; s.onload = res; document.body.appendChild(s); });
      new window.Razorpay({ key: o.key_id, amount: o.amount, currency: o.currency, name: "Kite", description: o.description, order_id: o.order_id, handler: finish }).open();
    }
  } catch (err) { toast(err.message); }
});
$("#deleteBtn").addEventListener("click", async () => {
  if (!confirm("Delete your Kite account, documents and history permanently? This cannot be undone.")) return;
  await api("/api/me/delete", { method: "POST" }); localStorage.clear(); location.reload();
});

// ---------- voice mock interview (browser speech APIs) ----------
let voiceOn = false, recog = null;
function speakIfVoice(text) {
  if (!voiceOn || !window.speechSynthesis) return;
  const u = new SpeechSynthesisUtterance(text.replace(/https?:\/\/\S+/g, "").slice(0, 600)); u.lang = "en-IN";
  u.onend = () => recog && recog.start();
  speechSynthesis.speak(u);
}
$("#voiceBtn").addEventListener("click", () => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return toast("Voice isn't supported in this browser — try Chrome.");
  voiceOn = !voiceOn;
  if (!voiceOn) { recog && recog.stop(); toast("Voice off"); return; }
  recog = new SR(); recog.lang = "en-IN"; recog.interimResults = false;
  recog.onresult = (e) => send(e.results[0][0].transcript);
  openTab("chat"); send("start mock interview"); toast("Voice on: answer aloud after each question");
});

// ---------- boot ----------
async function refreshMe() {
  ME = await api("/api/me");
  $("#planPill").textContent = { free: "Free", pro: "Pro", counselling_pro: "Counselling Pro" }[ME.plan]; $("#planPill").classList.remove("hidden");
  $("#consentPill").classList.toggle("hidden", ME.consent_status === "granted");
}
async function boot() {
  if (!TOKEN) return showLanding();
  try { await refreshMe(); } catch (e) { localStorage.removeItem("kiteToken"); TOKEN = null; return showLanding(); }
  $("#landing").classList.add("hidden"); $("#appShell").classList.remove("hidden");
  const t = localStorage.getItem("kiteTab");
  openTab($(`#tab-${t}`) ? t : "home");
}
$("#logoutBtn").addEventListener("click", () => { if (confirm("Log out on this device? Use your Kite link to log back in.")) { localStorage.clear(); location.reload(); } });

// ---------- home (journey) ----------
const TABMAP = { me: "me", explore: "explore", prep: "prep", apply: "apply", calendar: "calendar", counsel: "counsel" };
loaders.home = async () => {
  const j = await api("/api/journey");
  const h = new Date().getHours();
  $("#helloName").textContent = `${h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"}${ME.name ? ", " + ME.name.split(" ")[0] : ""} 👋`;
  $("#helloSub").textContent = `${ME.stream || ""} · Class ${ME.class_level || "–"} · ${(ME.goals || []).join(", ") || "exploring"}`;
  $("#stepper").innerHTML = j.stages.map((s) => `<div class="st ${s.id === j.current ? "cur" : ""}" title="${esc(s.desc)}"><div class="bar"><i style="width:${Math.round(s.progress * 100)}%"></i></div>${esc(s.name)}</div>`).join("");
  const cur = j.stages.find((s) => s.id === j.current);
  $("#stageDesc").innerHTML = `You're at <b>${esc(cur.name)}</b>: ${esc(cur.desc)}.`;
  $("#actions").innerHTML = j.next_actions.map((a) => `<div class="action ${a.urgent ? "urgent" : ""}" data-go="${a.tab}"><span class="dot"></span>
    <div><b>${esc(a.title)}</b><div class="muted">${esc(a.why)}${a.source ? ` · <a href="${a.source}" target="_blank">official</a>` : ""}</div></div><span class="go">Go →</span></div>`).join("")
    || "<p class='muted'>You're all caught up. Ask Kite anything.</p>";
  $("#homeShortlist").innerHTML = j.shortlist.length ? `<ul class="list">${j.shortlist.map((p) => `<li><b>${esc(p.name)}</b><div class="muted">${esc(p.field)} · ${esc(p.duration)}</div></li>`).join("")}</ul>`
    : `Nothing yet. <a href="#" data-go="explore">Explore your options →</a>`;
  const ev = (await api("/api/calendar")).filter((e) => (e.end_date || e.date) >= new Date().toISOString().slice(0, 10)).slice(0, 5);
  $("#homeDates").innerHTML = ev.length && j.my_exams.length ? ev.map((e) => `<li><span class="date">${fmtDate(e.end_date || e.date)}</span> ${esc(e.title)} ${e.confirmed ? "" : '<span class="pill warn">expected</span>'}</li>`).join("")
    : `<li class="muted">Track your exams to see dates here.</li>`;
};
document.addEventListener("click", (e) => { const g = e.target.closest("[data-go]"); if (g) { e.preventDefault(); openTab(TABMAP[g.dataset.go] || g.dataset.go); } });

// ---------- explore ----------
let EXPLORE = null;
loaders.explore = async () => {
  EXPLORE = await api("/api/explore" + ($("#exStream").value ? `?stream=${encodeURIComponent($("#exStream").value)}` : ""));
  if (!$("#exStream").options.length) $("#exStream").innerHTML = Object.entries(EXPLORE.streams).map(([k, v]) => `<option value="${k}" ${k === EXPLORE.stream ? "selected" : ""}>${esc(v)}</option>`).join("");
  renderExplore();
};
function renderExplore() {
  const q = ($("#exSearch").value || "").toLowerCase();
  const opts = EXPLORE.options.filter((o) => !q || (o.name + o.field + o.careers.join(" ") + o.where).toLowerCase().includes(q));
  const groups = {};
  opts.forEach((o) => (groups[o.field] = groups[o.field] || []).push(o));
  const best = opts.filter((o) => o.match > 0).slice(0, 3);
  $("#exBody").innerHTML = `<p class="muted">${opts.length} paths${best.length ? ` · ⭐ best fit: ${best.map((b) => esc(b.name.split(" (")[0])).join(", ")}` : ""}</p>` +
    Object.entries(groups).map(([f, items]) => `<div class="field-h">${esc(f)}</div><div class="grid">${items.map((o) => `<div class="opt">
      <h4>${o.match > 0 ? "⭐ " : ""}${esc(o.name)}</h4><div class="muted">${esc(o.duration)} · ${esc(o.where)}</div>
      <div class="tags">${o.exam_names.map((e) => `<span>${esc(e.name)}</span>`).join("") || "<span>No national entrance test</span>"}</div>
      <div class="muted">Leads to: ${esc(o.careers.slice(0, 4).join(", "))}</div>${o.note ? `<div class="muted">ℹ️ ${esc(o.note)}</div>` : ""}
      <div class="row">${o.shortlisted ? `<button class="btn ghost" data-unshort="${o.id}">✓ Shortlisted</button>` : `<button class="btn secondary" data-short="${o.id}">+ Shortlist</button>`}
      <button class="btn ghost" data-ask="Tell me about ${esc(o.name.split(" (")[0])} after 12th">Ask Kite</button></div></div>`).join("")}</div>`).join("");
}
$("#exStream").addEventListener("change", () => loaders.explore());
$("#exSearch").addEventListener("input", () => EXPLORE && renderExplore());
document.addEventListener("click", async (e) => {
  const a = e.target.closest("[data-short]"), b = e.target.closest("[data-unshort]");
  if (a) {
    const r = await api(`/api/shortlist/${a.dataset.short}`, { method: "POST" });
    let added = 0;
    if (ME.consent_status === "granted") for (const ex of r.exams.slice(0, 3)) { try { await api(`/api/my-exams/${ex}`, { method: "POST" }); added++; } catch (err) {} }
    toast(added ? `Shortlisted — tracking ${added} entrance exam(s) with reminders` : "Shortlisted"); await refreshMe(); loaders.explore();
  }
  if (b) { await api(`/api/shortlist/${b.dataset.unshort}`, { method: "DELETE" }); loaders.explore(); }
});
$("#quizBtn").addEventListener("click", () => {
  const box = $("#quizBox"); box.classList.toggle("hidden");
  box.innerHTML = EXPLORE.quiz.map((q, i) => `<div style="margin-bottom:10px"><b>${i + 1}. ${esc(q.q)}</b><div class="choice-grid">${q.answers.map((a) => `<button type="button" class="choice" data-qi="${i}" data-a="${esc(a)}">${esc(a)}</button>`).join("")}</div></div>`).join("")
    + `<button class="btn" id="quizDone">See my best-fit paths</button>`;
});
document.addEventListener("click", async (e) => {
  const c = e.target.closest("[data-qi]");
  if (c) $$(`[data-qi="${c.dataset.qi}"]`).forEach((x) => x.classList.toggle("sel", x === c));
  if (e.target.id === "quizDone") {
    const answers = EXPLORE.quiz.map((q, i) => ($(`[data-qi="${i}"].sel`) || {}).dataset?.a);
    await api("/api/explore/quiz", { method: "POST", json: { answers } });
    $("#quizBox").classList.add("hidden"); toast("Ranked by your interests ⭐"); loaders.explore();
  }
});

// ---------- prep ----------
const parseSubj = (t) => Object.fromEntries([...t.matchAll(/([a-z ]+?)\s*(\d+(?:\.\d+)?)\s*\/\s*(\d+)/gi)].map((m) => [m[1].trim().replace(/^,\s*/, ""), [+m[2], +m[3]]]));
loaders.prep = async (exam) => {
  const p = await api("/api/prep" + (exam ? `?exam_id=${exam}` : ""));
  if (!$("#prepExam").options.length) {
    EXAMS = EXAMS.length ? EXAMS : await api("/api/exams");
    $("#prepExam").innerHTML = p.supported.map((id) => `<option value="${id}">${esc((EXAMS.find((x) => x.id === id) || {}).name || id)}</option>`).join("");
  }
  if (p.exam_id) $("#prepExam").value = p.exam_id;
  renderPlan(p.plan);
  const m = p.mocks;
  $("#mockBody").innerHTML = m.tests.length ? `<div class="spark">${m.tests.slice(-12).map((t) => `<i style="height:${t.percent}%" title="${t.taken_on}: ${t.percent}%"></i>`).join("")}</div>
    <p>Latest <b>${m.latest_percent}%</b> · best ${m.best_percent}%${m.trend ? ` · trend <b>${m.trend}</b>` : ""}</p><p class="muted">${esc(m.advice)}</p>` : "<p class='muted'>No mocks logged yet.</p>";
  $("#sylBody").innerHTML = p.syllabus ? Object.entries(p.syllabus.subjects).map(([s, t]) => `<h3>${esc(s)}</h3><div class="muted">${esc(t.join(" · "))}</div>`).join("")
    + `<h3>Free resources</h3><ul>${p.syllabus.resources.map(([n, u]) => `<li><a href="${u}" target="_blank">${esc(n)}</a></li>`).join("")}</ul><p class="muted">${esc(p.syllabus.note)}</p>` : "Pick an exam.";
};
function renderPlan(plan) {
  if (!plan) { $("#prepPlan").innerHTML = "<p class='muted'>No plan yet for this exam.</p>"; return; }
  const today = new Date().toISOString().slice(0, 10);
  $("#prepPlan").innerHTML = `<p><b>${plan.weeks} weeks</b> to ${fmtDate(plan.exam_date)} (${plan.days_left} days) · ${plan.daily.hours_per_day} h/day · ${Math.round((plan.completion || 0) * 100)}% of topics done</p>
    <p class="muted">Daily: ${esc(plan.daily.routine.join(" · "))}. ${esc(plan.daily.weekly)}</p>` +
    plan.plan.map((w) => `<div class="week ${plan.this_week && plan.this_week.week === w.week ? "now" : ""}"><b>Week ${w.week} · ${esc(w.phase)}</b> <span class="muted">from ${fmtDate(w.starts)}${w.mock ? " · mock test" : ""}</span>
      ${w.topics.map((t) => `<label><input type="checkbox" data-topic="${esc(t.topic)}" data-plan="${plan.id}" ${(plan.progress || {})[t.topic] ? "checked" : ""}> ${esc(t.subject)}: ${esc(t.topic)}${t.hours ? ` <span class="muted">(~${t.hours} h)</span>` : ""}</label>`).join("")}</div>`).join("");
}
$("#prepExam").addEventListener("change", () => loaders.prep($("#prepExam").value));
$("#prepBuild").addEventListener("click", async () => {
  try {
    const weak = $("#prepWeak").value.split(",").map((x) => x.trim()).filter(Boolean);
    await api("/api/prep/plan", { method: "POST", json: { exam_id: $("#prepExam").value, hours_per_day: +$("#prepHours").value, weak } });
    toast("Plan ready 📚"); loaders.prep($("#prepExam").value);
  } catch (e) { toast(e.message); }
});
document.addEventListener("change", async (e) => { const c = e.target.closest("[data-topic]"); if (c) await api(`/api/prep/plan/${c.dataset.plan}/topic`, { method: "POST", json: { topic: c.dataset.topic, done: c.checked } }); });
$("#mockLog").addEventListener("click", async () => {
  if (!$("#mockScore").value || !$("#mockMax").value) return toast("Enter score and maximum");
  try { await api("/api/prep/mock", { method: "POST", json: { exam_id: $("#prepExam").value, score: +$("#mockScore").value, max_score: +$("#mockMax").value, subject_scores: parseSubj($("#mockSubj").value) } });
    toast("Mock logged 📈"); loaders.prep($("#prepExam").value); } catch (e) { toast(e.message); }
});
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
boot();
