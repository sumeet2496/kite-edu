import re
"""Starter data: the 15 exams the plan says to start with, Maharashtra + national
counselling routes, sample colleges, cut-offs, scholarships, notices and portal field maps.

IMPORTANT: everything here is STARTER data, flagged is_sample=1 / confirmed=0.
Dates are *expected* windows based on past cycles, not 2027 notices. The data team
must check each record against the official 2027 information bulletin and approve it
in the admin CMS (which flips is_sample / confirmed). Cut-off numbers are synthetic
placeholders so the counselling modeller can be exercised; replace them with the
public JoSAA / MCC / CSAS / State CET result files before showing them to students.
"""
import json
import random

from . import db

PHOTO_STD = {
    "photo": {"min_kb": 10, "max_kb": 200, "width": 200, "height": 230, "format": "JPEG"},
    "signature": {"min_kb": 4, "max_kb": 30, "width": 280, "height": 90, "format": "JPEG"},
}

EXAMS = [
    # id, name, body, category, url, fee, eligibility summary, documents
    ("jee-main", "JEE Main", "NTA", "engineering", "https://jeemain.nta.nic.in",
     "About ₹1,000 (General, boys), lower for girls and reserved categories",
     "Class 12 (or appearing) with Physics and Mathematics plus one of Chemistry/Biology/Biotechnology/Technical vocational subject. No age limit; can be taken in 3 consecutive years.",
     ["Photo", "Signature", "Class 10 marksheet", "Category certificate (if applicable)", "PwD certificate (if applicable)"]),
    ("jee-advanced", "JEE Advanced", "IITs (organising IIT rotates)", "engineering", "https://jeeadv.ac.in",
     "About ₹3,200 (General), lower for girls and SC/ST/PwD",
     "Among the top ~2.5 lakh in JEE Main (BE/BTech paper). Born on or after 1 October five years before (5 years relaxation for SC/ST/PwD). At most 2 attempts in consecutive years. IIT admission also needs 75% in Class 12 (65% SC/ST/PwD) or top 20 percentile of the board.",
     ["JEE Main admit card", "Photo", "Signature", "Category certificate", "Class 10 certificate (DOB)"]),
    ("neet-ug", "NEET UG", "NTA", "medicine", "https://neet.nta.nic.in",
     "About ₹1,700 (General), lower for reserved categories",
     "Class 12 with Physics, Chemistry, Biology/Biotechnology and English. 50% in PCB for General (45% General-PwD, 40% SC/ST/OBC). At least 17 years old on 31 December of the admission year.",
     ["Passport photo", "Postcard-size photo", "Signature", "Left thumb impression", "Class 10 certificate", "Category certificate", "Citizenship/Domicile proof"]),
    ("cuet-ug", "CUET UG", "NTA", "general", "https://cuet.nta.nic.in",
     "About ₹1,000 for up to 3 subjects (General)",
     "Class 12 pass or appearing, any stream. Each university sets its own programme eligibility (for example subject combinations and minimum marks for Delhi University courses).",
     ["Photo", "Signature", "Category certificate (if applicable)"]),
    ("mht-cet", "MHT-CET", "State CET Cell, Maharashtra", "engineering", "https://cetcell.mahacet.org",
     "About ₹800 per group (Open), ₹600 (reserved, Maharashtra)",
     "Class 12 with Physics and Mathematics plus Chemistry/Biotech/Biology/Technical subject; 45% in those subjects (40% for Maharashtra reserved categories and PwD) for engineering. PCB group for pharmacy and agriculture courses.",
     ["Photo", "Signature", "Domicile certificate", "Caste certificate", "Caste validity certificate", "Non-creamy layer certificate", "EWS certificate"]),
    ("bitsat", "BITSAT", "BITS Pilani", "engineering", "https://www.bitsadmission.com",
     "About ₹3,500 (boys), ₹3,000 (girls)",
     "Class 12 with Physics, Chemistry, Mathematics; at least 75% aggregate in PCM with at least 60% in each subject.",
     ["Photo", "Signature", "Class 12 marksheet at admission"]),
    ("clat", "CLAT", "Consortium of NLUs", "law", "https://consortiumofnlus.ac.in",
     "About ₹4,000 (General), ₹3,500 (SC/ST/BPL)",
     "Class 12 with 45% (40% SC/ST). No upper age limit.",
     ["Photo", "Signature", "Category certificate"]),
    ("ipmat-indore", "IPMAT Indore", "IIM Indore", "management", "https://www.iimidr.ac.in",
     "About ₹4,500 (General), lower for SC/ST/PwD",
     "60% in Class 10 and Class 12 (55% SC/ST/PwD). Age limit applies (about 20 years; relaxation for SC/ST/PwD).",
     ["Photo", "Signature", "Class 10 marksheet", "Category certificate"]),
    ("uceed", "UCEED", "IIT Bombay", "design", "https://www.uceed.iitb.ac.in",
     "About ₹4,000 (General), half for women and SC/ST/PwD",
     "Class 12 any stream. Born on or after 1 October about 24 years before the exam (5 years relaxation SC/ST/PwD). Two consecutive attempts.",
     ["Photo", "Signature", "Category certificate"]),
    ("nid-dat", "NID DAT (B.Des)", "National Institute of Design", "design", "https://admissions.nid.edu",
     "About ₹3,000 (General)",
     "Class 12 any stream. Upper age limit about 20 years (3 years relaxation for reserved categories).",
     ["Photo", "Signature", "Category certificate"]),
    ("nift", "NIFT Entrance (B.Des)", "NIFT", "design", "https://www.nift.ac.in",
     "About ₹3,000 (General)",
     "Class 12 any stream. Maximum age about 24 years on 1 August (5 years relaxation SC/ST/PwD).",
     ["Photo", "Signature", "Category certificate"]),
    ("ashoka", "Ashoka University (UG admissions)", "Ashoka University", "liberal-arts", "https://www.ashoka.edu.in",
     "Application fee varies by round",
     "Class 12 any stream; holistic review of essays, school record and interview.",
     ["Class 10 and 11 marksheets", "Essays", "Recommendation letter"]),
    ("flame", "FLAME University (FEAT)", "FLAME University", "liberal-arts", "https://www.flame.edu.in",
     "Application fee varies",
     "Class 12 any stream; FEAT or accepted scores, plus personal interview.",
     ["Marksheets", "Statement of purpose"]),
    ("krea", "Krea University (UG)", "Krea University", "liberal-arts", "https://krea.edu.in",
     "Application fee varies",
     "Class 12 any stream; Krea Immersive Assessment and interview.",
     ["Marksheets", "Essays"]),
    ("plaksha", "Plaksha University (B.Tech)", "Plaksha University", "engineering", "https://plaksha.edu.in",
     "Application fee varies",
     "Class 12 with Physics and Mathematics; holistic review with JEE/SAT/own assessment and interview.",
     ["Marksheets", "Essays"]),
]

# More entrance exams: official links and eligibility summaries only. No dates until the
# data team adds them from the official notice.
SEE = "See the official information bulletin"
EXAMS += [
    ("nata", "NATA (Architecture)", "Council of Architecture", "architecture", "https://www.nata.in", SEE,
     "Class 12 with Physics, Chemistry and Mathematics (or diploma with Maths) for B.Arch; check the CoA minimum marks for the year.", ["Photo", "Signature"]),
    ("nda", "NDA & NA (UPSC)", "UPSC", "defence", "https://upsc.gov.in",
     "Small fee; exemptions for SC/ST and women", "Unmarried candidates of the notified age range (about 16.5–19.5 years). Army wing: any stream; Air Force and Navy wings: Physics and Maths in Class 12. SSB interview and medical standards follow.", ["Photo", "Signature", "Photo ID"]),
    ("imu-cet", "IMU CET (Merchant Navy)", "Indian Maritime University", "engineering", "https://www.imu.edu.in", SEE,
     "Class 12 with PCM (minimum aggregate and English marks apply); age limits and medical fitness for sea-going courses.", ["Photo", "Signature"]),
    ("nchm-jee", "NCHM JEE (Hotel Management)", "NTA / NCHMCT", "hospitality", "https://exams.nta.ac.in/NCHM/", SEE,
     "Class 12 in any stream with English as a subject; age limit applies for some categories.", ["Photo", "Signature"]),
    ("ailet", "AILET (NLU Delhi)", "National Law University Delhi", "law", "https://nationallawuniversitydelhi.in", SEE,
     "Class 12 with the minimum percentage set by NLU Delhi (about 45% General, relaxation for reserved categories).", ["Photo", "Signature"]),
    ("iiser-iat", "IISER Aptitude Test (IAT)", "IISERs", "science", "https://www.iiseradmission.in", SEE,
     "Class 12 science stream with the minimum aggregate notified (around 60% General, relaxation for reserved categories).", ["Photo", "Signature"]),
    ("nest", "NEST (NISER and UM-DAE CEBS)", "NISER / CEBS", "science", "https://www.nestexam.in", SEE,
     "Class 12 science stream with the minimum aggregate notified (around 60% General).", ["Photo", "Signature"]),
    ("isi", "ISI Admission Test (B.Stat / B.Math)", "Indian Statistical Institute", "science", "https://www.isical.ac.in", SEE,
     "Class 12 with Mathematics and English.", ["Photo", "Signature"]),
    ("cmi", "CMI Entrance (B.Sc Maths, CS, Physics)", "Chennai Mathematical Institute", "science", "https://www.cmi.ac.in", SEE,
     "Class 12 with Mathematics.", ["Photo"]),
    ("ncet", "NCET (Integrated Teacher Education)", "NTA", "education", "https://exams.nta.ac.in/NCET/", SEE,
     "Class 12 pass or appearing in any stream; institutes may set minimum marks.", ["Photo", "Signature"]),
    ("ca-foundation", "CA Foundation", "ICAI", "commerce", "https://www.icai.org", SEE,
     "Class 12 pass or appearing (register for Foundation as per ICAI rules); any stream.", ["Class 12 marksheet", "Photo"]),
    ("cseet", "CSEET (Company Secretary)", "ICSI", "commerce", "https://www.icsi.edu", SEE,
     "Class 12 pass or appearing, any stream.", ["Photo", "Signature"]),
    ("cma-foundation", "CMA Foundation", "ICMAI", "commerce", "https://icmai.in", SEE,
     "Class 12 pass or appearing, any stream.", ["Photo", "Signature"]),
    ("acet", "ACET (Actuarial)", "Institute of Actuaries of India", "commerce", "https://www.actuariesindia.org", SEE,
     "Class 12 pass or appearing; strong Maths recommended.", ["Photo", "ID"]),
    ("comedk", "COMEDK UGET", "COMEDK", "engineering", "https://www.comedk.org", SEE,
     "Class 12 with PCM and the minimum aggregate notified (about 45% General).", ["Photo", "Signature"]),
    ("kcet", "KCET (Karnataka)", "Karnataka Examinations Authority", "engineering", "https://cetonline.karnataka.gov.in/kea/", SEE,
     "Class 12 with PCM/PCB as needed; Karnataka eligibility rules for government seats.", ["Photo", "Signature", "Study certificate"]),
    ("wbjee", "WBJEE (West Bengal)", "WBJEE Board", "engineering", "https://wbjeeb.nic.in", SEE,
     "Class 12 with Physics and Maths plus Chemistry/Biology/Biotech/Computer Science; domicile rules for state seats.", ["Photo", "Signature"]),
    ("ts-eapcet", "TS EAPCET (Telangana)", "TSCHE / JNTU Hyderabad", "engineering", "https://eapcet.tsche.ac.in", SEE,
     "Class 12 with PCM (engineering) or PCB (agriculture/pharmacy); local-area rules apply.", ["Photo", "Signature"]),
    ("ap-eapcet", "AP EAPCET (Andhra Pradesh)", "APSCHE", "engineering", "https://cets.apsche.ap.gov.in", SEE,
     "Class 12 with PCM or PCB; local-area rules apply.", ["Photo", "Signature"]),
    ("viteee", "VITEEE", "VIT University", "engineering", "https://viteee.vit.ac.in", SEE,
     "Class 12 with PCM or PCB (for some programmes) and the minimum aggregate notified.", ["Photo", "Signature"]),
    ("srmjeee", "SRMJEEE", "SRM Institute of Science and Technology", "engineering", "https://www.srmist.edu.in", SEE,
     "Class 12 with PCM (and minimum marks notified).", ["Photo", "Signature"]),
    ("met", "MET (Manipal)", "Manipal Academy of Higher Education", "engineering", "https://manipal.edu", SEE,
     "Class 12 with PCM and the minimum aggregate notified.", ["Photo", "Signature"]),
    ("ipu-cet", "IPU CET (GGSIPU Delhi)", "Guru Gobind Singh Indraprastha University", "general", "https://ipu.ac.in", SEE,
     "Programme-wise eligibility; many programmes now admit via CUET/JEE scores.", ["Photo", "Signature"]),
    ("npat", "NPAT (NMIMS)", "NMIMS", "management", "https://www.npat.in", SEE,
     "Class 12 with the minimum aggregate notified; any stream for most programmes.", ["Photo", "Signature"]),
    ("set-symbiosis", "SET (Symbiosis)", "Symbiosis International University", "management", "https://www.set-test.org", SEE,
     "Class 12 with the minimum aggregate notified (about 50% General).", ["Photo", "Signature"]),
    ("ipmat-rohtak", "IPMAT Rohtak", "IIM Rohtak", "management", "https://www.iimrohtak.ac.in", SEE,
     "Class 10 and 12 minimum marks and age limit as notified.", ["Photo", "Signature"]),
    ("jipmat", "JIPMAT (IIM Bodh Gaya and Jammu)", "NTA", "management", "https://exams.nta.ac.in/JIPMAT/", SEE,
     "Class 12 (any stream) with minimum marks as notified.", ["Photo", "Signature"]),
    ("mh-cet-law", "MAH-LLB 5-year CET", "State CET Cell, Maharashtra", "law", "https://cetcell.mahacet.org", SEE,
     "Class 12 with the minimum aggregate notified (about 45% Open).", ["Photo", "Signature", "Domicile certificate"]),
    ("mah-bba-bca-cet", "MAH BBA/BCA/BMS CET", "State CET Cell, Maharashtra", "management", "https://cetcell.mahacet.org", SEE,
     "Class 12 any stream with the minimum aggregate notified.", ["Photo", "Signature"]),
]
EXTRA_RULES = [
    ("exam", "nata", {"all": [{"field": "subjects", "has_all": ["Physics", "Mathematics"]}]}, "B.Arch needs Physics and Mathematics in Class 12.", "https://www.nata.in"),
    ("exam", "imu-cet", {"all": [{"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]}]}, "Needs PCM in Class 12.", "https://www.imu.edu.in"),
    ("exam", "iiser-iat", {"all": [{"field": "stream", "in": ["PCM", "PCB", "PCMB"]}]}, "Science stream needed.", "https://www.iiseradmission.in"),
    ("exam", "nest", {"all": [{"field": "stream", "in": ["PCM", "PCB", "PCMB"]}]}, "Science stream needed.", "https://www.nestexam.in"),
    ("exam", "isi", {"all": [{"field": "subjects", "has_all": ["Mathematics"]}]}, "Needs Mathematics in Class 12.", "https://www.isical.ac.in"),
    ("exam", "cmi", {"all": [{"field": "subjects", "has_all": ["Mathematics"]}]}, "Needs Mathematics in Class 12.", "https://www.cmi.ac.in"),
    ("exam", "comedk", {"all": [{"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]}, {"field": "marks_pcm", "gte": 45, "by_category": {"SC": 40, "ST": 40, "OBC-NCL": 40}}]}, "PCM with about 45% (40% reserved).", "https://www.comedk.org"),
    ("exam", "kcet", {"all": [{"field": "domicile_state", "eq": "Karnataka", "soft": True}]}, "Government seats follow Karnataka eligibility rules.", "https://cetonline.karnataka.gov.in/kea/"),
    ("exam", "wbjee", {"all": [{"field": "subjects", "has_all": ["Physics", "Mathematics"]}, {"field": "domicile_state", "eq": "West Bengal", "soft": True}]}, "Physics and Maths; state seats for West Bengal domicile.", "https://wbjeeb.nic.in"),
    ("exam", "ts-eapcet", {"all": [{"field": "domicile_state", "eq": "Telangana", "soft": True}]}, "Local-area rules for Telangana.", "https://eapcet.tsche.ac.in"),
    ("exam", "ap-eapcet", {"all": [{"field": "domicile_state", "eq": "Andhra Pradesh", "soft": True}]}, "Local-area rules for Andhra Pradesh.", "https://cets.apsche.ap.gov.in"),
    ("exam", "viteee", {"all": [{"field": "stream", "in": ["PCM", "PCB", "PCMB"]}]}, "Science stream needed.", "https://viteee.vit.ac.in"),
    ("exam", "srmjeee", {"all": [{"field": "subjects", "has_all": ["Physics", "Mathematics"]}]}, "Physics and Maths needed.", "https://www.srmist.edu.in"),
    ("exam", "met", {"all": [{"field": "subjects", "has_all": ["Physics", "Mathematics"]}]}, "Physics and Maths for B.Tech.", "https://manipal.edu"),
    ("exam", "mh-cet-law", {"all": [{"field": "marks_12", "gte": 45, "by_category": {"SC": 40, "ST": 40, "OBC-NCL": 42, "EWS": 45}}]}, "About 45% in Class 12 (relaxation for reserved).", "https://cetcell.mahacet.org"),
    ("exam", "ailet", {"all": [{"field": "marks_12", "gte": 45, "by_category": {"SC": 40, "ST": 40}}]}, "About 45% in Class 12.", "https://nationallawuniversitydelhi.in"),
]

# (exam_id, kind, title, date, end_date)  — EXPECTED windows from past cycles, confirmed=0
EVENTS = [
    ("jee-main", "registration_close", "JEE Main 2027 Session 1 registration", "2026-10-31", "2026-11-27"),
    ("jee-main", "exam", "JEE Main 2027 Session 1 exam window", "2027-01-21", "2027-01-30"),
    ("jee-main", "result", "JEE Main Session 1 result", "2027-02-12", None),
    ("jee-main", "registration_close", "JEE Main Session 2 registration", "2027-02-01", "2027-02-25"),
    ("jee-main", "exam", "JEE Main 2027 Session 2 exam window", "2027-04-01", "2027-04-10"),
    ("jee-main", "result", "JEE Main Session 2 result and ranks", "2027-04-20", None),
    ("jee-advanced", "registration_close", "JEE Advanced 2027 registration", "2027-04-23", "2027-05-02"),
    ("jee-advanced", "admit_card", "JEE Advanced admit card", "2027-05-12", None),
    ("jee-advanced", "exam", "JEE Advanced 2027 exam", "2027-05-23", None),
    ("jee-advanced", "result", "JEE Advanced result", "2027-06-01", None),
    ("jee-advanced", "counselling", "JoSAA 2027 registration and choice filling", "2027-06-03", "2027-06-12"),
    ("neet-ug", "registration_close", "NEET UG 2027 registration", "2027-02-07", "2027-03-07"),
    ("neet-ug", "correction", "NEET UG correction window", "2027-03-09", "2027-03-11"),
    ("neet-ug", "admit_card", "NEET UG admit card", "2027-04-26", None),
    ("neet-ug", "exam", "NEET UG 2027 exam", "2027-05-02", None),
    ("neet-ug", "result", "NEET UG result", "2027-06-14", None),
    ("neet-ug", "counselling", "MCC All-India quota counselling round 1", "2027-07-21", "2027-07-31"),
    ("cuet-ug", "registration_close", "CUET UG 2027 registration", "2027-03-01", "2027-03-31"),
    ("cuet-ug", "exam", "CUET UG 2027 exam window", "2027-05-13", "2027-06-03"),
    ("cuet-ug", "result", "CUET UG result", "2027-07-04", None),
    ("cuet-ug", "counselling", "Delhi University CSAS phase 2", "2027-07-08", "2027-07-20"),
    ("mht-cet", "registration_close", "MHT-CET 2027 registration", "2027-01-05", "2027-02-28"),
    ("mht-cet", "exam", "MHT-CET PCM group exam window", "2027-04-19", "2027-04-27"),
    ("mht-cet", "result", "MHT-CET result", "2027-06-16", None),
    ("mht-cet", "counselling", "Maharashtra engineering CAP registration", "2027-06-28", "2027-07-10"),
    ("bitsat", "registration_close", "BITSAT 2027 registration", "2027-01-15", "2027-04-15"),
    ("bitsat", "exam", "BITSAT Session 1", "2027-05-24", "2027-05-28"),
    ("bitsat", "exam", "BITSAT Session 2", "2027-06-22", "2027-06-26"),
    ("clat", "result", "CLAT 2027 result", "2026-12-16", None),
    ("clat", "counselling", "CLAT 2027 NLU counselling registration", "2026-12-17", "2027-01-05"),
    ("clat", "registration_close", "CLAT 2028 registration", "2027-08-01", "2027-10-31"),
    ("clat", "exam", "CLAT 2028 exam", "2027-12-05", None),
    ("ipmat-indore", "registration_close", "IPMAT Indore 2027 registration", "2027-02-15", "2027-04-15"),
    ("ipmat-indore", "exam", "IPMAT Indore 2027 exam", "2027-05-15", None),
    ("uceed", "exam", "UCEED 2027 exam", "2027-01-17", None),
    ("uceed", "result", "UCEED 2027 result", "2027-03-09", None),
    ("nid-dat", "registration_close", "NID DAT 2027 registration closes", "2026-12-12", None),
    ("nid-dat", "exam", "NID DAT 2027 prelims", "2027-01-04", None),
    ("nift", "registration_close", "NIFT 2027 registration closes", "2027-01-06", None),
    ("nift", "exam", "NIFT 2027 entrance exam", "2027-02-08", None),
    ("ashoka", "registration_close", "Ashoka UG Round 2 application deadline", "2027-01-15", None),
    ("ashoka", "registration_close", "Ashoka UG Round 3 application deadline", "2027-03-15", None),
    ("flame", "registration_close", "FLAME UG application round deadline", "2027-01-31", None),
    ("krea", "registration_close", "Krea UG application round deadline", "2027-02-15", None),
    ("plaksha", "registration_close", "Plaksha B.Tech application round deadline", "2027-02-28", None),
]

RESERVED_LOW = {"SC": 65, "ST": 65, "PWD": 65}

RULES = [
    ("exam", "jee-main", {"all": [{"field": "subjects", "has_all": ["Physics", "Mathematics"]}]},
     "Needs Physics and Mathematics in Class 12.", "https://jeemain.nta.nic.in"),
    ("exam", "jee-advanced", {"all": [
        {"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]},
        {"field": "dob", "on_or_after": "{year-25}-10-01", "relax_years": {"SC": 5, "ST": 5, "PWD": 5}}]},
     "Needs PCM, a JEE Main rank in the top ~2.5 lakh, and the age rule (born on or after 1 Oct, 25 years before the exam year; 5 years relaxation SC/ST/PwD).",
     "https://jeeadv.ac.in"),
    ("college_route", "JoSAA-IIT", {"all": [{"field": "marks_12", "gte": 75, "by_category": RESERVED_LOW}]},
     "IITs need 75% in Class 12 (65% for SC/ST/PwD) or top 20 percentile of your board.", "https://josaa.nic.in"),
    ("college_route", "JoSAA", {"all": [{"field": "marks_12", "gte": 75, "by_category": RESERVED_LOW}]},
     "NITs, IIITs and GFTIs need 75% in Class 12 (65% for SC/ST/PwD) or top 20 percentile of your board.", "https://josaa.nic.in"),
    ("exam", "neet-ug", {"all": [
        {"field": "subjects", "has_all": ["Physics", "Chemistry", "Biology"]},
        {"field": "marks_pcb", "gte": 50, "by_category": {"SC": 40, "ST": 40, "OBC-NCL": 40, "PWD": 45}},
        {"field": "age_on", "date": "{year}-12-31", "gte": 17}]},
     "Needs PCB + English, 50% in PCB (40% SC/ST/OBC, 45% PwD), and age 17 by 31 December.", "https://neet.nta.nic.in"),
    ("exam", "cuet-ug", {"all": []}, "Open to Class 12 students of any stream.", "https://cuet.nta.nic.in"),
    ("exam", "mht-cet", {"all": [
        {"field": "subjects", "has_all": ["Physics", "Chemistry"]},
        {"field": "subjects", "has_any": ["Mathematics", "Biology"]}]},
     "PCM group for engineering (45% in PCM, 40% for Maharashtra reserved categories); PCB group for pharmacy and agriculture.", "https://cetcell.mahacet.org"),
    ("college_route", "MHT-CET CAP", {"all": [{"field": "domicile_state", "eq": "Maharashtra", "soft": True}]},
     "Most CAP seats are for Maharashtra-domicile candidates (about 15% All-India seats are open to others via JEE Main).", "https://cetcell.mahacet.org"),
    ("exam", "bitsat", {"all": [
        {"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]},
        {"field": "marks_pcm", "gte": 75}]},
     "Needs 75% aggregate in PCM with 60% in each subject.", "https://www.bitsadmission.com"),
    ("exam", "clat", {"all": [{"field": "marks_12", "gte": 45, "by_category": {"SC": 40, "ST": 40}}]},
     "Needs 45% in Class 12 (40% SC/ST).", "https://consortiumofnlus.ac.in"),
    ("exam", "ipmat-indore", {"all": [
        {"field": "marks_10", "gte": 60, "by_category": {"SC": 55, "ST": 55, "PWD": 55}},
        {"field": "marks_12", "gte": 60, "by_category": {"SC": 55, "ST": 55, "PWD": 55}},
        {"field": "dob", "on_or_after": "{year-20}-08-01", "relax_years": {"SC": 5, "ST": 5, "PWD": 5}}]},
     "Needs 60% in Class 10 and 12 (55% SC/ST/PwD) and the age limit.", "https://www.iimidr.ac.in"),
    ("exam", "uceed", {"all": [{"field": "dob", "on_or_after": "{year-24}-10-01", "relax_years": {"SC": 5, "ST": 5, "PWD": 5}}]},
     "Any stream; age rule applies.", "https://www.uceed.iitb.ac.in"),
    ("exam", "nid-dat", {"all": [{"field": "dob", "on_or_after": "{year-20}-07-01", "relax_years": {"SC": 3, "ST": 3, "OBC-NCL": 3, "PWD": 3}}]},
     "Any stream; upper age limit about 20 (relaxation for reserved categories).", "https://admissions.nid.edu"),
    ("exam", "nift", {"all": [{"field": "dob", "on_or_after": "{year-24}-08-01", "relax_years": {"SC": 5, "ST": 5, "PWD": 5}}]},
     "Any stream; maximum age about 24 on 1 August.", "https://www.nift.ac.in"),
    ("exam", "ashoka", {"all": []}, "Any stream; holistic admission.", "https://www.ashoka.edu.in"),
    ("exam", "flame", {"all": []}, "Any stream; holistic admission.", "https://www.flame.edu.in"),
    ("exam", "krea", {"all": []}, "Any stream; holistic admission.", "https://krea.edu.in"),
    ("exam", "plaksha", {"all": [{"field": "subjects", "has_all": ["Physics", "Mathematics"]}]},
     "Needs Physics and Mathematics.", "https://plaksha.edu.in"),
]

# college: id, name, city, state, type, nirf, website ; courses: (name, goal, route, exam, seats, fee, metric, base_closing)
COLLEGES = [
    ("iitb", "IIT Bombay", "Mumbai", "Maharashtra", "IIT", 3, "https://www.iitb.ac.in", [
        ("B.Tech Computer Science and Engineering", "engineering", "JoSAA-IIT", "jee-advanced", 180, 2.3, "rank", 68),
        ("B.Tech Mechanical Engineering", "engineering", "JoSAA-IIT", "jee-advanced", 160, 2.3, "rank", 1650),
        ("B.Des", "design", "UCEED", "uceed", 37, 2.3, "rank", 40)]),
    ("iitd", "IIT Delhi", "New Delhi", "Delhi", "IIT", 2, "https://home.iitd.ac.in", [
        ("B.Tech Computer Science and Engineering", "engineering", "JoSAA-IIT", "jee-advanced", 150, 2.3, "rank", 115),
        ("B.Tech Civil Engineering", "engineering", "JoSAA-IIT", "jee-advanced", 120, 2.3, "rank", 4300)]),
    ("iitm", "IIT Madras", "Chennai", "Tamil Nadu", "IIT", 1, "https://www.iitm.ac.in", [
        ("B.Tech Electrical Engineering", "engineering", "JoSAA-IIT", "jee-advanced", 130, 2.3, "rank", 820)]),
    ("iitkgp", "IIT Kharagpur", "Kharagpur", "West Bengal", "IIT", 5, "https://www.iitkgp.ac.in", [
        ("B.Tech Computer Science and Engineering", "engineering", "JoSAA-IIT", "jee-advanced", 160, 2.3, "rank", 400),
        ("B.Tech Chemical Engineering", "engineering", "JoSAA-IIT", "jee-advanced", 120, 2.3, "rank", 5600)]),
    ("nitt", "NIT Tiruchirappalli", "Tiruchirappalli", "Tamil Nadu", "NIT", 9, "https://www.nitt.edu", [
        ("B.Tech Computer Science and Engineering", "engineering", "JoSAA", "jee-main", 120, 1.6, "rank", 1100),
        ("B.Tech Mechanical Engineering", "engineering", "JoSAA", "jee-main", 120, 1.6, "rank", 7800)]),
    ("nitk", "NIT Karnataka Surathkal", "Mangaluru", "Karnataka", "NIT", 12, "https://www.nitk.ac.in", [
        ("B.Tech Computer Science and Engineering", "engineering", "JoSAA", "jee-main", 140, 1.6, "rank", 1700)]),
    ("vnit", "VNIT Nagpur", "Nagpur", "Maharashtra", "NIT", 35, "https://vnit.ac.in", [
        ("B.Tech Computer Science and Engineering", "engineering", "JoSAA", "jee-main", 120, 1.5, "rank", 5600),
        ("B.Tech Electronics and Communication", "engineering", "JoSAA", "jee-main", 120, 1.5, "rank", 9800),
        ("B.Tech Civil Engineering", "engineering", "JoSAA", "jee-main", 120, 1.5, "rank", 26000)]),
    ("iiita", "IIIT Allahabad", "Prayagraj", "Uttar Pradesh", "IIIT", 85, "https://www.iiita.ac.in", [
        ("B.Tech Information Technology", "engineering", "JoSAA", "jee-main", 300, 1.7, "rank", 7000)]),
    ("coep", "COEP Technological University", "Pune", "Maharashtra", "State", 70, "https://www.coeptech.ac.in", [
        ("B.Tech Computer Engineering", "engineering", "MHT-CET CAP", "mht-cet", 120, 0.9, "percentile", 99.75),
        ("B.Tech Mechanical Engineering", "engineering", "MHT-CET CAP", "mht-cet", 120, 0.9, "percentile", 99.0)]),
    ("vjti", "VJTI Mumbai", "Mumbai", "Maharashtra", "State", 80, "https://vjti.ac.in", [
        ("B.Tech Computer Engineering", "engineering", "MHT-CET CAP", "mht-cet", 120, 0.9, "percentile", 99.8),
        ("B.Tech Electrical Engineering", "engineering", "MHT-CET CAP", "mht-cet", 60, 0.9, "percentile", 98.6)]),
    ("pict", "Pune Institute of Computer Technology", "Pune", "Maharashtra", "Private", None, "https://pict.edu", [
        ("B.E. Computer Engineering", "engineering", "MHT-CET CAP", "mht-cet", 240, 1.0, "percentile", 99.4)]),
    ("wce", "Walchand College of Engineering", "Sangli", "Maharashtra", "State", None, "https://www.walchandsangli.ac.in", [
        ("B.Tech Computer Science and Engineering", "engineering", "MHT-CET CAP", "mht-cet", 120, 0.9, "percentile", 98.5)]),
    ("bits", "BITS Pilani", "Pilani", "Rajasthan", "Private", 20, "https://www.bits-pilani.ac.in", [
        ("B.E. Computer Science", "engineering", "BITSAT", "bitsat", 150, 5.5, "score", 320),
        ("B.E. Mechanical", "engineering", "BITSAT", "bitsat", 120, 5.5, "score", 260)]),
    ("aiims-delhi", "AIIMS New Delhi", "New Delhi", "Delhi", "AIIMS", 1, "https://www.aiims.edu", [
        ("MBBS", "medicine", "MCC", "neet-ug", 132, 0.02, "rank", 55)]),
    ("mamc", "Maulana Azad Medical College", "New Delhi", "Delhi", "Medical", None, "https://www.mamc.ac.in", [
        ("MBBS", "medicine", "MCC", "neet-ug", 250, 0.05, "rank", 150)]),
    ("gsmc", "Seth GS Medical College", "Mumbai", "Maharashtra", "Medical", None, "https://www.kem.edu", [
        ("MBBS", "medicine", "MCC", "neet-ug", 250, 0.6, "rank", 900)]),
    ("bjmc", "BJ Government Medical College", "Pune", "Maharashtra", "Medical", None, "https://bjmcpune.org", [
        ("MBBS", "medicine", "MCC", "neet-ug", 250, 0.6, "rank", 1600)]),
    ("srcc", "Shri Ram College of Commerce (DU)", "New Delhi", "Delhi", "Central University", None, "https://www.srcc.edu", [
        ("B.Com (Hons)", "commerce", "CSAS", "cuet-ug", 700, 0.3, "score", 780)]),
    ("hindu", "Hindu College (DU)", "New Delhi", "Delhi", "Central University", None, "https://hinducollege.ac.in", [
        ("B.A. (Hons) Political Science", "liberal-arts", "CSAS", "cuet-ug", 60, 0.2, "score", 770),
        ("B.Sc (Hons) Physics", "science", "CSAS", "cuet-ug", 60, 0.2, "score", 720)]),
    ("miranda", "Miranda House (DU)", "New Delhi", "Delhi", "Central University", None, "https://www.mirandahouse.ac.in", [
        ("B.A. (Hons) Economics", "commerce", "CSAS", "cuet-ug", 50, 0.2, "score", 765)]),
    ("nlsiu", "NLSIU Bengaluru", "Bengaluru", "Karnataka", "NLU", 1, "https://www.nls.ac.in", [
        ("B.A. LL.B (Hons)", "law", "CLAT", "clat", 180, 3.5, "rank", 110)]),
    ("nalsar", "NALSAR Hyderabad", "Hyderabad", "Telangana", "NLU", 3, "https://www.nalsar.ac.in", [
        ("B.A. LL.B (Hons)", "law", "CLAT", "clat", 120, 3.0, "rank", 250)]),
    ("mnlu", "MNLU Mumbai", "Mumbai", "Maharashtra", "NLU", None, "https://mnlumumbai.edu.in", [
        ("B.A. LL.B (Hons)", "law", "CLAT", "clat", 120, 2.6, "rank", 900)]),
    ("iimi", "IIM Indore", "Indore", "Madhya Pradesh", "IIM", None, "https://www.iimidr.ac.in", [
        ("Integrated Programme in Management (IPM)", "management", "IPMAT", "ipmat-indore", 150, 4.5, "rank", 200)]),
    ("nid", "NID Ahmedabad", "Ahmedabad", "Gujarat", "Central", None, "https://www.nid.edu", [
        ("B.Des", "design", "NID", "nid-dat", 100, 3.5, "rank", 120)]),
    ("nift-mum", "NIFT Mumbai", "Mumbai", "Maharashtra", "Central", None, "https://www.nift.ac.in/mumbai", [
        ("B.Des Fashion Design", "design", "NIFT", "nift", 40, 3.0, "rank", 700)]),
    ("ashoka-u", "Ashoka University", "Sonipat", "Haryana", "Private", None, "https://www.ashoka.edu.in", [
        ("B.A./B.Sc (Hons) — interdisciplinary", "liberal-arts", "Private", "ashoka", 900, 11.0, "holistic", None)]),
    ("flame-u", "FLAME University", "Pune", "Maharashtra", "Private", None, "https://www.flame.edu.in", [
        ("B.A./BBA (Hons)", "liberal-arts", "Private", "flame", 800, 9.0, "holistic", None)]),
    ("krea-u", "Krea University", "Sri City", "Andhra Pradesh", "Private", None, "https://krea.edu.in", [
        ("B.A./B.Sc (Hons) — interwoven", "liberal-arts", "Private", "krea", 400, 7.5, "holistic", None)]),
    ("plaksha-u", "Plaksha University", "Mohali", "Punjab", "Private", None, "https://plaksha.edu.in", [
        ("B.Tech (Technology + entrepreneurship)", "engineering", "Private", "plaksha", 300, 8.0, "holistic", None)]),
]

CATEGORY_FACTOR = {"GEN": 1.0, "EWS": 1.0, "OBC-NCL": 1.0, "SC": 1.0, "ST": 1.0}
# Category seats are filled by category rank in JoSAA/MCC; the synthetic values below are
# in the same "rank space" as the student's rank for their category. Replace with real files.
CATEGORY_RANK_SCALE = {"GEN": 1.0, "EWS": 0.18, "OBC-NCL": 0.32, "SC": 0.12, "ST": 0.06}
PCTL_DROP = {"GEN": 0.0, "EWS": 1.0, "OBC-NCL": 0.8, "SC": 3.0, "ST": 6.0}
SCORE_DROP = {"GEN": 0, "EWS": 15, "OBC-NCL": 20, "SC": 60, "ST": 90}

SCHOLARSHIPS = [
    ("nsp-central-sector", "Central Sector Scheme of Scholarships for College and University Students", "Ministry of Education (NSP)",
     "₹12,000 a year (UG first 3 years), ₹20,000 later",
     {"all": [{"field": "marks_12", "gte": 80}, {"field": "income_lakh", "lte": 4.5, "soft": True}]},
     "Above the 80th percentile of your Class 12 board, family income up to ₹4.5 lakh, regular degree course.",
     "2027-10-31", "https://scholarships.gov.in"),
    ("mahadbt-ebc", "Rajarshi Chhatrapati Shahu Maharaj Shikshan Shulkh Shishyavrutti (EBC)", "Government of Maharashtra (MahaDBT)",
     "50% of tuition fee (professional courses)",
     {"all": [{"field": "domicile_state", "eq": "Maharashtra"}, {"field": "income_lakh", "lte": 8, "soft": True}]},
     "Maharashtra domicile, family income up to ₹8 lakh, admitted through CAP.", "2027-12-31", "https://mahadbt.maharashtra.gov.in"),
    ("pm-yasasvi", "PM YASASVI Top Class Education for OBC/EBC/DNT", "Ministry of Social Justice",
     "Full tuition up to a cap plus allowances",
     {"all": [{"field": "category", "in": ["OBC-NCL"]}]},
     "OBC/EBC/DNT students admitted to notified top institutions, family income up to ₹2.5 lakh.", "2027-10-31", "https://scholarships.gov.in"),
    ("aicte-pragati", "AICTE Pragati Scholarship for Girls", "AICTE",
     "₹50,000 a year",
     {"all": [{"field": "gender", "eq": "F"}, {"field": "goals", "has_any": ["engineering"]}]},
     "Girl students in first year of AICTE-approved technical degree, family income up to ₹8 lakh.", "2027-10-31", "https://www.aicte-india.org"),
    ("inspire-she", "INSPIRE Scholarship for Higher Education (SHE)", "Department of Science and Technology",
     "₹80,000 a year",
     {"all": [{"field": "goals", "has_any": ["science"]}]},
     "Top 1% of Class 12 board (or JEE/NEET rank criteria) pursuing natural or basic sciences.", "2027-11-30", "https://online-inspire.gov.in"),
]

NOTICES = [
    ("jee-main", "JEE Main eligibility: subjects and attempts",
     "Candidates who passed Class 12 or equivalent, or are appearing, with Physics and Mathematics as compulsory subjects along with one of Chemistry, Biology, Biotechnology or a Technical Vocational subject may apply for B.E./B.Tech. There is no age limit. Candidates can appear in JEE Main in the year of passing Class 12 and the two following years.",
     "https://jeemain.nta.nic.in"),
    ("jee-advanced", "JoSAA: 75% Class 12 criterion",
     "For admission to IITs, NITs, IIITs and GFTIs, candidates should have scored at least 75% marks in the Class 12 examination (65% for SC, ST and PwD candidates), or be in the top 20 percentile in the Class 12 examination conducted by their respective boards in their category.",
     "https://josaa.nic.in"),
    ("jee-advanced", "JoSAA: freeze, float and slide",
     "After a seat is allotted in a round, the candidate chooses one option. Freeze: accept the seat and leave further rounds. Float: accept the seat but be considered for a higher choice in any institute in later rounds. Slide: accept the seat but be considered only for a higher choice within the same institute. A candidate who does not respond by the deadline loses the seat and exits the process.",
     "https://josaa.nic.in"),
    ("neet-ug", "NEET UG eligibility: marks and age",
     "Candidates must have passed Class 12 with Physics, Chemistry, Biology/Biotechnology and English. Minimum aggregate in Physics, Chemistry and Biology: 50% for General, 45% for General-PwD, and 40% for SC, ST and OBC. The candidate must have completed 17 years of age on or before 31 December of the year of admission.",
     "https://neet.nta.nic.in"),
    ("neet-ug", "NEET UG photograph and signature",
     "Upload a recent passport-size colour photograph (10 KB to 200 KB, JPG) with at least 80% face coverage and white background, a postcard-size photograph (10 KB to 200 KB), a signature (4 KB to 30 KB) and left-hand thumb impression (10 KB to 200 KB). The name and date of birth must match the Class 10 certificate.",
     "https://neet.nta.nic.in"),
    ("mht-cet", "MHT-CET: documents for reserved category candidates",
     "Candidates claiming reservation must produce the caste certificate, caste validity certificate, and non-creamy layer certificate valid up to 31 March of the admission year (for OBC, SEBC, VJ/DT, NT categories). EWS candidates must produce an EWS certificate for the relevant financial year. Maharashtra domicile certificate is required for state quota seats.",
     "https://cetcell.mahacet.org"),
    ("cuet-ug", "CUET UG: subjects and university eligibility",
     "Candidates may choose up to the permitted number of subjects, including languages, domain subjects and the General Test. Eligibility for a programme is decided by the admitting university; candidates should check the subject requirements of each programme on the university website before choosing CUET subjects.",
     "https://cuet.nta.nic.in"),
    ("bitsat", "BITSAT eligibility",
     "Candidates should have passed Class 12 with Physics, Chemistry and Mathematics with an aggregate of at least 75% in PCM, and at least 60% marks in each of Physics, Chemistry and Mathematics.",
     "https://www.bitsadmission.com"),
    ("clat", "CLAT UG eligibility",
     "Candidates must have secured 45% marks in Class 12 or equivalent (40% for SC/ST). There is no upper age limit. Candidates appearing in Class 12 may also apply.",
     "https://consortiumofnlus.ac.in"),
]

FIELD_MAPS = {
    "jee-main": ("JEE Main application", "jeemain.nta.nic.in", [
        {"selector": "input[name*='candidateName' i], #txtCandidateName", "label": "Candidate's name", "profile_field": "name", "transform": "upper"},
        {"selector": "input[name*='dob' i], #txtDOB", "label": "Date of birth", "profile_field": "dob", "transform": "dd/mm/yyyy"},
        {"selector": "select[name*='gender' i]", "label": "Gender", "profile_field": "gender", "transform": "gender_word"},
        {"selector": "select[name*='category' i]", "label": "Category", "profile_field": "category", "transform": "category_nta"},
        {"selector": "input[name*='mobile' i]", "label": "Mobile", "profile_field": "phone", "transform": "last10"},
        {"selector": "select[name*='state' i]", "label": "State of eligibility", "profile_field": "domicile_state"},
        {"selector": "input[name*='fatherName' i], input[name*='parent' i]", "label": "Parent's name", "profile_field": "parent_name", "transform": "upper"},
        {"selector": "input[name*='percent' i][name*='12' i]", "label": "Class 12 percentage", "profile_field": "marks_12"},
    ]),
    "neet-ug": ("NEET UG application", "neet.nta.nic.in", [
        {"selector": "input[name*='candidateName' i]", "label": "Candidate's name", "profile_field": "name", "transform": "upper"},
        {"selector": "input[name*='dob' i]", "label": "Date of birth", "profile_field": "dob", "transform": "dd/mm/yyyy"},
        {"selector": "select[name*='gender' i]", "label": "Gender", "profile_field": "gender", "transform": "gender_word"},
        {"selector": "select[name*='category' i]", "label": "Category", "profile_field": "category", "transform": "category_nta"},
        {"selector": "input[name*='mobile' i]", "label": "Mobile", "profile_field": "phone", "transform": "last10"},
        {"selector": "input[name*='fatherName' i]", "label": "Parent's name", "profile_field": "parent_name", "transform": "upper"},
    ]),
    "cuet-ug": ("CUET UG application", "cuet.nta.nic.in", [
        {"selector": "input[name*='candidateName' i]", "label": "Candidate's name", "profile_field": "name", "transform": "upper"},
        {"selector": "input[name*='dob' i]", "label": "Date of birth", "profile_field": "dob", "transform": "dd/mm/yyyy"},
        {"selector": "select[name*='gender' i]", "label": "Gender", "profile_field": "gender", "transform": "gender_word"},
        {"selector": "select[name*='category' i]", "label": "Category", "profile_field": "category", "transform": "category_nta"},
        {"selector": "input[name*='mobile' i]", "label": "Mobile", "profile_field": "phone", "transform": "last10"},
    ]),
    "mht-cet": ("MHT-CET application", "cetcell.mahacet.org", [
        {"selector": "input[name*='name' i]", "label": "Candidate's full name", "profile_field": "name", "transform": "upper"},
        {"selector": "input[name*='dob' i], input[type='date']", "label": "Date of birth", "profile_field": "dob", "transform": "dd/mm/yyyy"},
        {"selector": "select[name*='gender' i]", "label": "Gender", "profile_field": "gender", "transform": "gender_word"},
        {"selector": "select[name*='category' i]", "label": "Category", "profile_field": "category"},
        {"selector": "select[name*='domicile' i]", "label": "Domicile", "profile_field": "domicile_state"},
        {"selector": "input[name*='mobile' i]", "label": "Mobile", "profile_field": "phone", "transform": "last10"},
    ]),
}

NTA_STEPS = [
    {"step": 1, "title": "Registration", "fields": ["Name (exactly as in Class 10 certificate)", "Mother's and father's name", "Date of birth", "Gender", "Mobile", "Email", "Identity type and number", "Password and security question"],
     "student_must_do_themselves": True,
     "tips": ["Use the student's own mobile and email: all OTPs and admit cards go there", "The student types the password and OTP; Kite never stores portal passwords", "Name and DOB cannot be changed later on most portals, so copy them from the Class 10 certificate"]},
    {"step": 2, "title": "Personal and contact details", "fields": ["Category", "PwD status", "Nationality", "State of eligibility", "Permanent and correspondence address", "Parent's income and occupation"],
     "student_must_do_themselves": False,
     "tips": ["Category must match a valid certificate you hold (OBC-NCL and EWS certificates need the right financial year)", "State of eligibility is usually the state where you passed Class 12, not where you live"]},
    {"step": 3, "title": "Academic details", "fields": ["Class 10 board, year, roll number, percentage", "Class 12 board, school, year of passing or 'appearing', subjects"],
     "student_must_do_themselves": False,
     "tips": ["If Class 12 result is not out, choose 'appearing'", "Subject combination decides course eligibility; check it carefully"]},
    {"step": 4, "title": "Exam choices and centres", "fields": ["Paper/subjects", "Medium of question paper", "Four exam-city preferences"],
     "student_must_do_themselves": False,
     "tips": ["Pick cities you can reach by the reporting time; the first preference is not guaranteed", "Medium choice usually cannot be changed after the correction window"]},
    {"step": 5, "title": "Upload documents", "fields": ["Photograph", "Signature", "Category / PwD certificate if claimed"],
     "student_must_do_themselves": False,
     "tips": ["Use Kite's document checker to resize the photo and signature to the portal's KB and pixel limits", "Recent photo, white or light background, face clearly visible"]},
    {"step": 6, "title": "Fee payment", "fields": ["Payment mode (UPI, card, net banking)"],
     "student_must_do_themselves": True,
     "tips": ["The student or parent pays; Kite never handles payment details", "Wait for the confirmation; do not pay twice if the bank is slow, check payment status first"]},
    {"step": 7, "title": "Declaration and confirmation page", "fields": ["Declaration checkbox", "Download confirmation page"],
     "student_must_do_themselves": True,
     "tips": ["Read the declaration yourself and tick it", "Save the confirmation page PDF and upload it to your Kite vault"]},
]
NTA_MISTAKES = [
    "Name or date of birth differs from the Class 10 certificate",
    "Wrong category or a category certificate from the wrong financial year",
    "Photo or signature outside the KB size limit, blurred, or with a cap/dark glasses",
    "Using a coaching centre's or friend's mobile number",
    "Paying the fee twice after a slow bank page",
    "Not downloading the confirmation page",
    "Missing the correction window to fix mistakes",
]
FORM_GUIDES = {
    "jee-main": ("https://jeemain.nta.nic.in", NTA_STEPS, NTA_MISTAKES),
    "neet-ug": ("https://neet.nta.nic.in", NTA_STEPS, NTA_MISTAKES + ["Postcard-size photo or left-thumb impression missing (NEET-specific uploads)"]),
    "cuet-ug": ("https://cuet.nta.nic.in", NTA_STEPS, NTA_MISTAKES + ["Choosing CUET subjects without checking each university programme's subject requirements"]),
    "mht-cet": ("https://cetcell.mahacet.org", NTA_STEPS, NTA_MISTAKES + ["Not applying early for caste validity / non-creamy layer certificates needed at CAP"]),
}


def seed_more():
    """Add the wider institution/scholarship coverage (idempotent: safe on every start)."""
    from . import data_more as d
    added = 0
    with db.tx() as c:
        for inst in d.INSTITUTIONS:
            cid, name, city, state, typ, nirf, web = inst[:7]
            if c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
                continue
            c.execute("INSERT INTO colleges(id,name,city,state,type,nirf_rank,website) VALUES (?,?,?,?,?,?,?)",
                      (cid, name, city, state, typ, nirf, web))
            for (cname, goal, route, exam, metric) in d.expand_courses(inst):
                c.execute("""INSERT INTO courses(college_id,name,goal,route,exam_id,seats,fee_lakh_per_year,metric)
                             VALUES (?,?,?,?,?,NULL,NULL,?)""", (cid, cname, goal, route, exam, metric))
            added += 1
        for (sid, name, prov, amt, rule, text, dl, url) in d.SCHOLARSHIPS_MORE:
            c.execute("""INSERT OR IGNORE INTO scholarships(id,name,provider,amount,eligibility,eligibility_text,deadline,confirmed,official_url)
                         VALUES (?,?,?,?,?,?,?,0,?)""", (sid, name, prov, amt, json.dumps(rule), text, dl, url))
        from . import exams_more as em
        for (eid, name, body, cat, url, fee, elig, docs) in EXAMS + em.EXAMS:  # older databases get exams added since they were made
            c.execute("""INSERT OR IGNORE INTO exams(id,name,body,category,official_url,fee,eligibility_summary,documents,photo_spec,verified_by,is_sample)
                         VALUES (?,?,?,?,?,?,?,?,?,?,1)""",
                      (eid, name, body, cat, url, fee, elig, json.dumps(docs), json.dumps(PHOTO_STD), "seed"))
        for (tt, tid, rule, expl, src) in EXTRA_RULES + em.RULES:
            if not c.execute("SELECT 1 FROM eligibility_rules WHERE target_type=? AND target_id=?", (tt, tid)).fetchone():
                c.execute("INSERT INTO eligibility_rules(target_type,target_id,rule,explanation,source_url) VALUES (?,?,?,?,?)",
                          (tt, tid, json.dumps(rule), expl, src))
    if added:
        db.audit("system", "seed_more", {"institutions": added})
    return added


def _norm_prog(name):
    n = re.sub(r"·.*$", "", name.lower())
    n = re.sub(r"\b(b\.?\s?tech|b\.?\s?e\.?|bachelor of technology|engineering|and|&)\b|[^a-z ]", " ", n)
    return " ".join(n.split())


def _course_for(c, college_id, programme, goal, route, exam, metric):
    """Find the college's course for a printed programme name, or add it. Returns course id (None if college unknown)."""
    if not c.execute("SELECT 1 FROM colleges WHERE id=?", (college_id,)).fetchone():
        return None
    want = _norm_prog(programme)
    for cid_, name in c.execute("SELECT id, name FROM courses WHERE college_id=?", (college_id,)).fetchall():
        if _norm_prog(name) == want:
            c.execute("UPDATE courses SET exam_id=?, metric=? WHERE id=?", (exam, metric, cid_))
            return cid_
    label = programme
    if "·" in programme:  # "X · 5 yr · Bachelor and Master of Technology (Dual Degree)"
        label = programme.split("·")[0].strip() + " (5-year dual degree)"
    prefix = "" if goal != "engineering" or label.upper().startswith(("B.", "MBBS")) else "B.Tech "
    return c.execute("INSERT INTO courses(college_id,name,goal,route,exam_id,metric) VALUES (?,?,?,?,?,?)",
                     (college_id, prefix + label, goal, route, exam, metric)).lastrowid


def _cut(c, course_id, year, rnd, quota, cat, close, src):
    if not c.execute("SELECT 1 FROM cutoffs WHERE course_id=? AND year=? AND round=? AND category=? AND quota=?",
                     (course_id, year, rnd, cat, quota)).fetchone():
        c.execute("""INSERT INTO cutoffs(course_id,year,round,category,quota,opening_rank,closing_rank,source_url,is_sample)
                     VALUES (?,?,?,?,?,NULL,?,?,0)""", (course_id, year, rnd, cat, quota, close, src))
        c.execute("UPDATE colleges SET is_sample=0 WHERE id=(SELECT college_id FROM courses WHERE id=?)", (course_id,))


def apply_real_data():
    """Load researched dates, cut-offs and fees (kite/real_data.py) and remove synthetic sample cut-offs. Idempotent."""
    for t, tid, rule, expl, src in RULES:  # keep rules current on existing databases
        if tid == "mht-cet":
            db.ex("UPDATE eligibility_rules SET rule=?, explanation=? WHERE target_type=? AND target_id=?", (json.dumps(rule), expl, t, tid))
    from . import real_data as R
    with db.tx() as c:
        for dup in ("aiimsd", "mnlum", "sethgs", "walchand"):  # duplicates of seeded colleges
            c.execute("DELETE FROM courses WHERE college_id=?", (dup,))
            c.execute("DELETE FROM colleges WHERE id=?", (dup,))
        c.execute("DELETE FROM cutoffs WHERE is_sample=1")
        # exam dates
        for eid, kinds in R.REPLACE_KINDS.items():
            for k in kinds:
                # only the original placeholder windows: unconfirmed and pointing at the exam's home page
                c.execute("""DELETE FROM exam_events WHERE exam_id=? AND kind=? AND confirmed=0
                             AND source_url=(SELECT official_url FROM exams WHERE id=?)""", (eid, k, eid))
        for eid, title in R.SUPERSEDED:
            c.execute("DELETE FROM exam_events WHERE exam_id=? AND title=? AND confirmed=0", (eid, title))
        for (eid, kind, title, d, end, conf, src) in R.EVENTS:
            if not c.execute("SELECT 1 FROM exam_events WHERE exam_id=? AND title=?", (eid, title)).fetchone():
                c.execute("INSERT INTO exam_events(exam_id,kind,title,date,end_date,confirmed,source_url) VALUES (?,?,?,?,?,?,?)",
                          (eid, kind, title, d, end, conf, src))
        c.execute("UPDATE reminders SET status='cancelled' WHERE status='scheduled' AND event_id IS NOT NULL "
                  "AND event_id NOT IN (SELECT id FROM exam_events)")
        # cut-offs
        for (cid, match, exam, year, rnd, quota, cats, src) in R.cutoff_rows():
            if not c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
                continue
            row = c.execute("SELECT id FROM courses WHERE college_id=? AND name LIKE ? ORDER BY id LIMIT 1", (cid, f"%{match}%")).fetchone()
            if not row:
                continue
            course_id = row[0]
            c.execute("UPDATE courses SET exam_id=?, metric='rank' WHERE id=?", (exam, course_id))
            for cat, close in cats.items():
                if not c.execute("SELECT 1 FROM cutoffs WHERE course_id=? AND year=? AND round=? AND category=? AND quota=?",
                                 (course_id, year, rnd, cat, quota)).fetchone():
                    c.execute("""INSERT INTO cutoffs(course_id,year,round,category,quota,opening_rank,closing_rank,source_url,is_sample)
                                 VALUES (?,?,?,?,?,NULL,?,?,0)""", (course_id, year, rnd, cat, quota, close, src))
            c.execute("UPDATE colleges SET is_sample=0 WHERE id=?", (cid,))
        # JoSAA 2026 other branches (data file), MHT-CET CAP and Maharashtra MBBS
        import os as _os
        jpath = _os.path.join(_os.path.dirname(__file__), "data", "josaa_2026_branches.json")
        jdata = json.load(open(jpath)) if _os.path.exists(jpath) else {"rows": []}
        for row in jdata["rows"]:
            course_id = _course_for(c, row["college_id"], row["programme"], "engineering", row["route"], row["exam"], "rank")
            if course_id:
                _cut(c, course_id, jdata.get("year", 2026), jdata.get("round", 5), row["quota"], "GEN", row["closing"], row["source"])
        for (cid, prog, vals, src) in R.MHT_CET_CAP:
            course_id = _course_for(c, cid, prog, "engineering", "MHT-CET CAP", "mht-cet", "percentile")
            if course_id:
                rounds = list(range(1, len(vals) + 1)) if len(vals) > 1 else [4]
                for rnd, v in zip(rounds, vals):
                    _cut(c, course_id, 2026, rnd, "HS", "GEN", v, src)
        for cid, vals in R.MH_MBBS_2026.items():
            course_id = _course_for(c, cid, "MBBS", "medicine", "State medical counselling", "neet-ug", "rank")
            if course_id:
                for rnd, v in enumerate(vals, 1):
                    _cut(c, course_id, 2026, rnd, "HS", "GEN", v, R.S_MH_MED)
        # fees
        for (who, match, fee, note, src) in R.FEES:
            where = "college_id IN (SELECT id FROM colleges WHERE type=?)" if who.startswith("type:") else "college_id=?"
            args = [who[5:] if who.startswith("type:") else who]
            if match:
                where += " AND name LIKE ?"
                args.append(f"%{match}%")
            c.execute(f"UPDATE courses SET fee_lakh_per_year=?, fee_note=?, fee_source=? WHERE {where}", (fee, note, src, *args))
        # remove fees that were placeholders in the original seed (no source)
        c.execute("UPDATE courses SET fee_lakh_per_year=NULL WHERE fee_source IS NULL")


def seed(force=False):
    db.init()
    if db.q1("SELECT 1 AS x FROM exams LIMIT 1") and not force:
        seed_more()
        apply_real_data()
        return False
    rnd = random.Random(2027)
    with db.tx() as c:
        for t in ["cutoffs", "seat_matrix", "courses", "colleges", "exam_events", "eligibility_rules",
                  "exams", "scholarships", "portal_field_maps"]:
            c.execute(f"DELETE FROM {t}")
        c.execute("DELETE FROM notices")
        c.execute("INSERT INTO notices_fts(notices_fts) VALUES('rebuild')")
        for (eid, name, body, cat, url, fee, elig, docs) in EXAMS:
            c.execute("""INSERT INTO exams(id,name,body,category,official_url,fee,eligibility_summary,documents,photo_spec,verified_by,is_sample)
                         VALUES (?,?,?,?,?,?,?,?,?,?,1)""",
                      (eid, name, body, cat, url, fee, elig, json.dumps(docs), json.dumps(PHOTO_STD), "seed"))
        urls = {e[0]: e[4] for e in EXAMS}
        for (eid, kind, title, d, end) in EVENTS:
            c.execute("INSERT INTO exam_events(exam_id,kind,title,date,end_date,confirmed,source_url) VALUES (?,?,?,?,?,0,?)",
                      (eid, kind, title, d, end, urls[eid]))
        for (tt, tid, rule, expl, src) in RULES + EXTRA_RULES:
            c.execute("INSERT INTO eligibility_rules(target_type,target_id,rule,explanation,source_url) VALUES (?,?,?,?,?)",
                      (tt, tid, json.dumps(rule), expl, src))
        route_src = {"JoSAA": "https://josaa.nic.in", "JoSAA-IIT": "https://josaa.nic.in", "MCC": "https://mcc.nic.in",
                     "CSAS": "https://admission.uod.ac.in", "MHT-CET CAP": "https://cetcell.mahacet.org"}
        for (cid, name, city, state, typ, nirf, web, courses) in COLLEGES:
            c.execute("INSERT INTO colleges(id,name,city,state,type,nirf_rank,website) VALUES (?,?,?,?,?,?,?)",
                      (cid, name, city, state, typ, nirf, web))
            for (cname, goal, route, exam, seats, fee, metric, base) in courses:
                cur = c.execute("""INSERT INTO courses(college_id,name,goal,route,exam_id,seats,fee_lakh_per_year,metric)
                                   VALUES (?,?,?,?,?,?,?,?)""", (cid, cname, goal, route, exam, seats, fee, metric))
                course_id = cur.lastrowid
                if base is None:
                    continue
                rounds = 6 if route.startswith("JoSAA") else (3 if route in ("MHT-CET CAP", "CSAS") else 4)
                for cat in ["GEN", "EWS", "OBC-NCL", "SC", "ST"]:
                    seats_cat = max(1, int(seats * {"GEN": .4, "EWS": .1, "OBC-NCL": .27, "SC": .15, "ST": .075}[cat]))
                    c.execute("INSERT INTO seat_matrix(course_id,year,category,quota,seats) VALUES (?,?,?,?,?)",
                              (course_id, 2026, cat, "AI", seats_cat))
                    for yr in (2025, 2026):
                        for r in range(1, rounds + 1):
                            drift = 1 + 0.035 * (r - 1) + (0.04 if yr == 2025 else 0) + rnd.uniform(-0.02, 0.02)
                            if metric == "rank":
                                close = max(1, int(round(base * CATEGORY_RANK_SCALE[cat] * drift)))
                                opening = max(1, round(close * rnd.uniform(0.05, 0.4)))
                            elif metric == "percentile":
                                close = round(max(50, base - PCTL_DROP[cat] - 0.25 * (r - 1) + rnd.uniform(-.1, .1)), 2)
                                opening = round(min(100, close + rnd.uniform(0.2, 1.0)), 2)
                            else:
                                close = round(base - SCORE_DROP[cat] - 4 * (r - 1) + rnd.uniform(-3, 3))
                                opening = close + rnd.randint(10, 40)
                            c.execute("""INSERT INTO cutoffs(course_id,year,round,category,quota,opening_rank,closing_rank,source_url,is_sample)
                                         VALUES (?,?,?,?,?,?,?,?,1)""",
                                      (course_id, yr, r, cat, "AI", opening, close, route_src.get(route, web)))
        for (sid, name, prov, amt, rule, text, dl, url) in SCHOLARSHIPS:
            c.execute("""INSERT INTO scholarships(id,name,provider,amount,eligibility,eligibility_text,deadline,confirmed,official_url)
                         VALUES (?,?,?,?,?,?,?,0,?)""", (sid, name, prov, amt, json.dumps(rule), text, dl, url))
        for (eid, title, body, url) in NOTICES:
            c.execute("INSERT INTO notices(exam_id,title,body,url,published_on) VALUES (?,?,?,?,?)",
                      (eid, title, body, url, "2026 information bulletin (verify for 2027)"))
        c.execute("DELETE FROM form_guides")
        for eid, (url, steps, mistakes) in FORM_GUIDES.items():
            c.execute("INSERT INTO form_guides(exam_id,portal_url,steps,common_mistakes,source_url,is_sample) VALUES (?,?,?,?,?,1)",
                      (eid, url, json.dumps(steps), json.dumps(mistakes), url))
        for pid, (name, host, fields) in FIELD_MAPS.items():
            c.execute("INSERT INTO portal_field_maps(portal_id,name,url_pattern,fields) VALUES (?,?,?,?)",
                      (pid, name, host, json.dumps(fields)))
    db.audit("system", "seed", {"exams": len(EXAMS), "colleges": len(COLLEGES)})
    seed_more()
    seed_more()
    apply_real_data()
    return True


if __name__ == "__main__":
    seed(force=True)
    print("Seeded", db.DB_PATH)
