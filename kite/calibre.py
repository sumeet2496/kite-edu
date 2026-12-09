"""Where does this student stand? Kite never ranks colleges for a student it knows nothing about.

Evidence, strongest first:
  1. result      - the student's real score/rank/percentile (exact)
  2. mocks       - full-length mock tests they logged (the more mocks, the narrower the range)
  3. diagnostic  - Kite's 12-question basic test (very rough, wide range)
Without any of these, rank-based college matches stay hidden and the student is asked for a mock
score or the diagnostic.

Score -> percentile/rank curves are Kite's approximations of published marks-vs-rank analyses of
recent results. Real curves move every year, so estimates are always shown as ranges."""
import datetime as dt
import json
import math

from . import db

# exam -> model. points: (marks, value) sorted by marks; value is percentile or All-India rank.
MODELS = {
    "jee-main": {"max": 300, "out": "percentile", "pool": 1_475_000, "label": "JEE Main",
                 "points": [(0, 0), (20, 40), (30, 55), (40, 68), (50, 76), (60, 82), (80, 90), (100, 94), (120, 96.5),
                            (150, 98.4), (170, 99.0), (200, 99.6), (250, 99.95), (280, 99.995), (300, 100)]},
    "jee-advanced": {"max": 360, "out": "rank", "label": "JEE Advanced",
                     "points": [(60, 40000), (74, 30000), (80, 27000), (100, 19000), (120, 13000), (150, 7000), (180, 3500),
                                (200, 2200), (250, 500), (300, 40), (330, 1)]},
    "neet-ug": {"max": 720, "out": "rank", "label": "NEET UG",
                "points": [(100, 1_700_000), (144, 1_230_000), (200, 690_000), (250, 480_000), (300, 330_000), (350, 220_000),
                           (400, 140_000), (450, 85_000), (500, 45_000), (550, 22_000), (600, 7_000), (650, 300), (686, 1)]},
    "mht-cet": {"max": 200, "out": "percentile", "label": "MHT-CET",
                "points": [(0, 0), (40, 25), (60, 60), (80, 80), (100, 91), (120, 96), (140, 98.3), (150, 99.0), (160, 99.5),
                           (180, 99.9), (200, 100)]},
    "clat": {"max": 120, "out": "rank", "label": "CLAT",
             "points": [(30, 45000), (40, 32000), (50, 20000), (60, 11500), (65, 8000), (70, 5000), (75, 3000), (80, 1800),
                        (85, 900), (90, 400), (95, 150), (100, 50), (110, 1)]},
}
# category rank ~= CRL x share (JoSAA cut-offs are category ranks). Rough; ranges are widened for it.
CAT_SHARE = {"GEN": 1.0, "EWS": 0.13, "OBC-NCL": 0.32, "SC": 0.09, "ST": 0.035}
CATEGORY_RANK_EXAMS = {"jee-main", "jee-advanced"}
FULL_MOCK_SHARE = 0.6           # a mock counts as "full" if its max is >= 60% of the real paper
METHOD_NOTE = ("Kite estimate from published marks-vs-rank analyses of recent results. Real cut-offs and curves "
               "change every year, so treat this as a range, not a promise.")


def _interp(points, x):
    """Piecewise interpolation; ranks interpolate on a log scale."""
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / (x1 - x0) if x1 != x0 else 0
            if y0 > 1000 or y1 > 1000:  # rank-like: log scale
                return math.exp(math.log(max(y0, 1)) + t * (math.log(max(y1, 1)) - math.log(max(y0, 1))))
            return y0 + t * (y1 - y0)
    return points[-1][1]


def from_marks(exam_id, marks, category="GEN"):
    m = MODELS[exam_id]
    v = _interp(m["points"], max(0, min(marks, m["max"])))
    out = {"score": round(marks, 1)}
    if m["out"] == "percentile":
        out["percentile"] = round(min(v, 99.999), 3)
        if m.get("pool"):
            out["rank"] = max(1, round((100 - v) / 100 * m["pool"]))
    else:
        out["rank"] = max(1, round(v))
    if exam_id in CATEGORY_RANK_EXAMS and out.get("rank") and category in CAT_SHARE and category != "GEN":
        out["category_rank"] = max(1, round(out["rank"] * CAT_SHARE[category]))
    return out


# ---------------- diagnostic test ----------------
# (subject, difficulty 1-3, question, options, correct index). Answers are standard results, checked by hand.
DIAG = {
    "jee": [
        ("Maths", 1, "The minimum value of f(x) = x² − 4x + 3 is", ["−1", "0", "3", "−4"], 0),
        ("Maths", 2, "∫₀^π sin x dx =", ["0", "1", "2", "π"], 2),
        ("Maths", 2, "Number of distinct arrangements of the letters of LEVEL", ["120", "60", "30", "20"], 2),
        ("Maths", 3, "lim (x→0) (1 − cos x) / x² =", ["0", "1/2", "1", "2"], 1),
        ("Physics", 1, "A ball is dropped from rest (g = 10 m/s²). Distance fallen in the first 2 s", ["10 m", "20 m", "40 m", "5 m"], 1),
        ("Physics", 2, "6 Ω and 3 Ω resistors in parallel have an equivalent resistance of", ["9 Ω", "4.5 Ω", "2 Ω", "18 Ω"], 2),
        ("Physics", 2, "Maximum horizontal range of a projectile launched at 20 m/s (g = 10 m/s²)", ["20 m", "40 m", "80 m", "10 m"], 1),
        ("Physics", 3, "A wire is stretched to double its length (volume unchanged). Its resistance becomes", ["2×", "4×", "½×", "unchanged"], 1),
        ("Chemistry", 1, "Moles in 22 g of CO₂ (M = 44 g/mol)", ["0.25", "0.5", "1", "2"], 1),
        ("Chemistry", 2, "Hybridisation of carbon in ethyne (C₂H₂)", ["sp", "sp²", "sp³", "dsp²"], 0),
        ("Chemistry", 2, "pH of 0.001 M HCl", ["1", "2", "3", "11"], 2),
        ("Chemistry", 3, "Unpaired electrons in a free Fe³⁺ ion", ["3", "4", "5", "6"], 2),
    ],
    "neet": [
        ("Biology", 1, "The organelle known as the powerhouse of the cell", ["Ribosome", "Mitochondrion", "Golgi body", "Lysosome"], 1),
        ("Biology", 1, "Number of chromosomes in a human gamete", ["46", "23", "22", "44"], 1),
        ("Biology", 2, "Light reactions of photosynthesis take place in the", ["Stroma", "Thylakoid membrane", "Cytoplasm", "Outer chloroplast membrane"], 1),
        ("Biology", 2, "Insulin is secreted by", ["α-cells of islets", "β-cells of islets", "Adrenal cortex", "Thyroid"], 1),
        ("Biology", 2, "A cross Tt × tt gives tall : dwarf offspring in the ratio", ["3:1", "1:1", "1:2:1", "all tall"], 1),
        ("Biology", 3, "The enzyme that unwinds the DNA double helix during replication", ["Ligase", "Primase", "Helicase", "DNA polymerase I"], 2),
        ("Biology", 3, "Blood group with no A or B antigens on red cells", ["A", "B", "AB", "O"], 3),
        ("Chemistry", 1, "Moles in 22 g of CO₂ (M = 44 g/mol)", ["0.25", "0.5", "1", "2"], 1),
        ("Chemistry", 2, "pH of 0.001 M HCl", ["1", "2", "3", "11"], 2),
        ("Physics", 1, "SI unit of power", ["Joule", "Watt", "Newton", "Pascal"], 1),
        ("Physics", 2, "Focal length of a concave mirror with radius of curvature 20 cm", ["40 cm", "20 cm", "10 cm", "5 cm"], 2),
        ("Physics", 2, "6 Ω and 3 Ω resistors in parallel have an equivalent resistance of", ["9 Ω", "4.5 Ω", "2 Ω", "18 Ω"], 2),
    ],
    "clat": [
        ("Legal", 1, "Principle: a person who causes harm through negligence is liable. A drives carefully within the limit; a child suddenly runs out and A cannot stop. Is A liable?",
         ["Yes, A hit the child", "No, A was not negligent", "Yes, drivers are always liable", "Only if A was speeding"], 1),
        ("Legal", 2, "An offer must be accepted unconditionally. B offers a bike for ₹20,000; C replies 'I accept at ₹18,000'. Is there a contract?",
         ["Yes, at ₹18,000", "Yes, at ₹20,000", "No, C made a counter-offer", "Yes, at ₹19,000"], 2),
        ("Legal", 3, "Consent obtained by fraud is not free consent. X buys land after being falsely told it has a well. The contract is",
         ["Void from the start", "Voidable at X's option", "Valid and binding", "Illegal"], 1),
        ("Logic", 2, "All roses are flowers. Some flowers fade quickly. Therefore some roses fade quickly. This conclusion",
         ["Definitely follows", "Does not necessarily follow", "Is definitely false", "Follows only for red roses"], 1),
        ("Logic", 1, "Next in the series: 2, 6, 12, 20, 30, ?", ["40", "42", "44", "36"], 1),
        ("Logic", 1, "Book : Author :: Statue : ?", ["Stone", "Museum", "Sculptor", "Painter"], 2),
        ("Logic", 2, "If CAT = 24 (C=3, A=1, T=20), then DOG =", ["24", "26", "27", "25"], 1),
        ("Logic", 2, "Every student who passed had studied. Ravi did not study. So", ["Ravi passed", "Ravi did not pass", "Cannot say", "Ravi studied later"], 1),
        ("Quant", 2, "A price rises 20% and then falls 20%. Net change", ["0%", "−4%", "+4%", "−2%"], 1),
        ("Quant", 1, "Walk 3 km north, then 4 km east. Straight-line distance from start", ["7 km", "5 km", "1 km", "12 km"], 1),
        ("English", 2, "Choose the word closest in meaning to 'ephemeral'", ["Lasting", "Short-lived", "Heavenly", "Essential"], 1),
        ("English", 3, "Pick the correct sentence", ["Neither of them are coming.", "Neither of them is coming.", "Neither of them were coming.", "Neither of them have come."], 1),
    ],
}
TRACK_EXAMS = {"jee": ["jee-main", "jee-advanced", "mht-cet"], "neet": ["neet-ug"], "clat": ["clat"]}
DIAG_EXAMS = {"jee-main", "mht-cet", "neet-ug", "clat"}  # exams the diagnostic may give a (rough) estimate for


def diagnostic_track(student):
    goals = db.jload(student.get("goals"), []) or []
    stream = student.get("stream") or ""
    if "medicine" in goals or stream == "PCB":
        return "neet"
    if "law" in goals or stream in ("Commerce", "Humanities"):
        return "clat"
    return "jee"


def diagnostic_questions(track):
    return [{"i": i, "subject": s, "q": q, "options": o} for i, (s, _, q, o, _) in enumerate(DIAG[track])]


def grade_diagnostic(student_id, track, answers):
    qs = DIAG[track]
    got = tot = 0
    by_subject = {}
    for i, (subj, w, *_rest, correct) in enumerate(qs):
        ok = i < len(answers) and answers[i] == correct
        tot += w
        got += w if ok else 0
        b = by_subject.setdefault(subj, [0, 0])
        b[0] += 1 if ok else 0
        b[1] += 1
    frac = got / tot if tot else 0
    db.ex("INSERT INTO diagnostics(student_id, track, score, max_score, answers, taken_on) VALUES (?,?,?,?,?,?)",
          (student_id, track, got, tot, json.dumps(answers), dt.date.today().isoformat()))
    return {"track": track, "weighted_score": got, "out_of": tot, "fraction": round(frac, 3),
            "correct": sum(1 for i, q in enumerate(qs) if i < len(answers) and answers[i] == q[-1]),
            "subjects": {k: f"{a}/{b}" for k, (a, b) in by_subject.items()},
            "review": [{"q": q, "your": (o[answers[i]] if i < len(answers) and answers[i] is not None and 0 <= answers[i] < len(o) else None),
                        "answer": o[c]} for i, (_s, _w, q, o, c) in enumerate(qs)]}


# ---------------- estimates ----------------

def _real(student, exam_id):
    s = (db.jload(student.get("scores"), {}) or {}).get(exam_id) or {}
    return {k: s[k] for k in ("score", "percentile", "rank", "category_rank") if s.get(k) is not None}


def estimate(student, exam_id):
    """{basis, confidence, low/mid/high (each a from_marks dict, low = pessimistic), n, note}"""
    if exam_id not in MODELS:
        real = _real(student, exam_id)
        return {"exam_id": exam_id, "basis": "result" if real else None, "result": real or None}
    m, cat = MODELS[exam_id], student.get("category") or "GEN"
    real = _real(student, exam_id)
    if real:
        return {"exam_id": exam_id, "label": m["label"], "basis": "result", "confidence": "exact", "result": real,
                "note": "Your real result."}
    mocks = db.q("SELECT score, max_score, taken_on FROM mock_tests WHERE student_id=? AND exam_id=? AND max_score>0 ORDER BY taken_on, id",
                 (student["id"], exam_id))
    full = [r for r in mocks if r["max_score"] >= FULL_MOCK_SHARE * m["max"]][-5:]
    if full:
        scaled = [r["score"] / r["max_score"] * m["max"] for r in full]
        wts = [1 + i for i in range(len(scaled))]  # recent mocks count more
        mid = sum(s * w for s, w in zip(scaled, wts)) / sum(wts)
        err = m["max"] * (0.03 + 0.10 / math.sqrt(len(scaled)))
        conf = "good" if len(scaled) >= 4 else ("fair" if len(scaled) >= 2 else "rough")
        note = f"From your last {len(scaled)} full mock{'s' if len(scaled) > 1 else ''}. Log more to narrow the range."
        basis = "mocks"
    else:
        d = None
        if exam_id in DIAG_EXAMS:  # a basic test can't say anything about JEE Advanced-level calibre
            d = db.q1("SELECT score, max_score FROM diagnostics WHERE student_id=? AND track=? ORDER BY id DESC LIMIT 1",
                      (student["id"], next((t for t, ex in TRACK_EXAMS.items() if exam_id in ex), "")))
        if not d:
            return {"exam_id": exam_id, "label": m["label"], "basis": None, "confidence": None,
                    "note": f"Log a full {m['label']} mock score or take Kite's 10-minute diagnostic to see colleges that fit you."}
        frac = d["score"] / d["max_score"] if d["max_score"] else 0
        # A basic test can't tell a 99.9 from a 97 percentile, so it tops out modestly (all correct ~ 45% of
        # the paper). Only real mocks can lift a student into IIT/AIIMS territory.
        mid = m["max"] * (0.05 + 0.40 * frac)
        err = m["max"] * 0.12
        conf, basis = "very rough", "diagnostic"
        note = "From Kite's basic diagnostic only. One full mock score will make this much more accurate."
    lo, hi = max(0, mid - err), min(m["max"], mid + err)
    return {"exam_id": exam_id, "label": m["label"], "basis": basis, "confidence": conf, "n": len(full) if basis == "mocks" else 1,
            "low": from_marks(exam_id, lo, cat), "mid": from_marks(exam_id, mid, cat), "high": from_marks(exam_id, hi, cat),
            "note": note, "method": METHOD_NOTE}


def value_for(student, exam_id, metric, crl=False):
    """(pessimistic, mid, optimistic, basis) in the course's metric, or None when Kite has no evidence.
    crl=True asks for the common-rank-list rank even for reserved categories (to compare with a GEN cut-off)."""
    e = estimate(student, exam_id)
    if not e.get("basis"):
        return None
    cat = "GEN" if crl else (student.get("category") or "GEN")
    key = {"rank": "category_rank" if (exam_id in CATEGORY_RANK_EXAMS and cat != "GEN") else "rank",
           "percentile": "percentile", "score": "score"}.get(metric)
    if not key:
        return None
    if e["basis"] == "result":
        v = e["result"].get(key) or (e["result"].get("rank") if key == "category_rank" else None)
        return (v, v, v, "result") if v is not None else None
    vals = [e[b].get(key) or (e[b].get("rank") if key == "category_rank" else None) for b in ("low", "mid", "high")]
    if any(v is None for v in vals):
        return None
    return (*vals, e["basis"])


def summary(student):
    """Per relevant exam: what Kite knows about the student's level."""
    from .rules import GOAL_EXAMS
    goals = db.jload(student.get("goals"), []) or []
    mine = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (student["id"],))]
    exams = [e for e in mine if e in MODELS] or [e for g in goals for e in GOAL_EXAMS.get(g, []) if e in MODELS]
    if not exams:
        exams = TRACK_EXAMS[diagnostic_track(student)]
    seen = []
    for e in exams:
        if e not in seen:
            seen.append(e)
    ests = [estimate(student, e) for e in seen]
    return {"track": diagnostic_track(student), "estimates": ests,
            "has_signal": any(e.get("basis") for e in ests),
            "models": {k: {"label": v["label"], "max": v["max"]} for k, v in MODELS.items()}}
