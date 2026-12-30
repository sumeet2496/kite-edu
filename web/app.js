// Kite web app (PWA). Plain JS, no build step.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const linkify = (s) => esc(s).replace(/https?:\/\/[^\s<)]+/g, (u) => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`).replace(/\*([^*\n]+)\*/g, "<b>$1</b>");
const GOALS = ["technology", "health-sciences", "pharmacy", "law", "design", "management", "liberal-arts", "science",
  "commerce", "agriculture", "education", "hospitality", "aviation", "public-service", "sports"];
const fmtDate = (d) => d ? new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "";

let TOKEN = localStorage.getItem("kiteToken");
const resetTok = (location.hash.match(/reset=([\w-]+)/) || [])[1];
const recoveryHash = new URLSearchParams(location.hash.slice(1));
const supabaseRecovery = recoveryHash.get("type") === "recovery"
  && recoveryHash.get("access_token") && recoveryHash.get("refresh_token")
  ? { access_token: recoveryHash.get("access_token"), refresh_token: recoveryHash.get("refresh_token"),
      expires_in: Number(recoveryHash.get("expires_in")) || 3600 }
  : null;
if (resetTok || supabaseRecovery) history.replaceState(null, "", location.pathname + location.search);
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
const PROCESS_STAGES = [
  { id: "exploring_colleges", label: "Exploring courses and colleges" }, { id: "colleges_selected", label: "Selecting colleges" },
  { id: "studying", label: "Preparing for entrance exams" }, { id: "mocks", label: "Taking mock exams" },
  { id: "exploring_other_courses", label: "Want to explore other course options" },
  { id: "revising", label: "Revising for exams" }, { id: "given", label: "Exam given / waiting for result" },
  { id: "counselling", label: "Result received / counselling" },
];
const STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand",
  "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim",
  "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Andaman and Nicobar Islands", "Chandigarh",
  "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry"];
const STREAM_GOALS = { PCM: ["technology", "science", "design", "management"], PCB: ["health-sciences", "pharmacy", "science", "agriculture"], PCMB: ["technology", "health-sciences", "pharmacy", "science", "agriculture"],
  Commerce: ["commerce", "management", "law"], Humanities: ["law", "liberal-arts", "design", "management"] };
const INTERESTS = { build: "🛠️ Building and fixing things", tech: "💻 Computers and coding", numbers: "🔢 Maths and numbers", heal: "🩺 Health and caring for people",
  research: "🔬 Experiments and finding out why", create: "🎨 Drawing, design and making", words: "✍️ Reading and writing", argue: "⚖️ Debating and arguing a point",
  people: "🤝 Working with people", lead: "🧭 Leading a team", serve: "🇮🇳 Serving the country or society", outdoors: "🌄 Being outdoors and travelling" };
const PUBLIC_INTERESTS = [
  { id: "build", label: "Building things", tags: ["build"] },
  { id: "people", label: "Understanding people", tags: ["people"] },
  { id: "problems", label: "Solving complex problems", tags: ["numbers", "research"] },
  { id: "create", label: "Creating art", tags: ["create"] },
  { id: "money", label: "Working with money", fields: ["Commerce & Finance"] },
  { id: "science", label: "Exploring science", tags: ["research"] },
  { id: "lead", label: "Leading businesses", tags: ["lead"] },
  { id: "impact", label: "Making an impact", tags: ["serve"] },
];
let PUBLIC_CATALOG = [], PUBLIC_CAREERS = [], PUBLIC_INTEREST_SELECTION = new Set();
let PUBLIC_LOADED = false, PUBLIC_LOADING = false, PUBLIC_EVENTS_BOUND = false, PUBLIC_VISIBLE = 12;
const GOAL_ICON = { technology: "💻", "health-sciences": "🌱", pharmacy: "💊", law: "⚖️", design: "🎨", management: "📈",
  "liberal-arts": "📖", science: "🔭", commerce: "💼", agriculture: "🌾", education: "📚", hospitality: "🏨",
  aviation: "✈️", "public-service": "🤝", sports: "🏅" };
const chip = (name, value, label, type = "checkbox") => `<label class="chip"><input type="${type}" name="${name}" value="${esc(value)}"><span>${esc(label)}</span></label>`;
function showLanding() {
  $("#landing").classList.remove("hidden"); $("#onboard").classList.add("hidden");
  initPublicExplorer();
  loadPublicExplorer();
}
function initPublicExplorer() {
  if (PUBLIC_EVENTS_BOUND) return;
  PUBLIC_EVENTS_BOUND = true;
  $("#publicCareerSearch").addEventListener("input", () => { PUBLIC_VISIBLE = 12; renderPublicCareers(); });
  $("#publicCareerField").addEventListener("change", () => { PUBLIC_VISIBLE = 12; renderPublicCareers(); });
  $("#publicCareerStream").addEventListener("change", () => { PUBLIC_VISIBLE = 12; renderPublicCareers(); });
  $("#clearCareerFilters").addEventListener("click", () => {
    $("#publicCareerSearch").value = "";
    $("#publicCareerField").value = "";
    $("#publicCareerStream").value = "";
    PUBLIC_INTEREST_SELECTION.clear();
    PUBLIC_VISIBLE = 12;
    renderPublicCareers();
  });
  $("#moreCareers").addEventListener("click", () => { PUBLIC_VISIBLE += 12; renderPublicCareers(); });
  $("#careerDialogClose").addEventListener("click", () => $("#careerDialog").close());
  $("#careerDialog").addEventListener("click", (event) => {
    if (event.target === $("#careerDialog")) $("#careerDialog").close();
  });
  $("#landing").addEventListener("click", (event) => {
    const interest = event.target.closest("[data-public-interest]");
    if (interest) {
      const { publicInterest: id } = interest.dataset;
      if (PUBLIC_INTEREST_SELECTION.has(id)) PUBLIC_INTEREST_SELECTION.delete(id);
      else PUBLIC_INTEREST_SELECTION.add(id);
      PUBLIC_VISIBLE = 12;
      renderPublicCareers();
      return;
    }
    const field = event.target.closest("[data-public-field]");
    if (field) {
      $("#publicCareerField").value = field.dataset.publicField;
      PUBLIC_VISIBLE = 12;
      renderPublicCareers();
      $("#career-discovery").scrollIntoView({ behavior: "smooth" });
      return;
    }
    const card = event.target.closest("[data-career-path]");
    if (card) openCareerProfile(card.dataset.careerPath, card.dataset.careerRole);
    if (event.target.closest("[data-retry-careers]")) {
      PUBLIC_LOADED = false;
      loadPublicExplorer();
    }
  });
}
async function loadPublicExplorer() {
  if (PUBLIC_LOADED || PUBLIC_LOADING) return;
  PUBLIC_LOADING = true;
  const status = $("#careerStatus");
  status.textContent = "Finding career ideas…";
  try {
    const data = await api("/api/explore");
    PUBLIC_CATALOG = Array.isArray(data.options) ? data.options : [];
    const rolesByField = new Map();
    PUBLIC_CATALOG.forEach((path) => {
      const field = path.field || "Other";
      if (!rolesByField.has(field)) rolesByField.set(field, []);
      rolesByField.get(field).push(...(path.careers || []).map((role) => ({ path, role })));
    });
    const fieldRoles = [...rolesByField.entries()].sort((a, b) => a[0].localeCompare(b[0])).map(([, roles]) => roles);
    PUBLIC_CAREERS = [];
    while (fieldRoles.some((roles) => roles.length)) {
      fieldRoles.forEach((roles) => { if (roles.length) PUBLIC_CAREERS.push(roles.shift()); });
    }
    renderHeroCareerSpotlights();
    const fields = [...new Set(PUBLIC_CATALOG.map((path) => path.field).filter(Boolean))].sort();
    $("#publicCareerField").innerHTML = '<option value="">All fields</option>' + fields.map((field) => `<option value="${esc(field)}">${esc(field)}</option>`).join("");
    const streams = data.streams || {};
    $("#publicCareerStream").innerHTML = '<option value="">Any study stream</option>' +
      Object.entries(streams).map(([key, label]) => `<option value="${esc(key)}">${esc(label)}</option>`).join("");
    renderPublicIndustries();
    renderPublicInterests();
    PUBLIC_LOADED = true;
    renderPublicCareers();
  } catch (error) {
    status.innerHTML = `Career paths couldn't be loaded. ${esc(error.message)} <button type="button" class="text-link" data-retry-careers>Try again</button>`;
    $("#heroCareerSpotlights").innerHTML = `<p class="catalog-error" role="alert">Career ideas couldn't load. <button type="button" class="text-link" data-retry-careers>Try again</button></p>`;
  } finally {
    PUBLIC_LOADING = false;
  }
}
function renderHeroCareerSpotlights() {
  const candidates = [...PUBLIC_CAREERS];
  for (let i = candidates.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [candidates[i], candidates[j]] = [candidates[j], candidates[i]];
  }
  const featured = [];
  const usedPaths = new Set();
  const usedFields = new Set();
  for (const candidate of candidates) {
    const field = candidate.path.field || "Other";
    if (usedPaths.has(candidate.path.id) || usedFields.has(field)) continue;
    featured.push(candidate);
    usedPaths.add(candidate.path.id);
    usedFields.add(field);
    if (featured.length === 3) break;
  }
  $("#heroCareerSpotlights").innerHTML = featured.length ? featured.map(({ path, role }, index) =>
    `<button type="button" class="hero-career-option hero-career-option-${index}" data-career-path="${esc(path.id)}" data-career-role="${esc(role)}">
      <span class="hero-career-number">0${index + 1}</span><span class="hero-career-copy"><span class="hero-career-field">${esc(path.field || "Career")}</span>
      <b>${esc(role)}</b><small>${esc(path.name)}</small></span><span class="hero-career-arrow" aria-hidden="true">↗</span></button>`).join("")
    : '<p class="catalog-status">No career ideas are available right now.</p>';
}
function renderPublicIndustries() {
  const grouped = new Map();
  PUBLIC_CATALOG.forEach((path) => {
    if (!path.field) return;
    const current = grouped.get(path.field) || { paths: 0, careers: [] };
    current.paths += 1;
    current.careers.push(...(path.careers || []));
    grouped.set(path.field, current);
  });
  const fields = [...grouped.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  $("#worldIndustries").innerHTML = fields.slice(0, 6).map(([field], index) =>
    `<button type="button" class="world-field world-field-${index % 3}" data-public-field="${esc(field)}"><span>0${index + 1}</span><b>${esc(field)}</b><span aria-hidden="true">↗</span></button>`).join("");
  $("#industryList").innerHTML = fields.map(([field, details], index) =>
    `<button type="button" class="industry-row" data-public-field="${esc(field)}"><span class="industry-index">0${index + 1}</span><b>${esc(field)}</b>
      <span class="industry-detail">${details.paths} course ${details.paths === 1 ? "option" : "options"} · ${esc(details.careers.slice(0, 2).join(" / "))}</span><span class="industry-arrow" aria-hidden="true">↗</span></button>`).join("");
}
function renderPublicInterests() {
  $("#publicInterestFilters").innerHTML = PUBLIC_INTERESTS.map(({ id, label }) =>
    `<button type="button" class="interest-chip" data-public-interest="${esc(id)}" aria-pressed="${PUBLIC_INTEREST_SELECTION.has(id)}">${esc(label)} <span aria-hidden="true">+</span></button>`).join("");
}
function renderPublicCareers() {
  if (!PUBLIC_LOADED) return;
  if (!PUBLIC_CAREERS.length) {
    $("#careerStatus").innerHTML = `No career ideas to show right now. <button type="button" class="text-link" data-retry-careers>Try again</button>`;
    $("#publicCareerGrid").innerHTML = "";
    $("#moreCareers").classList.add("hidden");
    renderPublicInterests();
    return;
  }
  const query = $("#publicCareerSearch").value.trim().toLocaleLowerCase();
  const field = $("#publicCareerField").value;
  const stream = $("#publicCareerStream").value;
  const activeInterests = PUBLIC_INTERESTS.filter((interest) => PUBLIC_INTEREST_SELECTION.has(interest.id));
  const filtered = PUBLIC_CAREERS.filter(({ path, role }) => {
    const searchText = [role, path.name, path.field, path.where, ...(path.careers || []), ...(path.tags || [])].join(" ").toLocaleLowerCase();
    return (!query || searchText.includes(query))
      && (!field || path.field === field)
      && (!stream || (path.streams || []).includes(stream))
      && (!activeInterests.length || activeInterests.some((interest) =>
        (interest.tags || []).some((tag) => (path.tags || []).includes(tag)) || (interest.fields || []).includes(path.field)));
  });
  $("#careerStatus").textContent = filtered.length
    ? `${filtered.length} career ${filtered.length === 1 ? "idea" : "ideas"} across ${new Set(filtered.map(({ path }) => path.id)).size} course options.`
    : "No career options match those filters. Try a different interest, field or stream.";
  $("#publicCareerGrid").innerHTML = filtered.slice(0, PUBLIC_VISIBLE).map(({ path, role }) =>
    `<article class="career-card"><span class="career-field">${esc(path.field || "Career path")}</span><h3>${esc(role)}</h3>
      <p class="career-course">${esc(path.name)}</p><div class="career-meta"><span>${esc(path.duration || "Duration varies")}</span>
      <span>${esc((path.streams || []).join(" · ") || "Check course requirements")}</span></div>
      <button type="button" class="text-link" data-career-path="${esc(path.id)}" data-career-role="${esc(role)}">See how to get there <span aria-hidden="true">↗</span></button></article>`).join("");
  $("#moreCareers").classList.toggle("hidden", filtered.length <= PUBLIC_VISIBLE);
  $("#moreCareers").textContent = `Show ${Math.min(12, filtered.length - PUBLIC_VISIBLE)} more careers`;
  renderPublicInterests();
}
function openCareerProfile(pathId, role) {
  const path = PUBLIC_CATALOG.find((item) => item.id === pathId);
  const dialog = $("#careerDialog");
  const body = $("#careerDialogBody");
  $("#careerDialogTitle").textContent = role;
  body.innerHTML = '<p class="catalog-status" role="status">Finding the career details…</p>';
  dialog.showModal();
  api(`/api/career-path/${encodeURIComponent(pathId)}`).then((profile) => {
    if (!path) throw new Error("This career isn't available right now. Refresh the page and try again.");
    const exams = profile.admissions?.exams || [];
    const examList = exams.length ? `<ul class="profile-list">${exams.map((exam) =>
      `<li><a href="${esc(exam.official_url)}" target="_blank" rel="noopener">${esc(exam.name)}</a>${exam.eligibility_summary ? `<span>${esc(exam.eligibility_summary)}</span>` : ""}</li>`).join("")}</ul>`
      : "<p>No shared entrance exam is mapped for this path. Check each institution's official admission process.</p>";
    const years = profile.years || [];
    body.innerHTML = `<div class="profile-lede"><span class="career-field">${esc(path.field || "Career path")}</span>
      <h3>${esc(path.name)}</h3><p>${esc(path.duration || "Course duration varies by programme.")}</p></div>
      <section class="profile-section"><h3>Where this could lead</h3><p>This course is linked to <b>${esc(role)}</b>. Other career ideas connected to it: ${esc((path.careers || []).filter((item) => item !== role).join(", ") || "Not listed")}.</p></section>
      <section class="profile-section"><h3>What you could study</h3><p>Streams listed for this course: <b>${esc((path.streams || []).join(", ") || "Not specified")}</b>. Requirements vary by college, so check the latest official admission details.</p>
        <p><b>Colleges listed for this course:</b> ${esc(profile.admissions?.colleges || "Not listed")}</p></section>
      <section class="profile-section"><h3>How people get in</h3>${examList}<p class="profile-caveat">${esc(profile.admissions?.guidance || "Confirm requirements with official sources.")}</p></section>
      <details class="profile-timeline"><summary>See one possible study journey</summary><p>${esc(profile.note || "This is an illustration, not a promise; real routes vary.")}</p>
        <ol>${years.map((year) => `<li><span>Year ${esc(year.year)}</span><b>${esc(year.title)}</b><p>${esc(year.detail)}</p></li>`).join("")}</ol></details>
      <section class="profile-section profile-unavailable"><h3>What we haven't checked yet</h3>
        <p>We haven't found reliable, up-to-date sources for daily work, skills, pay or job outlook yet, so Kite won't guess.</p></section>
      <a class="btn secondary" href="/start" data-start>Find what could fit me</a>`;
  }).catch((error) => {
    body.innerHTML = `<p class="catalog-error" role="alert">This profile couldn't be loaded: ${esc(error.message)} <button type="button" class="text-link" data-career-path="${esc(pathId)}" data-career-role="${esc(role)}">Try again</button></p>`;
  });
}
async function showOnboarding(cls, push = true, stream = null) {
  $("#landing").classList.add("hidden");
  $("#onboard").classList.remove("hidden");
  if (push) go("/start");
  $("#streamChoices").innerHTML = Object.entries(STREAM_INFO).map(([k, [i, d]]) => `<button type="button" class="choice" data-stream="${k}"><span class="ci">${i}</span><b>${k}</b><div class="muted">${d}</div></button>`).join("");
  $("#goalChecks").innerHTML = GOALS.map((g) => chip("goals", g, `${GOAL_ICON[g] || ""} ${g.replace("-", " ")}`)).join("");
  try { WMETA = WMETA || await api("/api/onboarding"); } catch (e) { WMETA = { interests: {}, goal_exams: {}, process_stages: [] }; }
  const ints = Object.keys(WMETA.interests || {}).length ? WMETA.interests : INTERESTS;  // never an empty step, even offline
  $("#interestChips").innerHTML = Object.entries(ints).map(([k, l]) => chip("interests", k, l)).join("");
  renderProcessStages();
  if (cls) pickClass(cls);
  setPage(0);
  if (stream) { pickClass(12); pickStream(stream); setPage(0); }
}
const is10 = () => +($("#wClass").value || 0) <= 10 && !!$("#wClass").value;
function pickClass(c) {
  $("#wClass").value = c; $$("#classChoices .choice").forEach((x) => x.classList.toggle("sel", x.dataset.class === String(c)));
  $("#streamWrap").classList.toggle("hidden", +c <= 10);
  $("#processStageWrap").classList.toggle("hidden", +c <= 10);
  if (+c <= 10) {
    $("#processStage").value = "";
    $("#processStageQuestions").innerHTML = "";
    $$("#processStageChoices .choice").forEach((x) => x.classList.remove("sel"));
  }
  renderProcessStages();
  if (+c <= 10) $("#wStream").value = "";
  $("#goalWrap").classList.toggle("hidden", +c <= 10);  // Class 10: no fields yet, Kite suggests a stream from interests
}
function renderProcessStages() {
  const stages = WMETA?.process_stages?.length ? WMETA.process_stages : PROCESS_STAGES.map((s) => ({ ...s, questions: [] }));
  $("#processStageChoices").innerHTML = stages.map((s) => `<button type="button" class="choice ${$("#processStage").value === s.id ? "sel" : ""} ${s.id === "exploring_other_courses" ? "journey-explore-choice" : ""}" data-processstage="${esc(s.id)}"><span class="ci">${s.id === "exploring_other_courses" ? "✨" : "📍"}</span><b>${esc(s.label)}</b></button>`).join("");
}
function renderProcessQuestions(stage) {
  const selected = WMETA?.process_stages?.find((s) => s.id === stage);
  $("#processStageQuestions").innerHTML = selected && selected.questions.length ? `<div style="margin-top:12px"><p class="muted" style="margin:0 0 8px">A few optional details help Kite tailor your progress view.</p>
    ${selected.questions.map((q) => `<fieldset style="border:0;padding:0;margin:12px 0"><legend><b>${esc(q.question)}</b></legend>
      ${q.type === "text"
        ? `<input name="stage_answer__${esc(q.key)}" placeholder="Optional" autocomplete="off">`
        : `<div class="chips">${q.options.map(([value, label]) => `<label class="chip"><input type="radio" name="stage_answer__${esc(q.key)}" value="${esc(value)}"><span>${esc(label)}</span></label>`).join("")}</div>`}
    </fieldset>`).join("")}</div>` : "";
}
function pickStream(k) {
  $("#wStream").value = k; $$("#streamChoices .choice").forEach((c) => c.classList.toggle("sel", c.dataset.stream === k));
  const sg = STREAM_GOALS[k] || [];
  $$("#goalChecks .chip").forEach((l) => l.classList.toggle("dim", !sg.includes(l.querySelector("input").value)));
}
function setPage(n) {
  wPage = n;
  $$(".wpage").forEach((p) => p.classList.toggle("on", +p.dataset.p === n));
  const mocksOnly = $("#processStage").value === "mocks";
  const step = (i) => mocksOnly && i === 2 ? 1 : i;
  $$(".wz-step").forEach((sp) => {
    const raw = +sp.dataset.s, i = step(raw);
    sp.classList.toggle("hidden", mocksOnly && raw === 1);
    sp.querySelector("span").textContent = String(i + 1);
    sp.classList.toggle("done", i < step(n)); sp.classList.toggle("cur", i === step(n));
  });
  $("#wzBar").style.width = `${Math.round(100 * (step(n) + 1) / (mocksOnly ? 2 : WPAGES))}%`;
  $("#wBack").style.visibility = n ? "visible" : "hidden";
  const last = n === WPAGES - 1;
  $("#wNext").classList.toggle("hidden", last); $("#wDone").classList.toggle("hidden", !last);
  $("#wSkip").classList.toggle("hidden", n !== 1);
  window.scrollTo(0, 0);
}
function nextOnboardingPage() {
  return wPage === 0 && $("#processStage").value === "mocks" ? 2 : wPage + 1;
}
document.addEventListener("click", (e) => {
  const st = e.target.closest("[data-start]");
  if (st) {
    e.preventDefault();
    if ($("#authDlg").open) $("#authDlg").close();
    if ($("#careerDialog").open) $("#careerDialog").close();
    const sv = st.dataset.stream;
    showOnboarding(sv === "10" ? 10 : st.dataset.cls ? +st.dataset.cls : null, true, STREAM_INFO[sv] ? sv : null);
    return;
  }
  const ch = e.target.closest("#streamChoices .choice"); if (ch) {
    pickStream(ch.dataset.stream);
    if ($("#processStage").value) setTimeout(() => setPage(nextOnboardingPage()), 180);
  }
  const cc = e.target.closest("#classChoices .choice"); if (cc) { pickClass(cc.dataset.class); if (+cc.dataset.class <= 10) setTimeout(() => setPage(1), 180); }
  const process = e.target.closest("[data-processstage]");
  if (process) {
    $("#processStage").value = process.dataset.processstage;
    renderProcessStages();
    renderProcessQuestions(process.dataset.processstage);
    setPage(wPage);
  }
});
function wValidate() {
  const val = (n) => $(`#onboardForm [name=${n}]`).value;
  if (wPage === 0 && !$("#wClass").value) return "Tell Kite which class you're in";
  if (wPage === 0 && !is10() && !$("#wStream").value) return "Pick your stream";
  if (wPage === 0 && !is10() && !$("#processStage").value) return "Choose where you are in the admissions process";
  if (wPage === 2 && !val("name").trim()) return "What should Kite call you?";
  if (wPage === 2 && !val("login").trim()) return "Add your email or mobile number so Kite can remember you";
  if (wPage === 2 && val("password").length < 8) return "Use at least 8 characters for your password";
  return "";
}
$("#wNext").addEventListener("click", () => { const m = wValidate(); if (m) return toast(m); setPage(nextOnboardingPage()); });
$("#wSkip").addEventListener("click", () => setPage(wPage + 1));
$("#wBack").addEventListener("click", () => setPage(wPage === 2 && $("#processStage").value === "mocks" ? 0 : Math.max(0, wPage - 1)));
$("#onboardForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const m = wValidate(); if (m) return toast(m);
  const f = new FormData(e.target);
  const stage = f.get("process_stage");
  const stageAnswers = Object.fromEntries([...f.entries()]
    .filter(([key, value]) => key.startsWith("stage_answer__") && String(value).trim())
    .map(([key, value]) => [key.slice("stage_answer__".length), String(value).trim()]));
  const body = { name: f.get("name").trim(), login: f.get("login").trim(), password: f.get("password"), language: f.get("language") || "en",
    class_level: +f.get("class_level"), goals: f.getAll("goals"), interests: f.getAll("interests"),
    prefs: stage ? { stage, stage_answers: stageAnswers, explore_other_options: stage === "exploring_other_courses" } : {} };
  if (!is10()) body.stream = f.get("stream");
  const b = $("#wDone"); b.disabled = true; b.textContent = "Setting things up…";
  try {
    const r = await api("/api/signup", { method: "POST", json: body });
    if (r.requires_email_confirmation) {
      localStorage.removeItem("kiteToken"); TOKEN = null;
      showLanding();
      openAuth("login", r.message);
      return;
    }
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
    else if (path !== "/") { sessionStorage.setItem("kiteNext", path); location.replace("/"); }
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
const AGENT_NAME = { planner: "Planner", explorer: "Career explorer", prep: "Prep helper", forms: "Forms helper", counselling: "Counselling", qa: "Official answers", expert: "Counsellor desk" };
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
  loadSchol();
};
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-add]"); if (!b) return;
  try { const r = await api(`/api/my-exams/${b.dataset.add}`, { method: "POST" }); toast(`Tracking — ${r.reminders_scheduled} reminders scheduled`); await refreshMe(); b.outerHTML = '<span class="pill ok">Tracking</span>'; } catch (err) { toast(err.message); }
});
const EL = { page: 1, mode: "all", items: [], total: 0, facets: null, collegeId: "" };
function _fillOpts(sel, items, allLabel, valFn, txtFn) {
  const prev = sel.value;
  sel.innerHTML = `<option value="">${esc(allLabel)}</option>` + items.map((x) => `<option value="${esc(valFn(x))}">${esc(txtFn(x))}</option>`).join("");
  if (prev && [...sel.options].some((o) => o.value === prev)) sel.value = prev;
}
function _collegeRow(c) {
  const n = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
  const chanceLabel = { safe: "Safe", target: "Target", reach: "Reach", unlikely: "Difficult at score", holistic: "Own process", unknown: "Match by eligibility" };
  const btn = SAVED.has(c.course_id)
    ? `<button class="btn ghost sm" data-unsave-el="${c.course_id}">✓ In list · Remove</button>`
    : `<button class="btn secondary sm" data-save="${c.course_id}" data-b="${{ reach: "dream", safe: "safe" }[c.chance] || "target"}">+ Add to list</button>`;
  return `<tr class="${c.preferred ? "pref" : ""}"><td><b>${esc(c.college)}</b>${c.nirf_rank ? ` <span class="mini">NIRF #${c.nirf_rank}</span>` : ""}${c.preferred ? ' <span class="pill ok" title="Matches your preferences">fits prefs</span>' : ""}<div class="muted">${esc(c.course)} · ${esc(c.city || "")}${c.city && c.state ? ", " : ""}${esc(c.state || "")}${c.type ? ` · ${esc(c.type)}` : ""}</div></td>
    <td><div>${esc(c.exam_name || c.route || "–")}</div><div class="muted">${esc(c.route || "")}</div></td>
    <td class="muted">${c.metric === "holistic" ? "Own process / interview" : c.closing_last_round == null ? "Not published yet" :
      `${c.metric === "percentile" ? (+c.closing_last_round).toFixed(2) + " %ile" : n(c.closing_last_round)} <span title="year">(${c.last_year}${c.last_round ? `, R${c.last_round}` : ""})</span>${c.quota && c.quota !== "AI" ? ` <span class="mini" title="${{ HS: "Home-state quota", OS: "Other-state quota" }[c.quota] || c.quota}">${c.quota}</span>` : ""}${c.pool === "Female-only" ? ' <span class="mini" title="Female-only pool">♀ pool</span>' : ""}${c.vs_general_cutoff ? ' <span title="Compared against General cut-off">GEN*</span>' : ""}<br><a href="${esc(c.cutoff_source)}" target="_blank">source</a>`}</td>
    <td><span class="pill ${c.chance === "safe" || c.chance === "target" ? "ok" : c.chance === "unlikely" ? "bad" : c.chance === "reach" ? "warn" : ""}">${esc(chanceLabel[c.chance] || c.chance || "–")}</span>${c.your_value != null ? `<div class="muted">${c.metric === "percentile" ? (+c.your_value).toFixed(1) + " %ile" : n(c.your_value)}${c.basis ? ` (${c.basis})` : ""}</div>` : ""}</td>
    <td>${c.fee_lakh_per_year != null ? `<span title="${esc(c.fee_note || "")}">₹${c.fee_lakh_per_year < 0.1 ? Math.round(c.fee_lakh_per_year * 100000).toLocaleString("en-IN") : c.fee_lakh_per_year + "L"}</span>${c.fee_source ? ` <a href="${esc(c.fee_source)}" target="_blank">ⓘ</a>` : ""}` : "–"}${c.over_budget ? ' <span class="pill warn">over budget</span>' : ""}</td>
    <td>${btn}</td></tr>`;
}
async function loadColleges(reset = true) {

  $("#elFilters").classList.remove("hidden");
  if (reset) EL.page = 1;
  const homeOnly = $("#elHome").checked && ME && ME.domicile_state;
  const params = {
    q: $("#elQ").value.trim(),
    goal: $("#goalFilter").value,
    exam: $("#elExam").value,
    state: homeOnly ? ME.domicile_state : $("#elState").value,
    college_type: $("#elType").value,
    chance: $("#elChance").value,
    max_fee: $("#elFee").value,
    sort: $("#elSort").value,
    cutoff_year: $("#elYear").value,
    all_goals: $("#elAllGoals").checked ? "1" : "",
    college_id: EL.collegeId || "",
    page: String(EL.page),
    limit: "50",
  };
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== ""));
  const res = await api("/api/eligible-colleges?" + qs);
  SAVED = new Set(res.saved_ids || []);
  EL.facets = res.facets;
  EL.total = res.total;
  EL.items = reset ? res.items : EL.items.concat(res.items);

  _fillOpts($("#goalFilter"), res.facets.goals, $("#elAllGoals").checked ? "All eligible fields" : "My shortlisted fields", (x) => x.id, (x) => `${x.id.replace("-", " ")} (${x.count})`);
  _fillOpts($("#elExam"), res.facets.exams, "All exams", (x) => x.id, (x) => `${x.name} (${x.count})`);
  _fillOpts($("#elState"), res.facets.states, "All states", (x) => x.state, (x) => `${x.state} (${x.count})`);
  _fillOpts($("#elYear"), res.facets.cutoff_years || [], "Latest cut-off year", (x) => x.year, (x) => `${x.year} cut-offs`);
  const chLabels = { safe: "Safe", target: "Target", reach: "Reach", unlikely: "Difficult at score", holistic: "Own process", unknown: "No level yet" };
  _fillOpts($("#elChance"), res.facets.chances, "All chances", (x) => x.id, (x) => `${chLabels[x.id] || x.id} (${x.count})`);

  $("#elCount").innerHTML = `Showing <b>${EL.items.length}</b> of <b>${res.total.toLocaleString("en-IN")}</b> eligible college courses` +
    (EL.collegeId ? ` · <button class="link-btn" id="elClearCid">Show all colleges</button>` : "") +
    (!res.has_level ? ` · <span class="muted">Log a mock above to see Safe / Target / Reach bands</span>` : "");

  $("#collegeBody").innerHTML = EL.items.length
    ? `<div class="tbl-wrap"><table><thead><tr><th>College / course</th><th>Exam / route</th><th>Closing (latest)</th><th>Fit</th><th>Fee/yr</th><th></th></tr></thead><tbody>${EL.items.map(_collegeRow).join("")}</tbody></table></div>
       <p class="muted" style="margin-top:10px">All colleges shown match your profile eligibility (stream, subjects and exam rules). Cut-offs link to their official sources.</p>`
    : `<div class="empty-fit">No eligible colleges match these filters. Try clearing a filter or ticking <b>All fields for my stream</b>.</div>`;
  $("#elMore").classList.toggle("hidden", !res.has_more);
}
loaders.fit = async () => { await loadColleges(true); };

let elTimer = null;
$("#elQ")?.addEventListener("input", () => { clearTimeout(elTimer); elTimer = setTimeout(() => loadColleges(true).catch((e) => toast(e.message)), 220); });
["goalFilter", "elExam", "elState", "elType", "elChance", "elFee", "elYear", "elSort", "elHome", "elAllGoals"].forEach((id) =>
  $("#" + id)?.addEventListener("change", () => loadColleges(true).catch((e) => toast(e.message))));
$("#elMore")?.addEventListener("click", () => { EL.page++; loadColleges(false).catch((e) => toast(e.message)); });
$("#elClear")?.addEventListener("click", () => {
  ["elQ", "goalFilter", "elExam", "elState", "elType", "elChance", "elFee", "elYear"].forEach((id) => ($("#" + id).value = ""));
  $("#elSort").value = "nirf"; $("#elHome").checked = false; $("#elAllGoals").checked = false; EL.collegeId = "";
  loadColleges(true).catch((e) => toast(e.message));
});
document.addEventListener("click", async (e) => {
  if (e.target.id === "elClearCid") { EL.collegeId = ""; return loadColleges(true); }
  const u = e.target.closest("[data-unsave-el]");
  if (u) {
    await api(`/api/saved-colleges/${u.dataset.unsaveEl}`, { method: "DELETE" });
    SAVED.delete(+u.dataset.unsaveEl);
    u.outerHTML = `<button class="btn secondary sm" data-save="${u.dataset.unsaveEl}" data-b="target">+ Add to list</button>`;
    toast("Removed from your college list");
  }
});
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
    + (pl.test_mode ? `<p class="muted">Cashfree sandbox is enabled. Use Cashfree test credentials to complete a test payment.</p>` : "");
};
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-buy]"); if (!b) return;
  try {
    const o = await api("/api/payments/order", { method: "POST", json: { plan: b.dataset.buy } });
    if (!window.Cashfree) await new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://sdk.cashfree.com/js/v3/cashfree.js";
      script.onload = resolve;
      script.onerror = () => reject(new Error("Could not load Cashfree checkout. Check your connection and try again."));
      document.body.appendChild(script);
    });
    const cashfree = window.Cashfree({ mode: o.environment });
    const result = await cashfree.checkout({ paymentSessionId: o.payment_session_id, redirectTarget: "_self" });
    if (result?.error) toast(result.error.message || "Cashfree checkout could not be opened.");
  } catch (err) { toast(err.message); }
});
$("#deleteBtn").addEventListener("click", async () => {
  if (!confirm("Delete your Kite account, documents and history permanently? This cannot be undone.")) return;
  await api("/api/me/delete", { method: "POST" }); localStorage.clear(); location.reload();
});

// ---------- boot ----------
async function refreshMe() {
  ME = await api("/api/me");
  $("#planPill").textContent = ME.payments ? { free: "Free", pro: "Pro", counselling_pro: "Counselling Pro" }[ME.plan] : "Free"; $("#planPill").classList.remove("hidden");
  $("#consentPill").classList.toggle("hidden", ME.consent_status === "granted");
  if (typeof personalise === "function") { personalise(); narrowForStudent(); }
}
async function boot(to) {
  if (supabaseRecovery) {
    showLanding();
    try {
      await api("/api/auth/recovery-session", { method: "POST", json: supabaseRecovery });
      TOKEN = "supabase-cookie-session";
      localStorage.setItem("kiteToken", TOKEN);
      openAuth("reset", "Choose a new password for your Kite account.");
    } catch (error) {
      openAuth("forgot", error.message);
    }
    return;
  }
  if (resetTok && !TOKEN) { showLanding(); return openAuth("reset"); }
  if (!TOKEN) return route(location.pathname);
  try { await refreshMe(); } catch (e) { localStorage.removeItem("kiteToken"); TOKEN = null; return route(location.pathname); }
  const cashfreeOrderId = new URLSearchParams(location.search).get("cashfree_order_id");
  if (cashfreeOrderId) {
    const cleanUrl = new URL(location.href);
    cleanUrl.searchParams.delete("cashfree_order_id");
    history.replaceState(null, "", cleanUrl.pathname + cleanUrl.search + cleanUrl.hash);
    try {
      const payment = await api("/api/payments/verify", { method: "POST", json: { order_id: cashfreeOrderId } });
      if (payment.status === "PAID") {
        await refreshMe();
        toast("Cashfree confirmed your payment. Your plan is active.");
      } else {
        toast("Cashfree is still confirming your payment. Kite will update your plan when it is confirmed.");
      }
    } catch (error) { toast(error.message); }
  }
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
function renderAutopilot(a) {
  $("#apToggle").checked = !!a.enabled;
  $("#apSub").textContent = a.last_run ? `Last run ${a.last_run.replace("T", " ")} · ${a.enabled ? "runs every day" : "daily runs are off"}` : "Kite checks your whole journey and takes the safe steps for you.";
  $("#apBrief").textContent = a.brief || "";
  $("#apDone").innerHTML = a.done && a.done.length ? a.done.map((d) => `<li>✅ <b>${esc(d.title)}</b><div class="muted">${esc(d.why)}</div></li>`).join("") : `<li class="muted">Nothing new this time. Press Run now after you change something.</li>`;
  $("#apTodo").innerHTML = a.todo.length ? a.todo.slice(0, 4).map((t) => `<div class="action" data-go="${t.tab}"><span class="dot"></span><div><b>${esc(t.title)}</b>${t.auto ? ' <span class="pill">Kite can do this</span>' : ""}<div class="muted">${esc(t.why)}</div></div><span class="go">Go →</span></div>`).join("") : `<p class="muted">You're on track. 🎉</p>`;
}
function renderFitAlert(fc, compact = false) {
  if (!fc || !fc.alert) return "";
  const n = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
  const fmtCut = (c) => (c.closing_last_round == null ? "" : `${c.metric === "percentile" ? (+c.closing_last_round).toFixed(2) + " %ile" : n(c.closing_last_round)} (${c.last_year})`);
  const firstDiff = fc.difficult && fc.difficult[0];
  return `<div class="fit-alert"><div class="row" style="margin:0;align-items:center;gap:8px"><span class="pill bad">Mock score check</span><b>${esc(fc.headline)}</b></div>
    ${fc.difficult.length ? `<h3>Colleges that look difficult at your current score</h3><div class="fl-list">${fc.difficult.map((c) => `<div class="fl-row"><div style="flex:1"><b>${esc(c.college)}</b> <span class="muted">${esc(c.course)}${c.city ? ` · ${esc(c.city)}` : ""}</span>
      <div class="muted">${esc(c.reason)}</div></div>
      <div class="row" style="margin:0;gap:6px">${c.bucket !== "dream" ? `<button class="btn ghost sm" data-aldream="${c.course_id}">Keep as dream</button>` : ""}<button class="btn ghost sm" data-alremove="${c.course_id}">Remove</button></div></div>`).join("")}</div>` : ""}
    ${fc.alternatives && fc.alternatives.length ? `<h3>Other colleges you can get based on your score</h3><div class="fl-list">${fc.alternatives.slice(0, compact ? 4 : 8).map((c) => `<div class="fl-row"><div style="flex:1"><b>${esc(c.college)}</b> <span class="muted">${esc(c.city || c.state || "")}${c.nirf_rank ? ` · NIRF #${c.nirf_rank}` : ""}</span>
      <div class="muted">${esc(c.course)}${c.closing_last_round != null ? ` · closed at ${fmtCut(c)}` : ""} · <span class="band-${c.chance}">${c.chance}</span></div></div>
      <div class="row" style="margin:0;gap:6px"><button class="btn sm secondary" data-alsave="${c.course_id}" data-b="${c.chance === "safe" ? "safe" : "target"}">+ Add</button>${firstDiff && fc.difficult.length === 1 ? `<button class="btn sm ghost" data-alswap="${c.course_id}" data-drop="${firstDiff.course_id}" data-b="${c.chance === "safe" ? "safe" : "target"}">Swap</button>` : ""}</div></div>`).join("")}</div>` : ""}
    <div class="row" style="margin:6px 0 0"><a href="/explore/colleges" class="btn ghost sm">Browse all colleges at your score →</a></div></div>`;
}
async function loadMyColleges() {
  const d = await api("/api/saved-colleges");
  $("#myCollegesCount").textContent = d.colleges.length ? `${d.counts.dream} dream · ${d.counts.target} target · ${d.counts.safe} safe` : "";
  const chanceTxt = { safe: "safe at your level", target: "target at your level", reach: "a reach", unlikely: "difficult at your score", holistic: "no rank cut-off", unknown: "no cut-off data" };
  const alertHtml = renderFitAlert(d.fit_check);
  $("#myColleges").innerHTML = alertHtml + (d.colleges.length ? `<div class="mc-grid">${["dream", "target", "safe"].map((b) => `<div class="mc-col"><div class="mc-h">${BUCKET[b]}</div>${d.colleges.filter((c) => c.bucket === b).map((c) => `<div class="mc">
      <b>${esc(c.college)}</b><div class="muted">${esc(c.course)} · ${esc(c.city || "")}</div>
      <div class="muted">${c.chance ? "Kite: " + esc(chanceTxt[c.chance] || c.chance) : ""}${c.closing != null ? ` · closed at ${c.metric === "percentile" ? (+c.closing).toFixed(2) + " %ile" : Math.round(c.closing).toLocaleString("en-IN")} (${c.last_year})` : ""}${c.added_by === "kite" ? ' · <span class="pill">added by Autopilot</span>' : ""}</div>
      <div class="row mc-act"><label class="cmp-chk"><input type="checkbox" data-cmp="${c.course_id}" ${CMP.has(c.course_id) ? "checked" : ""}> compare</label><select data-bucket="${c.course_id}">${Object.entries(BUCKET).map(([k, v]) => `<option value="${k}" ${k === c.bucket ? "selected" : ""}>${v}</option>`).join("")}</select><button class="btn ghost" data-unsave="${c.course_id}">Remove</button></div></div>`).join("") || '<p class="muted">None yet</p>'}</div>`).join("")}</div>`
    : `No colleges saved yet. Browse and add from <a href="/explore/colleges">All eligible colleges</a>, or press <b>Run now</b> for starter suggestions.`);
}
$("#apRun").addEventListener("click", async () => {
  const b = $("#apRun"); b.disabled = true; b.textContent = "Working…";
  try { const a = await api("/api/autopilot/run", { method: "POST" }); a.last_run = "just now"; renderAutopilot(a); toast(a.done.length ? `Autopilot did ${a.done.length} thing(s) for you` : "Checked: nothing new to do"); await refreshMe(); loaders.home(true); }
  catch (err) { toast(err.message); } finally { b.disabled = false; b.textContent = "Run now"; }
});
$("#apToggle").addEventListener("change", async (e) => { await api("/api/autopilot/toggle", { method: "POST", json: { on: e.target.checked } }); toast(e.target.checked ? "Autopilot will check your journey every day" : "Daily Autopilot is off"); });
document.addEventListener("change", async (e) => { const s = e.target.closest("[data-bucket]"); if (s) { await api(`/api/saved-colleges/${s.dataset.bucket}`, { method: "POST", json: { bucket: s.value } }); loadMyColleges(); } });
document.addEventListener("click", async (e) => {
  const u = e.target.closest("[data-unsave]"); if (u) { await api(`/api/saved-colleges/${u.dataset.unsave}`, { method: "DELETE" }); toast("Removed from your list"); loadMyColleges(); loadPlanB().catch(() => {}); }
  const s = e.target.closest("[data-save]");
  if (s) { await api(`/api/saved-colleges/${s.dataset.save}`, { method: "POST", json: { bucket: s.dataset.b } }); SAVED.add(+s.dataset.save); s.outerHTML = `<button class="btn ghost sm" data-unsave-el="${s.dataset.save}">✓ In list · Remove</button>`; toast(`Saved to your list as ${BUCKET[s.dataset.b]}`); }
  const ar = e.target.closest("[data-alremove]");
  if (ar) { await api(`/api/saved-colleges/${ar.dataset.alremove}`, { method: "DELETE" }); toast("Removed from your list"); loadMyColleges(); loadPlanB().catch(() => {}); loadFlow(true); }
  const ad = e.target.closest("[data-aldream]");
  if (ad) { await api(`/api/saved-colleges/${ad.dataset.aldream}`, { method: "POST", json: { bucket: "dream" } }); toast("Moved to Dream"); loadMyColleges(); loadPlanB().catch(() => {}); }
  const as = e.target.closest("[data-alsave]");
  if (as) { await api(`/api/saved-colleges/${as.dataset.alsave}`, { method: "POST", json: { bucket: as.dataset.b || "target" } }); toast("Added to your college list"); loadMyColleges(); loadPlanB().catch(() => {}); loadFlow(true); }
  const aw = e.target.closest("[data-alswap]");
  if (aw) {
    await api(`/api/saved-colleges/${aw.dataset.alswap}`, { method: "POST", json: { bucket: aw.dataset.b || "target" } });
    await api(`/api/saved-colleges/${aw.dataset.drop}`, { method: "DELETE" });
    toast("Swapped college in your list"); loadMyColleges(); loadPlanB().catch(() => {}); loadFlow(true);
  }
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
  const answeredKey = ASK?.key;
  const f = new FormData(e.target), value = ASK.type === "multi" ? f.getAll("ask") : f.get("ask");
  try {
    const d = await api("/api/answer", { method: "POST", json: { key: answeredKey, value } });
    toast("Saved ✓"); await refreshMe();
    if (answeredKey?.startsWith("stage_")) {
      await loaders.home(true);
    } else {
      await loadAsk(d);
      if (["exams", "marks_12", "branches", "category", "domicile_state"].includes(answeredKey)) loaders.home();
    }
  } catch (err) { toast(err.message); }
});
$("#askSkip").addEventListener("click", async () => { const d = await api("/api/answer", { method: "POST", json: { key: ASK.key, skip: true } }); loadAsk(d); });
loaders.home = async (skipAp) => {
  const j = await api("/api/journey");
  renderHomeDiscovery(j);
  if (!EXAMS.length) EXAMS = await api("/api/exams");
  if (!skipAp) api("/api/autopilot").then(renderAutopilot).catch(() => {});
  await loadFlow().catch(() => {});
  loadTiles().catch(() => {}); loadPlanB().catch(() => {}); loadAsk().catch(() => {}); loadCheckpoints().catch(() => {});
  const ten = (ME.class_level || 12) <= 10;
  const mockStage = ME.prefs?.stage === "mocks";
  $("#myCollegesCard").classList.toggle("hidden", ten || (mockStage && !j.saved_colleges));
  $("#homeShortlistCard").classList.toggle("hidden", mockStage && !j.shortlist.length);
  if (!ten && (!mockStage || j.saved_colleges)) loadMyColleges().catch(() => {});
  const h = new Date().getHours();
  $("#helloName").textContent = `${h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"}${ME.name ? ", " + ME.name.split(" ")[0] : ""} 👋`;
  $("#helloSub").textContent = ten ? `Class ${ME.class_level} · choosing what comes next` : `${ME.stream || ""} · Class ${ME.class_level || "–"} · ${(ME.goals || []).join(", ") || "exploring"}`;
  $("#homeShortlist").innerHTML = j.shortlist.length ? `<ul class="list">${j.shortlist.map((p) => `<li><b>${esc(p.name)}</b><div class="muted">${esc(p.field)} · ${esc(p.duration)}</div></li>`).join("")}</ul>`
    : `Nothing yet. <a href="#" data-go="explore">Explore your options →</a>`;
  const ev = (await api("/api/calendar")).filter((e) => (e.end_date || e.date) >= new Date().toISOString().slice(0, 10)).slice(0, 5);
  $("#homeDates").innerHTML = ev.length && j.my_exams.length ? ev.map((e) => `<li><span class="date">${fmtDate(e.end_date || e.date)}</span> ${esc(e.title)} ${e.confirmed ? "" : '<span class="pill warn">expected</span>'}</li>`).join("")
    : `<li class="muted">Track your exams to see dates here.</li>`;
};
function renderHomeDiscovery(j) {
  const ten = (ME.class_level || 12) <= 10;
  const choices = Object.entries(INTERESTS);
  $("#homeDiscoveryChoices").innerHTML = choices.map(([id, label]) => chip("homeInterest", id, label)).join("");
  const selected = new Set(Array.isArray(ME.interests) ? ME.interests : []);
  $$("#homeDiscoveryChoices [name=homeInterest]").forEach((input) => {
    input.checked = selected.has(input.value);
    input.disabled = ME.consent_status !== "granted";
  });
  const canEdit = ME.consent_status === "granted";
  $("#homeDiscoverySave").disabled = !canEdit;
  $("#homeDiscoveryConsent").classList.toggle("hidden", canEdit);
  $("#homeDiscoveryTitle").textContent = ten ? "What could you explore after Class 10?" : "What else are you curious about?";
  $("#homeDiscoveryIntro").textContent = "Your interests are clues, not a decision. Pick what sounds fun and see which real careers and courses it could lead to.";
  const ideas = ten
    ? (j.top_streams || []).map((p) => `<article class="fl-opt"><span class="pill">A route after Class 10</span><b>${esc(p.icon || "")} ${esc(p.name)}</b>
        ${p.why?.length ? `<div class="muted">${esc(p.why.join("; "))}</div>` : ""}
        <button class="btn ghost sm" data-go="explore">Explore this route →</button></article>`).join("")
    : (j.discovery_suggestions || []).map((p) => `<article class="fl-opt"><span class="pill">${p.match > 0 ? "Fits your interests and goals" : "A place to start"}</span><b>${esc(p.name)}</b>
        <div class="muted">${esc(p.field)} · ${esc(p.duration)}</div><div class="muted">Could lead to: ${esc(p.careers.slice(0, 2).join(", "))}</div>
        <button class="btn ghost sm" data-cpath="${esc(p.id)}">See a possible route →</button></article>`).join("");
  $("#homeDiscoveryPaths").innerHTML = ideas || `<p class="muted">Browse all the career paths and courses Kite has mapped.</p>`;
}
document.addEventListener("click", async (e) => {
  if (!e.target.closest("#homeDiscoverySave")) return;
  const interests = $$("#homeDiscoveryChoices [name=homeInterest]:checked").map((input) => input.value);
  if (!interests.length) return toast("Pick at least one interest");
  try {
    await api("/api/me", { method: "PATCH", json: { interests } });
    await refreshMe();
    await loaders.home(true);
    toast("Interests updated. Here are some new paths to explore.");
  } catch (err) { toast(err.message); }
});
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
      <div class="tags">${o.exam_names.map((e) => e.official_url ? `<a href="${esc(e.official_url)}" target="_blank" rel="noopener">${esc(e.name)} ↗</a>` : `<span>${esc(e.name)}</span>`).join("") || "<span>No shared exam mapped</span>"}</div>
      <div class="muted">${esc(o.admission_guidance)}</div>
      <div class="muted">Leads to: ${esc(o.careers.slice(0, 4).join(", "))}</div>${o.note ? `<div class="muted">ℹ️ ${esc(o.note)}</div>` : ""}
      <div class="row">${o.shortlisted ? `<button class="btn ghost" data-unshort="${o.id}">✓ Shortlisted</button>` : `<button class="btn secondary" data-short="${o.id}">+ Shortlist</button>`}
      <button class="btn ghost" data-cpath="${o.id}">10-year path</button><a class="btn ghost" href="/explore/colleges" data-tab="explore" data-sub="colleges">Find colleges</a><button class="btn ghost" data-ask="Tell me about ${esc(o.name.split(" (")[0])} after 12th">Ask Kite</button></div></div>`).join("")}</div>`).join("")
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
    await api(`/api/shortlist/${a.dataset.short}`, { method: "POST" });
    toast("Course shortlisted. Choose which entry routes to track when you're ready."); await refreshMe(); loaders.explore();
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
  const nm = (id) => esc((EXAMS.find((x) => x.id === id) || {}).name || id);
  $("#mockExam").innerHTML = `<option value="">Choose an exam</option>${(p.exam_options || []).map((e) => `<option value="${esc(e.id)}" data-tracked="${e.tracked ? "1" : "0"}" data-max="${e.max_score || ""}">${esc(e.name)}</option>`).join("")}`;
  const defaultExam = exam || (p.exam_id && p.exam_id !== "combined" ? p.exam_id : p.mine[0] || "");
  $("#mockExam").value = defaultExam;
  $("#mockMax").value = $("#mockExam").selectedOptions[0]?.dataset.max || "";
  $("#mockDate").value = "";
  const m = p.mocks;
  $("#mockBody").innerHTML = m.tests.length ? `<div class="spark">${m.tests.slice(-12).map((t) => `<i style="height:${t.percent}%" title="${t.taken_on}: ${t.percent}%"></i>`).join("")}</div>
    <p>Latest <b>${m.latest_percent}%</b> · best ${m.best_percent}%${m.trend ? ` · trend <b>${m.trend}</b>` : ""}</p><p class="muted">${esc(m.advice)}</p>
    <ul class="list">${m.tests.slice().reverse().map((t) => `<li><b>${esc(t.notes || "Mock test")}</b> · ${nm(t.exam_id)} · ${esc(t.taken_on || "")} · ${t.score}/${t.max_score}${t.percent == null ? "" : ` (${t.percent}%)`}
      ${Object.keys(t.subject_scores || {}).length ? `<div class="muted">${Object.entries(t.subject_scores).map(([s, v]) => `${esc(s)} ${Array.isArray(v) ? `${v[0]}/${v[1]}` : esc(String(v))}`).join(" · ")}</div>` : ""}</li>`).join("")}</ul>` : "<p class='muted'>No mocks logged yet.</p>";
  const cutoffValue = (c) => c.metric === "percentile" ? `${Number(c.closing).toFixed(2)} percentile`
    : c.metric === "score" ? `${c.closing} marks` : `rank ${Number(c.closing).toLocaleString("en-IN")}`;
  $("#mockCutoffs").innerHTML = p.cutoffs?.length ? `<h3>Official prior-year cut-offs</h3>
    <p class="muted">These are sourced closing cut-offs for your selected exam(s). A chance comparison is shown only when Kite has a score-to-rank or percentile model for that exam.</p>
    <div class="fl-list">${p.cutoffs.map((c) => `<div class="fl-row"><div style="flex:1"><b>${esc(c.college)}</b> · ${esc(c.course)}
      <div class="muted">${nm(c.exam_id)} · closed at ${cutoffValue(c)} · ${esc(String(c.year))}${c.round ? ` · Round ${esc(String(c.round))}` : ""}${c.quota ? ` · ${esc(c.quota)}` : ""}${c.comparable && c.chance !== "unknown" ? ` · ${esc(c.chance)}` : " · reference only"}</div></div>
      <a href="${esc(c.source_url)}" target="_blank" rel="noopener">Official source</a></div>`).join("")}</div>
    <a class="muted" href="/explore/colleges">Browse all college cut-offs →</a>` : p.exam_id ? "<p class='muted'>No verified prior-year cut-offs are available for this exam yet. Kite won't invent a cutoff or estimate.</p>" : "";
  $("#sylBody").innerHTML = p.syllabus ? Object.entries(p.syllabus.subjects).map(([s, t]) => `<h3>${esc(s)}</h3><div class="muted">${esc(t.join(" · "))}</div>`).join("")
    + `<h3>Free resources</h3><ul>${p.syllabus.resources.map(([n, u]) => `<li><a href="${u}" target="_blank">${esc(n)}</a></li>`).join("")}</ul><p class="muted">${esc(p.syllabus.note)}</p>`
    : p.exam_id ? "No syllabus outline is available for this exam yet. Mock scores and available cut-offs can still be tracked." : "Pick an exam.";
};
document.addEventListener("change", (e) => {
  if (e.target.id === "mockExam") $("#mockMax").value = e.target.selectedOptions[0]?.dataset.max || "";
  if (e.target.id === "flowMockExam") $("#flowMockMax").value = e.target.selectedOptions[0]?.dataset.max || "";
});
$("#mockLog").addEventListener("click", async () => {
  const exam = $("#mockExam").value, option = $("#mockExam").selectedOptions[0];
  if (!exam) return toast("Choose the exam for this mock");
  if ($("#mockScore").value === "" || $("#mockMax").value === "") return toast("Enter your score and the test's maximum marks");
  try {
    if (option.dataset.tracked !== "1") await api(`/api/my-exams/${encodeURIComponent(exam)}`, { method: "POST" });
    await api("/api/prep/mock", { method: "POST", json: { exam_id: exam, score: +$("#mockScore").value, max_score: +$("#mockMax").value,
      subject_scores: parseSubj($("#mockSubj").value), taken_on: $("#mockDate").value || undefined, notes: $("#mockName").value.trim() || undefined } });
    toast("Mock logged 📈"); await loaders.prep(exam); $("#mockScore").value = ""; $("#mockName").value = ""; $("#mockSubj").value = "";
  } catch (e) { toast(e.message); }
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
  return;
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
    const G2C = { technology: "Engineering", "health-sciences": "Medical", pharmacy: "Pharmacy", law: "Law", management: "Management", design: "Architecture", agriculture: "Agriculture" };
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
    <div class="dc-tags">${other}${x.college_id ? `<a href="/explore/colleges" data-dircollege="${esc(x.college_id)}" class="mini kite" style="text-decoration:none">🪁 View courses &amp; add →</a>` : ""}</div></div>
    <label class="dc-cmp"><input type="checkbox" data-cmp="${x.id}" data-name="${esc(x.name)}" ${checked}> Compare</label></div>`;
}
document.addEventListener("click", (e) => {
  const dc = e.target.closest("[data-dircollege]");
  if (dc) { EL.collegeId = dc.dataset.dircollege; EL.mode = "all"; }
});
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
          <div class="facts"><div><span class="muted">Mocks logged</span><b>${h.prep.mocks}</b></div>
          <div><span class="muted">Latest mock</span><b>${h.prep.latest_percent != null ? h.prep.latest_percent + "%" : "–"}</b></div>
          ${h.prediction ? `<div><span class="muted">Likely rank now</span><b>${h.prediction.estimate.percentile != null ? h.prediction.estimate.percentile.toFixed(1) + " %ile" : "~" + Math.round(h.prediction.estimate.rank).toLocaleString("en-IN")}</b></div><div><span class="muted">Colleges in reach</span><b>${h.prediction.colleges_reached}</b></div>` : ""}</div>
          <div class="row" style="margin:6px 0 0"><a class="btn secondary sm" href="/prep/mocks">Track mock scores</a></div></div>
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
    { id: "lists", label: "My lists", has: ["#homeShortlist", "#myCollegesCard"] }],
  explore: [{ id: "careers", label: "Careers and streams", has: ["#after10Card", "#exBody"] },
    { id: "route", label: "My route", has: ["#planBody"] },
    { id: "colleges", label: "Colleges for me", has: ["#fitCard"], only: 11 },
    { id: "money", label: "Scholarships and fees", has: ["#scholBody", "#loanCard"] }],
  prep: [{ id: "mocks", label: "Mock tests", has: ["#mockBody"] },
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
  dash.innerHTML = '<div class="flow-col"><section class="card home-discovery"><span class="pill">Career discovery</span><h2 id="homeDiscoveryTitle"></h2><p class="muted" id="homeDiscoveryIntro"></p><h3>Take a quick interest quiz</h3><div class="chips home-discovery-choices" id="homeDiscoveryChoices"></div><p class="muted hidden" id="homeDiscoveryConsent">Interest changes are paused until parent consent is approved.</p><div class="row"><button class="btn sm" id="homeDiscoverySave">Show me possibilities</button><a class="btn ghost sm" href="/explore" data-tab="explore">Explore all paths</a><button class="btn ghost sm" data-ask="What other careers could match my interests?">Ask Kite</button></div><div class="fl-grid home-discovery-paths" id="homeDiscoveryPaths"></div></section><div class="card planb hidden" id="planBCard"></div><div class="card flow-card" id="flowCard"><p class="muted">Loading your steps…</p></div></div><div class="side-col" id="sideCol"></div>';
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
  if (sc && sc.prep && !has("exams")) sc.prep = null;  // prep scores belong after the student reaches exam tracking
  if (!has("documents")) vault = null;
  if (!has("forms")) forms = null;
  if (!has("colleges") || !d.saved_colleges) d.saved_colleges = null;
  const t = [];
  if (d.next) t.push({ big: d.next.days <= 0 ? "Today" : d.next.days, unit: d.next.days > 0 ? "days" : "", label: d.next.title, sub: d.next.exam + (d.next.confirmed ? "" : " · expected"), href: `/exam/${d.next.exam_id}`, hot: d.next.days <= 14 });

  if (sc && sc.prep) t.push({ big: sc.prep.score, unit: "/100", label: "Prep level", sub: sc.prep.band, href: "/home/progress" });
  if (sc && (ten || has("exams"))) t.push({ big: sc.readiness.score, unit: "/100", label: ten ? "Class 10 readiness" : "Journey readiness", sub: sc.readiness.band, href: "/home/progress" });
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
const GOAL_ROUTES = { technology: ["MHT-CET CAP"], "health-sciences": ["CSAS"], pharmacy: ["CSAS", "MHT-CET CAP"], law: ["CLAT", "CSAS"], commerce: ["CSAS"], management: ["CSAS"], "liberal-arts": ["CSAS"], science: ["CSAS"], agriculture: ["CSAS"], education: ["CSAS"], hospitality: ["CSAS"], design: ["CSAS"] };
function narrowSelect(sel, allowed) {
  if (!sel || !allowed.size) return;
  [...sel.options].forEach((o) => { o.hidden = !allowed.has(o.value || o.text); o.disabled = o.hidden; });
  if (sel.selectedOptions[0]?.hidden) { const first = [...sel.options].find((o) => !o.hidden); if (first) sel.value = first.value || first.text; }
}
function narrowForStudent() {
  if (!ME) return;
  const goals = (ME.goals && ME.goals.length) ? ME.goals : (STREAM_GOALS[ME.stream] || []);
  const rt = new Set(goals.flatMap((g) => GOAL_ROUTES[g] || []));
  narrowSelect($("#cRoute"), rt);
  const exams = new Set([...(rt.has("CSAS") ? ["cuet-ug"] : []), ...(rt.has("MHT-CET CAP") ? ["mht-cet"] : []), ...(rt.has("CLAT") ? ["clat"] : [])]);
  narrowSelect($("#cExam"), exams);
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
const STEP_LINK = { interests: "/explore", shortlist: "/explore", exams: "/dates/exams", prep: "/prep", colleges: "/home/lists", plan: "/prep", level: "/prep/mocks",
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
  $("#flowCard").innerHTML = `<div class="flow-head"><div><h2 style="margin:0">Your journey, one step at a time</h2><div class="muted">Step ${Math.min(f.stage + 1, f.total)} of ${f.total} · ${f.done} done</div></div>
    <div class="flow-bar"><i style="width:${Math.round(100 * f.done / f.total)}%"></i></div></div>
    ${f.mock_review ? `<div class="vs-panel">${flowMockReview(f.mock_review)}</div>` : ""}
    <ol class="vflow">${f.steps.map((x, i) => `<li class="vs ${x.state}"><span class="mk">${x.state === "done" ? "✓" : x.state === "locked" ? "🔒" : x.state === "later" ? "⏳" : i + 1}</span>
      <div class="vs-body"><div class="vs-h"><b>${esc(x.title)}</b>${x.state === "done" ? `<a class="muted vs-edit" href="${STEP_LINK[x.id] || "/home"}">change</a>` : ""}</div>
        <div class="muted vs-why">${x.state === "later" ? "Later: when your exam is within 4 months, or to check chances on saved colleges" : x.state === "locked" ? "Unlocks after the step above" : esc(x.why)}</div>
        ${x.state === "current" ? `<div class="vs-panel">${flowPanel(f.panel)}</div><button class="link-btn" data-fskip="${x.id}">Skip this step for now</button>` : ""}</div></li>`).join("")}</ol>`;
}
function flowMockReview(p) {
  const c = p.cutoff_check;
  const result = c && (c.status === "within_cutoffs" ? "Some current courses are within recent cut-off ranges."
    : c.status === "below_cutoffs" ? "Your current mock results are below recent cut-offs for the shortlisted courses."
      : c.cutoffs?.length ? "Official cut-offs are listed below; score comparisons aren't available for every exam."
        : "No comparable official cut-off data is available for this mock yet.");
  const cutoffValue = (x) => x.metric === "percentile" ? `${Number(x.closing).toFixed(2)} percentile`
    : x.metric === "score" ? `${x.closing} marks` : `rank ${Number(x.closing).toLocaleString("en-IN")}`;
  return `${c ? `<div class="fl-cutoff-check"><b>Mock score and cut-off check</b><div>${result}</div>
    <div class="muted">${c.assessed_count ? `${c.good_fit_count} safe/target matches from ${c.assessed_count} score-assessed courses. ` : ""}Prior-year cut-offs are guidance, not guarantees.</div>
    ${c.sources.map((s) => `<a class="muted" href="${esc(s.url)}" target="_blank" rel="noopener">Official ${esc(s.year)} cut-off source</a>`).join(" · ")}</div>` : ""}
    ${c?.cutoffs?.length ? `<div class="fl-cutoff-check"><b>Recent official cut-offs</b>${c.cutoffs.map((x) => `<div class="fl-row"><div style="flex:1"><b>${esc(x.college)}</b> · ${esc(x.course)}
      <div class="muted">${esc(x.exam_id)} · ${cutoffValue(x)} · ${esc(String(x.year))}${x.quota ? ` · ${esc(x.quota)}` : ""}${x.comparable && x.chance !== "unknown" ? ` · ${esc(x.chance)}` : " · reference only"}</div></div>
      <a href="${esc(x.source_url)}" target="_blank" rel="noopener">Source</a></div>`).join("")}<a class="muted" href="/explore/colleges">Browse all college cut-offs →</a></div>` : ""}
    ${p.alternative_courses.length ? `<div class="fl-alternatives"><b>Other courses you can explore</b><div class="fl-list">${p.alternative_courses.map((o) => `<div class="fl-row"><div style="flex:1"><b>${esc(o.name)}</b><div class="muted">${esc(o.field)} · ${esc(o.duration)}</div></div><button class="btn sm secondary" data-faltshort="${o.id}">Add course</button></div>`).join("")}</div><a class="muted" href="/explore">Explore all course options →</a></div>` : ""}
    ${p.explore_other_options ? `<a class="muted" href="/explore">Explore all course options →</a>` : ""}`;
}
function flowPanel(p) {
  const n = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
  switch (p.kind) {
    case "interests": return `<p class="muted" style="margin:0 0 8px">Start with the discovery quiz above. Your interests help Kite surface careers and courses you might not have considered.</p>
      <a class="btn sm secondary" href="#homeDiscoveryChoices">Choose your interests</a>`;
    case "shortlist": {
      const card = (o) => `<div class="fl-opt ${o.shortlisted ? "on" : ""}" data-name="${esc((o.name + " " + o.field + " " + o.careers.join(" ")).toLowerCase())}"><b>${o.fit ? "⭐ " : ""}${esc(o.name)}</b><div class="muted">${esc(o.duration)} · ${esc(o.careers.join(", "))}</div>
        ${o.exams.length ? `<div class="tags">${o.exams.map((e) => `<span>${esc(e)}</span>`).join("")}</div>` : ""}
        <div class="row" style="margin:0;gap:6px"><button class="btn sm ${o.shortlisted ? "ghost" : "secondary"}" data-fshort="${o.id}" data-on="${o.shortlisted ? 1 : 0}">${o.shortlisted ? "✓ Shortlisted" : "+ Shortlist"}</button><button class="btn sm ghost" data-cpath="${o.id}">10-year path</button></div></div>`;
      const first = p.options.slice(0, 8), rest = p.options.slice(8);
      return `<p class="muted" style="margin:0 0 8px">Explore at your own pace and shortlist anything that catches your eye. ⭐ = connects with what you told Kite. <b id="flShortCount">${p.count} shortlisted.</b></p>
        <input id="flSearch" placeholder="Search courses: law, design, pilot, CA…" style="margin-bottom:10px">
        <div class="fl-grid" id="flOpts">${first.map(card).join("")}</div>
        ${rest.length ? `<div class="fl-grid hidden" id="flMore">${rest.map(card).join("")}</div><button class="link-btn" id="flShowAll">Show all ${p.options.length} courses for your stream</button>` : ""}
        <div class="row" style="margin:12px 0 0"><button class="btn sm" id="fShortOk" ${p.count ? "" : "disabled"}>Done shortlisting (${p.count}) →</button><span class="muted">You can add more later from Explore</span></div>`;
    }
    case "exams": {
      const prompt = "Exams connected to your shortlisted courses. Track the ones you plan to take.";
      const examContent = `<div class="fl-list">${p.exams.map((e) => `<div class="fl-row"><div style="flex:1"><b>${esc(e.name)}</b>${e.for.length ? ` <span class="muted">for ${esc(e.for.join(", "))}</span>` : ""}
        <div class="muted">${e.next ? `Next: ${esc(e.next.title)} · ${fmtDate(e.next.d)}` : "Dates not announced yet"}</div></div>
        ${e.tracked ? `<span class="pill ok">✓ Tracking</span>`
          : `<button class="btn sm secondary" data-ftrack="${e.id}">+ Track</button>`}</div>`).join("")}</div>
      `;
      return p.exams.length ? `<p class="muted" style="margin:0 0 8px">${prompt}</p>${examContent}`
        : `<p class="muted">No exam options found for your selected courses yet. <a href="/dates/exams">Browse all exams →</a></p>`;
    }
    case "prep": return `<p class="muted">Use your tracked exams' syllabi, official resources and mock tests to prepare at your own pace.</p>
      <div class="muted">${p.exams.length ? `Tracking ${p.exams.length} exam${p.exams.length === 1 ? "" : "s"} · ${p.mocks} mock score${p.mocks === 1 ? "" : "s"} logged` : "Track an exam first to see its preparation resources."}</div>
      <a class="btn sm secondary" href="/prep">Explore preparation tools →</a>`;
    case "colleges": {
      const crow = (c, mine) => {
        const priv = /private|deemed/i.test(c.type || "");
        const meta = mine
          ? `${c.added_by === "kite" ? "added by Kite" : "added by you"}${c.chance && c.chance !== "unknown" ? ` · <span class="band-${c.chance}">${esc(c.chance)}</span>` : ""}${c.closing_last_round != null ? ` · closed at ${c.metric === "percentile" ? (+c.closing_last_round).toFixed(2) + " %ile" : n(c.closing_last_round)} (${c.last_year})` : ""}`
          : `${c.closing_last_round == null ? (c.metric === "holistic" ? "own admission process" : `through ${esc(c.route || "its own process")}`) : `closed at ${c.metric === "percentile" ? (+c.closing_last_round).toFixed(2) + " %ile" : n(c.closing_last_round)} (${c.last_year})`}${c.chance && c.chance !== "unknown" ? ` · <span class="band-${c.chance}">${esc(c.chance)}</span>` : ""}`;
        return `<div class="fl-row" ${mine ? "" : `data-fc-row data-q="${esc((c.college + " " + (c.city || "") + " " + (c.state || "") + " " + c.course + " " + (c.route || "")).toLowerCase())}" data-exam="${esc(c.exam_id || "")}" data-type="${priv ? "private" : "government"}" data-state="${esc(c.state || "")}"`}>
          <div style="flex:1"><b>${esc(c.college)}</b> <span class="muted">${esc(c.city || c.state || "")}${c.nirf_rank ? ` · NIRF #${c.nirf_rank}` : ""}</span>
            <div class="muted">${esc(c.course)} · ${meta}</div></div>
          ${mine ? `<div class="row" style="margin:0;gap:6px"><select data-fbucket="${c.course_id}" style="width:auto;padding:5px 8px;font-size:12.5px">${Object.entries(BUCKET).map(([k, v]) => `<option value="${k}" ${k === c.bucket ? "selected" : ""}>${v}</option>`).join("")}</select><button class="btn sm ghost" data-fremove="${c.course_id}">Remove</button></div>`
                 : `<button class="btn sm secondary" data-fsave="${c.course_id}" data-b="${{ reach: "dream", safe: "safe" }[c.chance] || "target"}">+ Add</button>`}</div>`;
      };
      const firstSugg = p.colleges.slice(0, 12), restSugg = p.colleges.slice(12);
      return `<p class="muted" style="margin:0 0 8px">Choose the colleges you want to keep. Kite shows eligible options and you decide the final list; saved colleges can always be changed later.</p>
        ${renderFitAlert(p.fit_check, true)}
        ${p.mine.length ? `<div class="row" style="justify-content:space-between;margin:4px 0 8px"><b>Your selected list (${p.mine.length})</b></div>
          <div class="fl-list">${p.mine.map((c) => crow(c, true)).join("")}</div>` : `<p class="muted">No colleges selected yet — add at least 3 below or from the complete list.</p>`}
        ${p.exams.length ? `<div class="fl-exams">🎯 Entrance exams for these colleges (Kite tracks them for you): ${p.exams.map((e) => `<a href="/exam/${e.id}" class="pill ${e.tracked ? "ok" : ""}">${e.tracked ? "✓ " : ""}${esc(e.name)}</a>`).join(" ")}</div>` : ""}
        ${p.colleges.length ? `<div class="fl-sugg" style="margin-top:12px">
          <div class="row" style="justify-content:space-between;margin:0"><b>Eligible colleges you can add (${p.colleges.length} suggestions)</b>
            <a href="/explore/colleges" class="btn sm ghost">See complete list (${(p.total_eligible || p.colleges.length).toLocaleString("en-IN")}) →</a></div>
          <div class="fl-col-tools">
            <input id="flColSearch" placeholder="Filter suggestions: IIT, NIT, Mumbai, CSE…" style="flex:1;min-width:180px">
            <select id="flColExam"><option value="">All exams</option>${(p.exam_options || []).map((e) => `<option value="${esc(e.id)}">${esc(e.name)}</option>`).join("")}</select>
            <select id="flColType"><option value="">Govt &amp; Private</option><option value="government">Govt only</option><option value="private">Private</option></select>
            ${ME && ME.domicile_state ? `<label class="chip" style="margin:0"><input type="checkbox" id="flColHome"><span>${esc(ME.domicile_state)}</span></label>` : ""}
          </div>
          <div class="fl-list fl-scroll" id="flColList">${firstSugg.map((c) => crow(c, false)).join("")}${restSugg.length ? `<div id="flColRest" class="hidden" style="display:grid;gap:8px">${restSugg.map((c) => crow(c, false)).join("")}</div>` : ""}</div>
          ${restSugg.length ? `<button class="link-btn" id="flColMore" type="button">Show all ${p.colleges.length} suggestions</button>` : ""}
        </div>` : ""}
        <div class="row" style="margin:12px 0 0"><button class="btn sm" id="fCollegesOk" ${p.saved < 3 ? "disabled" : ""}>Looks good, continue →</button>${p.saved < 3 ? `<span class="muted">Keep at least 3 colleges</span>` : ""}<a href="/explore/colleges" class="btn sm secondary">See all eligible colleges with filters →</a><a href="/colleges" class="muted">NIRF directory →</a></div>`;
    }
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
    const sh = t.closest("[data-fshort]");
    if (sh) {  // toggle in place so the student can keep shortlisting without the list jumping around
      const on = sh.dataset.on === "1";
      await api(`/api/shortlist/${sh.dataset.fshort}`, { method: on ? "DELETE" : "POST" });
      sh.dataset.on = on ? "0" : "1"; sh.textContent = on ? "+ Shortlist" : "✓ Shortlisted"; sh.className = `btn sm ${on ? "secondary" : "ghost"}`;
      sh.closest(".fl-opt").classList.toggle("on", !on);
      const n = $$("#flowCard [data-fshort][data-on='1']").length, ok = $("#fShortOk"), sc = $("#flShortCount");
      if (sc) sc.textContent = `${n} shortlisted.`;
      if (ok) { ok.disabled = !n; ok.textContent = `Done shortlisting (${n}) →`; }
      return;
    }
    const tr = t.closest("[data-ftrack]");
    if (tr) { await api(`/api/my-exams/${tr.dataset.ftrack}`, { method: "POST" }); toast("Tracking: dates and reminders on"); await refreshMe(); return loadFlow(); }
    const alt = t.closest("[data-faltshort]");
    if (alt) { await api(`/api/shortlist/${alt.dataset.faltshort}`, { method: "POST" }); toast("Course added to your shortlist"); return loadFlow(true); }
    if (t.id === "flShowAll") { $("#flMore").classList.remove("hidden"); t.remove(); return; }
    if (t.id === "fShortOk") { FLOW = await api("/api/flow/shortlist-ok", { method: "POST" }); renderFlow(); gateMenus(); loadTiles().catch(() => {}); return toast("Kite is building your college list from these courses"); }
    const rm = t.closest("[data-fremove]");
    if (rm) { await api(`/api/saved-colleges/${rm.dataset.fremove}`, { method: "DELETE" }); toast("Removed. Kite won't add it back."); return loadFlow(true); }
    if (t.id === "flColMore") { const r = $("#flColRest"); if (r) { r.classList.remove("hidden"); r.style.display = "grid"; } t.remove(); return; }
    if (t.id === "fCollegesOk") { FLOW = await api("/api/flow/colleges-ok", { method: "POST" }); await refreshMe(); renderFlow(); gateMenus(); loadTiles().catch(() => {}); return toast("Great. Kite is tracking the exams for your colleges"); }
    const sv = t.closest("[data-fsave]");
    if (sv) { await api(`/api/saved-colleges/${sv.dataset.fsave}`, { method: "POST", json: { bucket: sv.dataset.b || "target" } }); toast("Added to your college list"); return loadFlow(true); }
    const flowMockSave = t.closest("[data-fmock-save]");
    if (flowMockSave) {
      const exam = $("#flowMockExam").value, option = $("#flowMockExam").selectedOptions[0];
      const score = $("#flowMockScore").value, max = $("#flowMockMax").value;
      if (!exam) return toast("Choose the exam for this mock");
      if (score === "" || max === "") return toast("Enter your score and the test's maximum marks");
      if (option.dataset.tracked !== "1") await api(`/api/my-exams/${encodeURIComponent(exam)}`, { method: "POST" });
      await api("/api/prep/mock", { method: "POST", json: { exam_id: exam, score: +score, max_score: +max,
        subject_scores: parseSubj($("#flowMockSubj").value), taken_on: $("#flowMockDate").value || undefined,
        notes: $("#flowMockName").value.trim() || undefined } });
      toast("Mock saved"); return loadFlow();
    }
    const mk = t.closest("[data-fmock]");
    if (mk) { const v = $(`[data-mock-for="${mk.dataset.fmock}"]`).value, max = $(`[data-mock-max="${mk.dataset.fmock}"]`).value;
      if (v === "" || max === "") return toast("Enter your mock score and maximum");
      await api("/api/prep/mock", { method: "POST", json: { exam_id: mk.dataset.fmock, score: +v, max_score: +max } }); toast("Mock saved"); return loadFlow(); }
    const ck = t.closest("[data-fcheck]");
    if (ck) { await api(`/api/after10/done/${ck.dataset.fcheck}`, { method: "POST" }); await refreshMe(); return loadFlow(); }
    if (t.closest("[data-pick10]") && !$("#tab-home").classList.contains("hidden")) setTimeout(() => loadFlow(), 400);
  } catch (err) { toast(err.message); }
});

// ---------- pages stay locked until the student reaches them in the flow ----------
const PAGE_GATE = { prep: "prep", docs: "documents", apply: "forms", counsel: "results" };
const PAGE_WHAT = { prep: "Preparation (syllabus and mocks)", docs: "Documents", apply: "Forms", counsel: "Counselling" };
function pageLocked(name) {
  const sec = $(`#tab-${name}`);
  sec.querySelector(".page-lock")?.remove();
  sec.classList.remove("locked-page");
  const reached = FLOW && (FLOW.reached || []);
  if (!FLOW || FLOW.class10 || !PAGE_GATE[name] || reached.includes(PAGE_GATE[name])) return false;
  const cur = FLOW.steps.find((x) => x.id === FLOW.current);
  const lock = document.createElement("div");
  lock.className = "card page-lock";
  lock.innerHTML = `<div class="pl-ic">🔒</div><h2>${esc(PAGE_WHAT[name])} opens a little later</h2>
    <p class="muted">Kite goes one step at a time. Finish discovering and choosing first: right now that's <b>${esc(cur ? cur.title : "your current step")}</b>.</p>
    <a class="btn" href="/home">Go to my current step →</a>`;
  sec.prepend(lock); sec.classList.add("locked-page");
  return true;
}

// ---------- Plan B & mock-score college fit alert ----------
function renderPlanBPaths(paths) {
  return paths && paths.length ? `<h3>Other paths to consider</h3><div class="fl-grid">${paths.map((o) => `<div class="fl-opt"><b>${esc(o.name)}</b>
    <div class="muted">${esc(o.field)} · ${esc(o.duration)}</div>
    ${o.exams.length ? `<div class="muted">Entrance routes: ${esc(o.exams.join(", "))}</div>` : ""}
    ${o.careers.length ? `<div class="muted">Could lead to ${esc(o.careers.join(", "))}</div>` : ""}
    ${o.exam_sources?.length ? `<div class="muted">${o.exam_sources.map((s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">Official ${esc(s.name)} source</a>`).join(" · ")}</div>` : ""}
    <button class="btn sm secondary" data-pbshort="${o.id}">Explore this course</button></div>`).join("")}</div>` : "";
}
async function loadPlanB(requested = false) {
  const p = await api(requested ? "/api/plan-b?requested=1" : "/api/plan-b");
  const fc = p.fit_check || {};
  const el = $("#planBCard");
  const show = requested || p.trigger || fc.alert;
  el.classList.toggle("hidden", !show);
  if (!show) return;
  const n = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
  if (!p.trigger && !p.requested) {
    el.innerHTML = renderFitAlert(fc, false) + `<div class="row" style="margin:4px 0 0"><a href="/home/lists" class="btn sm secondary">Update my college list →</a></div>`;
    return;
  }
  if (p.requested && !p.trigger) {
    el.innerHTML = `<div class="pb-head"><span class="pb-tag">Contingency options</span><h2 style="margin:6px 0 4px">A different route to consider</h2>
      <p class="muted" style="margin:0">${esc(p.reason || "Here are additional paths. Check the linked official information and decide what suits you.")}</p></div>
      ${renderPlanBPaths(p.other_paths)}
      <p class="muted" style="font-size:12.5px">These are options to explore, not eligibility or admission guarantees.</p>
      ${p.expert_available ? '<a class="btn sm secondary" href="/ask/expert">Talk to a Kite expert</a>' : '<a class="muted" href="/ask">Ask Kite about these options →</a>'}`;
    return;
  }
  el.innerHTML = `<div class="pb-head"><span class="pb-tag">Plan B</span><h2 style="margin:6px 0 4px">A safety net that still fits you</h2><p class="muted" style="margin:0">${esc(p.reason)}</p>
      ${p.added_by_kite ? `<p class="ok-txt" style="margin:8px 0 0">✓ Kite already added ${p.added_by_kite} college(s) in reach to <a href="/home/lists">your list</a>, marked Plan B.</p>` : ""}</div>
    ${fc.alert ? `<div style="margin-top:12px">${renderFitAlert(fc, true)}</div>` : ""}
    ${p.same_exams && p.same_exams.length ? `<h3>Same exams, colleges in reach now</h3><div class="fl-list">${p.same_exams.map((c) => `<div class="fl-row"><div style="flex:1"><b>${esc(c.college)}</b> <span class="muted">${esc(c.city || c.state || "")}</span>
      <div class="muted">${esc(c.course)} · closed at ${c.metric === "percentile" ? (+c.closing_last_round).toFixed(2) + " %ile" : n(c.closing_last_round)} (${c.last_year}) · <span class="band-${c.chance}">${c.chance}</span>
        ${c.cutoff_source ? ` · <a href="${esc(c.cutoff_source)}" target="_blank" rel="noopener">official cut-off</a>` : ""}</div></div>
      <button class="btn sm secondary" data-pbsave="${c.course_id}">+ Add to my list</button></div>`).join("")}</div>` : ""}
    ${p.home_exam ? `<h3>Your home-state exam</h3><div class="fl-row"><div style="flex:1"><b>${esc(p.home_exam.name)}</b><div class="muted">${esc(p.home_exam.why)}</div></div><a class="btn sm secondary" href="/exam/${p.home_exam.id}">See it</a></div>` : ""}
    ${renderPlanBPaths(p.other_paths)}
    <p class="muted" style="font-size:12.5px;margin:10px 0 0">Kite only recommends; nothing changes until you choose. Chances are estimates from official prior-year cut-offs, never a guarantee.</p>
    ${p.expert_available ? '<a class="btn sm secondary" href="/ask/expert">Talk to a Kite expert</a>' : '<a class="muted" href="/ask">Ask Kite about these options →</a>'}`;
}
document.addEventListener("click", async (e) => {
  const sv = e.target.closest("[data-pbsave]"), sh = e.target.closest("[data-pbshort]");
  try {
    if (e.target.closest("#requestContingency, [data-request-contingency]")) { await loadPlanB(true); $("#planBCard").scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    if (e.target.closest("#startBasics, [data-start-basics]")) {
      await api("/api/me", { method: "PATCH", json: { prefs: { stage: "exploring_colleges", explore_other_options: false } } });
      toast("Starting with the basics. Your saved work stays.");
      await refreshMe(); return loaders.home(true);
    }
    if (sv) { await api(`/api/saved-colleges/${sv.dataset.pbsave}`, { method: "POST", json: { bucket: "safe" } }); toast("Added to your list as a safe option"); loadPlanB(); loadFlow(true); }
    if (sh) { await api(`/api/shortlist/${sh.dataset.pbshort}`, { method: "POST" }); toast("Shortlisted. Kite is adding its colleges and exams"); await refreshMe(); loadPlanB(); loadFlow(true); }
  } catch (err) { toast(err.message); }
});

function filterFlowColleges() {
  const q = ($("#flColSearch")?.value || "").trim().toLowerCase();
  const ex = $("#flColExam")?.value || "";
  const tp = $("#flColType")?.value || "";
  const home = $("#flColHome")?.checked ? (ME?.domicile_state || "") : "";
  if (q || ex || tp || home) {
    const rest = $("#flColRest");
    if (rest) { rest.classList.remove("hidden"); rest.style.display = "grid"; }
    $("#flColMore")?.classList.add("hidden");
  }
  $$("#flowCard [data-fc-row]").forEach((row) => {
    const ok = (!q || row.dataset.q.includes(q)) && (!ex || row.dataset.exam === ex) &&
               (!tp || row.dataset.type === tp) && (!home || row.dataset.state === home);
    row.classList.toggle("hidden", !ok);
  });
}
document.addEventListener("change", async (e) => {
  const fb = e.target.closest("[data-fbucket]");
  if (fb) { await api(`/api/saved-colleges/${fb.dataset.fbucket}`, { method: "POST", json: { bucket: fb.value } }); toast(`Moved to ${BUCKET[fb.value]}`); return loadFlow(true); }
  if (["flColExam", "flColType", "flColHome"].includes(e.target.id)) filterFlowColleges();
});
document.addEventListener("input", (e) => {
  if (e.target.id === "flColSearch") return filterFlowColleges();
  if (e.target.id !== "flSearch") return;
  const q = e.target.value.trim().toLowerCase();
  if (q) $("#flMore")?.classList.remove("hidden");
  $$("#flowCard .fl-opt[data-name]").forEach((c) => c.classList.toggle("hidden", !!q && !c.dataset.name.includes(q)));
});

// ---------- 10-year career path for a course ----------
document.body.appendChild($("#cpDlg"));
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-cpath]"); if (!b) return;
  try {
    const c = await api(`/api/career-path/${b.dataset.cpath}`);
    $("#cpTitle").textContent = `${c.name.split(" (")[0]}: your next 10 years`;
    $("#cpBody").innerHTML = `<ol class="cpath">${c.years.map((y) => `<li class="cp-${y.phase === "Studying" ? "study" : "work"}"><span class="cp-y">Year ${y.year}</span>
      <div><span class="pill ${y.phase === "Studying" ? "" : "ok"}">${esc(y.phase)}</span><b>${esc(y.title)}</b><div class="muted">${esc(y.detail)}</div></div></li>`).join("")}</ol>
      <p class="muted" style="font-size:12.5px;margin-bottom:0">${esc(c.note)}</p>`;
    $("#cpDlg").showModal();
  } catch (err) { toast(err.message); }
});
$("#cpClose").addEventListener("click", () => $("#cpDlg").close());
