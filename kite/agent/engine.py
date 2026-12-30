"""Kite's own multi-agent engine.

    message ─► NLU (intent + details) ─► guardrails ─► ORCHESTRATOR ─► specialist agent
                                                                  │      (planner / forms / counselling /
                                                                  │       coach / qa / expert)
                                                                  ▼
                                               tools (verified database) ─► draft reply + sources
                                                                  ▼
                                    optional LLM phrasing (Gemini), checked against the facts ─► reply

Specialists keep dialogue memory (form walk-through step and pending question)
in agent_state. Every date or rule shown comes from a tool and carries its source."""
import datetime as dt
import json
import os
import re

from .. import catalog, db, llm, payments, prep, tools
from . import nlu

MONEY_THRESHOLD = int(os.environ.get("KITE_MONEY_THRESHOLD", "50000"))

T = {  # fixed phrases in the three launch languages
    "consent_pending": {"en": "Your parent still needs to approve Kite (we sent them a consent link). Until then I can answer general questions about exams and dates.",
                        "hi": "आपके माता-पिता की सहमति अभी बाकी है (हमने उन्हें लिंक भेजा है)। तब तक मैं परीक्षाओं और तारीखों के बारे में सामान्य सवालों के जवाब दे सकता हूँ।",
                        "mr": "तुमच्या पालकांची संमती अजून बाकी आहे (आम्ही त्यांना लिंक पाठवली आहे). तोपर्यंत मी परीक्षा आणि तारखांबद्दल सामान्य प्रश्नांची उत्तरे देऊ शकतो."},
    "not_sure": {"en": "I'm not sure — that isn't in Kite's verified database yet. Please check the official site:",
                 "hi": "मुझे पक्का नहीं पता — यह जानकारी अभी Kite के सत्यापित डेटाबेस में नहीं है। कृपया आधिकारिक वेबसाइट देखें:",
                 "mr": "मला खात्री नाही — ही माहिती अजून Kite च्या पडताळलेल्या डेटाबेसमध्ये नाही. कृपया अधिकृत वेबसाइट पहा:"},
    "greet": {"en": "Hi{name}! 🪁 I'm Kite. I can help you explore careers, compare courses and colleges, and understand their documented entry routes. What would you like to explore?",
              "hi": "नमस्ते{name}! 🪁 मैं Kite हूँ। मैं करियर, कोर्स और कॉलेज के विकल्प खोजने और प्रवेश के दस्तावेज़ित रास्ते समझने में मदद कर सकता हूँ। आप क्या जानना चाहेंगे?",
              "mr": "नमस्कार{name}! 🪁 मी Kite आहे. करिअर, अभ्यासक्रम आणि महाविद्यालयांचे पर्याय शोधण्यात आणि प्रवेशाचे अधिकृत मार्ग समजून घेण्यात मी मदत करू शकतो. तुम्हाला काय जाणून घ्यायचे आहे?"},
    "expected": {"en": "expected, not yet confirmed", "hi": "अनुमानित, अभी पुष्टि नहीं", "mr": "अपेक्षित, अजून निश्चित नाही"},
    "no_guarantee": {"en": "Chances are estimates from last year's cut-offs — never a guarantee.",
                     "hi": "संभावनाएँ पिछले साल के कट-ऑफ पर आधारित अनुमान हैं — गारंटी नहीं।",
                     "mr": "शक्यता मागील वर्षाच्या कट-ऑफवर आधारित अंदाज आहेत — हमी नाही."},
}

QUICK = {
    "start": ["What careers could fit me?", "What can I study after 12th?", "Find colleges for a course", "How do admissions work?", "Scholarships for me"],
    "after_plan": ["Explore other career paths", "Find colleges for my course", "Scholarships for me"],
    "form": ["next", "Check my documents", "Autofill this form"],
    "counselling": ["Explain freeze, float and slide", "Send my list to a counsellor"],
}


def tr(key, lang, **kw):
    return T[key].get(lang or "en", T[key]["en"]).format(**kw)


class Reply:
    def __init__(self, agent):
        self.agent = agent
        self.lines, self.sources, self.tools, self.facts, self.quick = [], [], [], {}, []
        self.compose = True       # allow LLM phrasing
        self.llm_task = None

    def say(self, *lines):
        self.lines += [l for l in lines if l]

    def use(self, name, sid, **args):
        out = tools.run(name, sid, args)
        self.tools.append(name)
        if isinstance(out, dict):
            self.sources += out.get("sources", []) or []
            self.facts[name] = out
        return out

    def text(self):
        return "\n".join(self.lines).strip()


# ---------------- dialogue memory ----------------

def get_state(sid):
    r = db.q1("SELECT state FROM agent_state WHERE student_id=?", (sid,))
    return db.jload(r["state"], {}) if r else {}


def set_state(sid, state):
    db.ex("INSERT INTO agent_state(student_id,state,updated_at) VALUES (?,?,CURRENT_TIMESTAMP) "
          "ON CONFLICT(student_id) DO UPDATE SET state=excluded.state, updated_at=CURRENT_TIMESTAMP", (sid, json.dumps(state)))


# ---------------- helpers ----------------

def _date_line(e, lang):
    d = dt.date.fromisoformat(e["date"]).strftime("%d %b %Y")
    if e.get("end_date"):
        d += " – " + dt.date.fromisoformat(e["end_date"]).strftime("%d %b %Y")
    return f"• {d}: {e['title']}" + ("" if e["confirmed"] else f" ({tr('expected', lang)})")


def _n(v):
    return int(v) if isinstance(v, float) and v.is_integer() else v


def _exam_name(eid):
    r = db.q1("SELECT name FROM exams WHERE id=?", (eid,))
    return r["name"] if r else eid


def _official(eid):
    r = db.q1("SELECT official_url FROM exams WHERE id=?", (eid,))
    return r["official_url"] if r else None


def _missing_profile(s):
    need = [("class_level", "your class (11 or 12)"), ("stream", "your stream (PCM/PCB/PCMB/Commerce/Humanities)"),
            ("category", "your category (GEN/EWS/OBC-NCL/SC/ST)"), ("domicile_state", "your domicile state"),
            ("goals", "what you want to study")]
    return [label for k, label in need if not s.get(k) or s.get(k) == "[]"]


# ---------------- specialist agents ----------------

class Planner:
    name = "planner"

    def handle(self, s, u, st, r, lang):
        sid, intent = s["id"], u["intent"]
        if intent == "add_exam" or (intent == "set_reminder" and u["exams"] and not u["date"]):
            for eid in u["exams"] or []:
                out = r.use("add_exam", sid, exam_id=eid)
                r.say(f"✅ Added {_exam_name(eid)}. {out.get('reminders_scheduled', 0)} WhatsApp reminders scheduled (7 days, 2 days and on the day of each date).")
            if not u["exams"]:
                r.say("Which exam should I add? For example: 'Add NEET' or 'Track MHT-CET'.")
            return
        if intent == "set_reminder":
            if not u["date"]:
                st["pending"] = {"type": "reminder_date", "text": u["text"]}
                r.say("Sure — on which date? (e.g. 15 Jan, or 2027-01-15)")
                return
            text = re.sub(r"(?i)remind me( to)?|set (a )?reminder( to)?|on \d.*|tomorrow|today", "", u["text"]).strip(" ,.") or "Kite reminder"
            out = r.use("set_reminder", sid, text=text, date=u["date"], time=u["time"] or "09:00")
            r.say(f"⏰ Reminder set for {out['send_at']} on WhatsApp: “{text}”.")
            return
        if intent == "scholarships":
            out = r.use("find_scholarships", sid)
            if not out["scholarships"]:
                r.say("I didn't find scholarships matching your profile yet. Add your marks, category and family income range to improve matches.")
            for x in out["scholarships"]:
                r.say(f"• {x['name']} ({x['provider']}): {x['amount']}. Deadline {x['deadline']}{'' if x['confirmed'] else ' (' + tr('expected', lang) + ')'}. {x['official_url']}")
            return
        if intent == "colleges":
            goal = u["goals"][0] if u["goals"] else None
            out = r.use("find_colleges", sid, goal=goal, limit=80)
            from .. import calibre
            cal = calibre.summary(s)
            if not cal["has_signal"]:
                r.say("I don't know your level yet, so I won't guess colleges. "
                      "Tell me one full mock score, like 'I got 160/300 in a JEE Main mock'.")
                r.quick = ["I got 150/300 in a JEE Main mock", "What is my level?"]
                return
            cols = [c for c in out["colleges"] if c["chance"] != "unlikely"][:10]
            if not cols:
                miss = _missing_profile(s)
                r.say("I couldn't match colleges yet." + (" Tell me " + ", ".join(miss[:2]) + "." if miss else ""))
                return
            est = next((e for e in cal["estimates"] if e.get("basis")), None)
            if est and est["basis"] != "result":
                r.say(f"Based on your {'mocks' if est['basis'] == 'mocks' else 'basic test'} ({est['confidence']} estimate: "
                      f"{round(est['low']['score'])}–{round(est['high']['score'])} marks in {est['label']}). Real results will make this exact.")
            r.say("Colleges that fit your level:")
            for c in cols:
                val = f"your {c['metric']} {_n(c['your_value'])} vs last-year close {_n(c['closing_last_round'])}" if c["your_value"] is not None else (
                    "holistic admission" if c["chance"] == "holistic" else f"last-year close {_n(c['closing_last_round'])} — add your {c['exam_id']} {c['metric']}")
                r.say(f"• {c['college']} — {c['course']} ({c['route']}): *{c['chance']}* · {val}{' · over budget' if c['over_budget'] else ''}")
            r.say(tr("no_guarantee", lang))
            if any(c["data_is_sample"] for c in cols):
                r.say("⚠️ Some cut-offs shown are sample data until the data team loads the official result files.")
            r.quick = ["Build my JoSAA choice list", "Scholarships for me"]
            return
        if intent == "calendar":
            ids = u["exams"] or None
            out = r.use("get_calendar", sid, exam_ids=ids)
            ev = out["events"]
            if not ev:
                r.say("No upcoming dates for those exams in Kite's database." + (f" Official site: {_official(ids[0])}" if ids else ""))
                return
            r.say(("Upcoming dates for " + ", ".join(_exam_name(i) for i in ids) + ":") if ids else "Upcoming dates for your exams:")
            r.say(*[_date_line(e, lang) for e in ev[:10]])
            if not ids and not db.q1("SELECT 1 AS x FROM student_exams WHERE student_id=?", (sid,)):
                r.say("Tip: add your exams ('Add JEE Main') and I'll remind you before each date.")
            return
        if intent is None and u["facts"] and not st.get("pending"):
            r.say("Got it 👍 Want me to show colleges that fit, or update your eligibility check?")
            r.quick = ["Colleges for me", "Which exams am I eligible for?"]
            r.compose = False
            return
        if intent in ("eligibility", "route_plan") or intent is None:
            miss = _missing_profile(s)
            if miss and not u["exams"]:
                st["pending"] = {"type": "profile"}
                r.say("To plan properly I need " + " and ".join(miss[:2]) + ".")
                r.compose = False
                return
            if intent == "route_plan":
                out = r.use("route_plan", sid)
                r.say(f"🗺️ Your route to college (joining {out['admission_year']}):")
                elig = [e for e in out["eligibility"] if e["matches_goals"] and e["status"] != "not_eligible"]
                r.say("Exams to target: " + (", ".join(e["name"] for e in elig) or "none yet — tell me your goals"))
                r.say("Key milestones:")
                r.say(*[f"• {m['when']}: {m['title']}" for m in out["milestones"]])
                nxt = [e for e in out["events"] if (e["end_date"] or e["date"]) >= dt.date.today().isoformat()][:5]
                if nxt:
                    r.say("Next dates:", *[_date_line(e, lang) for e in nxt])
                r.quick = QUICK["after_plan"]
                return
            out = r.use("check_eligibility", sid, exam_ids=u["exams"] or None)
            res = out["results"] if u["exams"] else [x for x in out["results"] if x["matches_goals"]]
            r.sources = [src for x in res for src in x["sources"]]
            r.say("Eligibility check (rules from official bulletins):")
            icon = {"eligible": "✅", "eligible_with_conditions": "🟡", "likely": "🟢", "unknown": "❔", "not_eligible": "❌"}
            for x in res[:10]:
                why = "; ".join(x["reasons"][:2])
                r.say(f"{icon.get(x['status'], '•')} {x['name']}: {x['status'].replace('_', ' ')}" + (f" — {why}" if why else ""))
            if any(x["status"] == "likely" for x in res):
                r.say("🟢 'likely' = fine so far; final check needs your Class 12 marks.")
            r.quick = QUICK["after_plan"]


class Forms:
    name = "forms"

    def _guide(self, r, sid, eid):
        return r.use("get_form_guide", sid, exam_id=eid)

    def show_step(self, r, g, idx, lang):
        steps = g["steps"]
        s = steps[idx]
        r.say(f"📝 {g['exam']} — step {s['step']} of {len(steps)}: *{s['title']}*")
        r.say("Fields: " + "; ".join(s["fields"]))
        if s.get("student_must_do_themselves"):
            r.say("👤 You must do this step yourself (OTP / captcha / payment / declaration). Kite never asks for passwords or OTPs.")
        r.say(*[f"💡 {t}" for t in s.get("tips", [])[:3]])
        r.say("Reply *next* when done." if idx < len(steps) - 1 else "That's the last step — reply *submitted* with your application number and I'll track it.")

    def handle(self, s, u, st, r, lang):
        sid, intent = s["id"], u["intent"]
        mode = st.get("mode") == "form"
        if intent == "documents":
            out = r.use("document_checklist", sid)
            r.say("📂 Your document checklist:")
            for d in out["checklist"]:
                mark = "✅" if d["uploaded"] and not d["issues"] else ("⚠️" if d["uploaded"] else "⬜")
                r.say(f"{mark} {d['label']}" + (f" — {d['issues'][0]}" if d["issues"] else ""))
            if u["exams"]:
                g = self._guide(r, sid, u["exams"][0])
                spec = (g.get("photo_spec") or {})
                if spec:
                    p, sg = spec.get("photo", {}), spec.get("signature", {})
                    r.say(f"{_exam_name(u['exams'][0])} uploads: photo {p.get('min_kb')}–{p.get('max_kb')} KB JPG, signature {sg.get('min_kb')}–{sg.get('max_kb')} KB JPG.")
            r.say("Upload in the Apply tab — Kite checks size, format, name/DOB match and expiry, and can resize photos to each portal's rules.")
            return
        if intent == "autofill":
            eid = (u["exams"] or [st.get("exam")])[0]
            if not eid:
                r.say("Which portal? Autofill is ready for JEE Main, NEET UG, CUET UG and MHT-CET.")
                return
            out = r.use("prepare_autofill", sid, portal_id=eid)
            if out.get("error"):
                r.say(out["error"])
                return
            r.say(f"🧩 Autofill ready for {out['portal']}: {len(out['fields'])} fields from your profile.")
            if out["missing_in_profile"]:
                r.say("Missing in your profile: " + ", ".join(out["missing_in_profile"]))
            r.say("Open the portal with the Kite Chrome extension, press 'Fill from Kite', and check every field. " + out["rules"])
            return
        if intent == "applications" and not re.search(r"submitted", u["text"], re.I):
            out = r.use("list_applications", sid)
            if not out["applications"]:
                r.say("No applications tracked yet. Add an exam ('Add CUET') and I'll track it.")
            for a in out["applications"]:
                r.say(f"• {a['target']}: {a['status']}" + (f" · next deadline {a['next_deadline']}" if a["next_deadline"] else "") +
                      (f" · no. {a['application_no']}" if a["application_no"] else ""))
            return
        if re.search(r"\bsubmitted\b", u["text"], re.I) and (st.get("exam") or u["exams"]):
            eid = (u["exams"] or [st.get("exam")])[0]
            appno = re.search(r"\b([A-Z0-9]{6,})\b", u["text"])
            r.use("update_application", sid, target=eid, status="submitted", application_no=appno.group(1) if appno else None)
            r.say(f"🎉 Marked {_exam_name(eid)} as submitted" + (f" (application no. {appno.group(1)})" if appno else "") +
                  ". Upload the confirmation page to your vault. I'll remind you about the correction window and admit card.")
            st.pop("mode", None)
            return
        if mode and intent in ("form_next", None):
            g = self._guide(r, sid, st["exam"])
            m = re.match(r"^(?:step )?(\d+)$", u["text"].strip().lower())
            idx = int(m.group(1)) - 1 if m else st.get("step", 0) + 1
            if idx >= len(g["steps"]):
                r.say("You've reached the end of the form. Reply *submitted <application number>* once you've submitted.")
                return
            st["step"] = max(0, idx)
            self.show_step(r, g, st["step"], lang)
            r.compose = False
            r.quick = QUICK["form"]
            return
        eid = (u["exams"] or [st.get("exam")])[0]
        if not eid:
            st["pending"] = {"type": "form_exam"}
            r.say("Which exam's form? (JEE Main, NEET UG, CUET UG, MHT-CET, …)")
            return
        g = self._guide(r, sid, eid)
        if g.get("error"):
            r.say(g["error"], f"Official site: {g.get('official_url')}")
            return
        st.update({"mode": "form", "exam": eid, "step": 0})
        r.use("update_application", sid, target=eid, status="form_started")
        r.say(f"Let's fill the {g['exam']} form together, one step at a time ({len(g['steps'])} steps). Portal: {g['portal_url']}")
        r.say("⚠️ Most common mistakes: " + "; ".join(g["common_mistakes"][:3]) + ".")
        if g.get("is_sample"):
            r.say("(Guide based on the 2026 form; the data team updates it when the 2027 form opens.)")
        self.show_step(r, g, 0, lang)
        r.compose = False
        r.quick = QUICK["form"]


class Counselling:
    name = "counselling"

    def handle(self, s, u, st, r, lang):
        sid = s["id"]
        if u["intent"] == "freeze_float":
            out = r.use("search_notices", sid, query="freeze float slide seat allotted", exam_id="jee-advanced")
            if out["results"]:
                r.say(out["results"][0]["body"])
            else:
                r.say(tr("not_sure", lang), "https://josaa.nic.in")
            return
        if u["intent"] == "expert" or re.search(r"send (my )?list|review (my )?list|counsell?or", u["text"], re.I):
            cl = db.q1("SELECT id FROM choice_lists WHERE student_id=? ORDER BY id DESC LIMIT 1", (sid,))
            out = r.use("hand_to_expert", sid, reason="choice_list_review", summary=u["text"][:400], choice_list_id=cl["id"] if cl else None)
            r.say(f"👩‍🏫 Sent to a Kite counsellor (ticket #{out['ticket_id']}). {out['message']}")
            return
        route = (u["routes"] or [None])[0]
        if not route and u["exams"]:
            route = {"jee-main": "JoSAA", "jee-advanced": "JoSAA", "neet-ug": "MCC", "cuet-ug": "CSAS", "mht-cet": "MHT-CET CAP", "clat": "CLAT"}.get(u["exams"][0])
        if not route:
            st["pending"] = {"type": "route"}
            r.say("Which counselling? JoSAA (IITs/NITs), MCC (medical), CSAS (Delhi University), MHT-CET CAP (Maharashtra) or CLAT (NLUs)?")
            return
        prefs = {k: v for k, v in {"cities": u["cities"], "branches": u["branches"]}.items() if v}
        if u["money"]:
            prefs["max_fee"] = u["money"] / 1e5
        out = r.use("model_counselling", sid, route=route, preferences=prefs)
        items = out["items"]
        if not items:
            r.say(f"I couldn't build a {route} list yet — add your rank/percentile/score (e.g. 'My JEE Main rank is 15000').")
            return
        r.say(f"🎯 Draft {route} choice list ({len(items)} options, in order):")
        for it in items[:15]:
            r.say(f"{it['order']}. {it['college']} — {it['course']} [{it['chance']}]")
        r.say(*[f"⚠️ {w}" for w in out["warnings"]])
        sim = out.get("simulation", {}).get("rounds", [])
        if sim:
            r.say("Round-by-round (replaying last year's closing ranks):")
            r.say(*[f"R{x['round']}: {x['allotted'] or 'no seat likely'} → {x['advice']}" for x in sim])
        r.say(out["rules"], out["disclaimer"])
        r.quick = QUICK["counselling"]



class Explorer:
    name = "explorer"

    def handle(self, s, u, st, r, lang):
        stream = s.get("stream")
        m = re.search(r"\b(pcmb|pcm|pcb|commerce|arts|humanities|science)\b", u["text"].lower())
        if m:
            stream = {"arts": "Humanities", "humanities": "Humanities", "commerce": "Commerce", "science": "PCM"}.get(m.group(1), m.group(1).upper())
        if not stream:
            st["pending"] = {"type": "profile"}
            r.say("Which stream are you in? PCM, PCB, PCMB, Commerce or Humanities — I'll show every option after 12th that's open to you.")
            r.compose = False
            return
        out = r.use("explore_options", s["id"], stream=stream)
        opts = out["options"]
        by_field = {}
        for o in opts:
            by_field.setdefault(o["field"], []).append(o)
        r.say(f"🧭 {len(opts)} paths after 12th open to {catalog.STREAMS.get(stream, stream)}:")
        for field, items in list(by_field.items())[:10]:
            r.say(f"*{field}*: " + "; ".join(i["name"].split(" (")[0] for i in items[:4]))
        top = [o for o in opts if o["match"] > 0][:3]
        if top:
            r.say("Best fit for your interests: " + ", ".join(t["name"] for t in top) + ".")
        else:
            r.say("Take the 1-minute discovery quiz in the Explore tab and I'll rank these for you.")
        r.say("Open Explore to compare paths, see the entrance exams and shortlist the ones you like.")
        r.quick = ["Take the discovery quiz", "Which exams am I eligible for?", "Track my mock score"]


class Prep:
    name = "prep"

    def handle(self, s, u, st, r, lang):
        sid = s["id"]
        eid = (u["exams"] or [None])[0]
        if not eid:
            mine = [x["exam_id"] for x in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))]
            eid = next((x for x in mine if x in prep.SYLLABUS), None)
        if u["intent"] == "mock_log":
            m = re.search(r"(\d+(?:\.\d+)?)\s*(?:/|out of)\s*(\d+)", u["text"])
            if not (m and eid):
                r.say("Tell me like this: 'JEE Main mock 182/300' (add subject scores like 'physics 60/100' if you have them).")
                return
            subj = {k.title(): [float(a), float(b)] for k, a, b in re.findall(r"(physics|chemistry|maths|mathematics|biology|english|reasoning|gk|quant|verbal)\s*(\d+)\s*/\s*(\d+)", u["text"].lower())}
            out = r.use("log_mock", sid, exam_id=eid, score=float(m.group(1)), max_score=float(m.group(2)), subject_scores=subj)
            r.say(f"📈 Logged: {_exam_name(eid)} mock {m.group(1)}/{m.group(2)} ({out['latest_percent']}%). Best so far {out['best_percent']}%."
                  + (f" Trend: {out['trend']}." if out["trend"] else ""))
            r.say(out["advice"])
            from .. import calibre
            e = calibre.estimate(db.q1("SELECT * FROM students WHERE id=?", (sid,)), eid)
            if e.get("basis") == "mocks":
                mid = e["mid"]
                where = (f"{mid['percentile']} percentile" if mid.get("percentile") is not None else "") + (
                    f"{', ' if mid.get('percentile') is not None else ''}AIR ~{mid['rank']:,}" if mid.get("rank") else "")
                r.say(f"🎯 Your level ({e['confidence']} estimate from {e['n']} mock{'s' if e['n'] > 1 else ''}): about {where}. "
                      "Ask 'colleges for me' to see the ones that fit.")
            r.compose = False
            return
        if not eid or eid not in prep.SYLLABUS:
            r.say("Which exam are you preparing for? I can show its syllabus and official resources, log mock scores, and track study sessions.")
            st["pending"] = {"type": "prep_exam"}
            return
        if re.search(r"syllabus", u["text"], re.I):
            syl = prep.syllabus(eid)
            r.say(f"📚 {_exam_name(eid)} syllabus outline:")
            for subj, topics in syl["subjects"].items():
                r.say(f"*{subj}*: " + "; ".join(topics))
            r.say(syl["note"], *[f"• {n}: {u_}" for n, u_ in syl["resources"]])
            return
        r.say("Personalized week-by-week study plans aren't available right now. You can still review the syllabus and official resources, log mock scores, and track focused study sessions.")
        r.compose = False


class QA:
    name = "qa"

    def handle(self, s, u, st, r, lang):
        sid = s["id"]
        eid = (u["exams"] or [None])[0]
        out = r.use("search_notices", sid, query=u["text"], exam_id=eid)
        if out["results"]:
            n = out["results"][0]
            r.say(f"From the official notice “{n['title']}”:", n["body"], f"Source: {n['url']}")
            return
        if eid:
            g = db.q1("SELECT eligibility_summary, fee FROM exams WHERE id=?", (eid,))
            if g and re.search(r"eligib|criteria|fee|age|attempt|subject", u["text"], re.I):
                r.use("check_eligibility", sid, exam_ids=[eid])
                r.say(f"{_exam_name(eid)}: {g['eligibility_summary']}", f"Fee: {g['fee']}", f"Source: {_official(eid)}")
                return
        r.say(tr("not_sure", lang), _official(eid) if eid else "the exam's official website (I can share it if you tell me the exam).")
        from .. import experts
        if experts.live():
            r.say("You can also ask a Kite counsellor: they reply in Kite, or call you if you prefer.")
            r.quick = ["Talk to an expert"]
        r.compose = False


class Expert:
    name = "expert"

    def handle(self, s, u, st, r, lang):
        from .. import experts
        if not experts.live():
            r.say("🙋 Talking to a Kite counsellor is coming soon. Until then I'll help as far as I can, and for big decisions please also talk to your "
                  "parents, a school teacher or the official helpline of the counselling body.")
            r.compose = False
            return
        reason = st.get("expert_reason", "student_request")
        topic = {"money_decision": "money"}.get(reason) or next((k for k, w in (("choice_list", "choice"), ("seat", "seat"), ("documents", "certificate"),
                                                                                ("money", "fee"), ("stream", "stream"), ("wellbeing", "stress"), ("forms", "form"))
                                                                  if w in u["text"].lower()), "other")
        if re.fullmatch(r"\s*(talk to (an )?expert|connect me to a counsell?or|expert)\s*[.!?]?\s*", u["text"], re.I):
            r.say("🙋 Sure. Open **Talk to an expert** (next to Ask Kite) to pick a topic and how the counsellor should reach you: here in Kite, a phone call or WhatsApp.",
                  experts.SLA)
            r.quick = ["What can a counsellor help with?"]
        else:
            tid = experts.create(s, topic, u["text"])
            r.tools.append("expert_request")
            r.say(f"👩‍🏫 I've passed this to a Kite counsellor (request #{tid}). {experts.SLA} Their reply appears in Talk to an expert, and on WhatsApp if you've added your number.")
        r.compose = False


SPECIALISTS = {a.name: a for a in (Planner(), Explorer(), Prep(), Forms(), Counselling(), QA(), Expert())}

INTENT_TO_AGENT = {
    "eligibility": "planner", "route_plan": "planner", "colleges": "planner", "calendar": "planner", "add_exam": "planner",
    "set_reminder": "planner", "scholarships": "planner",
    "form_guide": "forms", "form_next": "forms", "documents": "forms", "autofill": "forms", "applications": "forms",
    "counselling": "counselling", "freeze_float": "counselling",
    "essay": "explorer", "essay_write_request": "explorer", "interview": "explorer", "long_text": "explorer",
    "expert": "expert", "options": "explorer", "prep": "prep", "mock_log": "prep",
}


# ---------------- orchestrator ----------------

def orchestrate(s, u, st):
    """Choose the specialist. Ongoing form dialogues keep their agent unless the student switches topic."""
    intent = u["intent"]
    strong_switch = intent and intent not in ("form_next", "long_text", "thanks", None) and u["scores"].get(intent, 0) >= 1
    if st.get("mode") == "form" and (intent in ("form_next", None) or re.search(r"\bsubmitted\b", u["text"], re.I)):
        return "forms"
    if intent is None and u["facts"]:
        return "planner"
    if intent in INTENT_TO_AGENT:
        return INTENT_TO_AGENT[intent]
    if u["exams"]:
        return "qa"
    return "planner" if intent is None and u["facts"] else "qa"


def _resolve_pending(s, u, st):
    """Answers to a question the agent asked last turn."""
    p = st.pop("pending", None)
    if not p:
        return
    if p["type"] == "reminder_date" and u["date"]:
        u["intent"] = "set_reminder"
        u["text"] = p["text"] + " " + u["text"]
    elif p["type"] == "form_exam" and u["exams"]:
        u["intent"] = "form_guide"
    elif p["type"] == "route" and (u["routes"] or u["exams"]):
        u["intent"] = "counselling"
    elif p["type"] == "prep_exam" and u["exams"]:
        u["intent"] = "prep"
    elif p["type"] == "profile" and u["intent"] is None:
        u["intent"] = "eligibility"


SIMPLE_PROFILE_ANSWERS = [
    (r"^\s*(11|12)(th)?\s*$", "class_level", lambda m: int(m.group(1))),
    (r"^\s*(pcmb|pcm|pcb|commerce|humanities|arts)\s*$", "stream",
     lambda m: {"arts": "Humanities", "commerce": "Commerce", "humanities": "Humanities"}.get(m.group(1).lower(), m.group(1).upper())),
    (r"^\s*(gen|general|open|ews|obc|obc-ncl|sc|st)\s*$", "category",
     lambda m: {"gen": "GEN", "general": "GEN", "open": "GEN", "obc": "OBC-NCL"}.get(m.group(1).lower(), m.group(1).upper())),
]


def respond(student_id, text, channel="web"):
    s = tools.get_student(student_id)
    lang = s.get("language") or "en"
    u = nlu.understand(text)
    if u["language"] and u["language"] != lang:
        lang = u["language"]  # reply in the language the student wrote in
    st = get_state(student_id)
    db.ex("INSERT INTO messages(student_id, channel, role, content) VALUES (?,?,?,?)", (student_id, channel, "user", text))
    consent = s["consent_status"] == "granted"
    saved = []

    # Short answers to the agent's profile questions, and facts stated in any message.
    facts = dict(u["facts"])
    for pat, field, fn in SIMPLE_PROFILE_ANSWERS:
        m = re.match(pat, text, re.I)
        if m and st.get("pending", {}).get("type") == "profile":
            facts[field] = fn(m)
    for st_name in nlu.STATES:
        if st.get("pending", {}).get("type") == "profile" and text.strip().lower() == st_name.lower():
            facts["domicile_state"] = st_name
    if u["goals"] and st.get("pending", {}).get("type") == "profile" and "goals" not in facts:
        facts["goals"] = u["goals"]
    if facts and consent:
        saved = tools.update_profile_fields(student_id, facts)
        s = tools.get_student(student_id)

    _resolve_pending(s, u, st)
    agent = orchestrate(s, u, st)
    r = Reply(agent)

    # Guardrails before any specialist runs.
    if u["intent"] == "stop":
        db.ex("UPDATE students SET whatsapp_opt_in=0 WHERE id=?", (student_id,))
        r.say("You won't get WhatsApp messages from Kite any more. Send START to turn them back on.")
        r.compose = False
    elif u["intent"] == "greet":
        r.say(tr("greet", lang, name=(" " + s["name"].split()[0]) if s.get("name") else ""))
        r.quick = QUICK["start"]
        r.compose = False
    elif u["intent"] == "help":
        r.say("I'm your career and college-entry guide. I can:",
              "🧭 help you discover career paths and compare courses", "🏛️ find colleges and their documented entry routes",
              "📝 help you prepare application forms", "📂 check application documents", "💰 find scholarships and compare costs")
        r.quick = QUICK["start"]
        r.compose = False
    elif any(exam in catalog.EXCLUDED_EXAMS for exam in u["exams"]):
        r.say("Kite now focuses on career paths and college entry routes beyond these exams. I can help you explore other courses, colleges and their official admission requirements.")
        r.quick = QUICK["start"]
        r.compose = False
    elif u["intent"] in ("essay", "essay_write_request", "interview", "long_text"):
        st.pop("mode", None)
        r.say("Essay feedback and mock interviews are no longer part of Kite. I can still help you explore careers, compare courses and find colleges' official admission requirements.")
        r.quick = QUICK["start"]
        r.compose = False
    elif u["intent"] == "thanks":
        r.say("Happy to help! 🪁")
        r.compose = False
    elif u["intent"] == "payments":
        if not payments.enabled():
            r.say("Kite is completely free right now: every feature, for every student. 🪁")
        else:
            r.say("Kite plans: Free (career and course exploration, colleges, Ask Kite) · Pro ₹1,499 (documents, form autofill) · "
                  "Counselling Pro ₹4,999 (choice lists + human counsellor review). Upgrade in the Plans tab.")
        r.compose = False
    elif u["intent"] in ("autopilot", "scores") and consent:
        from . import autopilot
        out = autopilot.run(student_id, act=u["intent"] == "autopilot")
        sc = out["scores"]
        if u["intent"] == "autopilot":
            r.say("🧭 Autopilot checked your whole journey.")
            for d in out["done"]:
                r.say(f"✅ {d['title']}: {d['why']}")
            for t in out["todo"][:3]:
                r.say(f"👉 {t['title']}: {t['why']}")
            for e in out["upcoming"][:2]:
                r.say(f"📅 {e['title']} in {e['in_days']} days" + ("" if e["confirmed"] else f" ({tr('expected', lang)})"))
                r.sources.append(e["source_url"])
            if not out["done"] and not out["todo"]:
                r.say("Everything's on track. I'll keep checking every day.")
        from .. import flow as _flow
        reached = set(_flow.compute(tools.get_student(student_id))["reached"]) if (s.get("class_level") or 12) > 10 else set()
        if sc.get("prep") and "prep" in reached:
            r.say(f"📈 Prep level: {sc['prep']['score']}/100 ({sc['prep']['band']}). Biggest gain: {sc['prep']['tip']['text']}.")
        r.say(f"🗺️ Journey readiness: {sc['readiness']['score']}/100 ({sc['readiness']['band']}). Next: {sc['readiness']['tip']['text']}.")
        r.quick = ["Run Autopilot", "Colleges for me", "Track my mock score"]
        r.compose = False
    elif u["intent"] == "profile":
        p = tools.public_profile(s)
        r.say("Here's what Kite has saved: " + ", ".join(f"{k}: {v}" for k, v in p.items()
                                                       if v not in (None, "", [], {}) and k in ("name", "class_level", "stream", "board", "category", "domicile_state", "goals", "marks_10", "marks_12", "scores", "language", "plan")))
        r.compose = False
    elif u["money"] > MONEY_THRESHOLD and re.search(r"\b(pay|loan|deposit|donat|agent|should i|capitation|management quota)", text, re.I) \
            or re.search(r"\b(donation|capitation|management quota|seat (agent|broker))\b", text, re.I):
        st["expert_reason"] = "money_decision"
        r.say("This involves a big money decision, so a human Kite counsellor should look at it with you and your parents. "
              "Never pay agents who promise seats — official seats are only allotted through official counselling.")
        SPECIALISTS["expert"].handle(s, u, st, r, lang)
    elif not consent and agent in ("planner", "forms", "counselling", "prep") and u["intent"] not in ("calendar",):
        r.say(tr("consent_pending", lang))
        if u["exams"]:
            SPECIALISTS["qa"].handle(s, u, st, r, lang)
        r.compose = False
    elif agent in ("counselling",) and not payments.plan_allows(s, agent):
        need = "Counselling Pro (₹4,999)" if agent == "counselling" else "Pro (₹1,499)"
        r.say(f"That's part of Kite {need}. Upgrade in the Plans tab — or ask me free things like dates, eligibility and form steps.")
        r.compose = False
    else:
        SPECIALISTS[agent].handle(s, u, st, r, lang)

    if saved:
        r.lines.insert(0, "Saved to your profile: " + ", ".join(saved) + ".")
    draft = r.text() or "Tell me a bit more — e.g. 'What careers could fit me?', 'What can I study after 12th?', 'Find colleges for design.'"
    sources = _dedupe(r.sources)
    reply, phrased = compose(s, u, r, draft, sources, lang)
    reply = _output_guards(reply, sources, check_dates=any(k in r.facts for k in ("get_calendar", "route_plan")))
    set_state(student_id, st)
    db.ex("INSERT INTO messages(student_id, channel, role, content, sources) VALUES (?,?,?,?,?)",
          (student_id, channel, "assistant", reply,
           json.dumps({"agent": agent, "intent": u["intent"], "sources": sources, "tools": r.tools, "llm": phrased})))
    return {"reply": reply, "agent": agent, "intent": u["intent"], "sources": sources, "tools_used": r.tools,
            "quick_replies": r.quick, "llm": phrased, "saved": saved}


# ---------------- LLM phrasing (optional) with fact check ----------------

COMPOSE_RULES = """You rewrite a draft reply from Kite, an admissions assistant for Indian students, so it reads warm, clear and short (WhatsApp style: short lines, bullets).
Rules you must follow:
- Use ONLY facts in the DRAFT and FACTS. Do not add any date, number, fee, rank, rule, college or link that is not in them.
- Keep every date exactly as written, and keep words like "expected, not yet confirmed".
- Keep every URL from the draft.
- Never promise or guarantee a seat or result. Never write essays for the student.
- Reply in {lang}. Keep it under 180 words unless the draft is a list that needs more.
- Output only the reply text."""


LANG_NAMES = {"en": "English", "hi": "Hindi (Devanagari)", "mr": "Marathi (Devanagari)"}
DATE_RE = re.compile(r"\b(\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4}|\d{4}-\d{2}-\d{2})\b")
NUM_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])")


def _grounded(out, draft, facts_json):
    """Reject LLM text that adds dates/numbers/links not present in the draft or facts."""
    pool = draft + " " + facts_json
    for d in DATE_RE.findall(out):
        if d not in pool:
            return False
    for n in NUM_RE.findall(out):
        if len(n.replace(",", "")) >= 2 and n not in pool and n.replace(",", "") not in pool:
            return False
    for url in re.findall(r"https?://[^\s)\]]+", out):
        if url.rstrip(".,") not in pool:
            return False
    for url in re.findall(r"https?://[^\s)\]]+", draft):
        if url.rstrip(".,") not in out:
            return False
    return True


def compose(s, u, r, draft, sources, lang):
    langname = LANG_NAMES.get(lang, "English")
    if not r.compose or not llm.available() or len(draft) < 40:
        return draft, False
    facts_json = json.dumps(r.facts, default=str, ensure_ascii=False)[:30000]
    model = llm.strong_model() if r.agent == "counselling" else llm.fast_model()
    out = llm.generate(COMPOSE_RULES.format(lang=langname),
                       f"Student's message: {u['text']}\n\nDRAFT:\n{draft}\n\nFACTS (JSON from Kite's verified database):\n{facts_json}",
                       model=model)
    if out and _grounded(out, draft, facts_json):
        return out, True
    if out:
        db.audit("llm", "rejected_ungrounded", {"draft": draft[:300], "out": out[:300]})
    return draft, False


GUARANTEE_RE = re.compile(r"\b(guarantee[ds]?|sure(-| )shot|100% (seat|admission)|definitely get)\b", re.I)


def _output_guards(reply, sources, check_dates=True):
    if GUARANTEE_RE.search(reply) and "never a guarantee" not in reply and "can't guarantee" not in reply:
        reply += "\n\n_Kite can't guarantee a seat or result — chances are estimates from last year's data._"
    if sources and "http" not in reply:
        reply += "\n\nSources: " + " · ".join(sources[:4])
    elif check_dates and DATE_RE.search(reply) and "http" not in reply:
        reply += "\n\nPlease confirm dates on the official exam website."
    return reply


def _dedupe(xs):
    seen, out = set(), []
    for x in xs:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out
