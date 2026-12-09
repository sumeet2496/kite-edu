"""More entrance exams and tests: state CETs, private universities, defence entries, polytechnic
entrances after Class 10, olympiads and the SAT. Official links and eligibility summaries only;
like the other non-core exams there are no dates until the data team adds them from the official notice.
Inserted with INSERT OR IGNORE on every start, so existing databases pick them up."""

SEE = "See the official information bulletin"
P = ["Photo", "Signature"]

EXAMS = [
    # state engineering / pharmacy / agriculture CETs
    ("keam", "KEAM (Kerala)", "Commissioner for Entrance Examinations, Kerala", "engineering", "https://cee.kerala.gov.in", SEE,
     "Class 12 with Physics and Maths (engineering) or Physics, Chemistry and Biology (medical-allied); Kerala nativity rules for state seats.", P + ["Nativity certificate"]),
    ("gujcet", "GUJCET (Gujarat)", "Gujarat Secondary and Higher Secondary Education Board", "engineering", "https://gujcet.gseb.org", SEE,
     "Class 12 science stream (Group A for engineering, Group B for pharmacy); Gujarat admission rules apply.", P),
    ("ojee", "OJEE (Odisha)", "OJEE Board", "engineering", "https://ojee.nic.in", SEE,
     "Class 12 with Physics and Maths for B.Tech (lateral entry and pharmacy have their own rules).", P),
    ("bcece", "BCECE (Bihar)", "Bihar Combined Entrance Competitive Examination Board", "engineering", "https://bceceboard.bihar.gov.in", SEE,
     "Class 12 science stream; Bihar domicile rules for state seats.", P + ["Domicile certificate"]),
    ("tnea", "TNEA (Tamil Nadu, merit-based)", "Directorate of Technical Education, Tamil Nadu", "engineering", "https://www.tneaonline.org", SEE,
     "No entrance test: engineering seats in Tamil Nadu are allotted on Class 12 marks in Maths, Physics and Chemistry.", ["Class 12 marksheet", "Community certificate", "Nativity certificate"]),
    ("cusat-cat", "CUSAT CAT", "Cochin University of Science and Technology", "engineering", "https://admissions.cusat.ac.in", SEE,
     "Class 12 with Physics, Chemistry and Maths and the minimum marks notified.", P),
    ("kiitee", "KIITEE", "KIIT University", "engineering", "https://kiitee.kiit.ac.in", SEE,
     "Class 12 with Physics and Maths and the minimum marks notified.", P),
    ("lpunest", "LPUNEST", "Lovely Professional University", "engineering", "https://www.lpu.in", SEE,
     "Class 12 in the stream the programme needs; also used for LPU scholarships.", P),
    ("amrita-aeee", "Amrita AEEE", "Amrita Vishwa Vidyapeetham", "engineering", "https://www.amrita.edu", SEE,
     "Class 12 with Physics, Chemistry and Maths and the minimum marks notified.", P),
    # central / university tests
    ("jmi", "Jamia Millia Islamia entrance", "Jamia Millia Islamia", "general", "https://jmi.ac.in", SEE,
     "Class 12 in the stream each programme needs; some JMI programmes admit through CUET instead.", P),
    ("amu", "AMU Admission Test", "Aligarh Muslim University", "general", "https://www.amu.ac.in", SEE,
     "Class 12 in the stream each programme needs; AMU sets eligibility programme by programme.", P),
    ("christ", "Christ University entrance", "Christ University", "general", "https://christuniversity.in", SEE,
     "Class 12 pass or appearing; written test, skills assessment and interview for most programmes.", P),
    ("aiims-nursing", "AIIMS B.Sc Nursing (Hons)", "AIIMS New Delhi", "medicine", "https://www.aiimsexams.ac.in", SEE,
     "Class 12 with Physics, Chemistry, Biology and English and the minimum marks notified; check whether admission is through AIIMS or NEET for the year.", P),
    # defence entries that use JEE Main
    ("navy-btech", "Indian Navy 10+2 (B.Tech) Cadet Entry", "Indian Navy", "defence", "https://www.joinindiannavy.gov.in", SEE,
     "Unmarried, Class 12 with PCM (70% in PCM) and English; shortlisted on JEE Main rank, then SSB interview and medicals.", P + ["JEE Main scorecard"]),
    ("army-tes", "Indian Army Technical Entry Scheme (TES)", "Indian Army", "defence", "https://joinindianarmy.nic.in", SEE,
     "Unmarried, Class 12 with PCM (60% aggregate); shortlisted on JEE Main, then SSB interview and medicals.", P + ["JEE Main scorecard"]),
    # study abroad / international-style admissions
    ("sat", "SAT", "College Board", "abroad", "https://satsuite.collegeboard.org/sat", SEE,
     "Open to any Class 11-12 student. Used by universities abroad and some Indian private universities.", ["Passport or ID", "Photo"]),
    # after Class 10: polytechnic entrances
    ("ap-polycet", "AP POLYCET (Andhra Pradesh polytechnic)", "SBTET Andhra Pradesh", "diploma", "https://polycetap.nic.in", SEE,
     "Class 10 pass or appearing; for diploma courses in Andhra Pradesh polytechnics.", P + ["Class 10 marksheet"]),
    ("ts-polycet", "TS POLYCET (Telangana polytechnic)", "SBTET Telangana", "diploma", "https://polycet.sbtet.telangana.gov.in", SEE,
     "Class 10 pass or appearing; for diploma courses in Telangana polytechnics.", P + ["Class 10 marksheet"]),
    ("jeecup", "JEECUP (Uttar Pradesh polytechnic)", "Joint Entrance Examination Council, UP", "diploma", "https://jeecup.admissions.nic.in", SEE,
     "Class 10 pass (Class 12 for some groups); for diploma courses in UP polytechnics.", P + ["Class 10 marksheet"]),
    ("dcece", "DCECE (Bihar polytechnic)", "Bihar Combined Entrance Competitive Examination Board", "diploma", "https://bceceboard.bihar.gov.in", SEE,
     "Class 10 pass or appearing; for diploma courses in Bihar.", P + ["Class 10 marksheet"]),
    ("mh-poly", "Maharashtra polytechnic admission (merit-based)", "DTE Maharashtra", "diploma", "https://dte.maharashtra.gov.in", SEE,
     "No entrance test: first-year diploma seats are allotted on Class 10 marks through DTE's centralised process.", ["Class 10 marksheet", "Leaving certificate", "Caste / income certificates (if applicable)"]),
    # olympiads (Class 8-12)
    ("nsejs", "NSEJS (Junior Science Olympiad)", "IAPT / HBCSE", "olympiad", "https://olympiads.hbcse.tifr.res.in", SEE,
     "Students in Class 10 or below (check the age rule for the year). First stage of the International Junior Science Olympiad.", P),
    ("ioqm", "IOQM (Maths Olympiad)", "MTA(I) / HBCSE", "olympiad", "https://olympiads.hbcse.tifr.res.in", SEE,
     "Students from Class 8 to 12 (check the year's rules). First stage of the International Mathematical Olympiad.", P),
    ("nse", "NSEP / NSEC / NSEB / NSEA (Science Olympiads)", "IAPT / HBCSE", "olympiad", "https://olympiads.hbcse.tifr.res.in", SEE,
     "Students in Class 12 or below. First stage of the Physics, Chemistry, Biology and Astronomy olympiads.", P),
]

RULES = [
    ("exam", "keam", {"all": [{"field": "domicile_state", "eq": "Kerala", "soft": True}]}, "State seats follow Kerala nativity rules.", "https://cee.kerala.gov.in"),
    ("exam", "gujcet", {"all": [{"field": "stream", "in": ["PCM", "PCB", "PCMB"]}, {"field": "domicile_state", "eq": "Gujarat", "soft": True}]},
     "Science stream; Gujarat admission rules apply.", "https://gujcet.gseb.org"),
    ("exam", "ojee", {"all": [{"field": "subjects", "has_all": ["Physics", "Mathematics"]}]}, "B.Tech needs Physics and Maths.", "https://ojee.nic.in"),
    ("exam", "bcece", {"all": [{"field": "stream", "in": ["PCM", "PCB", "PCMB"]}, {"field": "domicile_state", "eq": "Bihar", "soft": True}]},
     "Science stream; Bihar domicile for state seats.", "https://bceceboard.bihar.gov.in"),
    ("exam", "tnea", {"all": [{"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]}, {"field": "domicile_state", "eq": "Tamil Nadu", "soft": True}]},
     "Needs PCM; Tamil Nadu nativity rules.", "https://www.tneaonline.org"),
    ("exam", "cusat-cat", {"all": [{"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]}]}, "Needs PCM.", "https://admissions.cusat.ac.in"),
    ("exam", "kiitee", {"all": [{"field": "subjects", "has_all": ["Physics", "Mathematics"]}]}, "B.Tech needs Physics and Maths.", "https://kiitee.kiit.ac.in"),
    ("exam", "amrita-aeee", {"all": [{"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]}]}, "Needs PCM.", "https://www.amrita.edu"),
    ("exam", "aiims-nursing", {"all": [{"field": "subjects", "has_all": ["Physics", "Chemistry", "Biology"]}]}, "Needs PCB.", "https://www.aiimsexams.ac.in"),
    ("exam", "navy-btech", {"all": [{"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]}, {"field": "marks_pcm", "gte": 70}]},
     "PCM with 70% in PCM.", "https://www.joinindiannavy.gov.in"),
    ("exam", "army-tes", {"all": [{"field": "subjects", "has_all": ["Physics", "Chemistry", "Mathematics"]}, {"field": "marks_pcm", "gte": 60}]},
     "PCM with 60% aggregate.", "https://joinindianarmy.nic.in"),
    ("exam", "nsejs", {"all": [{"field": "class_level", "lte": 10}]}, "For students in Class 10 or below.", "https://olympiads.hbcse.tifr.res.in"),
]

GOALS = {
    "engineering": ["keam", "gujcet", "ojee", "bcece", "tnea", "cusat-cat", "kiitee", "lpunest", "amrita-aeee", "navy-btech", "army-tes", "sat"],
    "medicine": ["keam", "aiims-nursing", "bcece"],
    "pharmacy": ["gujcet", "bcece"],
    "science": ["nse", "ioqm", "sat"],
    "management": ["christ", "sat"],
    "commerce": ["christ", "jmi", "amu"],
    "liberal-arts": ["christ", "sat", "jmi", "amu"],
    "law": ["christ", "jmi", "amu"],
    "design": ["christ"],
}

# Class 9-10: tests that make sense before choosing a stream
CLASS10 = ["nsejs", "ioqm", "ap-polycet", "ts-polycet", "jeecup", "dcece", "mh-poly"]
