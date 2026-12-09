"""Options after Class 10 in India, and a stream recommender for Class 9-10 students.

Guidance content for students: what each option involves, who it suits, where it leads.
Like catalog.py it carries no dates or fees; admission processes differ by state and board,
so each note points students to the official process."""
from . import catalog, db

# tags are the same interest tags as the discovery quiz (catalog.INTEREST_LABELS) plus "short" / "hands"
OPTIONS = [
    dict(id="sci-pcm", name="Science with Maths (PCM)", kind="stream", stream="PCM", icon="📐", years="2 years (Class 11–12)",
         subjects=["Physics", "Chemistry", "Maths", "English", "an elective (CS, PE, Economics…)"],
         suits="You like maths and how things work, and don't mind a heavy, problem-solving workload.",
         leads=["Engineering (B.Tech)", "Architecture", "BS/BS-MS research", "Statistics and data", "NDA / defence", "Pilot training", "Merchant navy"],
         exams_after=["jee-main", "jee-advanced", "bitsat", "mht-cet", "nda"], tags=["build", "tech", "numbers", "research"], needs_maths=True,
         watch="The most competitive route: JEE prep usually starts in Class 11. Maths keeps the most doors open (commerce, economics and data still accept you)."),
    dict(id="sci-pcb", name="Science with Biology (PCB)", kind="stream", stream="PCB", icon="🧬", years="2 years (Class 11–12)",
         subjects=["Physics", "Chemistry", "Biology", "English", "an elective (Psychology, PE…)"],
         suits="You're curious about living things and health, and are ready for a lot of reading and memorising.",
         leads=["MBBS / BDS / AYUSH", "Nursing", "Pharmacy", "Physiotherapy", "Biotechnology", "Agriculture and veterinary science", "Psychology"],
         exams_after=["neet-ug", "cuet-ug", "mht-cet"], tags=["heal", "research", "serve"], needs_maths=False,
         watch="NEET is very competitive (about 1 seat for every 20 candidates in government colleges). Plan a second option such as pharmacy, nursing or biotech."),
    dict(id="sci-pcmb", name="Science with Maths and Biology (PCMB)", kind="stream", stream="PCMB", icon="🔬", years="2 years (Class 11–12)",
         subjects=["Physics", "Chemistry", "Maths", "Biology", "English"],
         suits="You genuinely like both maths and biology and want to keep engineering and medicine open a little longer.",
         leads=["Everything PCM and PCB lead to", "Biomedical engineering", "Bioinformatics", "Research"],
         exams_after=["jee-main", "neet-ug", "iiser-iat"], tags=["heal", "build", "research", "numbers"], needs_maths=True,
         watch="Five demanding subjects. Most students pick one target exam by the middle of Class 11 anyway."),
    dict(id="com-maths", name="Commerce with Maths", kind="stream", stream="Commerce", icon="📊", years="2 years (Class 11–12)",
         subjects=["Accountancy", "Business Studies", "Economics", "Maths", "English"],
         suits="You like numbers, money, business and how the economy works.",
         leads=["CA / CMA / CS", "B.Com (Hons)", "Economics (Hons)", "BBA / IPM at IIMs", "Actuarial science", "Finance and banking", "Data and analytics"],
         exams_after=["cuet-ug", "ipmat-indore", "ca-foundation"], tags=["numbers", "lead", "people"], needs_maths=True,
         watch="Maths in Class 12 is required for Economics (Hons) at many universities, IPMAT and actuarial science; keep it if you can."),
    dict(id="com", name="Commerce without Maths", kind="stream", stream="Commerce", icon="💼", years="2 years (Class 11–12)",
         subjects=["Accountancy", "Business Studies", "Economics", "English", "an elective"],
         suits="You're drawn to business and management but prefer not to take maths.",
         leads=["B.Com", "BBA", "Company Secretary (CS)", "Law (BBA LLB / B.Com LLB)", "Hotel management", "Marketing and sales"],
         exams_after=["cuet-ug", "clat"], tags=["lead", "people", "words"], needs_maths=False,
         watch="Some courses (Economics Hons, IPMAT, B.Com Hons at some colleges) need Maths in Class 12, so check before dropping it."),
    dict(id="hum", name="Humanities / Arts", kind="stream", stream="Humanities", icon="📚", years="2 years (Class 11–12)",
         subjects=["History", "Political Science", "Economics or Psychology or Sociology", "English", "a language or elective"],
         suits="You enjoy reading, writing, debating, society, people or the arts.",
         leads=["Law (CLAT, 5-year LLB)", "Design (NID, NIFT, UCEED)", "Psychology", "Journalism and media", "Liberal arts", "Civil services (UPSC) later", "Teaching"],
         exams_after=["clat", "cuet-ug", "nid-dat", "nift"], tags=["words", "argue", "create", "serve", "people"], needs_maths=False,
         watch="A strong choice, not a fallback: law, design and liberal arts colleges take many Humanities students. Pick electives that match your target."),
    dict(id="diploma", name="Polytechnic diploma in engineering", kind="vocational", stream=None, icon="🛠️", years="3 years",
         subjects=["A branch such as Mechanical, Civil, Electrical, Computer or Electronics"],
         suits="You like hands-on, practical work and want a technical job sooner, with the option of a B.Tech later.",
         leads=["Junior engineer / technician jobs", "Direct second-year entry into B.Tech (lateral entry)", "Government technical posts"],
         exams_after=["mh-poly", "ap-polycet", "ts-polycet", "jeecup", "dcece"], tags=["build", "tech", "hands", "short"], needs_maths=False,
         watch="Admission is through your state's polytechnic process after Class 10 results (for example DTE Maharashtra, AP/TS POLYCET, Bihar DCECE). Check that the institute is AICTE-approved."),
    dict(id="iti", name="ITI (Industrial Training Institute) trades", kind="vocational", stream=None, icon="⚙️", years="1–2 years",
         subjects=["A trade such as Electrician, Fitter, Welder, Computer Operator (COPA), Mechanic"],
         suits="You want a skilled job quickly and like working with tools and machines.",
         leads=["Skilled trade jobs and apprenticeships", "Railway and PSU technician posts", "Own business", "A diploma later"],
         exams_after=[], tags=["build", "hands", "outdoors", "short"], needs_maths=False,
         watch="Choose a government or NCVT/DGT-affiliated ITI so the certificate is recognised nationally. Admission is through your state's ITI portal."),
    dict(id="nios", name="Open schooling (NIOS / state open school)", kind="other", stream=None, icon="🧭", years="Flexible",
         subjects=["Choose your own subject combination"],
         suits="You're a serious athlete, artist or performer, need to work, or need flexibility for health or family reasons.",
         leads=["The same Class 12 certificate, so the same college options"],
         exams_after=["cuet-ug", "neet-ug", "jee-main"], tags=["create", "outdoors"], needs_maths=False,
         watch="Recognised by most entrance exams and universities, but confirm in each exam's eligibility rules before you choose."),
]
BY_ID = {o["id"]: o for o in OPTIONS}

CHECKLIST = [  # what to do in Class 9-10, in order
    ("know", "Find what you enjoy", "Take the interest quiz and look at where each stream leads, not just what friends pick.", "explore"),
    ("stream", "Shortlist 1–2 streams", "Compare subjects, workload and careers. Talk to a teacher or someone working in that field.", "explore"),
    ("boards", "Plan for your board exams", "Class 10 marks decide school and stream admission (and some scholarships). Make a revision plan.", "prep"),
    ("admission", "Know your Class 11 admission process", "Your school's own process, or a state system such as Maharashtra's centralised FYJC admission. Keep marksheet, leaving certificate and caste/income certificates ready.", "apply"),
    ("headstart", "Get a head start", "Olympiads (NSEJS, IOQM), state scholarships and summer courses build skills and look good later. All optional.", "explore"),
]


def recommend(student):
    """Ranks the options for a Class 9-10 student from interest tags, marks and goals, with plain reasons."""
    tags = set(db.jload(student.get("interests"), []) or [])
    goals = set(db.jload(student.get("goals"), []) or [])
    bg = (db.jload(student.get("prefs"), {}) or {}).get("background", {})
    fav = set(bg.get("favourite_subjects") or [])
    m10 = student.get("marks_10")
    picks = set((db.jload(student.get("prefs"), {}) or {}).get("stream_picks") or [])
    goal_stream = {"engineering": ["sci-pcm", "sci-pcmb"], "medicine": ["sci-pcb", "sci-pcmb"], "pharmacy": ["sci-pcb"],
                   "commerce": ["com-maths", "com"], "management": ["com-maths", "com", "hum"], "law": ["hum", "com"],
                   "design": ["hum", "sci-pcm"], "liberal-arts": ["hum"], "science": ["sci-pcm", "sci-pcb"]}
    subj_opt = {"Maths": ["sci-pcm", "sci-pcmb", "com-maths"], "Science": ["sci-pcm", "sci-pcb", "sci-pcmb", "diploma"],
                "Biology": ["sci-pcb", "sci-pcmb"], "Computers": ["sci-pcm", "diploma", "iti"], "Social Science": ["hum"],
                "Languages": ["hum"], "Art": ["hum", "nios"], "Business": ["com-maths", "com"], "Sports": ["nios"]}
    out = []
    for o in OPTIONS:
        score, why = 0, []
        hit = [t for t in o["tags"] if t in tags]
        if hit:
            score += 2 * len(hit)
            why.append("matches what you enjoy: " + ", ".join(catalog.INTEREST_LABELS.get(t, t).split(" ", 1)[-1].lower() for t in hit[:2]))
        g = [x for x in goals if o["id"] in goal_stream.get(x, [])]
        if g:
            score += 3
            why.append("fits your interest in " + ", ".join(g))
        f = [x for x in fav if o["id"] in subj_opt.get(x, [])]
        if f:
            score += 2
            why.append("uses subjects you like (" + ", ".join(f) + ")")
        caution = None
        if o["needs_maths"] and bg.get("maths_feel") == "hard":
            score -= 2
            caution = "You said maths feels hard. This stream is maths-heavy, so try a few Class 11 chapters before deciding."
        if o["kind"] == "stream" and m10 is not None and m10 < 50 and o["id"].startswith("sci"):
            caution = caution or "Science in Class 11 is a big step up from Class 10; plan steady daily study if you choose it."
        out.append({**o, "score": score, "why": why, "caution": caution, "picked": o["id"] in picks,
                    "paths_after_12": sum(1 for p in catalog.PATHS if o["stream"] and o["stream"] in p["streams"])})
    out.sort(key=lambda x: (-x["score"], OPTIONS.index(BY_ID[x["id"]])))
    return out
