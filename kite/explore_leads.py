"""Zero-login exploration leads and Gemini-powered pivot plans.

Career and story copy live in web/data so they can be swapped without a schema change.
Leads are contact details only: no category, no documents, no portal secrets.
"""
import csv
import io
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import db, llm

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web" / "data"
log = logging.getLogger("kite.explore")

STREAMS = {"PCM", "PCB", "PCMB"}
STATUSES = {"jee", "neet", "dropper", "undecided"}
VIBES = {"business", "law", "design", "healthcare", "data", "science", "people"}
GOALS = {"earning", "early", "stability", "creative"}
PAIN_POINTS = {"facts", "abstract", "competition", "no-doc-eng"}
WORK_STYLES = {"Desk", "Creative", "Hands-on", "Lab"}
FEATURES = {"deadlines", "roadmap", "autofill", "mentorship"}

STATUS_LABELS = {"jee": "Preparing for JEE", "neet": "Preparing for NEET", "dropper": "Dropper", "undecided": "Undecided / Exploring"}
PAIN_LABELS = {
    "facts": "Memorizing endless facts / syllabus volume",
    "abstract": "Purely abstract maths & physics problems",
    "competition": "Competition ratio & fear of dropping another year",
    "no-doc-eng": "I don't actually want to be a doctor or engineer",
}
GOAL_TO_PRIORITY = {"earning": "High pay", "early": "Early work", "stability": "Stability", "creative": "Creative"}

# Mirrors web/scoring.js. Catalog IDs are mapped from the quiz spec's original IDs:
# law-llb -> law-integrated, bdes-product/bdes-motion -> bdes + nift, bca-data -> bca,
# ipm-bba -> ipm + bba-bms, actuarial -> statistics, product-tech -> data-science,
# forensics-psych -> forensic + psychology, ot -> occupational-therapy, microbio -> microbiology,
# zoology-wildlife -> zoology, radiology-mlt -> radiology + bmlt, ca-bcom -> chartered-accountancy.
PAIN_BOOST = {
    "facts": ("law-integrated", "bdes", "nift", "bca", "ipm", "bba-bms", "statistics", "economics", "data-science"),
    "abstract": ("forensic", "psychology", "bdes", "nift", "law-integrated", "bpt", "nutrition", "nursing",
                 "occupational-therapy", "microbiology", "zoology"),
    "competition": ("bca", "nutrition", "nursing", "bpt", "bdes", "nift", "occupational-therapy", "radiology",
                    "bmlt", "bpharm"),
    "no-doc-eng": ("ipm", "bba-bms", "law-integrated", "bdes", "nift", "zoology", "forensic", "psychology",
                   "chartered-accountancy"),
}
DROPPER_BOOST = ("bba-bms", "bca", "data-science", "economics", "biotech", "microbiology", "genetics",
                 "forensic", "psychology", "environmental", "zoology", "statistics", "bmlt", "radiology",
                 "nutrition", "chartered-accountancy")
VIBE_LABELS = {"business": "Business & Money", "law": "Law & Policy", "design": "Design & Creative",
               "healthcare": "Healthcare (Non-MBBS)", "data": "Data & Tech (Non-JEE)",
               "science": "Science & Research", "people": "People & Psychology"}
GOAL_LABELS = {"earning": "High earning potential", "early": "Starting work earlier (3–4 year degree)",
               "stability": "Stability & respect", "creative": "Creative / hands-on work"}

_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_hits = {}
_plan_hits = {}


def load_json(name):
    return json.loads((DATA / name).read_text())


def careers():
    return load_json("careers.json")


def stories():
    return load_json("stories.json")


def _career_ids():
    return {c["id"] for c in careers()}


def normalize_contact(raw):
    text = " ".join(str(raw or "").split())
    if not text or len(text) > 120:
        raise ValueError("Add your email address.")
    if not _EMAIL.match(text):
        raise ValueError("That email doesn't look right.")
    return text.lower()


def _clean_handle(raw):
    text = " ".join(str(raw or "").split())
    if len(text) > 80:
        raise ValueError("Keep the WhatsApp or Telegram handle under 80 characters.")
    return text


def _clean_list(values, allowed, label):
    if values is None:
        return []
    if not isinstance(values, list) or len(values) > 24:
        raise ValueError(f"{label} should be a short list.")
    out = []
    for item in values:
        if not isinstance(item, str) or item not in allowed or item in out:
            raise ValueError(f"Unknown {label.lower()}: {item!s}"[:160])
        out.append(item)
    return out


def allow(ip):
    now = time.time()
    recent = [t for t in _hits.get(ip, []) if now - t < 3600]
    if len(recent) >= 8:
        return False
    recent.append(now)
    _hits[ip] = recent
    return True


def allow_plan(ip):
    now = time.time()
    recent = [t for t in _plan_hits.get(ip, []) if now - t < 3600]
    if len(recent) >= 5:
        return False
    recent.append(now)
    _plan_hits[ip] = recent
    return True


def _validate(payload):
    contact = normalize_contact(payload.get("contact") or payload.get("email"))
    handle = _clean_handle(payload.get("handle") or payload.get("whatsapp_or_telegram"))
    stream = payload.get("stream") or ""
    if stream:
        stream = str(stream).upper()
        if stream not in STREAMS:
            raise ValueError("Stream must be PCM, PCB or PCMB.")
    status = payload.get("status") or ""
    if status and status not in STATUSES:
        raise ValueError("Unknown status.")
    vibes = _clean_list(payload.get("vibes") or [], VIBES, "Vibes")
    goal = payload.get("goal") or ""
    if goal and goal not in GOALS:
        raise ValueError("Unknown goal.")
    pain_point = str(payload.get("pain_point") or "").strip().lower()
    if pain_point and pain_point not in PAIN_POINTS:
        raise ValueError("Unknown pain point.")
    work_style_raw = str(payload.get("work_style") or "").strip()
    work_style = {w.lower(): w for w in WORK_STYLES}.get(work_style_raw.lower(), "")
    if work_style_raw and not work_style:
        raise ValueError("Unknown work style.")
    chosen = _clean_list(payload.get("shortlisted_career_ids") or [], _career_ids(), "Careers")
    feature = payload.get("feature_interest") or ""
    if feature and feature not in FEATURES:
        raise ValueError("Unknown feature.")
    return {"contact": contact, "handle": handle, "stream": stream, "status": status, "vibes": vibes,
            "goal": goal, "pain_point": pain_point, "work_style": work_style,
            "chosen": chosen, "feature": feature}


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _insert(clean, plan="", plan_source="", plan_requested=0):
    created = _now()
    lead_id = db.ex(
        """INSERT INTO explore_leads
           (contact, stream, status, pain_point, work_style, vibes, shortlisted_career_ids, feature_interest,
            created_at, handle, goal, plan, plan_source, plan_requested, name)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (clean["contact"], clean["stream"], clean["status"], clean["pain_point"], clean["work_style"],
         json.dumps(clean["vibes"]), json.dumps(clean["chosen"]), clean["feature"], created,
         clean["handle"], clean["goal"], plan, plan_source, plan_requested, clean.get("name", "")),
    )
    return lead_id, created


def _summary(clean):
    by_title = {c["id"]: c["title"] for c in careers()}
    return [{"id": i, "title": by_title[i]} for i in clean["chosen"]]


# ---------------- Supabase (optional lead mirror) ----------------

def _supabase_target():
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    secret = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    return url, secret


def save_to_supabase(clean, created_at, plan_source="", plan_requested=False):
    """Mirror the lead (email + quiz profile) to Supabase when server keys are configured."""
    url, secret = _supabase_target()
    if not (url and secret):
        return False
    parsed = urllib.parse.urlparse(url)
    if not parsed.hostname or parsed.scheme != "https":
        return False
    payload = {
        "email": clean["contact"],
        "whatsapp_or_telegram": clean["handle"] or None,
        "stream": clean["stream"] or None,
        "status": clean["status"] or None,
        "pain_point": clean["pain_point"] or None,
        "work_style": clean["work_style"] or None,
        "vibes": clean["vibes"],
        "goal": clean["goal"] or None,
        "shortlisted_career_ids": clean["chosen"],
        "feature_interest": clean["feature"] or None,
        "plan_requested": bool(plan_requested),
        "plan_source": plan_source or None,
        "created_at": created_at,
    }
    req = urllib.request.Request(
        url + "/rest/v1/explore_leads?on_conflict=email",
        data=json.dumps(payload).encode(),
        method="POST",
        headers={
            "apikey": secret,
            "Authorization": "Bearer " + secret,
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            response.read()
        return True
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        log.warning("Supabase lead mirror failed: %s", exc)
        return False


def create(payload):
    clean = _validate(payload)
    lead_id, created = _insert(clean)
    supabase_saved = save_to_supabase(clean, created)
    return {
        "ok": True,
        "id": lead_id,
        "contact": clean["contact"],
        "shortlisted": _summary(clean),
        "feature_interest": clean["feature"],
        "created_at": created,
        "supabase_saved": supabase_saved,
    }


# ---------------- Recommendations ----------------

def _career_score(c, vibes=(), goal="", pain_point="", work_style="", status=""):
    """Deterministic 12-point quiz score. Mirrors scoreCareer() in web/scoring.js."""
    score = 0
    career_vibes = list(c.get("vibes") or ([c["vibe"]] if c.get("vibe") else []))
    if any(v in career_vibes for v in vibes):
        score += 4
    if work_style and c.get("work_style") == work_style:
        score += 3
    if pain_point and c["id"] in PAIN_BOOST.get(pain_point, ()):
        score += 2
    priority = GOAL_TO_PRIORITY.get(goal, goal)
    if priority and priority in (c.get("priority_tags") or []):
        score += 2
    if status == "dropper" and c["id"] in DROPPER_BOOST:
        score += 1
    return min(12, score)


def _match_percent(score):
    pct = int(60 + (score / 12) * 38 + 0.5)  # Math.round
    return min(98, max(62, pct))


def recommend(stream="", vibes=(), goal="", pain_point="", work_style="", status="", limit=None):
    """Rank pathways with the same deterministic rules as web/scoring.js."""
    items = careers()
    scored = []
    for idx, c in enumerate(items):
        if stream and stream not in c.get("streams", []):
            continue
        score = _career_score(c, vibes=vibes, goal=goal, pain_point=pain_point,
                              work_style=work_style, status=status)
        vibe_hits = [v for v in c.get("vibes", []) if v in vibes]
        scored.append((-score, idx, c, vibe_hits, score))
    scored.sort(key=lambda row: (row[0], row[1]))
    out = []
    for _, _, c, vibe_hits, score in scored:
        out.append({**c, "match_vibes": vibe_hits, "score": score, "match_percent": _match_percent(score)})
    return out[:limit] if limit else out


# ---------------- Gemini personalised plan ----------------

PLAN_SYSTEM = (
    "You are Kite's career coach for Indian science students in PCM, PCB or PCMB (Class 11, Class 12 or dropper year). "
    "Write a clear, honest, practical personalised career plan in Markdown. Rules: "
    "1) Use ONLY the pathway facts given below for exams, duration, salaries, roles, companies and entry steps. "
    "Do not invent dates, fees, cut-offs, college names, scholarships or placement guarantees. "
    "2) Where timing matters, tell the student to check the current official exam or college notice. "
    "3) Never call any option a backup, a failure or a last resort, and never imply JEE or NEET is the only real path. "
    "4) Be direct and specific to this student's stream, status, exam pain point, interests, work style, goal and shortlist. "
    "5) Salaries are typical entry ranges, not promises. "
    "Output only the plan in Markdown with these sections: '## Where you stand', "
    "'## Your top 3 paths', '## Your next 4 weeks', '## Exams and deadlines to track', "
    "'## Skills and free ways to explore', '## Talking to your parents'. "
    "Keep it under 550 words. Use short bullets. No tables."
)


def _career_facts(c):
    return {
        "title": c["title"], "degree": c["degree"], "category": c["category"], "match_percent": c.get("match_percent"),
        "eligibility": c["eligibility"], "no_jee_neet_needed": bool(c.get("no_jee_neet")),
        "exams": c["exams"], "duration": c["duration"], "starting_salary": c.get("salary", ""),
        "starting_roles": c.get("roles", []), "hiring_companies": c.get("companies", []),
        "what_you_study": c.get("study", ""), "reality_check": c.get("reality", ""),
        "edge_for_science_students": c.get("edge", ""),
        "entry_route": [f"{r['step']}: {r['detail']}" for r in c.get("route", [])],
        "source_note": c.get("source_note", ""), "official_url": c.get("official_url", ""),
    }


def _profile_lines(clean):
    lines = [
        f"- Stream: {clean['stream'] or 'not chosen'}",
        f"- Current status: {STATUS_LABELS.get(clean['status'], 'not chosen')}",
        f"- Hardest part of prep: {PAIN_LABELS.get(clean['pain_point'], 'not chosen')}",
        f"- Interests: {', '.join(VIBE_LABELS[v] for v in clean['vibes']) or 'not chosen'}",
        f"- Preferred work style: {clean['work_style'] or 'not chosen'}",
        f"- What matters most: {GOAL_LABELS.get(clean['goal'], 'not chosen')}",
    ]
    return "\n".join(lines)


def _fallback_plan(clean, top, shortlisted):
    status = STATUS_LABELS.get(clean["status"], "exploring your options")
    vibes = ", ".join(VIBE_LABELS[v] for v in clean["vibes"]) or "a mix of interests"
    goal = GOAL_LABELS.get(clean["goal"], "a clear next step")
    extra = ""
    if clean.get("work_style"):
        extra += f" You prefer {clean['work_style'].lower()} work."
    if clean.get("pain_point"):
        extra += f" Your current pain point: {PAIN_LABELS[clean['pain_point']].lower()}."
    lines = [
        "## Where you stand",
        f"You are a {clean['stream'] or 'science'} student, currently {status.lower()}. Your interests point to {vibes}, and what matters most is {goal}. You already have a set of real, eligible routes — this plan helps you test the best ones.{extra}",
        "",
        "## Your top 3 paths",
    ]
    for i, c in enumerate(top[:3], 1):
        lines += [
            f"### {i}. {c['title']} ({c['degree']})",
            f"- **Starting salary (typical):** {c.get('salary', 'varies')}",
            f"- **Entrance:** {c['exams']} · **Duration:** {c['duration']}",
            f"- **Starting roles:** {', '.join(c.get('roles', []))}",
            f"- **Where hires happen:** {', '.join(c.get('companies', []))}",
            f"- **Why it fits you:** {c.get('edge', '')}",
            "",
        ]
    lines += ["## Your next 4 weeks",
              "- **Week 1:** Shortlist 3 paths on Kite. Read the official admission page for each entrance exam listed above.",
              "- **Week 2:** Pick one path and talk to one senior, teacher or professional who works in it. Ask what their first year looked like.",
              "- **Week 3:** Spend 3–4 hours on a small project or free course in that field. Notice whether the work itself interests you.",
              "- **Week 4:** Note the exam subjects, take one mock or practice set, and lock a simple weekly study slot alongside your current preparation."]
    if shortlisted:
        lines += ["", "## Your shortlist"]
        lines += [f"- {c['title']} — {c['degree']} · {c['exams']} · typical starting salary {c.get('salary', 'varies')}" for c in shortlisted]
    lines += [
        "",
        "## Exams and deadlines to track",
        "- Entrance exams for your shortlisted paths: " + ", ".join(sorted({c["exams"] for c in (shortlisted or top)})) + ".",
        "- Exact dates change every year. Check the official exam or college notice before you plan a form or fee.",
        "",
        "## Skills and free ways to explore",
        "- Follow people who do the work on LinkedIn or YouTube and note the tools they use every day.",
        "- Try a free beginner module on the subjects in “What you actually study” for your top path.",
        "- Keep one running note of questions to ask on a campus visit or in a tele-counselling session.",
        "",
        "## Talking to your parents",
        f"Show them the facts, not the label: the degree, the entrance exam, the duration ({top[0]['duration'] if top else '3–4 years'}), the typical starting salary and the companies that hire. A clear route with a start date usually answers their worry better than an argument.",
        "",
        "> Starting salary ranges are typical estimates and vary by company and city. Verify all exam dates and eligibility on official notices.",
    ]
    return "\n".join(lines)


def _build_plan(clean):
    recs = recommend(clean["stream"], clean["vibes"], clean["goal"], clean["pain_point"],
                     clean["work_style"], clean["status"])
    by_id = {c["id"]: c for c in careers()}
    shortlisted = [by_id[i] for i in clean["chosen"]]
    top = list(shortlisted[:3])
    seen = {c["id"] for c in top}
    for c in recs:
        if len(top) >= 5:
            break
        if c["id"] not in seen:
            top.append(c)
            seen.add(c["id"])
    if not top:
        top = recs[:5]
    facts = [_career_facts(c) for c in top[:6]]
    user = (
        "STUDENT PROFILE\n" + _profile_lines(clean) + "\n"
        + f"- Shortlisted paths: {', '.join(c['title'] for c in shortlisted) or 'none yet'}\n\n"
        + "ELIGIBLE PATHWAY FACTS (use only these; do not add other exams, dates, fees or colleges)\n"
        + json.dumps(facts, ensure_ascii=False, indent=1)[:12000]
        + "\n\nWrite the personalised plan now. Address the student directly as 'you'. Mention their shortlisted paths first if they have any."
    )
    text = llm.generate(PLAN_SYSTEM, user, temperature=0.4, max_tokens=1800, timeout=45)
    if text:
        return text.strip(), "gemini"
    return _fallback_plan(clean, top, shortlisted), "kite-template"


def generate_plan(payload):
    clean = _validate(payload)
    plan_text, plan_source = _build_plan(clean)
    lead_id, created = _insert(clean, plan=plan_text, plan_source=plan_source, plan_requested=1)
    supabase_saved = save_to_supabase(clean, created, plan_source=plan_source, plan_requested=True)
    return {
        "ok": True,
        "id": lead_id,
        "contact": clean["contact"],
        "shortlisted": _summary(clean),
        "plan": plan_text,
        "plan_source": plan_source,
        "model": llm.fast_model() if plan_source == "gemini" else "kite-template",
        "created_at": created,
        "supabase_saved": supabase_saved,
    }


# ---------------- 2-page personalised PDF roadmap ----------------

ROADMAP_SYSTEM = (
    "You are Kite's career coach for Indian science students in PCM, PCB or PCMB "
    "(Class 11, Class 12 or dropper year). Return ONLY strict JSON. No markdown fences, no commentary, "
    "no text before or after the JSON object.\n"
    "Return exactly this schema:\n"
    '{"snapshot": "3-4 sharp sentences: current stream, status, what is draining them (Q3), and why pivoting now uses their Science eligibility as leverage.", '
    '"top_3_paths": [{"title": "Degree / Career Title", "match_percent": 94, "why_it_fits": "1 crisp sentence tying to their Q4 interests and Q5 work style.", '
    '"exams": "Primary entrance exam(s)", "duration_and_rule": "Duration • eligibility rule from the facts", '
    '"salary_range": "Starting range from the facts, then how it grows with experience (5 yrs).", "top_employers": "3-4 real Indian companies/hospitals/firms from the facts", '
    '"day_to_day": "2 concise lines on what you actually study and do.", "science_edge": "1 concrete advantage of coming from PCM/PCB/PCMB.", '
    '"watch_out": "1 honest challenge to plan for."}], '
    '"exam_map": [{"exam": "Exam Name", "registration_window": "Approx. months (2027 cycle)", "exam_month": "Approx. month", "syllabus_focus": "Core sections tested"}], '
    '"roadmap_phases": [{"phase": "Months 1-2: Reset & Test", "actions": "2-3 concrete actions"}, '
    '{"phase": "Months 3-4: Build Core Prep", "actions": "2-3 concrete actions"}, '
    '{"phase": "Months 5-6: Forms & Applications", "actions": "2-3 concrete actions"}, '
    '{"phase": "Final Phase: Exam & Lock-in", "actions": "2-3 concrete actions"}], '
    '"parent_points": [{"objection": "Will this pay well?", "response": "Calm, fact-backed reply using the salary ranges & companies in the facts."}, '
    '{"objection": "Is it respected?", "response": "Calm, fact-backed reply."}, '
    '{"objection": "What if I regret leaving JEE/NEET?", "response": "Calm, fact-backed reply."}]}\n'
    "HARD BUDGET: the total of all string values must be 650-800 words. Count the words before you answer. "
    "Never go below 650 or above 800 words; the output is printed on exactly 2 A4 pages.\n"
    "Rules: 1) Use ONLY the verified pathway facts and matched story given below for titles, exams, duration, "
    "eligibility, salaries, employers, study content and routes. Do not invent fees, cut-offs, colleges, "
    "scholarships or placement guarantees. 2) Exam windows and months are approximate for the 2027 cycle: "
    "always add 'check official notice'. 3) Never call any option a backup, failure or last resort. "
    "4) Be direct and specific to this student's stream, status, pain point, interests, work style and shortlist. "
    "5) Salaries are typical starting ranges, not promises. Address the student as 'you'. "
    "6) top_3_paths must have exactly 3 items, exam_map 3-4 items, roadmap_phases exactly 4 items and parent_points exactly 3 items. "
    "7) Copy each path's match_percent from its fact; do not make up a new number. "
    "8) Write plain text only inside every string: no markdown, no bullets, no headings. "
    "9) Every section must add new information; do not repeat the same idea in two sections. "
    "10) The snapshot must be 3-4 sharp sentences, not a long paragraph. "
    "11) Copy the eligibility label and starting salary from the facts exactly. Never write 'No Maths required' unless the fact says it."
)

_PRIORITY_TO_GOAL = {"High pay": "earning", "Early work": "early", "Stability": "stability", "Creative": "creative"}
_STATUS_PHRASES = {"jee": "preparing for JEE", "neet": "preparing for NEET", "dropper": "in a drop year", "undecided": "still exploring your options"}


def _clip_words(value, cap):
    """Keep text under a word cap, preferring a clean sentence boundary."""
    text = " ".join(str(value or "").split())
    words = text.split(" ")
    if len(words) <= cap:
        return text
    clipped = " ".join(words[:cap])
    boundary = max(clipped.rfind(". "), clipped.rfind("! "), clipped.rfind("? "))
    if boundary >= len(clipped) * 0.65:
        return clipped[:boundary + 1]
    return clipped.rstrip(",;:-") + "…"


def _roadmap_words(roadmap):
    total = 0
    def walk(node):
        nonlocal total
        if isinstance(node, str):
            total += len(node.split())
        elif isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            for item in node.values():
                walk(item)
    walk(roadmap)
    return total


def _validate_roadmap(payload):
    contact = normalize_contact(payload.get("email") or payload.get("contact"))
    raw_name = " ".join(str(payload.get("name") or "").split())
    if len(raw_name) > 80:
        raise ValueError("Keep your name under 80 characters.")
    handle = _clean_handle(payload.get("whatsapp") or payload.get("handle"))
    answers = payload.get("answers")
    if not isinstance(answers, dict):
        raise ValueError("Send your quiz answers.")
    stream = str(answers.get("stream") or "").strip().upper()
    if stream not in STREAMS:
        raise ValueError("Stream must be PCM, PCB or PCMB.")
    status = answers.get("status") or ""
    if status and status not in STATUSES:
        raise ValueError("Unknown status.")
    pain_point = str(answers.get("painPoint") or answers.get("pain_point") or "").strip().lower()
    if pain_point and pain_point not in PAIN_POINTS:
        raise ValueError("Unknown pain point.")
    vibes = _clean_list(answers.get("interests") or answers.get("vibes") or [], VIBES, "Vibes")
    work_raw = str(answers.get("workStyle") or answers.get("work_style") or "").strip()
    work_style = {w.lower(): w for w in WORK_STYLES}.get(work_raw.lower(), "")
    if work_raw and not work_style:
        raise ValueError("Unknown work style.")
    goal_raw = str(answers.get("goal") or answers.get("priority") or "").strip()
    goal = _PRIORITY_TO_GOAL.get(goal_raw, goal_raw)
    if goal and goal not in GOALS:
        raise ValueError("Unknown goal.")
    ids = _career_ids()
    def clean_ids(raw, label):
        if raw is None:
            return []
        if not isinstance(raw, list) or len(raw) > 24:
            raise ValueError(f"{label} should be a short list.")
        out = []
        for item in raw:
            cid = item.get("id") if isinstance(item, dict) else item
            if not isinstance(cid, str) or cid not in ids:
                raise ValueError(f"Unknown {label.lower()}: {cid!s}"[:160])
            if cid not in out:
                out.append(cid)
        return out
    chosen = clean_ids(payload.get("shortlistedIds") or payload.get("shortlisted_career_ids") or [], "Careers")
    top_matches = clean_ids(payload.get("topMatches") or [], "Matches")
    raw_story = payload.get("matchedStory")
    story_id = raw_story.get("id") if isinstance(raw_story, dict) else raw_story
    story_id = story_id if isinstance(story_id, str) else ""
    if story_id and story_id not in {s["id"] for s in stories()}:
        story_id = ""
    return {"contact": contact, "name": raw_name, "handle": handle, "stream": stream, "status": status,
            "vibes": vibes, "goal": goal, "pain_point": pain_point, "work_style": work_style,
            "chosen": chosen, "feature": "roadmap", "top_matches": top_matches, "story_id": story_id}


def _roadmap_top(clean):
    by_id = {c["id"]: c for c in careers()}
    recs = recommend(clean["stream"], clean["vibes"], clean["goal"], clean["pain_point"],
                     clean["work_style"], clean["status"])
    pct = {c["id"]: c["match_percent"] for c in recs}
    ranked = [c["id"] for c in recs]
    ordered = []
    for cid in list(clean["chosen"]) + list(clean["top_matches"]) + ranked:
        c = by_id.get(cid)
        if c and clean["stream"] in c.get("streams", []) and cid not in ordered:
            ordered.append(cid)
    top = []
    for cid in ordered:
        c = dict(by_id[cid])
        c["match_percent"] = pct.get(cid, 78)
        top.append(c)
        if len(top) == 3:
            break
    return top, pct


def _roadmap_story(clean, top):
    items = stories()
    by_id = {s["id"]: s for s in items}
    if clean.get("story_id") in by_id:
        return by_id[clean["story_id"]]
    for c in top:
        for sid in c.get("story_ids", []):
            if sid in by_id:
                return by_id[sid]
    for s in items:
        if clean["stream"] in s.get("streams", []):
            return s
    return items[0] if items else None


def _fallback_roadmap(clean, top, story):
    if not top:
        return None
    stream = clean["stream"]
    status_phrase = _STATUS_PHRASES.get(clean["status"], "still exploring your options")
    pain = PAIN_LABELS.get(clean["pain_point"], "the current prep load")
    vibes = ", ".join(VIBE_LABELS[v].lower() for v in clean["vibes"]) or "a mix of interests"
    work = (clean.get("work_style") or "practical").lower()
    first = top[0]
    snapshot = (
        f"You are a {stream} student {status_phrase}. What drains you most: {pain}. "
        f"Your {stream} subjects already make you eligible for {len(top)} real paths that fit your interest in "
        f"{vibes}, and your preference for {work} work. Use this roadmap to test them over six months without "
        f"dropping your current prep."
    )
    why_tail = [
        f"Strongest fit for your interest in {vibes} and your {work} work style.",
        f"A second fit for your interest in {vibes}, with a {top[1]['duration']} route." if len(top) > 1 else "",
        f"A wider option that still uses your interest in {vibes} and your {work} work style.",
    ]
    watch_tail = [
        "Talk to one person doing this work before you commit.",
        "Check the official eligibility rule for your stream before you apply.",
        "Compare the first-year workload with your current prep.",
    ]
    paths = []
    for index, c in enumerate(top):
        salary = c.get("salary", "Varies by role and city")
        why = why_tail[index] or f"Fits your interest in {vibes} and your {work} work style."
        paths.append({
            "title": c["title"],
            "match_percent": int(c.get("match_percent", 78)),
            "why_it_fits": why,
            "exams": c["exams"],
            "duration_and_rule": f"{c['duration']} • {c['eligibility']}",
            "salary_range": f"{salary} typical starting range; pay rises with experience and role.",
            "top_employers": ", ".join(c.get("companies", [])[:4]) or "Varies by city and role",
            "day_to_day": c.get("study") or c.get("reality") or "",
            "science_edge": c.get("edge") or f"Your {stream} background meets the eligibility rule for this path.",
            "watch_out": f"Daily reality: {c.get('reality', 'the work needs steady practice')}. {watch_tail[index]}",
        })
    exams = []
    for c in top:
        for name in re.split(r"[·,]", c.get("exams", "")):
            name = name.strip()
            if name and name not in exams:
                exams.append(name)
    exam_map = [{
        "exam": name,
        "registration_window": "Usually opens 2–4 months before the exam (2027 cycle; check official notice)",
        "exam_month": "See the official 2027 exam notice",
        "syllabus_focus": f"Core Class 11–12 subjects and aptitude for {name}; check the official syllabus",
    } for name in exams[:4]]
    for extra in ("CUET UG", "State / university entrance tests"):
        if len(exam_map) >= 3:
            break
        if all(row["exam"] != extra for row in exam_map):
            exam_map.append({
                "exam": extra,
                "registration_window": "Usually opens 2–4 months before the exam (2027 cycle; check official notice)",
                "exam_month": "See the official 2027 exam notice",
                "syllabus_focus": f"Core Class 11–12 subjects and aptitude; check the official {extra} syllabus",
            })
    if not exam_map:
        exam_map = [{"exam": "Entrance exams for your shortlist", "registration_window": "Check each official notice for the 2027 cycle",
                     "exam_month": "Varies by exam", "syllabus_focus": "Core Class 11–12 subjects and aptitude"}]
    roadmap_phases = [
        {"phase": "Months 1–2: Reset & Test", "actions": "Shortlist your top 3 paths and read the official page for each entrance exam. Spend 3–4 hours a week on one small project or free module in your first-choice field. Note what felt energising and what felt draining."},
        {"phase": "Months 3–4: Build Core Prep", "actions": "Block a fixed weekly slot for the entrance subjects listed above. Take one practice set for your main exam and review every wrong answer. Keep your Class 12 board syllabus moving in parallel."},
        {"phase": "Months 5–6: Forms & Applications", "actions": "Check official notices for registration windows and list the documents you need. Fill forms early and save each confirmation. Keep one backup path from your eligible list ready."},
        {"phase": "Final Phase: Exam & Lock-in", "actions": "Switch to timed mocks and light revision of weak topics. Confirm exam city, admit card and ID rules on the official portal. After results, compare your options and lock one choice."},
    ]
    companies = ", ".join(first.get("companies", [])[:3]) or "the employers listed above"
    parent_points = [
        {"objection": "Will this pay well?", "response": f"Entry salaries for {first['title']} are typically {first.get('salary', 'modest but growing')}. People start with {companies}, and pay rises with experience and role; this is a typical range, not a promise."},
        {"objection": "Is it respected?", "response": f"{first['title']} is a recognised professional route with a clear degree and exam path ({first['exams']}). The work is hired for by established organisations such as {companies}."},
        {"objection": "What if I regret leaving JEE/NEET?", "response": "You are not throwing your Science years away; the eligibility rule above still uses them. Test the field for a few hours a week before you change your full plan, and keep your current prep until you are sure."},
    ]
    return {"snapshot": snapshot, "top_3_paths": paths, "exam_map": exam_map,
            "roadmap_phases": roadmap_phases, "parent_points": parent_points}


def _normalize_roadmap(data, clean, top, story):
    """Keep Gemini output inside the schema and the 650–800 word budget."""
    fallback = _fallback_roadmap(clean, top, story)
    if not isinstance(data, dict) or not fallback:
        return None
    snapshot = _clip_words(data.get("snapshot") or fallback["snapshot"], 70)
    raw_paths = data.get("top_3_paths") if isinstance(data.get("top_3_paths"), list) else []
    paths = []
    for i, fb in enumerate(fallback["top_3_paths"]):
        item = raw_paths[i] if i < len(raw_paths) and isinstance(raw_paths[i], dict) else {}
        # Use Kite's deterministic quiz score, never an invented percentage from the model.
        pct = int(fb["match_percent"])
        duration_rule = _clip_words(item.get("duration_and_rule") or fb["duration_and_rule"], 14)
        if "no maths" in duration_rule.lower() and "no maths" not in fb["duration_and_rule"].lower():
            duration_rule = fb["duration_and_rule"]
        salary_text = _clip_words(item.get("salary_range") or fb["salary_range"], 24)
        if "₹" not in salary_text:
            salary_text = fb["salary_range"]
        paths.append({
            "title": _clip_words(item.get("title") or fb["title"], 10),
            "match_percent": pct,
            "why_it_fits": _clip_words(item.get("why_it_fits") or fb["why_it_fits"], 32),
            "exams": _clip_words(item.get("exams") or fb["exams"], 14),
            "duration_and_rule": duration_rule,
            "salary_range": salary_text,
            "top_employers": _clip_words(item.get("top_employers") or fb["top_employers"], 16),
            "day_to_day": _clip_words(item.get("day_to_day") or fb["day_to_day"], 55),
            "science_edge": _clip_words(item.get("science_edge") or fb["science_edge"], 34),
            "watch_out": _clip_words(item.get("watch_out") or fb["watch_out"], 32),
        })
    raw_exams = data.get("exam_map") if isinstance(data.get("exam_map"), list) else []
    exam_map = []
    for i, fb in enumerate(fallback["exam_map"][:4]):
        item = raw_exams[i] if i < len(raw_exams) and isinstance(raw_exams[i], dict) else {}
        exam_map.append({
            "exam": _clip_words(item.get("exam") or fb["exam"], 10),
            "registration_window": _clip_words(item.get("registration_window") or fb["registration_window"], 20),
            "exam_month": _clip_words(item.get("exam_month") or fb["exam_month"], 14),
            "syllabus_focus": _clip_words(item.get("syllabus_focus") or fb["syllabus_focus"], 26),
        })
    raw_phases = data.get("roadmap_phases") if isinstance(data.get("roadmap_phases"), list) else []
    phases = []
    for i, fb in enumerate(fallback["roadmap_phases"]):
        item = raw_phases[i] if i < len(raw_phases) and isinstance(raw_phases[i], dict) else {}
        phases.append({
            "phase": _clip_words(item.get("phase") or fb["phase"], 9),
            "actions": _clip_words(item.get("actions") or fb["actions"], 48),
        })
    raw_parents = data.get("parent_points") if isinstance(data.get("parent_points"), list) else []
    parents = []
    for i, fb in enumerate(fallback["parent_points"]):
        item = raw_parents[i] if i < len(raw_parents) and isinstance(raw_parents[i], dict) else {}
        parents.append({
            "objection": _clip_words(item.get("objection") or fb["objection"], 10),
            "response": _clip_words(item.get("response") or fb["response"], 55),
        })
    roadmap = {"snapshot": snapshot, "top_3_paths": paths, "exam_map": exam_map,
               "roadmap_phases": phases, "parent_points": parents}
    # Bring short Gemini outputs up to the 650-word floor with useful, factual guidance.
    padding = [
        "Keep your current preparation steady while you test these paths one step at a time.",
        "Show this roadmap to a teacher, senior or parent and write down one question for each path.",
        "Review your notes every two weeks and drop a path only after you have tested the work itself.",
        "Keep a simple folder for registration confirmations, admit cards and scorecards so nothing gets missed.",
        "If a plan or deadline changes, update this roadmap and check the official notice again before you act.",
        "Talk to one person who already works in this field and ask what their first year looked like.",
        "Spend a little time each week on the entrance subjects above, even while your current prep continues.",
        "Your Science subjects remain an asset in every path here; you are adding options, not losing your preparation.",
        "Confirm every exam date, fee and eligibility rule on the official notice before you apply.",
        "Re-read the watch-out line for each path before you pay any application fee.",
    ]
    for index, line in enumerate(padding):
        if _roadmap_words(roadmap) >= 650:
            break
        if index <= 3:
            phase = roadmap["roadmap_phases"][index]
            phase["actions"] = (phase["actions"] + " " + line).strip()
        elif index <= 6:
            parent = roadmap["parent_points"][index - 4]
            parent["response"] = (parent["response"] + " " + line).strip()
        else:
            roadmap["snapshot"] = (roadmap["snapshot"] + " " + line).strip()
    return _trim_roadmap(roadmap, 800)


def _trim_roadmap(roadmap, budget=800):
    """Trim the longest strings evenly until the roadmap fits the hard word budget."""
    leaves = []
    def collect(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, str):
                    leaves.append((node, key))
                else:
                    collect(value)
        elif isinstance(node, list):
            for value in node:
                collect(value)
    collect(roadmap)
    while _roadmap_words(roadmap) > budget:
        holder, key = max(leaves, key=lambda pair: len(pair[0][pair[1]].split()))
        words = holder[key].split()
        if len(words) <= 2:
            break
        cut = max(1, len(words) // 10)
        keep = len(words) - cut
        trimmed = " ".join(words[:keep]).rstrip(",;:-")
        if not trimmed.endswith("…"):
            trimmed += "…"
        holder[key] = trimmed
    return roadmap


def _parse_roadmap_json(text):
    if not text:
        return None
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S)
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(raw[start:end + 1])
    except ValueError:
        return None


def _roadmap_prompt(clean, top, story, shortlisted):
    facts = [_career_facts(c) for c in top]
    extra = [_career_facts(c) for c in shortlisted if c["id"] not in {t["id"] for t in top}]
    profile = (
        f"- Name: {clean['name'] or 'not given'}\n"
        f"- Stream: {clean['stream']}\n"
        f"- Current status: {STATUS_LABELS.get(clean['status'], 'not chosen')}\n"
        f"- Q3 what is draining them: {PAIN_LABELS.get(clean['pain_point'], 'not chosen')}\n"
        f"- Q4 interests: {', '.join(VIBE_LABELS[v] for v in clean['vibes']) or 'not chosen'}\n"
        f"- Q5 preferred work style: {clean['work_style'] or 'not chosen'}\n"
        f"- Q6 what matters most: {GOAL_LABELS.get(clean['goal'], 'not chosen')}\n"
    )
    lines = ["STUDENT PROFILE\n" + profile,
             "TOP MATCH FACTS (verified Kite data; use these first for top_3_paths)\n" + json.dumps(facts, ensure_ascii=False, indent=1)[:12000]]
    if extra:
        lines.append("SHORTLISTED PATH FACTS\n" + json.dumps(extra[:3], ensure_ascii=False, indent=1)[:6000])
    if story:
        lines.append("MATCHED STORY (real quote; use only if it helps the parent section of the page, do not invent testimonials)\n" + json.dumps({
            "name": story["name"], "previous_track": story["previous_track"], "role": story["role"],
            "org": story["org"], "quote": story["quote"],
        }, ensure_ascii=False))
    lines.append("Return the strict JSON roadmap now, between 650 and 800 words in total, with exactly 3 top_3_paths, 3-4 exam_map items, 4 roadmap_phases and 3 parent_points.")
    return "\n\n".join(lines)


def generate_roadmap(payload):
    clean = _validate_roadmap(payload)
    by_id = {c["id"]: c for c in careers()}
    shortlisted = [by_id[i] for i in clean["chosen"]]
    top, _ = _roadmap_top(clean)
    story = _roadmap_story(clean, top)
    fallback = _fallback_roadmap(clean, top, story)
    roadmap = None
    source = "kite-template"
    raw = llm.generate(ROADMAP_SYSTEM, _roadmap_prompt(clean, top, story, shortlisted),
                       temperature=0.25, max_tokens=4096, timeout=60, response_json=True)
    parsed = _parse_roadmap_json(raw)
    usable = (isinstance(parsed, dict) and parsed.get("snapshot")
              and isinstance(parsed.get("top_3_paths"), list) and parsed.get("top_3_paths"))
    normalized = _normalize_roadmap(parsed, clean, top, story) if usable else None
    if normalized:
        roadmap, source = normalized, "gemini"
    else:
        roadmap = _normalize_roadmap({}, clean, top, story)
    plan_json = json.dumps(roadmap, ensure_ascii=False)
    lead_id, created = _insert(clean, plan=plan_json, plan_source=source, plan_requested=1)
    supabase_saved = save_to_supabase(clean, created, plan_source=source, plan_requested=True)
    return {
        "ok": True,
        "id": lead_id,
        "contact": clean["contact"],
        "name": clean["name"],
        "shortlisted": _summary(clean),
        "roadmap": roadmap,
        "plan_source": source,
        "model": llm.fast_model() if source == "gemini" else "kite-template",
        "word_count": _roadmap_words(roadmap),
        "matched_story": {"id": story["id"], "name": story["name"], "previous_track": story["previous_track"],
                          "role": story["role"], "org": story["org"], "quote": story["quote"],
                          "initials": story.get("initials", "")} if story else None,
        "created_at": created,
        "supabase_saved": supabase_saved,
    }


# ---------------- CSV export ----------------

def _cell(value):
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@"):
        text = "'" + text
    return text


EXPORT_FIELDS = ["id", "contact", "name", "handle", "stream", "status", "pain_point", "work_style", "goal", "vibes",
                 "shortlisted_career_ids", "feature_interest", "plan_requested", "plan_source", "created_at"]


def export_csv():
    rows = db.q("SELECT * FROM explore_leads ORDER BY id")
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=EXPORT_FIELDS, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _cell(row.get(k)) for k in EXPORT_FIELDS})
    return buf.getvalue()
