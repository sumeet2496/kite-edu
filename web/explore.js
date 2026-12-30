/* Kite — zero-login career discovery for PCM / PCB / PCMB students. No framework, no build step. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const QUIZ_KEY = "kite.quiz.v2";
  const SHORTLIST_KEY = "kite.shortlist.v1";

  const STREAMS = ["PCM", "PCB", "PCMB"];
  const STATUSES = ["jee", "neet", "dropper", "undecided"];
  const PAIN_POINTS = ["facts", "abstract", "competition", "no-doc-eng"];
  const VIBES = ["business", "law", "design", "healthcare", "data", "science", "people"];
  const WORK_STYLES = ["Desk", "Creative", "Hands-on", "Lab"];
  const PRIORITIES = ["High pay", "Early work", "Stability", "Creative"];

  const PRIORITY_TO_GOAL = { "High pay": "earning", "Early work": "early", "Stability": "stability", "Creative": "creative" };
  const GOAL_TO_PRIORITY = { earning: "High pay", early: "Early work", stability: "Stability", creative: "Creative" };

  const STREAM_NOTES = { PCM: "Physics, Chemistry, Maths", PCB: "Physics, Chemistry, Biology", PCMB: "Physics, Chemistry, Maths & Biology" };
  const STATUS_LABELS = {
    jee: "Preparing for JEE", neet: "Preparing for NEET",
    dropper: "Dropper (1+ year)", undecided: "Just exploring options early",
  };
  const STATUS_NOTES = {
    jee: "JEE Main / Advanced is the current focus", neet: "NEET is the current focus",
    dropper: "Taking a year to prepare or rethink", undecided: "Keeping every option open right now",
  };
  const PAIN_LABELS = {
    facts: "Memorizing endless facts / syllabus volume",
    abstract: "Purely abstract maths & physics problems",
    competition: "Competition ratio & fear of dropping another year",
    "no-doc-eng": "I don't actually want to be a doctor or engineer",
  };
  const PAIN_NOTES = {
    facts: "The syllabus feels heavier than the interest",
    abstract: "You prefer concrete, real-world work",
    competition: "You want a clear route with less repeat pressure",
    "no-doc-eng": "You want a path that is truly yours",
  };
  const PAIN_SHORT = {
    facts: "Syllabus volume", abstract: "Abstract maths & physics",
    competition: "Competition pressure", "no-doc-eng": "Not doctor/engineer",
  };
  const VIBE_LABELS = {
    business: "Business & Money", law: "Law & Policy", design: "Design & Creative",
    healthcare: "Healthcare (Non-MBBS)", data: "Data & Tech (Non-JEE)",
    science: "Science & Research", people: "People & Psychology",
  };
  const VIBE_NOTES = {
    business: "IPM, CA, Actuarial Science, Economics",
    law: "5-yr LL.B., Corporate/IP Law",
    design: "B.Des, B.Arch, Product/Motion Design",
    healthcare: "BPT, Nutrition, Nursing, Occupational Therapy",
    data: "BCA, B.Sc. Data Science, Product/Analytics",
    science: "Biotech, Microbiology, Zoology, Forensics",
    people: "Psychology, UX Research",
  };
  const WORK_LABELS = {
    Desk: "Desk / laptop + strategy, numbers, or code",
    Creative: "Creative / building visuals, products, or spaces",
    "Hands-on": "Hands-on with real patients, clients, or fieldwork",
    Lab: "Investigating, testing, or lab research",
  };
  const WORK_NOTES = {
    Desk: "Analyst, CA, lawyer, economist", Creative: "Designer, architect, fashion",
    "Hands-on": "Physiotherapist, nurse, dietitian", Lab: "Biotech, pharma, forensics",
  };
  const PRIORITY_LABELS = {
    "High pay": "High earning potential",
    "Early work": "Start working earlier (3–4 yr degree)",
    Stability: "Stability & parent-friendly respect",
    Creative: "Creative freedom & enjoying what I do",
  };
  const PRIORITY_NOTES = {
    "High pay": "Compensation matters to me",
    "Early work": "A shorter degree and a head start",
    Stability: "A respected, steady career",
    Creative: "I want to enjoy the work itself",
  };
  const WORK_ICONS = {
    Desk: '<svg viewBox="0 0 24 24"><rect x="3.5" y="4.5" width="17" height="11" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M8 20h8M12 15.5V20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
    Creative: '<svg viewBox="0 0 24 24"><path d="M4 20 9 5l4 10 3-6 4 11H4Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/></svg>',
    "Hands-on": '<svg viewBox="0 0 24 24"><path d="M12 20s-7-4.4-7-9.4A3.9 3.9 0 0 1 12 8a3.9 3.9 0 0 1 7 2.6c0 5-7 9.4-7 9.4Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M12 10.5v4M10 12.5h4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
    Lab: '<svg viewBox="0 0 24 24"><path d="M9 3h6m-5 0v6l-5 9a2 2 0 0 0 1.8 3h8.4a2 2 0 0 0 1.8-3l-5-9V3M7.5 15h9" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };
  const VIBE_ICONS = {
    business: '<svg viewBox="0 0 24 24"><path d="M4 19h16M7 16V9m5 7V5m5 11v-4" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>',
    law: '<svg viewBox="0 0 24 24"><path d="M12 4v16M5 20h14M6 8l-3 6h6L6 8Zm12 0-3 6h6l-3-6ZM7 5h10" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    design: '<svg viewBox="0 0 24 24"><path d="M4 20 9 5l4 10 3-6 4 11H4Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/></svg>',
    healthcare: '<svg viewBox="0 0 24 24"><path d="M12 20s-7-4.4-7-9.4A3.9 3.9 0 0 1 12 8a3.9 3.9 0 0 1 7 2.6c0 5-7 9.4-7 9.4Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M12 10.5v4M10 12.5h4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
    data: '<svg viewBox="0 0 24 24"><path d="m8 8-4 4 4 4m8-8 4 4-4 4m-2.5-11-3 14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    science: '<svg viewBox="0 0 24 24"><path d="M9 3h6m-5 0v6l-5 9a2 2 0 0 0 1.8 3h8.4a2 2 0 0 0 1.8-3l-5-9V3M7.5 15h9" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    people: '<svg viewBox="0 0 24 24"><circle cx="9" cy="9" r="3" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0M16 6.5a3 3 0 0 1 0 5.6M17.5 14.5a4.5 4.5 0 0 1 3 4.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  };

  const STEPS = [
    { key: "interests", q: "What kind of work actually sounds interesting?", sub: "Pick up to 2. Start with what you would enjoy doing.", single: false, max: 2 },
    { key: "stream", q: "What's your current stream?", sub: "This decides which paths you're eligible for.", single: true },
    { key: "status", q: "Where are you right now?", sub: "No judgement. Pick the closest one.", single: true },
    { key: "painPoint", q: "What is the hardest part of your prep right now?", sub: "Pick the one that stings the most.", single: true },
    { key: "workStyle", q: "How do you like to work?", sub: "Pick the setting where you do your best work.", single: true },
    { key: "priority", q: "What matters most to you right now?", sub: "There is no wrong priority.", single: true },
  ];

  const state = {
    stream: "", status: "", painPoint: "", interests: [], workStyle: "", priority: "",
    step: 0, quizDone: false, viewAll: false,
    shortlist: new Set(),
    plan: null, busy: false,
  };
  let careers = [];
  let stories = [];
  let careerById = new Map();
  let storyById = new Map();
  let advanceTimer = null;
  let stickyDismissed = false;
  let drawerLastFocus = null;

  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));

  const hasProfile = () => Boolean(state.stream || state.status || state.painPoint || state.interests.length || state.workStyle || state.priority);
  const hasFullAnswers = () => Boolean(state.stream && state.status && state.painPoint && state.interests.length && state.workStyle && state.priority);

  function initialsOf(name) {
    return String(name || "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
  }

  function avatarHTML(person, small) {
    const initials = esc(person.initials || initialsOf(person.name));
    return `<div class="avatar${small ? " sm" : ""}" aria-hidden="true"><span class="avatar-initials">${initials}</span></div>`;
  }

  /* ---------- Persistence ---------- */

  function normalizeStatus(raw) {
    const s = String(raw || "").trim().toLowerCase();
    if (STATUSES.includes(s)) return s;
    if (s.includes("jee")) return "jee";
    if (s.includes("neet")) return "neet";
    if (s.includes("dropper")) return "dropper";
    if (s.includes("explor") || s.includes("undecided")) return "undecided";
    return "";
  }

  function normalizeVibe(raw) {
    const s = String(raw || "").trim().toLowerCase();
    if (VIBES.includes(s)) return s;
    const match = VIBES.find((k) => VIBE_LABELS[k].toLowerCase() === s);
    return match || "";
  }

  function normalizeWorkStyle(raw) {
    const s = String(raw || "").trim().toLowerCase().replace(/[–—]/g, "-");
    if (!s) return "";
    if (s === "desk" || s.startsWith("desk")) return "Desk";
    if (s === "creative" || s.startsWith("creative")) return "Creative";
    if (s === "lab" || s.startsWith("lab") || s.startsWith("investigating")) return "Lab";
    if (s === "hands" || s.startsWith("hands-on") || s.startsWith("hands on")) return "Hands-on";
    return "";
  }

  function normalizePriority(raw) {
    const s = String(raw || "").trim().toLowerCase().replace(/[–—]/g, "-");
    if (!s) return "";
    if (GOAL_TO_PRIORITY[s]) return GOAL_TO_PRIORITY[s];
    if (s.includes("high") || s.includes("earning")) return "High pay";
    if (s.includes("early") || s.includes("start working") || s.includes("3-4")) return "Early work";
    if (s.includes("stability") || s.includes("respect")) return "Stability";
    if (s.includes("creative")) return "Creative";
    return "";
  }

  function loadSaved() {
    try {
      const q = JSON.parse(localStorage.getItem(QUIZ_KEY) || localStorage.getItem("kite.quiz.v1") || "null");
      if (q && typeof q === "object") {
        if (STREAMS.includes(q.stream)) state.stream = q.stream;
        state.status = normalizeStatus(q.status);
        state.painPoint = PAIN_POINTS.includes(q.painPoint) ? q.painPoint : "";
        const saved = Array.isArray(q.interests) ? q.interests : (Array.isArray(q.vibes) ? q.vibes : []);
        state.interests = [...new Set(saved.map(normalizeVibe).filter(Boolean))].slice(0, 2);
        state.workStyle = normalizeWorkStyle(q.workStyle);
        state.priority = normalizePriority(q.priority != null ? q.priority : q.goal);
        state.quizDone = hasFullAnswers();
      }
      const raw = JSON.parse(localStorage.getItem(SHORTLIST_KEY) || "[]");
      if (Array.isArray(raw)) state.shortlist = new Set(raw.filter((id) => typeof id === "string"));
    } catch (_) { /* storage blocked: keep in-memory state */ }
  }

  function persistQuiz() {
    try {
      localStorage.setItem(QUIZ_KEY, JSON.stringify({
        stream: state.stream, status: state.status, painPoint: state.painPoint,
        interests: state.interests, workStyle: state.workStyle, priority: state.priority,
      }));
    } catch (_) { /* ignore */ }
  }

  function persistShortlist() {
    try { localStorage.setItem(SHORTLIST_KEY, JSON.stringify([...state.shortlist])); } catch (_) { /* ignore */ }
  }

  /* ---------- URL deep-links (?stream=pcb&status=neet&vibe=law) ---------- */

  function readURL() {
    // When a deep link carries quiz parameters, the link is the source of truth:
    // answers it does not mention start empty instead of mixing with saved ones.
    const p = new URLSearchParams(location.search);
    const next = { stream: "", status: "", painPoint: "", interests: [], workStyle: "", priority: "" };
    let touched = false;
    const stream = (p.get("stream") || "").toUpperCase();
    if (STREAMS.includes(stream)) { next.stream = stream; touched = true; }
    const status = normalizeStatus(p.get("status"));
    if (status) { next.status = status; touched = true; }
    const pain = (p.get("pain") || p.get("pain_point") || p.get("painPoint") || "").trim().toLowerCase();
    if (PAIN_POINTS.includes(pain)) { next.painPoint = pain; touched = true; }
    const rawVibes = [...p.getAll("vibe"), ...p.getAll("vibes"), ...p.getAll("interests")]
      .flatMap((v) => v.split(",")).map((v) => v.trim()).filter(Boolean);
    const interests = [...new Set(rawVibes.map(normalizeVibe).filter(Boolean))].slice(0, 2);
    if (interests.length) { next.interests = interests; touched = true; }
    const workStyle = normalizeWorkStyle(p.get("work") || p.get("work_style") || p.get("workStyle") || "");
    if (workStyle) { next.workStyle = workStyle; touched = true; }
    const priority = normalizePriority(p.get("priority") || p.get("goal") || "");
    if (priority) { next.priority = priority; touched = true; }
    if (!touched) return false;
    state.stream = next.stream;
    state.status = next.status;
    state.painPoint = next.painPoint;
    state.interests = next.interests;
    state.workStyle = next.workStyle;
    state.priority = next.priority;
    state.quizDone = hasFullAnswers();
    return true;
  }

  function quizQuery() {
    const p = new URLSearchParams();
    if (state.stream) p.set("stream", state.stream.toLowerCase());
    if (state.status) p.set("status", state.status);
    if (state.painPoint) p.set("pain", state.painPoint);
    if (state.interests.length) p.set("vibe", state.interests.join(","));
    if (state.workStyle) p.set("work", state.workStyle.toLowerCase());
    if (state.priority) p.set("goal", PRIORITY_TO_GOAL[state.priority]);
    return p.toString();
  }

  function writeURL() {
    if (!hasProfile()) return;
    history.replaceState(null, "", location.pathname + "?" + quizQuery() + location.hash);
  }

  function pathsURL() {
    const q = quizQuery();
    return "/paths" + (q ? "?" + q : "");
  }

  /* ---------- Ranking ---------- */

  function scoreResult() {
    if (!window.KiteScoring) return { topMatches: [], strongAlternatives: [], otherEligible: [] };
    return window.KiteScoring.scoreCareers({
      stream: state.stream, status: state.status, painPoint: state.painPoint,
      interests: state.interests, workStyle: state.workStyle, priority: state.priority,
    }, careers);
  }

  function eligibleCareers() {
    return state.stream ? careers.filter((c) => (c.streams || []).includes(state.stream)) : careers.slice();
  }

  function matchedStories(c) {
    const direct = (c.story_ids || []).map((id) => storyById.get(id)).filter(Boolean);
    if (direct.length) return direct.slice(0, 2);
    const pool = stories.filter((s) => s.streams.includes(state.stream || s.streams[0]) && s.vibes.some((v) => (c.vibes || []).includes(v)));
    return pool.slice(0, 2);
  }

  function storyMatchScore(s) {
    let score = 0;
    if (state.stream && s.streams.includes(state.stream)) score += 2;
    if (state.status && s.statuses.includes(state.status)) score += 2;
    score += 2 * s.vibes.filter((v) => state.interests.includes(v)).length;
    return score;
  }

  /* ---------- Markdown (safe, small) ---------- */

  function inlineMD(text) {
    return esc(text)
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])\*([^*]+)\*/g, "$1<em>$2</em>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  function renderMarkdown(md) {
    const lines = String(md || "").replace(/\r/g, "").split("\n");
    const out = [];
    let list = null;
    let para = [];
    let quote = [];

    const flushPara = () => {
      if (para.length) { out.push(`<p>${inlineMD(para.join(" "))}</p>`); para = []; }
    };
    const flushList = () => {
      if (list) { out.push(`<${list.tag}>${list.items.map((it) => `<li>${inlineMD(it)}</li>`).join("")}</${list.tag}>`); list = null; }
    };
    const flushQuote = () => {
      if (quote.length) { out.push(`<blockquote>${inlineMD(quote.join(" "))}</blockquote>`); quote = []; }
    };
    const flushAll = () => { flushPara(); flushList(); flushQuote(); };

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) { flushAll(); continue; }
      if (line.startsWith("```")) { flushAll(); continue; }
      if (/^#{4,}\s/.test(line)) { flushAll(); out.push(`<h4>${inlineMD(line.replace(/^#+\s*/, ""))}</h4>`); continue; }
      if (/^###\s/.test(line)) { flushAll(); out.push(`<h3>${inlineMD(line.replace(/^###\s*/, ""))}</h3>`); continue; }
      if (/^##\s/.test(line)) { flushAll(); out.push(`<h2>${inlineMD(line.replace(/^##\s*/, ""))}</h2>`); continue; }
      if (/^#\s/.test(line)) { flushAll(); out.push(`<h2>${inlineMD(line.replace(/^#\s*/, ""))}</h2>`); continue; }
      if (/^(-{3,}|\*{3,})$/.test(line)) { flushAll(); out.push("<hr>"); continue; }
      if (/^>\s?/.test(line)) { flushPara(); flushList(); quote.push(line.replace(/^>\s?/, "")); continue; }
      if (/^[-*•]\s+/.test(line)) {
        flushPara(); flushQuote();
        if (!list || list.tag !== "ul") { flushList(); list = { tag: "ul", items: [] }; }
        list.items.push(line.replace(/^[-*•]\s+/, ""));
        continue;
      }
      if (/^\d+[.)]\s+/.test(line)) {
        flushPara(); flushQuote();
        if (!list || list.tag !== "ol") { flushList(); list = { tag: "ol", items: [] }; }
        list.items.push(line.replace(/^\d+[.)]\s+/, ""));
        continue;
      }
      flushList();
      if (quote.length) { flushQuote(); }
      para.push(line);
    }
    flushAll();
    return out.join("\n");
  }

  function planDocumentHTML(planText, email, shortlisted) {
    const date = new Date().toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
    const list = shortlisted.length
      ? `<p class="meta"><b>Shortlist:</b> ${shortlisted.map((s) => esc(s.title)).join(" · ")}</p>`
      : "";
    return `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>My Kite Career Plan — ${esc(email)}</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; background: #F4F7FA; color: #0F1B2D; font: 15px/1.65 "Inter", -apple-system, "Segoe UI", sans-serif; }
  .page { max-width: 760px; margin: 0 auto; padding: 36px 24px 56px; }
  header { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding-bottom: 16px; border-bottom: 1px solid #0F1B2D; margin-bottom: 24px; }
  .brand { display: flex; align-items: center; gap: 8px; font: 400 28px/1 "Instrument Serif", Georgia, serif; letter-spacing: -.02em; color: #0F1B2D; text-decoration: none; }
  .brand svg { width: 24px; height: 24px; }
  .meta { margin: 0; color: #44556B; font-size: 12px; }
  .kicker { color: #0E7490; font-family: "JetBrains Mono", monospace; font-size: 11px; font-weight: 500; letter-spacing: .1em; text-transform: uppercase; }
  h1 { font: 400 34px/1.05 "Instrument Serif", Georgia, serif; letter-spacing: -.02em; margin: 8px 0 10px; }
  h2 { font: 400 24px/1.15 "Instrument Serif", Georgia, serif; letter-spacing: -.02em; margin: 28px 0 8px; padding-bottom: 6px; border-bottom: 1px solid #D9E2EC; }
  h3 { font: 400 19px/1.2 "Instrument Serif", Georgia, serif; letter-spacing: -.02em; margin: 20px 0 6px; }
  h4 { font: 600 14px/1.3 "Inter", sans-serif; margin: 14px 0 4px; }
  p { margin: 0 0 10px; }
  ul, ol { margin: 0 0 12px; padding-left: 22px; }
  li { margin-bottom: 6px; }
  strong { color: #0F1B2D; }
  blockquote { margin: 18px 0; padding: 11px 14px; background: #E0F2F7; border-left: 2px solid #0E7490; border-radius: 0; color: #0F1B2D; font-size: 14px; }
  code { background: #F4F7FA; padding: 1px 5px; border-radius: 3px; font-family: "JetBrains Mono", monospace; font-size: .9em; }
  hr { border: 0; border-top: 1px solid #D9E2EC; margin: 22px 0; }
  .foot { margin-top: 34px; padding-top: 14px; border-top: 1px solid #D9E2EC; color: #7A8A9E; font-size: 12px; }
  @media print { body { background: #fff; } .page { padding: 0; max-width: none; } }
</style></head>
<body><div class="page">
  <header>
    <span class="brand"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2.4 27.6 14 16 29.6 4.4 14Z" fill="#0F1B2D"/><path d="M16 8.4 21.6 14 16 20.6 10.4 14Z" fill="#F4F7FA"/></svg>kite</span>
    <p class="meta">${esc(date)}<br>${esc(email)}</p>
  </header>
  <p class="kicker">Personalised career plan</p>
  <h1>Your next step, on one page.</h1>
  ${list}
  <main>${renderMarkdown(planText)}</main>
  <p class="foot">Generated free on Kite — zero login, built for PCM, PCB and PCMB students. Starting salary ranges are typical estimates, not promises. Exam dates, eligibility and fees must be confirmed on the official notice for each exam or college.</p>
</div></body></html>`;
  }

  function downloadPlan() {
    if (!state.plan) return;
    if (state.plan.roadmap) { openRoadmapModal(state.plan); return; }
    const html = planDocumentHTML(state.plan.plan, state.plan.contact, state.plan.shortlisted || []);
    const blob = new Blob([html], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `kite-plan-${new Date().toISOString().slice(0, 10)}.html`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  /* ---------- Quiz ---------- */

  function stepOptions(key) {
    if (key === "stream") return STREAMS.map((v) => ({ value: v, label: v, note: STREAM_NOTES[v] }));
    if (key === "status") return STATUSES.map((v) => ({ value: v, label: STATUS_LABELS[v], note: STATUS_NOTES[v] }));
    if (key === "painPoint") return PAIN_POINTS.map((v) => ({ value: v, label: PAIN_LABELS[v], note: PAIN_NOTES[v] }));
    if (key === "interests") return VIBES.map((v) => ({ value: v, label: VIBE_LABELS[v], note: VIBE_NOTES[v], icon: VIBE_ICONS[v] }));
    if (key === "workStyle") return WORK_STYLES.map((v) => ({ value: v, label: WORK_LABELS[v], note: WORK_NOTES[v], icon: WORK_ICONS[v] }));
    return PRIORITIES.map((v) => ({ value: v, label: PRIORITY_LABELS[v], note: PRIORITY_NOTES[v] }));
  }

  const isSelected = (key, value) => (key === "interests" ? state.interests.includes(value) : state[key] === value);

  function firstUnansweredStep() {
    if (!state.interests.length) return 0;
    if (!state.stream) return 1;
    if (!state.status) return 2;
    if (!state.painPoint) return 3;
    if (!state.workStyle) return 4;
    if (!state.priority) return 5;
    return 0;
  }

  function renderQuiz() {
    const active = $("#quizActive");
    const done = $("#quizDone");
    if (!active || !done) return;
    if (state.quizDone) {
      active.hidden = true;
      done.hidden = false;
      const bits = [
        state.stream, STATUS_LABELS[state.status],
        ...state.interests.map((v) => VIBE_LABELS[v]),
        state.workStyle, PRIORITY_LABELS[state.priority],
      ];
      $("#doneSummary").textContent = bits.filter(Boolean).join(" · ");
      return;
    }
    active.hidden = false;
    done.hidden = true;

    const step = STEPS[state.step];
    const total = STEPS.length;
    const pct = Math.round(((state.step + 1) / total) * 100);
    $("#quizStep").textContent = `Question ${state.step + 1} of ${total}`;
    $("#quizProgressLabel").textContent = `${pct}%`;
    $("#quizProgressBar").style.width = `${pct}%`;
    $("#quizProgress").setAttribute("aria-valuenow", String(pct));
    $("#quizQuestion").textContent = step.q;
    $("#quizSub").textContent = step.sub;
    $("#quizBack").hidden = state.step === 0;

    const options = stepOptions(step.key);
    const chosen = step.key === "interests" ? state.interests.length : (state[step.key] ? 1 : 0);
    $("#quizOptions").innerHTML = options.map((o) => {
      const on = isSelected(step.key, o.value);
      return `<button class="opt${on ? " is-selected" : ""}${o.icon ? " has-icon" : ""}" type="button" data-opt="${esc(o.value)}" aria-pressed="${on}">
        <span class="opt-main">
          ${o.icon ? `<span class="opt-icon" aria-hidden="true">${o.icon}</span>` : ""}
          <span class="opt-text"><span class="opt-label">${esc(o.label)}</span>${o.note ? `<span class="opt-note">${esc(o.note)}</span>` : ""}</span>
        </span>
        <span class="opt-mark" aria-hidden="true">${on ? "✓" : step.single ? "→" : "+"}</span>
      </button>`;
    }).join("");

    const showNext = step.key === "interests" && chosen >= 1;
    const next = $("#quizNext");
    next.hidden = !showNext;
    next.innerHTML = state.step === total - 1 ? 'See my paths <span aria-hidden="true">→</span>' : 'Next <span aria-hidden="true">→</span>';
    $("#quizHint").textContent = step.key === "interests"
      ? `${chosen}/2 selected — ${chosen === 1 ? "pick one more or tap Next" : "tap Next when ready"}`
      : (chosen ? "Tap to change your answer" : "Tap an option to continue");
  }

  function clearPendingAdvance() {
    if (advanceTimer) { clearTimeout(advanceTimer); advanceTimer = null; }
  }

  function goToStep(index) {
    clearPendingAdvance();
    state.step = Math.max(0, Math.min(STEPS.length - 1, index));
    renderQuiz();
    const q = $("#quizQuestion");
    if (q) q.focus({ preventScroll: true });
  }

  function completeQuiz() {
    state.quizDone = hasFullAnswers();
    if (!state.quizDone) return;
    persistQuiz();
    writeURL();
    state.viewAll = false;
    renderAll();
    const card = $("#quizCard");
    if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function chooseOption(key, value) {
    if (key === "interests") {
      const i = state.interests.indexOf(value);
      if (i >= 0) state.interests.splice(i, 1);
      else if (state.interests.length < 2) state.interests.push(value);
      else {
        // Replace the oldest pick so the tap always responds.
        state.interests.shift();
        state.interests.push(value);
      }
      renderQuiz();
      return;
    }
    state[key] = value;
    renderQuiz();
    clearPendingAdvance();
    advanceTimer = setTimeout(() => { advanceTimer = null; advance(); }, 220);
  }

  function advance() {
    const step = STEPS[state.step];
    if (step.key === "interests" && !state.interests.length) return;
    if (state.step >= STEPS.length - 1) { completeQuiz(); return; }
    goToStep(state.step + 1);
  }

  function resetQuiz() {
    clearPendingAdvance();
    state.stream = ""; state.status = ""; state.painPoint = ""; state.interests = [];
    state.workStyle = ""; state.priority = "";
    state.step = 0; state.quizDone = false; state.viewAll = false;
    persistQuiz();
    history.replaceState(null, "", location.pathname + location.hash);
    renderAll();
  }

  /* ---------- Career feed ---------- */

  function matchTag(c) {
    if (typeof c.matchPercent !== "number") return "";
    const pct = c.matchPercent;
    if (c.tier === "top") return `<span class="match-tag top">Top match · ${pct}%</span>`;
    if (c.tier === "strong") return `<span class="match-tag">Strong match · ${pct}%</span>`;
    return `<span class="match-tag soft">${pct}% match</span>`;
  }

  function careerCardHTML(c) {
    const saved = state.shortlist.has(c.id);
    const tag = matchTag(c);
    const saveLabel = `${saved ? "Remove" : "Save"} ${c.title} ${saved ? "from" : "to"} shortlist`;
    const companies = (c.companies || []).slice(0, 4).join(" · ");
    return `<article class="career-card${tag ? " is-ranked" : ""}" data-id="${esc(c.id)}">
      <div class="card-top">
        <div class="card-tags">
          <span class="tag">${esc(c.category)}</span>
          ${tag}
        </div>
        <button class="save-btn" type="button" data-save="${esc(c.id)}" aria-pressed="${saved}" aria-label="${esc(saveLabel)}">
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5h8a1 1 0 0 1 1 1V14l-5-3-5 3V3.5a1 1 0 0 1 1-1Z" fill="${saved ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>
          <span class="save-label">${saved ? "Saved" : "Save"}</span>
        </button>
      </div>
      <h3>${esc(c.title)}</h3>
      <p class="degree">${esc(c.degree)}</p>
      <div class="badges">
        ${c.salary ? `<span class="pill salary"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5v13M11 4.5c-.6-1-1.7-1.5-3-1.5-1.7 0-3 .9-3 2.2 0 3 6 1.6 6 4.4 0 1.3-1.3 2.2-3 2.2-1.4 0-2.6-.6-3.2-1.7" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>${esc(c.salary)}</span>` : ""}
        <span class="pill elig">${esc(c.eligibility)}</span>
      </div>
      ${c.reality ? `<p class="reality"><span>Reality check</span>${esc(c.reality)}</p>` : ""}
      <dl class="meta">
        <div><dt>Exam route</dt><dd>${esc(c.exams)}</dd></div>
        <div><dt>Duration</dt><dd class="mono">${esc(c.duration)}</dd></div>
      </dl>
      ${companies ? `<p class="hires"><b>Top hiring companies:</b> ${esc(companies)}</p>` : ""}
      <div class="card-foot">
        <p class="roles">${esc((c.roles || []).slice(0, 3).join(" · "))}</p>
        <button class="card-cta" type="button" data-open="${esc(c.id)}" aria-label="See entry route for ${esc(c.title)}">
          View route <span aria-hidden="true">→</span>
        </button>
      </div>
    </article>`;
  }

  function renderPaths() {
    const grid = $("#careerGrid");
    const groupsWrap = $("#careerGroups");
    const empty = $("#careerEmpty");
    if (!grid || !groupsWrap) return;
    grid.innerHTML = "";
    groupsWrap.innerHTML = "";
    if (!careers.length) { if (empty) empty.hidden = false; groupsWrap.hidden = true; grid.hidden = false; return; }
    if (empty) empty.hidden = true;

    const profile = hasProfile();
    const full = hasFullAnswers();
    const eligible = eligibleCareers();
    const result = full ? scoreResult() : null;
    const totalEligible = result
      ? result.topMatches.length + result.strongAlternatives.length + result.otherEligible.length
      : eligible.length;

    if (!profile) {
      groupsWrap.hidden = true;
      grid.hidden = false;
      $("#pathsEyebrow").textContent = "All pathways";
      $("#pathsTitle").textContent = `${careers.length} real paths you can take with Science`;
      $("#pathsSub").textContent = "Take the 6-question quiz to rank these for you, or open any path below for the route, salary, employers and people who switched.";
      grid.innerHTML = careers.map(careerCardHTML).join("");
    } else if (!full) {
      groupsWrap.hidden = true;
      grid.hidden = false;
      $("#pathsEyebrow").textContent = "Keep going";
      $("#pathsTitle").textContent = "Finish the 6 questions to rank your paths";
      $("#pathsSub").textContent = "Your answers are saved. Finish the 6 questions on the quiz page to see your ranked matches.";
      grid.innerHTML = eligible.slice(0, 6).map(careerCardHTML).join("");
    } else {
      const tiers = [
        { key: "topMatches", cls: "top", title: "Top 3 Matches", sub: "Ranked from your answers" },
        { key: "strongAlternatives", cls: "strong", title: "Strong alternatives", sub: "Worth a closer look" },
      ];
      const html = tiers.map((t) => {
        const items = result[t.key];
        if (!items || !items.length) return "";
        return `<section class="path-group ${t.cls}" aria-label="${esc(t.title)}">
          <div class="path-group-head"><h3>${esc(t.title)}</h3><p>${esc(t.sub)}</p></div>
          <div class="career-grid">${items.map(careerCardHTML).join("")}</div>
        </section>`;
      }).join("");
      groupsWrap.innerHTML = html;
      groupsWrap.hidden = !html;
      grid.hidden = Boolean(html);
      $("#pathsEyebrow").textContent = "Kite Match · ranked for you";
      $("#pathsTitle").textContent = "Your recommended paths";
      const bits = [];
      if (state.interests.length) bits.push(state.interests.map((v) => VIBE_LABELS[v]).join(" & "));
      if (state.workStyle) bits.push(`${state.workStyle} work`);
      if (state.priority) bits.push(state.priority);
      $("#pathsSub").textContent = `Ranked for ${state.stream}${bits.length ? " · " + bits.join(" · ") : ""}. Your top 3 are first — open any card for the full route, or expand all eligible paths below.`;
    }

    // Compact, expandable list of every eligible path (full quiz only).
    const allWrap = $("#allPathsWrap");
    const allList = $("#allPathsList");
    const allCount = $("#allPathsCount");
    if (allWrap && allList) {
      const wasOpen = allWrap.open;
      const showAll = Boolean(full && result);
      allWrap.hidden = !showAll;
      if (showAll) {
        const all = [...result.topMatches, ...result.strongAlternatives, ...result.otherEligible];
        allList.innerHTML = all.map(allPathRowHTML).join("");
        if (allCount) allCount.textContent = `(${all.length})`;
        allWrap.open = wasOpen;
      } else {
        allList.innerHTML = "";
      }
    }

    const toolbar = $("#pathsToolbar");
    if (toolbar) toolbar.hidden = !profile;
    if (profile) {
      const chips = [];
      if (state.stream) chips.push(`<span class="chip chip-stream">${esc(state.stream)}</span>`);
      if (state.status) chips.push(`<span class="chip">${esc(STATUS_LABELS[state.status])}</span>`);
      if (state.painPoint) chips.push(`<span class="chip">${esc(PAIN_SHORT[state.painPoint])}</span>`);
      state.interests.forEach((v) => chips.push(`<span class="chip chip-vibe">${esc(VIBE_LABELS[v])}</span>`));
      if (state.workStyle) chips.push(`<span class="chip">${esc(state.workStyle)}</span>`);
      if (state.priority) chips.push(`<span class="chip">${esc(PRIORITY_LABELS[state.priority])}</span>`);
      $("#profileChips").innerHTML = chips.join("");
      const toggle = $("#toggleAll");
      if (toggle) {
        toggle.hidden = !full;
        toggle.textContent = state.viewAll ? "Show my top matches" : `View all ${totalEligible} eligible paths`;
      }
    }
    const cta = $("#pathsCta");
    if (cta) cta.hidden = full;
  }

  function allPathRowHTML(c) {
    const pct = typeof c.matchPercent === "number" ? `${c.matchPercent}%` : "";
    return `<button class="all-path-row" type="button" data-open="${esc(c.id)}" aria-label="Open ${esc(c.title)} path">
      <span class="ap-main"><b>${esc(c.title)}</b><span>${esc(c.degree)} · ${esc(c.exams)}</span></span>
      <span class="ap-meta">${c.salary ? `<span class="pill salary">${esc(c.salary)}</span>` : ""}${pct ? `<span class="ap-pct">${pct}</span>` : ""}<span class="ap-arrow" aria-hidden="true">↗</span></span>
    </button>`;
  }

  /* ---------- People Who Already Did It (results page) ---------- */

  function storyQuoteHTML(s) {
    return `<article class="quote-card">
      <div class="quote-head">
        ${avatarHTML(s, true)}
        <div class="quote-who"><b>${esc(s.name)}</b><span>${esc(s.previous_track)} → ${esc(s.role)} · ${esc(s.org)}</span></div>
      </div>
      <blockquote>“${esc(s.quote)}”</blockquote>
    </article>`;
  }

  function renderPathStories() {
    const section = $("#pathsStoriesSection");
    const wrap = $("#pathsStories");
    if (!section || !wrap) return;
    if (!stories.length || !careers.length) { section.hidden = true; return; }
    section.hidden = false;
    let picks;
    if (hasProfile()) {
      const ranked = stories.map((s, i) => ({ s, i, score: storyMatchScore(s) }))
        .sort((a, b) => (b.score - a.score) || (a.i - b.i)).map((r) => r.s);
      const topIds = state.stream ? scoreResult().topMatches.slice(0, 2).flatMap((c) => c.story_ids || []) : [];
      const preferred = topIds.map((id) => storyById.get(id)).filter(Boolean);
      picks = [...new Set([...preferred, ...ranked])].slice(0, 3);
    } else {
      picks = stories.slice(0, 3);
    }
    wrap.innerHTML = picks.map(storyQuoteHTML).join("");
  }

  /* ---------- Stories ---------- */

  function storyCardHTML(s) {
    const matched = hasProfile() && storyMatchScore(s) >= 2;
    return `<article class="story-card${matched ? " is-match" : ""}" data-story="${esc(s.id)}">
      <div class="story-head">
        ${avatarHTML(s)}
        <div class="story-who">
          <h3 class="story-name">${esc(s.name)}</h3>
        </div>
        ${matched ? '<span class="story-match">Fits your answers</span>' : ""}
      </div>
      <div class="story-switch">
        <div class="story-now-row">
          <span class="story-now-label">Used to do</span>
          <span class="story-before">${esc(s.previous_track)}</span>
        </div>
        <div class="story-switch-mark" aria-hidden="true">↓</div>
        <div class="story-now-row">
          <span class="story-now-label">Switched to</span>
          <b class="story-now-role">${esc(s.role)}</b>
          <span class="story-now-org">${esc(s.org)}</span>
        </div>
      </div>
      <blockquote class="story-quote">“${esc(s.quote)}”</blockquote>
    </article>`;
  }

  function renderStories() {
    const grid = $("#storyGrid");
    if (!grid) return;
    if (!stories.length) { grid.innerHTML = ""; return; }
    const ordered = hasProfile()
      ? stories.map((s, i) => ({ s, i, score: storyMatchScore(s) })).sort((a, b) => (b.score - a.score) || (a.i - b.i)).map((r) => r.s)
      : stories;
    grid.innerHTML = ordered.map(storyCardHTML).join("");
  }

  /* ---------- Shortlist, nav, sticky ---------- */

  function renderShortlist() {
    const n = state.shortlist.size;
    const nav = $("#navShortlist");
    if (nav) {
      nav.hidden = n === 0;
      const count = $("#navShortlistCount");
      if (count) count.textContent = String(n);
    }

    const sticky = $("#stickyBar");
    if (sticky) {
      const show = n >= 1 && !stickyDismissed;
      sticky.hidden = !show;
      document.body.classList.toggle("has-sticky", show);
      const count = $("#stickyCount");
      if (count) count.textContent = `${n} ${n === 1 ? "path" : "paths"}`;
    }

    const wrap = $("#planShortlist");
    if (!wrap) return;
    if (n === 0) {
      wrap.innerHTML = '<p class="empty-chips">Tap “Save” on any path to add it to your plan. You can also generate a plan without one.</p>';
      return;
    }
    wrap.innerHTML = [...state.shortlist].map((id) => {
      const c = careerById.get(id);
      if (!c) return "";
      return `<span class="lead-chip"><span>${esc(c.title)}</span><button type="button" data-unsave="${esc(id)}" aria-label="Remove ${esc(c.title)} from shortlist">×</button></span>`;
    }).filter(Boolean).join("");
  }

  function toggleSave(id) {
    if (!careerById.has(id)) return;
    if (state.shortlist.has(id)) state.shortlist.delete(id);
    else state.shortlist.add(id);
    persistShortlist();
    renderShortlist();
    renderPaths();
    if (openCareerId) renderDrawer(openCareerId, true);
  }

  /* ---------- Drawer ---------- */

  let openCareerId = null;
  let drawerScroll = 0;

  function yearRange(a, b) {
    return a === b ? `Year ${a}` : `Years ${a}–${b}`;
  }

  function tenYearSteps(c) {
    const m = String(c.duration || "").match(/\d+(?:\.\d+)?/);
    const study = m ? Math.max(1, Math.min(6, Math.round(parseFloat(m[0])))) : 3;
    const roles = (c.roles || []).filter(Boolean);
    const degree = String(c.degree || "your degree").split(" · ")[0];
    const companies = (c.companies || []).slice(0, 3);
    const steps = [{
      phase: "Study", years: yearRange(1, study), title: `Study ${degree}`,
      detail: c.study || `Build the core skills for ${roles[0] || "this field"} through coursework, projects and internships.`,
    }];
    if (study < 10) {
      const first = study + 1;
      steps.push({
        phase: "First job", years: `Year ${first}`, title: `Start as ${roles[0] || "a fresher"}`,
        detail: `${companies.length ? companies.join(", ") + " hire freshers in this field" : "Employers hire freshers in this field"}. Typical starting range: ${c.salary || "varies by role"} (estimate).`,
      });
      const growStart = first + 1;
      const growEnd = Math.min(10, first + 3);
      if (growStart <= 10) {
        steps.push({
          phase: "Career growth", years: yearRange(growStart, growEnd),
          title: roles[1] ? `Grow into ${roles[1]}` : "Build experience",
          detail: `Take more responsibility and build a specialisation. Possible roles: ${roles.join(", ") || "related roles"}.`,
        });
      }
      const seniorStart = growEnd + 1;
      if (seniorStart <= 10) {
        steps.push({
          phase: "Senior", years: yearRange(seniorStart, 10), title: "Senior, specialist or team lead",
          detail: "Experience can open senior, teaching, consulting or team-lead roles, or a related master's degree.",
        });
      }
    }
    return steps;
  }

  function drawerHTML(c) {
    const saved = state.shortlist.has(c.id);
    const matched = matchedStories(c);
    const companies = (c.companies || []).map((co) => `<span class="company-chip">${esc(co)}</span>`).join("");
    const routes = (c.route || []).map((r, i) => `<li><span class="route-num">${i + 1}</span><div><b>${esc(r.step)}</b><p>${esc(r.detail)}</p></div></li>`).join("");
    const tenYears = tenYearSteps(c).map((st) => `<li class="ty-step ${st.phase === "Study" ? "is-study" : "is-work"}">
        <span class="ty-years">${esc(st.years)}</span>
        <div class="ty-body">
          <span class="ty-phase">${esc(st.phase)}</span>
          <b>${esc(st.title)}</b>
          <p>${esc(st.detail)}</p>
        </div>
      </li>`).join("");
    const miniStories = matched.map((s) => `<div class="mini-story">
      ${avatarHTML(s, true)}
      <div class="mini-story-body">
        <b>${esc(s.name)}</b>
        <span class="mini-story-track">${esc(s.previous_track)} → ${esc(s.role)} · ${esc(s.org)}</span>
        <blockquote>“${esc(s.quote)}”</blockquote>
      </div>
    </div>`).join("");
    return `
      <div class="drawer-title-row">
        <span class="tag">${esc(c.category)}</span>
        <span class="pill elig">${esc(c.eligibility)}</span>
      </div>
      <h2 id="drawerTitle">${esc(c.title)}</h2>
      <p class="drawer-degree">${esc(c.degree)}</p>

      <div class="salary-callout">
        <div>
          <span class="callout-label">Typical starting salary</span>
          <b>${esc(c.salary || "Varies by role")}</b>
        </div>
        <div>
          <span class="callout-label">Duration</span>
          <b>${esc(c.duration)}</b>
        </div>
      </div>

      <dl class="meta-grid">
        <div><dt>Entrance exam(s)</dt><dd>${esc(c.exams)}</dd></div>
        <div><dt>Who can apply</dt><dd>${esc(c.eligibility)}</dd></div>
        ${c.reality ? `<div class="wide"><dt>Reality check · in three words</dt><dd>${esc(c.reality)}</dd></div>` : ""}
      </dl>

      <section class="drawer-section">
        <h3>Why science students have an edge</h3>
        <p>${esc(c.edge)}</p>
      </section>

      <section class="drawer-section">
        <h3>Your step-by-step route</h3>
        <ol class="route-list">${routes}</ol>
      </section>

      <section class="drawer-section">
        <h3>What the next 10 years could look like</h3>
        <ol class="ten-year">${tenYears}</ol>
        <p class="section-note">A typical illustration, not a promise. Course length and career steps vary by programme, college and your choices.</p>
      </section>

      ${c.study ? `<section class="drawer-section">
        <h3>What you actually study</h3>
        <p>${esc(c.study)}</p>
      </section>` : ""}

      <section class="drawer-section">
        <h3>Starting roles</h3>
        <p>${esc((c.roles || []).join(" · "))}</p>
      </section>

      ${companies ? `<section class="drawer-section">
        <h3>Companies that hire</h3>
        <div class="company-list">${companies}</div>
        <p class="section-note">Typical employers for freshers and early-career roles.</p>
      </section>` : ""}

      ${miniStories ? `<section class="drawer-section">
        <h3>People who made the switch</h3>
        <div class="mini-stories">${miniStories}</div>
      </section>` : ""}

      <p class="source-note">${esc(c.source_note || "Kite's course catalog summary.")}${c.official_url ? ` <a href="${esc(c.official_url)}" target="_blank" rel="noopener noreferrer">Official site ↗</a>` : ""}</p>

      <div class="drawer-actions">
        <button class="btn ghost" type="button" data-save="${esc(c.id)}" aria-pressed="${saved}">${saved ? "Saved ✓" : "Save to shortlist"}</button>
        <button class="btn primary" type="button" data-plan-from-drawer>Get my plan <span aria-hidden="true">→</span></button>
      </div>`;
  }

  function renderDrawer(id, keepScroll) {
    const c = careerById.get(id);
    if (!c) return;
    openCareerId = id;
    const body = $("#drawerBody");
    body.innerHTML = drawerHTML(c);
    if (keepScroll) body.scrollTop = drawerScroll;
    else body.scrollTop = 0;
  }

  function openDrawer(id) {
    const c = careerById.get(id);
    if (!c) return;
    drawerLastFocus = document.activeElement;
    const overlay = $("#drawerOverlay");
    overlay.hidden = false;
    renderDrawer(id, false);
    document.body.classList.add("no-scroll");
    void overlay.offsetWidth; // force a frame so the slide-in transition always runs
    overlay.classList.add("open");
    setTimeout(() => { const btn = $("#drawerClose"); if (btn) btn.focus(); }, 30);
  }

  function closeDrawer() {
    const overlay = $("#drawerOverlay");
    if (overlay.hidden) return;
    drawerScroll = $("#drawerBody").scrollTop;
    overlay.classList.remove("open");
    document.body.classList.remove("no-scroll");
    openCareerId = null;
    setTimeout(() => { overlay.hidden = true; }, 260);
    if (drawerLastFocus && typeof drawerLastFocus.focus === "function") drawerLastFocus.focus();
  }

  /* ---------- Plan ---------- */

  function profilePayload() {
    return {
      stream: state.stream, status: state.status, vibes: state.interests.slice(),
      pain_point: state.painPoint, work_style: state.workStyle,
      goal: PRIORITY_TO_GOAL[state.priority] || "", shortlisted_career_ids: [...state.shortlist],
    };
  }

  function shortlistSummaryHTML(list) {
    if (!list || !list.length) return '<span class="summary-empty">No paths shortlisted yet — your plan is built from your quiz answers.</span>';
    return list.map((s) => `<span class="summary-chip">${esc(s.title)}</span>`).join("");
  }

  function showPlanError(message) {
    const el = $("#planError");
    el.textContent = message;
    el.hidden = false;
  }

  function roadmapPayload(name, email, whatsapp) {
    const answers = {
      stream: state.stream, status: state.status, painPoint: state.painPoint,
      interests: state.interests.slice(), workStyle: state.workStyle, priority: state.priority,
    };
    let topMatches = [];
    if (hasFullAnswers()) {
      const result = scoreResult();
      topMatches = (result.topMatches || []).map((c) => ({ id: c.id, title: c.title, match_percent: c.matchPercent }));
    }
    let matchedStory = null;
    if (stories.length) {
      const topIds = topMatches.slice(0, 1).map((c) => c.id);
      const inStream = (s) => !state.stream || (s.streams || []).includes(state.stream);
      const pick = stories.find((s) => inStream(s) && (s.career_ids || []).some((id) => topIds.includes(id)))
        || stories.find(inStream) || stories[0];
      if (pick) matchedStory = { id: pick.id };
    }
    return {
      email, name, whatsapp, answers, topMatches,
      shortlistedIds: [...state.shortlist], matchedStory,
    };
  }

  async function submitPlan(event) {
    event.preventDefault();
    if (state.busy) return;
    const name = (($("#planName") || {}).value || "").trim();
    const email = $("#planEmail").value.trim();
    const whatsapp = $("#planHandle").value.trim();
    const err = $("#planError");
    err.hidden = true;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
      showPlanError("Enter a valid email address so we can save your plan.");
      $("#planEmail").focus();
      return;
    }
    if (!state.stream) {
      showPlanError("First take the 2-minute quiz so we know your stream, then come back here.");
      return;
    }
    state.busy = true;
    const btn = $("#planSubmit");
    const prev = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = 'Building your 2-page roadmap <span class="spinner" aria-hidden="true"></span>';
    try {
      const res = await fetch("/api/generate-plan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(roadmapPayload(name, email, whatsapp)),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) throw new Error(data.detail || "Could not generate your roadmap right now. Please try again.");
      state.plan = data;
      renderPlanResult();
      openRoadmapModal(data);
    } catch (e) {
      showPlanError(e.message || "Something went wrong. Please try again.");
    } finally {
      state.busy = false;
      btn.disabled = false;
      btn.innerHTML = prev;
    }
  }

  /* ---------- 2-page A4 roadmap modal ---------- */

  function roadmapPagesHTML(data) {
    const r = data.roadmap || {};
    const rawDate = String(data.created_at || new Date().toISOString());
    const date = rawDate.slice(0, 10);
    const story = data.matched_story;
    const title = data.name ? `${esc(data.name)}'s next step, on two pages.` : "Your next step, on two pages.";
    const meta = [data.name, data.contact].filter(Boolean).map(esc).join(" · ");
    const paths = (r.top_3_paths || []).map((p, i) => `<article class="a4-path">
      <div class="a4-path-head">
        <span class="a4-path-num">${String(i + 1).padStart(2, "0")}</span>
        <h3>${esc(p.title)}</h3>
        ${p.match_percent ? `<span class="a4-match">${esc(p.match_percent)}% match</span>` : ""}
      </div>
      <p class="a4-why">${esc(p.why_it_fits)}</p>
      <dl class="a4-path-grid">
        <div><dt>Exam route</dt><dd>${esc(p.exams)}</dd></div>
        <div><dt>Duration &amp; rule</dt><dd>${esc(p.duration_and_rule)}</dd></div>
        <div><dt>Typical salary</dt><dd class="a4-money">${esc(p.salary_range)}</dd></div>
        <div><dt>Top employers</dt><dd>${esc(p.top_employers)}</dd></div>
        <div class="wide"><dt>What you study &amp; do</dt><dd>${esc(p.day_to_day)}</dd></div>
        <div><dt>Your Science edge</dt><dd>${esc(p.science_edge)}</dd></div>
        <div><dt>Watch out for</dt><dd>${esc(p.watch_out)}</dd></div>
      </dl>
    </article>`).join("");
    const exams = (r.exam_map || []).map((row) => `<tr>
      <td><b>${esc(row.exam)}</b></td>
      <td>${esc(row.registration_window)}</td>
      <td>${esc(row.exam_month)}</td>
      <td>${esc(row.syllabus_focus)}</td>
    </tr>`).join("");
    const phases = (r.roadmap_phases || []).map((ph, i) => `<li>
      <span class="a4-phase-num">${String(i + 1).padStart(2, "0")}</span>
      <div><b>${esc(ph.phase)}</b><p>${esc(ph.actions)}</p></div>
    </li>`).join("");
    const parents = (r.parent_points || []).map((pt) => `<div class="a4-parent">
      <b>“${esc(pt.objection)}”</b>
      <p>${esc(pt.response)}</p>
    </div>`).join("");
    const storyHtml = story ? `<section class="a4-story">
      <p class="a4-label">Someone who already did it</p>
      <p class="a4-story-line"><b>${esc(story.name)}</b> · ${esc(story.previous_track)} → ${esc(story.role)}, ${esc(story.org)}</p>
      <blockquote>“${esc(story.quote)}”</blockquote>
    </section>` : "";
    const kiteLogo = `<svg class="a4-logo" viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2.4 27.6 14 16 29.6 4.4 14Z" fill="#0F1B2D"/><path d="M16 8.4 21.6 14 16 20.6 10.4 14Z" fill="#F4F7FA"/><path d="M16 29.6c-1.2 1.5-3.3 1.9-5.1 1.2" fill="none" stroke="#0E7490" stroke-width="2" stroke-linecap="round"/></svg>`;
    const brand = `<div class="a4-brand">${kiteLogo}<span>kite</span></div>`;
    const checklist = `
      <section class="a4-block">
        <p class="a4-label">Before every application</p>
        <ul class="a4-checklist">
          <li><span class="a4-box" aria-hidden="true"></span>Confirm eligibility and dates on the official notice.</li>
          <li><span class="a4-box" aria-hidden="true"></span>Keep ID proof, marksheets, photo and signature ready.</li>
          <li><span class="a4-box" aria-hidden="true"></span>Save the confirmation page and payment receipt.</li>
          <li><span class="a4-box" aria-hidden="true"></span>Ask a teacher, senior or parent before you lock a choice.</li>
        </ul>
      </section>`;
    return `<section class="a4-page" aria-label="Roadmap page 1">
      <header class="a4-head">
        ${brand}
        <span class="a4-page-tag">Career roadmap · Page 1 of 2</span>
      </header>
      <p class="a4-kicker">Personalised roadmap · ${esc(date)}</p>
      <h1 class="a4-title">${title}</h1>
      <p class="a4-byline">${meta}</p>
      <section class="a4-block">
        <p class="a4-label">Where you stand</p>
        <div class="a4-snapshot-box"><p class="a4-snapshot">${esc(r.snapshot)}</p></div>
      </section>
      <section class="a4-block">
        <div class="a4-block-head"><p class="a4-label">Top 3 matches</p><span class="a4-note">Ranked from your quiz answers</span></div>
        <div class="a4-paths">${paths}</div>
      </section>
      <footer class="a4-foot"><span>kite</span><span>Typical salaries are estimates, not promises. Confirm every exam rule on the official notice.</span></footer>
    </section>
    <section class="a4-page" aria-label="Roadmap page 2">
      <header class="a4-head">
        ${brand}
        <span class="a4-page-tag">Career roadmap · Page 2 of 2</span>
      </header>
      <section class="a4-block">
        <p class="a4-label">Exam map · 2027 cycle</p>
        <table class="a4-table"><thead><tr><th>Exam</th><th>Registration (approx.)</th><th>Exam month</th><th>Syllabus focus</th></tr></thead><tbody>${exams}</tbody></table>
        <p class="a4-hint">Dates are approximate. Always confirm on the official exam notice before you pay a fee or book a slot.</p>
      </section>
      <section class="a4-block">
        <p class="a4-label">Your 6-month roadmap</p>
        <ol class="a4-phases">${phases}</ol>
      </section>
      <section class="a4-block">
        <p class="a4-label">For your parents · calm answers</p>
        <div class="a4-parents">${parents}</div>
      </section>
      ${checklist}
      ${storyHtml}
      <footer class="a4-foot"><span>kite · Free, zero-login career guide</span><span>Starting salary ranges are typical estimates, not guarantees.</span></footer>
    </section>`;
  }

  function openRoadmapModal(data) {
    const modal = $("#planModal");
    const pages = $("#planPages");
    if (!modal || !pages || !data || !data.roadmap) return;
    pages.innerHTML = roadmapPagesHTML(data);
    const meta = $("#planModalMeta");
    if (meta) {
      meta.textContent = `${data.name ? data.name + " · " : ""}${data.contact} · Print-ready A4, 2 pages`;
    }
    modal.hidden = false;
    modal.classList.add("open");
    document.body.classList.add("modal-open");
    modal.scrollTop = 0;
    const close = $("#closePlanModal");
    if (close) close.focus({ preventScroll: true });
  }

  function closeRoadmapModal() {
    const modal = $("#planModal");
    if (!modal || modal.hidden) return;
    modal.classList.remove("open");
    modal.hidden = true;
    document.body.classList.remove("modal-open");
    const btn = $("#downloadPlan");
    if (btn && !($("#planResult") || {}).hidden) btn.focus({ preventScroll: true });
  }

  async function submitAnchorPlan(event) {
    event.preventDefault();
    const form = $("#anchorPlanForm");
    const input = $("#anchorEmail");
    const err = $("#anchorError");
    const done = $("#anchorDone");
    if (!form || !input || !done) return;
    const email = input.value.trim();
    if (err) err.hidden = true;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
      if (err) { err.textContent = "Enter a valid email address so we can save your plan."; err.hidden = false; }
      input.focus();
      return;
    }
    const btn = $("#anchorSubmit");
    const prev = btn ? btn.innerHTML : "";
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = 'Drafting your plan <span class="spinner" aria-hidden="true"></span>';
    }
    try {
      const res = await fetch("/api/plan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contact: email, handle: "", ...profilePayload(), feature_interest: "roadmap" }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) throw new Error(data.detail || "Could not generate your plan right now. Please try again.");
      state.plan = data;
      form.hidden = true;
      done.hidden = false;
      done.innerHTML = `<p class="anchor-done-title">Your plan is ready.</p>
        <p>We saved it with <b>${esc(data.contact)}</b>. Download it as a clean page for your phone or to print.</p>
        <div class="plan-actions"><button class="btn primary" type="button" data-anchor-download>Download my plan</button></div>`;
    } catch (e) {
      if (err) { err.textContent = e.message || "Something went wrong. Please try again."; err.hidden = false; }
    } finally {
      if (btn) { btn.disabled = false; btn.innerHTML = prev; }
    }
  }

  function renderPlanResult() {
    const p = state.plan;
    if (!p) return;
    const formWrap = $("#planFormWrap");
    if (formWrap) formWrap.hidden = true;
    const head = $(".plan-head");
    if (head) head.hidden = true;
    const wrap = $("#planResult");
    if (!wrap) return;
    wrap.hidden = false;
    if (p.roadmap) {
      $("#planConfirmTitle").textContent = "Your 2-page roadmap is ready.";
      $("#planConfirmText").innerHTML = `We saved this roadmap with <b>${esc(p.contact)}</b>. Print it or save it as a PDF — it is laid out for exactly two A4 pages.`;
      $("#planSummary").innerHTML = `<span class="summary-label">Top 3</span>${(p.roadmap.top_3_paths || []).map((x) => `<span class="summary-chip">${esc(x.title)}</span>`).join("")}`;
      const out = $("#planOutput");
      if (out) { out.hidden = true; out.innerHTML = ""; }
    } else {
      $("#planConfirmTitle").textContent = "Your plan is ready — and saved.";
      $("#planConfirmText").innerHTML = `We saved this plan with <b>${esc(p.contact)}</b>. Download it as a clean page you can print or keep on your phone.`;
      $("#planSummary").innerHTML = `<span class="summary-label">Shortlist</span>${shortlistSummaryHTML(p.shortlisted)}`;
      const out = $("#planOutput");
      if (out) { out.hidden = false; out.innerHTML = renderMarkdown(p.plan); }
    }
    wrap.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function editPlanDetails() {
    $("#planResult").hidden = true;
    const head = $(".plan-head");
    if (head) head.hidden = false;
    $("#planFormWrap").hidden = false;
    if (state.plan) {
      const nameInput = $("#planName");
      if (nameInput && state.plan.name) nameInput.value = state.plan.name;
      $("#planEmail").value = state.plan.contact || $("#planEmail").value;
    }
    $("#planEmail").focus();
  }

  /* ---------- Guide form ---------- */

  async function submitGuide(event) {
    event.preventDefault();
    const email = $("#guideEmail").value.trim();
    const err = $("#guideError");
    const btn = $("#guideSubmit");
    err.hidden = true;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
      err.textContent = "Enter a valid email address and we'll save your spot.";
      err.hidden = false;
      $("#guideEmail").focus();
      return;
    }
    const prev = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Saving…";
    try {
      const res = await fetch("/api/leads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contact: email, handle: "", ...profilePayload(), feature_interest: "deadlines" }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) throw new Error(data.detail || "Could not save your email right now. Please try again.");
      $("#guideForm").hidden = true;
      const done = $("#guideDone");
      done.hidden = false;
      done.innerHTML = `<p class="inline-confirm-title"><span class="done-check sm" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></span>You're on the list.</p>
        <p>We saved <b>${esc(data.contact)}</b> for the free PCB/PCM Pivot Guide${data.shortlisted && data.shortlisted.length ? " and your shortlist:" : "."}</p>
        ${data.shortlisted && data.shortlisted.length ? `<div class="summary-list">${shortlistSummaryHTML(data.shortlisted)}</div>` : ""}`;
    } catch (e) {
      err.textContent = e.message || "Something went wrong. Please try again.";
      err.hidden = false;
    } finally {
      btn.disabled = false;
      btn.textContent = prev;
    }
  }

  /* ---------- Hero sample match rotation ---------- */

  const SAMPLE_IDS = ["bdes", "nursing", "bpharm", "law-integrated", "architecture", "data-science", "economics", "microbiology", "optometry", "chartered-accountancy"];
  let sampleIndex = 0;
  let sampleTimer = null;

  function samplePool() {
    const picked = SAMPLE_IDS.map((id) => careerById.get(id)).filter((c) => c && (c.companies || []).length);
    if (picked.length) return picked;
    return careers.filter((c) => (c.companies || []).length);
  }

  function renderSampleMatch(index) {
    const pool = samplePool();
    if (!pool.length) return;
    const c = pool[index % pool.length];
    const title = $("#boardTitle");
    const degree = $("#boardDegree");
    const hires = $("#boardHires");
    const proof = $("#boardProof");
    if (!title || !degree || !hires) return;
    title.textContent = c.title;
    degree.textContent = `${String(c.degree || "").split(" · ")[0]} · ${c.duration}`;
    hires.textContent = (c.companies || []).slice(0, 3).join(" · ");
    if (proof) proof.hidden = !c.no_jee_neet;
  }

  function startSampleRotation() {
    if (!$("#boardCard")) return;
    if (sampleTimer) clearInterval(sampleTimer);
    sampleTimer = null;
    sampleIndex = 0;
    renderSampleMatch(0);
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    sampleTimer = setInterval(() => {
      const card = $("#boardCard");
      if (!card) return;
      sampleIndex += 1;
      card.classList.add("is-swapping");
      setTimeout(() => {
        renderSampleMatch(sampleIndex);
        card.classList.remove("is-swapping");
      }, 220);
    }, 3200);
  }

  /* ---------- Global render ---------- */

  function renderAll() {
    renderQuiz();
    renderPaths();
    renderPathStories();
    renderStories();
    renderShortlist();
    renderSampleMatch(sampleIndex);
  }

  function scrollToPlan() {
    const section = $("#plan");
    if (!section) { location.href = "/plan"; return; }
    section.scrollIntoView({ behavior: "smooth", block: "start" });
    if (!state.plan) {
      setTimeout(() => { const em = $("#planEmail"); if (em && !$("#planFormWrap").hidden) em.focus({ preventScroll: true }); }, 420);
    }
  }

  function startExploring() {
    // Every visitor who taps the hero CTA starts a clean quiz at question 1 on the quiz page.
    resetQuiz();
    location.href = "/quiz";
  }

  function onCareerClick(e) {
    const save = e.target.closest("[data-save]");
    if (save) { e.stopPropagation(); toggleSave(save.dataset.save); return; }
    const open = e.target.closest("[data-open]");
    if (open) { openDrawer(open.dataset.open); return; }
    const card = e.target.closest(".career-card");
    if (card) openDrawer(card.dataset.id);
  }

  /* ---------- Events ---------- */

  const on = (sel, evt, fn) => { const el = $(sel); if (el) el.addEventListener(evt, fn); };

  function bindEvents() {
    on("#startBtn", "click", startExploring);

    // Quiz options (delegated)
    on("#quizOptions", "click", (e) => {
      const btn = e.target.closest("[data-opt]");
      if (!btn) return;
      chooseOption(STEPS[state.step].key, btn.dataset.opt);
    });
    on("#quizBack", "click", () => goToStep(state.step - 1));
    on("#quizNext", "click", () => { clearPendingAdvance(); advance(); });
    on("#doneView", "click", () => { state.viewAll = false; location.href = pathsURL(); });
    on("#doneRetake", "click", () => { state.quizDone = false; clearPendingAdvance(); goToStep(0); });

    // Career cards (delegated): browse-all grid and grouped match feed.
    on("#careerGrid", "click", onCareerClick);
    on("#careerGroups", "click", onCareerClick);
    on("#allPathsList", "click", (e) => {
      const open = e.target.closest("[data-open]");
      if (open) openDrawer(open.dataset.open);
    });
    on("#pathsStories", "click", (e) => {
      const open = e.target.closest("[data-open]");
      if (open) openDrawer(open.dataset.open);
    });

    // Stories (delegated)
    on("#storyGrid", "click", (e) => {
      const open = e.target.closest("[data-open]");
      if (open) openDrawer(open.dataset.open);
    });

    // Toolbar
    on("#toggleAll", "click", () => { state.viewAll = !state.viewAll; renderPaths(); });
    on("#editQuiz", "click", () => { resetQuiz(); location.href = "/quiz"; });

    // Drawer
    on("#drawerClose", "click", closeDrawer);
    on("#drawerOverlay", "click", (e) => { if (e.target.id === "drawerOverlay") closeDrawer(); });
    on("#drawerBody", "click", (e) => {
      const save = e.target.closest("[data-save]");
      if (save) { toggleSave(save.dataset.save); return; }
      if (e.target.closest("[data-plan-from-drawer]")) { closeDrawer(); scrollToPlan(); }
    });

    // Shortlist & sticky
    on("#navShortlist", "click", scrollToPlan);
    on("#stickyCta", "click", scrollToPlan);
    on("#stickyClose", "click", () => { stickyDismissed = true; renderShortlist(); });
    on("#planShortlist", "click", (e) => {
      const btn = e.target.closest("[data-unsave]");
      if (btn) toggleSave(btn.dataset.unsave);
    });

    // Forms
    on("#planForm", "submit", submitPlan);
    on("#anchorPlanForm", "submit", submitAnchorPlan);
    on("#printRoadmap", "click", () => window.print());
    on("#closePlanModal", "click", closeRoadmapModal);
    on("#planModal", "click", (e) => { if (e.target.id === "planModal") closeRoadmapModal(); });
    on("#anchorDone", "click", (e) => { if (e.target.closest("[data-anchor-download]")) downloadPlan(); });
    on("#guideForm", "submit", submitGuide);
    on("#downloadPlan", "click", downloadPlan);
    on("#regeneratePlan", "click", editPlanDetails);

    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      const modal = $("#planModal");
      if (modal && !modal.hidden) { closeRoadmapModal(); return; }
      if (openCareerId) { closeDrawer(); }
    });
  }

  /* ---------- Boot ---------- */

  async function boot() {
    loadSaved();
    bindEvents();
    try {
      const [cRes, sRes] = await Promise.all([fetch("/data/careers.json"), fetch("/data/stories.json")]);
      if (!cRes.ok || !sRes.ok) throw new Error("data");
      const [cData, sData] = await Promise.all([cRes.json(), sRes.json()]);
      careers = Array.isArray(cData) ? cData : [];
      stories = Array.isArray(sData) ? sData : [];
    } catch (_) {
      careers = []; stories = [];
      const empty = $("#careerEmpty");
      if (empty) empty.hidden = false;
    }
    careerById = new Map(careers.map((c) => [c.id, c]));
    storyById = new Map(stories.map((s) => [s.id, s]));
    // Drop shortlist ids that no longer exist.
    state.shortlist = new Set([...state.shortlist].filter((id) => careerById.has(id)));

    const urlTouched = readURL();
    if (urlTouched && state.quizDone) state.viewAll = false;
    state.step = state.quizDone ? 0 : firstUnansweredStep();

    renderAll();
    startSampleRotation();
    const quizSection = $("#quiz");
    if (urlTouched && !state.quizDone && quizSection) {
      // Deep-linked partial answers: bring the quiz into view.
      setTimeout(() => quizSection.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
    }
  }

  boot();
})();
