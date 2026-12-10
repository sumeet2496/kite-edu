// Kite web app (PWA). Plain JS, no build step.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const linkify = (s) => esc(s).replace(/https?:\/\/[^\s<)]+/g, (u) => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`).replace(/\*([^*\n]+)\*/g, "<b>$1</b>");
const GOALS = ["engineering", "medicine", "pharmacy", "law", "design", "management", "liberal-arts", "science", "commerce"];
const fmtDate = (d) => d ? new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "";

let TOKEN = localStorage.getItem("kiteToken");
const resetTok = (location.hash.match(/reset=([\w-]+)/) || [])[1];
if (resetTok) history.replaceState(null, "", "/");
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
let wPage = 0, WMETA = null;
const WPAGES = 3;
const STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand",
  "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim",
  "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Andaman and Nicobar Islands", "Chandigarh",
  "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry"];
const STREAM_GOALS = { PCM: ["engineering", "science", "design", "management"], PCB: ["medicine", "pharmacy", "science"], PCMB: ["engineering", "medicine", "pharmacy", "science"],
  Commerce: ["commerce", "management", "law"], Humanities: ["law", "liberal-arts", "design", "management"] };
const INTERESTS = { build: "🛠️ Building and fixing things", tech: "💻 Computers and coding", numbers: "🔢 Maths and numbers", heal: "🩺 Health and caring for people",
  research: "🔬 Experiments and finding out why", create: "🎨 Drawing, design and making", words: "✍️ Reading and writing", argue: "⚖️ Debating and arguing a point",
  people: "🤝 Working with people", lead: "🧭 Leading a team", serve: "🇮🇳 Serving the country or society", outdoors: "🌄 Being outdoors and travelling" };
const GOAL_ICON = { engineering: "⚙️", medicine: "🩺", pharmacy: "💊", law: "⚖️", design: "🎨", management: "📈", "liberal-arts": "📖", science: "🔭", commerce: "💼" };
const chip = (name, value, label, type = "checkbox") => `<label class="chip"><input type="${type}" name="${name}" value="${esc(value)}"><span>${esc(label)}</span></label>`;
function showLanding() {
  $("#landing").classList.remove("hidden"); $("#onboard").classList.add("hidden");
  api("/api/stats").then((st) => $$("[data-stat]").forEach((el) => { const v = st[el.dataset.stat]; if (v) el.textContent = (v >= 1000 ? Math.floor(v / 100) * 100 : v).toLocaleString("en-IN") + "+"; })).catch(() => {});
}
async function showOnboarding(cls, push = true, stream = null) {
  $("#landing").classList.add("hidden");
  $("#onboard").classList.remove("hidden");
  if (push) go("/start");
  $("#streamChoices").innerHTML = Object.entries(STREAM_INFO).map(([k, [i, d]]) => `<button type="button" class="choice" data-stream="${k}"><span class="ci">${i}</span><b>${k}</b><div class="muted">${d}</div></button>`).join("");
  $("#goalChecks").innerHTML = GOALS.map((g) => chip("goals", g, `${GOAL_ICON[g] || ""} ${g.replace("-", " ")}`)).join("");
  try { WMETA = WMETA || await api("/api/onboarding"); } catch (e) { WMETA = { interests: {}, goal_exams: {} }; }
  const ints = Object.keys(WMETA.interests || {}).length ? WMETA.interests : INTERESTS;  // never an empty step, even offline
  $("#interestChips").innerHTML = Object.entries(ints).map(([k, l]) => chip("interests", k, l)).join("");
  if (cls) pickClass(cls);
  setPage(0);
  if (stream) { pickClass(12); pickStream(stream); setPage(1); }
}
const is10 = () => +($("#wClass").value || 0) <= 10 && !!$("#wClass").value;
function pickClass(c) {
  $("#wClass").value = c; $$("#classChoices .choice").forEach((x) => x.classList.toggle("sel", x.dataset.class === String(c)));
  $("#streamWrap").classList.toggle("hidden", +c <= 10);
  if (+c <= 10) $("#wStream").value = "";
  $("#goalWrap").classList.toggle("hidden", +c <= 10);  // Class 10: no fields yet, Kite suggests a stream from interests
}
function pickStream(k) {
  $("#wStream").value = k; $$("#streamChoices .choice").forEach((c) => c.classList.toggle("sel", c.dataset.stream === k));
  const sg = STREAM_GOALS[k] || [];
  $$("#goalChecks .chip").forEach((l) => l.classList.toggle("dim", !sg.includes(l.querySelector("input").value)));
}
function setPage(n) {
  wPage = n;
  $$(".wpage").forEach((p) => p.classList.toggle("on", +p.dataset.p === n));
  $$(".wz-step").forEach((sp) => { const i = +sp.dataset.s; sp.classList.toggle("done", i < n); sp.classList.toggle("cur", i === n); });
  $("#wzBar").style.width = `${Math.round(100 * (n + 1) / WPAGES)}%`;
  $("#wBack").style.visibility = n ? "visible" : "hidden";
  const last = n === WPAGES - 1;
  $("#wNext").classList.toggle("hidden", last); $("#wDone").classList.toggle("hidden", !last);
  $("#wSkip").classList.toggle("hidden", n !== 1);
  window.scrollTo(0, 0);
}
document.addEventListener("click", (e) => {
  const st = e.target.closest("[data-start]");
  if (st) { e.preventDefault(); $("#authDlg").open && $("#authDlg").close(); const sv = st.dataset.stream; showOnboarding(sv === "10" ? 10 : st.dataset.cls ? +st.dataset.cls : null, true, STREAM_INFO[sv] ? sv : null); return; }
  const ch = e.target.closest("#streamChoices .choice"); if (ch) { pickStream(ch.dataset.stream); setTimeout(() => setPage(1), 180); }
  const cc = e.target.closest("#classChoices .choice"); if (cc) { pickClass(cc.dataset.class); if (+cc.dataset.class <= 10) setTimeout(() => setPage(1), 180); }
});
function wValidate() {
  const val = (n) => $(`#onboardForm [name=${n}]`).value;
  if (wPage === 0 && !$("#wClass").value) return "Tell Kite which class you're in";
  if (wPage === 0 && !is10() && !$("#wStream").value) return "Pick your stream";
  if (wPage === 2 && !val("name").trim()) return "What should Kite call you?";
  if (wPage === 2 && !val("login").trim()) return "Add your email or mobile number so Kite can remember you";
  if (wPage === 2 && val("password").length < 8) return "Use at least 8 characters for your password";
  return "";
}
$("#wNext").addEventListener("click", () => { const m = wValidate(); if (m) return toast(m); setPage(wPage + 1); });
$("#wSkip").addEventListener("click", () => setPage(wPage + 1));
$("#wBack").addEventListener("click", () => setPage(Math.max(0, wPage - 1)));
$("#onboardForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const m = wValidate(); if (m) return toast(m);
  const f = new FormData(e.target);
  const body = { name: f.get("name").trim(), login: f.get("login").trim(), password: f.get("password"), language: f.get("language") || "en",
    class_level: +f.get("class_level"), goals: f.getAll("goals"), interests: f.getAll("interests"), prefs: {} };
  if (!is10()) body.stream = f.get("stream");
  const b = $("#wDone"); b.disabled = true; b.textContent = "Setting things up…";
  try {
    const r = await api("/api/signup", { method: "POST", json: body });
    TOKEN = r.token; localStorage.setItem("kiteToken", TOKEN);
    $("#onboard").classList.add("hidden");
    toast("Welcome to Kite! 🪁");
    await boot("/home");
  } catch (err) { toast(err.message); } finally { b.disabled = false; b.textContent = "Start my journey 🪁"; }
});

// ---------- log in / reset ----------
document.body.appendChild($("#authDlg"));  // must not live inside the hidden app shell
document.body.appendChild($("#cmpDlg"));
let authMode = "login";
function openAuth(mode = "login", note = "") {
  authMode = mode;
  const t = { login: ["Log in", "Log in"], forgot: ["Reset your password", "Send reset link"], reset: ["Set a new password", "Save password"] }[mode];
  $("#authTitle").textContent = t[0]; $("#authGo").textContent = t[1];
  $("#authPwLabel").textContent = mode === "reset" ? "New password (at least 8 characters)" : "Password";
  $("#authForm [name=password]").autocomplete = mode === "reset" ? "new-password" : "current-password";
  $$("#authForm [data-mode]").forEach((el) => el.classList.toggle("hidden", !el.dataset.mode.split(" ").includes(mode)));
  $("#authNote").textContent = note;
  if (!$("#authDlg").open) $("#authDlg").showModal();
}
async function signedIn(token, msg) {
  TOKEN = token; localStorage.setItem("kiteToken", TOKEN);
  $("#authDlg").close(); $("#onboard").classList.add("hidden"); toast(msg); await boot();
}
document.addEventListener("click", (e) => {
  const l = e.target.closest("[data-login]"); if (l) { e.preventDefault(); if (!$("#onboard").classList.contains("hidden")) showLanding(); openAuth("login"); }
  const a = e.target.closest("[data-auth]"); if (a) { e.preventDefault(); openAuth(a.dataset.auth); }
  if (e.target.closest("#authDlg [data-start]")) $("#authDlg").close();
});
$("#authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target), login = (f.get("login") || "").trim(), password = f.get("password") || "";
  try {
    if (authMode === "login") { const r = await api("/api/auth/login", { method: "POST", json: { login, password } }); await signedIn(r.token, "Welcome back! 🪁"); }
    else if (authMode === "forgot") { const r = await api("/api/auth/forgot", { method: "POST", json: { login } }); $("#authNote").textContent = r.message; }
    else { const r = await api("/api/auth/reset", { method: "POST", json: { token: resetTok, password } }); await signedIn(r.token, "Password updated. You're logged in."); }
  } catch (err) { $("#authNote").textContent = err.message; }
});
async function logout(all) {
  try { await api(all ? "/api/auth/logout-all" : "/api/auth/logout", { method: "POST" }); } catch (e) {}
  localStorage.removeItem("kiteToken"); TOKEN = null; location.href = "/";
}
function renderAccount() {
  const has = ME.has_login, id = ME.email || (ME.phone ? "+" + ME.phone : "");
  $("#accountBody").innerHTML = has ? `
    <p>Logged in as <b>${esc(id)}</b>. Kite remembers your profile, plans and progress on every device you log in from.</p>
    <details><summary>Change password</summary><form id="pwForm" class="grid" style="margin-top:8px">
      <div><label>Current password</label><input name="current_password" type="password" autocomplete="current-password"></div>
      <div><label>New password</label><input name="password" type="password" autocomplete="new-password" minlength="8"></div>
      <div><button class="btn">Save</button></div></form></details>
    <div class="row" style="margin-top:12px"><button class="btn ghost" id="logoutBtn">Log out</button><button class="btn ghost" id="logoutAllBtn">Log out of all devices</button></div>`
  : `<p>Save your account so you can log in from any phone or laptop. Right now Kite only knows you on this browser.</p>
    <form id="credForm" class="grid"><div><label>Email or mobile number</label><input name="login" autocomplete="username"></div>
      <div><label>Create a password</label><input name="password" type="password" autocomplete="new-password" minlength="8"></div>
      <div><button class="btn">Save my account</button></div></form>`;
  $("#pwForm")?.addEventListener("submit", async (e) => { e.preventDefault(); const f = new FormData(e.target);
    try { await api("/api/auth/password", { method: "POST", json: Object.fromEntries(f) }); toast("Password changed. Other devices were logged out."); e.target.reset(); } catch (err) { toast(err.message); } });
  $("#credForm")?.addEventListener("submit", async (e) => { e.preventDefault(); const f = new FormData(e.target);
    try { await api("/api/auth/credentials", { method: "POST", json: Object.fromEntries(f) }); await refreshMe(); renderAccount(); toast("Account saved 🎉"); } catch (err) { toast(err.message); } });
  $("#logoutBtn")?.addEventListener("click", () => logout(false));
  $("#logoutAllBtn")?.addEventListener("click", () => confirm("Log out on every phone and laptop?") && logout(true));
}

// ---------- pages and addresses ----------
// Every page has its own address (/home, /forms, /exam/jee-main ...), so the URL bar, back button, bookmarks and shared links work.
const ROUTES = { home: "/home", explore: "/explore", colleges: "/colleges", prep: "/prep", chat: "/ask", docs: "/documents", apply: "/forms",
  calendar: "/dates", counsel: "/counselling", me: "/me" };
const PATH_TAB = Object.fromEntries(Object.entries(ROUTES).map(([k, v]) => [v, k]));
const TITLES = { home: "Home", explore: "Explore", colleges: "Colleges", prep: "Prep", chat: "Ask Kite", docs: "Documents", apply: "Forms", calendar: "Dates", counsel: "Counselling", me: "Me" };
function go(path, replace = false) {
  if (location.pathname === path) return;
  history[replace ? "replaceState" : "pushState"]({}, "", path);
}
function splitPath(path) {
  const parts = path.replace(/\/+$/, "").split("/");  // "", "explore", "colleges"
  return { base: "/" + (parts[1] || ""), sub: parts[2] || null };
}
function route(path, push = false) {
  if (!TOKEN) {
    if (path === "/start") return showOnboarding(null, false);
    showLanding();
    if (path === "/login") openAuth("login");
    else if (path !== "/") { sessionStorage.setItem("kiteNext", path); go("/", true); }
    return;
  }
  const m = path.match(/^\/exam\/([\w-]+)/);
  if (m) return openExam(m[1], push);
  const { base, sub } = splitPath(path);
  openTab(PATH_TAB[base] || "home", push, !PATH_TAB[base], sub);
}
window.addEventListener("popstate", () => route(location.pathname));
document.addEventListener("click", (e) => {  // in-app links (<a href="/forms">, /exam/...) open without a page reload
  const a = e.target.closest("a[href^='/']");
  if (!a || a.target || a.hasAttribute("download") || a.getAttribute("href").startsWith("/api/") || e.metaKey || e.ctrlKey) return;
  const p = new URL(a.href).pathname;
  if (a.id === "menuLogout") { e.preventDefault(); return logout(false); }
  if (TOKEN && (PATH_TAB[splitPath(p).base] || p.startsWith("/exam/"))) { e.preventDefault(); closeMenus(); route(p, true); }
});
const loaders = {};
function openTab(name, push = true, replace = false, subId = null) {
  if (!$(`#tab-${name}`)) name = "home";
  $$(".tab").forEach((t) => t.classList.add("hidden"));
  $(`#tab-${name}`).classList.remove("hidden");
  const s = showSub(name, subId);
  $$("#tabs [data-tab], .me-dd [data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === name && (!b.dataset.sub || b.dataset.sub === s)));
  $$(".dd").forEach((d) => d.classList.toggle("active", !!d.querySelector("a.active")));
  const def = SUBS[name] && SUBS[name][0].id;
  if (push || replace) go(ROUTES[name] + (s && s !== def ? "/" + s : ""), replace);
  document.title = `${TITLES[name] || "Kite"} · Kite`;
  window.scrollTo(0, 0);
  if (pageLocked(name)) return;
  const run = { explore: ["explore", "plan", "fit"], apply: ["forms", "apps"], docs: ["docs"], counsel: ["counsel", "tickets"], me: ["profile"] }[name] || [name];
  run.forEach((l) => loaders[l] && loaders[l]().catch((e) => toast(e.message)));
}

document.addEventListener("click", (e) => { const a = e.target.closest("[data-ask]"); if (a) { openTab("chat"); send(a.dataset.ask); } });

function consentGate(el) {
  if (ME.consent_status === "granted") return false;
  el.innerHTML = `<div class="banner">Waiting for your parent's consent. We sent them a WhatsApp link.
    Parent not on WhatsApp? Share this link with them: <a href="${ME.consent_link}" target="_blank">${location.origin}${ME.consent_link}</a></div>`;
  return true;
}

// ---------- chat ----------
// replies come as short lines and "•" bullets: render them as paragraphs and real lists, with links and bold
function formatReply(text) {
  const lines = String(text || "").split("\n");
  let out = "", list = false;
  for (const raw of lines) {
    const l = raw.trim();
    const bullet = l.match(/^([•\-*]|\d+[.)]|[✅👉📅📈🗺️⚠️🎯📌])\s+(.*)$/u);
    if (bullet) {
      if (!list) { out += "<ul>"; list = true; }
      const mark = /^[✅👉📅📈🗺️⚠️🎯📌]$/u.test(bullet[1]) ? `<span class="em">${bullet[1]}</span> ` : "";
      out += `<li>${mark}${linkify(bullet[2])}</li>`;
    } else {
      if (list) { out += "</ul>"; list = false; }
      if (l) out += `<p>${linkify(l)}</p>`;
    }
  }
  return out + (list ? "</ul>" : "");
}
function addMsg(role, text, meta, sources) {
  const d = document.createElement("div");
  d.className = `msg ${role}`;
  const src = (sources || []).filter((u) => /^https?:/.test(u)).slice(0, 4);
  const shown = src.length ? text.split("\n").filter((l) => !/^\s*Sources?:/i.test(l)).join("\n") : text;  // links appear as chips below
  d.innerHTML = (role === "assistant" ? formatReply(shown) : linkify(text))
    + (src.length ? `<div class="srcs">${src.map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener">🔗 ${esc(new URL(u).hostname.replace(/^www\./, ""))}</a>`).join("")}</div>` : "")
    + (role === "assistant" && text.length > 40 ? `<button class="copy-msg" title="Copy">⧉</button>` : "")
    + (meta ? `<div class="meta">${esc(meta)}</div>` : "");
  d._text = text;
  $("#msgs").appendChild(d); $("#msgs").scrollTop = 1e9;
  return d;
}
function typing() {
  const d = document.createElement("div"); d.className = "msg assistant typing"; d.innerHTML = "<i></i><i></i><i></i>";
  $("#msgs").appendChild(d); $("#msgs").scrollTop = 1e9; return d;
}
document.addEventListener("click", (e) => {
  const c = e.target.closest(".copy-msg"); if (c) navigator.clipboard.writeText(c.closest(".msg")._text).then(() => toast("Copied"));
  const sq = e.target.closest("[data-sq]"); if (sq) { send(sq.dataset.sq); $("#chatInput").focus(); }
});
function setQuick(list) { $("#quick").innerHTML = (list || []).map((q) => `<button data-q="${esc(q)}">${esc(q)}</button>`).join(""); }
$("#quick").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) send(b.dataset.q); });
async function send(text) {
  text = (text || "").trim(); if (!text) return;
  $("#msgs .chat-empty")?.remove();
  addMsg("user", text); $("#chatInput").value = ""; $("#chatInput").style.height = ""; setQuick([]);
  const wait = typing();
  $("#sendBtn").disabled = true;
  try {
    const r = await api("/api/chat", { method: "POST", json: { message: text } });
    wait.remove();
    addMsg("assistant", r.reply, AGENT_NAME[r.agent] || "", r.sources);
    setQuick(r.quick_replies);
    if (r.saved && r.saved.length) refreshMe();
    speakIfVoice(r.reply);
  } catch (e) { wait.remove(); addMsg("assistant", "Sorry — " + e.message); }
  $("#sendBtn").disabled = false;
}
$("#chatForm").addEventListener("submit", (e) => { e.preventDefault(); send($("#chatInput").value); });
$("#chatInput").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send($("#chatInput").value); } });
const AGENT_NAME = { planner: "Planner", explorer: "Career explorer", prep: "Prep coach", forms: "Forms helper", counselling: "Counselling", coach: "Essay and interview coach", qa: "Official answers", expert: "Counsellor desk" };
function chatEmpty() {
  const first = ME.name ? ME.name.split(" ")[0] : "";
  $("#msgs").innerHTML = `<div class="chat-empty"><div class="kite-big">🪁</div><h2>Hi${first ? " " + esc(first) : ""}, what's on your mind?</h2>
    <p class="muted">I know your ${ME.class_level <= 10 ? "class and interests" : "stream, goals and exams"}, so ask me straight. Try one of these:</p>
    <div class="starter">${(SUGG?.groups || []).slice(0, 2).flatMap((g) => g.prompts.slice(0, 2)).map((p) => `<button data-sq="${esc(p)}">${esc(p)}</button>`).join("")}</div></div>`;
}
let SUGG = null;
async function loadSuggestions() {
  SUGG = await api("/api/chat/suggestions");
  $("#chatSide").innerHTML = SUGG.groups.map((g) => `<div class="sg"><div class="sg-h">${g.icon} ${esc(g.title)}</div>${g.prompts.map((p) => `<button data-sq="${esc(p)}">${esc(p)}</button>`).join("")}</div>`).join("")
    + `<a class="sg sg-expert" href="/ask/expert"><b>🙋 Need a human?</b><span>Talk to a Kite counsellor: in Kite, on a call or WhatsApp.</span></a>`;
}
loaders.chat = async () => {
  loadExperts().catch(() => {});
  await loadSuggestions().catch(() => {});
  if ($("#msgs").childElementCount) return;
  const h = await api("/api/chat/history");
  if (!h.length) return chatEmpty();
  h.forEach((m) => addMsg(m.role, m.content, m.meta && AGENT_NAME[m.meta.agent] || "", m.meta && m.meta.sources));
};
$("#newChat").addEventListener("click", async () => { await api("/api/chat/new", { method: "POST" }); setQuick([]); chatEmpty(); toast("New chat started"); });
$("#chatInput").addEventListener("input", (e) => { e.target.style.height = "auto"; e.target.style.height = Math.min(160, e.target.scrollHeight) + "px"; });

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
  SAVED = new Set((await api("/api/saved-colleges")).colleges.map((c) => c.course_id));
  const n = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
  if (CAL && !CAL.has_signal && !rows.some((r) => r.metric !== "holistic")) {
    const hol = rows.filter((r) => r.metric === "holistic");
    $("#collegeBody").innerHTML = `<div class="empty-fit">🔒 Your rank-based matches unlock once Kite knows your level. Add a mock score or take the 10-minute test above.</div>` +
      (hol.length ? `<h3>Open to you now (no entrance rank needed)</h3><ul class="list">${hol.map((c) => `<li><b>${esc(c.college)}</b> · ${esc(c.course)} <span class="muted">${esc(c.city)}</span></li>`).join("")}</ul>` : "");
    return;
  }
  const groups = [["target", "Targets", "Within reach on a normal day: the heart of your list."], ["reach", "Reach", "Needs a good day, or a better mock trend."],
    ["safe", "Safe bets", "Your likely score clears last year's closing rank comfortably, even at the low end of your range."],
    ["holistic", "No rank cut-off", "Admission by interview, portfolio or the institute's own process."],
    ["unknown", "No cut-off data yet", "Kite has no closing rank for these yet."], ["unlikely", "Out of reach for now", "Your current level is well behind last year's closing rank. Better mocks can change this."]];
  const row = (c) => `<tr class="${c.preferred ? "pref" : ""}"><td><b>${esc(c.college)}</b>${c.preferred ? ' <span class="pill ok" title="Matches the location and college type you chose">fits your prefs</span>' : ""}<div class="muted">${esc(c.course)} · ${esc(c.city)}</div></td><td>${esc(c.route)}</td>
    <td class="muted">${c.metric === "holistic" ? "holistic" : c.closing_last_round == null ? "not published yet" :
      `${c.metric === "percentile" ? (+c.closing_last_round).toFixed(2) + " %ile" : n(c.closing_last_round)} <span title="year">(${c.last_year}${c.last_round ? `, R${c.last_round}` : ""})</span>${c.quota && c.quota !== "AI" ? ` <span class="mini" title="${{ HS: "Home-state quota", OS: "Other-state quota" }[c.quota] || c.quota}">${c.quota}</span>` : ""}${c.pool === "Female-only" ? ' <span class="mini" title="Female-only pool (supernumerary seats) closed later than gender-neutral">♀ pool</span>' : ""}${c.vs_general_cutoff ? ' <span title="Your category cut-off was not available, so this compares your overall rank with the General cut-off. Your real chance is likely better.">GEN*</span>' : ""}<br><a href="${esc(c.cutoff_source)}" target="_blank">source</a>`}</td>
    <td>${c.your_value == null ? "–" : `${n(c.your_value)}${c.your_range ? `<div class="muted">${n(Math.min(...c.your_range))}–${n(Math.max(...c.your_range))}</div>` : ""}<div class="muted">${c.basis === "result" ? "real" : c.basis === "mocks" ? "from mocks" : c.basis === "diagnostic" ? "rough" : ""}</div>`}</td>
    <td>${c.fee_lakh_per_year != null ? `<span title="${esc(c.fee_note || "")}">₹${c.fee_lakh_per_year < 0.1 ? Math.round(c.fee_lakh_per_year * 100000).toLocaleString("en-IN") : c.fee_lakh_per_year + "L"}</span>${c.fee_source ? ` <a href="${esc(c.fee_source)}" target="_blank">ⓘ</a>` : ""}` : "–"}${c.over_budget ? ' <span class="pill warn">over budget</span>' : ""}</td>
    <td>${SAVED.has(c.course_id) ? '<span class="pill ok">Saved</span>' : `<button class="btn secondary sm" data-save="${c.course_id}" data-b="${{ reach: "dream", safe: "safe" }[c.chance] || "target"}">♡ Save</button>`}</td></tr>`;
  const html = groups.map(([k, title, why]) => {
    const rs = rows.filter((r) => r.chance === k); if (!rs.length) return "";
    const table = `<div class="tbl-wrap"><table><thead><tr><th>College / course</th><th>Route</th><th>Closing (latest)</th><th>You</th><th>Fee/yr</th><th></th></tr></thead><tbody>${rs.map(row).join("")}</tbody></table></div>`;
    return k === "unlikely" || k === "unknown"
      ? `<details class="fit-group"><summary><span class="band-${k}">${title}</span> <span class="muted">(${rs.length}) · ${why}</span></summary>${table}</details>`
      : `<div class="fit-group"><h3><span class="band-${k}">${title}</span> <span class="count">${rs.length}</span></h3><p class="muted">${why}</p>${table}</div>`;
  }).join("");
  const any = rows.some((r) => ["safe", "target", "reach"].includes(r.chance));
  $("#collegeBody").innerHTML = (any ? "" : `<div class="empty-fit">Kite's cut-off data covers the most competitive colleges, and none are in range at your current level. Open <a href="#" data-go="colleges">Colleges</a> and filter by your home state to see every institution, and keep logging mocks.</div>`) + html +
    `<p class="muted">Closing ranks are the latest final-round figures (JoSAA, MCC, CLAT, CET Cell) as republished by education portals; each links to its source, so confirm on the official site. "You" is your real result, or a range estimated from your mocks or the basic test. A chance band is an estimate, never a guarantee.</p>`;
}
loaders.fit = async () => { await loadLevel(); await loadColleges(); };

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
  $("#icsLink").href = `/api/calendar.ics?token=${ME.link_code}`;
  $("#calBody").innerHTML = ev.filter((e) => (e.end_date || e.date) >= today).map((e) => `<li><span class="date">${fmtDate(e.date)}${e.end_date ? " – " + fmtDate(e.end_date) : ""}</span>
    <span class="pill ${e.confirmed ? "ok" : "warn"}">${e.confirmed ? "confirmed" : "expected"}</span><br>${esc(e.title)}
    <div class="muted"><a href="${e.source_url}" target="_blank">official source</a></div></li>`).join("") || "<li class='muted'>No upcoming dates.</li>";
  EXAMS = EXAMS.length ? EXAMS : await api("/api/exams");
  const rel = await relevantExams();
  const btn = (x) => ME.my_exams.includes(x.id) ? `<a class="pill ok plain" href="/exam/${x.id}">✓ ${esc(x.name)} →</a>` : `<button class="btn ghost" data-add="${x.id}">+ ${esc(x.name)}</button>`;
  const mine = EXAMS.filter((x) => ME.my_exams.includes(x.id) || rel.has(x.id)), others = EXAMS.filter((x) => !mine.includes(x));
  $("#myExams").innerHTML = `<p class="muted" style="margin-top:0">Exams for ${esc((ME.goals || []).join(", ") || "your stream")}. Tracked ones have dates and reminders; open one for its full page.</p>
    <div class="row">${mine.map(btn).join("")}</div>${others.length ? `<details style="margin-top:12px"><summary class="muted">All other exams (${others.length})</summary><div class="row" style="margin-top:8px">${others.map(btn).join("")}</div></details>` : ""}`;
  const rem = await api("/api/reminders");
  $("#remBody").innerHTML = rem.slice(0, 40).map((r) => `<li><span class="date">${esc(r.send_at.replace("T", " ").slice(0, 16))}</span> <span class="pill ${r.status === "sent" ? "ok" : ""}">${r.status}</span>
    <div class="muted">${esc(r.message.split("\n")[0])}</div>${r.status === "sent" && !r.acted_on ? `<button class="btn ghost" data-done="${r.id}">Mark done</button>` : ""}</li>`).join("") || "<li class='muted'>No reminders yet — track an exam.</li>";
};
document.addEventListener("click", async (e) => { const b = e.target.closest("[data-done]"); if (b) { await api(`/api/reminders/${b.dataset.done}/done`, { method: "POST" }); b.remove(); } });

// ---------- forms (form filler) ----------
const dleft = (d) => (d.days <= 0 ? "closes today" : d.days === 1 ? "closes tomorrow" : `closes in ${d.days} days`);
let FORMS = null;
loaders.forms = async () => {
  EXAMS = EXAMS.length ? EXAMS : await api("/api/exams");
  if (!$("#guideExam").options.length) $("#guideExam").innerHTML = EXAMS.map((x) => `<option value="${x.id}">${esc(x.name)}</option>`).join("");
  $("#extServer").textContent = location.origin; $("#extCode").textContent = ME.link_code || "";
  loadDetails().catch(() => {});
  if (consentGate($("#formCards"))) return;
  FORMS = await api("/api/forms");
  const st = { ready: "✅", expiring: "⏳", fix: "⚠️", expired: "⛔", missing: "⬜" };
  $("#formCards").innerHTML = FORMS.forms.length ? FORMS.forms.map((f) => `<div class="form-card ${f.deadline && f.deadline.days <= 14 && f.percent < 100 ? "hot" : ""}">
      <div class="fc-head"><div><h3 style="margin:0"><a href="/exam/${f.exam_id}" class="plain">${esc(f.exam)} →</a></h3>
        <div class="muted">${f.deadline ? `${f.deadline.open_now ? '<span class="pill ok">open now</span> ' : ""}${esc(f.deadline.title)} · <b>${dleft(f.deadline)}</b>${f.deadline.confirmed ? "" : ' <span class="pill warn">expected date</span>'}` : "No upcoming registration date in Kite yet"}${f.application ? ` · status: ${esc(f.application.status)}` : ""}</div></div>
        <div class="fc-pct"><b>${f.percent}%</b><span>ready</span></div></div>
      <div class="bar"><i style="width:${f.percent}%"></i></div>
      ${f.missing.length ? `<div class="fc-row"><span class="muted">Missing details:</span> ${f.missing.map((m) => `<a href="#detailsCard" class="chip-link" data-field="${m.key}">${esc(m.label)}</a>`).join(" ")}</div>` : `<div class="fc-row ok-txt">✓ All the details forms usually ask for are saved</div>`}
      <div class="fc-row"><span class="muted">Documents:</span> ${f.documents.map((d) => `<a href="#" data-go="docs" class="doc-chip s-${d.status}" title="${d.status}">${st[d.status] || ""} ${esc(d.label)}</a>`).join(" ")}</div>
      <div class="row" style="margin:8px 0 0"><a class="btn sm" href="${esc(f.official_url)}" target="_blank" rel="noopener">Open official form ↗</a>
        <button class="btn secondary sm" data-sheet="${f.exam_id}">Copy answers</button>
        <button class="btn ghost sm" data-guide="${f.exam_id}">How to fill</button>${f.percent >= 80 ? `<button class="btn ghost sm" data-expert="forms" data-msg="Please check my ${esc(f.exam)} form before I submit.">🙋 Get it checked</button>` : ""}</div></div>`).join("")
    : `<p class="muted">You're not tracking any exam yet. Track one in <a href="#" data-go="calendar">Dates</a> (or let Autopilot pick for you) and its form appears here.</p>`;
};
async function loadDetails() {
  const d = await api("/api/form-details");
  const p = d.profile, G = { M: "Male", F: "Female", O: "Other" };
  $("#profileFacts").innerHTML = [["Name", p.name], ["Date of birth", p.dob], ["Gender", G[p.gender] || p.gender], ["Category", p.category], ["Mobile", p.phone], ["City", p.city], ["State", p.domicile_state], ["Class 10 %", p.marks_10], ["Class 12 %", p.marks_12]]
    .map(([k, v]) => `<div><span class="muted">${k}</span><b>${v ? esc(String(v)) : '<a href="#" data-go="me">add</a>'}</b></div>`).join("") + `<div class="muted" style="grid-column:1/-1;font-size:12.5px">From your profile (edit in Me).</div>`;
  $("#detailsGrid").innerHTML = `<div><label>Category <span class="muted">(only used on your forms)</span></label><select name="category">${[["GEN", "General"], ["EWS", "EWS"], ["OBC-NCL", "OBC (non-creamy layer)"], ["SC", "SC"], ["ST", "ST"]].map(([v, l]) => `<option value="${v}" ${v === d.category ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    <div><label>Person with disability (PwD)</label><select name="pwd"><option value="0" ${d.pwd ? "" : "selected"}>No</option><option value="1" ${d.pwd ? "selected" : ""}>Yes</option></select></div>` + d.fields.map((f) => `<div><label>${esc(f.label)}</label><input name="${f.key}" value="${esc(f.value || "")}" placeholder="${esc(f.placeholder || "")}" ${f.key === "pincode" ? 'inputmode="numeric" maxlength="6"' : ""} ${f.key === "email" ? 'type="email"' : ""}></div>`).join("");
}
$("#detailsForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try { await api("/api/form-details", { method: "POST", json: Object.fromEntries(new FormData(e.target)) }); toast("Form details saved ✓ Used on every form now"); loaders.forms(); } catch (err) { toast(err.message); }
});
document.addEventListener("click", async (e) => {
  const f = e.target.closest("[data-field]"); if (f) { setTimeout(() => $(`#detailsGrid [name="${f.dataset.field}"]`)?.focus(), 300); if (["father_name", "mother_name", "email", "address", "pincode"].indexOf(f.dataset.field) < 0) { e.preventDefault(); openTab("me"); } }
  const g = e.target.closest("[data-guide]"); if (g) { $("#guideExam").value = g.dataset.guide; $("#loadGuide").click(); $("#guideBody").scrollIntoView({ behavior: "smooth" }); }
  const c = e.target.closest("[data-copy]"); if (c) { navigator.clipboard.writeText($(c.dataset.copy).textContent).then(() => toast("Copied")); }
  const cv = e.target.closest("[data-copyval]"); if (cv) { navigator.clipboard.writeText(cv.dataset.copyval).then(() => { cv.textContent = "Copied ✓"; setTimeout(() => (cv.textContent = "Copy"), 1200); }); }
  const sh = e.target.closest("[data-sheet]");
  if (sh) {
    const f = (FORMS?.forms || []).find((x) => x.exam_id === sh.dataset.sheet) || (HUB && HUB.form && HUB.form.exam_id === sh.dataset.sheet ? HUB.form : null);
    if (!f) return;
    $("#sheetTitle").textContent = `${f.exam}: your answers`;
    $("#sheetBody").innerHTML = `<p class="muted">Copy each value into the official form exactly as shown. Names are in CAPITALS as they appear on your Class 10 certificate.</p>
      <div class="sheet">${f.answers.map((a) => `<div class="sh-row"><span class="muted">${esc(a.label)}</span><b>${esc(a.value)}</b><button class="btn ghost sm" data-copyval="${esc(a.value)}">Copy</button></div>`).join("")}</div>
      ${f.missing.length ? `<p class="warn-note">Still missing: ${f.missing.map((m) => esc(m.label)).join(", ")}. Add them in Form details.</p>` : ""}
      <p class="muted" style="font-size:12.5px">Photo and signature: download the resized versions from the Documents tab, or let the Kite extension attach them.</p>`;
    $("#sheetDlg").showModal();
  }
});
$("#sheetClose").addEventListener("click", () => $("#sheetDlg").close());
$("#loadGuide").addEventListener("click", async () => {
  try {
    const g = await api(`/api/form-guide/${$("#guideExam").value}`);
    $("#guideBody").innerHTML = `<p><b>${esc(g.exam)}</b> · <a href="${g.portal_url}" target="_blank">official portal</a> ${g.is_sample ? '<span class="pill warn">based on the 2026 form</span>' : ""}</p>
      <ol class="steps">${g.steps.map((s) => `<li><b>${esc(s.title)}</b>${s.student_must_do_themselves ? ' <span class="pill">you do this yourself</span>' : ""}
        <div class="muted">${esc(s.fields.join(" · "))}</div><ul>${(s.tips || []).map((t) => `<li>${esc(t)}</li>`).join("")}</ul></li>`).join("")}</ol>
      <h3>Common mistakes</h3><ul>${g.common_mistakes.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
      ${g.photo_spec ? `<p class="muted">Uploads: photo ${g.photo_spec.photo.min_kb}–${g.photo_spec.photo.max_kb} KB, signature ${g.photo_spec.signature.min_kb}–${g.photo_spec.signature.max_kb} KB (JPG). The Documents tab resizes them for you.</p>` : ""}`;
  } catch (e) { $("#guideBody").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
});
$("#chatGuide").addEventListener("click", () => { openTab("chat"); send(`How do I fill the ${$("#guideExam").selectedOptions[0].text} form?`); });

// ---------- documents (vault) ----------
let VAULT = null, QUICK_TYPE = null;
const DOC_STATUS = { ready: ["✅", "Ready"], expiring: ["⏳", "Expiring soon"], fix: ["⚠️", "Needs a fix"], expired: ["⛔", "Expired"], missing: ["⬜", "Not uploaded"] };
loaders.docs = async () => {
  if (consentGate($("#vault"))) return;
  EXAMS = EXAMS.length ? EXAMS : await api("/api/exams");
  if (!$("#docPortal").options.length) $("#docPortal").innerHTML = EXAMS.map((x) => `<option value="${x.id}">${esc(x.name)}</option>`).join("");
  VAULT = await api("/api/vault");
  const s = VAULT.summary, pct = s.mandatory_total ? Math.round(100 * s.mandatory_ready / s.mandatory_total) : 0;
  $("#docRing").innerHTML = `<svg viewBox="0 0 80 80"><circle cx="40" cy="40" r="34" class="trk"/><circle cx="40" cy="40" r="34" class="val" stroke-dasharray="${2 * Math.PI * 34}" stroke-dashoffset="${2 * Math.PI * 34 * (1 - pct / 100)}"/></svg><div class="rv"><b>${s.mandatory_ready}</b><span>of ${s.mandatory_total}</span></div>`;
  $("#docSummary").innerHTML = `${s.mandatory_ready} of ${s.mandatory_total} mandatory documents ready${s.optional_total ? ` · ${s.optional_total} optional` : ""}${s.urgent ? ` · <b style="color:var(--bad)">${s.urgent} urgent</b>` : ""}`;
  const urgent = VAULT.items.filter((i) => i.urgent);
  $("#docUrgent").innerHTML = urgent.length ? `<div class="urgent-box"><b>⏰ Deadlines are coming up</b>${urgent.map((i) => `<div>${esc(i.label)} is needed for <b>${esc(i.next_deadline.exam)}</b>, which ${dleft(i.next_deadline)}${i.status === "missing" && i.days_to_get > 3 ? ` (getting it usually takes about ${i.days_to_get} days)` : ""}.</div>`).join("")}</div>`
    : (VAULT.deadlines.length ? `<p class="ok-txt" style="margin:10px 0 0">✓ Nothing urgent. Next form deadline: ${esc(VAULT.deadlines[0][0])} on ${fmtDate(VAULT.deadlines[0][1])}.</p>` : "");
  const card = (i) => {
    const [ic, word] = DOC_STATUS[i.status];
    return `<div class="doc-card s-${i.status} ${i.urgent ? "urgent" : ""}">
      <div class="dc-head"><span class="dc-ic">${ic}</span><div style="flex:1"><b>${esc(i.label)}</b> <span class="pill ${i.mandatory ? "" : "soft"}">${i.mandatory ? "Mandatory" : "Optional"}</span>
        <div class="muted">${word}${i.filename ? ` · ${esc(i.filename)}` : ""}${i.expiry_date ? ` · valid until ${fmtDate(i.expiry_date)}` : ""}</div></div></div>
      <div class="muted dc-why">${esc(i.why.join(" · "))}</div>
      ${i.needed_by.length ? `<div class="dc-dl">${i.needed_by.slice(0, 3).map((d) => `<span class="${d.days <= 21 ? "hot" : ""}">📅 ${esc(d.exam)} ${dleft(d)}</span>`).join("")}</div>` : ""}
      ${i.issues.length ? `<ul class="dc-issues">${i.issues.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${i.status === "missing" ? `<div class="muted dc-how">💡 ${esc(i.how_to_get)}${i.start_by ? ` <b>Start by ${fmtDate(i.start_by)}.</b>` : ""}</div>` : ""}
      <div class="row dc-act"><button class="btn sm ${i.status === "missing" ? "" : "secondary"}" data-up="${i.doc_type}">${i.status === "missing" ? "Upload" : "Replace"}</button>
        ${i.document_id ? `<button class="btn ghost sm" data-dl="${i.document_id}" data-name="${esc(i.filename || i.doc_type)}">Download</button><button class="btn ghost sm" data-del="${i.document_id}">Delete</button>` : ""}
        ${i.document_id && ["photo", "signature"].includes(i.doc_type) && i.status === "fix" ? `<button class="btn secondary sm" data-fix="${i.document_id}">Fix size for my forms</button>` : ""}
        ${["fix", "expired"].includes(i.status) && !["photo", "signature"].includes(i.doc_type) ? `<button class="btn ghost sm" data-expert="documents" data-msg="I need help with my ${esc(i.label)}: ${esc(i.issues[0] || "")}">🙋 Ask an expert</button>` : ""}</div></div>`;
  };
  const mand = VAULT.items.filter((i) => i.mandatory), opt = VAULT.items.filter((i) => !i.mandatory);
  $("#vault").innerHTML = `<h3 class="vault-h">Mandatory</h3><div class="vault-grid">${mand.map(card).join("")}</div>` + (opt.length ? `<h3 class="vault-h">Optional, but useful</h3><div class="vault-grid">${opt.map(card).join("")}</div>` : "");
  $("#docType").innerHTML = VAULT.items.map((i) => `<option value="${i.doc_type}">${esc(i.label)}</option>`).join("");
};
document.addEventListener("click", async (e) => {
  const up = e.target.closest("[data-up]"); if (up) { QUICK_TYPE = up.dataset.up; $("#quickFile").value = ""; $("#quickFile").click(); }
  const dl = e.target.closest("[data-dl]");
  if (dl) { const r = await api(`/api/documents/${dl.dataset.dl}/download`); const url = URL.createObjectURL(await r.blob()); const a = document.createElement("a"); a.href = url; a.download = dl.dataset.name; a.click(); }
  const del = e.target.closest("[data-del]"); if (del && confirm("Delete this document from your vault?")) { await api(`/api/documents/${del.dataset.del}`, { method: "DELETE" }); toast("Deleted"); loaders.docs(); }
  const fx = e.target.closest("[data-fix]");
  if (fx) { try { const r = await api(`/api/documents/${fx.dataset.fix}/fix`, { method: "POST" }); toast(r.issues.length ? "Resized, but check: " + r.issues[0] : `Resized to ${r.size_kb} KB ✓ fits your forms`); loaders.docs(); } catch (err) { toast(err.message); } }
});
$("#quickFile").addEventListener("change", async (e) => {
  const file = e.target.files[0]; if (!file || !QUICK_TYPE) return;
  const fd = new FormData(); fd.append("doc_type", QUICK_TYPE); fd.append("file", file);
  const firstExam = (ME.my_exams || [])[0]; if (firstExam) fd.append("portal", firstExam);
  toast("Uploading and checking…");
  try { const r = await api("/api/documents", { method: "POST", body: fd }); toast(r.issues.length && !/^(admit|confirmation|scorecard)_/.test(QUICK_TYPE) ? `Saved. ⚠️ ${r.issues[0]}` : "Saved ✓"); if (HUB_ID && !$("#tab-exam").classList.contains("hidden")) openExam(HUB_ID, false); else if (!$("#tab-home").classList.contains("hidden")) loadFlow(); else loaders.docs(); } catch (err) { toast(err.message); }
});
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
document.body.appendChild($("#sheetDlg"));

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
  if (ME.prefs && ME.prefs.study_hours && $("#prepHours")) $("#prepHours").value = ME.prefs.study_hours;
  const p = ME;
  const fields = [["name", "Name"], ["dob", "Date of birth", "date"], ["class_level", "Class", "number"], ["board", "Board"], ["stream", "Stream"],
    ["marks_10", "Class 10 %", "number"], ["marks_12", "Class 12 %", "number"], ["marks_pcm", "PCM %", "number"], ["marks_pcb", "PCB %", "number"],
    ["category", "Category"], ["domicile_state", "Domicile state"], ["budget_lakh", "Budget (₹ lakh/yr)", "number"], ["language", "Language (en/hi/mr)"]].concat(ME.parent_features ? [["parent_name", "Parent's name"]] : []);
  $("#profileBody").innerHTML = `<form id="profForm"><div class="grid">${fields.map(([k, l, t]) => `<div><label>${l}</label><input name="${k}" type="${t || "text"}" step="any" value="${esc(p[k] ?? "")}"></div>`).join("")}</div>
    <label>Goals</label><div class="checks">${GOALS.map((g) => `<label><input type="checkbox" name="goals" value="${g}" ${(p.goals || []).includes(g) ? "checked" : ""}> ${g}</label>`).join("")}</div>
    <p class="muted">Scores: ${esc(JSON.stringify(p.scores || {}))} · Aadhaar: ${esc(p.aadhaar || "not added")}${p.parent_link ? ` · <a href="${p.parent_link}" target="_blank">Parent view link</a>` : ""}</p>
    <button class="btn">Save</button></form>`;
  $("#profForm").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = new FormData(e.target), b = {};
    for (const [k, v] of f.entries()) if (k !== "goals" && v !== "") b[k] = ["class_level", "marks_10", "marks_12", "marks_pcm", "marks_pcb", "budget_lakh"].includes(k) ? +v : v;
    b.goals = f.getAll("goals");
    try { ME = await api("/api/me", { method: "PATCH", json: b }); toast("Saved"); } catch (err) { toast(err.message); }
  });
  renderAccount();
  const pl = await api("/api/plans");
  $("#plansCard").classList.toggle("hidden", !pl.enabled);
  if (!pl.enabled) return;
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
  $("#planPill").textContent = ME.payments ? { free: "Free", pro: "Pro", counselling_pro: "Counselling Pro" }[ME.plan] : "Free"; $("#planPill").classList.remove("hidden");
  $("#consentPill").classList.toggle("hidden", ME.consent_status === "granted");
  if (typeof personalise === "function") { personalise(); narrowForStudent(); }
}
async function boot(to) {
  if (resetTok && !TOKEN) { showLanding(); return openAuth("reset"); }
  if (!TOKEN) return route(location.pathname);
  try { await refreshMe(); } catch (e) { localStorage.removeItem("kiteToken"); TOKEN = null; return route(location.pathname); }
  $("#landing").classList.add("hidden"); $("#onboard").classList.add("hidden"); $("#appShell").classList.remove("hidden");
  FLOW = await api("/api/flow").catch(() => null);
  const next = to || sessionStorage.getItem("kiteNext"); sessionStorage.removeItem("kiteNext");
  let p = next || location.pathname;
  if (["/", "/start", "/login"].includes(p)) p = "/home";
  go(p, true);
  route(p);
}

// ---------- home (journey) ----------
const TABMAP = { me: "me", explore: "explore", prep: "prep", apply: "apply", forms: "apply", docs: "docs", documents: "docs", calendar: "calendar", counsel: "counsel" };
const BUCKET = { dream: "🌟 Dream", target: "🎯 Target", safe: "🛟 Safe" };
const ago = (t) => { const d = (Date.now() - new Date(t.replace(" ", "T") + (t.includes("Z") || t.includes("+") ? "" : "Z"))) / 6e4; return d < 1 ? "just now" : d < 60 ? `${Math.round(d)} min ago` : d < 1440 ? `${Math.round(d / 60)} h ago` : `${Math.round(d / 1440)} d ago`; };
function ring(score, label, band) {
  const c = 2 * Math.PI * 34, off = c * (1 - score / 100);
  return `<div class="ring"><svg viewBox="0 0 80 80"><circle cx="40" cy="40" r="34" class="trk"/><circle cx="40" cy="40" r="34" class="val" stroke-dasharray="${c}" stroke-dashoffset="${off}"/></svg>
    <div class="rv"><b>${score}</b><span>/100</span></div></div><div><div class="muted" style="font-weight:600">${label}</div><div class="band">${esc(band)}</div></div>`;
}
function scoreCard(s, label, key, hist) {
  const pts = hist.map((h) => h[key]).filter((v) => v != null);
  const spark = pts.length > 1 ? `<div class="spark mini-spark">${pts.slice(-14).map((v) => `<i style="height:${Math.max(4, v)}%" title="${v}"></i>`).join("")}</div>` : "";
  return `<div class="card score-card"><div class="score-top">${ring(s.score, label, s.band)}</div>${spark}
    <div class="parts">${s.parts.map((p) => `<div class="part" title="${esc(p.tip)}"><div class="pl"><span>${esc(p.name)}</span><span class="muted">${p.points}/${p.max}</span></div><div class="bar"><i style="width:${Math.round(100 * p.points / p.max)}%"></i></div><div class="muted ps">${esc(p.status)}</div></div>`).join("")}</div>
    <div class="action" data-go="${s.tip.tab}"><span class="dot"></span><div><b>Biggest gain: +${s.tip.gain}</b><div class="muted">${esc(s.tip.text)}</div></div><span class="go">Go →</span></div></div>`;
}
async function loadScores() {
  const sc = await api("/api/scores");
  if (!FLOW) FLOW = await api("/api/flow").catch(() => null);
  const reachedPlan = !FLOW || FLOW.class10 || (FLOW.reached || []).includes("plan");
  if (!reachedPlan) sc.prep = null;
  $("#scoresGrid").innerHTML = (sc.prep ? scoreCard(sc.prep, `Prep level${sc.prep.exam_id ? " · " + esc((EXAMS.find((x) => x.id === sc.prep.exam_id) || {}).name || sc.prep.exam_id) : ""}`, "prep", sc.history) : "")
    + scoreCard(sc.readiness, sc.class10 ? "Class 10 readiness" : "Journey readiness", "readiness", sc.history)
    + (reachedPlan ? "" : `<div class="card muted" style="display:flex;align-items:center">Your prep level appears once you've chosen your colleges and made a study plan. One step at a time.</div>`);
}
function renderAutopilot(a) {
  $("#apToggle").checked = !!a.enabled;
  $("#apSub").textContent = a.last_run ? `Last run ${a.last_run.replace("T", " ")} · ${a.enabled ? "runs every day" : "daily runs are off"}` : "Kite checks your whole journey and takes the safe steps for you.";
  $("#apBrief").textContent = a.brief || "";
  $("#apDone").innerHTML = a.done && a.done.length ? a.done.map((d) => `<li>✅ <b>${esc(d.title)}</b><div class="muted">${esc(d.why)}</div></li>`).join("") : `<li class="muted">Nothing new this time. Press Run now after you change something.</li>`;
  $("#apTodo").innerHTML = a.todo.length ? a.todo.slice(0, 4).map((t) => `<div class="action" data-go="${t.tab}"><span class="dot"></span><div><b>${esc(t.title)}</b>${t.auto ? ' <span class="pill">Kite can do this</span>' : ""}<div class="muted">${esc(t.why)}</div></div><span class="go">Go →</span></div>`).join("") : `<p class="muted">You're on track. 🎉</p>`;
}
async function loadMyColleges() {
  const d = await api("/api/saved-colleges");
  $("#myCollegesCount").textContent = d.colleges.length ? `${d.counts.dream} dream · ${d.counts.target} target · ${d.counts.safe} safe` : "";
  const chanceTxt = { safe: "safe at your level", target: "target at your level", reach: "a reach", unlikely: "out of reach for now", holistic: "no rank cut-off", unknown: "no cut-off data" };
  $("#myColleges").innerHTML = d.colleges.length ? `<div class="mc-grid">${["dream", "target", "safe"].map((b) => `<div class="mc-col"><div class="mc-h">${BUCKET[b]}</div>${d.colleges.filter((c) => c.bucket === b).map((c) => `<div class="mc">
      <b>${esc(c.college)}</b><div class="muted">${esc(c.course)} · ${esc(c.city || "")}</div>
      <div class="muted">${c.chance ? "Kite: " + esc(chanceTxt[c.chance] || c.chance) : ""}${c.closing != null ? ` · closed at ${c.metric === "percentile" ? (+c.closing).toFixed(2) + " %ile" : Math.round(c.closing).toLocaleString("en-IN")} (${c.last_year})` : ""}${c.added_by === "kite" ? ' · <span class="pill">added by Autopilot</span>' : ""}</div>
      <div class="row mc-act"><label class="cmp-chk"><input type="checkbox" data-cmp="${c.course_id}" ${CMP.has(c.course_id) ? "checked" : ""}> compare</label><select data-bucket="${c.course_id}">${Object.entries(BUCKET).map(([k, v]) => `<option value="${k}" ${k === c.bucket ? "selected" : ""}>${v}</option>`).join("")}</select><button class="btn ghost" data-unsave="${c.course_id}">Remove</button></div></div>`).join("") || '<p class="muted">None yet</p>'}</div>`).join("")}</div>`
    : `No colleges saved yet. Save them from <a href="/explore/colleges">Colleges for me</a>, or press <b>Run now</b> and Autopilot builds a balanced list once it knows your level.`;
}
async function loadFeed() {
  const f = await api("/api/activity");
  $("#feed").innerHTML = f.items.length ? f.items.map((a) => `<li class="${a.actor === "kite" ? "by-kite" : ""}"><span class="fi">${a.actor === "kite" ? "🧭" : "•"}</span><div>${esc(a.text)}<div class="muted">${a.actor === "kite" ? "Autopilot · " : ""}${ago(a.created_at)}</div></div></li>`).join("") : `<li class="muted">Your progress will show up here.</li>`;
}
$("#apRun").addEventListener("click", async () => {
  const b = $("#apRun"); b.disabled = true; b.textContent = "Working…";
  try { const a = await api("/api/autopilot/run", { method: "POST" }); a.last_run = "just now"; renderAutopilot(a); toast(a.done.length ? `Autopilot did ${a.done.length} thing(s) for you` : "Checked: nothing new to do"); await refreshMe(); loaders.home(true); }
  catch (err) { toast(err.message); } finally { b.disabled = false; b.textContent = "Run now"; }
});
$("#apToggle").addEventListener("change", async (e) => { await api("/api/autopilot/toggle", { method: "POST", json: { on: e.target.checked } }); toast(e.target.checked ? "Autopilot will check your journey every day" : "Daily Autopilot is off"); loadFeed(); });
document.addEventListener("change", async (e) => { const s = e.target.closest("[data-bucket]"); if (s) { await api(`/api/saved-colleges/${s.dataset.bucket}`, { method: "POST", json: { bucket: s.value } }); loadMyColleges(); } });
document.addEventListener("click", async (e) => {
  const u = e.target.closest("[data-unsave]"); if (u) { await api(`/api/saved-colleges/${u.dataset.unsave}`, { method: "DELETE" }); toast("Removed from your list"); loadMyColleges(); }
  const s = e.target.closest("[data-save]");
  if (s) { await api(`/api/saved-colleges/${s.dataset.save}`, { method: "POST", json: { bucket: s.dataset.b } }); SAVED.add(+s.dataset.save); s.outerHTML = '<span class="pill ok">Saved</span>'; toast(`Saved to your list as ${BUCKET[s.dataset.b]}`); }
});
let SAVED = new Set(), ASK = null;
async function loadAsk(data) {
  const d = data || await api("/api/next-question");
  ASK = d.question;
  $("#askCard").classList.toggle("hidden", !ASK);
  if (!ASK) return;
  $("#askProgress").textContent = `Profile ${d.complete}% complete`;
  $("#askQ").textContent = ASK.question; $("#askWhy").textContent = ASK.why;
  const o = ASK.options || [];
  $("#askInput").innerHTML = ASK.type === "choice" ? `<div class="chips big">${o.map(([v, l]) => chip("ask", v, l, "radio")).join("")}</div>`
    : ASK.type === "multi" ? `<div class="chips">${o.map(([v, l]) => chip("ask", v, l)).join("")}</div>`
    : ASK.type === "select" ? `<select name="ask">${o.map(([v, l]) => `<option value="${esc(v)}" ${v === "Maharashtra" ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`
    : `<input name="ask" type="${{ date: "date", number: "number", tel: "tel" }[ASK.type] || "text"}" ${ASK.type === "number" ? 'step="0.01" min="0" max="100" placeholder="e.g. 85"' : ""} ${ASK.type === "tel" ? 'inputmode="tel" placeholder="10-digit mobile"' : ""}>`;
  if (ASK.type === "choice") $$("#askInput input").forEach((i) => i.addEventListener("change", () => $("#askForm").requestSubmit()));
}
$("#askForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target), value = ASK.type === "multi" ? f.getAll("ask") : f.get("ask");
  try { const d = await api("/api/answer", { method: "POST", json: { key: ASK.key, value } }); toast("Saved ✓"); await refreshMe(); loadAsk(d); if (["exams", "marks_12", "branches", "category", "domicile_state"].includes(ASK?.key)) loaders.home(); } catch (err) { toast(err.message); }
});
$("#askSkip").addEventListener("click", async () => { const d = await api("/api/answer", { method: "POST", json: { key: ASK.key, skip: true } }); loadAsk(d); });
loaders.home = async (skipAp) => {
  const j = await api("/api/journey");
  if (!EXAMS.length) EXAMS = await api("/api/exams");
  if (!skipAp) api("/api/autopilot").then(renderAutopilot).catch(() => {});
  loadFlow().then(() => loadTiles()).catch(() => {}); loadPlanB().catch(() => {}); loadScores().catch(() => {}); loadFeed().catch(() => {}); loadAsk().catch(() => {}); loadCheckpoints().catch(() => {});
  $("#myCollegesCard").classList.toggle("hidden", !!j.class10);
  if (!j.class10) loadMyColleges().catch(() => {});
  const h = new Date().getHours();
  $("#helloName").textContent = `${h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"}${ME.name ? ", " + ME.name.split(" ")[0] : ""} 👋`;
  const ten = !!j.class10;
  $("#helloSub").textContent = ten ? `Class ${ME.class_level} · choosing what comes next` : `${ME.stream || ""} · Class ${ME.class_level || "–"} · ${(ME.goals || []).join(", ") || "exploring"}`;
  $("#c10Card").classList.toggle("hidden", !ten);
  if (ten) {
    $("#c10Top").innerHTML = j.top_streams.length && j.top_streams[0].why.length ? `<p>Based on what you told Kite, start by looking at: ${j.top_streams.map((t) => `<span class="pill">${t.icon} ${esc(t.name)}</span>`).join(" ")} <a href="#" data-go="explore">Compare all options →</a></p>` : `<p class="muted">Take the interest quiz in Explore and Kite will suggest streams that fit you.</p>`;
    $("#c10List").innerHTML = j.checklist.map((c) => `<label class="c10 ${c.done ? "done" : ""}" data-c10="${c.id}"><input type="checkbox" ${c.done ? "checked" : ""} ${["know", "stream"].includes(c.id) ? "disabled" : ""}><div><b>${esc(c.title)}</b><div class="muted">${esc(c.why)}</div></div></label>`).join("");
  }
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
document.addEventListener("click", (e) => { const g = e.target.closest("[data-go]"); if (g) { e.preventDefault(); const v = g.dataset.go; v.includes("/") ? route("/" + v, true) : openTab(TABMAP[v] || v); } });

// ---------- explore ----------
let EXPLORE = null;
loaders.explore = async () => {
  const ten = (ME.class_level || 12) <= 10;
  $("#after10Card").classList.toggle("hidden", !ten);
  $("#exTitle").textContent = ten ? "Where each stream leads after Class 12" : "Every option after 12th";
  if (ten) loadAfter10();
  const st = $("#exStream").value || (ten ? "PCM" : "");
  EXPLORE = await api("/api/explore" + (st ? `?stream=${encodeURIComponent(st)}` : ""));
  if (!$("#exStream").options.length) $("#exStream").innerHTML = Object.entries(EXPLORE.streams).map(([k, v]) => `<option value="${k}" ${k === EXPLORE.stream ? "selected" : ""}>${esc(v)}</option>`).join("");
  if (EXPLORE.stream) $("#exStream").value = EXPLORE.stream;
  renderExplore();
};
async function loadAfter10() {
  const d = await api("/api/after10");
  const picks = d.options.filter((o) => o.picked);
  $("#picks10").textContent = picks.length ? `Shortlisted: ${picks.map((p) => p.name).join(", ")}` : "";
  const kinds = { stream: "Streams in Class 11–12", vocational: "Job-ready diplomas", other: "Flexible schooling" };
  $("#after10Body").innerHTML = Object.entries(kinds).map(([k, label]) => `<div class="field-h">${label}</div><div class="grid">` +
    d.options.filter((o) => o.kind === k).map((o, i) => `<div class="opt opt10 ${o.score > 0 && k === "stream" && d.options.indexOf(o) < 2 ? "best" : ""}">
      <h4><span class="ico">${o.icon}</span>${esc(o.name)}</h4>
      <div class="muted">${esc(o.years)} · ${esc(o.subjects.join(", "))}</div>
      ${o.why.length ? `<div class="why">⭐ ${esc(o.why.join("; "))}</div>` : ""}
      <div class="muted"><b>Suits you if:</b> ${esc(o.suits)}</div>
      <div class="tags">${o.leads.slice(0, 5).map((x) => `<span>${esc(x)}</span>`).join("")}</div>
      <div class="muted">ℹ️ ${esc(o.watch)}</div>${o.caution ? `<div class="warn-note">⚠️ ${esc(o.caution)}</div>` : ""}
      <div class="row">${o.picked ? `<button class="btn ghost" data-pick10="${o.id}">✓ Shortlisted</button>` : `<button class="btn secondary" data-pick10="${o.id}">+ Shortlist</button>`}
      ${o.stream ? `<button class="btn ghost" data-leads="${o.stream}">See ${o.paths_after_12} paths after 12th →</button>` : `<button class="btn ghost" data-ask="Tell me about ${esc(o.name)} after Class 10">Ask Kite</button>`}</div></div>`).join("") + "</div>").join("");
}
document.addEventListener("click", async (e) => {
  const p = e.target.closest("[data-pick10]"); if (p) { await api(`/api/after10/pick/${p.dataset.pick10}`, { method: "POST" }); await refreshMe(); loadAfter10(); }
  const l = e.target.closest("[data-leads]"); if (l) { $("#exStream").value = l.dataset.leads; await loaders.explore(); $("#exTitle").scrollIntoView({ behavior: "smooth" }); }
  const c = e.target.closest("[data-c10]"); if (c && e.target.tagName === "INPUT") { await api(`/api/after10/done/${c.dataset.c10}`, { method: "POST" }); await refreshMe(); loaders.home(); }
  if (e.target.id === "quiz10Btn") { $("#quizBtn").click(); $("#quizBox").scrollIntoView({ behavior: "smooth" }); }
});
function renderExplore() {
  const q = ($("#exSearch").value || "").toLowerCase();
  const opts = EXPLORE.options.filter((o) => !q || (o.name + o.field + o.careers.join(" ") + o.where).toLowerCase().includes(q));
  const groups = {};
  opts.forEach((o) => (groups[o.field] = groups[o.field] || []).push(o));
  const best = opts.filter((o) => o.match > 0).slice(0, 3);
  const mine = (ME && ME.stream && !q && !EX_ALL) ? opts.filter((o) => o.match > 0 || o.shortlisted) : opts;
  const rest = opts.length - mine.length;
  const shown = {}; mine.forEach((o) => (shown[o.field] = shown[o.field] || []).push(o));
  $("#exBody").innerHTML = `<p class="muted">${mine.length === opts.length ? `${opts.length} paths` : `<b>${mine.length} paths that fit your goals</b>`}${best.length ? ` · ⭐ best fit: ${best.map((b) => esc(b.name.split(" (")[0])).join(", ")}` : ""}</p>` +
    Object.entries(shown).map(([f, items]) => `<div class="field-h">${esc(f)}</div><div class="grid">${items.map((o) => `<div class="opt">
      <h4>${o.match > 0 ? "⭐ " : ""}${esc(o.name)}</h4><div class="muted">${esc(o.duration)} · ${esc(o.where)}</div>
      <div class="tags">${o.exam_names.map((e) => `<span>${esc(e.name)}</span>`).join("") || "<span>No national entrance test</span>"}</div>
      <div class="muted">Leads to: ${esc(o.careers.slice(0, 4).join(", "))}</div>${o.note ? `<div class="muted">ℹ️ ${esc(o.note)}</div>` : ""}
      <div class="row">${o.shortlisted ? `<button class="btn ghost" data-unshort="${o.id}">✓ Shortlisted</button>` : `<button class="btn secondary" data-short="${o.id}">+ Shortlist</button>`}
      <button class="btn ghost" data-cpath="${o.id}">5-year path</button><button class="btn ghost" data-ask="Tell me about ${esc(o.name.split(" (")[0])} after 12th">Ask Kite</button></div></div>`).join("")}</div>`).join("")
    + (rest > 0 ? `<button class="btn ghost" id="exMore" style="margin-top:12px">Show ${rest} more paths for ${esc(EXPLORE.stream || "this stream")}</button>` : "")
    + (EX_ALL && ME && ME.stream ? `<button class="btn ghost" id="exLess" style="margin-top:12px">Show only paths that fit my goals</button>` : "");
}
let EX_ALL = false;
document.addEventListener("click", (e) => { if (e.target.id === "exMore") { EX_ALL = true; renderExplore(); } if (e.target.id === "exLess") { EX_ALL = false; renderExplore(); } });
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
  EXAMS = EXAMS.length ? EXAMS : await api("/api/exams");
  const nm = (id) => id === "combined" ? "All my exams (one plan)" : esc((EXAMS.find((x) => x.id === id) || {}).name || id);
  $("#prepExam").innerHTML = p.supported.map((id) => `<option value="${id}">${nm(id)}</option>`).join("") || `<option value="">Track an exam first</option>`;
  $("#mockExam").innerHTML = p.mine.map((id) => `<option value="${id}">${nm(id)}</option>`).join("");
  if (p.exam_id) $("#prepExam").value = p.exam_id;
  renderPlan(p.plan);
  const m = p.mocks;
  $("#mockBody").innerHTML = m.tests.length ? `<div class="spark">${m.tests.slice(-12).map((t) => `<i style="height:${t.percent}%" title="${t.taken_on}: ${t.percent}%"></i>`).join("")}</div>
    <p>Latest <b>${m.latest_percent}%</b> · best ${m.best_percent}%${m.trend ? ` · trend <b>${m.trend}</b>` : ""}</p><p class="muted">${esc(m.advice)}</p>` : "<p class='muted'>No mocks logged yet.</p>";
  $("#sylBody").innerHTML = p.syllabus ? Object.entries(p.syllabus.subjects).map(([s, t]) => `<h3>${esc(s)}</h3><div class="muted">${esc(t.join(" · "))}</div>`).join("")
    + `<h3>Free resources</h3><ul>${p.syllabus.resources.map(([n, u]) => `<li><a href="${u}" target="_blank">${esc(n)}</a></li>`).join("")}</ul><p class="muted">${esc(p.syllabus.note)}</p>` : "Pick an exam.";
};
function renderPlan(plan) {
  if (!plan) { $("#prepPlan").innerHTML = "<p class='muted'>No plan yet. Make one above: one plan covers all your exams.</p>"; return; }
  const today = new Date().toISOString().slice(0, 10);
  const se = plan.subject_exams || {};
  $("#prepPlan").innerHTML = (plan.exams && plan.exams.length > 1 ? `<p class="plan-for">📚 One plan for <b>${plan.exams.map((e) => esc((EXAMS.find((x) => x.id === e) || {}).name || e)).join(", ")}</b>. Shared subjects are studied once; Kite times it to your first exam.</p>` : "")
    + (plan.weak && plan.weak.length ? `<p class="plan-for">🎯 More time on <b>${esc(plan.weak.join(", "))}</b> (from your mocks).</p>` : "")
    + `<p><b>${plan.weeks} weeks</b> to ${fmtDate(plan.exam_date)} (${plan.days_left} days) · ${plan.daily.hours_per_day} h/day · ${Math.round((plan.completion || 0) * 100)}% of topics done</p>
    <p class="muted">Daily: ${esc(plan.daily.routine.join(" · "))}. ${esc(plan.daily.weekly)}</p>` +
    plan.plan.map((w) => `<div class="week ${plan.this_week && plan.this_week.week === w.week ? "now" : ""}"><b>Week ${w.week} · ${esc(w.phase)}</b> <span class="muted">from ${fmtDate(w.starts)}${w.mock ? " · mock test" : ""}</span>
      ${w.topics.map((t) => `<label><input type="checkbox" data-topic="${esc(t.topic)}" data-plan="${plan.id}" ${(plan.progress || {})[t.topic] ? "checked" : ""}> ${esc(t.subject)}: ${esc(t.topic)}${t.hours ? ` <span class="muted">(~${t.hours} h)</span>` : ""}${se[t.subject] && se[t.subject].length < (plan.exams || []).length ? ` <span class="pill soft">${esc(se[t.subject].join(", "))}</span>` : ""}</label>`).join("")}</div>`).join("");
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
  try { await api("/api/prep/mock", { method: "POST", json: { exam_id: $("#mockExam").value || $("#prepExam").value, score: +$("#mockScore").value, max_score: +$("#mockMax").value, subject_scores: parseSubj($("#mockSubj").value) } });
    toast("Mock logged 📈"); loaders.prep($("#prepExam").value); } catch (e) { toast(e.message); }
});
// ---------- your level (calibre) ----------
const fmtN = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
const BASIS = { result: ["Real result", "ok"], mocks: ["From your mocks", ""], diagnostic: ["From the basic test", "warn"] };
let CAL = null;
function levelRow(e) {
  if (!e.basis) return `<div class="lvl empty"><div><b>${esc(e.label || e.exam_id)}</b><div class="muted">${esc(e.note || "")}</div></div>
    <button class="btn secondary sm" data-mockfor="${e.exam_id}">Add a mock score</button></div>`;
  const [lab, cls] = BASIS[e.basis] || [e.basis, ""];
  if (e.basis === "result") {
    const r = e.result || {};
    return `<div class="lvl"><div class="lvl-h"><b>${esc(e.label || e.exam_id)}</b><span class="pill ${cls}">${lab}</span></div>
      <div class="lvl-v">${r.score != null ? `${r.score} marks · ` : ""}${r.percentile != null ? `${r.percentile} percentile · ` : ""}${r.rank != null ? `AIR ${fmtN(r.rank)}` : ""}${r.category_rank != null ? ` · category rank ${fmtN(r.category_rank)}` : ""}</div></div>`;
  }
  const max = CAL.models[e.exam_id].max, L = e.low, M = e.mid, H = e.high;
  const pct = (v) => Math.max(0, Math.min(100, (v / max) * 100));
  const rankTxt = (o) => o.category_rank ? `cat. rank ~${fmtN(o.category_rank)}` : o.rank ? `AIR ~${fmtN(o.rank)}` : "";
  return `<div class="lvl"><div class="lvl-h"><b>${esc(e.label)}</b><span class="pill ${cls}">${lab}${e.basis === "mocks" ? ` · ${e.n}` : ""}</span><span class="conf conf-${e.confidence.replace(" ", "-")}">${esc(e.confidence)} estimate</span></div>
    <div class="lvl-bar"><span class="rng" style="left:${pct(L.score)}%;width:${pct(H.score) - pct(L.score)}%"></span><span class="mid" style="left:${pct(M.score)}%"></span></div>
    <div class="lvl-scale muted"><span>0</span><span>${max} marks</span></div>
    <div class="lvl-v">Likely <b>${Math.round(L.score)}–${Math.round(H.score)}</b> marks${M.percentile != null ? ` · ${L.percentile}–${H.percentile} percentile` : ""}${rankTxt(M) ? ` · ${rankTxt(H)} to ${rankTxt(L).replace(/^\D+~/, "")}` : ""}</div>
    <div class="muted">${esc(e.note)}</div></div>`;
}
async function loadLevel() {
  CAL = await api("/api/calibre");
  const examOpts = Object.entries(CAL.models).map(([k, v]) => `<option value="${k}">${esc(v.label)} (out of ${v.max})</option>`).join("");
  $("#levelBox").innerHTML = `<div class="level-card ${CAL.has_signal ? "" : "nosignal"}">
    <div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">Your level</h3>
      <div class="row"><button class="btn ghost sm" id="lvlResult">I have my result</button><button class="btn secondary sm" id="lvlDiag">🧪 10-minute test</button></div></div>
    ${CAL.has_signal ? "" : `<p class="lvl-intro">Kite doesn't know your level yet, so it won't guess. Add <b>one full mock score</b> (best) or take the <b>10-minute basic test</b>, and your matched colleges appear here.</p>`}
    <div class="lvl-list">${CAL.estimates.map(levelRow).join("")}</div>
    <form class="lvl-form hidden" id="lvlMockForm"><div class="grid">
      <div><label>Exam</label><select name="exam_id">${examOpts}</select></div>
      <div><label>Your score in a full mock</label><input name="score" type="number" step="any" required></div>
      <div><label>Out of</label><input name="max_score" type="number" step="any" required></div></div>
      <p class="muted">Use full-length mocks (all subjects, real timing). Kite combines your last 5, newer ones counting more.</p>
      <button class="btn">Save mock</button></form>
    <form class="lvl-form hidden" id="lvlResForm"><div class="grid">
      <div><label>Exam</label><select name="exam_id">${examOpts}</select></div>
      <div><label>Score / marks</label><input name="score" type="number" step="any"></div>
      <div><label>Percentile</label><input name="percentile" type="number" step="any"></div>
      <div><label>All-India rank</label><input name="rank" type="number"></div>
      <div><label>Category rank (if any)</label><input name="category_rank" type="number"></div></div>
      <p class="muted">Copy these exactly from your official scorecard. Real results replace every estimate.</p>
      <button class="btn">Save result</button></form>
  </div>`;
}
function showForm(id, exam) {
  $$(".lvl-form").forEach((f) => f.classList.toggle("hidden", f.id !== id || !f.classList.contains("hidden")));
  const f = $("#" + id); if (exam && f) { f.exam_id.value = exam; if (CAL.models[exam] && f.max_score) f.max_score.value = CAL.models[exam].max; }
}
document.addEventListener("click", (e) => {
  const m = e.target.closest("[data-mockfor]"); if (m) { e.preventDefault(); showForm("lvlMockForm", m.dataset.mockfor); }
  if (e.target.id === "lvlResult") showForm("lvlResForm");
  if (e.target.id === "lvlDiag") startDiagnostic();
  if (e.target.closest("[data-close]")) e.target.closest("dialog").close();
});
document.addEventListener("submit", async (e) => {
  if (!["lvlMockForm", "lvlResForm"].includes(e.target.id)) return;
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target).entries());
  try {
    if (e.target.id === "lvlMockForm") await api("/api/prep/mock", { method: "POST", json: { exam_id: f.exam_id, score: +f.score, max_score: +f.max_score } });
    else await api("/api/results", { method: "POST", json: f });
    toast(e.target.id === "lvlMockForm" ? "Mock saved: matches updated 📈" : "Result saved: matches are now exact 🎯");
    await loadLevel(); await loadColleges();
  } catch (err) { toast(err.message); }
});

// diagnostic
let DIAGQ = null, DIAGA = [], DIAGI = 0;
async function startDiagnostic() {
  DIAGQ = await api("/api/diagnostic"); DIAGA = []; DIAGI = 0;
  $("#diagBody").innerHTML = `<div class="diag-intro"><div class="pill">${{ jee: "Engineering track", neet: "Medical track", clat: "Law & humanities track" }[DIAGQ.track]}</div>
    <h2>10-minute basic test</h2><p class="muted">${DIAGQ.questions.length} questions, easy to tough. No negative marking, and no peeking at the answers. It gives Kite a <b>rough</b> idea of your level; one real mock score is far more accurate.</p>
    <div class="row"><button class="btn ghost" data-close>Later</button><button class="btn" id="diagStart">Start</button></div></div>`;
  $("#diagDlg").showModal();
}
function renderQ() {
  const q = DIAGQ.questions[DIAGI], n = DIAGQ.questions.length;
  $("#diagBody").innerHTML = `<div class="diag-top"><span class="muted">${esc(q.subject)}</span><span class="muted">${DIAGI + 1} / ${n}</span></div>
    <div class="wsteps">${DIAGQ.questions.map((_, i) => `<span class="${i <= DIAGI ? "on" : ""}"></span>`).join("")}</div>
    <h3 class="diag-q">${esc(q.q)}</h3><div class="diag-opts">${q.options.map((o, i) => `<button class="diag-opt ${DIAGA[DIAGI] === i ? "sel" : ""}" data-opt="${i}"><span>${"ABCD"[i]}</span>${esc(o)}</button>`).join("")}</div>
    <div class="row" style="justify-content:space-between;margin-top:14px"><button class="btn ghost" id="diagPrev" ${DIAGI ? "" : "disabled"}>Back</button>
      <button class="btn ghost" id="diagSkip">Skip</button></div>`;
}
document.addEventListener("click", async (e) => {
  if (e.target.id === "diagStart") return renderQ();
  if (e.target.id === "diagPrev") { DIAGI = Math.max(0, DIAGI - 1); return renderQ(); }
  const o = e.target.closest("[data-opt]");
  if (o || e.target.id === "diagSkip") {
    DIAGA[DIAGI] = o ? +o.dataset.opt : null;
    if (o) o.classList.add("sel");
    if (DIAGI < DIAGQ.questions.length - 1) { DIAGI++; setTimeout(renderQ, o ? 180 : 0); return; }
    try {
      const r = await api("/api/diagnostic", { method: "POST", json: { track: DIAGQ.track, answers: DIAGA } });
      $("#diagBody").innerHTML = `<div class="diag-done"><div class="big">${r.correct}<span>/${DIAGQ.questions.length}</span></div>
        <p class="muted">${Object.entries(r.subjects).map(([k, v]) => `${esc(k)} ${v}`).join(" · ")}</p>
        <p>Kite now has a rough idea of your level and has matched colleges to it. <b>Log one full mock</b> to make it much more accurate.</p>
        <details><summary>Check your answers</summary><ol class="diag-rev">${r.review.map((x) => `<li>${esc(x.q)}<br><span class="${x.your === x.answer ? "band-safe" : "band-unlikely"}">${x.your == null ? "skipped" : esc(x.your)}</span>${x.your === x.answer ? "" : ` · answer: <b>${esc(x.answer)}</b>`}</li>`).join("")}</ol></details>
        <div class="row" style="justify-content:flex-end"><button class="btn" data-close>See my colleges</button></div></div>`;
      await loadLevel(); await loadColleges();
    } catch (err) { toast(err.message); }
  }
});

// ---------- colleges directory ----------
const DIR = { page: 1, cat: "", facets: null, cmp: new Map() };
const CAT_ICON = { Overall: "🏆", University: "🎓", College: "📚", Research: "🔬", Engineering: "⚙️", Management: "📈", Pharmacy: "💊", Medical: "🩺",
  Dental: "🦷", Law: "⚖️", Architecture: "📐", Agriculture: "🌾", Innovation: "💡", OPENUNIVERSITY: "🌐", SKILLUNIVERSITY: "🛠️", STATEPUBLICUNIVERSITY: "🏛️" };
loaders.colleges = async () => {
  if (!DIR.facets) {
    DIR.facets = await api("/api/institutes/facets");
    const f = DIR.facets;
    $("#dirStats").textContent = `${f.total.toLocaleString("en-IN")} institutions · ${f.ranked.toLocaleString("en-IN")} ranked · ${f.linked} with Kite cut-offs & fees`;
    $("#dirState").innerHTML = `<option value="">All states</option>` + f.states.map((s) => `<option>${esc(s.state)}</option>`).join("");
    $("#dirCats").innerHTML = `<button class="dcat on" data-cat="">All</button>` + f.categories.map((c) => `<button class="dcat" data-cat="${c.id}">${CAT_ICON[c.id] || ""} ${esc(c.label)}</button>`).join("");
    // open on the student's own field (engineering, medical, law ...), not the whole country's list
    const G2C = { engineering: "Engineering", medicine: "Medical", pharmacy: "Pharmacy", law: "Law", management: "Management", design: "Architecture" };
    const cat = ((ME && ME.goals) || []).map((g) => G2C[g]).find((c) => c && f.categories.some((x) => x.id === c));
    if (cat) { DIR.cat = cat; $$(".dcat").forEach((b) => b.classList.toggle("on", b.dataset.cat === cat)); }
  }
  await dirSearch(true);
};
let dirTimer = null;
async function dirSearch(reset) {
  if (reset) DIR.page = 1;
  const home = $("#dirHome").checked && ME && ME.domicile_state;
  const qs = new URLSearchParams({ q: $("#dirQ").value.trim(), state: home ? ME.domicile_state : $("#dirState").value, category: DIR.cat, ranked: $("#dirRanked").checked ? 1 : 0, page: DIR.page });
  const r = await api("/api/institutes?" + qs);
  const cards = r.results.map(dirCard).join("");
  $("#dirGrid").innerHTML = reset ? cards || `<div class="card muted">No institutions match. Try a shorter name or clear a filter.</div>` : $("#dirGrid").innerHTML + cards;
  $("#dirCount").textContent = `${r.total.toLocaleString("en-IN")} result${r.total === 1 ? "" : "s"}${DIR.cat ? ` in ${DIR.facets.categories.find((c) => c.id === DIR.cat)?.label}` : ""}`;
  $("#dirMore").classList.toggle("hidden", DIR.page * 24 >= r.total);
}
function dirCard(x) {
  const ranks = Object.entries(x.ranks);
  const main = DIR.cat && x.ranks[DIR.cat] != null ? [DIR.cat, x.ranks[DIR.cat]] : ranks.filter(([, v]) => typeof v === "number").sort((a, b) => a[1] - b[1])[0] || ranks[0];
  const badge = main ? `<div class="rk ${typeof main[1] === "number" && main[1] <= 10 ? "top" : ""}"><small>${esc(x.labels[main[0]] || main[0])}</small><b>${typeof main[1] === "number" ? "#" + main[1] : esc(main[1])}</b></div>` : `<div class="rk none"><small>NIRF</small><b>Participated</b></div>`;
  const other = ranks.filter(([k]) => !main || k !== main[0]).slice(0, 4).map(([k, v]) => `<span class="mini">${CAT_ICON[k] || ""} ${esc(x.labels[k] || k)} ${typeof v === "number" ? "#" + v : esc(v)}</span>`).join("");
  const checked = DIR.cmp.has(x.id) ? "checked" : "";
  return `<div class="dcard">${badge}<div class="dc-body"><b class="dc-name">${esc(x.name)}</b><div class="muted">📍 ${esc(x.city || "")}${x.city ? ", " : ""}${esc(x.state || "")}</div>
    <div class="dc-tags">${other}${x.college_id ? '<span class="mini kite">🪁 Kite has cut-offs</span>' : ""}</div></div>
    <label class="dc-cmp"><input type="checkbox" data-cmp="${x.id}" data-name="${esc(x.name)}" ${checked}> Compare</label></div>`;
}
$("#dirQ").addEventListener("input", () => { clearTimeout(dirTimer); dirTimer = setTimeout(() => dirSearch(true).catch((e) => toast(e.message)), 220); });
["dirState", "dirRanked", "dirHome"].forEach((id) => $("#" + id).addEventListener("change", () => dirSearch(true)));
$("#dirMore").addEventListener("click", () => { DIR.page++; dirSearch(false); });
document.addEventListener("click", (e) => {
  const c = e.target.closest(".dcat"); if (!c) return;
  DIR.cat = c.dataset.cat; $$(".dcat").forEach((b) => b.classList.toggle("on", b === c)); dirSearch(true);
});
document.addEventListener("change", (e) => {
  const c = e.target.closest("[data-cmp]"); if (!c) return;
  const id = +c.dataset.cmp;
  if (c.checked) { if (DIR.cmp.size >= 4) { c.checked = false; return toast("Compare up to 4"); } DIR.cmp.set(id, c.dataset.name); } else DIR.cmp.delete(id);
  $("#cmpBar").classList.toggle("hidden", !DIR.cmp.size);
  $("#cmpText").textContent = `${DIR.cmp.size} selected: ${[...DIR.cmp.values()].map((n) => n.split(",")[0]).join(" · ")}`;
});
$("#cmpClear").addEventListener("click", () => { DIR.cmp.clear(); $$("[data-cmp]").forEach((i) => (i.checked = false)); $("#cmpBar").classList.add("hidden"); });
$("#cmpGo").addEventListener("click", async () => {
  if (DIR.cmp.size < 2) return toast("Pick at least 2 to compare");
  const r = await api("/api/institutes/compare?ids=" + [...DIR.cmp.keys()].join(","));
  const I = r.institutes, cats = [...new Set(I.flatMap((x) => Object.keys(x.ranks)))];
  const cell = (v) => (v == null ? '<span class="muted">–</span>' : typeof v === "number" ? `<b>#${v}</b>` : esc(v));
  $("#cmpBody").innerHTML = `<div class="tbl-wrap"><table class="cmp"><thead><tr><th></th>${I.map((x) => `<th>${esc(x.name)}<div class="muted">${esc(x.city)}, ${esc(x.state)}</div></th>`).join("")}</tr></thead><tbody>
    ${cats.map((c) => `<tr><td>${CAT_ICON[c] || ""} ${esc(I.find((x) => x.labels[c])?.labels[c] || c)}</td>${I.map((x) => `<td>${cell(x.ranks[c])}</td>`).join("")}</tr>`).join("")}
    <tr><td>Courses Kite tracks</td>${I.map((x) => `<td>${x.kite && x.kite.length ? x.kite.slice(0, 5).map((k) => `<div>${esc(k.course)}${k.gen_close ? ` <span class="muted">· closed at ${fmtN(k.gen_close)}</span>` : ""}</div>`).join("") : '<span class="muted">Not yet</span>'}</td>`).join("")}</tr>
    <tr><td>Fee / year</td>${I.map((x) => { const f = (x.kite || []).find((k) => k.fee_lakh_per_year); return `<td>${f ? (f.fee_lakh_per_year < 0.1 ? "₹" + Math.round(f.fee_lakh_per_year * 1e5).toLocaleString("en-IN") : "₹" + f.fee_lakh_per_year + " lakh") : '<span class="muted">–</span>'}</td>`; }).join("")}</tr>
    </tbody></table></div><p class="muted">Ranks: NIRF 2025, Ministry of Education. Bands like 101–150 are NIRF rank bands. Cut-offs: latest General-category closing rank Kite has.</p>`;
  $("#cmpDlg").showModal();
});

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
boot();


// ---------- rank predictor (landing + prep) ----------
document.addEventListener("click", async (e) => {
  const go = e.target.closest(".p-go"); if (!go) return;
  const box = go.closest(".predictor"), out = box.querySelector(".p-out");
  const exam = box.querySelector(".p-exam").value, marks = box.querySelector(".p-marks").value, cat = box.querySelector(".p-cat").value;
  if (marks === "") return toast("Type your marks first");
  out.innerHTML = '<p class="muted">Checking last year\'s cut-offs…</p>';
  try {
    const p = await api(`/api/predict?exam=${exam}&marks=${encodeURIComponent(marks)}&category=${encodeURIComponent(cat)}`);
    const e1 = p.estimate, lo = p.range.low, hi = p.range.high;
    const main = e1.percentile != null ? `<b>${e1.percentile.toFixed(2)}</b> percentile${e1.rank ? ` · about rank <b>${fmtN(e1.rank)}</b>` : ""}` : `rank about <b>${fmtN(e1.rank)}</b>${e1.category_rank ? ` · ${esc(cat)} rank about <b>${fmtN(e1.category_rank)}</b>` : ""}`;
    const rng = e1.percentile != null ? `${lo.percentile.toFixed(1)}–${hi.percentile.toFixed(1)} percentile` : `rank ${fmtN(Math.min(lo.rank, hi.rank))}–${fmtN(Math.max(lo.rank, hi.rank))}`;
    out.innerHTML = `<div class="pred-res"><div class="pred-big">${main}</div><div class="muted">Likely range if the paper is a little easier or harder: ${rng}</div>
      <div class="pred-stats"><div><b>${p.colleges_reached}</b><span>colleges</span></div><div><b>${p.courses_reached}</b><span>courses</span></div><div><b>${p.courses_with_data}</b><span>courses with data</span></div></div>
      <p class="muted" style="margin:4px 0">would have been within reach in the last ${p.goal ? esc(p.goal) + " " : ""}counselling${p.home_state ? ` (home-state seats for ${esc(p.home_state)})` : ""}. Top ones by NIRF rank:</p>
      ${p.top_colleges.length ? `<ul class="list">${p.top_colleges.map((c) => `<li><b>${esc(c.college)}</b> <span class="muted">· ${esc(c.course)} · closed at ${c.metric === "percentile" ? (+c.closing).toFixed(2) + " %ile" : fmtN(c.closing)} (${c.year}, R${c.round}) <a href="${esc(c.source)}" target="_blank">source</a></span></li>`).join("")}</ul>` : '<p class="muted">None of the colleges in Kite\'s data closed at this level last year. Keep improving; more colleges admit through state and private counselling.</p>'}
      <p class="muted" style="font-size:12.5px">${esc(p.note)}</p>${TOKEN ? "" : '<button class="btn" data-start>Get my full college list →</button>'}</div>`;
  } catch (err) { out.innerHTML = `<p class="muted">${esc(err.message)}</p>`; }
});

// ---------- study timer ----------
const TIMER = { len: 25 * 60, left: 25 * 60, started: null, iv: null };
const tface = () => { const s = Math.max(0, TIMER.left); $("#timerFace").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`; };
function tick() {
  TIMER.left = TIMER.len - Math.floor((Date.now() - TIMER.started) / 1000); tface();
  if (TIMER.left <= 0) { stopTimer(true); try { new Audio("data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=").play(); } catch (e) {} }
}
async function stopTimer(done) {
  clearInterval(TIMER.iv); TIMER.iv = null;
  const mins = Math.round((Date.now() - TIMER.started) / 60000);
  TIMER.left = TIMER.len; tface(); $("#timerStart").disabled = false; $("#timerStop").disabled = true; $("#timerFace").classList.remove("on");
  if (mins >= 1) { renderStudy(await api("/api/study/session", { method: "POST", json: { minutes: mins, subject: $("#timerSubject").value } })); toast(done ? `Session done: ${mins} min saved 🎉` : `${mins} min saved`); }
  else toast("Less than a minute, so nothing saved");
}
document.addEventListener("click", (e) => {
  const p = e.target.closest("[data-preset]"); if (p && !TIMER.iv) { TIMER.len = TIMER.left = +p.dataset.preset * 60; tface(); }
});
$("#timerStart").addEventListener("click", () => { TIMER.started = Date.now(); TIMER.iv = setInterval(tick, 1000); $("#timerStart").disabled = true; $("#timerStop").disabled = false; $("#timerFace").classList.add("on"); });
$("#timerStop").addEventListener("click", () => stopTimer(false));
function renderStudy(st) {
  $("#streak").innerHTML = st.streak ? `🔥 ${st.streak}-day streak` : `<span class="muted">Start a streak today</span>`;
  $("#todayTxt").textContent = `${st.today} / ${st.goal} min`;
  $("#todayBar").style.width = Math.min(100, Math.round(100 * st.today / st.goal)) + "%";
  const mx = Math.max(60, ...st.last14.map((d) => d.minutes));
  $("#studySpark").innerHTML = st.last14.map((d) => `<i style="height:${Math.max(4, Math.round(100 * d.minutes / mx))}%" title="${d.day}: ${d.minutes} min"></i>`).join("");
  $("#studyWeek").textContent = st.week_total ? `This week: ${Math.round(st.week_total / 6) / 10} h (${st.week_avg_hours} h a day)${st.by_subject.length ? " · " + st.by_subject.slice(0, 3).map((x) => `${x.subject} ${Math.round(x.m / 6) / 10} h`).join(", ") : ""}` : "Use the timer when you study. Logged hours raise your prep level.";
}
const _prepLoader = loaders.prep;
loaders.prep = async (...a) => { api("/api/study").then(renderStudy).catch(() => {}); return _prepLoader(...a); };

// ---------- compare ----------
const CMP = new Set();
document.addEventListener("change", (e) => {
  const c = e.target.closest("[data-cmp]"); if (!c) return;
  const id = +c.dataset.cmp;
  if (c.checked) { if (CMP.size >= 4) { c.checked = false; return toast("Compare up to 4 at a time"); } CMP.add(id); } else CMP.delete(id);
  $("#cmpBtn").disabled = CMP.size < 2; $("#cmpBtn").textContent = `Compare (${CMP.size})`;
});
$("#cmpBtn").addEventListener("click", async () => {
  const d = await api(`/api/compare?ids=${[...CMP].join(",")}`);
  const cs = d.courses, chanceTxt = { safe: "Safe", target: "Target", reach: "Reach", unlikely: "Out of reach", holistic: "No rank cut-off", unknown: "No data" };
  const cut = (c, i) => { const x = c.cutoffs[i]; return x ? `${c.metric === "percentile" ? (+x.closing).toFixed(2) + " %ile" : fmtN(x.closing)} <span class="muted">(${x.year}, R${x.round}${x.quota !== "AI" ? ", " + x.quota : ""})</span>` : "–"; };
  const rows = [["Course", (c) => esc(c.course)], ["Location", (c) => esc([c.city, c.state].filter(Boolean).join(", "))], ["Type", (c) => esc(c.type || "–")],
    ["NIRF rank", (c) => c.nirf_rank || "–"], ["Admission through", (c) => `${esc(c.exam)} · ${esc(c.route || "")}`],
    [`Latest closing (${esc(cs[0]?.category || "GEN")})`, (c) => cut(c, 0)], ["Year before", (c) => cut(c, 1)],
    ["Your chance", (c) => c.chance ? `<span class="band-${c.chance}">${chanceTxt[c.chance] || c.chance}</span>` : "–"],
    ["Fee per year", (c) => (c.fee_lakh_per_year != null ? `₹${c.fee_lakh_per_year} lakh` : "–")], ["Website", (c) => (c.website ? `<a href="${esc(c.website)}" target="_blank">Open ↗</a>` : "–")]];
  $("#cmpBody").innerHTML = `<div class="tbl-wrap"><table class="cmp"><thead><tr><th></th>${cs.map((c) => `<th>${esc(c.college)}</th>`).join("")}</tr></thead><tbody>${rows.map(([l, f]) => `<tr><td class="muted">${l}</td>${cs.map((c) => `<td>${f(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    <p class="muted" style="font-size:12.5px">Cut-offs are the most lenient quota you could use (all-India, other-state, or home-state where it's yours), from the official results each links to. Chance is an estimate, never a guarantee.</p>`;
  $("#cmpDlg").showModal();
});
$("#cmpClose").addEventListener("click", () => $("#cmpDlg").close());

// ---------- loan calculator ----------
function calcLoan() {
  const v = (id) => Math.max(0, +$("#" + id).value || 0);
  const years = Math.max(1, v("lnYears")), total = (v("lnFee") + v("lnLiving") - v("lnSchol")) * years;
  const principal = Math.max(0, total - v("lnOwn"));
  const r = v("lnRate") / 100, n = Math.max(1, v("lnTenure")) * 12, mr = r / 12;
  // each year's disbursal accrues simple interest until repayment starts (end of course + moratorium)
  const perYear = principal / years; let accrued = 0;
  for (let y = 0; y < years; y++) accrued += perYear * r * ((years - y) + v("lnMora") / 12);
  const P = principal + accrued, emi = mr ? (P * mr * Math.pow(1 + mr, n)) / (Math.pow(1 + mr, n) - 1) : P / n;
  const paid = emi * n, inr = (x) => "₹" + fmtN(x);
  $("#loanOut").innerHTML = `<div><span class="muted">Full cost of the course</span><b>${inr(total)}</b></div><div><span class="muted">Loan needed</span><b>${inr(principal)}</b></div>
    <div><span class="muted">Interest during study + moratorium</span><b>${inr(accrued)}</b></div><div class="hl"><span>Monthly EMI</span><b>${inr(emi)}</b></div>
    <div><span class="muted">Total you repay</span><b>${inr(paid)}</b></div><div><span class="muted">Total interest</span><b>${inr(paid - principal)}</b></div>`;
}
$$("#loanCard input").forEach((i) => i.addEventListener("input", calcLoan)); calcLoan();

// ---------- saved data (Me tab) ----------
async function loadMyData() {
  const d = await api("/api/me/data");
  $("#dataSub").innerHTML = d.has_login
    ? `Everything below is saved to your Kite account (<b>${esc(d.login)}</b>) in Kite's database. Log in with it on any phone or laptop and it all comes back.${d.last_update ? ` Last change: ${ago(d.last_update)}.` : ""}`
    : `Saved on this device only for now. <b>Add an email or mobile and password above</b> so you can log in anywhere and never lose it.`;
  if (!d.live) $("#dataSub").innerHTML += `<div class="warn-note" style="margin-top:8px">🧪 This is a <b>test copy</b> running on this computer (${esc(location.host)}). Real students' data lives in the database on your live site's server, backed up every day.</div>`;
  $("#dataGrid").innerHTML = Object.entries(d.counts).map(([k, v]) => `<div class="${v ? "" : "zero"}"><b>${v}</b><span>${esc(k)}</span></div>`).join("");
}
$("#exportBtn").addEventListener("click", async () => {
  const r = await api("/api/me/export"); const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "kite-my-data.json"; a.click();
});
const _profileLoader = loaders.profile;
loaders.profile = async (...a) => { loadMyData().catch(() => {}); return _profileLoader ? _profileLoader(...a) : undefined; };

// ---------- exam page: everything about one exam, in one place ----------
let HUB = null, HUB_ID = null;
const STEP_ACTION = {
  form: (h) => `<a class="btn sm" href="${esc(h.exam.official_url)}" target="_blank" rel="noopener">Open official form ↗</a><button class="btn secondary sm" data-sheet="${h.exam.id}">Copy my answers</button><button class="btn ghost sm" data-prog="form_started">I've started the form</button>`,
  submit: (h) => `<input id="hubAppNo" placeholder="Application number" value="${esc((h.application || {}).application_no || "")}" style="max-width:200px"><button class="btn sm" data-prog="submitted">I've paid and submitted</button><button class="btn ghost sm" data-up="confirmation_${h.exam.id}">Upload confirmation page</button>`,
  admit: (h) => `<a class="btn sm" href="${esc(h.admit_card.download_from)}" target="_blank" rel="noopener">Get admit card from official site ↗</a><button class="btn secondary sm" data-up="admit_${h.exam.id}">Upload it to Kite</button><button class="btn ghost sm" data-prog="admit_card">I've downloaded it</button>`,
  exam: () => `<button class="btn sm" data-prog="appeared">I wrote the exam</button><a class="btn ghost sm" href="/prep">Last-minute prep</a>`,
  result: (h) => `<input id="hubRank" type="number" placeholder="Your rank" style="max-width:140px"><input id="hubPct" type="number" step="any" placeholder="or percentile / score" style="max-width:170px"><button class="btn sm" data-prog="result">Save my result</button><button class="btn ghost sm" data-up="scorecard_${h.exam.id}">Upload scorecard</button>`,
  counselling: (h) => `<a class="btn sm" href="/counselling">Build my choice list</a><button class="btn secondary sm" data-expert="choice_list" data-msg="Please review my ${esc(h.exam.name)} counselling choice list.">🙋 Get it reviewed by a counsellor</button><button class="btn ghost sm" data-prog="offer">I got a seat offer</button>`,
};
async function openExam(id, push = true) {
  HUB_ID = id;
  $$(".tab").forEach((t) => t.classList.add("hidden"));
  $("#tab-exam").classList.remove("hidden");
  $$("#tabs [data-tab], .me-dd [data-tab], .dd").forEach((b) => b.classList.remove("active"));
  if (push) go(`/exam/${id}`);
  window.scrollTo(0, 0);
  try { HUB = await api(`/api/exam-hub/${id}`); } catch (e) { $("#examHub").innerHTML = `<div class="card"><p>${esc(e.message)}</p><a href="/dates">See all exams →</a></div>`; return; }
  renderHub();
}
function renderHub() {
  const h = HUB, e = h.exam, el = h.eligibility || {};
  document.title = `${e.name} · Kite`;
  const elig = { eligible: ["ok", "You're eligible"], eligible_with_conditions: ["warn", "Eligible, with conditions"], likely: ["warn", "Likely eligible"], unknown: ["", "Add your details to check"], not_eligible: ["bad", "Not eligible"] }[el.status] || ["", ""];
  const nx = h.next;
  const steps = h.steps.map((s) => `<div class="hs ${s.done ? "done" : ""} ${s.id === h.current_step && h.tracked ? "cur" : ""}"><span class="dot">${s.done ? "✓" : ""}</span><b>${esc(s.label)}</b>
    <small>${s.event ? fmtDate(s.event.end_date && s.event.state === "now" ? s.event.end_date : s.event.date) + (s.event.confirmed ? "" : " · expected") : "date not out yet"}</small></div>`).join("");
  const cur = h.steps.find((s) => s.id === h.current_step);
  const ac = h.admit_card;
  $("#examHub").innerHTML = `
    <div class="card hub-hero">
      <a href="/dates" class="muted plain">← All exams</a>
      <div class="hub-top"><div><h1 style="margin:6px 0 4px">${esc(e.name)}</h1><div class="muted">${esc(e.body || "")}${e.fee ? ` · Fee: ${esc(e.fee)}` : ""}</div>
        <div class="row" style="margin:10px 0 0"><span class="pill ${elig[0]}">${elig[1]}</span>${h.tracked ? '<span class="pill ok">Tracking · reminders on</span>' : `<button class="btn sm" data-add="${e.id}">+ Track this exam</button>`}
        <a class="btn ghost sm" href="${esc(e.official_url)}" target="_blank" rel="noopener">Official website ↗</a></div></div>
        ${nx ? `<div class="hub-next"><span class="muted">${nx.state === "now" ? "Open now · closes in" : "Next"}</span><b>${Math.max(0, nx.days)}</b><span>days</span><small>${esc(nx.title)}${nx.confirmed ? "" : " (expected)"}</small></div>` : ""}</div>
    </div>
    <div class="card"><h2>Your progress</h2><div class="hub-steps">${steps}</div>
      ${h.tracked && cur ? `<div class="hub-now"><b>Now: ${esc(cur.label)}</b>${cur.event ? ` <span class="muted">· ${esc(cur.event.title)} ${cur.event.state === "past" ? "(passed)" : `in ${Math.max(0, cur.event.days)} days`}</span>` : ""}<div class="row" style="margin:10px 0 0">${STEP_ACTION[cur.id](h)}</div></div>`
        : h.tracked ? `<p class="ok-txt">🎉 All steps done.</p>` : `<p class="muted">Track this exam and Kite will walk you through each step with reminders.</p>`}
      ${h.application && h.application.application_no ? `<p class="muted" style="margin-bottom:0">Application number: <b>${esc(h.application.application_no)}</b></p>` : ""}</div>
    <div class="grid hub-grid">
      <div class="card"><h2>📅 All dates</h2><ul class="timeline">${h.events.map((ev) => `<li class="${ev.state}"><span class="date">${fmtDate(ev.date)}${ev.end_date ? " – " + fmtDate(ev.end_date) : ""}</span>
        <div>${esc(ev.title)} ${ev.confirmed ? '<span class="pill ok">confirmed</span>' : '<span class="pill warn">expected</span>'}${ev.state === "now" ? ' <span class="pill">open now</span>' : ""}<div class="muted"><a href="${esc(ev.source_url)}" target="_blank">official source</a></div></div></li>`).join("") || '<li class="muted">No dates in Kite yet. Check the official website.</li>'}</ul></div>
      <div>
        ${h.form ? `<div class="card"><h2>📝 Your form</h2><div class="fc-head"><div class="muted">${h.form.missing.length ? "Missing: " + h.form.missing.map((m) => esc(m.label)).join(", ") : "All usual details saved"}</div><div class="fc-pct"><b>${h.form.percent}%</b><span>ready</span></div></div>
          <div class="form-card" style="border:0;padding:0;margin:0"><div class="bar"><i style="width:${h.form.percent}%"></i></div></div>
          <div class="fc-row">${h.form.documents.map((d) => `<a href="/documents" class="doc-chip s-${d.status}">${d.status === "ready" ? "✅" : "⬜"} ${esc(d.label)}</a>`).join(" ")}</div>
          <div class="row" style="margin:10px 0 0"><a class="btn sm" href="${esc(e.official_url)}" target="_blank" rel="noopener">Open official form ↗</a><button class="btn secondary sm" data-sheet="${e.id}">Copy my answers</button><a class="btn ghost sm" href="/forms">Auto-fill with the extension</a></div></div>` : ""}
        <div class="card"><h2>🎫 Admit card</h2>
          <p>${ac.event ? `${ac.event.state === "past" ? "Released" : "Expected"} on <b>${fmtDate(ac.event.date)}</b>${ac.event.confirmed ? "" : " (expected date)"}.` : "The release date isn't announced yet."} Download it from the official site after logging in with your application number.</p>
          ${ac.uploaded ? `<p class="ok-txt">✓ Saved in Kite: ${esc(ac.uploaded.filename || "admit card")}</p><button class="btn ghost sm" data-dl="${ac.uploaded.id}" data-name="${esc(ac.uploaded.filename || "admit-card.pdf")}">Download my copy</button>` : ""}
          <div class="row" style="margin:8px 0 0"><a class="btn sm" href="${esc(ac.download_from)}" target="_blank" rel="noopener">Official site ↗</a><button class="btn secondary sm" data-up="admit_${e.id}">${ac.uploaded ? "Replace" : "Upload"} admit card</button></div>
          <p class="muted" style="font-size:12.5px;margin-bottom:0">Kite reminds you when it's out, and keeps a copy so you have it on exam day. Kite never stores your portal password.</p></div>
        <div class="card"><h2>📚 Preparation</h2>
          <div class="facts"><div><span class="muted">Study plan</span><b>${h.prep.plan ? Math.round(100 * (h.prep.completion || 0)) + "% done" : "Not yet"}</b></div><div><span class="muted">Mocks logged</span><b>${h.prep.mocks}</b></div>
          <div><span class="muted">Latest mock</span><b>${h.prep.latest_percent != null ? h.prep.latest_percent + "%" : "–"}</b></div>
          ${h.prediction ? `<div><span class="muted">Likely rank now</span><b>${h.prediction.estimate.percentile != null ? h.prediction.estimate.percentile.toFixed(1) + " %ile" : "~" + Math.round(h.prediction.estimate.rank).toLocaleString("en-IN")}</b></div><div><span class="muted">Colleges in reach</span><b>${h.prediction.colleges_reached}</b></div>` : ""}</div>
          <div class="row" style="margin:6px 0 0"><a class="btn secondary sm" href="/prep">${h.prep.plan ? "Open study plan" : "Make a study plan"}</a></div></div>
      </div>
    </div>
    <div class="grid hub-grid">
      <div class="card"><h2>✅ Eligibility</h2><p>${esc(e.eligibility_summary || "")}</p>${(el.reasons || []).length ? `<ul>${el.reasons.map((r) => `<li class="muted">${esc(r)}</li>`).join("")}</ul>` : ""}
        <h3>Documents the form asks for</h3><div class="fc-row">${h.documents_asked.map((d) => `<span class="doc-chip">${esc(d)}</span>`).join(" ")}</div></div>
      <div class="card"><h2>🎯 After the exam</h2><p>${h.colleges ? `<b>${h.colleges}</b> colleges in Kite admit through ${esc(e.name)}` : "Admission is through each institute's own process"}${h.routes.length ? ` (counselling: ${h.routes.map(esc).join(", ")})` : ""}.</p>
        <div class="row"><a class="btn secondary sm" href="/colleges">Colleges for me</a><a class="btn ghost sm" href="/counselling">Counselling</a></div>
        ${h.notices.length ? `<h3>Latest notices</h3><ul class="list">${h.notices.map((n) => `<li><a href="${esc(n.url)}" target="_blank">${esc(n.title)}</a></li>`).join("")}</ul>` : ""}</div>
    </div>`;
}
document.addEventListener("click", async (e) => {
  const p = e.target.closest("[data-prog]"); if (!p || !HUB) return;
  const body = { status: p.dataset.prog };
  if (p.dataset.prog === "submitted") { body.application_no = ($("#hubAppNo") || {}).value || ""; body.fee_paid = true; }
  if (p.dataset.prog === "result") {
    const rk = ($("#hubRank") || {}).value, pc = ($("#hubPct") || {}).value;
    if (rk) body.rank = rk;
    if (pc) body[HUB.exam.id === "mht-cet" || HUB.exam.id === "jee-main" ? "percentile" : "score"] = pc;
  }
  try { HUB = await api(`/api/exam-hub/${HUB.exam.id}/progress`, { method: "POST", json: body }); renderHub(); toast("Progress saved ✓"); } catch (err) { toast(err.message); }
});

// ---------- sub-sections: each page is split into short sections instead of one long scroll ----------
const SUBS = {
  home: [{ id: "today", label: "Today", has: ["#dash", "#helloName"] },
    { id: "progress", label: "My progress", has: ["#scoresGrid", "#feed", "#stepper", "#actions", "#c10Card"] },
    { id: "lists", label: "My lists", has: ["#homeShortlist", "#myCollegesCard"] }],
  explore: [{ id: "careers", label: "Careers and streams", has: ["#after10Card", "#exBody"] },
    { id: "route", label: "My route", has: ["#planBody"] },
    { id: "colleges", label: "Colleges for me", has: ["#fitCard"], only: 11 },
    { id: "money", label: "Scholarships and fees", has: ["#scholBody", "#loanCard"] }],
  prep: [{ id: "plan", label: "Study plan", has: ["#prepPlan", "#sylBody"] }, { id: "mocks", label: "Mock tests", has: ["#mockBody"] },
    { id: "tools", label: "Timer and predictor", has: [".prep-top"] }],
  apply: [{ id: "forms", label: "My forms", has: ["#formCards"] }, { id: "details", label: "Form details", has: ["#detailsCard"] },
    { id: "autofill", label: "Auto-fill", has: ["#extCard"] }, { id: "guides", label: "Guides", has: ["#guideBody"] }, { id: "tracker", label: "Tracker", has: ["#appBody"] }],
  calendar: [{ id: "dates", label: "Upcoming dates", has: ["#calBody"] }, { id: "exams", label: "My exams", has: ["#myExams"] }, { id: "reminders", label: "Reminders", has: ["#remBody"] }],
  counsel: [{ id: "modeller", label: "Choice list", has: ["#cBody"] }, { id: "expert", label: "Ask a counsellor", has: ["#ticketBody"] }],
  chat: [{ id: "ask", label: "🪁 Ask Kite", has: [".chat-wrap"] }, { id: "expert", label: "🙋 Talk to an expert", has: ["#expertDesk"] }],
  me: [{ id: "profile", label: "My profile", has: ["#profileBody"] }, { id: "account", label: "Account and data", has: ["#accountCard", "#dataCard", "#plansCard"] }],
};
const CUR_SUB = {};
function restructureHome() {
  const sec = $("#tab-home"); if (!sec || $("#dash")) return;
  const dash = document.createElement("div"); dash.className = "dash"; dash.id = "dash";
  dash.innerHTML = '<div class="flow-col"><div class="card planb hidden" id="planBCard"></div><div class="card flow-card" id="flowCard"><p class="muted">Loading your steps…</p></div></div><div class="side-col" id="sideCol"></div>';
  sec.querySelector(".hello").after(dash);
  ["#dashTiles", "#askCard", "#hilCard", "#apCard"].forEach((s) => $(s) && $("#sideCol").appendChild($(s)));
}
function buildSubs() {
  restructureHome();
  for (const [tab, subs] of Object.entries(SUBS)) {
    const sec = $(`#tab-${tab}`); if (!sec) continue;
    const kids = [...sec.children].filter((k) => !k.classList.contains("subnav") && k.tagName !== "DIALOG" && k.tagName !== "INPUT");
    kids.forEach((k) => {
      const hit = subs.find((sb) => sb.has.some((sel) => k.matches(sel) || k.querySelector(sel)));
      k.dataset.subOf = hit ? hit.id : subs[subs.length - 1].id;  // anything unlisted goes with the last section
    });
    const nav = document.createElement("div"); nav.className = "subnav";
    nav.innerHTML = subs.map((sb) => `<a href="${ROUTES[tab]}${sb === subs[0] ? "" : "/" + sb.id}" data-subnav="${sb.id}" ${sb.only ? `data-only="${sb.only}"` : ""}>${esc(sb.label)}</a>`).join("");
    sec.prepend(nav);
  }
}
function showSub(tab, want) {
  const subs = SUBS[tab]; if (!subs) return null;
  const ok = (sb) => !sb.only || (ME && (ME.class_level || 12) >= sb.only);
  const pick = subs.find((sb) => sb.id === want && ok(sb)) || subs.find(ok);
  CUR_SUB[tab] = pick.id;
  const sec = $(`#tab-${tab}`);
  [...sec.children].forEach((k) => { if (k.dataset.subOf) k.classList.toggle("sub-hidden", k.dataset.subOf !== pick.id); });
  $$(".subnav a", sec).forEach((a) => a.classList.toggle("on", a.dataset.subnav === pick.id));
  return pick.id;
}
buildSubs();

// ---------- menus ----------
function closeMenus() { $$(".dd").forEach((d) => d.classList.remove("open")); $("#tabs").classList.remove("open"); }
document.addEventListener("click", (e) => {
  const b = e.target.closest(".dd-btn");
  if (b) { const d = b.closest(".dd"), was = d.classList.contains("open"); closeMenus(); if (was) return; d.classList.add("open"); if (window.innerWidth < 900 && d.closest("#tabs")) $("#tabs").classList.add("open"); return; }
  if (e.target.closest("#burger")) { const o = !$("#tabs").classList.contains("open"); closeMenus(); $("#tabs").classList.toggle("open", o); return; }
  if (!e.target.closest(".dd-menu")) closeMenus();
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenus(); });

// ---------- show each student only what fits them ----------
function personalise() {
  if (!ME) return;
  const cl = ME.class_level || 12;
  $$("[data-only]").forEach((el) => el.classList.toggle("hidden", cl < +el.dataset.only));
  $("#avatarBtn").textContent = (ME.name || "K").trim()[0].toUpperCase();
  $("#mCareers").textContent = cl <= 10 ? "Streams after Class 10" : `Careers for ${ME.stream || "you"}`;
  api("/api/flow").then((f) => { FLOW = f; gateMenus(); }).catch(() => {});
}

// ---------- dashboard: the numbers that matter, at a glance ----------
async function loadTiles() {
  let [d, sc, vault, forms] = await Promise.all([api("/api/dashboard"), api("/api/scores").catch(() => null),
    api("/api/vault").catch(() => null), api("/api/forms").catch(() => null)]);
  const ten = (ME.class_level || 12) <= 10;
  const R = new Set((FLOW && FLOW.reached) || []), has = (x) => ten || R.has(x);
  if (!ten && !has("colleges") && !d.next) { $("#dashTiles").innerHTML = ""; return; }
  if (sc && sc.prep && !has("plan")) sc.prep = null;  // no prep level while the student is still choosing courses, exams and colleges
  if (!has("documents")) vault = null;
  if (!has("forms")) forms = null;
  if (!has("colleges") || !d.saved_colleges) d.saved_colleges = null;
  const t = [];
  if (d.next) t.push({ big: d.next.days <= 0 ? "Today" : d.next.days, unit: d.next.days > 0 ? "days" : "", label: d.next.title, sub: d.next.exam + (d.next.confirmed ? "" : " · expected"), href: `/exam/${d.next.exam_id}`, hot: d.next.days <= 14 });

  if (sc && sc.prep) t.push({ big: sc.prep.score, unit: "/100", label: "Prep level", sub: sc.prep.band, href: "/home/progress" });
  if (sc && (ten || has("plan"))) t.push({ big: sc.readiness.score, unit: "/100", label: ten ? "Class 10 readiness" : "Journey readiness", sub: sc.readiness.band, href: "/home/progress" });
  if (vault) t.push({ big: `${vault.summary.mandatory_ready}/${vault.summary.mandatory_total}`, label: "Documents ready", sub: vault.summary.urgent ? `${vault.summary.urgent} urgent` : "Mandatory ones", href: "/documents", hot: vault.summary.urgent > 0 });
  if (!ten && forms && forms.forms.length) { const f = forms.forms[0]; t.push({ big: f.percent + "%", label: `${f.exam} form ready`, sub: f.deadline ? `closes in ${f.deadline.days} days` : "", href: "/forms" }); }
  if (!ten && d.saved_colleges) t.push({ big: d.saved_colleges, label: "Colleges in my list", sub: `${d.exams} exam(s) tracked`, href: "/home/lists" });
  $("#dashTiles").innerHTML = t.map((x) => `<a class="tile ${x.hot ? "hot" : ""}" href="${x.href}"><div class="tv"><b>${esc(String(x.big))}</b>${x.unit ? `<span>${x.unit}</span>` : ""}</div><div class="tl">${esc(x.label)}</div>${x.sub ? `<div class="ts">${esc(x.sub)}</div>` : ""}</a>`).join("");
}

// ---------- relevant exams for this student (goals + class) ----------
let _REL = null;
async function relevantExams() {
  if (_REL && _REL.key === JSON.stringify([ME.goals, ME.class_level])) return _REL.set;
  const meta = WMETA || (WMETA = await api("/api/onboarding").catch(() => ({ goal_exams: {} })));
  const goals = (ME.goals && ME.goals.length) ? ME.goals : (STREAM_GOALS[ME.stream] || []);
  const set = new Set();
  goals.forEach((g) => (meta.goal_exams[g] || []).forEach((e) => set.add(e.id)));
  if ((ME.class_level || 12) <= 10) ["nsejs", "ioqm", "ap-polycet", "ts-polycet", "jeecup", "dcece", "mh-poly"].forEach((e) => set.add(e));
  _REL = { key: JSON.stringify([ME.goals, ME.class_level]), set };
  return set;
}
// predictor and counselling only offer the student's own exams and routes
const GOAL_PREDICT = { engineering: ["jee-main", "jee-advanced", "mht-cet"], science: ["jee-main", "jee-advanced"], medicine: ["neet-ug"], pharmacy: ["neet-ug", "mht-cet"], law: ["clat"], design: ["jee-main"] };
const GOAL_ROUTES = { engineering: ["JoSAA", "MHT-CET CAP"], science: ["JoSAA"], medicine: ["MCC"], pharmacy: ["MCC", "MHT-CET CAP"], law: ["CLAT"], commerce: ["CSAS"], management: ["CSAS"], "liberal-arts": ["CSAS"], design: ["CSAS"] };
function narrowSelect(sel, allowed) {
  if (!sel || !allowed.size) return;
  [...sel.options].forEach((o) => { o.hidden = !allowed.has(o.value || o.text); o.disabled = o.hidden; });
  if (sel.selectedOptions[0]?.hidden) { const first = [...sel.options].find((o) => !o.hidden); if (first) sel.value = first.value || first.text; }
}
function narrowForStudent() {
  if (!ME) return;
  const goals = (ME.goals && ME.goals.length) ? ME.goals : (STREAM_GOALS[ME.stream] || []);
  const pe = new Set(goals.flatMap((g) => GOAL_PREDICT[g] || [])), rt = new Set(goals.flatMap((g) => GOAL_ROUTES[g] || []));
  $$("#tab-prep .p-exam").forEach((s) => narrowSelect(s, pe));
  narrowSelect($("#cRoute"), rt);
  narrowSelect($("#cExam"), new Set([...pe, ...(rt.has("CSAS") ? ["cuet-ug"] : [])]));
}

// ---------- human in the loop: expert desk and checkpoints ----------
let XP = null;
async function loadExperts() {
  XP = await api("/api/experts");
  $("#expertSla").textContent = XP.live ? XP.sla : "";
  $("#expertDesk").classList.toggle("soon", !XP.live);
  $("#soonBanner").classList.toggle("hidden", XP.live);
  $$(".soon-dot").forEach((d) => d.classList.toggle("hidden", XP.live));
  $("#cpList").innerHTML = XP.checkpoints.length ? XP.checkpoints.map(cpRow).join("") : `<p class="muted">Nothing needs a counsellor right now. Kite will tell you when it does: before you lock a choice list, respond to a seat offer, or if a document has a problem.</p>`;
  $("#topicGrid").innerHTML = XP.topics.map((t) => `<button type="button" class="topic" data-topic="${t.id}"><span>${t.icon}</span><b>${esc(t.title)}</b><small>${esc(t.help)}</small></button>`).join("");
  $("#efChannel").innerHTML = Object.entries(XP.channels).map(([k, v], i) => chip("channel", k, v, "radio").replace("<input", `<input ${i === 0 ? "checked" : ""}`)).join("");
  $("#myRequests").innerHTML = XP.requests.length ? XP.requests.map((r) => `<div class="req ${r.status}"><div class="req-h"><b>${esc(r.topic_title)}</b>
      <span class="pill ${r.status === "answered" ? "ok" : r.status === "open" ? "warn" : ""}">${r.status === "answered" ? "Counsellor replied" : r.status === "open" ? "Waiting for a counsellor" : esc(r.status)}</span>
      <span class="muted">#${r.id} · ${esc(XP.channels[r.channel] || "In Kite")}${r.preferred_time ? " · " + esc(r.preferred_time) : ""}</span></div>
      <div class="thread">${r.messages.map((m) => `<div class="tm ${m.sender}"><span class="who">${m.sender === "expert" ? "👩‍🏫 Counsellor" : "You"}</span>${linkify(m.body)}<span class="when">${m.created_at ? ago(m.created_at) : ""}</span></div>`).join("")}</div>
      <form class="req-reply" data-tid="${r.id}"><input name="body" placeholder="Reply to the counsellor…"><button class="btn sm secondary">Send</button></form></div>`).join("") : "None yet. Pick a topic above.";
  return XP;
}
const cpRow = (c) => `<div class="cp ${c.required ? "req" : ""}"><span class="cp-ic">${c.icon}</span><div style="flex:1"><b>${esc(c.title)}</b>${c.required ? ' <span class="pill">Recommended before you continue</span>' : ""}<div class="muted">${esc(c.why)}</div></div>
  ${c.requested ? '<span class="pill ok">Requested</span>' : XP && !XP.live ? '<span class="pill soft">Counsellors coming soon</span>' : `<button class="btn sm" data-expert="${c.topic}" data-cp="${esc(c.id)}" data-cl="${(c.context || {}).choice_list_id || ""}">Ask a counsellor</button>`}</div>`;
async function loadCheckpoints() {
  const x = XP || await loadExperts();
  const open = x.live ? x.checkpoints.filter((c) => !c.requested) : [];
  $("#hilCard").classList.toggle("hidden", !open.length);
  $("#hilList").innerHTML = open.slice(0, 3).map(cpRow).join("");
}
function openExpertForm(topic, msg, cp, cl) {
  const t = (XP.topics.find((x) => x.id === topic) || XP.topics[XP.topics.length - 1]);
  const f = $("#expertForm"); f.classList.remove("hidden");
  f.topic.value = t.id; f.checkpoint.value = cp || ""; f.choice_list_id.value = cl || "";
  if (msg) f.message.value = msg;
  $("#efTopic").innerHTML = `<span class="pill">${t.icon} ${esc(t.title)}</span>`;
  $$(".topic").forEach((b) => b.classList.toggle("sel", b.dataset.topic === t.id));
  f.scrollIntoView({ behavior: "smooth", block: "center" }); setTimeout(() => f.message.focus(), 300);
}
document.addEventListener("click", async (e) => {
  const tp = e.target.closest(".topic"); if (tp && XP && XP.live) openExpertForm(tp.dataset.topic);
  const ex = e.target.closest("[data-expert]");
  if (ex && XP && !XP.live) { e.preventDefault(); route("/ask/expert", true); return toast("Talking to a counsellor is coming soon"); }
  if (ex) {
    e.preventDefault();
    route("/ask/expert", true);
    if (!XP) await loadExperts();
    openExpertForm(ex.dataset.expert, ex.dataset.msg, ex.dataset.cp, ex.dataset.cl);
  }
  if (e.target.id === "efCancel") $("#expertForm").classList.add("hidden");
});
$("#expertForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target), body = Object.fromEntries(f);
  try {
    const r = await api("/api/experts/request", { method: "POST", json: body });
    e.target.reset(); e.target.classList.add("hidden");
    toast(`Sent to a counsellor (#${r.ticket_id}). ${r.sla}`);
    XP = null; await loadExperts(); $("#myRequests").scrollIntoView({ behavior: "smooth" });
  } catch (err) { toast(err.message); }
});
document.addEventListener("submit", async (e) => {
  const f = e.target.closest(".req-reply"); if (!f) return;
  e.preventDefault();
  try { await api(`/api/experts/${f.dataset.tid}/message`, { method: "POST", json: { body: f.body.value } }); toast("Sent"); XP = null; loadExperts(); } catch (err) { toast(err.message); }
});

// ---------- the step-by-step flow (dashboard) ----------
let FLOW = null;
const STEP_LINK = { interests: "/explore", shortlist: "/explore", exams: "/dates/exams", colleges: "/colleges", plan: "/prep", level: "/prep/mocks",
  documents: "/documents", forms: "/forms", exam_day: "/dates", results: "/counselling", stream: "/explore", boards: "/prep", admission: "/documents", headstart: "/dates/exams" };
async function loadFlow(silent) {
  const before = FLOW && FLOW.current;
  FLOW = await api("/api/flow");
  renderFlow();
  gateMenus();
  if (before && FLOW.current !== before && !silent) {
    const nx = FLOW.steps.find((x) => x.id === FLOW.current);
    toast(nx ? `Step done ✓  Next: ${nx.title}` : "All steps done 🎉");
  }
}
function gateMenus() {  // nothing about preparing or applying until the student gets there
  if (!FLOW || FLOW.class10) return;
  const R = new Set(FLOW.reached);
  $$("[data-flow]").forEach((el) => el.classList.toggle("hidden", !R.has(el.dataset.flow)));
}
function renderFlow() {
  const f = FLOW;
  $("#flowCard").innerHTML = `<div class="flow-head"><div><h2 style="margin:0">Your next steps</h2><div class="muted">Step ${Math.min(f.stage + 1, f.total)} of ${f.total} · ${f.done} done</div></div>
    <div class="flow-bar"><i style="width:${Math.round(100 * f.done / f.total)}%"></i></div></div>
    <ol class="vflow">${f.steps.map((x, i) => `<li class="vs ${x.state}"><span class="mk">${x.state === "done" ? "✓" : x.state === "locked" ? "🔒" : x.state === "later" ? "⏳" : i + 1}</span>
      <div class="vs-body"><div class="vs-h"><b>${esc(x.title)}</b>${x.state === "done" ? `<a class="muted vs-edit" href="${STEP_LINK[x.id] || "/home"}">change</a>` : ""}</div>
        <div class="muted vs-why">${x.state === "later" ? "Later: when your exam is within 4 months, or to check chances on saved colleges" : x.state === "locked" ? "Unlocks after the step above" : esc(x.why)}</div>
        ${x.state === "current" ? `<div class="vs-panel">${flowPanel(f.panel)}</div><button class="link-btn" data-fskip="${x.id}">Skip this step for now</button>` : ""}</div></li>`).join("")}</ol>`;
}
function flowPanel(p) {
  const n = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
  switch (p.kind) {
    case "interests": return `<div class="chips">${Object.entries(p.interests).map(([k, l]) => chip("fi", k, l)).join("")}</div>
      <label style="margin-top:10px">Fields you're considering</label><div class="chips">${p.goals.map((g) => chip("fg", g, g.replace("-", " "))).join("")}</div>
      <button class="btn sm" id="fSaveInterests" style="margin-top:10px">Save and continue</button>`;
    case "shortlist": {
      const card = (o) => `<div class="fl-opt ${o.shortlisted ? "on" : ""}" data-name="${esc((o.name + " " + o.field + " " + o.careers.join(" ")).toLowerCase())}"><b>${o.fit ? "⭐ " : ""}${esc(o.name)}</b><div class="muted">${esc(o.duration)} · ${esc(o.careers.join(", "))}</div>
        ${o.exams.length ? `<div class="tags">${o.exams.map((e) => `<span>${esc(e)}</span>`).join("")}</div>` : ""}
        <div class="row" style="margin:0;gap:6px"><button class="btn sm ${o.shortlisted ? "ghost" : "secondary"}" data-fshort="${o.id}" data-on="${o.shortlisted ? 1 : 0}">${o.shortlisted ? "✓ Shortlisted" : "+ Shortlist"}</button><button class="btn sm ghost" data-cpath="${o.id}">5-year path</button></div></div>`;
      const first = p.options.slice(0, 8), rest = p.options.slice(8);
      return `<p class="muted" style="margin:0 0 8px">Shortlist as many courses as you like. ⭐ = fits what you told Kite. <b>${p.count} shortlisted.</b></p>
        <input id="flSearch" placeholder="Search courses: law, design, pilot, CA…" style="margin-bottom:10px">
        <div class="fl-grid" id="flOpts">${first.map(card).join("")}</div>
        ${rest.length ? `<div class="fl-grid hidden" id="flMore">${rest.map(card).join("")}</div><button class="link-btn" id="flShowAll">Show all ${p.options.length} courses for your stream</button>` : ""}
        <div class="row" style="margin:12px 0 0"><button class="btn sm" id="fShortOk" ${p.count ? "" : "disabled"}>Done shortlisting (${p.count}) →</button><span class="muted">You can add more later from Explore</span></div>`;
    }
    case "exams": return p.exams.length ? `<p class="muted" style="margin:0 0 8px">Exams your shortlist needs. Track them and Kite reminds you of every date.</p>
      <div class="fl-list">${p.exams.map((e) => `<div class="fl-row"><div style="flex:1"><b>${esc(e.name)}</b>${e.for.length ? ` <span class="muted">for ${esc(e.for.join(", "))}</span>` : ""}
        <div class="muted">${e.next ? `Next: ${esc(e.next.title)} · ${fmtDate(e.next.d)}` : "Dates not announced yet"}</div></div>
        <button class="btn sm secondary" data-ftrack="${e.id}">+ Track</button></div>`).join("")}</div>` : `<p class="muted">No exams found for your shortlist. <a href="/dates/exams">Pick from all exams →</a></p>`;
    case "colleges": {
      const crow = (c, mine) => `<div class="fl-row"><div style="flex:1"><b>${esc(c.college)}</b> <span class="muted">${esc(c.city || c.state || "")}${c.nirf_rank ? ` · NIRF ${c.nirf_rank}` : ""}</span>
        <div class="muted">${esc(c.course)}${mine ? (c.added_by === "kite" ? " · added by Kite" : " · added by you") : ` · ${c.closing_last_round == null ? (c.metric === "holistic" ? "admission by the college's own process" : `admission through ${esc(c.route || "its own process")}`) : `closed at ${c.metric === "percentile" ? (+c.closing_last_round).toFixed(2) + " %ile" : n(c.closing_last_round)} (${c.last_year})`}`}</div></div>
        ${mine ? `<button class="btn sm ghost" data-fremove="${c.course_id}">Remove</button>` : `<button class="btn sm secondary" data-fsave="${c.course_id}">+ Add</button>`}</div>`;
      return `<p class="muted" style="margin:0 0 8px">Kite built this list from the courses you shortlisted and keeps it updated. Remove any you don't want, add others, then continue.</p>
        ${p.mine.length ? `<div class="fl-list">${p.mine.map((c) => crow(c, true)).join("")}</div>` : `<p class="muted">Kite is building your list…</p>`}
        ${p.exams.length ? `<div class="fl-exams">🎯 Entrance exams for these colleges (Kite tracks them for you): ${p.exams.map((e) => `<a href="/exam/${e.id}" class="pill ${e.tracked ? "ok" : ""}">${e.tracked ? "✓ " : ""}${esc(e.name)}</a>`).join(" ")}</div>` : ""}
        ${p.colleges.length ? `<details class="fl-more"><summary>Add more colleges (${p.colleges.length} suggestions)</summary><div class="fl-list" style="margin-top:8px">${p.colleges.map((c) => crow(c, false)).join("")}</div></details>` : ""}
        <div class="row" style="margin:12px 0 0"><button class="btn sm" id="fCollegesOk" ${p.saved < 3 ? "disabled" : ""}>Looks good, continue →</button>${p.saved < 3 ? `<span class="muted">Keep at least 3 colleges</span>` : ""}<a href="/colleges" class="muted">Search all colleges →</a></div>`;
    }
    case "plan": return p.exams.length ? `<p class="muted" style="margin:0 0 8px">One plan for ${esc(p.exams.map((e) => e.name).join(", "))}: shared subjects studied once, timed to your first exam.</p>
      <div class="row" style="margin:0"><input id="fPlanHours" type="number" min="1" max="14" step="0.5" value="${p.hours}" style="max-width:110px"><span class="muted">hours a day</span><button class="btn sm" id="fPlan">Make my plan</button></div>`
      : `<p class="muted">Track an exam with a syllabus first. <a href="/prep">Open Prep →</a></p>`;
    case "level": return `<p class="muted" style="margin:0 0 8px">Your exam is getting close. Log a recent mock so Kite can tell which saved colleges are in reach.</p>
      ${p.exams.map((e) => `<div class="fl-row"><b style="flex:1">${esc(e.name)}</b><input type="number" step="any" min="0" max="${e.max}" placeholder="Score" data-mock-for="${e.id}" style="max-width:110px"><span class="muted">/ ${e.max}</span>
        <button class="btn sm" data-fmock="${e.id}" data-max="${e.max}">Save</button></div>`).join("")}
      <p class="muted" style="margin-top:8px">No mock yet? <a href="/explore/colleges">Take Kite's 10-minute test →</a></p>`;
    case "documents": return `<div class="fl-list">${p.items.map((i) => `<div class="fl-row"><div style="flex:1"><b>${esc(i.label)}</b>${i.urgent ? ' <span class="pill bad">urgent</span>' : ""}
      <div class="muted">${i.next_deadline ? `Needed for ${esc(i.next_deadline.exam)} in ${i.next_deadline.days} days` : esc(i.why[0] || "")}</div></div>
      <button class="btn sm secondary" data-up="${i.doc_type}">Upload</button></div>`).join("")}</div><a href="/documents" class="muted">All documents →</a>`;
    case "forms": return `<div class="fl-list">${p.forms.map((x) => `<div class="fl-row"><div style="flex:1"><b><a class="plain" href="/exam/${x.exam_id}">${esc(x.exam)}</a></b>
      <div class="muted">${x.percent}% ready${x.deadline ? ` · closes in ${x.deadline.days} days` : ""}${x.missing.length ? ` · missing ${esc(x.missing.join(", "))}` : ""}</div></div>
      <a class="btn sm secondary" href="/forms">Fill</a></div>`).join("") || '<p class="muted">No open forms right now.</p>'}</div>`;
    case "exam_day": case "results": return `<div class="fl-list">${p.exams.map((x) => `<div class="fl-row"><b style="flex:1">${esc(x.name)}</b><span class="pill">${esc(x.status)}</span><a class="btn sm secondary" href="/exam/${x.exam_id}">Open</a></div>`).join("")}</div>`;
    case "stream": return `<div class="fl-grid">${p.options.map((o) => `<div class="fl-opt ${o.picked ? "on" : ""}"><b>${o.icon} ${esc(o.name)}</b><div class="muted">${esc(o.years)}</div>
      ${o.why.length ? `<div class="why">⭐ ${esc(o.why.join("; "))}</div>` : `<div class="muted">${esc(o.suits)}</div>`}
      <button class="btn sm ${o.picked ? "ghost" : "secondary"}" data-pick10="${o.id}">${o.picked ? "✓ Shortlisted" : "+ Shortlist"}</button></div>`).join("")}</div><a href="/explore" class="muted">Compare all options →</a>`;
    case "check": return `<p style="margin:0 0 8px">${esc(p.why)}</p><button class="btn sm" data-fcheck="${p.key}">Mark as done</button>`;
    default: return `<p>🎉 You've done every step. Kite keeps watching your dates and will tell you what's next.</p>`;
  }
}
document.addEventListener("click", async (e) => {
  const t = e.target;
  try {
    if (t.closest("[data-fskip]")) { FLOW = await api(`/api/flow/skip/${t.closest("[data-fskip]").dataset.fskip}`, { method: "POST" }); renderFlow(); gateMenus(); return; }
    if (t.id === "fSaveInterests") {
      const interests = $$("#flowCard [name=fi]:checked").map((i) => i.value), goals = $$("#flowCard [name=fg]:checked").map((i) => i.value);
      if (!interests.length && !goals.length) return toast("Pick at least one");
      await api("/api/me", { method: "PATCH", json: { interests, goals } }); await refreshMe(); return loadFlow();
    }
    const sh = t.closest("[data-fshort]");
    if (sh) {  // toggle in place so the student can keep shortlisting without the list jumping around
      const on = sh.dataset.on === "1";
      await api(`/api/shortlist/${sh.dataset.fshort}`, { method: on ? "DELETE" : "POST" });
      sh.dataset.on = on ? "0" : "1"; sh.textContent = on ? "+ Shortlist" : "✓ Shortlisted"; sh.className = `btn sm ${on ? "secondary" : "ghost"}`;
      sh.closest(".fl-opt").classList.toggle("on", !on);
      const n = $$("#flowCard [data-fshort][data-on='1']").length, ok = $("#fShortOk");
      if (ok) { ok.disabled = !n; ok.textContent = `Done shortlisting (${n}) →`; }
      return;
    }
    const tr = t.closest("[data-ftrack]");
    if (tr) { await api(`/api/my-exams/${tr.dataset.ftrack}`, { method: "POST" }); toast("Tracking: dates and reminders on"); await refreshMe(); return loadFlow(); }
    if (t.id === "flShowAll") { $("#flMore").classList.remove("hidden"); t.remove(); return; }
    if (t.id === "fShortOk") { FLOW = await api("/api/flow/shortlist-ok", { method: "POST" }); renderFlow(); gateMenus(); loadTiles().catch(() => {}); return toast("Kite is building your college list from these courses"); }
    const rm = t.closest("[data-fremove]");
    if (rm) { await api(`/api/saved-colleges/${rm.dataset.fremove}`, { method: "DELETE" }); toast("Removed. Kite won't add it back."); return loadFlow(true); }
    if (t.id === "fCollegesOk") { FLOW = await api("/api/flow/colleges-ok", { method: "POST" }); await refreshMe(); renderFlow(); gateMenus(); loadTiles().catch(() => {}); return toast("Great. Kite is tracking the exams for your colleges"); }
    const sv = t.closest("[data-fsave]");
    if (sv) { await api(`/api/saved-colleges/${sv.dataset.fsave}`, { method: "POST", json: { bucket: "target" } }); toast("Added to your college list"); return loadFlow(true); }
    if (t.id === "fPlan") { await api("/api/prep/plan", { method: "POST", json: { exam_id: "combined", hours_per_day: +$("#fPlanHours").value || 4 } }); toast("Study plan ready: one plan for all your exams"); return loadFlow(); }
    const mk = t.closest("[data-fmock]");
    if (mk) { const v = $(`[data-mock-for="${mk.dataset.fmock}"]`).value; if (v === "") return toast("Type your score");
      await api("/api/prep/mock", { method: "POST", json: { exam_id: mk.dataset.fmock, score: +v, max_score: +mk.dataset.max } }); toast("Mock saved"); return loadFlow(); }
    const ck = t.closest("[data-fcheck]");
    if (ck) { await api(`/api/after10/done/${ck.dataset.fcheck}`, { method: "POST" }); await refreshMe(); return loadFlow(); }
    if (t.closest("[data-pick10]") && !$("#tab-home").classList.contains("hidden")) setTimeout(() => loadFlow(), 400);
  } catch (err) { toast(err.message); }
});

// ---------- pages stay locked until the student reaches them in the flow ----------
const PAGE_GATE = { prep: "plan", docs: "exams", apply: "documents", counsel: "colleges" };
const PAGE_WHAT = { prep: "Preparation (study plan, mocks, prep level)", docs: "Documents", apply: "Forms", counsel: "Counselling" };
function pageLocked(name) {
  const sec = $(`#tab-${name}`);
  sec.querySelector(".page-lock")?.remove();
  sec.classList.remove("locked-page");
  if (!FLOW || FLOW.class10 || !PAGE_GATE[name] || (FLOW.reached || []).includes(PAGE_GATE[name])) return false;
  const cur = FLOW.steps.find((x) => x.id === FLOW.current);
  const lock = document.createElement("div");
  lock.className = "card page-lock";
  lock.innerHTML = `<div class="pl-ic">🔒</div><h2>${esc(PAGE_WHAT[name])} opens a little later</h2>
    <p class="muted">Kite goes one step at a time. Finish discovering and choosing first: right now that's <b>${esc(cur ? cur.title : "your current step")}</b>.</p>
    <a class="btn" href="/home">Go to my current step →</a>`;
  sec.prepend(lock); sec.classList.add("locked-page");
  return true;
}

// ---------- Plan B: backup routes that still fit the student's interests ----------
async function loadPlanB() {
  const p = await api("/api/plan-b");
  const el = $("#planBCard");
  el.classList.toggle("hidden", !p.trigger);
  if (!p.trigger) return;
  const n = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
  el.innerHTML = `<div class="pb-head"><span class="pb-tag">Plan B</span><h2 style="margin:6px 0 4px">A safety net that still fits you</h2><p class="muted" style="margin:0">${esc(p.reason)}</p>
      ${p.added_by_kite ? `<p class="ok-txt" style="margin:8px 0 0">✓ Kite already added ${p.added_by_kite} college(s) in reach to <a href="/home/lists">your list</a>, marked Plan B.</p>` : ""}</div>
    ${p.same_exams && p.same_exams.length ? `<h3>Same exams, colleges in reach now</h3><div class="fl-list">${p.same_exams.map((c) => `<div class="fl-row"><div style="flex:1"><b>${esc(c.college)}</b> <span class="muted">${esc(c.city || c.state || "")}</span>
      <div class="muted">${esc(c.course)} · closed at ${c.metric === "percentile" ? (+c.closing_last_round).toFixed(2) + " %ile" : n(c.closing_last_round)} (${c.last_year}) · <span class="band-${c.chance}">${c.chance}</span></div></div>
      <button class="btn sm secondary" data-pbsave="${c.course_id}">+ Add to my list</button></div>`).join("")}</div>` : ""}
    ${p.home_exam ? `<h3>Your home-state exam</h3><div class="fl-row"><div style="flex:1"><b>${esc(p.home_exam.name)}</b><div class="muted">${esc(p.home_exam.why)}</div></div><a class="btn sm secondary" href="/exam/${p.home_exam.id}">See it</a></div>` : ""}
    ${p.other_paths && p.other_paths.length ? `<h3>Other courses that match what you enjoy</h3><div class="fl-grid">${p.other_paths.map((o) => `<div class="fl-opt"><b>${esc(o.name)}</b>
      <div class="muted">${o.because.length ? `Because you enjoy ${esc(o.because.map((b) => b.replace(/^\S+\s/, "").toLowerCase()).join(" and "))}` : esc(o.field)}</div>
      <div class="muted">${o.no_exam ? "No national entrance test" : o.exams.length ? `Through ${esc(o.exams.join(", "))}` : ""}${o.colleges.length ? ` · e.g. ${esc(o.colleges.slice(0, 2).join(", "))}` : ""}</div>
      <div class="muted">Leads to ${esc(o.careers.join(", "))}</div>
      <button class="btn sm secondary" data-pbshort="${o.id}">+ Shortlist (Kite adds its colleges and exams)</button></div>`).join("")}</div>` : ""}
    <p class="muted" style="font-size:12.5px;margin:10px 0 0">Kite only recommends; nothing changes until you choose. Chances are estimates from last year's cut-offs, never a guarantee.</p>`;
}
document.addEventListener("click", async (e) => {
  const sv = e.target.closest("[data-pbsave]"), sh = e.target.closest("[data-pbshort]");
  try {
    if (sv) { await api(`/api/saved-colleges/${sv.dataset.pbsave}`, { method: "POST", json: { bucket: "safe" } }); toast("Added to your list as a safe option"); loadPlanB(); loadFlow(true); }
    if (sh) { await api(`/api/shortlist/${sh.dataset.pbshort}`, { method: "POST" }); toast("Shortlisted. Kite is adding its colleges and exams"); await refreshMe(); loadPlanB(); loadFlow(true); }
  } catch (err) { toast(err.message); }
});

document.addEventListener("input", (e) => {
  if (e.target.id !== "flSearch") return;
  const q = e.target.value.trim().toLowerCase();
  if (q) $("#flMore")?.classList.remove("hidden");
  $$("#flowCard .fl-opt[data-name]").forEach((c) => c.classList.toggle("hidden", !!q && !c.dataset.name.includes(q)));
});

// ---------- 5-year career path for a course ----------
document.body.appendChild($("#cpDlg"));
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-cpath]"); if (!b) return;
  try {
    const c = await api(`/api/career-path/${b.dataset.cpath}`);
    $("#cpTitle").textContent = `${c.name.split(" (")[0]}: your next 5 years`;
    $("#cpBody").innerHTML = `<ol class="cpath">${c.years.map((y) => `<li class="cp-${y.phase === "Studying" ? "study" : "work"}"><span class="cp-y">Year ${y.year}</span>
      <div><span class="pill ${y.phase === "Studying" ? "" : "ok"}">${esc(y.phase)}</span><b>${esc(y.title)}</b><div class="muted">${esc(y.detail)}</div></div></li>`).join("")}</ol>
      <p class="muted" style="font-size:12.5px;margin-bottom:0">${esc(c.note)}</p>`;
    $("#cpDlg").showModal();
  } catch (err) { toast(err.message); }
});
$("#cpClose").addEventListener("click", () => $("#cpDlg").close());
