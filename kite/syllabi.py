"""Syllabus outlines for every exam Kite tracks (topic lists following each exam's official syllabus).
They feed the syllabus view and the week-by-week study plan. The official information bulletin is always
the final word on exact topics, weightage and pattern."""
from .prep import BIOL, CHEM, MATH, PHY

PCM = {"Physics": PHY, "Chemistry": CHEM, "Mathematics": MATH}
PCMB = {"Physics": PHY, "Chemistry": CHEM, "Mathematics": MATH, "Biology": BIOL}
PCB = {"Physics": PHY, "Chemistry": CHEM, "Biology": BIOL}
ENG_APT = ["Reading comprehension", "Grammar & vocabulary", "Verbal reasoning"]
QUANT = ["Arithmetic (percentages, ratio, profit & loss, time & work)", "Algebra", "Geometry & mensuration", "Number systems",
         "Permutations, combinations & probability", "Data interpretation"]
REASON = ["Series, analogies & coding", "Arrangements & puzzles", "Syllogisms & statements", "Critical reasoning"]
GK = ["Current affairs (last 12 months)", "Static GK: history, geography, polity, economy", "Science & technology basics"]
C10_SCI = ["Light, electricity, magnetism (Class 10)", "Chemical reactions, acids, bases, metals, carbon compounds",
           "Life processes, control, reproduction, heredity", "Environment & natural resources"]
C10_MATH = ["Real numbers & polynomials", "Linear equations & quadratics", "Arithmetic progressions", "Triangles, circles & coordinate geometry",
            "Trigonometry & heights and distances", "Mensuration (areas & volumes)", "Statistics & probability"]
SSB = ["Screening: OIR test and picture perception (PP&DT)", "Psychology tests: TAT, WAT, SRT, self-description",
       "Group testing (GTO): group discussion, planning, outdoor tasks", "Personal interview", "Conference and medicals"]

EXTRA = {
    # study abroad / international
    "sat": {"Reading and Writing": ["Information and ideas (central ideas, evidence, inferences)", "Craft and structure (words in context, text structure, cross-text connections)",
                                    "Expression of ideas (rhetorical synthesis, transitions)", "Standard English conventions (boundaries, form, structure, sense)"],
            "Math": ["Algebra (linear equations, inequalities, systems)", "Advanced math (quadratics, exponentials, non-linear functions)",
                     "Problem-solving and data analysis (ratios, percentages, statistics, probability)", "Geometry and trigonometry (area, volume, triangles, circles)"],
            "Test strategy": ["Digital adaptive format: two modules per section", "Desmos calculator practice", "Bluebook full-length practice tests"]},
    # state and private engineering
    **{e: PCM for e in ("kcet", "wbjee", "comedk", "ap-eapcet", "ts-eapcet", "keam", "gujcet", "ojee", "bcece", "viteee", "srmjeee", "met",
                        "amrita-aeee", "kiitee", "cusat-cat", "ipu-cet")},
    "lpunest": {**PCM, "English": ENG_APT},
    # science research
    "iiser-iat": PCMB, "nest": PCMB,
    "isi": {"Mathematics": ["Algebra & theory of equations", "Inequalities", "Number theory", "Combinatorics & probability", "Coordinate geometry",
                            "Trigonometry", "Calculus: limits, derivatives, integrals", "Proof-writing (subjective paper)"]},
    "cmi": {"Mathematics": ["Algebra", "Combinatorics", "Number theory", "Geometry", "Calculus", "Proof-based problem solving"],
            "Physics (B.Sc Physics only)": ["Mechanics", "Electromagnetism", "Thermodynamics", "Modern physics"]},
    # medical-allied
    "aiims-nursing": {**PCB, "General knowledge": GK},
    # defence and merchant navy
    "navy-btech": {"JEE Main (for shortlisting)": ["See the JEE Main syllabus: Physics, Chemistry, Mathematics"], "SSB interview": SSB},
    "army-tes": {"JEE Main (for shortlisting)": ["See the JEE Main syllabus: Physics, Chemistry, Mathematics"], "SSB interview": SSB},
    "imu-cet": {**PCM, "English": ENG_APT, "General aptitude": REASON, "General knowledge": GK},
    # management
    "ipmat-rohtak": {"Quantitative ability": QUANT, "Logical reasoning": REASON, "Verbal ability": ENG_APT},
    "jipmat": {"Quantitative aptitude": QUANT, "Data interpretation & logical reasoning": REASON + ["Tables, graphs, caselets"],
               "Verbal ability & reading comprehension": ENG_APT},
    "npat": {"Quantitative & numerical ability": QUANT, "Reasoning & general intelligence": REASON, "Proficiency in English": ENG_APT},
    "set-symbiosis": {"General English": ENG_APT, "Quantitative": QUANT, "General awareness": GK, "Analytical & logical reasoning": REASON},
    "mah-bba-bca-cet": {"English": ENG_APT, "Reasoning": REASON, "General awareness": GK, "Computer basics (BCA)": ["Hardware, software, internet, MS Office basics"]},
    # law
    "mh-cet-law": {"Legal aptitude": ["Legal principles & facts", "Constitution basics", "Torts, contracts, crimes basics"], "GK & current affairs": GK,
                   "Logical & analytical reasoning": REASON, "English": ENG_APT, "Basic mathematics": ["Class 10 arithmetic"]},
    # commerce professional
    "cseet": {"Business communication": ["Essentials of English", "Business letters & reports"], "Legal aptitude & logical reasoning": ["Constitution, contracts, torts basics"] + REASON,
              "Economic & business environment": ["Indian economy", "Business organisation"], "Current affairs": GK},
    "cma-foundation": {"Business laws & communication": ["Contract Act", "Sale of Goods Act", "Business communication"],
                       "Financial & cost accounting": ["Accounting basics", "Final accounts", "Cost accounting basics"],
                       "Business mathematics & statistics": ["Arithmetic", "Algebra", "Statistics"], "Business economics & management": ["Micro & macro basics", "Management fundamentals"]},
    "acet": {"Mathematics": ["Algebra", "Calculus basics", "Sequences & series"], "Statistics": ["Probability", "Descriptive statistics", "Distributions"],
             "Data interpretation": ["Tables, graphs, charts"], "English": ENG_APT, "Logical reasoning": REASON},
    # liberal arts, teaching, design schools
    "ncet": {"Languages": ENG_APT, "Domain subjects": ["Your Class 12 subjects, NCERT chapter-wise"], "General test": GK + ["Numerical ability"],
             "Teaching aptitude": ["Teaching methods", "Learner characteristics", "Classroom communication"]},
    **{e: {"Aptitude": ["Problem solving & critical thinking", "Quantitative reasoning", "Reading & writing"], "Application": ["Essays / statement of purpose", "Interview"]}
       for e in ("ashoka", "flame", "krea", "plaksha", "christ")},
    "jmi": {"Programme test": ["Varies by programme: check JMI's prospectus", "General awareness", "Reasoning", "English"]},
    "amu": {"Programme test": ["Varies by programme: check AMU's guide to admissions", "Class 12 subject knowledge", "General awareness"]},
    # after Class 10: polytechnic entrances
    **{e: {"Mathematics (Class 10)": C10_MATH, "Physics & Chemistry (Class 10)": C10_SCI[:2]} for e in ("ap-polycet", "ts-polycet", "jeecup", "dcece")},
    # olympiads
    "nsejs": {"Physics (up to Class 10)": C10_SCI[:1] + ["Motion, force, energy, sound"], "Chemistry (up to Class 10)": C10_SCI[1:2] + ["Atoms, molecules, periodic table"],
              "Biology (up to Class 10)": C10_SCI[2:], "Mathematics (up to Class 10)": C10_MATH},
    "ioqm": {"Olympiad mathematics": ["Number theory", "Algebra & inequalities", "Geometry", "Combinatorics", "Problem-solving practice with past papers"]},
    "nse": {"Physics (NSEP)": PHY, "Chemistry (NSEC)": CHEM, "Biology (NSEB)": BIOL, "Astronomy (NSEA)": ["Basic astronomy", "Physics & maths up to Class 12"]},
}

NOTES = {
    "mht-cet": "MHT-CET asks mostly Class 12 topics (about 80%) and some Class 11 (about 20%).",
    "sat": "The SAT is digital and adaptive. Official free practice is on College Board's Bluebook app and Khan Academy.",
    "tnea": "TNEA has no entrance test: admission is on Class 12 marks in Maths, Physics and Chemistry.",
    "mh-poly": "No entrance test: Maharashtra polytechnic admission is on Class 10 marks.",
}
RESOURCES = {
    "sat": [("College Board SAT practice (Bluebook)", "https://satsuite.collegeboard.org/sat/practice-preparation"),
            ("Khan Academy official SAT practice (free)", "https://www.khanacademy.org/test-prep/digital-sat")],
    "nsejs": [("HBCSE olympiad past papers", "https://olympiads.hbcse.tifr.res.in")],
    "ioqm": [("HBCSE olympiad past papers", "https://olympiads.hbcse.tifr.res.in")],
    "nse": [("HBCSE olympiad past papers", "https://olympiads.hbcse.tifr.res.in")],
}
