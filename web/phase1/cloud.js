/* KITE Phase 1 — Optional Supabase persistence layer.
   Reads the public Supabase URL + anon/publishable key from /api/client-config.
   Signs in anonymously and stores the student's workspace (profile, quiz answers,
   saved items, roadmap items) in Supabase with Row Level Security.
   If the env vars are missing, offline, or anonymous sign-in is disabled, every
   call silently no-ops so the app keeps working from localStorage. */
window.KiteCloud = (() => {
  const SESSION_KEY = "kite.cloud.session.v1";
  let cfg = null;
  let session = null;
  let initPromise = null;
  let available = false;
  let status = "off";
  let pushTimer = null;
  let lastPushed = "";

  function readSession() {
    try { return JSON.parse(localStorage.getItem(SESSION_KEY) || "null"); } catch (_) { return null; }
  }
  function writeSession(value) {
    try {
      if (value) localStorage.setItem(SESSION_KEY, JSON.stringify(value));
      else localStorage.removeItem(SESSION_KEY);
    } catch (_) {}
  }

  async function api(path, opts = {}) {
    const headers = { apikey: cfg.key, Accept: "application/json" };
    if (opts.token) headers.Authorization = "Bearer " + opts.token;
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";
    if (opts.prefer) headers.Prefer = opts.prefer;
    const res = await fetch(cfg.url + path, {
      method: opts.method || "GET",
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
    if (!res.ok) {
      const text = await res.text().catch(() => "");
      const err = new Error("Supabase " + res.status + ": " + text.slice(0, 180));
      err.status = res.status;
      throw err;
    }
    const text = await res.text();
    return text ? JSON.parse(text) : null;
  }

  function sessionFrom(data, previous) {
    if (!data || !data.access_token) throw new Error("No session returned");
    return {
      access_token: data.access_token,
      refresh_token: data.refresh_token || (previous && previous.refresh_token) || "",
      expires_at: data.expires_at || (Math.floor(Date.now() / 1000) + (Number(data.expires_in) || 3600)),
      user_id: (data.user && data.user.id) || (previous && previous.user_id) || "",
    };
  }

  async function signInAnonymously() {
    const data = await api("/auth/v1/signup", {
      method: "POST",
      body: { data: {}, gotrue_meta_security: {} },
    });
    session = sessionFrom(data, null);
    writeSession(session);
    return session;
  }

  async function refreshSession() {
    if (!session || !session.refresh_token) return signInAnonymously();
    try {
      const data = await api("/auth/v1/token?grant_type=refresh_token", {
        method: "POST",
        body: { refresh_token: session.refresh_token },
      });
      session = sessionFrom(data, session);
      writeSession(session);
      return session;
    } catch (_) {
      session = null;
      writeSession(null);
      return signInAnonymously();
    }
  }

  async function ensureSession(force = false) {
    if (!session) session = readSession();
    const now = Math.floor(Date.now() / 1000);
    if (!session || !session.access_token) return signInAnonymously();
    if (force || !session.expires_at || session.expires_at - 60 <= now) return refreshSession();
    return session;
  }

  async function authed(path, opts = {}) {
    let s = await ensureSession();
    try {
      return await api(path, { ...opts, token: s.access_token });
    } catch (err) {
      if (err && err.status === 401) {
        s = await ensureSession(true);
        return api(path, { ...opts, token: s.access_token });
      }
      throw err;
    }
  }

  async function init() {
    if (initPromise) return initPromise;
    initPromise = (async () => {
      try {
        const res = await fetch("/api/client-config", { headers: { Accept: "application/json" } });
        if (!res.ok) return false;
        const json = await res.json();
        if (!json || !json.supabaseUrl || !json.supabaseAnonKey) return false;
        if (!/^https?:\/\//i.test(String(json.supabaseUrl))) return false;
        cfg = { url: String(json.supabaseUrl).replace(/\/+$/, ""), key: String(json.supabaseAnonKey) };
        await ensureSession();
        available = true;
        status = "on";
        return true;
      } catch (_) {
        cfg = null;
        available = false;
        status = "off";
        return false;
      }
    })();
    return initPromise;
  }

  function isRemoteEmpty(remote) {
    if (!remote) return true;
    const p = remote.profile || {};
    const q = remote.quiz || {};
    const savedTotal = Object.values(remote.saved || {}).reduce((n, list) => n + (Array.isArray(list) ? list.length : 0), 0);
    const quizTouched = Object.entries(q).some(([k, v]) => {
      if (Array.isArray(v)) return v.length > 0;
      if (k === "workStyle") return v && v !== "Any";
      if (k === "examComfort") return v && v !== "aptitude";
      if (k === "durationPref") return v && v !== "any";
      return false;
    });
    return !(p.name || (p.interests || []).length || (p.preferences || []).length ||
      (remote.roadmap || []).length || savedTotal || quizTouched ||
      Number(remote.onboardStep || 0) > 0);
  }

  async function pull() {
    if (!available) return null;
    const uid = session.user_id;
    const q = "?user_id=eq." + encodeURIComponent(uid);
    const [profiles, quiz, saved, roadmap] = await Promise.all([
      authed("/rest/v1/kite_profiles" + q + "&select=*&limit=1"),
      authed("/rest/v1/kite_quiz_results" + q + "&select=*&limit=1"),
      authed("/rest/v1/kite_saved_items" + q + "&select=*&order=created_at.desc"),
      authed("/rest/v1/kite_roadmap_items" + q + "&select=*&order=position.asc,created_at.asc"),
    ]);
    const p = Array.isArray(profiles) ? profiles[0] : null;
    if (!p) return null;
    const qz = Array.isArray(quiz) && quiz[0] ? quiz[0] : {};
    const savedOut = { careers: [], courses: [], exams: [], colleges: [] };
    (Array.isArray(saved) ? saved : []).forEach((row) => {
      const bucket = savedOut[row.item_type];
      if (!bucket) return;
      bucket.push({ id: row.ref_id, title: row.title || "", subtitle: row.subtitle || "", href: row.href || "" });
    });
    const roadmapOut = (Array.isArray(roadmap) ? roadmap : []).map((row) => ({
      id: row.local_id || ("rm_" + row.id),
      type: row.item_type,
      refId: row.ref_id || "",
      title: row.title || "",
      subtitle: row.subtitle || "",
      status: row.status || "upcoming",
      href: row.href || "",
      note: row.note || "",
    }));
    const remote = {
      profile: {
        name: p.name || "",
        stage: p.stage || "exploring",
        classLevel: p.class_level || "Class 12",
        stream: p.stream || "PCM",
        location: p.location || "",
        subjects: Array.isArray(p.subjects) ? p.subjects : [],
        performance: p.performance || "",
        interests: Array.isArray(p.interests) ? p.interests : [],
        careerNote: p.career_note || "",
        preferences: Array.isArray(p.preferences) ? p.preferences : [],
      },
      quiz: (qz.answers && typeof qz.answers === "object") ? qz.answers : {},
      saved: savedOut,
      roadmap: roadmapOut,
      onboardStep: Number.isInteger(p.onboard_step) ? p.onboard_step : 0,
      sidebarCollapsed: Boolean(p.sidebar_collapsed),
      recent: Array.isArray(p.recent) ? p.recent : [],
    };
    remote.isEmpty = isRemoteEmpty(remote);
    return remote;
  }

  function queuePush(state) {
    if (!available) return;
    clearTimeout(pushTimer);
    pushTimer = setTimeout(() => { push(state).catch(() => {}); }, 700);
  }

  async function push(state) {
    if (!available || !state) return false;
    const snapshot = JSON.stringify({
      p: state.profile, q: state.quiz, s: state.saved, r: state.roadmap,
      o: state.onboardStep, c: state.sidebarCollapsed,
    });
    if (snapshot === lastPushed) return true;
    try {
      await ensureSession();
      const uid = session.user_id;
      const p = state.profile || {};
      const totalSteps = (window.KiteQuiz && window.KiteQuiz.TOTAL_STEPS) || 5;
      const quizDone = Number(state.onboardStep || 0) >= totalSteps;

      await authed("/rest/v1/kite_profiles?on_conflict=user_id", {
        method: "POST",
        prefer: "resolution=merge-duplicates,return=minimal",
        body: [{
          user_id: uid,
          name: p.name || "",
          stage: p.stage || "exploring",
          class_level: p.classLevel || "",
          stream: p.stream || "",
          location: p.location || "",
          subjects: Array.isArray(p.subjects) ? p.subjects : [],
          performance: p.performance || "",
          interests: Array.isArray(p.interests) ? p.interests : [],
          career_note: p.careerNote || "",
          preferences: Array.isArray(p.preferences) ? p.preferences : [],
          onboard_step: Number(state.onboardStep || 0),
          sidebar_collapsed: Boolean(state.sidebarCollapsed),
          recent: Array.isArray(state.recent) ? state.recent : [],
        }],
      });

      await authed("/rest/v1/kite_quiz_results?on_conflict=user_id", {
        method: "POST",
        prefer: "resolution=merge-duplicates,return=minimal",
        body: [{ user_id: uid, answers: state.quiz || {}, completed: quizDone }],
      });

      await authed("/rest/v1/kite_saved_items?user_id=eq." + encodeURIComponent(uid), {
        method: "DELETE",
        prefer: "return=minimal",
      });
      const savedRows = [];
      Object.entries(state.saved || {}).forEach(([type, list]) => {
        if (!["careers", "courses", "exams", "colleges"].includes(type)) return;
        (Array.isArray(list) ? list : []).forEach((it) => {
          if (!it || it.id == null) return;
          savedRows.push({
            user_id: uid, item_type: type, ref_id: String(it.id),
            title: it.title || "", subtitle: it.subtitle || "", href: it.href || "",
          });
        });
      });
      if (savedRows.length) {
        await authed("/rest/v1/kite_saved_items", { method: "POST", prefer: "return=minimal", body: savedRows });
      }

      await authed("/rest/v1/kite_roadmap_items?user_id=eq." + encodeURIComponent(uid), {
        method: "DELETE",
        prefer: "return=minimal",
      });
      const rmRows = (Array.isArray(state.roadmap) ? state.roadmap : []).map((r, idx) => ({
        user_id: uid,
        local_id: String(r.id || ("rm_" + idx)),
        item_type: ["career", "course", "exam", "college", "step"].includes(r.type) ? r.type : "step",
        ref_id: String(r.refId || ""),
        title: r.title || "",
        subtitle: r.subtitle || "",
        status: ["completed", "current", "upcoming", "optional"].includes(r.status) ? r.status : "upcoming",
        href: r.href || "",
        note: r.note || "",
        position: idx,
      }));
      if (rmRows.length) {
        await authed("/rest/v1/kite_roadmap_items", { method: "POST", prefer: "return=minimal", body: rmRows });
      }

      lastPushed = snapshot;
      status = "synced";
      return true;
    } catch (_) {
      status = "error";
      return false;
    }
  }

  return {
    init,
    pull,
    push,
    queuePush,
    isAvailable: () => available,
    status: () => status,
  };
})();
