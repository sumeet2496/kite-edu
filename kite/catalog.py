"""Every common path after Class 12 in India, by stream: the course, how you get in
(entrance exams), where it leads, and which streams can take it.

This is guidance content written for students. It deliberately carries no dates and no
fees: those live only in the verified exam tables. Eligibility notes are summaries —
the exam tables and official bulletins are the source of truth. The data team reviews
this file like any other content."""

STREAMS = {
    "PCM": "Science with Maths (Physics, Chemistry, Maths)",
    "PCB": "Science with Biology (Physics, Chemistry, Biology)",
    "PCMB": "Science with Maths and Biology",
    "Commerce": "Commerce (Accountancy, Business Studies, Economics)",
    "Humanities": "Arts / Humanities",
}
ALL = list(STREAMS)
SCI = ["PCM", "PCB", "PCMB"]
MATHS = ["PCM", "PCMB"]
BIO = ["PCB", "PCMB"]

# tags drive the discovery quiz: build, heal, numbers, people, create, argue, research, lead, serve, outdoors, tech, words
PATHS = [
    # ---------------- Engineering & technology ----------------
    dict(id="btech", name="B.Tech / B.E. (Engineering)", field="Engineering & Technology", streams=MATHS, duration="4 years",
         exams=["jee-main", "jee-advanced", "bitsat", "mht-cet", "comedk", "kcet", "wbjee", "ts-eapcet", "ap-eapcet", "viteee", "srmjeee", "met"],
         where="State engineering colleges and private universities (entry routes vary by institution)",
         careers=["Software engineer", "Core engineer (mechanical, civil, electrical, chemical)", "Data scientist", "Product manager", "Researcher", "Entrepreneur"],
         tags=["build", "tech", "numbers"], note="Branch choice matters as much as college: compare both."),
    dict(id="barch", name="B.Arch (Architecture)", field="Engineering & Technology", streams=MATHS, duration="5 years",
         exams=["nata", "jee-main"], where="CoA-approved architecture colleges (check each institution's current route)",
         careers=["Architect", "Urban planner", "Interior and landscape designer", "Sustainability consultant"],
         tags=["create", "build"], note="Needs PCM with Maths; drawing aptitude is tested."),
    dict(id="bplan", name="B.Planning (Urban Planning)", field="Engineering & Technology", streams=MATHS, duration="4 years",
         exams=["jee-main"], where="SPAs, NITs via JoSAA", careers=["Urban planner", "Transport planner", "Policy analyst"], tags=["build", "serve"]),
    dict(id="bsc-research", name="BS-MS / B.Sc (Research) at IISERs, NISER, IISc", field="Pure Science & Research", streams=SCI, duration="4–5 years",
         exams=["iiser-iat", "nest", "jee-advanced"], where="IISERs, NISER Bhubaneswar, UM-DAE CEBS, IISc Bengaluru (BS)",
         careers=["Scientist", "Professor", "R&D in industry", "Data science"], tags=["research", "numbers"]),
    dict(id="bstat", name="B.Stat / B.Math (ISI, CMI)", field="Pure Science & Research", streams=MATHS, duration="3 years",
         exams=["isi", "cmi"], where="Indian Statistical Institute, Chennai Mathematical Institute",
         careers=["Statistician", "Quant analyst", "Actuary", "Data scientist", "Mathematician"], tags=["numbers", "research"]),
    dict(id="bsc", name="B.Sc (Physics, Chemistry, Maths, Computer Science, Statistics, Electronics…)", field="Pure Science & Research", streams=SCI, duration="3–4 years (FYUGP: 4 with honours/research)",
         exams=["cuet-ug"], where="Delhi University, central and state universities, autonomous colleges",
         careers=["Researcher", "Teacher", "Analyst", "Lab scientist", "Civil services"], tags=["research", "numbers"]),
    dict(id="bca", name="BCA (Computer Applications)", field="Engineering & Technology", streams=ALL, duration="3–4 years",
         exams=["cuet-ug", "mah-bba-bca-cet", "ipu-cet", "set-symbiosis"], where="Universities and private colleges",
         careers=["Software developer", "Web/app developer", "IT support", "MCA then tech roles"], tags=["tech", "build"],
         note="Many colleges want Maths in Class 12 — check each one."),
    dict(id="merchant-navy", name="Merchant Navy (B.Sc Nautical Science / B.Tech Marine Engineering)", field="Engineering & Technology", streams=MATHS, duration="3–4 years",
         exams=["imu-cet"], where="Indian Maritime University campuses and DG Shipping-approved institutes",
         careers=["Deck officer → Captain", "Marine engineer → Chief engineer"], tags=["outdoors", "build"], note="Medical fitness and eyesight standards apply."),
    dict(id="aviation", name="Commercial Pilot (CPL)", field="Aviation", streams=MATHS, duration="18–24 months training",
         exams=[], where="DGCA-approved flying schools (e.g. IGRUA)", careers=["Commercial pilot"], tags=["outdoors", "tech"],
         note="Needs Physics and Maths in Class 12, DGCA Class 1 medical. Training is expensive — talk to a Kite counsellor before committing money."),
    # ---------------- Defence ----------------
    dict(id="nda", name="NDA — Army, Navy, Air Force officer", field="Defence", streams=ALL, duration="3 years at NDA + academy training",
         exams=["nda"], where="National Defence Academy, Khadakwasla; Indian Naval Academy",
         careers=["Commissioned officer in Army, Navy or Air Force"], tags=["lead", "outdoors", "serve"],
         note="Army wing: any stream. Navy and Air Force wings: Physics and Maths. Age, marital status and medical standards apply."),
    dict(id="tes", name="Army TES / Navy 10+2 B.Tech entry", field="Defence", streams=MATHS, duration="4–5 years",
         exams=["jee-main"], where="Indian Army Technical Entry Scheme; Indian Naval Academy (B.Tech cadet entry)",
         careers=["Technical officer in Army or Navy"], tags=["lead", "tech", "serve"], note="Shortlisting uses JEE Main; SSB interview follows."),
    # ---------------- Medical & health ----------------
    dict(id="mbbs", name="MBBS (Doctor)", field="Medicine & Health", streams=BIO, duration="5.5 years incl. internship",
         exams=["neet-ug"], where="AIIMS, JIPMER, government and private medical colleges (MCC + state counselling)",
         careers=["Doctor", "Specialist after MD/MS", "Public health", "Medical research"], tags=["heal", "research", "serve"]),
    dict(id="bds", name="BDS (Dentist)", field="Medicine & Health", streams=BIO, duration="5 years", exams=["neet-ug"],
         where="Government and private dental colleges", careers=["Dentist", "Orthodontist (after MDS)"], tags=["heal"]),
    dict(id="ayush", name="AYUSH — BAMS, BHMS, BUMS, BSMS, BNYS", field="Medicine & Health", streams=BIO, duration="5.5 years",
         exams=["neet-ug"], where="AYUSH colleges via AACCC and state counselling", careers=["Ayurveda/Homeopathy/Unani doctor", "Wellness and research"], tags=["heal"]),
    dict(id="bvsc", name="B.V.Sc & AH (Veterinary doctor)", field="Medicine & Health", streams=BIO, duration="5.5 years",
         exams=["neet-ug"], where="Veterinary colleges (VCI 15% all-India quota via NEET; state quotas)", careers=["Veterinarian", "Animal research", "Dairy and poultry sector"], tags=["heal", "outdoors"]),
    dict(id="nursing", name="B.Sc Nursing", field="Medicine & Health", streams=BIO, duration="4 years",
         exams=["neet-ug"], where="AIIMS, government and private nursing colleges (many states use NEET or their own test)",
         careers=["Registered nurse", "Nurse educator", "Opportunities abroad"], tags=["heal", "serve", "people"]),
    dict(id="bpharm", name="B.Pharm (Pharmacy)", field="Medicine & Health", streams=SCI, duration="4 years",
         exams=["mht-cet", "cuet-ug", "kcet", "wbjee"], where="Pharmacy colleges, NIPERs later for M.Pharm",
         careers=["Pharmacist", "Drug regulatory affairs", "Pharma R&D", "Clinical research"], tags=["heal", "research"]),
    dict(id="allied", name="Allied health — Physiotherapy (BPT), Optometry, Medical Lab Technology, Radiology, Occupational therapy", field="Medicine & Health", streams=BIO, duration="3–4.5 years",
         exams=["cuet-ug", "neet-ug"], where="Medical universities and colleges; some states admit via CET or NEET",
         careers=["Physiotherapist", "Optometrist", "Lab technologist", "Radiographer"], tags=["heal", "people"]),
    dict(id="biotech", name="B.Tech/B.Sc Biotechnology, Microbiology, Genetics, Forensic Science", field="Pure Science & Research", streams=SCI, duration="3–4 years",
         exams=["cuet-ug", "jee-main", "mht-cet"], where="Central/state universities, NITs (biotech), private universities",
         careers=["Biotech researcher", "Forensic scientist", "Quality control", "Bioinformatics"], tags=["research", "heal"]),
    dict(id="agri", name="B.Sc Agriculture, Horticulture, Forestry, Dairy/Food Technology", field="Agriculture", streams=SCI, duration="4 years",
         exams=["cuet-ug", "mht-cet"], where="ICAR institutes and agricultural universities (ICAR's all-India quota uses CUET UG)",
         careers=["Agriculture officer", "Agri-business", "Food technologist", "Bank agri-officer"], tags=["outdoors", "research", "serve"]),
    # ---------------- Commerce, finance, management ----------------
    dict(id="bcom", name="B.Com / B.Com (Hons)", field="Commerce & Finance", streams=ALL, duration="3–4 years",
         exams=["cuet-ug"], where="SRCC and DU colleges, state universities, autonomous colleges",
         careers=["Accountant", "Banking and finance", "Tax consultant", "MBA later"], tags=["numbers", "lead"], note="Some top colleges want Maths/Accountancy in Class 12."),
    dict(id="ca", name="Chartered Accountancy (CA)", field="Commerce & Finance", streams=ALL, duration="About 4.5–5 years incl. articleship",
         exams=["ca-foundation"], where="ICAI (study alongside or without a degree)", careers=["Chartered accountant", "Auditor", "CFO track", "Tax advisory"],
         tags=["numbers"], note="Can register after Class 12; many do B.Com alongside."),
    dict(id="cs", name="Company Secretary (CS)", field="Commerce & Finance", streams=ALL, duration="About 3–4 years", exams=["cseet"],
         where="ICSI", careers=["Company secretary", "Corporate compliance", "Legal advisor"], tags=["argue", "numbers"]),
    dict(id="cma", name="Cost and Management Accountancy (CMA)", field="Commerce & Finance", streams=ALL, duration="About 3–4 years", exams=["cma-foundation"],
         where="ICMAI", careers=["Cost accountant", "Financial controller"], tags=["numbers"]),
    dict(id="actuary", name="Actuarial Science", field="Commerce & Finance", streams=ALL, duration="Professional exams (several years)", exams=["acet"],
         where="Institute of Actuaries of India", careers=["Actuary (insurance, pensions, risk)"], tags=["numbers", "research"], note="Strong Maths needed."),
    dict(id="eco", name="B.A./B.Sc Economics (Hons)", field="Commerce & Finance", streams=ALL, duration="3–4 years", exams=["cuet-ug", "isi"],
         where="DU colleges, Ashoka, GIPE, central universities", careers=["Economist", "Policy analyst", "Finance", "Consulting", "Civil services"],
         tags=["numbers", "argue", "research"], note="Top programmes usually want Maths in Class 12."),
    dict(id="bba", name="BBA / BMS (Business Administration)", field="Management", streams=ALL, duration="3–4 years",
         exams=["cuet-ug", "npat", "set-symbiosis", "ipu-cet", "mah-bba-bca-cet"], where="DU (BMS), NMIMS, Symbiosis, Christ, state universities",
         careers=["Business analyst", "Marketing", "Sales", "Startup", "MBA later"], tags=["lead", "people"]),
    dict(id="ipm", name="Integrated Programme in Management (IPM — BBA+MBA at IIMs)", field="Management", streams=ALL, duration="5 years",
         exams=["ipmat-indore", "ipmat-rohtak", "jipmat"], where="IIM Indore, Rohtak, Ranchi, Bodh Gaya, Jammu and others",
         careers=["Management consulting", "Finance", "Product and general management"], tags=["lead", "numbers"]),
    dict(id="hotel", name="Hotel Management (B.Sc HHA)", field="Hospitality", streams=ALL, duration="3 years", exams=["nchm-jee"],
         where="IHMs under NCHMCT, state and private institutes", careers=["Hotel operations", "Chef", "Event management", "Airline and cruise hospitality"], tags=["people", "create", "serve"]),
    # ---------------- Law ----------------
    dict(id="law", name="Integrated Law — BA LL.B / BBA LL.B (5 years)", field="Law", streams=ALL, duration="5 years",
         exams=["clat", "ailet", "mh-cet-law", "set-symbiosis", "cuet-ug"], where="National Law Universities, NLU Delhi, state law colleges, private law schools",
         careers=["Lawyer", "Corporate law", "Judiciary", "Legal policy", "In-house counsel"], tags=["argue", "words", "serve"]),
    # ---------------- Design & creative ----------------
    dict(id="bdes", name="B.Des (Product, Communication, Fashion, Interaction, UX…)", field="Design & Creative", streams=ALL, duration="4 years",
         exams=["uceed", "nid-dat", "nift", "cuet-ug"], where="IIT Bombay/Delhi/Guwahati/Hyderabad (UCEED), NIDs, NIFTs, private design schools",
         careers=["Product/UX designer", "Graphic designer", "Fashion designer", "Design researcher"], tags=["create", "tech"]),
    dict(id="fine-arts", name="BFA (Fine Arts), Animation, VFX, Game Design", field="Design & Creative", streams=ALL, duration="3–4 years",
         exams=["cuet-ug"], where="Art colleges (e.g. JJ School of Art via state CET), central universities, private institutes",
         careers=["Artist", "Animator", "Illustrator", "Game artist"], tags=["create"]),
    dict(id="masscomm", name="Journalism & Mass Communication (BJMC / BA Media)", field="Media & Communication", streams=ALL, duration="3–4 years",
         exams=["cuet-ug", "ipu-cet", "set-symbiosis"], where="Central universities, IIMC (later PG), private media schools",
         careers=["Journalist", "Content creator", "PR and advertising", "Film and TV"], tags=["words", "create", "people"]),
    # ---------------- Humanities & social sciences ----------------
    dict(id="ba", name="B.A. (Hons) — History, Political Science, Psychology, Sociology, English, Geography, Languages", field="Humanities & Social Sciences", streams=ALL, duration="3–4 years",
         exams=["cuet-ug"], where="DU, JNU, BHU and other central universities; state universities",
         careers=["Civil services (UPSC/State PSC)", "Teaching and academia", "Psychologist (with PG)", "Policy and NGOs", "Writing and research"],
         tags=["words", "argue", "research", "serve"]),
    dict(id="liberal", name="Liberal Arts (interdisciplinary B.A./B.Sc Hons)", field="Humanities & Social Sciences", streams=ALL, duration="3–4 years",
         exams=["ashoka", "flame", "krea", "cuet-ug"], where="Ashoka, FLAME, Krea, Jindal, Shiv Nadar and others",
         careers=["Policy", "Consulting", "Media", "Research", "Entrepreneurship"], tags=["argue", "words", "research"]),
    dict(id="bsw", name="Social Work (BSW), Development Studies", field="Humanities & Social Sciences", streams=ALL, duration="3 years",
         exams=["cuet-ug"], where="Central and state universities (TISS for PG)", careers=["Social worker", "NGO and CSR roles", "Community development"], tags=["serve", "people"]),
    dict(id="itep", name="Teaching — Integrated Teacher Education (ITEP: B.A./B.Sc/B.Com + B.Ed)", field="Education", streams=ALL, duration="4 years",
         exams=["ncet"], where="IITs, NITs, RIEs and central/state institutions offering ITEP", careers=["School teacher", "Education specialist"], tags=["people", "serve", "words"]),
    dict(id="languages", name="Foreign Languages (B.A. in French, German, Japanese, Spanish, Chinese…)", field="Humanities & Social Sciences", streams=ALL, duration="3–4 years",
         exams=["cuet-ug"], where="JNU, DU, EFLU, BHU", careers=["Translator/interpreter", "Foreign trade", "Diplomacy support", "Tourism"], tags=["words", "people"]),
    dict(id="sports", name="Physical Education & Sports Science (B.P.Ed, B.Sc Sports Science)", field="Sports", streams=ALL, duration="3–4 years",
         exams=["cuet-ug"], where="LNIPE Gwalior, sports universities", careers=["Coach", "Fitness and sports science", "PE teacher"], tags=["outdoors", "people"]),
    # ---------------- Skills & vocational ----------------
    dict(id="vocational", name="B.Voc and skill degrees (retail, healthcare, IT, tourism, renewable energy…)", field="Skills & Vocational", streams=ALL, duration="1–3 years (exit with diploma or degree)",
         exams=["cuet-ug"], where="Universities and community colleges under UGC B.Voc", careers=["Job-ready technician and specialist roles"], tags=["build", "tech", "people"]),
    dict(id="polytechnic-lateral", name="Diploma / lateral routes, apprenticeships", field="Skills & Vocational", streams=ALL, duration="Varies",
         exams=[], where="Polytechnics, NAPS apprenticeships", careers=["Technician", "Supervisor", "Lateral entry to B.Tech later"], tags=["build"]),
    # ---------------- Government jobs straight after 12 ----------------
    dict(id="govt-jobs", name="Government jobs after 12th (SSC CHSL, Railways, Agniveer, State police…)", field="Government", streams=ALL, duration="—",
         exams=[], where="SSC, RRB, Agnipath, state recruitment boards", careers=["Clerical and assistant roles", "Armed forces (Agniveer)", "Railways"], tags=["serve", "lead"],
         note="You can study (e.g. distance degree) alongside."),
]

from .data_more import MORE_PATHS  # noqa: E402
PATHS += MORE_PATHS
PATH_BY_ID = {p["id"]: p for p in PATHS}
EXCLUDED_EXAMS = frozenset({"jee-main", "jee-advanced", "neet-ug"})
DISCOVERY_PATHS = [p for p in PATHS if not p.get("exams") or any(e not in EXCLUDED_EXAMS for e in p["exams"])]
DISCOVERY_PATH_BY_ID = {p["id"]: p for p in DISCOVERY_PATHS}

INTEREST_LABELS = {  # tag -> what a student would tick on the sign-up form
    "build": "🛠️ Building and fixing things", "tech": "💻 Computers and coding", "numbers": "🔢 Maths and numbers",
    "heal": "🩺 Health and caring for people", "research": "🔬 Experiments and finding out why", "create": "🎨 Drawing, design and making",
    "words": "✍️ Reading and writing", "argue": "⚖️ Debating and arguing a point", "people": "🤝 Working with people",
    "lead": "🧭 Leading a team", "serve": "🇮🇳 Serving the country or society", "outdoors": "🌄 Being outdoors and travelling",
}

QUIZ = [  # (question, {answer: tags})
    ("Which sounds most like a great afternoon?", {"Fixing or building something": ["build", "tech"], "Helping someone feel better": ["heal", "serve"],
                                                   "Drawing, designing or making videos": ["create"], "Reading, writing or debating": ["words", "argue"]}),
    ("In school, what do you enjoy most?", {"Maths and puzzles": ["numbers"], "Biology and how the body works": ["heal", "research"],
                                            "Physics and how machines work": ["build", "tech"], "History, civics or languages": ["words", "argue"], "Economics and business": ["numbers", "lead"]}),
    ("Pick a work style:", {"In a lab, finding out new things": ["research"], "Leading a team": ["lead"], "Outdoors, on the move": ["outdoors"],
                            "With people all day": ["people"], "At a computer, building products": ["tech", "build"]}),
    ("What matters most to you in a career?", {"Serving the country or society": ["serve"], "Creativity and freedom": ["create"],
                                               "Good income and growth": ["numbers", "lead"], "Respect and expertise": ["heal", "argue", "research"]}),
    ("How long are you ready to study before earning?", {"3 years or less": ["short"], "4–5 years": ["medium"], "As long as it takes (6+ years)": ["long"]}),
]


def options_for(stream, tags=None, goals=None):
    """Paths open to a stream, ranked by quiz tags and goals."""
    tags = tags or []
    out = []
    for p in DISCOVERY_PATHS:
        if stream and stream not in p["streams"]:
            continue
        score = sum(2 for t in p["tags"] if t in tags)
        if goals:
            fieldmap = {"technology": "Engineering", "health-sciences": "Medicine", "law": "Law", "design": "Design", "management": "Management",
                        "liberal-arts": "Humanities", "science": "Science", "commerce": "Commerce", "pharmacy": "Pharm",
                        "agriculture": "Agriculture", "education": "Education", "hospitality": "Hospitality",
                        "aviation": "Aviation", "public-service": "Government", "sports": "Sports"}
            if any(fieldmap.get(g, "~") in p["field"] for g in goals):
                score += 3
        out.append({**p, "match": score})
    out.sort(key=lambda x: -x["match"])
    return out


def score_quiz(answers):
    tags = []
    for q, a in zip(QUIZ, answers or []):
        tags += q[1].get(a, [])
    return tags
