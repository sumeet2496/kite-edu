/* Kite deterministic quiz scoring engine. No framework, no build step.
   Usage: KiteScoring.scoreCareers(answers, careers) -> { topMatches, strongAlternatives, otherEligible }.
   Each returned item is a copy of the career with `score`, `matchPercent` and `tier` added. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.KiteScoring = factory();
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const MAX_SCORE = 12;
  const TOP_COUNT = 3;
  const STRONG_COUNT = 3;

  const STREAMS = ["PCM", "PCB", "PCMB"];
  const VIBES = ["business", "law", "design", "healthcare", "data", "science", "people"];
  const WORK_STYLES = ["Desk", "Creative", "Hands-on", "Lab"];
  const PRIORITIES = ["High pay", "Early work", "Stability", "Creative"];
  const STATUSES = ["jee", "neet", "dropper", "undecided"];
  const PAIN_POINTS = ["facts", "abstract", "competition", "no-doc-eng"];

  /* Q3 boosts. The original IDs map to Kite's 28-path catalog:
     law-llb -> law-integrated, bdes-product/bdes-motion -> bdes + nift,
     bca-data -> bca, ipm-bba -> ipm + bba-bms, actuarial -> statistics,
     product-tech -> data-science, forensics-psych -> forensic + psychology,
     ot -> occupational-therapy, microbio -> microbiology,
     zoology-wildlife -> zoology, radiology-mlt -> radiology + bmlt,
     ca-bcom -> chartered-accountancy. */
  const PAIN_BOOST = {
    facts: ["law-integrated", "bdes", "nift", "bca", "ipm", "bba-bms", "statistics", "economics", "data-science"],
    abstract: ["forensic", "psychology", "bdes", "nift", "law-integrated", "bpt", "nutrition", "nursing",
      "occupational-therapy", "microbiology", "zoology"],
    competition: ["bca", "nutrition", "nursing", "bpt", "bdes", "nift", "occupational-therapy", "radiology", "bmlt", "bpharm"],
    "no-doc-eng": ["ipm", "bba-bms", "law-integrated", "bdes", "nift", "zoology", "forensic", "psychology",
      "chartered-accountancy"],
  };

  /* Q2: dropper boost goes to 3-year and 3-4 year, lower-barrier degrees. */
  const DROPPER_BOOST = ["bba-bms", "bca", "data-science", "economics", "biotech", "microbiology", "genetics",
    "forensic", "psychology", "environmental", "zoology", "statistics", "bmlt", "radiology", "nutrition",
    "chartered-accountancy"];

  const VIBE_ALIASES = {
    business: "business", "business & money": "business", "business & money (ipm, ca, actuarial science, economics)": "business",
    law: "law", "law & policy": "law", "law & policy (5-yr ll.b., corporate/ip law)": "law",
    design: "design", "design & creative": "design", "design & creative (b.des, b.arch, product/motion design)": "design",
    healthcare: "healthcare", "healthcare (non-mbbs)": "healthcare",
    data: "data", "data & tech (non-jee)": "data", "data & tech": "data",
    science: "science", "science & research": "science", "science & research (biotech, microbiology, zoology, forensics)": "science",
    people: "people", "people & psychology": "people", "people & psychology (psychology, ux research)": "people",
  };

  const WORK_ALIASES = {
    desk: "Desk", "desk / laptop + strategy, numbers, or code": "Desk",
    creative: "Creative", "creative / building visuals, products, or spaces": "Creative",
    "hands-on": "Hands-on", "hands_on": "Hands-on", hands: "Hands-on",
    "hands-on with real patients, clients, or fieldwork": "Hands-on",
    lab: "Lab", "investigating, testing, or lab research": "Lab",
  };

  const PRIORITY_ALIASES = {
    "high pay": "High pay", high_pay: "High pay", "high-pay": "High pay",
    "high earning potential": "High pay", earning: "High pay",
    "early work": "Early work", early_work: "Early work", "early-work": "Early work",
    "start working earlier": "Early work", "starting work earlier (3–4 yr degree)": "Early work",
    "starting work earlier (3-4 yr degree)": "Early work", early: "Early work",
    stability: "Stability", "stability & respect": "Stability", "stability & parent-friendly respect": "Stability",
    creative: "Creative", "creative freedom & enjoying what i do": "Creative", "creative / hands-on work": "Creative",
  };

  const PAIN_ALIASES = {
    facts: "facts", memory: "facts", "memorizing endless facts / syllabus volume": "facts",
    abstract: "abstract", "purely abstract maths & physics problems": "abstract",
    competition: "competition", "competition ratio & fear of dropping another year": "competition",
    "no-doc-eng": "no-doc-eng", "no_doc_eng": "no-doc-eng", "not-doc-eng": "no-doc-eng",
    "i don't actually want to be a doctor or engineer": "no-doc-eng",
    "i don’t actually want to be a doctor or engineer": "no-doc-eng",
  };

  const STATUS_ALIASES = {
    jee: "jee", "preparing for jee": "jee",
    neet: "neet", "preparing for neet": "neet",
    dropper: "dropper", "dropper (1+ year)": "dropper", "dropper (1+ yr)": "dropper",
    undecided: "undecided", "just exploring options early": "undecided", exploring: "undecided",
  };

  function tidy(value) {
    return String(value == null ? "" : value).trim().toLowerCase().replace(/\s+/g, " ");
  }

  function normStream(value) {
    const s = String(value || "").trim().toUpperCase();
    return STREAMS.includes(s) ? s : "";
  }

  function normStatus(value) {
    const s = tidy(value);
    return STATUS_ALIASES[s] || (STATUSES.includes(s) ? s : "");
  }

  function normPain(value) {
    const s = tidy(value).replace(/[–—]/g, "-");
    return PAIN_ALIASES[s] || (PAIN_POINTS.includes(s) ? s : "");
  }

  function normVibe(value) {
    const s = tidy(value).replace(/[–—]/g, "-");
    return VIBE_ALIASES[s] || (VIBES.includes(s) ? s : "");
  }

  function normWork(value) {
    const s = tidy(value).replace(/[–—]/g, "-");
    return WORK_ALIASES[s] || "";
  }

  function normPriority(value) {
    const s = tidy(value).replace(/[–—]/g, "-");
    return PRIORITY_ALIASES[s] || (PRIORITIES.includes(String(value || "")) ? String(value) : "");
  }

  function listOf(value) {
    if (Array.isArray(value)) return value;
    if (typeof value === "string" && value.trim()) return value.split(",");
    return [];
  }

  function normalizeAnswers(answers) {
    const a = answers && typeof answers === "object" ? answers : {};
    const rawInterests = listOf(a.interests != null ? a.interests : (a.vibes != null ? a.vibes : a.vibe));
    const interests = [];
    for (const item of rawInterests) {
      const vibe = normVibe(item);
      if (vibe && !interests.includes(vibe)) interests.push(vibe);
      if (interests.length === 2) break;
    }
    return {
      stream: normStream(a.stream),
      status: normStatus(a.status),
      painPoint: normPain(a.painPoint != null ? a.painPoint : (a.pain_point != null ? a.pain_point : a.pain)),
      interests,
      workStyle: normWork(a.workStyle != null ? a.workStyle : (a.work_style != null ? a.work_style : a.work)),
      priority: normPriority(a.priority != null ? a.priority : a.goal),
    };
  }

  function allowedStreams(career) {
    const raw = career.stream_allowed || career.streams || [];
    return Array.isArray(raw) ? raw.map((s) => String(s).toUpperCase()) : [];
  }

  function careerVibes(career) {
    const out = [];
    if (career.vibe) out.push(career.vibe);
    if (Array.isArray(career.vibes)) out.push(...career.vibes);
    return out.map((v) => normVibe(v)).filter(Boolean);
  }

  function priorityTags(career) {
    const raw = Array.isArray(career.priority_tags) ? career.priority_tags : (Array.isArray(career.goals) ? career.goals : []);
    return raw.map((t) => normPriority(t)).filter(Boolean);
  }

  function matchPercent(score) {
    const pct = Math.round(60 + (score / MAX_SCORE) * 38);
    return Math.min(98, Math.max(62, pct));
  }

  function scoreCareer(career, answers) {
    let score = 0;
    const vibes = careerVibes(career);
    if (answers.interests.length && answers.interests.some((v) => vibes.includes(v))) score += 4;
    if (answers.workStyle && normWork(career.work_style) === answers.workStyle) score += 3;
    if (answers.painPoint && (PAIN_BOOST[answers.painPoint] || []).includes(career.id)) score += 2;
    if (answers.priority && priorityTags(career).includes(answers.priority)) score += 2;
    if (answers.status === "dropper" && DROPPER_BOOST.includes(career.id)) score += 1;
    return Math.min(MAX_SCORE, score);
  }

  function scoreCareers(answers, careers) {
    const a = normalizeAnswers(answers);
    const items = Array.isArray(careers) ? careers : [];
    const grouped = { topMatches: [], strongAlternatives: [], otherEligible: [] };
    if (!a.stream) return grouped;

    const scored = [];
    items.forEach((career, index) => {
      if (!career || typeof career !== "object") return;
      if (!allowedStreams(career).includes(a.stream)) return;
      const score = scoreCareer(career, a);
      scored.push({ career, index, score, matchPercent: matchPercent(score) });
    });
    scored.sort((x, y) => (y.score - x.score) || (x.index - y.index));

    scored.forEach((row, rank) => {
      const tier = rank < TOP_COUNT ? "top" : (rank < TOP_COUNT + STRONG_COUNT ? "strong" : "other");
      const item = Object.assign({}, row.career, {
        score: row.score,
        matchPercent: row.matchPercent,
        tier,
      });
      if (tier === "top") grouped.topMatches.push(item);
      else if (tier === "strong") grouped.strongAlternatives.push(item);
      else grouped.otherEligible.push(item);
    });
    return grouped;
  }

  return {
    scoreCareers,
    scoreCareer,
    normalizeAnswers,
    matchPercent,
    MAX_SCORE,
    PAIN_BOOST,
    DROPPER_BOOST,
    VIBES,
    WORK_STYLES,
    PRIORITIES,
    STREAMS,
    STATUSES,
    PAIN_POINTS,
  };
});
