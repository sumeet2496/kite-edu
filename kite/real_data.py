"""Researched real-world figures (researched 9 Dec 2026), each with the page it came from.

Most figures are from education portals that republish official JoSAA / MCC / CLAT /
NTA / institute data, so each row keeps its source link and the app tells students to
confirm on the official site. Nothing here is estimated: where a page gave no figure,
the field is left out. Replaces the synthetic sample cut-offs.

Run on every start (idempotent) via seed.apply_real_data()."""

S_JEEMAIN = "https://www.shiksha.com/engineering/articles/jee-main-2027-exam-date-blogId-239245"
S_JEEMAIN_CAL = "https://mycollegepath.in/nta-exam-calendar-2027-jee-main-date-announced.html"
S_JEEADV = "https://www.aninews.in/news/national/general-news/jee-advanced-2027-to-be-held-on-may-23-candidates-to-get-on-screen-basic-calculator-for-first-time20261113184442/"
S_CLAT = "https://collegedunia.com/exams/clat/exam-dates"
S_AILET = "https://news.careers360.com/nlu-delhi-announces-ailet-2027-exam-date-december-13-application-form-notification-august-7-ba-llb-llm-admission"
S_UCEED = "https://news.careers360.com/uceed-ceed-2027-exam-dates-out-january-17-forenoon-iit-bombay-mdes-bdes-admissions-iits-iiitdm-jabalpur-iitb-ac-in"
S_NDA = "https://news.careers360.com/upsc-na-nda-cds-1-2027-exam-dates-out-application-begins-deadline-how-to-apply-vacancies"
S_NID = "https://news.careers360.com/nid-dat-2027-registraion-begins-b-des-m-des-admission-application-last-date-novermber-30-apply-admissions-nid-edu-exam-date"
S_NIFT = "https://news.careers360.com/nift-2027-exam-date-january-10-application-begins-deadline-november-16-apply-exams-nta-nic-in-niftee-ug-pg-phd-fashion-designing"
S_MHTCET = "https://www.shiksha.com/engineering/mht-cet-exam-dates"

# (exam_id, kind, title, date, end_date, confirmed, source)
# confirmed=1: the organising body has announced it (as reported); 0: tentative/expected.
EVENTS = [
    ("jee-main", "registration_window", "JEE Main 2027 Session 1 registration (closed)", "2026-10-24", "2026-11-22", 1, S_JEEMAIN),
    ("jee-main", "admit_card", "JEE Main 2027 Session 1 admit card", "2027-01-13", None, 0, S_JEEMAIN_CAL),
    ("jee-main", "exam", "JEE Main 2027 Session 1", "2027-01-20", "2027-01-28", 1, S_JEEMAIN),
    ("jee-main", "exam", "JEE Main 2027 Session 2", "2027-04-02", "2027-04-07", 1, S_JEEMAIN),
    ("jee-advanced", "exam", "JEE Advanced 2027", "2027-05-23", None, 1, S_JEEADV),
    ("clat", "exam", "CLAT 2027 (held)", "2026-12-06", None, 1, S_CLAT),
    ("clat", "result", "CLAT 2027 provisional answer key", "2026-12-09", None, 1, S_CLAT),
    ("ailet", "exam", "AILET 2027 (UG and PG)", "2026-12-13", None, 1, S_AILET),
    ("uceed", "exam", "UCEED 2027", "2027-01-17", None, 1, S_UCEED),
    ("nid-dat", "exam", "NID DAT 2027 Prelims", "2026-12-20", None, 1, S_NID),
    ("nift", "exam", "NIFT 2027 entrance (GAT/CAT)", "2027-01-10", None, 0, S_NIFT),
    ("nda", "registration_close", "NDA & NA (I) 2027 applications close", "2026-12-22", None, 1, S_NDA),
    ("nda", "exam", "NDA & NA (I) 2027", "2027-04-11", None, 1, S_NDA),
    ("nda", "exam", "NDA & NA (II) 2027", "2027-09-19", None, 1, S_NDA),
    ("mht-cet", "exam", "MHT-CET 2027 attempt 1 — PCB group (tentative)", "2027-04-08", "2027-04-13", 0, S_MHTCET),
    ("mht-cet", "exam", "MHT-CET 2027 attempt 1 — PCM group (tentative)", "2027-04-16", "2027-04-26", 0, S_MHTCET),
    ("mht-cet", "exam", "MHT-CET 2027 attempt 2 — PCB group (tentative)", "2027-05-06", "2027-05-08", 0, S_MHTCET),
    ("mht-cet", "exam", "MHT-CET 2027 attempt 2 — PCM group (tentative)", "2027-05-10", "2027-05-15", 0, S_MHTCET),
]
# Specific placeholder rows (exam, exact title) superseded by a real event above
SUPERSEDED = [("jee-main", "JEE Main 2027 Session 1 registration")]
# Exams whose old placeholder dates are replaced (by kind)
REPLACE_KINDS = {}
for _e in EVENTS:
    REPLACE_KINDS.setdefault(_e[0], set()).add(_e[1])

# ---------- cut-offs ----------
S_IIT = "https://jeeprepmaster.com/iit-cutoff/"
S_NIT = "https://www.jeeinfo.in/branches/computer-science/"
S_CLAT_GEN = "https://suryalawacademy.co.in/blog/clat-cutoff/"
S_CLAT_CAT = "https://law.careers360.com/articles/clat-cut-off-ranks-2026-vs-2025-vs-2024-closing-ranks-for-three-years"
S_AIIMS = "https://medicine.careers360.com/articles/neet-2026-aiims-mbbs-round-3-expected-cutoff"

CSE = "Computer Science"
# (college_id, course-name match, exam, year, round, quota, {category: closing}, source)
# quota: AI = all-India, OS = other-state, HS = home-state
IIT_CSE = {  # JoSAA 2026 final round, gender-neutral, JEE Advanced CRL / category ranks
    "iitb": (67, 20, 62, 39, 16), "iitd": (128, 35, 108, 62, 28), "iitm": (151, 31, 96, 61, 27), "iitk": (283, 48, 158, 88, 43),
    "iitkgp": (509, 74, 258, 146, 73), "iitr": (587, 97, 312, 152, 79), "iith": (680, 86, 299, 168, 70), "iitg": (822, 122, 392, 201, 98),
    "iitbhu": (1439, 245, 601, 373, 170), "iiti": (1676, 271, 713, 394, 142), "iitgn": (2315, 316, 986, 503, 195),
    "iitrpr": (3214, 506, 1220, 711, 387), "iitp": (3635, 507, 1258, 775, 381), "iitj": (3755, 546, 1536, 871, 380),
    "iitmandi": (3762, 590, 1434, 856, 489), "iitism": (4167, 567, 1334, 780, 336), "iitbbs": (4899, 696, 1551, 899, 326),
    "iittp": (6030, 808, 1971, 1032, 405), "iitgoa": (7024, 896, 2234, 1439, 490), "iitjammu": (7218, 1030, 2662, 1318, 837),
    "iitpkd": (7625, 1018, 2432, 1317, 550), "iitdh": (8332, 1203, 2782, 1484, 589), "iitbhilai": (8886, 1219, 2815, 1464, 758),
}
NIT_CSE = {  # JoSAA 2026 final round, OPEN gender-neutral, JEE Main CRL: (other state, home state)
    "nitt": (1373, 4015), "nitk": (1954, 3331), "nitw": (2581, 4034), "nitrkl": (4266, 9635), "mnnit": (5375, 6770),
    "nitc": (5769, 8814), "mnit": (5868, 6143), "vnit": (7419, 8632), "nitdelhi": (8669, 10936), "nitkkr": (8701, 9766),
    "svnit": (9517, 9327), "nitjsr": (9574, 11833), "manit": (10512, 11922), "nitdgp": (12281, 17358), "nitj": (13411, 15803),
    "nith": (13866, 25076), "nits": (13993, 32817), "nitrr": (16439, 24183), "nitgoa": (16638, 26898), "nitp": (17282, 18862),
    "nitpy": (19869, 65630), "nituk": (22140, 34387), "nitap": (22225, 22031), "nitagartala": (24527, 81209),
    "nitsri": (27594, None), "nitmeghalaya": (28662, 127321),
}
IIIT_CSE = {  # JoSAA 2026 final round, OPEN gender-neutral, JEE Main CRL
    "iiitg": 8888, "iiitl": 9175, "iiitdmj": 15371, "iiitdmk": 20654, "iiitp": 21116, "iiitsri": 23052,
    "iiitn": 29369, "iiitkota": 31149, "iiitv": 31686, "pec": 15088,
}
CLAT_2026 = {  # CLAT 2026 final list (GEN from Surya Law, OBC/SC from Careers360; state-reserved ranks excluded)
    "nlsiu": (120, 1177, 3072), "nalsar": (168, 831, 3259), "wbnujs": (343, None, 3833), "nluj": (364, 1427, 4281),
    "gnlu": (398, 1952, 5343), "nliu": (459, 1966, 5713), "mnlu": (501, None, None), "rmlnlu": (799, None, None),
    "hnlu": (806, 2152, 7216), "nluo": (848, None, 9292), "rgnul": (1141, None, 10156), "nuals": (1158, None, None),
    "cnlu": (1235, None, None), "dsnlu": (1400, 2731, 11482), "mnlun": (1406, None, None), "tnnlu": (1552, 3252, 12188),
    "mnlua": (1820, None, None),
}
AIIMS_2025_R3 = {  # MCC NEET UG 2025 Round 3 closing AIR (GEN, OBC, EWS, SC, ST)
    "aiimsbhubaneswar": (785, None, None, None, 23884), "aiimsrishikesh": (816, None, 1715, None, 33497),
    "aiimsnagpur": (1030, None, 2023, None, None), "aiimspatna": (1939, 2705, None, None, 45416),
}


def cutoff_rows():
    rows = []
    cats5 = ("GEN", "EWS", "OBC-NCL", "SC", "ST")
    for cid, vals in IIT_CSE.items():
        rows.append((cid, CSE, "jee-advanced", 2026, 5, "AI", dict(zip(cats5, vals)), S_IIT))
    for cid, (os_, hs) in NIT_CSE.items():
        rows.append((cid, CSE, "jee-main", 2026, 5, "OS", {"GEN": os_}, S_NIT))
        if hs:
            rows.append((cid, CSE, "jee-main", 2026, 5, "HS", {"GEN": hs}, S_NIT))
    for cid, v in IIIT_CSE.items():
        rows.append((cid, CSE, "jee-main", 2026, 5, "AI", {"GEN": v}, S_NIT))
    for cid, (g, o, sc) in CLAT_2026.items():
        d = {"GEN": g}
        if o:
            d["OBC-NCL"] = o
        if sc:
            d["SC"] = sc
        rows.append((cid, "LL", "clat", 2026, 5, "AI", d, S_CLAT_GEN if len(d) == 1 else S_CLAT_CAT))
    for cid, (g, o, e, sc, st) in AIIMS_2025_R3.items():
        d = {k: v for k, v in zip(("GEN", "OBC-NCL", "EWS", "SC", "ST"), (g, o, e, sc, st)) if v}
        rows.append((cid, "MBBS", "neet-ug", 2025, 3, "AI", d, S_AIIMS))
    return rows


# ---------- fees (₹ lakh per year, tuition unless noted) ----------
F_IIT = "https://leverageedu.com/blog/iit-fees-for-btech"
F_NIT = "https://www.careers360.com/university/national-institute-of-technology-tiruchirappalli/fees"
F_AIIMS = "https://medicine.careers360.com/articles/aiims-mbbs-fees"
# (match: college type or id, course-name match or None, fee_lakh, note, source)
FEES = [
    ("type:IIT", "B.Tech", 2.0, "Tuition ₹1,00,000 a semester; waived fully below ₹1 lakh family income, 2/3 waived up to ₹5 lakh, and for SC/ST/PwD. Hostel extra.", F_IIT),
    ("type:IIT", "B.Des", 2.0, "Tuition as for IIT UG programmes; waivers as above. Hostel extra.", F_IIT),
    ("type:NIT", "B.Tech", 1.25, "Tuition ₹62,500 a semester (NIT Trichy, same across NITs); income-based remission and SC/ST waiver. Hostel extra.", F_NIT),
    ("type:AIIMS", "MBBS", 0.01628, "About ₹1,628 a year in total (tuition ₹1,350) — heavily subsidised.", F_AIIMS),
    ("nlsiu", None, 3.18, "Tuition and facilities ₹3,18,200 a year; housing about ₹1.3 lakh extra.", "https://law.careers360.com/articles/nlsiu-bangalore-fees-structure-for-ba-llb-and-llm"),
    ("nalsar", None, 1.80, "Tuition ₹1,65,000 + academic charges ₹15,000 (first year 2026-27); rises ₹5,000 a year. Hostel extra.",
     "https://nalsar.ac.in/images/2026/BA-LLB-Hons/3-Fee-Structure-B.A- LLB-Hons.pdf"),
    ("vitvellore", None, 1.95, "Group B tuition per year (2026-27); depends on fee category.", "https://vit.ac.in/admission/ug/fee-structure"),
]


# ---------- Maharashtra engineering: MHT-CET CAP 2026-27, GOPENS (state-level, Maharashtra candidates) ----------
S_CAP_PUNE = "https://collegepune.com/blog/mht-cet-cutoff-2026-for-pune-colleges-coep-pict-vit-pccoe-branch-wise-round-1-to-3"
S_CAP_EQX = "https://www.equationx.co.in/mht-cet-cutoff/"
# (college_id, programme as printed, [closing percentile by round], source). Single values from EquationX are
# "lowest percentile admitted across CAP Rounds I–IV" and are stored as round 4.
MHT_CET_CAP = [
    ("coep", "Computer Science and Engineering", [99.98, 99.97], S_CAP_PUNE),
    ("coep", "Artificial Intelligence and Machine Learning", [99.92, 99.92], S_CAP_PUNE),
    ("coep", "Electronics and Telecommunication Engineering", [99.84, 99.84, 99.89], S_CAP_PUNE),
    ("coep", "Electrical Engineering", [99.65, 99.63, 99.66], S_CAP_PUNE),
    ("coep", "Instrumentation and Control Engineering", [99.59, 99.59, 99.74], S_CAP_PUNE),
    ("coep", "Mechanical Engineering", [99.59, 99.55, 99.65], S_CAP_PUNE),
    ("coep", "Civil Engineering", [99.04, 99.46, 99.48], S_CAP_PUNE),
    ("pict", "Computer Engineering", [99.79, 99.77, 99.76], S_CAP_PUNE),
    ("pict", "Artificial Intelligence and Data Science", [99.76, 99.73, 99.71], S_CAP_PUNE),
    ("pict", "Information Technology", [99.68, 99.64, 99.62], S_CAP_PUNE),
    ("pict", "Electronics and Telecommunication Engineering", [99.45, 99.42, 99.40], S_CAP_PUNE),
    ("vit_pune", "Computer Engineering", [99.09, 99.07, 99.07], S_CAP_PUNE),
    ("vit_pune", "Information Technology", [98.70, 98.69, 98.69], S_CAP_PUNE),
    ("vit_pune", "Electronics and Telecommunication Engineering", [98.16, 98.56, 98.44], S_CAP_PUNE),
    ("vit_pune", "Mechanical Engineering", [97.68, 97.57, 98.00], S_CAP_PUNE),
    ("vit_pune", "Civil Engineering", [96.77, 96.44, 97.44], S_CAP_PUNE),
    ("vjti", "Computer Engineering", [99.99], S_CAP_EQX + "vjti-mumbai/"),
    ("vjti", "Information Technology", [99.96], S_CAP_EQX + "vjti-mumbai/"),
    ("vjti", "Electronics and Telecommunication Engineering", [99.89], S_CAP_EQX + "vjti-mumbai/"),
    ("vjti", "Electrical Engineering", [99.58], S_CAP_EQX + "vjti-mumbai/"),
    ("vjti", "Mechanical Engineering", [99.55], S_CAP_EQX + "vjti-mumbai/"),
    ("vjti", "Civil Engineering", [98.93], S_CAP_EQX + "vjti-mumbai/"),
    ("spit", "Computer Engineering", [99.80], S_CAP_EQX + "spit-mumbai/"),
    ("spit", "Computer Science and Engineering", [99.80], S_CAP_EQX + "spit-mumbai/"),
    ("spit", "Electronics and Telecommunication Engineering", [99.59], S_CAP_EQX + "spit-mumbai/"),
    ("wce", "Computer Science and Engineering", [99.54], S_CAP_EQX + "walchand-sangli/"),
    ("wce", "Information Technology", [99.38], S_CAP_EQX + "walchand-sangli/"),
    ("wce", "Electrical Engineering", [98.95], S_CAP_EQX + "walchand-sangli/"),
    ("wce", "Mechanical Engineering", [98.87], S_CAP_EQX + "walchand-sangli/"),
    ("wce", "Civil Engineering", [98.24], S_CAP_EQX + "walchand-sangli/"),
    ("gcoea", "Computer Science and Engineering", [97.38], S_CAP_EQX + "gcoe-amravati/"),
    ("gcoea", "Information Technology", [96.10], S_CAP_EQX + "gcoe-amravati/"),
    ("gcoea", "Electronics and Telecommunication Engineering", [95.21], S_CAP_EQX + "gcoe-amravati/"),
    ("gcoea", "Electrical Engineering", [93.62], S_CAP_EQX + "gcoe-amravati/"),
    ("gcoea", "Mechanical Engineering", [92.94], S_CAP_EQX + "gcoe-amravati/"),
    ("gcoea", "Civil Engineering", [91.79], S_CAP_EQX + "gcoe-amravati/"),
    ("djsce", "Computer Engineering", [99.78], S_CAP_EQX + "dj-sanghvi-mumbai/"),
    ("djsce", "Artificial Intelligence and Data Science", [99.57], S_CAP_EQX + "dj-sanghvi-mumbai/"),
    ("djsce", "Information Technology", [99.44], S_CAP_EQX + "dj-sanghvi-mumbai/"),
    ("djsce", "Electronics and Telecommunication Engineering", [99.08], S_CAP_EQX + "dj-sanghvi-mumbai/"),
    ("djsce", "Mechanical Engineering", [98.52], S_CAP_EQX + "dj-sanghvi-mumbai/"),
    ("gecasb", "Computer Science and Engineering", [97.32], S_CAP_EQX),
    ("ictmumbai", "Food Engineering and Technology", [99.81], S_CAP_EQX),
]

# ---------- Maharashtra MBBS, state quota (85%), 2026, OPEN, NEET AIR, rounds 1-2 ----------
S_MH_MED = "https://shivalearning.com/maharashtra-neet-counselling-mbbs-seat/"
MH_MBBS_2026 = {"gsmc": [1997, 2859], "bjmc": [5364, 6825], "gmcmumbai": [6376, 8317], "gmcnagpur": [10502, 12429]}
