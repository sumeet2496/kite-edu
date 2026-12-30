/* Kite Phase 1 — Main Application, Router & Logged-In Workspace */
(() => {
  "use strict";

  const { icon, logoMark } = window.KiteIcons;
  const { renderLanding, renderOnboarding } = window.KitePublic;

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const slugify = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const safeHref = (u) => {
    if (!u) return "";
    const t = String(u).trim();
    return /^https?:\/\//i.test(t) ? t : "";
  };
  const fmtFee = (min, max) => {
    if (min == null && max == null) return "Verify on official site";
    const fmt = (v) => (v === 0 ? "Nominal" : `₹${Number(v).toFixed(v % 1 ? 2 : 0)}L/yr`);
    if (min != null && max != null && Math.abs(max - min) > 0.05) return `${fmt(min)} – ${fmt(max)}`;
    return fmt(min != null ? min : max);
  };
  const fmtDate = (d) => {
    if (!d) return "TBA";
    const dt = new Date(d + "T00:00:00");
    return isNaN(dt.getTime()) ? d : dt.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
  };

  const STORE_KEY = "kite.phase1.state.v1";

  const DEFAULT_STATE = () => ({
    profile: {
      name: "",
      stage: "exploring",
      classLevel: "Class 12",
      stream: "PCM",
      location: "",
      subjects: ["Physics", "Chemistry", "Mathematics"],
      performance: "",
      interests: [],
      careerNote: "",
      preferences: [],
    },
    quiz: window.KiteQuiz ? window.KiteQuiz.defaultQuizData() : {},
    saved: { careers: [], courses: [], exams: [], colleges: [] },
    recent: [], // { type, id, title, subtitle, href, ts }
    roadmap: [], // { id, type, refId, title, subtitle, status, href, note }
    sidebarCollapsed: false,
    onboardStep: 0,
  });

  function loadState() {
    try {
      const raw = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
      if (!raw || typeof raw !== "object") return DEFAULT_STATE();
      const base = DEFAULT_STATE();
      return {
        ...base,
        ...raw,
        profile: { ...base.profile, ...(raw.profile || {}) },
        quiz: { ...base.quiz, ...(raw.quiz || {}) },
        saved: { ...base.saved, ...(raw.saved || {}) },
        recent: Array.isArray(raw.recent) ? raw.recent : [],
        roadmap: Array.isArray(raw.roadmap) ? raw.roadmap : [],
      };
    } catch (_) {
      return DEFAULT_STATE();
    }
  }

  const state = loadState();
  function saveState() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch (_) {}
    if (window.KiteCloud) window.KiteCloud.queuePush(state);
  }

  // Runtime data cache (fetched from real Kite endpoints)
  const data = {
    loaded: false,
    careers: [],
    exams: [],
    scholarships: [],
    totals: {},
    facets: { states: [], college_types: [], goals: [], exam_categories: [] },
    courses: [],
    coursesLoaded: false,
    collegesCache: null,
    collegeDetailCache: new Map(),
  };

  // Interactive filter & comparison UI state
  const ui = {
    exploreSearch: "",
    careerFilters: {
      q: "",
      stream: "",
      category: "",
      interests: [],
      duration: "",
      examMode: "",
      workStyle: "",
      showAdvanced: false,
    },
    courseFilters: { q: "", goal: "", exam: "", maxFee: "" },
    courseCompare: [],
    examFilters: { q: "", category: "", confirmedOnly: false },
    collegeFilters: { q: "", state: "", type: "", goal: "", exam: "", maxFee: "", sort: "nirf", page: 1 },
    collegeCompare: [],
    profileTab: "careers",
    roadmapFilter: "all",
    drawerOpen: false,
    lastCollegeQuery: "",
    loadingColleges: false,
    homeStream: "all",
    homeInterests: [],
  };

  const CATEGORY_META = {
    "Design & Creative": { icon: "palette", summary: "Product, industrial, communication, fashion and spatial design." },
    "Law & Policy": { icon: "scale", summary: "Corporate law, IP, litigation, policy analysis and governance." },
    "Data & Computing": { icon: "cpu", summary: "Analytics, software, product and applied computing beyond JEE." },
    "Pure Science & Research": { icon: "flask", summary: "Physics, chemistry, biology, earth sciences and research fellowships." },
    "Management & Finance": { icon: "briefcase", summary: "Integrated management, economics, actuarial work and accounting." },
    "Healthcare": { icon: "heart", summary: "Physiotherapy, nutrition, nursing and allied clinical roles." },
    "Pharmacy & Life Sciences": { icon: "flask", summary: "Pharmacology, biotech, microbiology and clinical research." },
    "People & Psychology": { icon: "users", summary: "Psychology, counselling, UX research and organisational science." },
    "Agriculture & Environment": { icon: "leaf", summary: "Agronomy, food science, forestry and climate sustainability." },
    "Forensic Science": { icon: "search", summary: "Lab investigation, toxicology, digital forensics and criminology." },
  };

  function getCategoryList() {
    const map = new Map();
    data.careers.forEach((c) => {
      if (!map.has(c.category)) {
        const meta = CATEGORY_META[c.category] || { icon: "compass", summary: "Explore courses and academic pathways in this field." };
        map.set(c.category, { name: c.category, slug: slugify(c.category), icon: meta.icon, summary: meta.summary, items: [], count: 0 });
      }
      const entry = map.get(c.category);
      entry.items.push(c);
      entry.count++;
    });
    return [...map.values()];
  }

  function showToast(msg, tone = "") {
    const rack = document.getElementById("toastRack");
    if (!rack) return;
    const el = document.createElement("div");
    el.className = `toast ${tone}`;
    el.innerHTML = `${tone === "success" ? icon("checkCircle", 16) : tone === "error" ? icon("alert", 16) : icon("info", 16)}<span>${esc(msg)}</span>`;
    rack.appendChild(el);
    setTimeout(() => el.remove(), 3200);
  }

  function openModal(html, size = "") {
    const root = document.getElementById("modalRoot");
    root.innerHTML = `<div class="modal-backdrop" id="modalBackdrop"><div class="modal ${size}" role="dialog" aria-modal="true">${html}</div></div>`;
  }
  function closeModal() {
    const root = document.getElementById("modalRoot");
    if (root) root.innerHTML = "";
  }

  function recordRecent(item) {
    state.recent = [item, ...state.recent.filter((r) => !(r.type === item.type && r.id === item.id))].slice(0, 8);
    saveState();
  }

  function toggleSaved(type, item) {
    const list = state.saved[type] || [];
    const idx = list.findIndex((x) => x.id === item.id);
    if (idx >= 0) {
      list.splice(idx, 1);
      saveState();
      showToast(`Removed from saved ${type}.`);
      return false;
    }
    list.unshift(item);
    state.saved[type] = list;
    saveState();
    showToast(`Saved “${item.title}”.`, "success");
    return true;
  }

  function isSaved(type, id) {
    return (state.saved[type] || []).some((x) => x.id === id);
  }

  function addToRoadmap(item) {
    if (state.roadmap.some((r) => r.type === item.type && r.refId === item.refId)) {
      showToast("Already in My Roadmap.");
      return;
    }
    state.roadmap.push({
      id: "rm_" + Date.now() + "_" + Math.random().toString(36).slice(2, 6),
      type: item.type,
      refId: item.refId,
      title: item.title,
      subtitle: item.subtitle || "",
      status: item.status || "upcoming",
      href: item.href || "",
      note: item.note || "",
    });
    saveState();
    showToast(`Added “${item.title}” to My Roadmap.`, "success");
  }

  function profileCompletion() {
    const p = state.profile;
    const checks = [
      ["Name", Boolean(p.name.trim())],
      ["Academic stage", Boolean(p.stage)],
      ["Class / qualification", Boolean(p.classLevel)],
      ["Stream", Boolean(p.stream)],
      ["Subjects", p.subjects && p.subjects.length > 0],
      ["Location preference", Boolean(p.location && p.location.trim())],
      ["Interests", p.interests && p.interests.length > 0],
      ["Pathway preferences", p.preferences && p.preferences.length > 0],
      ["Academic performance (optional)", Boolean(p.performance && p.performance.trim())],
    ];
    const done = checks.filter((c) => c[1]).length;
    const missing = checks.filter((c) => !c[1]).map((c) => c[0]);
    return { done, total: checks.length, pct: Math.round((done / checks.length) * 100), missing };
  }

  // ---------- Data fetching ----------
  async function loadCoreData() {
    if (data.loaded) return;
    const [careersRes, catRes] = await Promise.all([
      fetch("/data/careers.json").then((r) => r.json()).catch(() => []),
      fetch("/api/phase1/catalog").then((r) => r.json()).catch(() => ({ exams: [], scholarships: [], totals: {}, facets: {} })),
    ]);
    data.careers = Array.isArray(careersRes) ? careersRes : [];
    data.exams = catRes.exams || [];
    data.scholarships = catRes.scholarships || [];
    data.totals = catRes.totals || {};
    data.facets = catRes.facets || { states: [], college_types: [], goals: [], exam_categories: [] };
    data.loaded = true;
  }

  async function ensureCourses() {
    if (data.coursesLoaded) return;
    try {
      const res = await fetch("/api/phase1/courses?limit=120").then((r) => r.json());
      data.courses = res.items || [];
      data.coursesLoaded = true;
    } catch (_) {
      data.courses = [];
    }
  }

  async function fetchColleges() {
    const f = ui.collegeFilters;
    const p = new URLSearchParams();
    if (f.q) p.set("q", f.q);
    if (f.state) p.set("state", f.state);
    if (f.type) p.set("college_type", f.type);
    if (f.goal) p.set("goal", f.goal);
    if (f.exam) p.set("exam", f.exam);
    if (f.maxFee) p.set("max_fee", f.maxFee);
    p.set("sort", f.sort || "nirf");
    p.set("page", String(f.page || 1));
    p.set("limit", "24");
    const qs = p.toString();
    ui.lastCollegeQuery = qs;
    ui.loadingColleges = true;
    try {
      const res = await fetch("/api/phase1/colleges?" + qs).then((r) => r.json());
      if (ui.lastCollegeQuery === qs) {
        data.collegesCache = res;
        ui.loadingColleges = false;
      }
    } catch (_) {
      ui.loadingColleges = false;
      data.collegesCache = { total: 0, page: 1, limit: 24, items: [], error: true };
    }
  }

  async function fetchCollegeDetail(id) {
    if (data.collegeDetailCache.has(id)) return data.collegeDetailCache.get(id);
    const res = await fetch("/api/phase1/colleges/" + encodeURIComponent(id));
    if (!res.ok) return null;
    const json = await res.json();
    data.collegeDetailCache.set(id, json);
    return json;
  }

  // ---------- Router ----------
  function parseRoute(pathname) {
    const clean = pathname.replace(/\/+$/, "") || "/phase1";
    if (clean === "/phase1") return { view: "landing" };
    const sub = clean.replace(/^\/phase1\/?/, "");
    if (!sub) return { view: "landing" };
    const parts = sub.split("/");
    if (parts[0] === "onboarding" || parts[0] === "quiz") return { view: "onboarding" };
    if (parts[0] === "dashboard") return { view: "dashboard" };
    if (parts[0] === "explore") {
      if (parts[1] === "categories" && parts[2]) return { view: "category", slug: parts[2] };
      return { view: "explore" };
    }
    if (parts[0] === "careers" && parts[1]) return { view: "career-detail", id: parts[1] };
    if (parts[0] === "courses") {
      if (parts[1]) return { view: "course-detail", slug: parts[1] };
      return { view: "courses" };
    }
    if (parts[0] === "exams") {
      if (parts[1]) return { view: "exam-detail", id: parts[1] };
      return { view: "exams" };
    }
    if (parts[0] === "colleges") {
      if (parts[1]) return { view: "college-detail", id: parts[1] };
      return { view: "colleges" };
    }
    if (parts[0] === "profile") return { view: "profile" };
    if (parts[0] === "roadmap") return { view: "roadmap" };
    if (parts[0] === "connect") return { view: "connect" };
    if (parts[0] === "guidance") return { view: "guidance" };
    return { view: "landing" };
  }

  function navigate(href, { replace = false } = {}) {
    if (replace) history.replaceState(null, "", href);
    else history.pushState(null, "", href);
    ui.drawerOpen = false;
    window.scrollTo({ top: 0, behavior: "instant" });
    renderApp();
  }

  // ---------- Workspace Shell ----------
  function renderWorkspaceShell(activeKey, breadcrumbs, innerHTML) {
    const p = state.profile;
    const displayName = p.name.trim() || "Student";
    const initials = displayName.split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase() || "").join("") || "S";
    const rmCount = state.roadmap.length;

    const navItems = [
      { key: "dashboard", label: "Dashboard", icon: "dashboard", href: "/phase1/dashboard" },
      { key: "explore", label: "Explore", icon: "compass", href: "/phase1/explore" },
      { key: "connect", label: "Connect", icon: "users", href: "/phase1/connect", meta: "Soon" },
      { key: "guidance", label: "Guidance", icon: "lifeBuoy", href: "/phase1/guidance", meta: "In dev" },
      { key: "profile", label: "My Profile", icon: "user", href: "/phase1/profile" },
      { key: "roadmap", label: "My Roadmap", icon: "map", href: "/phase1/roadmap", meta: rmCount ? String(rmCount) : "" },
    ];

    const subDirs = [
      { key: "courses", label: "Courses", icon: "bookOpen", href: "/phase1/courses" },
      { key: "exams", label: "Entrance Exams", icon: "calendar", href: "/phase1/exams" },
      { key: "colleges", label: "Colleges", icon: "building", href: "/phase1/colleges" },
    ];

    const bcHTML = breadcrumbs.map((b, i) => {
      const last = i === breadcrumbs.length - 1;
      if (last || !b.href) return `<span class="current">${esc(b.label)}</span>`;
      return `<a href="${b.href}" data-link>${esc(b.label)}</a><span class="sep" aria-hidden="true">/</span>`;
    }).join("");

    return `
      <div class="ws-shell ${state.sidebarCollapsed ? "is-collapsed" : ""} ${ui.drawerOpen ? "drawer-open" : ""}">
        <div class="ws-backdrop" id="wsBackdrop"></div>
        <aside class="ws-sidebar" aria-label="Workspace navigation">
          <div class="ws-brand-row">
            <a class="brand" href="/phase1" data-link aria-label="KITE landing">${logoMark(24)}<span class="brand-name">KITE<span class="dot">.</span></span></a>
            <button type="button" class="btn btn-icon sm ws-collapse-btn" id="wsCollapseBtn" aria-label="Collapse sidebar" title="Collapse sidebar">${icon("panelLeft", 16)}</button>
          </div>
          <button type="button" class="btn btn-icon sm ws-expand-btn" id="wsExpandBtn" aria-label="Expand sidebar" title="Expand sidebar">${icon("panelLeft", 16)}</button>

          <div class="ws-section-title">Workspace</div>
          <nav class="ws-nav">
            ${navItems.map((n) => `
              <a href="${n.href}" data-link class="${activeKey === n.key ? "active" : ""}" title="${n.label}">
                ${icon(n.icon, 18)}
                <span class="ws-nav-label">${n.label}</span>
                ${n.meta ? `<span class="ws-nav-meta">${n.meta}</span>` : ""}
              </a>
            `).join("")}
          </nav>

          <div class="ws-section-title" style="margin-top:10px">Directories</div>
          <nav class="ws-nav">
            ${subDirs.map((n) => `
              <a href="${n.href}" data-link class="${activeKey === n.key ? "active" : ""}" title="${n.label}">
                ${icon(n.icon, 18)}
                <span class="ws-nav-label">${n.label}</span>
              </a>
            `).join("")}
          </nav>

          <div class="ws-foot">
            <a class="ws-user-chip" href="/phase1/profile" data-link>
              <span class="ws-avatar">${esc(initials)}</span>
              <span class="ws-user-info ws-foot-text">
                <b>${esc(displayName)}</b>
                <span>${esc(p.stream || "Science")} · ${esc(p.classLevel || "Student")}</span>
              </span>
            </a>
          </div>
        </aside>

        <div class="ws-main">
          <header class="ws-topbar">
            <div class="ws-topbar-left">
              <button type="button" class="btn btn-icon sm ws-mobile-toggle" id="wsMobileBtn" aria-label="Open navigation">${icon("menu", 18)}</button>
              <nav class="breadcrumbs" aria-label="Breadcrumb">${bcHTML}</nav>
            </div>
            <div class="ws-topbar-right">
              <a class="btn btn-secondary sm" href="/phase1/explore" data-link>${icon("search", 14)} Search</a>
              <a class="btn btn-primary sm" href="/phase1/roadmap" data-link>${icon("map", 14)} Roadmap${rmCount ? ` (${rmCount})` : ""}</a>
            </div>
          </header>
          <main id="main-content" class="ws-content">${innerHTML}</main>
        </div>
      </div>
    `;
  }

  // ---------- 1. DASHBOARD ----------
  function renderDashboard() {
    const p = state.profile;
    const comp = profileCompletion();
    const displayName = p.name.trim();
    const totalSaved = state.saved.careers.length + state.saved.courses.length + state.saved.exams.length + state.saved.colleges.length;

    const streamMatches = data.careers.filter((c) => !p.stream || (c.streams || []).includes(p.stream));
    const recommended = streamMatches
      .filter((c) => !state.roadmap.some((r) => r.type === "career" && r.refId === c.id))
      .slice(0, 3);

    const html = `
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:16px;margin-bottom:var(--sp-xl)">
        <div>
          <h1 class="t-h1" style="margin:0 0 6px">${displayName ? `Welcome back, ${esc(displayName)}.` : "Welcome back."}</h1>
          <p class="t-body-lg" style="margin:0">Your next opportunity might be closer than you think.</p>
        </div>
        <span class="badge badge-beta">Workspace beta</span>
      </div>

      <div class="grid-12" style="margin-bottom:var(--sp-l)">
        <!-- Profile completion -->
        <section class="card col-span-7">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:14px">
            <div>
              <h2 class="t-h4">Profile completion</h2>
              <p class="t-sec" style="margin:4px 0 0">A little more about you helps us make your exploration more relevant.</p>
            </div>
            <span class="font-mono" style="font-size:1.1rem;font-weight:500;color:var(--teal-dark)">${comp.pct}%</span>
          </div>
          <div class="progress-track" style="margin-bottom:14px"><div class="progress-fill" style="width:${comp.pct}%"></div></div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
            <span class="t-sec">${comp.missing.length ? `Next to add: <strong style="color:var(--ink)">${esc(comp.missing[0])}</strong>` : `<strong style="color:var(--st-live-ink)">All profile details added.</strong>`}</span>
            <a class="btn btn-secondary sm" href="/phase1/${p.name ? "profile" : "onboarding"}" data-link>${p.name ? "Update profile" : "Complete onboarding"}</a>
          </div>
        </section>

        <!-- My Roadmap summary -->
        <section class="card teal-tint col-span-5">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:10px">
            <span class="t-meta" style="color:var(--teal-dark)">My Roadmap</span>
            <span style="color:var(--teal)">${icon("map", 20)}</span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:14px 0 18px">
            <div><b style="display:block;font-family:var(--font-display);font-size:1.6rem">${state.roadmap.filter((r) => r.status === "completed").length}</b><span class="t-sec">Completed</span></div>
            <div><b style="display:block;font-family:var(--font-display);font-size:1.6rem">${state.roadmap.filter((r) => r.status === "current").length}</b><span class="t-sec">Current</span></div>
            <div><b style="display:block;font-family:var(--font-display);font-size:1.6rem">${state.roadmap.filter((r) => r.status === "upcoming" || r.status === "optional").length}</b><span class="t-sec">Planned</span></div>
          </div>
          <a class="btn btn-primary sm" href="/phase1/roadmap" data-link>Open My Roadmap</a>
        </section>
      </div>

      <!-- Explore Kite quick shortcuts -->
      <section style="margin-bottom:var(--sp-xl)">
        <h2 class="t-h4" style="margin-bottom:12px">Explore Kite</h2>
        <div class="grid-12">
          ${[
            ["compass", "Career Paths", `${data.careers.length} options across 10 fields`, "/phase1/explore"],
            ["bookOpen", "Course Discovery", "Compare degrees & eligibility", "/phase1/courses"],
            ["calendar", "Entrance Exams", `${data.exams.length} approved exams & dates`, "/phase1/exams"],
            ["building", "Colleges", data.totals.colleges ? `${data.totals.colleges.toLocaleString("en-IN")} institutions` : "Browse college directory", "/phase1/colleges"],
          ].map(([ic, title, sub, href]) => `
            <a class="card compact interactive col-span-3" href="${href}" data-link>
              <span style="color:var(--teal);margin-bottom:10px">${icon(ic, 20)}</span>
              <b style="font-size:15px">${title}</b>
              <span class="t-sec" style="margin-top:2px">${sub}</span>
            </a>
          `).join("")}
        </div>
      </section>

      <div class="grid-12">
        <!-- Recommended next steps -->
        <section class="col-span-7">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
            <h2 class="t-h4">Recommended next steps for ${esc(p.stream || "Science")}</h2>
            <a href="/phase1/explore" data-link style="font-size:13px;font-weight:600;text-decoration:none">See all</a>
          </div>
          <div style="display:flex;flex-direction:column;gap:12px">
            ${recommended.map((c) => `
              <div class="card compact" style="display:flex;align-items:center;justify-content:space-between;gap:16px">
                <div style="min-width:0">
                  <div class="card-meta" style="margin-bottom:6px"><span class="tag teal">${esc(c.category)}</span><span class="tag">${esc(c.duration)}</span></div>
                  <a href="/phase1/careers/${esc(c.id)}" data-link style="font-weight:600;font-size:15.5px;color:var(--ink);text-decoration:none">${esc(c.title)}</a>
                  <p class="t-sec" style="margin:2px 0 0">${esc(c.reality || c.degree)}</p>
                </div>
                <button type="button" class="btn btn-secondary sm" data-add-rm-career="${esc(c.id)}">${icon("plus", 14)} Roadmap</button>
              </div>
            `).join("")}
          </div>
        </section>

        <!-- Saved + Continue exploring -->
        <section class="col-span-5" style="display:flex;flex-direction:column;gap:20px">
          <div class="card compact">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
              <h2 class="t-h4">Continue exploring</h2>
              <span class="t-meta">${state.recent.length} recent</span>
            </div>
            ${state.recent.length ? `
              <div style="display:flex;flex-direction:column;gap:8px">
                ${state.recent.slice(0, 4).map((r) => `
                  <a href="${esc(r.href)}" data-link style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border-radius:var(--r-md);background:var(--bg);text-decoration:none;color:var(--ink);font-size:13.5px">
                    <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(r.title)}</b> <span class="t-sec">· ${esc(r.type)}</span></span>
                    ${icon("chevronRight", 14)}
                  </a>
                `).join("")}
              </div>
            ` : `<p class="t-sec" style="margin:0">Pages you open while browsing careers, courses, exams or colleges will appear here.</p>`}
          </div>

          <div class="card compact">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
              <h2 class="t-h4">Saved opportunities</h2>
              <a href="/phase1/profile" data-link style="font-size:13px;font-weight:600;text-decoration:none">Manage (${totalSaved})</a>
            </div>
            ${totalSaved ? `
              <div class="chip-group">
                <span class="tag teal">${state.saved.careers.length} careers</span>
                <span class="tag teal">${state.saved.courses.length} courses</span>
                <span class="tag teal">${state.saved.exams.length} exams</span>
                <span class="tag teal">${state.saved.colleges.length} colleges</span>
              </div>
            ` : `<p class="t-sec" style="margin:0">Nothing saved just yet. Start exploring and keep the opportunities that interest you close.</p>`}
          </div>
        </section>
      </div>
    `;
    return renderWorkspaceShell("dashboard", [{ label: "Dashboard" }], html);
  }

  // ---------- 2. EXPLORE / CAREER DISCOVERY ----------
  function filterCareers() {
    const f = ui.careerFilters;
    const ED = window.KiteEditorial;
    const q = (f.q || ui.exploreSearch || "").trim().toLowerCase();
    const interestDefs = ED ? ED.INTERESTS.filter((x) => f.interests.includes(x.id)) : [];
    return data.careers.filter((c) => {
      if (f.stream && !(c.streams || []).includes(f.stream)) return false;
      if (f.category && c.category !== f.category) return false;
      if (f.duration && c.duration !== f.duration) return false;
      if (f.examMode === "no_jee_neet" && !c.no_jee_neet) return false;
      if (f.examMode === "has_exam" && (!c.exams || /merit only|none/i.test(c.exams))) return false;
      if (f.workStyle && c.work_style !== f.workStyle) return false;
      if (interestDefs.length) {
        const hay = `${c.id} ${c.title} ${c.category} ${c.degree} ${c.reality || ""} ${(c.roles || []).join(" ")}`.toLowerCase();
        const cVibes = c.vibes || [];
        const matched = interestDefs.some((it) =>
          (it.vibes || []).some((v) => cVibes.includes(v)) ||
          (it.keywords || []).some((kw) => hay.includes(kw))
        );
        if (!matched) return false;
      }
      if (q) {
        const hay = `${c.title} ${c.category} ${c.degree} ${c.exams || ""} ${c.reality || ""} ${(c.roles || []).join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function renderExplore() {
    const cats = getCategoryList();
    const ED = window.KiteEditorial;
    const f = ui.careerFilters;
    const q = (f.q || ui.exploreSearch || "").trim();
    const filteredCareers = filterCareers();
    const matchingExams = q
      ? data.exams.filter((e) => `${e.name} ${e.body} ${e.category}`.toLowerCase().includes(q.toLowerCase())).slice(0, 6)
      : [];

    const durations = [...new Set(data.careers.map((c) => c.duration).filter(Boolean))];
    const workStyles = [...new Set(data.careers.map((c) => c.work_style).filter(Boolean))];
    const hasFilters = Boolean(q || f.stream || f.category || f.interests.length || f.duration || f.examMode || f.workStyle);

    const activeChips = [];
    if (q) activeChips.push({ k: "q", lbl: `Search: “${q}”` });
    if (f.stream) activeChips.push({ k: "stream", lbl: `Stream: ${f.stream}` });
    if (f.category) activeChips.push({ k: "category", lbl: `Field: ${f.category}` });
    if (f.duration) activeChips.push({ k: "duration", lbl: `Duration: ${f.duration}` });
    if (f.examMode === "no_jee_neet") activeChips.push({ k: "examMode", lbl: "No JEE / NEET required" });
    if (f.examMode === "has_exam") activeChips.push({ k: "examMode", lbl: "Entrance exam route" });
    if (f.workStyle) activeChips.push({ k: "workStyle", lbl: `Style: ${f.workStyle}` });
    f.interests.forEach((id) => {
      const def = ED && ED.INTERESTS.find((x) => x.id === id);
      if (def) activeChips.push({ k: "interest", val: id, lbl: def.label });
    });

    const html = `
      <div style="max-width:740px;margin-bottom:28px">
        <h1 class="t-h1" style="margin:0 0 8px">Explore careers beyond the obvious.</h1>
        <p class="t-body-lg" style="margin:0">From familiar professions to paths you might never have considered — across ${data.careers.length} documented pathways${data.exams.length ? `, ${data.exams.length} entrance exams` : ""}${data.totals.colleges ? ` and ${data.totals.colleges.toLocaleString("en-IN")} colleges` : ""}.</p>
      </div>

      <div class="filter-bar" role="search">
        <div class="search-wrap">
          ${icon("search", 16)}
          <input id="exploreSearchInput" class="input" type="search" placeholder="Search careers, degrees, exams or roles (e.g. design, law, forensic)…" value="${esc(q)}">
        </div>
        <select id="cfCategory" class="select" aria-label="Filter by career field">
          <option value="">All fields</option>
          ${cats.map((cat) => `<option value="${esc(cat.name)}" ${f.category === cat.name ? "selected" : ""}>${esc(cat.name)}</option>`).join("")}
        </select>
        <button type="button" class="btn btn-secondary sm" id="cfToggleAdv" aria-expanded="${f.showAdvanced}">
          ${icon("sliders", 14)} ${f.showAdvanced ? "Hide filters" : "More filters"}
        </button>
        ${hasFilters ? `<button type="button" class="btn btn-ghost sm" id="clearExploreSearch">Clear all</button>` : ""}
      </div>

      ${ED ? `
        <div class="explore-prominent-filters">
          <div>
            <span class="field-label">Your stream</span>
            <div class="chip-group" role="group" aria-label="Filter by subject combination">
              ${[["", "All streams"], ["PCB", "PCB"], ["PCM", "PCM"], ["PCMB", "PCMB"]].map(([id, lbl]) => `
                <button type="button" class="select-chip" data-cf-stream="${id}" aria-pressed="${f.stream === id}">${f.stream === id ? icon("check", 13) : ""}${lbl}</button>
              `).join("")}
            </div>
          </div>
          <div>
            <span class="field-label">What interests you</span>
            <div class="chip-group" role="group" aria-label="Filter by interest">
              ${ED.INTERESTS.map((it) => {
                const on = f.interests.includes(it.id);
                return `<button type="button" class="select-chip" data-cf-interest="${esc(it.id)}" aria-pressed="${on}">${on ? icon("check", 13) : ""}${esc(it.label.replace(/\.$/, ""))}</button>`;
              }).join("")}
            </div>
          </div>
        </div>
      ` : ""}

      ${f.showAdvanced ? `
        <div class="adv-filters">
          <div class="grid-12" style="gap:14px;margin-bottom:16px">
            <div class="field col-span-4">
              <label class="field-label" for="cfDuration">Typical duration</label>
              <select id="cfDuration" class="select">
                <option value="">Any duration</option>
                ${durations.map((d) => `<option value="${esc(d)}" ${f.duration === d ? "selected" : ""}>${esc(d)}</option>`).join("")}
              </select>
            </div>
            <div class="field col-span-4">
              <label class="field-label" for="cfExamMode">Entrance requirement</label>
              <select id="cfExamMode" class="select">
                <option value="">Any route</option>
                <option value="no_jee_neet" ${f.examMode === "no_jee_neet" ? "selected" : ""}>No JEE / NEET required</option>
                <option value="has_exam" ${f.examMode === "has_exam" ? "selected" : ""}>Named entrance test</option>
              </select>
            </div>
            <div class="field col-span-4">
              <label class="field-label" for="cfWorkStyle">Work style</label>
              <select id="cfWorkStyle" class="select">
                <option value="">Any work style</option>
                ${workStyles.map((w) => `<option value="${esc(w)}" ${f.workStyle === w ? "selected" : ""}>${esc(w)}</option>`).join("")}
              </select>
            </div>
          </div>
        </div>
      ` : ""}

      ${activeChips.length ? `
        <div class="active-filters">
          ${activeChips.map((ch) => `<span class="tag teal removable">${esc(ch.lbl)}<button type="button" data-clear-cf="${ch.k}" data-val="${esc(ch.val || "")}" aria-label="Remove ${esc(ch.lbl)}">${icon("x", 12)}</button></span>`).join("")}
        </div>
      ` : ""}

      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin:20px 0 18px">
        <p class="t-sec" style="margin:0">Showing <strong>${filteredCareers.length}</strong> of ${data.careers.length} career pathways${hasFilters ? " matching your filters" : ""}.</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <a class="btn btn-ghost sm" href="/phase1/courses" data-link>${icon("bookOpen", 14)} Courses</a>
          <a class="btn btn-ghost sm" href="/phase1/exams" data-link>${icon("calendar", 14)} Exams${data.exams.length ? ` (${data.exams.length})` : ""}</a>
          <a class="btn btn-ghost sm" href="/phase1/colleges" data-link>${icon("building", 14)} Colleges</a>
        </div>
      </div>

      <section style="margin-bottom:56px">
        ${filteredCareers.length || matchingExams.length ? `
          <div class="grid-12">
            ${filteredCareers.map((c) => careerCardHTML(c)).join("")}
            ${matchingExams.map((e) => `
              <a class="card interactive col-span-4" href="/phase1/exams/${esc(e.id)}" data-link>
                <div class="card-meta" style="margin-bottom:10px"><span class="badge badge-teal no-dot">Exam</span><span class="tag">${esc(e.body || "Official")}</span></div>
                <h3 class="t-h4" style="margin-bottom:6px">${esc(e.name)}</h3>
                <p class="t-sec" style="margin:0">${esc(e.eligibility_summary || "Click to inspect official details.").slice(0, 110)}</p>
              </a>
            `).join("")}
          </div>
        ` : `
          <div class="empty-state">
            <div class="es-icon">${icon("search", 22)}</div>
            <h3>No careers match those filters</h3>
            <p>Try clearing one filter or switching to a broader term like “design”, “science”, or “law”.</p>
            <button type="button" class="btn btn-secondary sm" id="clearExploreSearch">Reset all filters</button>
          </div>
        `}
      </section>

      <section id="categories" style="padding-top:32px;border-top:1px solid var(--border)">
        <h2 class="t-h3" style="margin-bottom:14px">Browse by career field</h2>
        <div class="editorial-index">
          ${cats.map((cat) => `
            <a class="ruled-row" href="/phase1/explore/categories/${cat.slug}" data-link>
              <span class="ruled-row-left">
                <span class="ruled-row-title">${icon(cat.icon, 18)} ${esc(cat.name)}</span>
                <span class="ruled-row-desc">${esc(cat.summary)}</span>
              </span>
              <span class="ruled-row-count">${cat.count} ${cat.count === 1 ? "path" : "paths"}</span>
            </a>
          `).join("")}
        </div>
      </section>
    `;
    return renderWorkspaceShell("explore", [{ label: "Discover" }], html);
  }

  const CAREER_THUMB_MAP = {
    architecture: "/phase1/assets/editorial-architecture.jpg",
    biotech: "/phase1/assets/editorial-science.jpg",
    bdes: "/phase1/assets/editorial-design.jpg",
    "law-integrated": "/phase1/assets/editorial-law.jpg",
    nift: "/phase1/assets/editorial-film.jpg",
    environmental: "/phase1/assets/editorial-urban.jpg",
  };

  function careerCardHTML(c) {
    const saved = isSaved("careers", c.id);
    const thumb = CAREER_THUMB_MAP[c.id] || "";
    const streams = (c.streams || []).join(" · ") || "Science streams";
    const eligLabel = c.no_jee_neet ? "No JEE/NEET" : (c.exams || "Verify route").split("·")[0].trim();
    return `
      <article class="uni-car-card col-span-4" data-nav="/phase1/careers/${esc(c.id)}">
        <div class="uni-car-media ${thumb ? "" : "is-tinted"}">
          ${thumb
            ? `<img src="${esc(thumb)}" alt="${esc(c.title)}" loading="lazy">`
            : `<span class="uni-car-glyph">${icon((CATEGORY_META[c.category] || {}).icon || "compass", 28)}</span>`}
          <button type="button" class="uni-car-save ${saved ? "is-on" : ""}" data-save-career="${esc(c.id)}" aria-label="${saved ? "Unsave" : "Save"} ${esc(c.title)}">
            ${icon(saved ? "bookmarkFilled" : "bookmark", 15)}
          </button>
        </div>
        <div class="uni-car-body">
          <div class="uni-car-meta">
            <span class="uni-car-elig ${c.no_jee_neet ? "is-open" : ""}">${esc(eligLabel)}</span>
            <span class="uni-car-dur">${esc(c.duration || "")}</span>
          </div>
          <h3>${esc(c.title)}</h3>
          <p class="uni-car-deg">${esc(c.degree || "")}</p>
          <div class="uni-car-foot">
            <span class="uni-car-streams">${esc(streams)}</span>
            <a class="vd-link-blue" href="/phase1/careers/${esc(c.id)}" data-link>Pathway →</a>
          </div>
        </div>
      </article>
    `;
  }

  // ---------- 3. CAREER CATEGORY ----------
  function renderCategory(slug) {
    const cats = getCategoryList();
    const cat = cats.find((c) => c.slug === slug);
    if (!cat) {
      return renderWorkspaceShell("explore", [{ label: "Explore", href: "/phase1/explore" }, { label: "Not found" }],
        `<div class="empty-state"><h3>Category not found</h3><p>Explore all 10 career categories in Kite.</p><a class="btn btn-primary" href="/phase1/explore" data-link>Back to Explore</a></div>`);
    }
    const examsUsed = [...new Set(cat.items.flatMap((i) => String(i.exams || "").split("·").map((s) => s.trim()).filter(Boolean)))];
    const html = `
      <div style="margin-bottom:var(--sp-xl)">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px">
          <span style="color:var(--teal)">${icon(cat.icon, 22)}</span>
          <span class="t-meta" style="color:var(--teal-dark)">Career Category · ${cat.count} paths</span>
        </div>
        <h1 class="t-h1" style="margin:0 0 8px">${esc(cat.name)}</h1>
        <p class="t-body-lg" style="margin:0;max-width:65ch">${esc(cat.summary)}</p>
        ${examsUsed.length ? `<div class="chip-group" style="margin-top:16px"><span class="t-meta" style="align-self:center;margin-right:4px">Common routes:</span>${examsUsed.slice(0, 8).map((e) => `<span class="tag">${esc(e)}</span>`).join("")}</div>` : ""}
      </div>
      <div class="grid-12">${cat.items.map((c) => careerCardHTML(c)).join("")}</div>
    `;
    return renderWorkspaceShell("explore", [{ label: "Explore", href: "/phase1/explore" }, { label: cat.name }], html);
  }

  // ---------- 4. CAREER DETAIL (13 structured sections + progressive disclosure) ----------
  function renderCareerDetail(id) {
    const c = data.careers.find((x) => x.id === id);
    if (!c) {
      return renderWorkspaceShell("explore", [{ label: "Explore", href: "/phase1/explore" }, { label: "Career" }],
        `<div class="empty-state"><h3>Career path not found</h3><p>This path may have moved or been renamed.</p><a class="btn btn-primary" href="/phase1/explore" data-link>Browse all careers</a></div>`);
    }
    recordRecent({ type: "career", id: c.id, title: c.title, subtitle: c.category, href: `/phase1/careers/${c.id}`, ts: Date.now() });
    const saved = isSaved("careers", c.id);
    const inRm = state.roadmap.some((r) => r.type === "career" && r.refId === c.id);

    // Match real exams from DB
    const examTerms = String(c.exams || "").toLowerCase();
    const matchedExams = data.exams.filter((e) => examTerms && (examTerms.includes(e.id.replace(/-/g, " ")) || examTerms.includes(e.name.toLowerCase()) || e.name.toLowerCase().split(" ").some((w) => w.length > 3 && examTerms.includes(w)))).slice(0, 4);
    const relatedCareers = data.careers.filter((x) => x.category === c.category && x.id !== c.id).slice(0, 3);
    const srcUrl = safeHref(c.official_url);

    const html = `
      <div class="card" style="padding:var(--sp-2xl);margin-bottom:var(--sp-l)">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:20px">
          <div style="max-width:720px">
            <div class="card-meta" style="margin-bottom:12px">
              <a class="tag teal" href="/phase1/explore/categories/${slugify(c.category)}" data-link style="text-decoration:none">${esc(c.category)}</a>
              <span class="tag">${esc(c.degree)}</span>
              <span class="tag">${esc(c.duration)}</span>
              <span class="tag">Streams: ${esc((c.streams || []).join(", "))}</span>
            </div>
            <h1 class="t-h1" style="margin:0 0 10px">${esc(c.title)}</h1>
            <p class="t-body-lg" style="margin:0">${esc(c.study || c.reality)}</p>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;min-width:200px">
            <button type="button" class="btn ${inRm ? "btn-secondary" : "btn-primary"}" data-add-rm-career="${esc(c.id)}">
              ${icon(inRm ? "check" : "plus", 15)} ${inRm ? "Added to Roadmap" : "Save to My Roadmap"}
            </button>
            <button type="button" class="btn btn-secondary" data-save-career="${esc(c.id)}">
              ${icon(saved ? "bookmarkFilled" : "bookmark", 15)} ${saved ? "Bookmarked" : "Bookmark career"}
            </button>
          </div>
        </div>
      </div>

      <div class="grid-12">
        <div class="col-span-8" style="display:flex;flex-direction:column;gap:20px">
          <section class="card">
            <h2 class="t-h3" style="margin-bottom:10px">What the profession involves</h2>
            <p class="t-body" style="margin:0 0 14px;color:var(--ink-2)">${esc(c.edge || c.study)}</p>
            <h3 class="t-h4" style="margin:18px 0 10px">Key opportunities &amp; roles</h3>
            <div class="chip-group">
              ${(c.roles || []).map((r) => `<span class="tag teal">${esc(r)}</span>`).join("")}
            </div>
            ${c.companies && c.companies.length ? `
              <h3 class="t-h4" style="margin:20px 0 8px">Example hiring organisations</h3>
              <p class="t-sec" style="margin:0">${esc(c.companies.join(" · "))}</p>
            ` : ""}
          </section>

          <section class="card">
            <h2 class="t-h3" style="margin-bottom:6px">PCB &amp; PCM compatibility</h2>
            <p class="t-sec" style="margin:0 0 16px">How different Science subject combinations typically access this route. Verify exact requirements with the admitting university.</p>
            <div class="compat-grid">
              ${(window.KiteEditorial ? window.KiteEditorial.streamCompatibility(c) : []).map((row) => `
                <div class="compat-card">
                  <div class="compat-card-head">
                    <b>${esc(row.code)}</b>
                    <span class="badge ${row.cls} no-dot">${esc(row.status)}</span>
                  </div>
                  <small>${esc(row.label)}</small>
                  <p>${esc(row.note)}</p>
                </div>
              `).join("")}
            </div>
          </section>

          <section class="card">
            <h2 class="t-h3" style="margin-bottom:16px">Academic pathway</h2>
            <div class="rm-timeline" style="padding-left:30px">
              ${(c.route || []).map((st, idx) => `
                <div class="rm-node ${idx === 0 ? "current" : "upcoming"}">
                  <span class="rm-dot" style="left:-30px;top:4px;width:20px;height:20px"></span>
                  <div style="padding-bottom:8px">
                    <span class="t-meta" style="color:var(--teal-dark)">Step ${idx + 1} · ${esc(st.step)}</span>
                    <p class="t-body" style="margin:4px 0 0;color:var(--ink-2)">${esc(st.detail)}</p>
                  </div>
                </div>
              `).join("")}
            </div>
          </section>

          <!-- Progressive disclosure for secondary details -->
          <div class="accordion">
            <details open>
              <summary>Required skills &amp; work style ${icon("chevronDown", 16, "acc-chev")}</summary>
              <div class="acc-body">
                <p style="margin:0"><strong>Work style:</strong> ${esc(c.work_style || "Varies by specialisation")} · <strong>Day-to-day focus:</strong> ${esc(c.reality || "Applied problem solving")}.</p>
                <p style="margin:8px 0 0">Build comfort with structured writing, analysis, collaboration and curiosity for the field through small projects before committing.</p>
              </div>
            </details>
            <details>
              <summary>Academic qualifications &amp; eligibility ${icon("chevronDown", 16, "acc-chev")}</summary>
              <div class="acc-body">
                <p style="margin:0">Eligible Science streams: <strong>${esc((c.streams || []).join(", "))}</strong>. Duration: <strong>${esc(c.duration)}</strong>.</p>
                <p style="margin:8px 0 0">${esc(c.source_note || "Always verify exact subject requirements and minimum marks in the current official admission bulletin.")}</p>
              </div>
            </details>
            <details>
              <summary>Further specialisation options ${icon("chevronDown", 16, "acc-chev")}</summary>
              <div class="acc-body">
                Graduates typically specialise through master’s programmes, research fellowships, professional certifications, or industry portfolios aligned with their chosen role (${esc((c.roles || []).join(", "))}).
              </div>
            </details>
            <details>
              <summary>Salary &amp; job outlook context ${icon("chevronDown", 16, "acc-chev")}</summary>
              <div class="acc-body">
                <p style="margin:0"><strong>Verification status:</strong> KITE does not currently link a verified primary salary survey for ${esc(c.title)}. Pay varies substantially by institution, city, specialisation, and experience.</p>
                <p style="margin:8px 0 0">Rather than displaying unverified salary estimates as fact, check official university placement reports and speak with practising professionals where available.</p>
              </div>
            </details>
          </div>
        </div>

        <aside class="col-span-4" style="display:flex;flex-direction:column;gap:16px">
          <div class="card compact">
            <h3 class="t-h4" style="margin-bottom:10px">Entrance examinations</h3>
            <p class="t-sec" style="margin:0 0 12px">Listed routes: <strong style="color:var(--ink)">${esc(c.exams || "Merit / University tests")}</strong></p>
            ${matchedExams.length ? `
              <div style="display:flex;flex-direction:column;gap:8px">
                ${matchedExams.map((e) => `
                  <a href="/phase1/exams/${esc(e.id)}" data-link style="display:flex;justify-content:space-between;align-items:center;padding:10px 12px;border:1px solid var(--border);border-radius:var(--r-md);text-decoration:none;color:var(--ink);font-size:13.5px">
                    <span><b>${esc(e.name)}</b><br><span class="t-sec" style="font-size:12px">${esc(e.body || "")}</span></span>
                    ${icon("chevronRight", 14)}
                  </a>
                `).join("")}
              </div>
            ` : `<a class="btn btn-secondary sm" href="/phase1/exams" data-link>Browse exam directory</a>`}
          </div>

          <div class="card compact">
            <h3 class="t-h4" style="margin-bottom:10px">Courses &amp; colleges</h3>
            <p class="t-sec" style="margin:0 0 12px">Discover real institutions offering related programmes and check official fee notes.</p>
            <div style="display:flex;flex-direction:column;gap:8px">
              <a class="btn btn-secondary sm" href="/phase1/courses" data-link>${icon("bookOpen", 14)} View course directory</a>
              <a class="btn btn-secondary sm" href="/phase1/colleges" data-link>${icon("building", 14)} Search colleges</a>
            </div>
          </div>

          ${srcUrl ? `
            <div class="card compact subtle">
              <span class="t-meta">Official reference</span>
              <p class="t-sec" style="margin:6px 0 10px">${esc(c.source_note || "Always verify requirements on the official site.")}</p>
              <a href="${esc(srcUrl)}" target="_blank" rel="noopener noreferrer" style="font-size:13px;font-weight:600;display:inline-flex;align-items:center;gap:5px;text-decoration:none">Visit official website ${icon("external", 13)}</a>
            </div>
          ` : ""}
        </aside>
      </div>

      ${relatedCareers.length ? `
        <section style="margin-top:var(--sp-2xl)">
          <h2 class="t-h3" style="margin-bottom:16px">More in ${esc(c.category)}</h2>
          <div class="grid-12">${relatedCareers.map((x) => careerCardHTML(x)).join("")}</div>
        </section>
      ` : ""}
    `;
    return renderWorkspaceShell("explore", [
      { label: "Explore", href: "/phase1/explore" },
      { label: c.category, href: `/phase1/explore/categories/${slugify(c.category)}` },
      { label: c.title },
    ], html);
  }

  // ---------- 5. COURSES DIRECTORY & DETAIL ----------
  function renderCourses() {
    const f = ui.courseFilters;
    const q = f.q.trim().toLowerCase();
    const filtered = data.courses.filter((c) => {
      if (f.goal && c.goal !== f.goal) return false;
      if (f.exam && c.exam_id !== f.exam) return false;
      if (f.maxFee && (c.min_fee == null || c.min_fee > Number(f.maxFee))) return false;
      if (q && !`${c.name} ${c.goal_label} ${c.exam_name || ""} ${c.route || ""}`.toLowerCase().includes(q)) return false;
      return true;
    });

    const activeChips = [];
    if (f.goal) activeChips.push({ k: "goal", lbl: `Field: ${f.goal}` });
    if (f.exam) activeChips.push({ k: "exam", lbl: `Exam: ${f.exam}` });
    if (f.maxFee) activeChips.push({ k: "maxFee", lbl: `Up to ₹${f.maxFee}L/yr` });

    const html = `
      <div style="margin-bottom:var(--sp-xl)">
        <h1 class="t-h1" style="margin:0 0 8px">Degree programmes &amp; routes</h1>
        <p class="t-body-lg" style="margin:0;max-width:65ch">Filter grouped programmes from Kite’s database by field, exam or fee range, and compare up to 3 courses side by side.</p>
      </div>

      <div class="filter-bar" style="margin-bottom:12px">
        <div class="search-wrap">${icon("search", 16)}<input id="courseQ" class="input" placeholder="Search course name (e.g. Architecture, B.Sc, Law, Design)…" value="${esc(f.q)}"></div>
        <select id="courseGoal" class="select" aria-label="Filter by field">
          <option value="">All fields</option>
          ${(data.facets.goals || []).map((g) => `<option value="${esc(g.id)}" ${f.goal === g.id ? "selected" : ""}>${esc(g.label)}</option>`).join("")}
        </select>
        <select id="courseFee" class="select" aria-label="Max fee">
          <option value="">Any annual fee</option>
          <option value="1" ${f.maxFee === "1" ? "selected" : ""}>Up to ₹1L/yr</option>
          <option value="2" ${f.maxFee === "2" ? "selected" : ""}>Up to ₹2L/yr</option>
          <option value="5" ${f.maxFee === "5" ? "selected" : ""}>Up to ₹5L/yr</option>
        </select>
        <button type="button" class="btn btn-ghost sm" id="resetCourseFilters">Reset</button>
      </div>

      ${activeChips.length ? `
        <div class="active-filters" style="margin-bottom:16px">
          ${activeChips.map((ch) => `<span class="tag teal removable">${esc(ch.lbl)}<button type="button" data-clear-course="${ch.k}" aria-label="Remove filter">${icon("x", 12)}</button></span>`).join("")}
        </div>
      ` : ""}

      <p class="t-sec" style="margin:12px 0 16px">Showing <strong>${filtered.length}</strong> programme${filtered.length === 1 ? "" : "s"} from official course records.</p>

      ${!data.coursesLoaded ? `
        <div class="grid-12">${[1, 2, 3, 4, 5, 6].map(() => `<div class="card col-span-4"><div class="skeleton" style="width:40%;margin-bottom:12px"></div><div class="skeleton" style="width:85%;height:18px;margin-bottom:10px"></div><div class="skeleton" style="width:65%"></div></div>`).join("")}</div>
      ` : filtered.length ? `
        <div class="grid-12">
          ${filtered.slice(0, 60).map((c) => {
            const cSlug = slugify(c.name + "-" + (c.exam_id || c.goal));
            const cmpOn = ui.courseCompare.includes(cSlug);
            return `
              <article class="card col-span-4" style="display:flex;flex-direction:column">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px">
                  <span class="tag teal">${esc(c.goal_label)}</span>
                  <span class="t-meta">${c.college_count} college${c.college_count === 1 ? "" : "s"}</span>
                </div>
                <h3 class="t-h4" style="margin-bottom:6px">${esc(c.name)}</h3>
                <p class="t-sec" style="margin:0 0 10px">Route: <strong style="color:var(--ink)">${esc(c.exam_name || c.route || "Verify with college")}</strong><br>Fees: ${esc(fmtFee(c.min_fee, c.max_fee))}</p>
                <div class="card-foot">
                  <label class="check-row" style="font-size:12.5px"><input type="checkbox" data-cmp-course="${cSlug}" ${cmpOn ? "checked" : ""}> Compare</label>
                  <a class="inline-link" href="/phase1/courses/${cSlug}" data-link>View details</a>
                </div>
              </article>
            `;
          }).join("")}
        </div>
      ` : `
        <div class="empty-state">
          <div class="es-icon">${icon("bookOpen", 22)}</div>
          <h3>No courses match these filters</h3>
          <p>Try clearing the fee or field filter to see more academic programmes.</p>
          <button type="button" class="btn btn-secondary sm" id="resetCourseFilters">Reset filters</button>
        </div>
      `}

      ${ui.courseCompare.length ? `
        <div class="compare-dock">
          <span><strong>${ui.courseCompare.length}</strong> course${ui.courseCompare.length === 1 ? "" : "s"} selected for comparison (max 3)</span>
          <div style="display:flex;gap:8px">
            <button type="button" class="btn btn-ghost sm" style="color:#E3E7E7" id="clearCourseCmp">Clear</button>
            <button type="button" class="btn btn-primary sm" id="openCourseCmp">Compare side by side</button>
          </div>
        </div>
      ` : ""}
    `;
    return renderWorkspaceShell("courses", [{ label: "Explore", href: "/phase1/explore" }, { label: "Courses" }], html);
  }

  function renderCourseDetail(slug) {
    const course = data.courses.find((c) => slugify(c.name + "-" + (c.exam_id || c.goal)) === slug);
    if (!course) {
      return renderWorkspaceShell("courses", [{ label: "Courses", href: "/phase1/courses" }, { label: "Details" }],
        `<div class="empty-state"><h3>Course not found</h3><a class="btn btn-primary" href="/phase1/courses" data-link>Back to Courses</a></div>`);
    }
    recordRecent({ type: "course", id: slug, title: course.name, subtitle: course.goal_label, href: `/phase1/courses/${slug}`, ts: Date.now() });
    const saved = isSaved("courses", slug);
    const examUrl = safeHref(course.exam_url);
    const html = `
      <div class="card" style="padding:var(--sp-2xl);margin-bottom:var(--sp-l)">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:20px;align-items:flex-start">
          <div style="max-width:720px">
            <div class="card-meta" style="margin-bottom:10px">
              <span class="tag teal">${esc(course.goal_label)}</span>
              <span class="tag">${course.college_count} offering college${course.college_count === 1 ? "" : "s"}</span>
              ${course.route ? `<span class="tag">${esc(course.route)}</span>` : ""}
            </div>
            <h1 class="t-h1" style="margin:0 0 10px">${esc(course.name)}</h1>
            <p class="t-body-lg" style="margin:0">Annual tuition range recorded: <strong style="color:var(--ink)">${esc(fmtFee(course.min_fee, course.max_fee))}</strong>.</p>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;min-width:190px">
            <button type="button" class="btn btn-primary" data-add-rm-generic="course|${esc(slug)}|${esc(course.name)}|${esc(course.goal_label)}|/phase1/courses/${esc(slug)}">${icon("plus", 15)} Add to Roadmap</button>
            <button type="button" class="btn btn-secondary" data-save-generic="courses|${esc(slug)}|${esc(course.name)}|${esc(course.goal_label)}|/phase1/courses/${esc(slug)}">${icon(saved ? "bookmarkFilled" : "bookmark", 15)} ${saved ? "Saved" : "Save course"}</button>
          </div>
        </div>
      </div>

      <div class="grid-12">
        <div class="col-span-7 card">
          <h2 class="t-h3" style="margin-bottom:12px">Admission &amp; eligibility overview</h2>
          <p class="t-body" style="color:var(--ink-2)"><strong>Primary route / entrance:</strong> ${esc(course.exam_name || course.route || "Check college website")}</p>
          <p class="t-body" style="color:var(--ink-2)"><strong>Eligibility summary:</strong> ${esc(course.eligibility_summary || "Requirements vary by institution; confirm in the latest admission brochure.")}</p>
          <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:16px">
            ${course.exam_id ? `<a class="btn btn-secondary sm" href="/phase1/exams/${esc(course.exam_id)}" data-link>Inspect ${esc(course.exam_name || "exam")}</a>` : ""}
            ${examUrl ? `<a class="btn btn-ghost sm" href="${esc(examUrl)}" target="_blank" rel="noopener noreferrer">Official exam site ${icon("external", 13)}</a>` : ""}
          </div>
        </div>
        <div class="col-span-5 card">
          <h2 class="t-h4" style="margin-bottom:12px">Find colleges offering this field</h2>
          <p class="t-sec" style="margin:0 0 14px">Filter Kite’s full directory by <strong>${esc(course.goal_label)}</strong>${course.exam_name ? ` and ${esc(course.exam_name)}` : ""}.</p>
          <a class="btn btn-primary sm" href="/phase1/colleges" data-link>Open Colleges directory ${icon("arrowRight", 14)}</a>
        </div>
      </div>
    `;
    return renderWorkspaceShell("courses", [{ label: "Courses", href: "/phase1/courses" }, { label: course.name }], html);
  }

  // ---------- 6. ENTRANCE EXAM DIRECTORY & DETAIL ----------
  function renderExams() {
    const f = ui.examFilters;
    const q = f.q.trim().toLowerCase();
    const filtered = data.exams.filter((e) => {
      if (f.category && e.category !== f.category) return false;
      if (f.confirmedOnly && !(e.events || []).some((ev) => ev.confirmed)) return false;
      if (q && !`${e.name} ${e.body || ""} ${e.category || ""} ${e.eligibility_summary || ""}`.toLowerCase().includes(q)) return false;
      return true;
    });

    const html = `
      <div style="margin-bottom:var(--sp-xl)">
        <h1 class="t-h1" style="margin:0 0 8px">Approved exams &amp; official sources</h1>
        <p class="t-body-lg" style="margin:0;max-width:66ch">Every exam links directly to its conducting body. Unconfirmed dates are always labelled <span class="badge badge-dev" style="vertical-align:middle">Expected</span> and never presented as fact.</p>
      </div>

      <div class="filter-bar" style="margin-bottom:16px">
        <div class="search-wrap">${icon("search", 16)}<input id="examQ" class="input" placeholder="Search exam name, conducting body (NTA, NID, CLAT, IISER)…" value="${esc(f.q)}"></div>
        <select id="examCat" class="select" aria-label="Category">
          <option value="">All categories</option>
          ${(data.facets.exam_categories || []).map((cat) => `<option value="${esc(cat)}" ${f.category === cat ? "selected" : ""}>${esc(cat.replace("-", " "))}</option>`).join("")}
        </select>
        <label class="check-row" style="white-space:nowrap"><input id="examConfirmed" type="checkbox" ${f.confirmedOnly ? "checked" : ""}> Confirmed dates only</label>
        <button type="button" class="btn btn-ghost sm" id="resetExamFilters">Reset</button>
      </div>

      <p class="t-sec" style="margin:0 0 16px">Showing <strong>${filtered.length}</strong> of ${data.exams.length} entrance examinations.</p>

      ${filtered.length ? `
        <div class="grid-12">
          ${filtered.map((e) => {
            const nextEv = (e.events || [])[0];
            return `
              <article class="card col-span-4" style="display:flex;flex-direction:column">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px">
                  <span class="tag teal">${esc((e.category || "general").replace("-", " "))}</span>
                  ${nextEv
                    ? `<span class="badge ${nextEv.confirmed ? "badge-live" : "badge-dev"}">${nextEv.confirmed ? "Confirmed" : "Expected"}</span>`
                    : `<span class="badge badge-soon">Check notice</span>`}
                </div>
                <h3 class="t-h4" style="margin-bottom:4px">${esc(e.name)}</h3>
                <p class="t-sec" style="margin:0 0 10px">Conducted by <strong style="color:var(--ink)">${esc(e.body || "Official body")}</strong></p>
                <p class="t-sec" style="margin:0 0 12px;font-size:12.5px">${nextEv ? `${esc(nextEv.title)}: <strong>${fmtDate(nextEv.date)}</strong>` : "Dates not yet published in Kite — check official site."}</p>
                <div class="card-foot">
                  <span class="t-meta">${e.college_count ? `${e.college_count} linked col.` : "Official link"}</span>
                  <a class="inline-link" href="/phase1/exams/${esc(e.id)}" data-link>View exam</a>
                </div>
              </article>
            `;
          }).join("")}
        </div>
      ` : `
        <div class="empty-state">
          <div class="es-icon">${icon("calendar", 22)}</div>
          <h3>No exams match your filter</h3>
          <p>Uncheck “Confirmed dates only” or clear your search to view all approved exams.</p>
          <button type="button" class="btn btn-secondary sm" id="resetExamFilters">Reset filters</button>
        </div>
      `}
    `;
    return renderWorkspaceShell("exams", [{ label: "Explore", href: "/phase1/explore" }, { label: "Entrance Exams" }], html);
  }

  function renderExamDetail(id) {
    const e = data.exams.find((x) => x.id === id);
    if (!e) {
      return renderWorkspaceShell("exams", [{ label: "Entrance Exams", href: "/phase1/exams" }, { label: "Not found" }],
        `<div class="empty-state"><h3>Exam not found</h3><a class="btn btn-primary" href="/phase1/exams" data-link>Back to Exams</a></div>`);
    }
    recordRecent({ type: "exam", id: e.id, title: e.name, subtitle: e.body || "Entrance Exam", href: `/phase1/exams/${e.id}`, ts: Date.now() });
    const saved = isSaved("exams", e.id);
    const officialUrl = safeHref(e.official_url);

    const html = `
      <div class="card" style="padding:var(--sp-2xl);margin-bottom:var(--sp-l)">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:20px">
          <div style="max-width:720px">
            <div class="card-meta" style="margin-bottom:10px">
              <span class="tag teal">${esc((e.category || "general").replace("-", " "))}</span>
              <span class="tag">${esc(e.body || "Conducting body")}</span>
              ${e.is_sample ? `<span class="badge badge-dev">Verify latest cycle</span>` : `<span class="badge badge-live">Official record</span>`}
            </div>
            <h1 class="t-h1" style="margin:0 0 8px">${esc(e.name)}</h1>
            <p class="t-body-lg" style="margin:0">${esc(e.eligibility_summary || "Review the official bulletin for current eligibility criteria.")}</p>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;min-width:200px">
            <button type="button" class="btn btn-primary" data-add-rm-generic="exam|${esc(e.id)}|${esc(e.name)}|${esc(e.body || "Entrance Exam")}|/phase1/exams/${esc(e.id)}">${icon("plus", 15)} Add to Roadmap</button>
            <button type="button" class="btn btn-secondary" data-save-generic="exams|${esc(e.id)}|${esc(e.name)}|${esc(e.body || "Entrance Exam")}|/phase1/exams/${esc(e.id)}">${icon(saved ? "bookmarkFilled" : "bookmark", 15)} ${saved ? "Saved" : "Save exam"}</button>
            ${officialUrl ? `<a class="btn btn-ghost sm" href="${esc(officialUrl)}" target="_blank" rel="noopener noreferrer">Official website ${icon("external", 13)}</a>` : ""}
          </div>
        </div>
      </div>

      <div class="grid-12">
        <div class="col-span-7" style="display:flex;flex-direction:column;gap:16px">
          <section class="card">
            <h2 class="t-h3" style="margin-bottom:12px">Important dates</h2>
            ${e.events && e.events.length ? `
              <div class="table-wrap">
                <table class="k-table">
                  <thead><tr><th>Milestone</th><th>Date</th><th>Status</th><th>Source</th></tr></thead>
                  <tbody>
                    ${e.events.map((ev) => `
                      <tr>
                        <td><b>${esc(ev.title)}</b></td>
                        <td class="font-mono" style="white-space:nowrap">${fmtDate(ev.date)}</td>
                        <td><span class="badge ${ev.confirmed ? "badge-live" : "badge-dev"}">${ev.confirmed ? "Confirmed" : "Expected"}</span></td>
                        <td>${safeHref(ev.source_url) ? `<a href="${esc(safeHref(ev.source_url))}" target="_blank" rel="noopener noreferrer">Official ${icon("external", 12)}</a>` : "—"}</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            ` : `<div class="alert warn">${icon("clock", 18)}<div>No dates are currently stored for ${esc(e.name)}. Check the official website for the latest schedule.</div></div>`}
          </section>

          <section class="card">
            <h2 class="t-h4" style="margin-bottom:10px">Application fee note</h2>
            <p class="t-body" style="margin:0;color:var(--ink-2)">${esc(e.fee || "Fee details are published in the official information bulletin.")}</p>
          </section>
        </div>

        <aside class="col-span-5" style="display:flex;flex-direction:column;gap:16px">
          <section class="card">
            <h2 class="t-h4" style="margin-bottom:12px">Typical documents listed</h2>
            ${e.documents && e.documents.length ? `
              <ul style="margin:0;padding-left:18px;color:var(--ink-2);font-size:14px;display:flex;flex-direction:column;gap:6px">
                ${e.documents.map((d) => `<li>${esc(d)}</li>`).join("")}
              </ul>
            ` : `<p class="t-sec" style="margin:0">Check the official exam brochure for required uploads.</p>`}
          </section>
          <section class="card subtle">
            <h2 class="t-h4" style="margin-bottom:8px">Related colleges</h2>
            <p class="t-sec" style="margin:0 0 12px">${e.college_count || 0} colleges and ${e.course_count || 0} courses in Kite link to this exam.</p>
            <a class="btn btn-secondary sm" href="/phase1/colleges" data-link>Browse colleges</a>
          </section>
        </aside>
      </div>
    `;
    return renderWorkspaceShell("exams", [{ label: "Entrance Exams", href: "/phase1/exams" }, { label: e.name }], html);
  }

  // ---------- 7. COLLEGES DIRECTORY & DETAIL ----------
  function renderColleges() {
    const f = ui.collegeFilters;
    const res = data.collegesCache;
    const items = res ? res.items || [] : [];
    const total = res ? res.total || 0 : 0;
    const pages = Math.max(1, Math.ceil(total / 24));

    const html = `
      <div style="margin-bottom:var(--sp-xl)">
        <h1 class="t-h1" style="margin:0 0 8px">Explore institutions across India</h1>
        <p class="t-body-lg" style="margin:0;max-width:65ch">Filter by location, institution type, field and annual fee notes, then compare up to 3 colleges side by side.</p>
      </div>

      <div class="filter-bar" style="margin-bottom:16px">
        <div class="search-wrap">${icon("search", 16)}<input id="colQ" class="input" placeholder="Search college name, city, state or programme…" value="${esc(f.q)}"></div>
        <select id="colState" class="select" aria-label="State">
          <option value="">All states</option>
          ${(data.facets.states || []).map((st) => `<option value="${esc(st)}" ${f.state === st ? "selected" : ""}>${esc(st)}</option>`).join("")}
        </select>
        <select id="colType" class="select" aria-label="Institution type">
          <option value="">All types</option>
          ${(data.facets.college_types || []).map((tp) => `<option value="${esc(tp)}" ${f.type === tp ? "selected" : ""}>${esc(tp)}</option>`).join("")}
        </select>
        <select id="colGoal" class="select" aria-label="Programme field">
          <option value="">All fields</option>
          ${(data.facets.goals || []).map((g) => `<option value="${esc(g.id)}" ${f.goal === g.id ? "selected" : ""}>${esc(g.label)}</option>`).join("")}
        </select>
        <select id="colSort" class="select" aria-label="Sort">
          <option value="nirf" ${f.sort === "nirf" ? "selected" : ""}>Sort: Ranked first</option>
          <option value="courses" ${f.sort === "courses" ? "selected" : ""}>Sort: Most programmes</option>
          <option value="fee" ${f.sort === "fee" ? "selected" : ""}>Sort: Lowest fee</option>
          <option value="name" ${f.sort === "name" ? "selected" : ""}>Sort: Name A–Z</option>
        </select>
        <button type="button" class="btn btn-ghost sm" id="resetColFilters">Reset</button>
      </div>

      <p class="t-sec" style="margin:0 0 16px">${ui.loadingColleges ? "Loading institutions…" : `Showing <strong>${items.length}</strong> of <strong>${total.toLocaleString("en-IN")}</strong> institutions (page ${f.page} of ${pages}).`}</p>

      ${ui.loadingColleges || !res ? `
        <div class="grid-12">${[1, 2, 3, 4, 5, 6].map(() => `<div class="card col-span-4"><div class="skeleton" style="width:45%;margin-bottom:10px"></div><div class="skeleton" style="width:90%;height:18px;margin-bottom:10px"></div><div class="skeleton" style="width:60%"></div></div>`).join("")}</div>
      ` : items.length ? `
        <div class="grid-12">
          ${items.map((col) => {
            const cmpOn = ui.collegeCompare.includes(col.id);
            return `
              <article class="card col-span-4" style="display:flex;flex-direction:column">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px">
                  <span class="tag teal">${esc(col.type || "Institution")}</span>
                  ${col.nirf_rank ? `<span class="t-meta">NIRF #${col.nirf_rank}</span>` : `<span class="t-meta">${col.course_count} prog.</span>`}
                </div>
                <h3 class="t-h4" style="margin-bottom:4px">${esc(col.name)}</h3>
                <p class="t-sec" style="margin:0 0 8px;display:flex;align-items:center;gap:5px">${icon("mapPin", 13)} ${esc([col.city, col.state].filter(Boolean).join(", ") || "India")}</p>
                <p class="t-sec" style="margin:0 0 12px;font-size:12.5px">Fees: <strong style="color:var(--ink)">${esc(fmtFee(col.min_fee, col.max_fee))}</strong> · ${col.course_count} course${col.course_count === 1 ? "" : "s"}</p>
                <div class="card-foot">
                  <label class="check-row" style="font-size:12.5px"><input type="checkbox" data-cmp-college="${esc(col.id)}" ${cmpOn ? "checked" : ""}> Compare</label>
                  <a class="inline-link" href="/phase1/colleges/${esc(col.id)}" data-link>View college</a>
                </div>
              </article>
            `;
          }).join("")}
        </div>
        ${pages > 1 ? `
          <div style="display:flex;justify-content:center;align-items:center;gap:12px;margin-top:var(--sp-xl)">
            <button type="button" class="btn btn-secondary sm" id="colPrev" ${f.page <= 1 ? "disabled" : ""}>${icon("arrowLeft", 14)} Previous</button>
            <span class="t-sec">Page ${f.page} of ${pages}</span>
            <button type="button" class="btn btn-secondary sm" id="colNext" ${f.page >= pages ? "disabled" : ""}>Next ${icon("arrowRight", 14)}</button>
          </div>
        ` : ""}
      ` : `
        <div class="empty-state">
          <div class="es-icon">${icon("building", 22)}</div>
          <h3>No colleges match those filters</h3>
          <p>Broaden your state, type, or search query to see more institutions.</p>
          <button type="button" class="btn btn-secondary sm" id="resetColFilters">Reset filters</button>
        </div>
      `}

      ${ui.collegeCompare.length ? `
        <div class="compare-dock">
          <span><strong>${ui.collegeCompare.length}</strong> college${ui.collegeCompare.length === 1 ? "" : "s"} selected for comparison (max 3)</span>
          <div style="display:flex;gap:8px">
            <button type="button" class="btn btn-ghost sm" style="color:#E3E7E7" id="clearColCmp">Clear</button>
            <button type="button" class="btn btn-primary sm" id="openColCmp">Compare side by side</button>
          </div>
        </div>
      ` : ""}
    `;
    return renderWorkspaceShell("colleges", [{ label: "Explore", href: "/phase1/explore" }, { label: "Colleges" }], html);
  }

  function renderCollegeDetail(id) {
    const detail = data.collegeDetailCache.get(id);
    if (!detail) {
      return renderWorkspaceShell("colleges", [{ label: "Colleges", href: "/phase1/colleges" }, { label: "Loading…" }],
        `<div class="card"><div class="skeleton" style="width:45%;height:26px;margin-bottom:14px"></div><div class="skeleton" style="width:80%;margin-bottom:10px"></div><div class="skeleton" style="width:65%"></div></div>`);
    }
    const { college: col, courses, scholarships } = detail;
    recordRecent({ type: "college", id: col.id, title: col.name, subtitle: [col.city, col.state].filter(Boolean).join(", "), href: `/phase1/colleges/${col.id}`, ts: Date.now() });
    const saved = isSaved("colleges", col.id);
    const siteUrl = safeHref(col.website);
    const uniqueExams = [...new Map(courses.filter((c) => c.exam_id).map((c) => [c.exam_id, { id: c.exam_id, name: c.exam_name, url: c.exam_url }])).values()];

    const html = `
      <div class="card" style="padding:var(--sp-2xl);margin-bottom:var(--sp-l)">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:20px">
          <div style="max-width:720px">
            <div class="card-meta" style="margin-bottom:10px">
              <span class="tag teal">${esc(col.type || "Institution")}</span>
              ${col.nirf_rank ? `<span class="tag">NIRF #${col.nirf_rank}</span>` : ""}
              ${col.hostel ? `<span class="tag">Hostel available</span>` : ""}
            </div>
            <h1 class="t-h1" style="margin:0 0 8px">${esc(col.name)}</h1>
            <p class="t-body-lg" style="margin:0;display:flex;align-items:center;gap:6px">${icon("mapPin", 16)} ${esc([col.city, col.state].filter(Boolean).join(", ") || "India")}</p>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;min-width:200px">
            <button type="button" class="btn btn-primary" data-add-rm-generic="college|${esc(col.id)}|${esc(col.name)}|${esc([col.city, col.state].filter(Boolean).join(", "))}|/phase1/colleges/${esc(col.id)}">${icon("plus", 15)} Add to Roadmap</button>
            <button type="button" class="btn btn-secondary" data-save-generic="colleges|${esc(col.id)}|${esc(col.name)}|${esc([col.city, col.state].filter(Boolean).join(", "))}|/phase1/colleges/${esc(col.id)}">${icon(saved ? "bookmarkFilled" : "bookmark", 15)} ${saved ? "Saved" : "Save college"}</button>
            ${siteUrl ? `<a class="btn btn-ghost sm" href="${esc(siteUrl)}" target="_blank" rel="noopener noreferrer">Official website ${icon("external", 13)}</a>` : ""}
          </div>
        </div>
      </div>

      <section class="card" style="margin-bottom:var(--sp-l)">
        <h2 class="t-h3" style="margin-bottom:14px">Courses, entrance exams &amp; fee notes (${courses.length})</h2>
        ${courses.length ? `
          <div class="table-wrap">
            <table class="k-table">
              <thead><tr><th>Programme</th><th>Field</th><th>Entrance / Route</th><th>Annual fee</th><th>Seats</th></tr></thead>
              <tbody>
                ${courses.map((c) => `
                  <tr>
                    <td><b>${esc(c.name)}</b>${c.fee_note ? `<div class="t-sec" style="font-size:12px;margin-top:4px">${esc(c.fee_note)}${safeHref(c.fee_source) ? ` <a href="${esc(safeHref(c.fee_source))}" target="_blank" rel="noopener noreferrer">Source</a>` : ""}</div>` : ""}</td>
                    <td>${esc(c.goal_label)}</td>
                    <td>${c.exam_id ? `<a href="/phase1/exams/${esc(c.exam_id)}" data-link>${esc(c.exam_name || c.exam_id)}</a>` : esc(c.route || "—")}</td>
                    <td class="font-mono" style="white-space:nowrap">${esc(fmtFee(c.fee_lakh_per_year, c.fee_lakh_per_year))}</td>
                    <td>${c.seats || "—"}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        ` : `<p class="t-sec" style="margin:0">No course rows linked yet. Visit the official website for current offerings.</p>`}
      </section>

      <div class="grid-12">
        <section class="card col-span-6">
          <h2 class="t-h4" style="margin-bottom:12px">Admission process &amp; exams</h2>
          ${uniqueExams.length ? `
            <div style="display:flex;flex-direction:column;gap:8px">
              ${uniqueExams.map((ex) => `
                <a href="/phase1/exams/${esc(ex.id)}" data-link style="display:flex;justify-content:space-between;align-items:center;padding:10px 12px;border:1px solid var(--border);border-radius:var(--r-md);text-decoration:none;color:var(--ink);font-size:13.5px">
                  <strong>${esc(ex.name)}</strong>${icon("chevronRight", 14)}
                </a>
              `).join("")}
            </div>
          ` : `<p class="t-sec" style="margin:0">Verify current admission process on the institution’s official portal.</p>`}
        </section>

        <section class="card col-span-6">
          <h2 class="t-h4" style="margin-bottom:12px">Scholarships to check</h2>
          <div style="display:flex;flex-direction:column;gap:10px">
            ${(scholarships || []).slice(0, 4).map((sc) => `
              <div style="padding-bottom:10px;border-bottom:1px solid var(--border)">
                <div style="display:flex;justify-content:space-between;gap:8px;align-items:center">
                  <b style="font-size:13.5px">${esc(sc.name)}</b>
                  <span class="badge ${sc.confirmed ? "badge-live" : "badge-dev"}" style="font-size:10.5px">${sc.confirmed ? "Confirmed" : "Expected"}</span>
                </div>
                <p class="t-sec" style="margin:4px 0 0;font-size:12.5px">${esc(sc.amount || "")} ${safeHref(sc.official_url) ? `· <a href="${esc(safeHref(sc.official_url))}" target="_blank" rel="noopener noreferrer">Official site</a>` : ""}</p>
              </div>
            `).join("")}
          </div>
        </section>
      </div>
    `;
    return renderWorkspaceShell("colleges", [{ label: "Colleges", href: "/phase1/colleges" }, { label: col.name }], html);
  }

  // ---------- 8. MY PROFILE ----------
  function renderProfile() {
    const p = state.profile;
    const comp = profileCompletion();
    const tab = ui.profileTab;
    const savedList = state.saved[tab] || [];

    const html = `
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:16px;margin-bottom:var(--sp-xl)">
        <div>
          <h1 class="t-h1" style="margin:0 0 6px">My Profile</h1>
          <p class="t-sec" style="margin:0">Academic details that make your exploration sharper, never a social profile.</p>
        </div>
        <button type="button" class="btn btn-primary sm" id="editProfileBtn">${icon("edit", 14)} Edit profile</button>
      </div>

      <div class="card compact teal-tint" style="margin-bottom:var(--sp-l)">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;margin-bottom:10px">
          <div><b>Profile completion: ${comp.pct}%</b> · <span class="t-sec">${comp.done} of ${comp.total} items added</span></div>
          ${comp.missing.length ? `<span class="t-sec">Optional next: ${esc(comp.missing[0])}</span>` : `<span class="badge badge-live">Complete</span>`}
        </div>
        <div class="progress-track"><div class="progress-fill" style="width:${comp.pct}%"></div></div>
      </div>

      <div class="grid-12" style="margin-bottom:var(--sp-xl)">
        <section class="card col-span-6">
          <div class="card-head"><h2 class="t-h4">Personal &amp; academic background</h2></div>
          <dl style="display:grid;grid-template-columns:150px 1fr;gap:10px 14px;margin:0;font-size:14px">
            <dt class="t-sec">Name</dt><dd style="margin:0;font-weight:500">${esc(p.name || "Not added yet")}</dd>
            <dt class="t-sec">Stage</dt><dd style="margin:0;text-transform:capitalize">${esc(p.stage || "Exploring")}</dd>
            <dt class="t-sec">Class / Qualification</dt><dd style="margin:0">${esc(p.classLevel || "Not set")}</dd>
            <dt class="t-sec">Stream</dt><dd style="margin:0"><span class="tag teal">${esc(p.stream || "Not set")}</span></dd>
            <dt class="t-sec">Location preference</dt><dd style="margin:0">${esc(p.location || "Open to any")}</dd>
            <dt class="t-sec">Academic performance</dt><dd style="margin:0">${esc(p.performance || "Optional — not added")}</dd>
          </dl>
        </section>
        <section class="card col-span-6">
          <div class="card-head"><h2 class="t-h4">Subjects, interests &amp; preferences</h2></div>
          <div style="display:flex;flex-direction:column;gap:14px">
            <div><span class="t-meta" style="display:block;margin-bottom:6px">Subjects</span><div class="chip-group">${p.subjects.length ? p.subjects.map((s) => `<span class="tag">${esc(s)}</span>`).join("") : `<span class="t-sec">None selected</span>`}</div></div>
            <div><span class="t-meta" style="display:block;margin-bottom:6px">Interests</span><div class="chip-group">${p.interests.length ? p.interests.map((s) => `<span class="tag teal">${esc(s)}</span>`).join("") : `<span class="t-sec">None selected yet</span>`}</div></div>
            <div><span class="t-meta" style="display:block;margin-bottom:6px">Pathway preferences</span><div class="chip-group">${p.preferences.length ? p.preferences.map((s) => `<span class="tag">${esc(s)}</span>`).join("") : `<span class="t-sec">None selected yet</span>`}</div></div>
          </div>
        </section>
      </div>

      <section>
        <h2 class="t-h3" style="margin-bottom:14px">Saved opportunities</h2>
        <div class="tabs" style="margin-bottom:16px">
          ${[["careers", "Careers"], ["courses", "Courses"], ["exams", "Exams"], ["colleges", "Colleges"]].map(([k, lbl]) => `
            <button type="button" class="tab-btn ${tab === k ? "active" : ""}" data-profile-tab="${k}">${lbl} (${(state.saved[k] || []).length})</button>
          `).join("")}
        </div>
        ${savedList.length ? `
          <div class="grid-12">
            ${savedList.map((item) => `
              <div class="card compact col-span-4" style="display:flex;flex-direction:column;gap:8px">
                <span class="t-meta">${esc(tab.slice(0, -1))}</span>
                <a href="${esc(item.href)}" data-link style="font-weight:600;color:var(--ink);text-decoration:none;font-size:15px">${esc(item.title)}</a>
                <span class="t-sec">${esc(item.subtitle || "")}</span>
                <div class="card-foot">
                  <button type="button" class="btn btn-text sm" data-add-rm-generic="${esc(tab.slice(0, -1))}|${esc(item.id)}|${esc(item.title)}|${esc(item.subtitle || "")}|${esc(item.href)}">+ Roadmap</button>
                  <button type="button" class="btn btn-ghost sm" data-unsave="${tab}|${esc(item.id)}">Remove</button>
                </div>
              </div>
            `).join("")}
          </div>
        ` : `
          <div class="empty-state" style="padding:36px 20px">
            <div class="es-icon">${icon("bookmark", 20)}</div>
            <h3>Nothing saved here yet</h3>
            <p>Start exploring and keep the opportunities that interest you close.</p>
            <a class="btn btn-primary sm" href="/phase1/explore" data-link>Start exploring</a>
          </div>
        `}
      </section>
    `;
    return renderWorkspaceShell("profile", [{ label: "My Profile" }], html);
  }

  // ---------- 9. MY ROADMAP (Direct Visual Pathways in PCB Route Style) ----------
  function buildCareerPathStops(car) {
    const stops = [];
    const streams = (car.streams || []).join(" / ");
    if (streams) {
      stops.push({ label: streams, tag: "Stream", icon: "bookOpen", href: "/phase1/explore" });
    }
    const examsRaw = String(car.exams || "").trim();
    if (examsRaw && !/^merit\b/i.test(examsRaw)) {
      const examName = examsRaw.split("·")[0].trim();
      const exam = (data.exams || []).find((e) => {
        const name = String(e.name || "").toLowerCase();
        const want = examName.toLowerCase();
        return name === want || name.includes(want) || want.includes(name);
      });
      stops.push({
        label: examName,
        tag: "Entrance exam",
        icon: "fileText",
        href: exam ? `/phase1/exams/${esc(exam.id)}` : "/phase1/exams",
      });
    }
    if (car.degree) {
      stops.push({ label: car.degree.split("·")[0].trim(), tag: car.duration ? `Degree · ${car.duration}` : "Degree", icon: "gradCap", href: `/phase1/careers/${car.id}` });
    }
    const firstRole = (car.roles || [])[0];
    if (firstRole) {
      stops.push({ label: firstRole, tag: "Career", icon: "briefcase", final: true, href: `/phase1/careers/${car.id}` });
    }
    return stops;
  }

  function renderRoadmap() {
    const filter = ui.roadmapFilter;
    const filtered = state.roadmap.filter((r) => filter === "all" || r.status === filter);
    const counts = {
      all: state.roadmap.length,
      completed: state.roadmap.filter((r) => r.status === "completed").length,
      current: state.roadmap.filter((r) => r.status === "current").length,
      upcoming: state.roadmap.filter((r) => r.status === "upcoming").length,
      optional: state.roadmap.filter((r) => r.status === "optional").length,
    };
    const pct = counts.all ? Math.round((counts.completed / counts.all) * 100) : 0;
    const STATUS_BADGE = {
      completed: ["Completed", "badge-live"],
      current: ["Current", "badge-beta"],
      upcoming: ["Upcoming", "badge-beta"],
      optional: ["Optional", "badge-soon"],
    };

    // Match saved degree/career items to real careers.json entries for direct visual routes
    const routeItems = state.roadmap
      .map((item) => ({ item, car: data.careers.find((c) => c.id === item.refId) }))
      .filter((x) => x.car);
    const activeRouteIdx = Math.max(0, Math.min(routeItems.length - 1, ui.roadmapRouteIdx || 0));
    const activeRoute = routeItems[activeRouteIdx] || null;
    const activeStops = activeRoute ? buildCareerPathStops(activeRoute.car) : [];

    const html = `
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:16px;margin-bottom:32px">
        <div>
          <h1 class="vd-h2" style="margin:0 0 6px">My Roadmap</h1>
          <p class="vd-sub" style="margin:0">Visual pathways for every degree you save — built only from verified routes.</p>
        </div>
        <button type="button" class="vd-btn-orange sm" id="addCustomRmBtn">${icon("plus", 15)} Add step</button>
      </div>

      ${routeItems.length ? `
        <section class="rmp-pathway-band" aria-label="Visual degree pathway">
          <div class="rmp-pw-head">
            <div>
              <span class="rmp-kicker">Saved degree pathway</span>
              <h2>${esc(activeRoute.car.title)}</h2>
            </div>
            <div class="rmp-head-actions">
              <button type="button" class="btn btn-secondary sm" data-rm-del="${esc(activeRoute.item.id)}">${icon("trash", 14)} Remove</button>
            </div>
          </div>

          ${routeItems.length > 1 ? `
            <div class="rmp-tabs" role="tablist" aria-label="Switch saved degree pathway">
              ${routeItems.map((ri, i) => `
                <button type="button" class="rm-tab ${i === activeRouteIdx ? "is-on" : ""}" data-rm-route-tab="${i}" role="tab" aria-selected="${i === activeRouteIdx}">
                  <span>${esc(ri.car.title)}</span>
                </button>
              `).join("")}
            </div>
          ` : ""}

          <div class="rm-map-wrap is-drawn rmp-route-wrap">
            <div class="rm-linear">
              ${activeStops.map((s, si) => `
                <a class="rm-stop is-blue ${s.final ? "is-final" : ""}" href="${esc(s.href)}" data-link style="--st-i:${si}">
                  <span class="rm-node">${icon(s.icon, 15)}</span>
                  <span class="rm-lbl">${esc(s.label)}</span>
                  <small class="rmp-tag">${esc(s.tag)}</small>
                </a>
                ${si < activeStops.length - 1 ? `<span class="rm-track is-blue" aria-hidden="true" style="--st-i:${si}"></span>` : ""}
              `).join("")}
            </div>
          </div>
          <p class="rmp-note">${esc(activeRoute.car.source_note || "Verify exact subject rules and exam patterns on the official notice before applying.")}</p>
        </section>
      ` : `
        <section class="rmp-empty-band">
          <h3>No degrees saved yet</h3>
          <p>Explore careers and click “Add to Roadmap” to see your direct pathway from stream to career.</p>
          <a class="vd-btn-orange sm" href="/phase1/explore" data-link>Explore degrees →</a>
        </section>
      `}

      ${counts.all ? `
        <div style="margin:36px 0 20px">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <span style="font-size:15px;font-weight:700;color:var(--ink)">Checklist progress</span>
            <span style="font-size:14px;font-weight:700;color:var(--blue)">${counts.completed}/${counts.all} completed (${pct}%)</span>
          </div>
          <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
        </div>
      ` : ""}

      ${counts.all ? `
        <div class="tabs" style="margin-bottom:20px">
          ${[["all", "All"], ["completed", "Completed"], ["current", "Current"], ["upcoming", "Upcoming"], ["optional", "Optional"]].map(([k, lbl]) => `
            <button type="button" class="tab-btn ${filter === k ? "active" : ""}" data-rm-filter="${k}">${lbl} (${counts[k]})</button>
          `).join("")}
        </div>

        <div class="rmp-list">
          ${filtered.map((item) => {
            const [stLbl, stCls] = STATUS_BADGE[item.status] || STATUS_BADGE.upcoming;
            return `
              <div class="rmp-row">
                <div style="min-width:0;flex:1">
                  <div class="card-meta" style="margin-bottom:4px">
                    <span class="badge ${stCls}">${stLbl}</span>
                    <span class="t-meta">${esc(item.type)}</span>
                  </div>
                  ${item.href ? `<a href="${esc(item.href)}" data-link style="font-weight:700;font-size:16px;color:var(--ink);text-decoration:none">${esc(item.title)}</a>` : `<b style="font-size:16px">${esc(item.title)}</b>`}
                  ${item.subtitle ? `<p class="t-sec" style="margin:2px 0 0">${esc(item.subtitle)}</p>` : ""}
                  ${item.note ? `<p class="t-sec" style="margin:6px 0 0">${esc(item.note)}</p>` : ""}
                </div>
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                  <select class="select" style="width:auto;height:38px;font-size:14px" data-rm-status="${esc(item.id)}" aria-label="Change status">
                    <option value="completed" ${item.status === "completed" ? "selected" : ""}>Completed</option>
                    <option value="current" ${item.status === "current" ? "selected" : ""}>Current</option>
                    <option value="upcoming" ${item.status === "upcoming" ? "selected" : ""}>Upcoming</option>
                    <option value="optional" ${item.status === "optional" ? "selected" : ""}>Optional</option>
                  </select>
                  <button type="button" class="btn btn-icon sm" data-rm-note="${esc(item.id)}" title="Edit note" aria-label="Edit note">${icon("edit", 14)}</button>
                  <button type="button" class="btn btn-icon sm" data-rm-del="${esc(item.id)}" title="Remove" aria-label="Remove item">${icon("trash", 14)}</button>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      ` : ""}
    `;
    return renderWorkspaceShell("roadmap", [{ label: "My Roadmap" }], html);
  }

  // ---------- 10. CONNECT & GUIDANCE (Honest Phase 1 Availability Pages) ----------
  function renderConnect() {
    const html = `
      <div class="card" style="padding:var(--sp-3xl);max-width:780px">
        <span class="badge badge-soon" style="margin-bottom:16px">Coming soon</span>
        <h1 class="t-h1" style="margin:0 0 12px">Connect with peers &amp; alumni</h1>
        <p class="t-body-lg" style="margin:0 0 24px">Something useful is taking shape here. We’re designing a calm, moderated space to learn from students who took alternative routes after Science — without social-media noise.</p>
        <div class="alert info" style="margin-bottom:24px">
          ${icon("info", 18)}
          <div><strong>Phase 1 status:</strong> Not live yet. In the meantime, explore the source-linked published interviews on the KITE landing page.</div>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <a class="btn btn-primary" href="/phase1/explore" data-link>Explore careers</a>
          <a class="btn btn-secondary" href="/phase1#student-journeys" data-link>Read student journeys</a>
        </div>
      </div>
    `;
    return renderWorkspaceShell("connect", [{ label: "Connect" }], html);
  }

  function renderGuidance() {
    const html = `
      <div class="card" style="padding:var(--sp-3xl);max-width:780px">
        <span class="badge badge-dev" style="margin-bottom:16px">In development</span>
        <h1 class="t-h1" style="margin:0 0 12px">Guidance &amp; mentor check-ins</h1>
        <p class="t-body-lg" style="margin:0 0 24px">Kite is building structured human check-ins for big academic decisions like narrowing a shortlist or comparing college options. No launch date is promised until quality and review standards are ready.</p>
        <div class="grid-12" style="margin-bottom:24px">
          <div class="card compact col-span-6" style="background:var(--bg)"><b style="display:block;margin-bottom:4px">Shortlist review</b><span class="t-sec">Share your Roadmap with a real counsellor for a second perspective.</span></div>
          <div class="card compact col-span-6" style="background:var(--bg)"><b style="display:block;margin-bottom:4px">Parent summary sheet</b><span class="t-sec">Clear, source-backed explanation of degree routes, fees and exams.</span></div>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <a class="btn btn-primary" href="/phase1/roadmap" data-link>Build your Roadmap first</a>
          <a class="btn btn-secondary" href="/phase1/exams" data-link>Check official exam sources</a>
        </div>
      </div>
    `;
    return renderWorkspaceShell("guidance", [{ label: "Guidance" }], html);
  }

  // ---------- Main Render ----------
  async function renderApp() {
    const root = document.getElementById("app");
    const route = parseRoute(location.pathname);

    if (!data.loaded) {
      root.innerHTML = `<div style="min-height:100vh;display:grid;place-items:center;background:var(--bg)"><div style="text-align:center">${logoMark(32)}<p class="t-sec" style="margin-top:12px">Loading Kite…</p></div></div>`;
      await loadCoreData();
    }

    if (route.view === "landing") {
      root.innerHTML = renderLanding({
        careers: data.careers,
        totals: data.totals,
        categoryList: getCategoryList(),
        catSlug: slugify,
        activeStream: ui.homeStream,
        activeCluster: ui.homeCluster || "",
        selectedInterests: ui.homeInterests,
        activeJourneyIdx: ui.activeJourneyIdx || 0,
        heroCenterIdx: ui.heroCenterIdx || 0,
        kiteGhostDone: Boolean(ui.kiteGhostDone),
      });
      // Keep the selected route tab visible in the horizontal route rail
      const journeyRail = document.querySelector("#student-journeys .rm-tabs");
      const journeyOn = journeyRail && journeyRail.querySelector(".rm-tab.is-on");
      if (journeyRail && journeyOn) {
        journeyRail.scrollLeft = Math.max(0, journeyOn.offsetLeft - journeyRail.clientWidth / 2 + journeyOn.offsetWidth / 2);
      }
      attachSectionSpy();
      startHeroCarousel();
      attachKiteDragAndDrop();
      attachRouteScrollReveal();
      return;
    }
    if (route.view === "onboarding") {
      const sameStep = ui.lastQuizStep === state.onboardStep;
      root.innerHTML = window.KiteQuiz
        ? window.KiteQuiz.renderQuiz(state.profile, state.quiz, state.onboardStep, data.careers, {
            isSavedFn: (id) => isSaved("careers", id),
            inRoadmapFn: (id) => state.roadmap.some((r) => r.type === "career" && r.refId === id),
          })
        : renderOnboarding(state.profile, state.onboardStep);
      if (sameStep) {
        root.querySelectorAll(".qz-step-anim").forEach((el) => { el.classList.remove("qz-step-anim"); });
      }
      ui.lastQuizStep = state.onboardStep;
      return;
    }
    if (route.view === "dashboard") { root.innerHTML = renderDashboard(); return; }
    if (route.view === "explore") {
      const qp = new URLSearchParams(location.search).get("q");
      if (qp && !ui.exploreSearch) ui.exploreSearch = qp;
      root.innerHTML = renderExplore();
      return;
    }
    if (route.view === "category") { root.innerHTML = renderCategory(route.slug); return; }
    if (route.view === "career-detail") { root.innerHTML = renderCareerDetail(route.id); return; }
    if (route.view === "courses") {
      root.innerHTML = renderCourses();
      if (!data.coursesLoaded) { await ensureCourses(); root.innerHTML = renderCourses(); }
      return;
    }
    if (route.view === "course-detail") {
      if (!data.coursesLoaded) await ensureCourses();
      root.innerHTML = renderCourseDetail(route.slug);
      return;
    }
    if (route.view === "exams") { root.innerHTML = renderExams(); return; }
    if (route.view === "exam-detail") { root.innerHTML = renderExamDetail(route.id); return; }
    if (route.view === "colleges") {
      root.innerHTML = renderColleges();
      if (!data.collegesCache || ui.loadingColleges) {
        await fetchColleges();
        root.innerHTML = renderColleges();
      }
      return;
    }
    if (route.view === "college-detail") {
      root.innerHTML = renderCollegeDetail(route.id);
      if (!data.collegeDetailCache.has(route.id)) {
        await fetchCollegeDetail(route.id);
        root.innerHTML = renderCollegeDetail(route.id);
      }
      return;
    }
    if (route.view === "profile") { root.innerHTML = renderProfile(); return; }
    if (route.view === "roadmap") { root.innerHTML = renderRoadmap(); return; }
    if (route.view === "connect") { root.innerHTML = renderConnect(); return; }
    if (route.view === "guidance") { root.innerHTML = renderGuidance(); return; }
  }

  // ---------- Event Delegation ----------
  function bindEvents() {
    document.addEventListener("click", async (e) => {
      // Back to top (landing)
      if (e.target.closest("#kiteToTop")) {
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }

      // Internal SPA link
      const link = e.target.closest("a[data-link]");
      if (link && !e.metaKey && !e.ctrlKey && !e.shiftKey) {
        e.preventDefault();
        navigate(link.getAttribute("href"));
        return;
      }

      // Smooth scroll link on landing
      const scrollLink = e.target.closest("a[data-scroll]");
      if (scrollLink) {
        const id = scrollLink.dataset.scroll;
        if (parseRoute(location.pathname).view !== "landing") {
          e.preventDefault();
          navigate("/phase1");
          setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth" }), 80);
        } else {
          e.preventDefault();
          document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
        }
        return;
      }

      // Save career bookmark
      const saveCareer = e.target.closest("[data-save-career]");
      if (saveCareer) {
        e.stopPropagation();
        const c = data.careers.find((x) => x.id === saveCareer.dataset.saveCareer);
        if (c) toggleSaved("careers", { id: c.id, title: c.title, subtitle: c.category, href: `/phase1/careers/${c.id}` });
        renderApp();
        return;
      }

      // Add career to roadmap
      const addRmCareer = e.target.closest("[data-add-rm-career]");
      if (addRmCareer) {
        e.stopPropagation();
        const c = data.careers.find((x) => x.id === addRmCareer.dataset.addRmCareer);
        if (c) addToRoadmap({ type: "career", refId: c.id, title: c.title, subtitle: `${c.category} · ${c.duration}`, href: `/phase1/careers/${c.id}` });
        renderApp();
        return;
      }

      // Generic save / unsave / roadmap
      const saveGen = e.target.closest("[data-save-generic]");
      if (saveGen) {
        const [type, id, title, subtitle, href] = saveGen.dataset.saveGeneric.split("|");
        toggleSaved(type, { id, title, subtitle, href });
        renderApp();
        return;
      }
      const unsave = e.target.closest("[data-unsave]");
      if (unsave) {
        const [type, id] = unsave.dataset.unsave.split("|");
        state.saved[type] = (state.saved[type] || []).filter((x) => x.id !== id);
        saveState();
        showToast("Removed from saved items.");
        renderApp();
        return;
      }
      const addGen = e.target.closest("[data-add-rm-generic]");
      if (addGen) {
        const [type, refId, title, subtitle, href] = addGen.dataset.addRmGeneric.split("|");
        addToRoadmap({ type, refId, title, subtitle, href });
        renderApp();
        return;
      }

      // Clickable card navigation
      const navCard = e.target.closest("[data-nav]");
      if (navCard && !e.target.closest("a, button, input, select, label")) {
        navigate(navCard.dataset.nav);
        return;
      }

      // Sidebar controls
      if (e.target.closest("#wsCollapseBtn")) { state.sidebarCollapsed = true; saveState(); renderApp(); return; }
      if (e.target.closest("#wsExpandBtn")) { state.sidebarCollapsed = false; saveState(); renderApp(); return; }
      if (e.target.closest("#wsMobileBtn")) { ui.drawerOpen = true; renderApp(); return; }
      if (e.target.closest("#wsBackdrop")) { ui.drawerOpen = false; renderApp(); return; }

      const cfStreamBtn = e.target.closest("[data-cf-stream]");
      if (cfStreamBtn) {
        ui.careerFilters.stream = cfStreamBtn.dataset.cfStream || "";
        renderApp();
        return;
      }

      // Hero "What did you take?" pill -> preselect stream and scroll smoothly to #pathways
      const heroStream = e.target.closest("[data-hero-stream]");
      if (heroStream) {
        ui.homeStream = heroStream.dataset.heroStream;
        ui.homeCluster = "";
        renderApp();
        setTimeout(() => document.getElementById("pathways")?.scrollIntoView({ behavior: "smooth" }), 40);
        return;
      }

      // Homepage interactive PCB / PCM / PCMB / All switcher
      const streamPick = e.target.closest("[data-stream-pick]");
      if (streamPick) {
        ui.homeStream = streamPick.dataset.streamPick;
        renderApp();
        return;
      }

      // Branching Science Pathway cluster toggle
      const pwCluster = e.target.closest("[data-pw-cluster]");
      if (pwCluster) {
        const cid = pwCluster.dataset.pwCluster;
        ui.homeCluster = !cid || ui.homeCluster === cid ? "" : cid;
        ui.skipPathwayAnim = true;
        renderApp();
        return;
      }

      // Unexpected Career Discovery — "Surprise me with another career"
      if (e.target.closest("#surpriseCareerBtn") || e.target.closest("#surpriseAgainBtn")) {
        const pool = data.careers.filter((c) => c.id !== ui.surpriseId);
        if (pool.length) {
          const pick = pool[Math.floor(Math.random() * pool.length)];
          ui.surpriseId = pick.id;
          ui.skipPathwayAnim = true;
          renderApp();
        }
        return;
      }
      if (e.target.closest("#surpriseCloseBtn")) {
        ui.surpriseId = "";
        ui.skipPathwayAnim = true;
        renderApp();
        return;
      }

      // Netflix-ease horizontal discovery rail arrows
      if (e.target.closest("#railPrev")) {
        document.getElementById("unexpectedRail")?.scrollBy({ left: -560, behavior: "smooth" });
        return;
      }
      if (e.target.closest("#railNext")) {
        document.getElementById("unexpectedRail")?.scrollBy({ left: 560, behavior: "smooth" });
        return;
      }

      // Toggle Constellation List View
      if (e.target.closest("#kxToggleListView")) {
        ui.constellationListView = !ui.constellationListView;
        renderApp();
        return;
      }

      // Tinder Card Stack controls
      if (e.target.closest("#kxToggleSeeAll")) {
        ui.deckSeeAll = !ui.deckSeeAll;
        renderApp();
        return;
      }
      if (e.target.closest("#kxSwipeYes")) { triggerSwipe("yes"); return; }
      if (e.target.closest("#kxSwipeNo")) { triggerSwipe("no"); return; }
      if (e.target.closest("#kxSwipeUndo")) {
        const last = (ui.swipeHistory || []).pop();
        if (last) {
          if (last.action === "yes") ui.homeInterests = ui.homeInterests.filter((x) => x !== last.id);
          else ui.skippedInterests = (ui.skippedInterests || []).filter((x) => x !== last.id);
          renderApp();
        }
        return;
      }
      if (e.target.closest("#kxResetDeck")) {
        ui.skippedInterests = [];
        ui.swipeHistory = [];
        renderApp();
        return;
      }

      // Replay route-map animation on Real Journeys
      if (e.target.closest("#rmReplayBtn")) {
        const map = document.getElementById("rmRouteMap");
        if (map) {
          map.classList.remove("is-drawn");
          void map.offsetWidth;
          map.classList.add("is-drawn");
        }
        return;
      }

      // Scroll the route rail left / right
      const jScroll = e.target.closest("[data-journey-scroll]");
      if (jScroll) {
        const rail = document.querySelector("#student-journeys .rm-tabs");
        if (rail) rail.scrollBy({ left: Number(jScroll.dataset.journeyScroll || 1) * 280, behavior: "smooth" });
        return;
      }

      // Journey stage tabs
      const jTab = e.target.closest("[data-journey-tab]");
      if (jTab) {
        ui.activeJourneyIdx = Number(jTab.dataset.journeyTab || 0);
        renderApp();
        return;
      }

      // Homepage multi-select interest bubbles / ribbons (tap stops ghost hand)
      const homeInt = e.target.closest("[data-home-interest]");
      if (homeInt) {
        ui.kiteGhostDone = true;
        const id = homeInt.dataset.homeInterest;
        ui.homeInterests = ui.homeInterests.includes(id)
          ? ui.homeInterests.filter((x) => x !== id)
          : [...ui.homeInterests, id];
        if (!ui.homeInterests.length) ui.homeMotivation = "";
        ui.skipPathwayAnim = true;
        renderApp();
        return;
      }
      if (e.target.closest("#homeInterestClear")) {
        ui.homeInterests = [];
        ui.homeMotivation = "";
        ui.skipPathwayAnim = true;
        renderApp();
        return;
      }
      const homeMot = e.target.closest("[data-home-motivation]");
      if (homeMot) {
        const mid = homeMot.dataset.homeMotivation;
        ui.homeMotivation = ui.homeMotivation === mid ? "" : mid;
        ui.skipPathwayAnim = true;
        renderApp();
        return;
      }
      if (e.target.closest("#homeInterestGo")) {
        if (!ui.homeInterests.length) return;
        ui.careerFilters.interests = [...ui.homeInterests];
        ui.careerFilters.stream = ["pcb", "pcm", "pcmb"].includes(ui.homeStream) ? ui.homeStream.toUpperCase() : "";
        ui.careerFilters.q = "";
        ui.exploreSearch = "";
        ui.careerFilters.showAdvanced = true;
        navigate("/phase1/explore");
        return;
      }
      // Close modal
      if (e.target.closest("[data-close-modal]") || e.target.id === "modalBackdrop") { closeModal(); return; }

      // Hero Career Card Carousel arrows
      if (e.target.closest("#hcPrev")) { shiftHeroCarousel(-1); return; }
      if (e.target.closest("#hcNext")) { shiftHeroCarousel(1); return; }

      // My Roadmap pathway tabs
      const rmRTab = e.target.closest("[data-rm-route-tab]");
      if (rmRTab) {
        ui.roadmapRouteIdx = Number(rmRTab.dataset.rmRouteTab || 0);
        renderApp();
        return;
      }

      // Onboarding / 5-Step Quiz controls
      const qzJump = e.target.closest("[data-qz-jump]");
      if (qzJump) {
        const target = Number(qzJump.dataset.qzJump);
        if (state.onboardStep === 0) {
          const nmEl = document.getElementById("obName");
          if (nmEl) state.profile.name = nmEl.value.trim();
          const clEl = document.getElementById("obClass");
          if (clEl) state.profile.classLevel = clEl.value;
        }
        if (!Number.isNaN(target) && target >= 0 && target < 5) {
          state.onboardStep = target;
          saveState();
          window.scrollTo({ top: 0, behavior: "smooth" });
          renderApp();
        }
        return;
      }
      const qzSingle = e.target.closest("[data-qz-single]");
      if (qzSingle) {
        state.quiz[qzSingle.dataset.qzSingle] = qzSingle.dataset.val;
        saveState();
        renderApp();
        return;
      }
      const qzMulti = e.target.closest("[data-qz-multi]");
      if (qzMulti) {
        const k = qzMulti.dataset.qzMulti;
        const val = qzMulti.dataset.val;
        const arr = state.quiz[k] || [];
        state.quiz[k] = arr.includes(val) ? arr.filter((x) => x !== val) : [...arr, val];
        saveState();
        renderApp();
        return;
      }
      const qzMax = e.target.closest("[data-qz-multi-max]");
      if (qzMax) {
        const k = qzMax.dataset.qzMultiMax;
        const max = Number(qzMax.dataset.max || 4);
        const val = qzMax.dataset.val;
        const arr = state.quiz[k] || [];
        if (arr.includes(val)) {
          state.quiz[k] = arr.filter((x) => x !== val);
        } else if (arr.length < max) {
          state.quiz[k] = [...arr, val];
        } else {
          showToast(`You can pick up to ${max} options here.`);
          return;
        }
        saveState();
        renderApp();
        return;
      }
      if (e.target.closest("#qzRetake")) {
        state.onboardStep = 1;
        saveState();
        window.scrollTo({ top: 0, behavior: "smooth" });
        renderApp();
        return;
      }
      if (e.target.closest("#qzAddTop3")) {
        const ids = (document.getElementById("qzTop3Ids")?.value || "").split(",").filter(Boolean);
        let added = 0;
        ids.forEach((id) => {
          const c = data.careers.find((x) => x.id === id);
          if (c && !state.roadmap.some((r) => r.type === "career" && r.refId === c.id)) {
            state.roadmap.push({
              id: "rm_" + Date.now() + "_" + Math.random().toString(36).slice(2, 6),
              type: "career",
              refId: c.id,
              title: c.title,
              subtitle: `${c.category} · ${c.duration}`,
              status: "upcoming",
              href: `/phase1/careers/${c.id}`,
              note: `Added from Career Discovery Quiz (${c.exams || "Verify route"}).`,
            });
            added++;
          }
        });
        saveState();
        showToast(added ? `Added ${added} career pathway${added === 1 ? "" : "s"} to My Roadmap.` : "Those top 3 pathways are already in your Roadmap.", "success");
        renderApp();
        return;
      }
      const obRadio = e.target.closest("[data-ob-radio]");
      if (obRadio) {
        const k = obRadio.dataset.obRadio;
        state.profile[k] = obRadio.dataset.val;
        if (k === "stream") {
          state.profile.subjects = obRadio.dataset.val === "PCB"
            ? ["Physics", "Chemistry", "Biology"]
            : obRadio.dataset.val === "PCMB"
              ? ["Physics", "Chemistry", "Mathematics", "Biology"]
              : obRadio.dataset.val === "Open"
                ? []
                : ["Physics", "Chemistry", "Mathematics"];
        }
        saveState();
        renderApp();
        return;
      }
      const obMulti = e.target.closest("[data-ob-multi]");
      if (obMulti) {
        const k = obMulti.dataset.obMulti;
        const val = obMulti.dataset.val;
        const arr = state.profile[k] || [];
        state.profile[k] = arr.includes(val) ? arr.filter((x) => x !== val) : [...arr, val];
        saveState();
        renderApp();
        return;
      }
      if (e.target.closest("#obBack")) {
        state.onboardStep = Math.max(0, state.onboardStep - 1);
        saveState();
        window.scrollTo({ top: 0, behavior: "smooth" });
        renderApp();
        return;
      }
      if (e.target.closest("#obSkip")) {
        state.onboardStep = Math.min(5, state.onboardStep + 1);
        saveState();
        window.scrollTo({ top: 0, behavior: "smooth" });
        renderApp();
        return;
      }
      if (e.target.closest("#obNext")) {
        if (state.onboardStep === 0) {
          state.profile.name = document.getElementById("obName")?.value.trim() || state.profile.name || "";
          state.profile.classLevel = document.getElementById("obClass")?.value || state.profile.classLevel;
        }
        if (state.onboardStep >= 4) {
          state.onboardStep = 5;
          saveState();
          window.scrollTo({ top: 0, behavior: "smooth" });
          showToast("Your Career Pathway Blueprint is ready!", "success");
          renderApp();
          return;
        }
        state.onboardStep = Math.min(5, state.onboardStep + 1);
        saveState();
        window.scrollTo({ top: 0, behavior: "smooth" });
        renderApp();
        return;
      }

      // Explore / Filters reset
      if (e.target.closest("#cfToggleAdv")) {
        ui.careerFilters.showAdvanced = !ui.careerFilters.showAdvanced;
        renderApp();
        return;
      }
      const cfInt = e.target.closest("[data-cf-interest]");
      if (cfInt) {
        const id = cfInt.dataset.cfInterest;
        ui.careerFilters.interests = ui.careerFilters.interests.includes(id)
          ? ui.careerFilters.interests.filter((x) => x !== id)
          : [...ui.careerFilters.interests, id];
        renderApp();
        return;
      }
      const clrCf = e.target.closest("[data-clear-cf]");
      if (clrCf) {
        const k = clrCf.dataset.clearCf;
        if (k === "q") { ui.careerFilters.q = ""; ui.exploreSearch = ""; }
        else if (k === "interest") {
          ui.careerFilters.interests = ui.careerFilters.interests.filter((x) => x !== clrCf.dataset.val);
        } else {
          ui.careerFilters[k] = "";
        }
        renderApp();
        return;
      }
      if (e.target.closest("#clearExploreSearch")) {
        ui.exploreSearch = "";
        ui.careerFilters = { q: "", stream: "", category: "", interests: [], duration: "", examMode: "", workStyle: "", showAdvanced: ui.careerFilters.showAdvanced };
        renderApp();
        return;
      }
      if (e.target.closest("#resetCourseFilters")) { ui.courseFilters = { q: "", goal: "", exam: "", maxFee: "" }; renderApp(); return; }
      const clrCourse = e.target.closest("[data-clear-course]");
      if (clrCourse) { ui.courseFilters[clrCourse.dataset.clearCourse] = ""; renderApp(); return; }
      if (e.target.closest("#resetExamFilters")) { ui.examFilters = { q: "", category: "", confirmedOnly: false }; renderApp(); return; }
      if (e.target.closest("#resetColFilters")) {
        ui.collegeFilters = { q: "", state: "", type: "", goal: "", exam: "", maxFee: "", sort: "nirf", page: 1 };
        await fetchColleges();
        renderApp();
        return;
      }
      if (e.target.closest("#colPrev") && ui.collegeFilters.page > 1) {
        ui.collegeFilters.page--;
        await fetchColleges();
        window.scrollTo({ top: 0, behavior: "smooth" });
        renderApp();
        return;
      }
      if (e.target.closest("#colNext")) {
        ui.collegeFilters.page++;
        await fetchColleges();
        window.scrollTo({ top: 0, behavior: "smooth" });
        renderApp();
        return;
      }

      // Compare modals
      if (e.target.closest("#clearCourseCmp")) { ui.courseCompare = []; renderApp(); return; }
      if (e.target.closest("#openCourseCmp")) {
        const picked = ui.courseCompare.map((sl) => data.courses.find((c) => slugify(c.name + "-" + (c.exam_id || c.goal)) === sl)).filter(Boolean);
        openModal(`
          <div class="modal-head"><div><span class="t-meta">Comparison</span><h2 class="t-h3" style="margin-top:4px">Compare courses side by side</h2></div><button type="button" class="btn btn-icon sm" data-close-modal>${icon("x", 16)}</button></div>
          <div class="table-wrap"><table class="k-table"><thead><tr><th>Attribute</th>${picked.map((c) => `<th>${esc(c.name)}</th>`).join("")}</tr></thead><tbody>
            <tr><td><b>Field</b></td>${picked.map((c) => `<td>${esc(c.goal_label)}</td>`).join("")}</tr>
            <tr><td><b>Entrance / Route</b></td>${picked.map((c) => `<td>${esc(c.exam_name || c.route || "—")}</td>`).join("")}</tr>
            <tr><td><b>Annual fee range</b></td>${picked.map((c) => `<td>${esc(fmtFee(c.min_fee, c.max_fee))}</td>`).join("")}</tr>
            <tr><td><b>Offering colleges</b></td>${picked.map((c) => `<td>${c.college_count}</td>`).join("")}</tr>
          </tbody></table></div>
          <div class="modal-foot"><button type="button" class="btn btn-secondary sm" data-close-modal>Close</button></div>
        `, "lg");
        return;
      }
      if (e.target.closest("#clearColCmp")) { ui.collegeCompare = []; renderApp(); return; }
      if (e.target.closest("#openColCmp")) {
        const details = await Promise.all(ui.collegeCompare.map((id) => fetchCollegeDetail(id)));
        const valid = details.filter(Boolean);
        openModal(`
          <div class="modal-head"><div><span class="t-meta">Comparison</span><h2 class="t-h3" style="margin-top:4px">Compare colleges side by side</h2></div><button type="button" class="btn btn-icon sm" data-close-modal>${icon("x", 16)}</button></div>
          <div class="table-wrap"><table class="k-table"><thead><tr><th>Attribute</th>${valid.map((d) => `<th>${esc(d.college.name)}</th>`).join("")}</tr></thead><tbody>
            <tr><td><b>Location</b></td>${valid.map((d) => `<td>${esc([d.college.city, d.college.state].filter(Boolean).join(", "))}</td>`).join("")}</tr>
            <tr><td><b>Type</b></td>${valid.map((d) => `<td>${esc(d.college.type || "—")}</td>`).join("")}</tr>
            <tr><td><b>NIRF Rank</b></td>${valid.map((d) => `<td>${d.college.nirf_rank ? "#" + d.college.nirf_rank : "—"}</td>`).join("")}</tr>
            <tr><td><b>Courses listed</b></td>${valid.map((d) => `<td>${d.courses.length}</td>`).join("")}</tr>
            <tr><td><b>Hostel</b></td>${valid.map((d) => `<td>${d.college.hostel ? "Yes" : "Verify"}</td>`).join("")}</tr>
            <tr><td><b>Official site</b></td>${valid.map((d) => `<td>${safeHref(d.college.website) ? `<a href="${esc(safeHref(d.college.website))}" target="_blank" rel="noopener noreferrer">Visit ${icon("external", 12)}</a>` : "—"}</td>`).join("")}</tr>
          </tbody></table></div>
          <div class="modal-foot"><button type="button" class="btn btn-secondary sm" data-close-modal>Close</button></div>
        `, "lg");
        return;
      }

      // Profile tabs & edit modal
      const pTab = e.target.closest("[data-profile-tab]");
      if (pTab) { ui.profileTab = pTab.dataset.profileTab; renderApp(); return; }
      if (e.target.closest("#editProfileBtn")) {
        const p = state.profile;
        openModal(`
          <div class="modal-head"><div><span class="t-meta">My Profile</span><h2 class="t-h3" style="margin-top:4px">Edit academic profile</h2></div><button type="button" class="btn btn-icon sm" data-close-modal>${icon("x", 16)}</button></div>
          <div style="display:flex;flex-direction:column;gap:14px">
            <div class="field"><label class="field-label" for="epName">Name</label><input id="epName" class="input" value="${esc(p.name)}"></div>
            <div class="grid-12" style="gap:12px">
              <div class="field col-span-6"><label class="field-label" for="epStream">Stream</label><select id="epStream" class="select">${["PCM", "PCB", "PCMB"].map((s) => `<option ${p.stream === s ? "selected" : ""}>${s}</option>`).join("")}</select></div>
              <div class="field col-span-6"><label class="field-label" for="epClass">Class / Qualification</label><input id="epClass" class="input" value="${esc(p.classLevel)}"></div>
            </div>
            <div class="grid-12" style="gap:12px">
              <div class="field col-span-6"><label class="field-label" for="epLoc">Preferred location</label><input id="epLoc" class="input" value="${esc(p.location)}" placeholder="e.g. Pune, Karnataka, Any"></div>
              <div class="field col-span-6"><label class="field-label" for="epPerf">Academic performance <span class="opt">(optional)</span></label><input id="epPerf" class="input" value="${esc(p.performance)}" placeholder="e.g. 88% in Class 11"></div>
            </div>
          </div>
          <div class="modal-foot"><button type="button" class="btn btn-secondary sm" data-close-modal>Cancel</button><button type="button" class="btn btn-primary sm" id="saveEditProfile">Save changes</button></div>
        `);
        return;
      }
      if (e.target.closest("#saveEditProfile")) {
        state.profile.name = document.getElementById("epName").value.trim();
        state.profile.stream = document.getElementById("epStream").value;
        state.profile.classLevel = document.getElementById("epClass").value.trim();
        state.profile.location = document.getElementById("epLoc").value.trim();
        state.profile.performance = document.getElementById("epPerf").value.trim();
        saveState();
        closeModal();
        showToast("Profile updated.", "success");
        renderApp();
        return;
      }

      // Roadmap filters & actions
      const rmF = e.target.closest("[data-rm-filter]");
      if (rmF) { ui.roadmapFilter = rmF.dataset.rmFilter; renderApp(); return; }
      if (e.target.closest("#addCustomRmBtn")) {
        openModal(`
          <div class="modal-head"><div><span class="t-meta">My Roadmap</span><h2 class="t-h3" style="margin-top:4px">Add planning step</h2></div><button type="button" class="btn btn-icon sm" data-close-modal>${icon("x", 16)}</button></div>
          <div style="display:flex;flex-direction:column;gap:14px">
            <div class="field"><label class="field-label" for="rmNewTitle">Step title</label><input id="rmNewTitle" class="input" placeholder="e.g. Read the official UCEED 2027 brochure"></div>
            <div class="field"><label class="field-label" for="rmNewStatus">Status</label><select id="rmNewStatus" class="select"><option value="upcoming">Upcoming</option><option value="current">Current</option><option value="optional">Optional</option><option value="completed">Completed</option></select></div>
            <div class="field"><label class="field-label" for="rmNewNote">Note <span class="opt">(optional)</span></label><textarea id="rmNewNote" class="textarea" style="min-height:74px" placeholder="Any reminder or question to check…"></textarea></div>
          </div>
          <div class="modal-foot"><button type="button" class="btn btn-secondary sm" data-close-modal>Cancel</button><button type="button" class="btn btn-primary sm" id="saveCustomRm">Add step</button></div>
        `, "sm");
        return;
      }
      if (e.target.closest("#saveCustomRm")) {
        const title = document.getElementById("rmNewTitle").value.trim();
        if (!title) { document.getElementById("rmNewTitle").classList.add("is-error"); return; }
        addToRoadmap({
          type: "step",
          refId: "custom-" + Date.now(),
          title,
          subtitle: "Personal step",
          status: document.getElementById("rmNewStatus").value,
          note: document.getElementById("rmNewNote").value.trim(),
        });
        closeModal();
        renderApp();
        return;
      }
      const rmNote = e.target.closest("[data-rm-note]");
      if (rmNote) {
        const item = state.roadmap.find((x) => x.id === rmNote.dataset.rmNote);
        if (!item) return;
        openModal(`
          <div class="modal-head"><div><span class="t-meta">Roadmap Note</span><h2 class="t-h3" style="margin-top:4px">${esc(item.title)}</h2></div><button type="button" class="btn btn-icon sm" data-close-modal>${icon("x", 16)}</button></div>
          <div class="field"><label class="field-label" for="rmNoteVal">Your note</label><textarea id="rmNoteVal" class="textarea">${esc(item.note || "")}</textarea></div>
          <div class="modal-foot"><button type="button" class="btn btn-secondary sm" data-close-modal>Cancel</button><button type="button" class="btn btn-primary sm" data-save-rm-note="${esc(item.id)}">Save note</button></div>
        `, "sm");
        return;
      }
      const saveNote = e.target.closest("[data-save-rm-note]");
      if (saveNote) {
        const item = state.roadmap.find((x) => x.id === saveNote.dataset.saveRmNote);
        if (item) { item.note = document.getElementById("rmNoteVal").value.trim(); saveState(); showToast("Note saved.", "success"); }
        closeModal();
        renderApp();
        return;
      }
      const rmDel = e.target.closest("[data-rm-del]");
      if (rmDel) {
        const item = state.roadmap.find((x) => x.id === rmDel.dataset.rmDel);
        if (!item) return;
        openModal(`
          <div class="modal-head"><div><span class="t-meta">Remove item</span><h2 class="t-h3" style="margin-top:4px">Remove from My Roadmap?</h2></div><button type="button" class="btn btn-icon sm" data-close-modal>${icon("x", 16)}</button></div>
          <p class="t-body" style="margin:0;color:var(--ink-2)">Remove <strong>${esc(item.title)}</strong> from your roadmap? You can always add it back later from Explore.</p>
          <div class="modal-foot"><button type="button" class="btn btn-secondary sm" data-close-modal>Keep it</button><button type="button" class="btn btn-danger sm" data-confirm-rm-del="${esc(item.id)}">Remove</button></div>
        `, "sm");
        return;
      }
      const confDel = e.target.closest("[data-confirm-rm-del]");
      if (confDel) {
        state.roadmap = state.roadmap.filter((x) => x.id !== confDel.dataset.confirmRmDel);
        saveState();
        closeModal();
        showToast("Removed from My Roadmap.");
        renderApp();
        return;
      }

      // Public mobile menu modal
      if (e.target.closest("#pubMenuBtn")) {
        openModal(`
          <div class="modal-head"><div><span class="brand">${logoMark(22)}<span class="brand-name">KITE<span class="dot">.</span></span></span></div><button type="button" class="btn btn-icon sm" data-close-modal>${icon("x", 16)}</button></div>
          <nav style="display:flex;flex-direction:column;gap:8px">
            <a class="btn btn-secondary" href="/phase1/explore" data-link data-close-modal>Explore Careers</a>
            <a class="btn btn-secondary" href="/phase1/courses" data-link data-close-modal>Course Discovery</a>
            <a class="btn btn-secondary" href="/phase1/exams" data-link data-close-modal>Entrance Exams</a>
            <a class="btn btn-secondary" href="/phase1/colleges" data-link data-close-modal>Colleges</a>
            <a class="btn btn-secondary" href="/phase1/roadmap" data-link data-close-modal>My Roadmap</a>
            <a class="btn btn-primary" href="/phase1/quiz" data-link data-close-modal>Take the Quiz</a>
          </nav>
        `, "sm");
        return;
      }
    });

    // Live inputs with gentle debounce where appropriate
    let colTimer = null;
    document.addEventListener("input", (e) => {
      if (e.target.id === "exploreSearchInput") {
        ui.exploreSearch = e.target.value;
        ui.careerFilters.q = e.target.value;
        renderApp();
        const el = document.getElementById("exploreSearchInput");
        if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
      }
      if (e.target.id === "courseQ") {
        ui.courseFilters.q = e.target.value;
        renderApp();
        const el = document.getElementById("courseQ");
        if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
      }
      if (e.target.id === "examQ") {
        ui.examFilters.q = e.target.value;
        renderApp();
        const el = document.getElementById("examQ");
        if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
      }
      if (e.target.id === "colQ") {
        ui.collegeFilters.q = e.target.value;
        ui.collegeFilters.page = 1;
        clearTimeout(colTimer);
        colTimer = setTimeout(async () => {
          await fetchColleges();
          renderApp();
          const el = document.getElementById("colQ");
          if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
        }, 280);
      }
      if (e.target.id === "obName") {
        state.profile.name = e.target.value;
        saveState();
        e.target.classList.remove("is-error");
        document.getElementById("obNameErr")?.setAttribute("hidden", "");
      }
      if (e.target.id === "obCity") { state.profile.location = e.target.value; saveState(); }
      if (e.target.id === "obCareersNote") { state.profile.careerNote = e.target.value; saveState(); }
    });

    document.addEventListener("change", async (e) => {
      if (e.target.id === "obClass") { state.profile.classLevel = e.target.value; saveState(); }
      if (e.target.id === "cfStream") { ui.careerFilters.stream = e.target.value; renderApp(); }
      if (e.target.id === "cfCategory") { ui.careerFilters.category = e.target.value; renderApp(); }
      if (e.target.id === "cfDuration") { ui.careerFilters.duration = e.target.value; renderApp(); }
      if (e.target.id === "cfExamMode") { ui.careerFilters.examMode = e.target.value; renderApp(); }
      if (e.target.id === "cfWorkStyle") { ui.careerFilters.workStyle = e.target.value; renderApp(); }
      if (e.target.id === "courseGoal") { ui.courseFilters.goal = e.target.value; renderApp(); }
      if (e.target.id === "courseFee") { ui.courseFilters.maxFee = e.target.value; renderApp(); }
      if (e.target.id === "examCat") { ui.examFilters.category = e.target.value; renderApp(); }
      if (e.target.id === "examConfirmed") { ui.examFilters.confirmedOnly = e.target.checked; renderApp(); }
      if (e.target.id === "colState") { ui.collegeFilters.state = e.target.value; ui.collegeFilters.page = 1; await fetchColleges(); renderApp(); }
      if (e.target.id === "colType") { ui.collegeFilters.type = e.target.value; ui.collegeFilters.page = 1; await fetchColleges(); renderApp(); }
      if (e.target.id === "colGoal") { ui.collegeFilters.goal = e.target.value; ui.collegeFilters.page = 1; await fetchColleges(); renderApp(); }
      if (e.target.id === "colSort") { ui.collegeFilters.sort = e.target.value; ui.collegeFilters.page = 1; await fetchColleges(); renderApp(); }
      if (e.target.dataset.cmpCourse) {
        const sl = e.target.dataset.cmpCourse;
        if (e.target.checked) {
          if (ui.courseCompare.length >= 3) { e.target.checked = false; showToast("You can compare up to 3 courses at a time."); return; }
          ui.courseCompare.push(sl);
        } else {
          ui.courseCompare = ui.courseCompare.filter((x) => x !== sl);
        }
        renderApp();
      }
      if (e.target.dataset.cmpCollege) {
        const id = e.target.dataset.cmpCollege;
        if (e.target.checked) {
          if (ui.collegeCompare.length >= 3) { e.target.checked = false; showToast("You can compare up to 3 colleges at a time."); return; }
          ui.collegeCompare.push(id);
        } else {
          ui.collegeCompare = ui.collegeCompare.filter((x) => x !== id);
        }
        renderApp();
      }
      if (e.target.dataset.rmStatus) {
        const item = state.roadmap.find((x) => x.id === e.target.dataset.rmStatus);
        if (item) { item.status = e.target.value; saveState(); showToast(`Marked as ${e.target.value}.`, "success"); renderApp(); }
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeModal();
      if ((e.key === "Enter" || e.key === " ") && e.target.matches("[data-stream-pick].pw-node-stream")) {
        e.preventDefault();
        ui.homeStream = e.target.dataset.streamPick;
        renderApp();
      }
    });

    window.addEventListener("popstate", () => renderApp());

    // Scroll progress bar + back-to-top button (landing)
    const updateScrollUi = () => {
      const doc = document.documentElement;
      const max = doc.scrollHeight - window.innerHeight;
      const ratio = max > 8 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
      const bar = document.getElementById("kiteScrollProgress");
      if (bar) bar.style.setProperty("--sp", ratio.toFixed(4));
      const top = document.getElementById("kiteToTop");
      if (top) top.hidden = window.scrollY < 520;
    };
    window.addEventListener("scroll", updateScrollUi, { passive: true });
    window.addEventListener("resize", updateScrollUi);
    updateScrollUi();

    // Hover/focus preview for Interest chips (fixed height area — zero layout shift)
    const setIntPreview = (id) => {
      const el = document.getElementById("vdIntPreview");
      if (!el || !window.KiteEditorial) return;
      const found = (window.KiteEditorial.INTERESTS || []).find((x) => x.id === id);
      el.textContent = found && found.hint ? found.hint : "Hover over any spark to see what it covers.";
    };
    document.addEventListener("mouseover", (e) => {
      const chip = e.target.closest("[data-home-interest]");
      if (chip) setIntPreview(chip.dataset.homeInterest);
    });
    document.addEventListener("mouseout", (e) => {
      const chip = e.target.closest("[data-home-interest]");
      if (chip && !chip.contains(e.relatedTarget)) setIntPreview("");
    });
    document.addEventListener("focusin", (e) => {
      const chip = e.target.closest("[data-home-interest]");
      if (chip) setIntPreview(chip.dataset.homeInterest);
    });
    document.addEventListener("focusout", (e) => {
      const chip = e.target.closest("[data-home-interest]");
      if (chip) setIntPreview("");
    });

    // Hover/focus note for Route Map stops (fixed line — zero layout shift)
    const setStopNote = (txt) => {
      const el = document.getElementById("rmStopNote");
      if (el) el.textContent = txt || "Hover or focus any stop on the route.";
    };
    document.addEventListener("mouseover", (e) => {
      const st = e.target.closest("[data-stop-note]");
      if (st) setStopNote(st.dataset.stopNote);
    });
    document.addEventListener("focusin", (e) => {
      const st = e.target.closest("[data-stop-note]");
      if (st) setStopNote(st.dataset.stopNote);
    });

    // Cursor parallax on Hero circular orbit (pauses on hover, respects reduced motion)
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      document.addEventListener("mousemove", (e) => {
        const stage = document.getElementById("heroOrbit");
        if (!stage) return;
        const r = stage.getBoundingClientRect();
        if (r.bottom < 0 || r.top > window.innerHeight) return;
        const nx = (e.clientX - (r.left + r.width / 2)) / (window.innerWidth / 2);
        const ny = (e.clientY - (r.top + r.height / 2)) / (window.innerHeight / 2);
        stage.querySelectorAll("[data-ho-depth]").forEach((el) => {
          const d = Number(el.dataset.hoDepth || 12);
          el.style.transform = `translate3d(${(nx * d).toFixed(1)}px, ${(ny * d).toFixed(1)}px, 0)`;
        });
      }, { passive: true });
    }

    // Arrow key navigation for Real Journeys tabs (no auto-rotation)
    document.addEventListener("keydown", (e) => {
      if (parseRoute(location.pathname).view !== "landing") return;
      const tab = e.target.closest("[data-journey-tab]");
      if (!tab) return;
      const total = ((window.KiteEditorial && window.KiteEditorial.ROUTE_STORIES) || []).length;
      if (!total) return;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") {
        e.preventDefault();
        ui.activeJourneyIdx = (Number(tab.dataset.journeyTab) + 1) % total;
        renderApp();
        document.querySelector(`[data-journey-tab="${ui.activeJourneyIdx}"]`)?.focus();
      } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
        e.preventDefault();
        ui.activeJourneyIdx = (Number(tab.dataset.journeyTab) - 1 + total) % total;
        renderApp();
        document.querySelector(`[data-journey-tab="${ui.activeJourneyIdx}"]`)?.focus();
      }
    });
  }

  // Hero Career Card Carousel (slow auto-advance, pause on hover/focus, arrows + swipe)
  let orbitTimer = null;
  function shiftHeroCarousel(delta) {
    const items = (window.KitePublic && window.KitePublic.HERO_CAROUSEL) || [];
    if (!items.length) return;
    ui.heroCenterIdx = ((ui.heroCenterIdx || 0) + delta + items.length) % items.length;
    const wrap = document.getElementById("heroCarousel");
    if (!wrap) return;
    const byId = new Map(data.careers.map((c) => [c.id, c]));
    const len = items.length;
    const cur = ui.heroCenterIdx;
    const prevIdx = (cur - 1 + len) % len;
    const nextIdx = (cur + 1) % len;
    const cardHTML = (idx, role) => {
      const it = items[idx];
      const full = byId.get(it.id) || {};
      const streams = (full.streams || []).join(" · ") || "Science streams";
      return `<a class="hc-card is-${role}" href="/phase1/careers/${esc(it.id)}" data-link aria-label="${esc(it.name)} — eligible: ${esc(streams)}" ${role !== "center" ? 'tabindex="-1"' : ""}>
        <div class="hc-img"><img src="${esc(it.img)}" alt="${esc(it.name)}"></div>
        <div class="hc-body"><b>${esc(it.name)}</b><span>${esc(streams)}</span></div>
      </a>`;
    };
    const track = wrap.querySelector(".hc-track");
    if (track) track.innerHTML = cardHTML(prevIdx, "prev") + cardHTML(cur, "center") + cardHTML(nextIdx, "next");
    wrap.querySelectorAll(".hc-dots i").forEach((dot, i) => dot.classList.toggle("is-on", i === cur));
  }

  function startHeroCarousel() {
    if (orbitTimer) { clearInterval(orbitTimer); orbitTimer = null; }
    const wrap = document.getElementById("heroCarousel");
    if (wrap && !wrap.dataset.swipeBound) {
      wrap.dataset.swipeBound = "1";
      let sx = 0;
      wrap.addEventListener("pointerdown", (e) => { sx = e.clientX; });
      wrap.addEventListener("pointerup", (e) => {
        const dx = e.clientX - sx;
        if (Math.abs(dx) > 48) shiftHeroCarousel(dx < 0 ? 1 : -1);
      });
    }
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    orbitTimer = setInterval(() => {
      const el = document.getElementById("heroCarousel");
      if (!el) { clearInterval(orbitTimer); orbitTimer = null; return; }
      if (el.matches(":hover") || el.contains(document.activeElement)) return;
      shiftHeroCarousel(1);
    }, 4500);
  }

  // HTML5 Drag & Drop for "Your interest kite" (drag bubble in, drag ribbon out)
  function attachKiteDragAndDrop() {
    const dropzone = document.getElementById("ikDropzone");
    const bubblesWrap = document.getElementById("ikBubbles");
    if (!dropzone || !bubblesWrap) return;

    bubblesWrap.querySelectorAll("[data-drag-interest]").forEach((btn) => {
      btn.addEventListener("dragstart", (e) => {
        ui.kiteGhostDone = true;
        document.getElementById("ikGhostHand")?.remove();
        btn.classList.add("is-dragging");
        e.dataTransfer?.setData("text/plain", `add:${btn.dataset.dragInterest}`);
        if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
      });
      btn.addEventListener("dragend", () => {
        btn.classList.remove("is-dragging");
        dropzone.classList.remove("is-over");
      });
    });

    dropzone.querySelectorAll("[data-ribbon-id]").forEach((rib) => {
      rib.addEventListener("dragstart", (e) => {
        e.dataTransfer?.setData("text/plain", `remove:${rib.dataset.ribbonId}`);
        if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
      });
    });

    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("is-over");
    });
    dropzone.addEventListener("dragleave", (e) => {
      if (!dropzone.contains(e.relatedTarget)) dropzone.classList.remove("is-over");
    });
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("is-over");
      const raw = e.dataTransfer?.getData("text/plain") || "";
      if (raw.startsWith("add:")) {
        const id = raw.slice(4);
        ui.kiteGhostDone = true;
        if (!ui.homeInterests.includes(id)) {
          ui.homeInterests = [...ui.homeInterests, id];
          renderApp();
        }
      }
    });

    bubblesWrap.addEventListener("dragover", (e) => e.preventDefault());
    bubblesWrap.addEventListener("drop", (e) => {
      const raw = e.dataTransfer?.getData("text/plain") || "";
      if (raw.startsWith("remove:")) {
        const id = raw.slice(7);
        ui.homeInterests = ui.homeInterests.filter((x) => x !== id);
        renderApp();
      }
    });
  }

  // Trigger route draw animation once scrolled into view (supports reduced motion)
  let routeObs = null;
  function attachRouteScrollReveal() {
    if (routeObs) { routeObs.disconnect(); routeObs = null; }
    const map = document.getElementById("rmRouteMap");
    if (!map || !("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (ui.routeSeen) return;
    // Keep the route drawn by default so stops never stay hidden if the observer does not fire.
    map.classList.add("is-drawn");
    routeObs = new IntersectionObserver((entries) => {
      if (entries.some((en) => en.isIntersecting)) {
        map.classList.add("is-drawn");
        ui.routeSeen = true;
        routeObs.disconnect();
      }
    }, { threshold: 0.25 });
    routeObs.observe(map);
  }

  // Highlight sticky nav link for the section currently in view
  let sectionSpy = null;
  function attachSectionSpy() {
    if (sectionSpy) { sectionSpy.disconnect(); sectionSpy = null; }
    if (!("IntersectionObserver" in window)) return;
    const navLinks = [...document.querySelectorAll("#vdNav [data-nav-sec]")];
    if (!navLinks.length) return;
    const sections = navLinks.map((a) => document.getElementById(a.dataset.navSec)).filter(Boolean);
    if (!sections.length) return;
    sectionSpy = new IntersectionObserver((entries) => {
      const visible = entries
        .filter((en) => en.isIntersecting)
        .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
      if (!visible) return;
      const activeId = visible.target.id;
      navLinks.forEach((a) => a.classList.toggle("is-inview", a.dataset.navSec === activeId));
    }, { rootMargin: "-25% 0px -55% 0px", threshold: [0.1, 0.35, 0.6] });
    sections.forEach((s) => sectionSpy.observe(s));
  }

  // ---------- Optional Supabase cloud sync (localStorage stays the fallback) ----------
  function hasLocalData(s) {
    const p = s.profile || {};
    const savedTotal = Object.values(s.saved || {}).reduce((n, list) => n + (Array.isArray(list) ? list.length : 0), 0);
    const quizTouched = Object.entries(s.quiz || {}).some(([k, v]) => {
      if (Array.isArray(v)) return v.length > 0;
      if (k === "workStyle") return v && v !== "Any";
      if (k === "examComfort") return v && v !== "aptitude";
      if (k === "durationPref") return v && v !== "any";
      return false;
    });
    return Boolean(p.name || (p.interests || []).length || (p.preferences || []).length ||
      (s.roadmap || []).length || savedTotal || quizTouched || Number(s.onboardStep || 0) > 0);
  }

  async function initCloud() {
    if (!window.KiteCloud) return;
    let ok = false;
    try { ok = await window.KiteCloud.init(); } catch (_) { ok = false; }
    if (!ok) return;
    try {
      const remote = await window.KiteCloud.pull();
      if (remote && !remote.isEmpty) {
        state.profile = { ...state.profile, ...remote.profile };
        state.quiz = { ...(state.quiz || {}), ...(remote.quiz || {}) };
        state.saved = remote.saved || state.saved;
        state.roadmap = remote.roadmap || state.roadmap;
        state.onboardStep = remote.onboardStep;
        state.sidebarCollapsed = remote.sidebarCollapsed;
        state.recent = remote.recent || [];
        try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch (_) {}
        renderApp();
      } else if (hasLocalData(state)) {
        await window.KiteCloud.push(state);
      }
    } catch (_) { /* keep working from localStorage */ }
  }

  bindEvents();
  renderApp();
  initCloud();
})();
