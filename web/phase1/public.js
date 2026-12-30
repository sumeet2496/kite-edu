/* KITE Phase 1 — Clear, Warm, Student-First Landing Page (Vedantu-inspired clarity)
   Canvas: #FFFFFF · Alt Band: #F2F6FF · Primary Blue: #2457D6 · Navy: #14213D
   Secondary: #4A5670 · Primary Button Orange: #FF6B2C (navy #14213D text)
   Data strictly from careers.json & verified published sources. */
window.KitePublic = (() => {
  const { icon, logoMark } = window.KiteIcons;
  const ED = window.KiteEditorial;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  /* Soft accent tint per career area (used only on its circular icon & active state) */
  const AREA_STYLES = {
    healthcare:   { label: "Healthcare",      tint: "#E6F4F1", solid: "#0F766E", icon: "heart" },
    research:     { label: "Research & Labs", tint: "#EAF2FF", solid: "#1D4ED8", icon: "flask" },
    psych:        { label: "Psychology",      tint: "#FCEEF3", solid: "#BE185D", icon: "users" },
    "design-law": { label: "Design & Law",    tint: "#FFF1E6", solid: "#C2410C", icon: "palette" },
    environment:  { label: "Environment",     tint: "#EAF7EC", solid: "#15803D", icon: "leaf" },
    business:     { label: "Business & Econ", tint: "#FEF6DF", solid: "#A16207", icon: "briefcase" },
    data:         { label: "Data & Tech",     tint: "#ECEEFE", solid: "#4338CA", icon: "barChart" },
  };

  /* Colourful icon tint per interest chip */
  const INTEREST_ICONS = {
    create:      { ic: "palette",   tint: "#FFF1E6", color: "#C2410C" },
    problems:    { ic: "sliders",   tint: "#ECEEFE", color: "#4338CA" },
    people:      { ic: "users",     tint: "#FCEEF3", color: "#BE185D" },
    science:     { ic: "flask",     tint: "#E6F4F1", color: "#0F766E" },
    business:    { ic: "briefcase", tint: "#FEF6DF", color: "#A16207" },
    writing:     { ic: "bookOpen",  tint: "#EAF2FF", color: "#1D4ED8" },
    tech:        { ic: "cpu",       tint: "#ECEEFE", color: "#3730A3" },
    spaces:      { ic: "ruler",     tint: "#FFF1E6", color: "#B45309" },
    environment: { ic: "leaf",      tint: "#EAF7EC", color: "#15803D" },
  };

  /* Less-obvious careers ranked first inside each cluster (existing IDs only) */
  const UNEXPECTED_FIRST = new Set([
    "occupational-therapy", "optometry", "nutrition", "radiology",
    "forensic", "genetics", "microbiology", "zoology",
    "law-integrated", "bdes", "nift", "architecture",
    "environmental", "food-tech", "agriculture",
    "ipm", "economics", "statistics", "data-science",
  ]);

  function publicNavbar(active = "home") {
    return `
      <header class="vd-nav" id="vdNav">
        <div class="vd-container vd-nav-in">
          <a class="vd-brand" href="/phase1" data-link aria-label="KITE home">
            ${logoMark(24)}
            <span>KITE<b class="vd-dot">.</b></span>
          </a>
          <nav class="vd-nav-links" aria-label="Primary navigation">
            <a href="/phase1/explore" data-link class="${active === "explore" ? "active" : ""}">Discover</a>
            <a href="/phase1#pathways" data-scroll="pathways" data-nav-sec="pathways">Pathways</a>
            <a href="/phase1#interests" data-scroll="interests" data-nav-sec="interests">Interests</a>
            <a href="/phase1#student-journeys" data-scroll="student-journeys" data-nav-sec="student-journeys">Stories</a>
            <a href="/phase1/exams" data-link class="${active === "exams" ? "active" : ""}">Exams</a>
            <a href="/phase1/colleges" data-link class="${active === "colleges" ? "active" : ""}">Colleges</a>
            <a href="/phase1/roadmap" data-link class="${active === "roadmap" ? "active" : ""}">Roadmap</a>
          </nav>
          <div class="vd-nav-actions">
            <a class="vd-nav-profile hide-sm" href="/phase1/dashboard" data-link>Profile</a>
            <a class="vd-btn-orange sm" href="/phase1/quiz" data-link>Take the Quiz</a>
            <button type="button" class="vd-menu-btn" id="pubMenuBtn" aria-label="Open menu">${icon("menu", 20)}</button>
          </div>
        </div>
      </header>
    `;
  }

  function publicFooter() {
    return `
      <footer class="vd-footer">
        <div class="vd-container vd-footer-in">
          <a class="vd-brand" href="/phase1" data-link>
            ${logoMark(20)}
            <span style="font-size:18px">KITE<b class="vd-dot">.</b></span>
          </a>
          <nav class="vd-footer-links" aria-label="Footer navigation">
            <a href="/phase1/explore" data-link>Discover</a>
            <a href="/phase1/courses" data-link>Courses</a>
            <a href="/phase1/exams" data-link>Exams</a>
            <a href="/phase1/colleges" data-link>Colleges</a>
            <a href="/phase1/roadmap" data-link>Roadmap</a>
          </nav>
          <span class="vd-footer-note">Official sources linked · Never submits forms or guarantees seats</span>
        </div>
      </footer>
    `;
  }

  /* Hero career card carousel — individual careers ONLY (never domains or degrees) */
  const HERO_CAROUSEL = [
    { id: "architecture",   name: "Architect",                img: "/phase1/assets/editorial-architecture.jpg" },
    { id: "biotech",        name: "Biotechnologist",          img: "/phase1/assets/editorial-science.jpg" },
    { id: "bdes",           name: "Product Designer",         img: "/phase1/assets/editorial-design.jpg" },
    { id: "law-integrated", name: "Corporate Lawyer",         img: "/phase1/assets/editorial-law.jpg" },
    { id: "nift",           name: "Fashion Designer",         img: "/phase1/assets/editorial-film.jpg" },
    { id: "environmental",  name: "Environmental Consultant", img: "/phase1/assets/editorial-urban.jpg" },
  ];

  /* 1. HERO (~75vh, #FFFFFF, next section peeking) — ONLY right carousel changed */
  function renderHero(ctx) {
    const { careers, totals = {}, categoryList = [], heroCenterIdx = 0 } = ctx;
    const byId = new Map(careers.map((c) => [c.id, c]));
    const len = HERO_CAROUSEL.length;
    const cur = ((heroCenterIdx % len) + len) % len;
    const prevIdx = (cur - 1 + len) % len;
    const nextIdx = (cur + 1) % len;

    const cardMarkup = (idx, role) => {
      const item = HERO_CAROUSEL[idx];
      const full = byId.get(item.id) || {};
      const streams = (full.streams || []).join(" · ") || "Science streams";
      return `
        <a class="hc-card is-${role}" href="/phase1/careers/${esc(item.id)}" data-link aria-label="${esc(item.name)} — eligible: ${esc(streams)}" ${role !== "center" ? 'tabindex="-1"' : ""}>
          <div class="hc-img"><img src="${esc(item.img)}" alt="${esc(item.name)}" ${role === "center" ? 'fetchpriority="high"' : 'loading="lazy"'}></div>
          <div class="hc-body">
            <b>${esc(item.name)}</b>
            <span>${esc(streams)}</span>
          </div>
        </a>
      `;
    };

    const statsParts = [
      `${careers.length} career pathways`,
      `${categoryList.length} career fields`,
    ];
    if (totals.colleges > 0) statsParts.push(`${totals.colleges.toLocaleString("en-IN")} colleges`);
    if (totals.exams > 0) statsParts.push(`${totals.exams} entrance exams tracked`);

    return `
      <section class="vd-hero" id="top">
        <div class="vd-container vd-hero-grid">
          <div class="vd-hero-copy">
            <p class="vd-kicker">For PCB, PCM, PCMB &amp; students still deciding</p>
            <h1 class="vd-h1">Your career doesn’t end at medicine or engineering.</h1>
            <p class="vd-hero-lead">Discover careers across design, law, psychology, research, economics and beyond — with real subject eligibility and official exam routes.</p>

            <div class="vd-take-block">
              <p class="vd-take-q">What did you take?</p>
              <div class="vd-take-pills" role="group" aria-label="Select your stream to jump to pathways">
                <button type="button" class="vd-stream-pill" data-hero-stream="pcb">
                  <b>PCB</b>
                  <span>Bio · Chem · Phy</span>
                </button>
                <button type="button" class="vd-stream-pill" data-hero-stream="pcm">
                  <b>PCM</b>
                  <span>Maths · Chem · Phy</span>
                </button>
                <button type="button" class="vd-stream-pill" data-hero-stream="pcmb">
                  <b>PCMB</b>
                  <span>Maths &amp; Biology</span>
                </button>
                <button type="button" class="vd-stream-pill" data-hero-stream="all">
                  <b>Still deciding</b>
                  <span>Show all paths</span>
                </button>
              </div>
            </div>

            <div class="vd-hero-links">
              <a class="vd-btn-orange" href="/phase1/quiz" data-link>Take the 5-step quiz</a>
              <a class="vd-link-blue" href="/phase1/explore" data-link>Explore all pathways →</a>
            </div>

            <p class="vd-hero-stats">${esc(statsParts.join(" · "))}</p>
          </div>

          <!-- Individual career card carousel: large centre card + peeking neighbours -->
          <div class="hc-wrap" id="heroCarousel" aria-roledescription="carousel" aria-label="Featured careers">
            <div class="hc-track">
              ${cardMarkup(prevIdx, "prev")}
              ${cardMarkup(cur, "center")}
              ${cardMarkup(nextIdx, "next")}
            </div>
            <div class="hc-controls">
              <button type="button" class="hc-arrow" id="hcPrev" aria-label="Previous career">${icon("chevronLeft", 18)}</button>
              <div class="hc-dots" aria-hidden="true">
                ${HERO_CAROUSEL.map((_, i) => `<i class="${i === cur ? "is-on" : ""}"></i>`).join("")}
              </div>
              <button type="button" class="hc-arrow" id="hcNext" aria-label="Next career">${icon("chevronRight", 18)}</button>
            </div>
          </div>
        </div>
      </section>
    `;
  }

  /* 2. SCIENCE PATHWAYS (reimagined: interactive area tiles + rich pathway cards, #F2F6FF) */
  function renderSciencePathways(ctx) {
    const { careers, activeStream = "all", activeCluster = "" } = ctx;
    const clusters = ED.PATHWAY_CLUSTERS || [];
    const byId = new Map(careers.map((c) => [c.id, c]));
    const mode = activeStream === "unsure" ? "all" : activeStream;
    const streamCode = mode === "all" ? "ALL" : mode.toUpperCase();

    const getClusterInfo = (cl) => {
      const list = cl.careerIds.map((id) => byId.get(id)).filter(Boolean);
      const eligList = streamCode === "ALL"
        ? list
        : list.filter((c) => (c.streams || []).includes(streamCode));
      // Sort less-obvious careers first
      const sorted = [...eligList].sort((a, b) => {
        const ax = UNEXPECTED_FIRST.has(a.id) ? 0 : 1;
        const bx = UNEXPECTED_FIRST.has(b.id) ? 0 : 1;
        return ax - bx;
      });
      const needed = [...new Set(list.flatMap((c) => c.streams || []))];
      return { total: list.length, elig: eligList.length, careers: sorted, allCareers: list, needed };
    };

    // Ensure one eligible cluster is always open by default
    let currentId = activeCluster;
    const currentClObj = clusters.find((c) => c.id === currentId);
    if (!currentClObj || getClusterInfo(currentClObj).elig === 0) {
      const firstValid = clusters.find((c) => getClusterInfo(c).elig > 0) || clusters[0];
      currentId = firstValid ? firstValid.id : "";
    }
    const openCl = clusters.find((c) => c.id === currentId) || null;
    const openInfo = openCl ? getClusterInfo(openCl) : null;
    const openStyle = openCl ? (AREA_STYLES[openCl.id] || AREA_STYLES.research) : AREA_STYLES.research;

    return `
      <section class="vd-band vd-band-blue pw-section" id="pathways">
        <div class="vd-container">
          <div class="vd-pw-head">
            <div class="vd-pw-title">
              <span class="vd-pw-kicker"><i aria-hidden="true"></i> Science pathways</span>
              <h2 class="vd-h2">You took Science. Where can it actually lead?</h2>
              <p class="vd-pw-lead">Pick your Class 11–12 subjects. See every route still open to you — and which ones need one more subject.</p>
            </div>
            <div class="vd-pw-controls">
              <div class="vd-seg" role="tablist" aria-label="Choose your Science stream">
                ${[
                  ["pcb", "PCB"],
                  ["pcm", "PCM"],
                  ["pcmb", "PCMB"],
                  ["all", "All paths"],
                ].map(([id, lbl]) => `
                  <button type="button" class="${mode === id ? "is-on" : ""}" data-stream-pick="${id}" role="tab" aria-selected="${mode === id}">${lbl}</button>
                `).join("")}
              </div>
              <p class="vd-pw-hint">Showing routes open with <b>${streamCode === "ALL" ? "any Science stream" : esc(streamCode)}</b></p>
            </div>
          </div>

          <!-- Area tiles: icon, open-path count and eligibility bar -->
          <div class="vd-area-row" role="tablist" aria-label="Career areas">
            ${clusters.map((cl) => {
              const info = getClusterInfo(cl);
              const st = AREA_STYLES[cl.id] || AREA_STYLES.research;
              const isSelected = cl.id === currentId;
              const isEmpty = info.elig === 0;
              const pct = info.total ? Math.round((info.elig / info.total) * 100) : 0;
              const countLabel = `${info.elig} ${info.elig === 1 ? "path" : "paths"}`;
              const subLabel = isEmpty
                ? `Needs ${info.needed.slice(0, 2).join("/")} to open`
                : streamCode === "ALL"
                  ? `${info.total} documented pathways`
                  : `${info.elig} of ${info.total} open with ${esc(streamCode)}`;
              return `
                <button type="button"
                  class="vd-area-btn ${isSelected ? "is-selected" : ""} ${isEmpty ? "is-empty" : ""}"
                  data-pw-cluster="${esc(cl.id)}"
                  role="tab"
                  aria-selected="${isSelected}"
                  style="--area-tint:${st.tint};--area-solid:${st.solid}">
                  <span class="vd-area-top">
                    <span class="vd-area-circle">${icon(st.icon, 22)}</span>
                    <span class="vd-area-count">${esc(countLabel)}</span>
                  </span>
                  <span class="vd-area-name">${esc(st.label)}</span>
                  <span class="vd-area-bar" aria-hidden="true"><i style="width:${pct}%"></i></span>
                  <span class="vd-area-sub">${esc(subLabel)}</span>
                </button>
              `;
            }).join("")}
          </div>

          <!-- Open showcase panel below -->
          ${openCl && openInfo ? `
            <div class="vd-area-detail" role="tabpanel" aria-label="${esc(openCl.title)} careers"
              style="--area-tint:${openStyle.tint};--area-solid:${openStyle.solid}">
              <div class="vd-ad-left">
                <span class="vd-ad-badge">${icon(openStyle.icon, 14)} ${esc(openStyle.label)}</span>
                <h3>${esc(openCl.title)}</h3>
                <p>${esc(openCl.short)}</p>
                <span class="vd-ad-meta">
                  ${streamCode === "ALL"
                    ? `${openInfo.total} documented pathways across Science streams`
                    : `${openInfo.elig} of ${openInfo.total} open with ${esc(streamCode)}`}
                </span>
              </div>
              <div class="vd-ad-list">
                ${(openInfo.careers.length ? openInfo.careers : openInfo.allCareers).map((car) => {
                  const ok = streamCode === "ALL" || (car.streams || []).includes(streamCode);
                  const eligTag = ok
                    ? (car.no_jee_neet ? "No JEE/NEET" : (car.exams || "Entrance route").split("·")[0].trim())
                    : `Needs ${(car.streams || []).join("/")}`;
                  return `
                    <a class="vd-car-row ${ok ? "" : "is-inelig"}" href="/phase1/careers/${esc(car.id)}" data-link>
                      <span class="vd-car-ic" aria-hidden="true">${icon(openStyle.icon, 18)}</span>
                      <span class="vd-car-main">
                        <span class="vd-car-name">${esc(car.title)}</span>
                        <span class="vd-car-sub">${esc(car.category || openCl.title)}</span>
                      </span>
                      <span class="vd-car-right">
                        <span class="vd-elig-tag ${ok && car.no_jee_neet ? "is-open" : ""}">${esc(eligTag)}</span>
                        <span class="vd-car-arrow" aria-hidden="true">→</span>
                      </span>
                    </a>
                  `;
                }).join("")}
              </div>
            </div>
          ` : ""}
        </div>
      </section>
    `;
  }

  /* 3. INTERESTS — Drag & Drop "Your interest kite" (60% floating bubbles / 40% kite drop zone) */
  function renderInterests(ctx) {
    const { selectedInterests = [], kiteGhostDone = false } = ctx;
    const all = ED.INTERESTS || [];
    const count = selectedInterests.length;
    const liftPx = Math.min(28, count * 4);
    const selectedItems = selectedInterests
      .map((id) => ({ id, it: all.find((x) => x.id === id), ic: INTEREST_ICONS[id] }))
      .filter((x) => x.it);

    return `
      <section class="vd-band vd-band-white" id="interests">
        <div class="vd-container">
          <div class="ik-head">
            <div>
              <h2 class="vd-h2">Start with what interests you.</h2>
              <p class="ik-instruction">Drag what sounds like you into your kite. Or just tap it.</p>
            </div>
            <div class="ik-head-actions">
              <span class="vd-int-count" aria-live="polite">${count ? `<b>${count}</b> of ${all.length} added` : "0 added yet"}</span>
              <button type="button" class="vd-link-muted" id="homeInterestClear" ${count ? "" : "disabled"}>Clear</button>
              <button type="button" class="vd-btn-orange sm" id="homeInterestGo" ${count ? "" : "disabled"}>Find my pathways →</button>
            </div>
          </div>

          <div class="ik-layout">
            <!-- LEFT (60%): 9 gently floating draggable bubbles -->
            <div class="ik-bubbles" id="ikBubbles" role="group" aria-label="Draggable interest bubbles">
              ${all.map((it, idx) => {
                const on = selectedInterests.includes(it.id);
                const ic = INTEREST_ICONS[it.id] || { ic: "compass", tint: "#F2F6FF", color: "#2457D6" };
                return `
                  <button type="button"
                    class="ik-bubble ${on ? "is-added" : ""}"
                    style="--bb-tint:${ic.tint};--bb-color:${ic.color};--bb-delay:${(idx * 0.45).toFixed(2)}s"
                    draggable="${!on}"
                    data-home-interest="${esc(it.id)}"
                    data-drag-interest="${esc(it.id)}"
                    aria-pressed="${on}">
                    <span class="ik-grip" aria-hidden="true">${icon("grip", 14)}</span>
                    <span class="ik-b-ico">${icon(ic.ic, 16)}</span>
                    <span class="ik-b-txt">${esc(it.label.replace(/\.$/, ""))}</span>
                    ${on ? `<span class="ik-b-tick" aria-hidden="true">${icon("check", 12)}</span>` : ""}
                  </button>
                `;
              }).join("")}

              ${!kiteGhostDone && count === 0 ? `
                <div class="ik-ghost-hand" id="ikGhostHand" aria-hidden="true">
                  ${icon("hand", 24)}
                </div>
              ` : ""}
            </div>

            <!-- RIGHT (40%): "Your interest kite" drop zone -->
            <div class="ik-dropzone" id="ikDropzone" role="region" aria-label="Your interest kite drop zone">
              <div class="ik-drop-hint">Drop here</div>
              <div class="ik-kite-wrap" style="transform:translateY(-${liftPx}px)">
                <svg class="ik-kite-svg" viewBox="0 0 110 120" aria-hidden="true">
                  <path d="M55 6 L96 46 L55 104 L14 46 Z" fill="#2457D6"/>
                  <path d="M55 6 L96 46 L55 46 Z" fill="#3B6EF0"/>
                  <path d="M55 6 L55 104 M14 46 L96 46" stroke="#FFFFFF" stroke-width="2" opacity="0.6"/>
                  <circle cx="55" cy="46" r="4.5" fill="#FF6B2C"/>
                </svg>
                <b class="ik-kite-title">Your interest kite</b>
              </div>

              ${selectedItems.length ? `
                <div class="ik-tail" aria-label="Selected interest ribbons">
                  ${selectedItems.map(({ id, it, ic }) => `
                    <span class="ik-ribbon" draggable="true" data-ribbon-id="${esc(id)}" style="--rb-bg:${ic?.tint || "#E6EEFF"};--rb-ink:${ic?.color || "#2457D6"}">
                      <span>${esc(it.label.replace(/\.$/, ""))}</span>
                      <button type="button" data-home-interest="${esc(id)}" aria-label="Remove ${esc(it.label)}">×</button>
                    </span>
                  `).join("")}
                </div>
              ` : `
                <p class="ik-empty-hint">Each spark you drop becomes a ribbon on your kite tail.</p>
              `}
            </div>
          </div>
        </div>
      </section>
    `;
  }

  /* 4. REAL JOURNEYS + MERGED "YOUR TURN" ENDING (one screen, pale blue #F2F6FF) */
  function renderJourneys(ctx) {
    const { activeJourneyIdx = 0, activeStream = "all" } = ctx;
    const list = ED.ROUTE_STORIES || [];
    const idx = Math.max(0, Math.min(list.length - 1, activeJourneyIdx));
    const st = list[idx];
    if (!st) return "";

    const streamLabel = ["pcb", "pcm", "pcmb"].includes(activeStream) ? activeStream.toUpperCase() : "Class 11–12";
    const stopHoverDefault = st.type === "branching"
      ? "Hover or focus any stop to read what happened there."
      : "Hover or focus any stop on the route.";

    return `
      <section class="vd-band vd-band-blue rm-section" id="student-journeys">
        <div class="vd-container">
          <!-- Top bar: Heading + role tabs + Replay -->
          <div class="rm-top">
            <div class="rm-heading">
              <h2 class="vd-h2">Different beginnings. Different destinations.</h2>
              <p class="rm-sub">Real stories and real pathways. Tap a tab to see the exams, degrees and turns behind each door.</p>
            </div>
            <div class="rm-controls">
              <div class="rm-tabs-wrap">
                <button type="button" class="rm-tab-scroll" data-journey-scroll="-1" aria-label="Scroll routes left">‹</button>
                <div class="rm-tabs" role="tablist" aria-label="Choose a real route">
                  ${list.map((item, i) => `
                    <button type="button"
                      class="rm-tab ${item.role ? "has-role" : ""} ${i === idx ? "is-on" : ""}"
                      data-journey-tab="${i}"
                      role="tab"
                      aria-selected="${i === idx}"
                      title="${esc(item.role ? item.tabName + " · " + item.role : item.tabName)}">
                      <span class="rm-tab-nm">${esc(item.tabName)}</span>
                      ${item.role ? `<span class="rm-tab-role">${esc(item.role)}</span>` : ""}
                    </button>
                  `).join("")}
                </div>
                <button type="button" class="rm-tab-scroll" data-journey-scroll="1" aria-label="Scroll routes right">›</button>
              </div>
              <button type="button" class="rm-replay" id="rmReplayBtn" title="Replay route animation">
                ${icon("rotateCcw", 14)} <span>Replay</span>
              </button>
            </div>
          </div>

          <!-- Story Header -->
          <div class="rm-story-head">
            <span class="rm-badge">${esc(st.badge)}</span>
            <h3>${esc(st.title)}</h3>
            ${st.personNote ? `<p class="rm-person"><b>${esc(st.tabName)}</b> · ${esc(st.personNote)}</p>` : ""}
          </div>

          <!-- ROUTE MAP (compact, fits one screen, stacks vertically on mobile) -->
          <div class="rm-map-wrap is-drawn" id="rmRouteMap">
            ${st.type === "branching" ? `
              <!-- FEATURED FIRST-PERSON BRANCHING KITE-STRING ROUTE -->
              <div class="rm-branch-grid" role="list" aria-label="Branching career route from PCB to Generalist, Eternal">
                <!-- Steps 1–3: PCB -> NEET -> Drop year (orange curved loop) -->
                <div class="rm-seg rm-start">
                  ${st.steps.map((s, si) => `
                    <button type="button" class="rm-stop ${s.detour ? "is-detour" : ""}" data-stop-note="${esc(s.note)}" style="--st-i:${si}">
                      ${s.detour ? `<span class="rm-loop-arc" aria-hidden="true"></span>` : ""}
                      <span class="rm-node">${icon(s.icon || "compass", 15)}</span>
                      <span class="rm-lbl">${esc(s.label)}</span>
                    </button>
                    ${si < st.steps.length - 1 ? `<span class="rm-track" aria-hidden="true" style="--st-i:${si}"></span>` : ""}
                  `).join("")}
                </div>

                <!-- Step 4: Fan-out kite strings into exams (no 1-to-1 lines to doors!) -->
                <div class="rm-fork-zone">
                  <span class="rm-fork-cap">${esc(st.forkCaption)}</span>
                  <div class="rm-fan-col">
                    <span class="rm-col-tag">Exams given</span>
                    <div class="rm-pill-group">
                      ${st.exams.map((ex, ei) => `
                        <button type="button" class="rm-fan-pill" data-stop-note="${esc(ex.note)}" style="--st-i:${3 + ei}">${esc(ex.label)}</button>
                      `).join("")}
                    </div>
                  </div>
                  <span class="rm-fan-bridge" aria-hidden="true">
                    <i></i><i></i><i></i>
                  </span>
                  <div class="rm-fan-col">
                    <span class="rm-col-tag">Doors opened</span>
                    <div class="rm-pill-group">
                      ${st.doors.map((dr, di) => `
                        <button type="button" class="rm-fan-pill ${dr.chosen ? "is-chosen" : "is-also"}" data-stop-note="${esc(dr.note)}" style="--st-i:${4 + di}">
                          ${esc(dr.label)}
                          ${dr.chosen ? "" : `<small>Also open</small>`}
                        </button>
                      `).join("")}
                    </div>
                  </div>
                </div>

                <!-- Steps 6–9: Chosen blue line continues -->
                <div class="rm-seg rm-end">
                  ${st.after.map((s, si) => `
                    <span class="rm-track is-blue" aria-hidden="true" style="--st-i:${5 + si}"></span>
                    <button type="button" class="rm-stop is-blue ${s.final ? "is-final" : ""}" data-stop-note="${esc(s.note)}" style="--st-i:${5 + si}">
                      <span class="rm-node">${icon(s.icon || "award", 15)}</span>
                      <span class="rm-lbl">${esc(s.label)}</span>
                    </button>
                  `).join("")}
                </div>
              </div>
            ` : `
              <!-- LINEAR VERIFIED PUBLISHED ROUTE -->
              <div class="rm-linear" role="list" aria-label="Career route for ${esc(st.tabName)}">
                ${st.stops.map((s, si) => `
                  <button type="button" class="rm-stop ${s.detour ? "is-detour" : s.final ? "is-blue is-final" : "is-blue"}" data-stop-note="${esc(s.note)}" style="--st-i:${si}">
                    ${s.detour ? `<span class="rm-loop-arc" aria-hidden="true"></span>` : ""}
                    <span class="rm-node">${icon(s.icon || "compass", 15)}</span>
                    <span class="rm-lbl">${esc(s.label)}</span>
                  </button>
                  ${si < st.stops.length - 1 ? `<span class="rm-track is-blue" aria-hidden="true" style="--st-i:${si}"></span>` : ""}
                `).join("")}
              </div>
            `}
          </div>

          <!-- Single stop tooltip + source line (hidden when there is no source) -->
          <div class="rm-meta-row">
            <p class="rm-hover-note" id="rmStopNote" aria-live="polite">${esc(stopHoverDefault)}</p>
            ${(st.sourceUrl || st.sourceNote) ? `
              <div class="rm-source">
                ${st.sourceUrl
                  ? `<a class="vd-link-blue" href="${esc(st.sourceUrl)}" target="_blank" rel="noopener noreferrer">${esc(st.sourceLabel)} ↗</a>`
                  : ""}
                ${st.sourceNote ? `<span>${esc(st.sourceNote)}</span>` : ""}
              </div>
            ` : ""}
          </div>

        </div>
      </section>
    `;
  }

  /* 5. Separate closing section — Your turn */
  function renderClosing() {
    return `
      <section class="vd-band vd-band-white ct-section" id="your-turn">
        <div class="vd-container">
          <div class="ct-card">
            <div class="ct-copy">
              <span class="ct-kicker">Your turn</span>
              <h2>Ready to map your own next step?</h2>
              <p>Take the 5-step quiz, or open My Roadmap and build your route from the paths you saved.</p>
            </div>
            <div class="ct-actions">
              <a class="vd-btn-orange lg" href="/phase1/quiz" data-link>Take the quiz</a>
              <a class="ct-link" href="/phase1/roadmap" data-link>Open My Roadmap →</a>
            </div>
          </div>
        </div>
      </section>
    `;
  }

  function renderLanding(ctx) {
    return `
      <div class="vd-page">
        <div class="kite-scroll-progress" id="kiteScrollProgress" aria-hidden="true"><i></i></div>
        ${publicNavbar("home")}
        <main id="main-content">
          ${renderHero(ctx)}
          ${renderSciencePathways(ctx)}
          ${renderInterests(ctx)}
          ${renderJourneys(ctx)}
          ${renderClosing(ctx)}
        </main>
        ${publicFooter()}
        <button type="button" class="kite-to-top" id="kiteToTop" aria-label="Back to top" hidden>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7"/></svg>
        </button>
      </div>
    `;
  }

  function renderOnboarding(profile, step) {
    if (window.KiteQuiz) {
      return window.KiteQuiz.renderQuiz(profile, window.KiteQuiz.defaultQuizData(), step, [], {});
    }
    return `<div class="container" style="padding:80px 0"><p>Loading quiz…</p></div>`;
  }

  return { publicNavbar, publicFooter, renderLanding, renderOnboarding, HERO_CAROUSEL };
})();
