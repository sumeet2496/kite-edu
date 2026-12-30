/* KITE Phase 1 — 5-Step Career Discovery Quiz Engine
   Scenario analysis & exploration sections removed per product spec.
   Scoring never requires or penalises missing legacy fields; old saved state works safely. */
window.KiteQuiz = (() => {
  const { icon, logoMark } = window.KiteIcons;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const STEPS = [
    { id: "basics", title: "About you", desc: "Name, class & stage" },
    { id: "stream", title: "Subjects", desc: "Stream, strengths & avoids" },
    { id: "curiosity", title: "Curiosity", desc: "Themes that pull you in" },
    { id: "workstyle", title: "Work style", desc: "How you like to spend a day" },
    { id: "priorities", title: "Priorities", desc: "Exams, duration & goals" },
  ];
  const TOTAL_STEPS = STEPS.length; // 5

  const SUBJECT_OPTS = [
    "Physics", "Chemistry", "Mathematics", "Biology", "Computer Science",
    "Economics", "Psychology", "English", "Design / Art", "Biotechnology",
  ];

  const CURIOSITY_OPTS = [
    { id: "design", label: "Visual design, craft & making things", vibes: ["design"], kw: ["design", "architecture", "fashion"] },
    { id: "law", label: "Arguments, ethics, law & public policy", vibes: ["law"], kw: ["law", "policy"] },
    { id: "people", label: "Human behaviour, minds & communication", vibes: ["people"], kw: ["psychology", "therapy"] },
    { id: "healthcare", label: "Helping patients recover & wellbeing", vibes: ["healthcare"], kw: ["nutrition", "nursing", "physio", "optometry", "therapy", "radiology"] },
    { id: "science", label: "Labs, experiments & natural discovery", vibes: ["science"], kw: ["biotech", "microbiology", "genetics", "zoology", "forensic"] },
    { id: "data", label: "Patterns, numbers, code & forecasting", vibes: ["data"], kw: ["data", "statistics", "economics", "bca"] },
    { id: "business", label: "Strategy, finance & building ventures", vibes: ["business"], kw: ["management", "business", "accountancy", "economics"] },
    { id: "spaces", label: "Buildings, cities & spatial systems", vibes: ["design"], kw: ["architecture", "environmental"] },
    { id: "environment", label: "Climate, wildlife, food & sustainability", vibes: ["science"], kw: ["environmental", "agriculture", "food", "zoology"] },
    { id: "investigation", label: "Evidence, mysteries & forensic analysis", vibes: ["science", "law"], kw: ["forensic", "microbiology", "law"] },
  ];

  const WORK_STYLES = [
    { id: "Creative", title: "Creative & Studio", desc: "Sketching, visual systems, prototyping, portfolios and open briefs." },
    { id: "Desk", title: "Analytical & Strategic", desc: "Reading deeply, drafting arguments, spreadsheets, models and research." },
    { id: "Lab", title: "Lab & Research", desc: "Running experiments, testing samples, microscopy, biology and chemistry." },
    { id: "Hands-on", title: "Hands-on & Field", desc: "Working directly with people, patients, sites, farms or real environments." },
    { id: "Any", title: "A mix of these", desc: "Keep options open across studio, desk, lab and field roles." },
  ];

  const PRIORITY_OPTS = [
    { id: "creative", label: "Creative freedom", desc: "Portfolio, ideas & originality" },
    { id: "stability", label: "Structured stability", desc: "Predictable progression & regulated fields" },
    { id: "early", label: "Starting work earlier (3–4 yrs)", desc: "Prefer shorter undergrad routes" },
    { id: "earning", label: "Strong long-term scope", desc: "Broad industry roles & growth" },
  ];

  const EXAM_COMFORT = [
    { id: "avoid_big", title: "Prefer routes without JEE / NEET", desc: "Prioritise CUET, NATA, CLAT, UCEED, NID, IPMAT or merit-based entry." },
    { id: "aptitude", title: "Open to aptitude & portfolio tests", desc: "Focused field exams like CLAT, UCEED, NATA or IPMAT." },
    { id: "any", title: "Fine with any entrance route", desc: "Show all eligible paths including national competitive exams." },
  ];

  const DURATION_OPTS = [
    { id: "any", label: "No preference" },
    { id: "3", label: "3 years" },
    { id: "4", label: "4 years" },
    { id: "5", label: "5 years (integrated)" },
  ];

  const SUBJECT_AFFINITY = {
    Biology: ["Healthcare", "Pharmacy & Life Sciences", "Pure Science & Research", "Agriculture & Environment", "Forensic Science"],
    Mathematics: ["Data & Computing", "Management & Finance", "Design & Creative"],
    "Computer Science": ["Data & Computing"],
    Economics: ["Management & Finance", "Data & Computing", "Law & Policy"],
    Psychology: ["People & Psychology", "Design & Creative", "Healthcare"],
    English: ["Law & Policy", "People & Psychology", "Management & Finance"],
    "Design / Art": ["Design & Creative"],
    Biotechnology: ["Pharmacy & Life Sciences", "Pure Science & Research", "Agriculture & Environment"],
    Chemistry: ["Pharmacy & Life Sciences", "Forensic Science", "Pure Science & Research", "Agriculture & Environment"],
    Physics: ["Design & Creative", "Data & Computing", "Pure Science & Research"],
  };

  function defaultQuizData() {
    return {
      enjoyedSubjects: [],
      avoidSubjects: [],
      curiosities: [],
      workStyle: "Any",
      priorities: [],
      examComfort: "aptitude",
      durationPref: "any",
    };
  }

  function durationMatches(durStr, pref) {
    if (!pref || pref === "any") return true;
    const s = String(durStr || "");
    if (pref === "3") return s.includes("3");
    if (pref === "4") return s.includes("4");
    if (pref === "5") return s.includes("5");
    return true;
  }

  // Deterministic scoring strictly on the 5 active steps (old scenario/appetite keys safely ignored)
  function scoreCareers(careers, profile, qz) {
    const safeQz = { ...defaultQuizData(), ...(qz || {}) };
    const stream = (profile && profile.stream) || "";
    const enjoyed = Array.isArray(safeQz.enjoyedSubjects) ? safeQz.enjoyedSubjects : [];
    const avoided = Array.isArray(safeQz.avoidSubjects) ? safeQz.avoidSubjects : [];
    const curiosities = Array.isArray(safeQz.curiosities) ? safeQz.curiosities : [];
    const priorities = Array.isArray(safeQz.priorities) ? safeQz.priorities : [];

    const UNEXPECTED_IDS = new Set(["bdes", "nift", "architecture", "law-integrated", "psychology", "forensic", "environmental", "economics", "statistics", "food-tech", "occupational-therapy", "zoology", "genetics"]);

    const scored = careers.map((c) => {
      let score = 20;
      const reasons = [];
      const cautions = [];
      const cVibes = c.vibes || [];
      const cGoals = c.goals || [];
      const hay = `${c.id} ${c.title} ${c.category} ${c.degree} ${c.reality || ""} ${(c.roles || []).join(" ")}`.toLowerCase();

      // 1. Stream compatibility
      const streamOk = !stream || stream === "Open" || (c.streams || []).includes(stream);
      if (stream && stream !== "Open") {
        if (streamOk) { score += 18; reasons.push(`Open to ${stream}`); }
        else { score -= 42; cautions.push(`Typically asks for ${(c.streams || []).join(" / ")} instead of ${stream}`); }
      } else {
        score += 10;
      }

      // 2. Enjoyed & avoided subjects
      let subjHit = 0;
      enjoyed.forEach((s) => {
        if ((SUBJECT_AFFINITY[s] || []).includes(c.category)) subjHit++;
        if (s === "Mathematics" && ["statistics", "data-science", "architecture", "economics"].includes(c.id)) subjHit++;
        if (s === "Biology" && ["biotech", "microbiology", "genetics", "nutrition", "zoology"].includes(c.id)) subjHit++;
        if (s === "Design / Art" && ["bdes", "nift", "architecture"].includes(c.id)) subjHit += 1.5;
      });
      if (subjHit > 0) { score += Math.min(20, subjHit * 6); reasons.push("Builds on subjects you enjoy"); }

      let avoidHit = 0;
      avoided.forEach((s) => {
        if (s === "Mathematics" && ["statistics", "data-science", "chartered-accountancy"].includes(c.id)) avoidHit++;
        if (s === "Biology" && ["Healthcare", "Pharmacy & Life Sciences"].includes(c.category)) avoidHit++;
      });
      if (avoidHit > 0) { score -= 14 * avoidHit; cautions.push("Involves subjects you marked to avoid"); }

      // 3. Curiosity themes
      let curMatches = 0;
      const matchedLabels = [];
      curiosities.forEach((cid) => {
        const def = CURIOSITY_OPTS.find((x) => x.id === cid);
        if (!def) return;
        if (def.vibes.some((v) => cVibes.includes(v)) || def.kw.some((kw) => hay.includes(kw))) {
          curMatches++;
          if (matchedLabels.length < 2) matchedLabels.push(def.label.split(",")[0].toLowerCase());
        }
      });
      if (curMatches > 0) {
        score += Math.min(28, curMatches * 11);
        reasons.push(`Matches curiosity in ${matchedLabels.join(" & ")}`);
      }

      // 4. Work style
      if (safeQz.workStyle && safeQz.workStyle !== "Any") {
        if (c.work_style === safeQz.workStyle) { score += 14; reasons.push(`Suits your ${safeQz.workStyle.toLowerCase()} work style`); }
        else score -= 3;
      }

      // 5. Priorities / exam comfort / duration
      const prioHits = priorities.filter((pr) => cGoals.includes(pr)).length;
      if (prioHits > 0) { score += prioHits * 6; reasons.push("Fits your career priorities"); }

      if (safeQz.examComfort === "avoid_big") {
        if (c.no_jee_neet) { score += 10; reasons.push("No JEE or NEET required"); }
        else { score -= 12; cautions.push("May involve JEE / NEET route"); }
      } else if (safeQz.examComfort === "aptitude" && c.no_jee_neet) {
        score += 4;
      }

      if (safeQz.durationPref && safeQz.durationPref !== "any") {
        score += durationMatches(c.duration, safeQz.durationPref) ? 6 : -4;
      }

      // Normalise against active 5-step maximum (96 pts max)
      const pct = Math.max(15, Math.min(98, Math.round((score / 96) * 100)));
      return {
        career: c, raw: score, pct, streamOk,
        isUnexpected: UNEXPECTED_IDS.has(c.id),
        reasons: reasons.slice(0, 3),
        cautions,
      };
    });

    scored.sort((a, b) => b.raw - a.raw);
    const eligible = scored.filter((x) => x.streamOk);
    const pool = eligible.length >= 6 ? eligible : scored;
    const primary = pool.slice(0, 4);
    const usedIds = new Set(primary.map((x) => x.career.id));
    const unexpected = pool.filter((x) => !usedIds.has(x.career.id) && x.isUnexpected).slice(0, 3);
    unexpected.forEach((x) => usedIds.add(x.career.id));
    const openRoutes = pool.filter((x) => !usedIds.has(x.career.id) && x.career.no_jee_neet).slice(0, 3);
    return { primary, unexpected, openRoutes, all: scored };
  }

  function renderQuizHeader(stepIdx, pct) {
    const isResults = stepIdx >= TOTAL_STEPS;
    return `
      <header class="vd-nav qz-vd-header">
        <div class="vd-container vd-nav-in">
          <a class="vd-brand" href="/phase1" data-link>${logoMark(22)}<span>KITE<b class="vd-dot">.</b></span></a>
          <span class="qz-step-indicator">${isResults ? "Your Pathway Blueprint" : `Step ${stepIdx + 1} of ${TOTAL_STEPS} · ${STEPS[stepIdx].title}`}</span>
          <a class="vd-nav-profile" href="/phase1" data-link>Exit quiz</a>
        </div>
        <div class="qz-top-progress" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100">
          <i style="width:${pct}%"></i>
        </div>
      </header>
    `;
  }

  function renderQuiz(profile, qz, rawStepIdx, careers, ctx = {}) {
    // Gracefully map old saved step indices (>=6) into the new 5-step results page
    const stepIdx = rawStepIdx >= TOTAL_STEPS ? TOTAL_STEPS : Math.max(0, rawStepIdx);
    const pct = stepIdx >= TOTAL_STEPS ? 100 : Math.round(((stepIdx + 1) / TOTAL_STEPS) * 100);
    const safeQz = { ...defaultQuizData(), ...(qz || {}) };
    const { isSavedFn = () => false, inRoadmapFn = () => false } = ctx;

    // Results page
    if (stepIdx >= TOTAL_STEPS) {
      const { primary, unexpected, openRoutes } = scoreCareers(careers, profile, safeQz);
      const topIds = primary.slice(0, 3).map((x) => x.career.id);
      const curLabels = (safeQz.curiosities || []).map((id) => CURIOSITY_OPTS.find((x) => x.id === id)?.label.split(",")[0]).filter(Boolean);

      return `
        <div class="vd-page qz-shell">
          ${renderQuizHeader(stepIdx, 100)}
          <main id="main-content" class="vd-container qz-results-wrap qz-step-anim">
            <section class="qz-bp-head">
              <div>
                <p class="vd-kicker" style="margin-bottom:8px">Matched from ${careers.length} real KITE pathways</p>
                <h1 class="vd-h2" style="margin:0 0 10px">${profile.name ? `${esc(profile.name)}, here are the paths that fit you.` : "Here are the paths that fit you."}</h1>
                <p class="vd-sub" style="margin:0">Ranked using your stream, subjects, curiosity themes, work style and practical priorities.</p>
                <div class="quiz-summary-strip" style="margin-top:16px;padding-top:14px">
                  <span><b>Stream:</b> ${esc(profile.stream || "Open")}</span>
                  <span><b>Style:</b> ${esc(safeQz.workStyle || "Any")}</span>
                  <span><b>Exams:</b> ${esc(safeQz.examComfort === "avoid_big" ? "Prefer no JEE/NEET" : safeQz.examComfort === "aptitude" ? "Open to aptitude tests" : "Any route")}</span>
                  ${curLabels.length ? `<span><b>Focus:</b> ${esc(curLabels.slice(0, 3).join(", "))}</span>` : ""}
                </div>
              </div>
              <div class="qz-bp-actions">
                <button type="button" class="vd-btn-orange sm" id="qzAddTop3">${icon("plus", 15)} Add top 3 to Roadmap</button>
                <button type="button" class="btn btn-secondary sm" id="qzRetake">Edit answers</button>
                <a class="vd-link-blue" href="/phase1/roadmap" data-link style="justify-content:center">Open My Roadmap →</a>
              </div>
            </section>

            <section style="margin-top:40px">
              <div class="quiz-track-head">
                <h2 class="t-h2" style="margin:0">Closest matches</h2>
                <a class="vd-link-blue" href="/phase1/explore" data-link>Browse all ${careers.length} →</a>
              </div>
              <div class="qz-results-grid">
                ${primary.map((item) => quizCareerRow(item, isSavedFn, inRoadmapFn)).join("")}
              </div>
            </section>

            <section style="margin-top:48px">
              <div class="quiz-track-head"><h2 class="t-h2" style="margin:0">Compare your top 4 routes</h2></div>
              <div class="table-wrap" style="margin-top:16px">
                <table class="k-table">
                  <thead><tr><th>Career pathway</th><th>Fit</th><th>Typical degree</th><th>Duration</th><th>Entrance route</th><th>Streams</th></tr></thead>
                  <tbody>
                    ${primary.map(({ career: c, pct: mp }) => `
                      <tr>
                        <td><a href="/phase1/careers/${esc(c.id)}" data-link style="font-weight:700;color:var(--ink)">${esc(c.title)}</a><br><span class="t-sec" style="font-size:14px">${esc(c.category)}</span></td>
                        <td><span class="badge ${mp >= 72 ? "badge-live no-dot" : "badge-beta no-dot"}">${mp}%</span></td>
                        <td>${esc(c.degree)}</td>
                        <td>${esc(c.duration)}</td>
                        <td>${esc(c.exams || "Merit / University test")}${c.no_jee_neet ? `<br><span class="t-meta" style="color:#0F766E">No JEE/NEET</span>` : ""}</td>
                        <td>${esc((c.streams || []).join(" · "))}</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            </section>

            ${unexpected.length ? `
              <section style="margin-top:48px">
                <div class="quiz-track-head"><h2 class="t-h2" style="margin:0">Less obvious options</h2></div>
                <div class="qz-results-grid cols-3">${unexpected.map((item) => quizCareerRow(item, isSavedFn, inRoadmapFn)).join("")}</div>
              </section>
            ` : ""}

            ${openRoutes.length ? `
              <section style="margin-top:48px">
                <div class="quiz-track-head"><h2 class="t-h2" style="margin:0">Routes without JEE or NEET</h2></div>
                <div class="qz-results-grid cols-3">${openRoutes.map((item) => quizCareerRow(item, isSavedFn, inRoadmapFn)).join("")}</div>
              </section>
            ` : ""}

            <input type="hidden" id="qzTop3Ids" value="${esc(topIds.join(","))}">
          </main>
        </div>
      `;
    }

    // 5 clean, one-per-screen steps
    let bodyHTML = "";
    if (stepIdx === 0) {
      bodyHTML = `
        <h1 class="qz-q">Let’s start with a few basics.</h1>
        <p class="qz-hint">Takes under two minutes. No category, PwD, passwords or OTPs asked here.</p>
        <div class="qz-grid-2" style="margin-bottom:20px">
          <div class="field">
            <label class="field-label" for="obName">First name <span class="opt">(optional)</span></label>
            <input id="obName" class="input" placeholder="e.g. Rohan" value="${esc(profile.name)}" maxlength="60">
          </div>
          <div class="field">
            <label class="field-label" for="obClass">Class / stage</label>
            <select id="obClass" class="select">
              ${["Class 10 (planning ahead)", "Class 11", "Class 12", "Completed Class 12 / Drop year"].map((v) => `<option value="${v}" ${profile.classLevel === v ? "selected" : ""}>${v}</option>`).join("")}
            </select>
          </div>
        </div>
        <span class="field-label" style="display:block;margin-bottom:10px">Where are you right now?</span>
        <div class="qz-opt-grid cols-2">
          ${[
            ["exploring", "Exploring options", "Curious beyond Medicine & Engineering"],
            ["planning", "Shortlisting courses", "Comparing eligibility & colleges"],
            ["preparing", "Prepping for exams", "Want parallel Plan B routes"],
            ["rethinking", "Gap / rethinking", "Fresh, realistic direction"],
          ].map(([id, title, desc]) => `
            <button type="button" class="qz-opt ${profile.stage === id ? "selected" : ""}" data-ob-radio="stage" data-val="${id}">
              <span class="qz-dot" aria-hidden="true"></span>
              <span><b>${title}</b><small>${desc}</small></span>
            </button>
          `).join("")}
        </div>
      `;
    } else if (stepIdx === 1) {
      bodyHTML = `
        <h1 class="qz-q">Your stream &amp; subject comfort.</h1>
        <p class="qz-hint">Stream decides eligibility; what you enjoy helps filter better fits.</p>
        <div class="qz-opt-grid cols-4" style="margin-bottom:22px">
          ${[
            ["PCB", "PCB", "Bio · Chem · Phy"],
            ["PCM", "PCM", "Maths · Chem · Phy"],
            ["PCMB", "PCMB", "Maths + Bio"],
            ["Open", "Deciding", "All streams"],
          ].map(([id, title, desc]) => `
            <button type="button" class="qz-opt compact ${profile.stream === id ? "selected" : ""}" data-ob-radio="stream" data-val="${id}">
              <span class="qz-dot" aria-hidden="true"></span>
              <span><b>${title}</b><small>${desc}</small></span>
            </button>
          `).join("")}
        </div>
        <span class="field-label" style="display:block;margin-bottom:10px">Subjects you enjoy <span class="opt">(pick any)</span></span>
        <div class="chip-group" style="margin-bottom:20px">
          ${SUBJECT_OPTS.map((s) => {
            const on = (safeQz.enjoyedSubjects || []).includes(s);
            return `<button type="button" class="select-chip qz-chip" data-qz-multi="enjoyedSubjects" data-val="${esc(s)}" aria-pressed="${on}">${on ? icon("check", 14) : ""}${esc(s)}</button>`;
          }).join("")}
        </div>
        <span class="field-label" style="display:block;margin-bottom:10px">Prefer to keep minimal <span class="opt">(optional)</span></span>
        <div class="chip-group">
          ${["Mathematics", "Biology", "Physics", "Chemistry"].map((s) => {
            const on = (safeQz.avoidSubjects || []).includes(s);
            return `<button type="button" class="select-chip qz-chip" data-qz-multi="avoidSubjects" data-val="${esc(s)}" aria-pressed="${on}">${on ? icon("x", 14) : ""}${esc(s)}</button>`;
          }).join("")}
        </div>
      `;
    } else if (stepIdx === 2) {
      bodyHTML = `
        <div class="qz-q-row">
          <div>
            <h1 class="qz-q">What pulls your curiosity?</h1>
            <p class="qz-hint" style="margin-bottom:0">Pick up to 4 themes that sound interesting.</p>
          </div>
          <span class="qz-counter">${(safeQz.curiosities || []).length}/4</span>
        </div>
        <div class="qz-opt-grid cols-2" style="margin-top:20px">
          ${CURIOSITY_OPTS.map((it) => {
            const on = (safeQz.curiosities || []).includes(it.id);
            return `
              <button type="button" class="qz-opt compact ${on ? "selected" : ""}" data-qz-multi-max="curiosities" data-max="4" data-val="${esc(it.id)}">
                <span class="qz-dot" aria-hidden="true"></span>
                <span><b>${esc(it.label)}</b></span>
              </button>
            `;
          }).join("")}
        </div>
      `;
    } else if (stepIdx === 3) {
      bodyHTML = `
        <h1 class="qz-q">How do you like to spend your day?</h1>
        <p class="qz-hint">Same subject can lead to very different day-to-day work.</p>
        <div class="qz-opt-grid cols-2">
          ${WORK_STYLES.map((w) => `
            <button type="button" class="qz-opt ${safeQz.workStyle === w.id ? "selected" : ""}" data-qz-single="workStyle" data-val="${esc(w.id)}">
              <span class="qz-dot" aria-hidden="true"></span>
              <span><b>${esc(w.title)}</b><small>${esc(w.desc)}</small></span>
            </button>
          `).join("")}
        </div>
      `;
    } else {
      bodyHTML = `
        <h1 class="qz-q">Practical priorities &amp; exams.</h1>
        <p class="qz-hint">Final step — helps match admission routes and study duration.</p>
        <span class="field-label" style="display:block;margin-bottom:10px">Top priorities <span class="opt">(up to 2)</span></span>
        <div class="qz-opt-grid cols-2" style="margin-bottom:20px">
          ${PRIORITY_OPTS.map((p) => {
            const on = (safeQz.priorities || []).includes(p.id);
            return `
              <button type="button" class="qz-opt compact ${on ? "selected" : ""}" data-qz-multi-max="priorities" data-max="2" data-val="${esc(p.id)}">
                <span class="qz-dot" aria-hidden="true"></span>
                <span><b>${esc(p.label)}</b><small>${esc(p.desc)}</small></span>
              </button>
            `;
          }).join("")}
        </div>
        <span class="field-label" style="display:block;margin-bottom:10px">Comfort with entrance exams</span>
        <div class="qz-opt-grid cols-3" style="margin-bottom:20px">
          ${EXAM_COMFORT.map((ex) => `
            <button type="button" class="qz-opt compact ${safeQz.examComfort === ex.id ? "selected" : ""}" data-qz-single="examComfort" data-val="${esc(ex.id)}">
              <span class="qz-dot" aria-hidden="true"></span>
              <span><b>${esc(ex.title)}</b></span>
            </button>
          `).join("")}
        </div>
        <span class="field-label" style="display:block;margin-bottom:10px">Preferred degree length</span>
        <div class="chip-group">
          ${DURATION_OPTS.map((d) => `
            <button type="button" class="select-chip qz-chip ${safeQz.durationPref === d.id ? "selected" : ""}" data-qz-single="durationPref" data-val="${esc(d.id)}" aria-pressed="${safeQz.durationPref === d.id}">${esc(d.label)}</button>
          `).join("")}
        </div>
      `;
    }

    return `
      <div class="vd-page qz-shell">
        ${renderQuizHeader(stepIdx, pct)}
        <main id="main-content" class="qz-main">
          <nav class="qz-step-dots" aria-label="Jump to quiz step">
            ${STEPS.map((s, i) => `
              <button type="button" class="qz-dot-btn ${i === stepIdx ? "active" : i < stepIdx ? "done" : ""}" data-qz-jump="${i}" aria-current="${i === stepIdx ? "step" : "false"}">
                <i>${i < stepIdx ? icon("check", 12) : i + 1}</i>
                <span>${s.title}</span>
              </button>
            `).join("")}
          </nav>

          <section class="qz-stage qz-step-anim" data-step-idx="${stepIdx}">
            ${bodyHTML}
          </section>
        </main>

        <footer class="qz-dock">
          <div class="qz-dock-in">
            <button type="button" class="vd-link-muted" id="obBack" ${stepIdx === 0 ? "disabled" : ""}>← Back</button>
            <div style="display:flex;align-items:center;gap:12px">
              ${stepIdx >= 2 && stepIdx < TOTAL_STEPS - 1 ? `<button type="button" class="vd-link-muted" id="obSkip">Skip</button>` : ""}
              <button type="button" class="vd-btn-orange sm" id="obNext">
                ${stepIdx === TOTAL_STEPS - 1 ? "See my pathways →" : "Continue →"}
              </button>
            </div>
          </div>
        </footer>
      </div>
    `;
  }

  function quizCareerRow(item, isSavedFn, inRoadmapFn) {
    const { career: c, pct, reasons, cautions } = item;
    const saved = isSavedFn(c.id);
    const inRm = inRoadmapFn(c.id);
    return `
      <article class="qz-result-row">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <div class="card-meta">
            <span class="badge ${pct >= 72 ? "badge-live no-dot" : "badge-beta no-dot"}">${pct}% fit</span>
            <span class="t-meta">${esc(c.category)}</span>
            ${c.no_jee_neet ? `<span class="t-meta" style="color:#0F766E;font-weight:700">· No JEE/NEET</span>` : ""}
          </div>
          <button type="button" class="btn btn-icon sm ${saved ? "active" : ""}" data-save-career="${esc(c.id)}" aria-label="${saved ? "Unsave" : "Save"} ${esc(c.title)}">
            ${icon(saved ? "bookmarkFilled" : "bookmark", 14)}
          </button>
        </div>
        <div>
          <h3 style="font-size:20px;font-weight:800;line-height:1.25;margin:0 0 4px;color:var(--ink)">${esc(c.title)}</h3>
          <p class="t-meta" style="margin:0;color:var(--ink-2)">${esc(c.degree)} · ${esc(c.duration)} · ${esc(c.exams || "Merit / University test")}</p>
        </div>
        ${reasons.length ? `<ul class="qz-why-list">${reasons.slice(0, 2).map((r) => `<li>${icon("check", 14)} <span>${esc(r)}</span></li>`).join("")}</ul>` : ""}
        ${cautions.length ? `<p class="quiz-caution">${icon("alert", 14)} ${esc(cautions[0])}</p>` : ""}
        <div class="qz-result-foot">
          <button type="button" class="btn ${inRm ? "btn-ghost" : "btn-secondary"} sm" data-add-rm-career="${esc(c.id)}">
            ${icon(inRm ? "check" : "plus", 14)} ${inRm ? "In Roadmap" : "Add to Roadmap"}
          </button>
          <a class="vd-link-blue" href="/phase1/careers/${esc(c.id)}" data-link>Pathway →</a>
        </div>
      </article>
    `;
  }

  return { STEPS, TOTAL_STEPS, CURIOSITY_OPTS, WORK_STYLES, defaultQuizData, scoreCareers, renderQuiz };
})();
