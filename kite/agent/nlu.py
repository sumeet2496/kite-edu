"""Kite's own language understanding: no external AI. Finds the intent and the details
(exam, route, rank, marks, category, dates, cities, branches, goals) in English,
Hindi and Marathi messages (including Hinglish). Deterministic and testable."""
import datetime as dt
import re
import unicodedata

EXAMS = [  # (pattern, exam_id) — order matters: specific before general
    (r"jee\s*adv(anced)?|जेईई\s*एडवांस", "jee-advanced"),
    (r"jee(\s*main(s)?)?|जेईई", "jee-main"),
    (r"neet|नीट", "neet-ug"),
    (r"cuet|सीयूईटी", "cuet-ug"),
    (r"mht[\s-]*cet|mhtcet|maha\s*cet|एमएचटी", "mht-cet"),
    (r"bitsat|bits\s*pilani", "bitsat"),
    (r"clat|क्लॅट|क्लैट", "clat"),
    (r"ipmat|ipm\b|iim\s*indore", "ipmat-indore"),
    (r"uceed", "uceed"),
    (r"\bnid\b|nid\s*dat", "nid-dat"),
    (r"nift", "nift"),
    (r"ashoka", "ashoka"),
    (r"flame|feat\b", "flame"),
    (r"krea", "krea"),
    (r"plaksha", "plaksha"),
    (r"\bnata\b|architecture exam", "nata"), (r"\bnda\b", "nda"), (r"imu\s*cet|merchant navy", "imu-cet"),
    (r"nchm|hotel management", "nchm-jee"), (r"ailet", "ailet"), (r"iiser|\biat\b", "iiser-iat"), (r"\bnest\b", "nest"),
    (r"\bisi\b|b\.?stat", "isi"), (r"\bcmi\b", "cmi"), (r"\bncet\b|itep", "ncet"), (r"\bca foundation\b|\bca\b", "ca-foundation"),
    (r"cseet|company secretary", "cseet"), (r"cma foundation", "cma-foundation"), (r"\bacet\b|actuar", "acet"), (r"comedk", "comedk"),
    (r"\bkcet\b", "kcet"), (r"wbjee", "wbjee"), (r"ts\s*eapcet", "ts-eapcet"), (r"ap\s*eapcet", "ap-eapcet"), (r"viteee|\bvit\b", "viteee"),
    (r"srmjeee|\bsrm\b", "srmjeee"), (r"\bmet\b|manipal", "met"), (r"ipu\s*cet|ggsipu", "ipu-cet"), (r"npat|nmims", "npat"),
    (r"symbiosis|\bset\b exam", "set-symbiosis"), (r"jipmat", "jipmat"),
]

ROUTES = [
    (r"josaa|iit\s*seat|nit\s*seat", "JoSAA"),
    (r"\bmcc\b|medical counsel|mbbs counsel|neet counsel", "MCC"),
    (r"csas|\bdu\b|delhi university", "CSAS"),
    (r"\bcap\b|mht[\s-]*cet counsel|maharashtra counsel", "MHT-CET CAP"),
    (r"clat counsel|nlu counsel", "CLAT"),
]

CATEGORIES = [
    (r"\bews\b|ई\s*डब्ल्यू\s*एस", "EWS"),
    (r"\bobc\b|ओबीसी", "OBC-NCL"),
    (r"\bsc\b|अनुसूचित\s*जाति|scheduled caste", "SC"),
    (r"\bst\b|अनुसूचित\s*जनजाति|scheduled tribe", "ST"),
    (r"\b(general|gen|open)\b(\s*category)?|सामान्य", "GEN"),
]

GOALS = {
    "engineering": r"engineer|b\.?tech|btech|इंजीनियर|अभियांत्रिकी",
    "medicine": r"doctor|mbbs|medic|डॉक्टर|वैद्यकीय",
    "law": r"\blaw\b|lawyer|llb|वकील|कायदा",
    "design": r"design|डिज़ाइन|डिझाइन",
    "management": r"\bbba\b|management|\bipm\b|मैनेजमेंट",
    "liberal-arts": r"liberal arts|humanities|psychology|economics hons",
    "science": r"b\.?sc|research|physics hons|science",
    "commerce": r"b\.?com|commerce|\bca\b|chartered",
}

STATES = ["Maharashtra", "Delhi", "Karnataka", "Tamil Nadu", "Gujarat", "Rajasthan", "Uttar Pradesh", "Madhya Pradesh",
          "West Bengal", "Telangana", "Andhra Pradesh", "Kerala", "Punjab", "Haryana", "Bihar", "Odisha", "Goa"]
CITIES = ["Mumbai", "Pune", "Nagpur", "Delhi", "New Delhi", "Bengaluru", "Bangalore", "Chennai", "Hyderabad", "Kolkata",
          "Ahmedabad", "Indore", "Sangli", "Kharagpur", "Tiruchirappalli", "Trichy", "Mangaluru", "Prayagraj", "Pilani", "Sonipat"]
BRANCHES = ["computer", "cse", "information technology", "electrical", "electronics", "mechanical", "civil", "chemical",
            "mbbs", "law", "design", "economics", "commerce", "physics", "political science"]

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

# intent: list of regex patterns (en + hi + mr). Score = number of matches; first highest wins.
INTENTS = {
    "greet": [r"^(hi|hello|hey|namaste|namaskar|नमस्ते|नमस्कार|hii+)\b", r"^good (morning|evening|afternoon)"],
    "help": [r"^(help|menu|start)$", r"what can you do", r"मदद|मदत"],
    "consent_status": [r"\bconsent\b", r"सहमति|संमती"],
    "eligibility": [r"eligib", r"can i (apply|give|take|write)", r"am i (allowed|eligible)", r"पात्र", r"योग्यता", r"criteria", r"75\s*%"],
    "route_plan": [r"\b(route|road)\s*map", r"\bplan\b", r"what should i do", r"which exams?", r"रोडमॅप|योजना|प्लान", r"career"],
    "colleges": [r"college", r"universit", r"\binstitute", r"which (iit|nit)", r"chance", r"can i get", r"कॉलेज|महाविद्यालय"],
    "calendar": [r"\bdates?\b", r"\bwhen\b", r"deadline", r"last date", r"calendar", r"schedule", r"तारीख|दिनांक|कब|केव्हा", r"admit card", r"result"],
    "add_exam": [r"\b(add|track|follow|i('| a)m (taking|giving|writing))\b.*\b(exam|jee|neet|cuet|cet|clat|bitsat|ipmat|uceed|nid|nift)",
                 r"remind me (about|for) (jee|neet|cuet|mht|clat|bitsat|ipmat|uceed|nid|nift)"],
    "set_reminder": [r"remind me", r"set (a )?reminder", r"याद दिला|आठवण"],
    "scholarships": [r"scholar", r"financial aid", r"fee waiver", r"छात्रवृत्ति|शिष्यवृत्ती"],
    "form_guide": [r"\bform\b", r"\bfill(ing)?\b", r"how (do i|to) (apply|register)", r"registration process", r"application process", r"फॉर्म|अर्ज"],
    "form_next": [r"^(next|ok next|done|aage|पुढे|आगे|next step)\b", r"^(step )?\d+$"],
    "documents": [r"document", r"certificate", r"\bphoto\b", r"signature", r"aadhaa?r", r"apaar", r"marksheet", r"domicile", r"\bkb\b",
                  r"दस्तावेज|कागदपत्र|प्रमाणपत्र"],
    "autofill": [r"auto\s*-?fill", r"extension", r"pre-?fill"],
    "applications": [r"(my )?applications?\b(?! form)", r"status", r"tracker", r"submitted", r"application (no|number)", r"applied"],
    "counselling": [r"counsell?ing", r"choice (list|filling)", r"josaa", r"csas", r"\bmcc\b", r"\bcap round", r"seat allot",
                    r"काउंसलिंग|समुपदेशन", r"preference list"],
    "freeze_float": [r"freeze", r"float", r"slide", r"फ्रीज"],
    "essay": [r"essay", r"\bsop\b", r"statement of purpose", r"personal statement", r"निबंध"],
    "interview": [r"interview", r"\bmock\b", r"मुलाखत|इंटरव्यू"],
    "expert": [r"(talk|speak|connect).*(human|person|counsell?or|expert)", r"\bexpert\b", r"real person", r"call me"],
    "payments": [r"\b(upgrade|pro plan|pricing|price|subscribe|payment for kite|plans?)\b"],
    "thanks": [r"^(thanks|thank you|ty|dhanyavad|धन्यवाद|shukriya)"],
    "stop": [r"^(stop|unsubscribe)$"],
    "options": [r"after (12|12th|class 12|twelfth)", r"(career|course) options?", r"what (can|should) i (do|study|become)", r"which course",
                r"options for (pcm|pcb|pcmb|commerce|arts|humanities|science)", r"courses? (for|in|after)", r"\bexplore\b", r"discover", r"careers?\b",
                r"12वी नंतर|12वीं के बाद|करियर"],
    "prep": [r"study plan", r"time ?table", r"syllabus", r"how (do i|to|should i) (prepare|study|start preparing)", r"\bprepar", r"revision",
             r"tips (for|to crack)", r"crack", r"तयारी", r"weak (in|at)"],
    "mock_log": [r"(i )?(scored|got) \d+\s*(/|out of)\s*\d+", r"mock (test )?(score|result)", r"\bmock\b.*\d+\s*(/|out of)"],
    "profile": [r"my profile", r"what do you know about me", r"मेरी जानकारी"],
    "autopilot": [r"auto ?pilot", r"manage my (journey|admissions?|prep)", r"plan my week", r"(this|my) week'?s? plan", r"what did (you|kite) do",
                  r"take care of (it|everything)", r"weekly brief"],
    "scores": [r"prep(aration)? (level|score)", r"readiness", r"how (ready|prepared) am i", r"my score", r"am i ready"],
}


def norm(text):
    t = unicodedata.normalize("NFC", text or "").strip()
    return re.sub(r"\s+", " ", t)


def detect_language(text):
    deva = sum(1 for ch in text if "ऀ" <= ch <= "ॿ")
    if deva < 3:
        return None
    # Marathi markers vs Hindi markers
    mr = len(re.findall(r"आहे|आहेत|मला|माझ|कसे|काय|केव्हा|पाहिजे|आणि|नाही", text))
    hi = len(re.findall(r"है|हैं|मुझे|मेरा|मेरी|कैसे|क्या|कब|चाहिए|और|नहीं", text))
    return "mr" if mr > hi else "hi"


def find_all(patterns, text):
    out = []
    for pat, val in patterns:
        if re.search(pat, text, re.I) and val not in out:
            out.append(val)
    return out


def parse_date(text, today=None):
    today = today or dt.date.today()
    t = text.lower()
    if re.search(r"\btoday\b|आज", t):
        return today.isoformat()
    if re.search(r"\btomorrow\b|कल|उद्या", t):
        return (today + dt.timedelta(days=1)).isoformat()
    m = re.search(r"in (\d+) (day|week)s?", t)
    if m:
        n = int(m.group(1)) * (7 if m.group(2) == "week" else 1)
        return (today + dt.timedelta(days=n)).isoformat()
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        return m.group(0)
    m = re.search(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b", t)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y + 2000 if y < 100 else y
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?:\s+(\d{4}))?", t)
    if not m:
        m2 = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", t)
        if m2:
            mo, d, y = MONTHS[m2.group(1)], int(m2.group(2)), m2.group(3)
        else:
            return None
    else:
        d, mo, y = int(m.group(1)), MONTHS[m.group(2)], m.group(3)
    y = int(y) if y else (today.year if (mo, d) >= (today.month, today.day) else today.year + 1)
    try:
        return dt.date(y, mo, d).isoformat()
    except ValueError:
        return None


def parse_time(text):
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", text, re.I)
    if m:
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        return f"{h:02d}:{m.group(2) or '00'}"
    m = re.search(r"\bat (\d{1,2}):(\d{2})\b", text)
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None


def _num(s):
    return float(s.replace(",", ""))


def extract_profile_facts(text, exams):
    """Facts a student states about themselves: marks, ranks, percentiles, category, class, state."""
    t = text.lower()
    facts, scores = {}, {}
    # Class 10 / 12 marks
    m = re.search(r"(?:class\s*|std\s*|)(10|x|tenth|10th)\b[^0-9%]{0,25}?(\d{2,3}(?:\.\d+)?)\s*%", t)
    if m:
        facts["marks_10"] = _num(m.group(2))
    m = re.search(r"(?:class\s*|std\s*|)(12|xii|twelfth|12th|boards?)\b[^0-9%]{0,25}?(\d{2,3}(?:\.\d+)?)\s*%", t)
    if m:
        facts["marks_12"] = _num(m.group(2))
    m = re.search(r"\bpcm\b[^0-9%]{0,15}(\d{2,3}(?:\.\d+)?)\s*%", t)
    if m:
        facts["marks_pcm"] = _num(m.group(1))
    m = re.search(r"\bpcb\b[^0-9%]{0,15}(\d{2,3}(?:\.\d+)?)\s*%", t)
    if m:
        facts["marks_pcb"] = _num(m.group(1))
    exam = exams[0] if exams else None
    # rank / percentile / score
    m = re.search(r"(category|cat)\s*rank\s*(?:is|of|:)?\s*([\d,]+)", t) or re.search(r"([\d,]+)\s*(?:category|cat)\s*rank", t)
    if m and exam:
        scores.setdefault(exam, {})["category_rank"] = int(_num(m.group(m.lastindex)))
    m = re.search(r"(?<!category )(?<!cat )\b(?:air|crl|rank)\s*(?:is|of|:|=)?\s*([\d,]{1,9})\b", t) or \
        re.search(r"\b([\d,]{1,9})\s*(?:air|rank)\b(?! in category)", t)
    if m and exam and "category rank" not in t[max(0, m.start() - 10):m.end()]:
        scores.setdefault(exam, {})["rank"] = int(_num(m.group(1)))
    m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*(?:percentile|%ile)", t) or re.search(r"percentile\s*(?:is|of|:)?\s*(\d{1,3}(?:\.\d+)?)", t)
    if m and exam:
        scores.setdefault(exam, {})["percentile"] = _num(m.group(1))
    m = re.search(r"(?:score|scored|marks?)\s*(?:is|of|:)?\s*(\d{2,4})(?!\s*%)\b(?:\s*(?:/|out of)\s*\d+)?", t)
    if m and exam and exam in ("cuet-ug", "bitsat"):
        scores.setdefault(exam, {})["score"] = _num(m.group(1))
    if scores:
        facts["scores"] = scores
    # category (only when stated about self)
    if re.search(r"\b(i am|i'm|im|my category|category is|belong to|मैं|मी)\b", t) or re.search(r"category", t):
        cats = find_all(CATEGORIES, text)
        if cats:
            facts["category"] = cats[0]
    m = re.search(r"\b(?:in|class|std)\s*(11|12)(?:th)?\b", t)
    if m and re.search(r"\b(i am|i'm|im|studying|class|std)\b", t):
        facts["class_level"] = int(m.group(1))
    for st in STATES:
        if re.search(rf"\b(from|domicile|live in|state is)\s+{st.lower()}\b", t):
            facts["domicile_state"] = st
    if re.search(r"\b(i want to|i wanna|interested in|want to become|want to study|goal is)\b", t):
        goals = [g for g, pat in GOALS.items() if re.search(pat, t)]
        if goals:
            facts["goals"] = goals
    return facts


def understand(text, today=None):
    t = norm(text)
    low = t.lower()
    scores = {}
    for intent, pats in INTENTS.items():
        s = sum(1 for p in pats if re.search(p, low, re.I))
        if s:
            scores[intent] = s
    exams = find_all(EXAMS, t)
    routes = find_all(ROUTES, t)
    # sensible tie-breaks
    if "essay" in scores and re.search(r"\b(write|draft|compose|rewrite)\b", low):
        scores["essay_write_request"] = 10
    if "counselling" in scores and "freeze_float" in scores:
        scores["freeze_float"] += 1
    if "form_guide" in scores and "documents" in scores and re.search(r"photo|signature|kb|size|resize", low):
        scores["documents"] += 1
    if "add_exam" in scores:
        scores.pop("set_reminder", None)
    for k in ("autopilot", "scores"):  # specific phrases beat the generic "plan" / "status" words
        if k in scores:
            scores[k] += 2
    if "colleges" in scores and "counselling" in scores:
        scores["counselling"] += 1
    if "calendar" in scores and "form_guide" in scores and re.search(r"last date|deadline|when", low):
        scores["calendar"] += 1
    if "applications" in scores and "form_guide" in scores and re.search(r"how|fill|step", low):
        scores["form_guide"] += 1
    if "options" in scores:
        scores["options"] += 1
        scores.pop("help", None)
    if "mock_log" in scores:
        scores["mock_log"] += 3
        scores.pop("interview", None)
    if "options" in scores and "route_plan" in scores:
        scores["options"] += 1
    if "prep" in scores and re.search(r"study plan|time ?table|syllabus|prepar", text, re.I):
        scores["prep"] += 3
    if "prep" in scores and "form_guide" in scores:
        scores["prep"] += 1
    if "route_plan" in scores and "eligibility" in scores:
        scores["eligibility"] += 1
    if len(t.split()) > 120:   # a pasted essay or long answer
        scores["long_text"] = 5
    intent = max(scores, key=scores.get) if scores else None
    return {
        "text": t, "intent": intent, "scores": scores, "exams": exams, "routes": routes,
        "date": parse_date(t, today), "time": parse_time(t),
        "facts": extract_profile_facts(t, exams),
        "cities": [c for c in CITIES if re.search(rf"\b{c.lower()}\b", low)],
        "branches": [b for b in BRANCHES if b in low],
        "goals": [g for g, pat in GOALS.items() if re.search(pat, low)],
        "money": parse_money(low), "language": detect_language(t),
        "is_yes": bool(re.fullmatch(r"(yes|y|haan|ha|हाँ|हो|ok|okay|sure|ji|हां)[.! ]*", low)),
        "is_no": bool(re.fullmatch(r"(no|n|nahi|नहीं|नाही|nope)[.! ]*", low)),
        "words": len(t.split()),
    }


def parse_money(t):
    best = 0
    for m in re.finditer(r"(?:₹|rs\.?|inr)\s?([\d,]+(?:\.\d+)?)\s*(lakh|lac|l|k|crore)?|([\d,.]+)\s*(lakh|lac|crore)", t):
        num = (m.group(1) or m.group(3) or "0").replace(",", "")
        unit = (m.group(2) or m.group(4) or "").lower()
        try:
            v = float(num)
        except ValueError:
            continue
        best = max(best, v * {"lakh": 1e5, "lac": 1e5, "l": 1e5, "k": 1e3, "crore": 1e7}.get(unit, 1))
    return best
