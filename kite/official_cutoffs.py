"""Official cut-off tables, loaded in full (not just the famous colleges):

  * JoSAA 2026 final round (round 5): every IIT, NIT, IIIT and GFTI programme, every category,
    quota and gender pool, from josaa.admissions.nic.in.
  * MHT-CET CAP (Maharashtra engineering), when kite/data/mhtcet_cap.json is present.

Each loader is idempotent and runs on every start after the seed steps. It replaces cut-offs Kite
had copied from secondary portals for the same year with the official figures."""
import json
import re
from pathlib import Path

from . import db, institutes
from .seed import _norm_prog

DATA = Path(__file__).parent / "data"
SEAT_CAT = {"OPEN": "GEN", "EWS": "EWS", "OBC-NCL": "OBC-NCL", "SC": "SC", "ST": "ST"}  # PwD pools are not loaded yet
QUOTAS = {"AI", "OS", "HS"}  # JK/GO/LA are tiny domicile quotas, skipped
DEGREE = [("bachelor and master of technology", "B.Tech + M.Tech (dual)"), ("integrated b. tech. and m. tech", "B.Tech + M.Tech (integrated)"),
          ("integrated m. tech", "Integrated M.Tech"), ("bachelor of science and master of science", "B.S. + M.S. (dual)"),
          ("integrated master of science", "Integrated M.Sc."), ("bachelor of technology", "B.Tech"), ("bachelor of architecture", "B.Arch"),
          ("bachelor of planning", "B.Plan"), ("bachelor of science", "B.S."), ("bachelor of design", "B.Des"), ("b.tech. + m.tech", "B.Tech + M.Tech (dual)")]
NIT_NAMES = ("national institute of technology", "visvesvaraya national", "motilal nehru national", "sardar vallabhbhai national",
             "maulana azad national", "malaviya national", "dr. b r ambedkar national")
JOSAA_ALIASES = {  # official JoSAA name -> Kite college id, where names differ beyond normalisation
    "Indian Institute of Technology (ISM) Dhanbad": "iitism", "Indian Institute of Technology (BHU) Varanasi": "iitbhu",
    "Indian Institute of Technology Madras": "iitm", "Indian Institute of Technology Bombay": "iitb", "Indian Institute of Technology Delhi": "iitd",
    "Indian Institute of Technology Kharagpur": "iitkgp", "Visvesvaraya National Institute of Technology, Nagpur": "vnit",
    "Motilal Nehru National Institute of Technology Allahabad": "mnnit", "Malaviya National Institute of Technology Jaipur": "mnit",
    "Sardar Vallabhbhai National Institute of Technology, Surat": "svnit", "Maulana Azad National Institute of Technology Bhopal": "manit",
    "Atal Bihari Vajpayee Indian Institute of Information Technology & Management Gwalior": "iiitg",
    "National Institute of Technology, Tiruchirappalli": "nitt", "National Institute of Technology Karnataka, Surathkal": "nitk",
    "Punjab Engineering College, Chandigarh": "pec", "Indian Institute of Science, Bangalore": "iisc",
    "Indian Institute of Information Technology (IIIT), Sri City, Chittoor": "iiitsri",
    "Indian Institute of Information Technology(IIIT), Vadodara, Gujrat": "iiitv",
    "Pt. Dwarka Prasad Mishra Indian Institute of Information Technology, Design & Manufacture Jabalpur": "iiitdmj",
    "School of Planning & Architecture, New Delhi": "spad",
}
# keyword in an institute's name -> (city, state), for institutes the NIRF directory can't place
PLACE_HINTS = [
    ("deoghar", "Deoghar", "Jharkhand"), ("mesra", "Ranchi", "Jharkhand"), ("cu jharkhand", "Ranchi", "Jharkhand"), ("patna", "Patna", "Bihar"),
    ("bhagalpur", "Bhagalpur", "Bihar"), ("bathinda", "Bathinda", "Punjab"), ("ropar", "Ropar", "Punjab"), ("kokrajar", "Kokrajar", "Assam"),
    ("tezpur", "Tezpur", "Assam"), ("diu", "Diu", "Dadra and Nagar Haveli and Daman and Diu"), ("vadodara", "Vadodara", "Gujarat"),
    ("ahmedabad", "Ahmedabad", "Gujarat"), ("malda", "Malda", "West Bengal"), ("kalyani", "Kalyani", "West Bengal"),
    ("haridwar", "Haridwar", "Uttarakhand"), ("senapati", "Senapati", "Manipur"), ("imphal", "Imphal", "Manipur"),
    ("bhadohi", "Bhadohi", "Uttar Pradesh"), ("varanasi", "Varanasi", "Uttar Pradesh"), ("gorakhpur", "Gorakhpur", "Uttar Pradesh"),
    ("allahabad", "Prayagraj", "Uttar Pradesh"), ("amethi", "Amethi", "Uttar Pradesh"), ("salem", "Salem", "Tamil Nadu"),
    ("tiruchirappalli", "Tiruchirappalli", "Tamil Nadu"), ("chittoor", "Sri City", "Andhra Pradesh"), ("kurnool", "Kurnool", "Andhra Pradesh"),
    ("bhopal", "Bhopal", "Madhya Pradesh"), ("sagar", "Sagar", "Madhya Pradesh"), ("indore", "Indore", "Madhya Pradesh"),
    ("jabalpur", "Jabalpur", "Madhya Pradesh"), ("sonepat", "Sonepat", "Haryana"), ("kundli", "Sonepat", "Haryana"),
    ("una", "Una", "Himachal Pradesh"), ("agartala", "Agartala", "Tripura"), ("bangalore", "Bengaluru", "Karnataka"),
    ("raichur", "Raichur", "Karnataka"), ("naya raipur", "Naya Raipur", "Chhattisgarh"), ("bilaspur", "Bilaspur", "Chhattisgarh"),
    ("kashmir", "Srinagar", "Jammu and Kashmir"), ("srinagar", "Srinagar", "Jammu and Kashmir"), ("katra", "Katra", "Jammu and Kashmir"),
    ("new delhi", "New Delhi", "Delhi"), ("delhi", "New Delhi", "Delhi"), ("aizawl", "Aizawl", "Mizoram"), ("ajmer", "Ajmer", "Rajasthan"),
    ("aurangabad", "Aurangabad", "Maharashtra"), ("calicut", "Kozhikode", "Kerala"), ("kohima", "Kohima", "Nagaland"),
    ("itanagar", "Itanagar", "Arunachal Pradesh"), ("shillong", "Shillong", "Meghalaya"),
]


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _split_program(p):
    """'Computer Science and Engineering (4 Years, Bachelor of Technology)' -> ('Computer Science and Engineering', 'B.Tech', 4)"""
    m = re.match(r"^(.*)\((\d+)\s*Years?,\s*(.*)\)\s*$", p)
    if not m:
        return _clean(p), "B.Tech", 4
    branch, years, deg = _clean(m.group(1)), int(m.group(2)), m.group(3).lower()
    short = next((v for k, v in DEGREE if k in deg), _clean(m.group(3)))
    return branch, short, years


def _kind(name):
    n = name.lower()
    if ("indian institute of technology" in n and "information" not in n) or "indian institute of science, bangalore" in n:
        return "IIT"  # IISc's JoSAA seats are filled on JEE Advanced ranks, like the IITs
    if any(k in n for k in NIT_NAMES) or n.startswith("nit "):
        return "NIT"
    if "information technology" in n and ("indian institute" in n or "iiit" in n):
        return "IIIT"
    return "GFTI"


def _slug(name):
    a = institutes.aka(name)
    a = re.sub(r"\b(of|and|the|&|institute|technology|university|campus|off)\b", " ", a)
    return "j-" + re.sub(r"[^a-z0-9]+", "-", a.lower()).strip("-")[:40]


def _place(c, name):
    """City/state from the NIRF directory, else from the name's last word."""
    n = institutes.norm(name)
    r = c.execute("SELECT city, state FROM institutes WHERE key LIKE ? LIMIT 1", (n + "|%",)).fetchone()
    if not r:
        for cand in c.execute("SELECT name, city, state FROM institutes WHERE aka LIKE ? LIMIT 25", ("%" + institutes.aka(name).split()[-1] + "%",)).fetchall():
            if institutes.norm(cand["name"]).startswith(n[:18]):
                r = cand
                break
    if r:
        return r["city"], r["state"]
    low = " " + re.sub(r"[,()\-]", " ", name.lower()) + " "
    for kw, city, state in PLACE_HINTS:
        if f" {kw} " in low:
            return city, state
    return None, None


def _college_map(c, names):
    kite = c.execute("SELECT id, name, state FROM colleges").fetchall()
    by_norm = {}
    for k in kite:
        if "(" in k["name"]:
            continue  # "IIT Guwahati (B.Des)" style entries are not the institute
        by_norm.setdefault(institutes.norm(k["name"]), k["id"])
    out = {}
    for nm in names:
        if nm in JOSAA_ALIASES and c.execute("SELECT 1 FROM colleges WHERE id=?", (JOSAA_ALIASES[nm],)).fetchone():
            out[nm] = JOSAA_ALIASES[nm]
            continue
        n = institutes.norm(nm)
        cid = by_norm.get(n) or by_norm.get(institutes.norm(nm.split(",")[0]))
        if not cid:  # Kite names are short ("NIT Patna"): try the NIRF directory link
            r = c.execute("SELECT college_id FROM institutes WHERE key LIKE ? AND college_id IS NOT NULL LIMIT 1", (n + "|%",)).fetchone()
            cid = r["college_id"] if r else None
        if not cid:
            cid = _slug(nm)
            if not c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
                city, state = _place(c, nm)
                c.execute("INSERT INTO colleges(id,name,city,state,type,website,is_sample) VALUES (?,?,?,?,?,?,0)",
                          (cid, nm, city, state, _kind(nm), "https://josaa.nic.in"))
        out[nm] = cid
    return out


def _course(c, college_id, branch, degree, years, kind, cache):
    key = (college_id, degree, branch)
    if key in cache:
        return cache[key]
    route, exam = ("JoSAA-IIT", "jee-advanced") if kind == "IIT" else ("JoSAA", "jee-main")
    goal = "design" if degree in ("B.Arch", "B.Plan", "B.Des") else "engineering"
    name = f"{degree} {branch}"
    want = _norm_prog(name) if degree == "B.Tech" else None
    cid = None
    for row in c.execute("SELECT id, name FROM courses WHERE college_id=?", (college_id,)).fetchall():
        if row["name"] == name or (want and _norm_prog(row["name"]) == want and "dual" not in row["name"].lower()):
            cid = row["id"]
            break
    if cid:
        c.execute("UPDATE courses SET route=?, exam_id=?, metric='rank' WHERE id=?", (route, exam, cid))
    else:
        cid = c.execute("INSERT INTO courses(college_id,name,goal,route,exam_id,metric) VALUES (?,?,?,?,?,'rank')",
                        (college_id, name, goal, route, exam)).lastrowid
    cache[key] = cid
    return cid


def _rank(v):
    v = (v or "").strip()
    if not v or v.upper().endswith("P"):  # 'P' = preparatory-course rank: not comparable
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _drop_superseded(c, year, src):
    """Where an official figure exists for a course and year, portal copies give way. Courses the official
    file doesn't cover (e.g. seats that filled before the rounds published) keep their portal figures."""
    c.execute("""DELETE FROM cutoffs WHERE year=? AND source_url != ? AND course_id IN
                 (SELECT DISTINCT course_id FROM cutoffs WHERE source_url=? AND year=?)""", (year, src, src, year))


def load_josaa(force=False):
    f = DATA / "josaa_2026_orcr.json"
    if not f.exists():
        return 0
    d = json.loads(f.read_text())
    src, year, rnd = d["source"], d["year"], d["round"]
    have = db.q1("SELECT COUNT(*) AS n FROM cutoffs WHERE source_url=? AND year=?", (src, year))["n"]
    with db.tx() as c:
        # secondary-portal copies of the same year's JoSAA cut-offs give way to the official table
        _drop_superseded(c, year, src)
        if have and not force:
            return have
        c.execute("DELETE FROM cutoffs WHERE source_url=? AND year=?", (src, year))
        rows = [r for r in d["rows"] if r["quota"] in QUOTAS and r["seat"] in SEAT_CAT]
        cmap = _college_map(c, sorted({_clean(r["institute"]) for r in rows}))
        cache, n = {}, 0
        for r in rows:
            close = _rank(r["close"])
            if close is None:
                continue
            nm = _clean(r["institute"])
            branch, degree, years = _split_program(_clean(r["program"]))
            cid = _course(c, cmap[nm], branch, degree, years, _kind(nm), cache)
            pool = "Female-only" if r["gender"].startswith("Female") else "Gender-Neutral"
            c.execute("""INSERT INTO cutoffs(course_id,year,round,category,quota,gender_pool,opening_rank,closing_rank,source_url,is_sample)
                         VALUES (?,?,?,?,?,?,?,?,?,0)""", (cid, year, rnd, SEAT_CAT[r["seat"]], r["quota"], pool, _rank(r["open"]), close, src))
            n += 1
        _drop_superseded(c, year, src)
        c.execute("UPDATE colleges SET is_sample=0 WHERE id IN (SELECT DISTINCT co.college_id FROM courses co JOIN cutoffs cu ON cu.course_id=co.id WHERE cu.source_url=?)", (src,))
        # colleges this loader created on an earlier run that no longer get any rows (e.g. now matched by alias)
        c.execute("DELETE FROM courses WHERE college_id LIKE 'j-%' AND id NOT IN (SELECT course_id FROM cutoffs)")
        c.execute("DELETE FROM colleges WHERE id LIKE 'j-%' AND id NOT IN (SELECT college_id FROM courses)")
    institutes.load(force=True)  # re-link the directory to the new colleges
    return n


MH_ALIASES = [  # phrase in the CET Cell's college name -> Kite college id
    ("veermata jijabai", "vjti"), ("coep technological", "coep"), ("sardar patel institute of technology", "spit"),
    ("pune institute of computer technology", "pict"), ("walchand college of engineering", "wce"), ("dwarkadas j. sanghvi", "djsce"),
    ("dwarkadas j sanghvi", "djsce"), ("institute of chemical technology", "ictmumbai"), ("vishwakarma institute of technology", "vit_pune"),
    ("k. j. somaiya college of engineering", "kjsce"), ("k j somaiya college of engineering", "kjsce"),
    ("government college of engineering, amravati", "gcoea"), ("government college of engineering, chhatrapati sambhajinagar", "gecasb"),
    ("government college of engineering, aurangabad", "gecasb"),
]


MH_CODES = {"03012": "vjti", "16006": "coep", "03215": "spit", "06271": "pict", "06007": "wce", "03199": "djsce",
            "03036": "ictmumbai", "06273": "vit_pune", "01002": "gcoea", "02008": "gecasb"}  # official CET Cell college codes


def _mh_college(c, code, name, kite):
    low = name.lower()
    if code in MH_CODES and c.execute("SELECT 1 FROM colleges WHERE id=?", (MH_CODES[code],)).fetchone():
        return MH_CODES[code]
    for phrase, cid in MH_ALIASES:
        if phrase == "institute of chemical technology":
            continue  # also matches the Jalna and Aurangabad campuses; ICT Mumbai is matched by code
        if phrase in low and c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
            return cid
    n = institutes.norm(name)
    if n in kite:
        return kite[n]
    cid = f"mh-{code}"
    if not c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
        city = _clean(name.split(",")[-1]) if "," in name else None
        typ = "State" if low.startswith(("government", "govt")) or "university" in low and "deemed" not in low else "Private"
        c.execute("INSERT INTO colleges(id,name,city,state,type,website,is_sample) VALUES (?,?,?,?,?,?,0)",
                  (cid, name, city, "Maharashtra", typ, "https://fe2026.mahacet.org"))
    kite[n] = cid
    return cid


def _cap_course(branch, goal):
    if goal == "pharmacy":
        return "Pharm.D (Doctor of Pharmacy)" if "pharm d" in branch.lower() else "B.Pharm" if branch.strip().lower() == "pharmacy" else branch
    return "B.E./B.Tech " + branch


def load_mhtcet(force=False, fname="mhtcet_cap.json", goal="engineering"):
    """Official CAP cut-offs (Maharashtra seats, all colleges) from a CET Cell file in kite/data:
    {year, source, rows:[{code, college, branch, category, gender_pool, round, percentile}]}"""
    f = DATA / fname
    if not f.exists():
        return 0
    d = json.loads(f.read_text())
    src, year = d["source"], d["year"]
    have = db.q1("SELECT COUNT(*) AS n FROM cutoffs WHERE source_url=? AND year=?", (src, year))["n"]
    with db.tx() as c:
        _drop_superseded(c, year, src)
        if have and not force:
            return have
        c.execute("DELETE FROM cutoffs WHERE source_url=? AND year=?", (src, year))
        kite = {institutes.norm(k["name"]): k["id"] for k in c.execute("SELECT id, name FROM colleges WHERE state='Maharashtra'").fetchall()}
        cmap, cache, n = {}, {}, 0
        for r in d["rows"]:
            nm = _clean(r["college"])
            if r["code"] not in cmap:
                cmap[r["code"]] = _mh_college(c, r["code"], nm, kite)
            cid = cmap[r["code"]]
            key = (cid, r["branch"])
            if key not in cache:
                name = _cap_course(r["branch"], goal)
                want = _norm_prog(name if goal != "engineering" else r["branch"])
                row = next((x for x in c.execute("SELECT id, name, route FROM courses WHERE college_id=?", (cid,)).fetchall()
                            if _norm_prog(x["name"]) == want and x["route"] in ("MHT-CET CAP", "Private", None)), None)
                if row:
                    c.execute("UPDATE courses SET route='MHT-CET CAP', exam_id='mht-cet', metric='percentile' WHERE id=?", (row["id"],))
                cache[key] = row["id"] if row else c.execute(
                    "INSERT INTO courses(college_id,name,goal,route,exam_id,metric) VALUES (?,?,?,?,?,?)",
                    (cid, name, goal, "MHT-CET CAP", "mht-cet", "percentile")).lastrowid
            c.execute("""INSERT INTO cutoffs(course_id,year,round,category,quota,gender_pool,closing_rank,source_url,is_sample)
                         VALUES (?,?,?,?,?,?,?,?,0)""",
                      (cache[key], year, r["round"], r["category"], "HS", r.get("gender_pool") or "Gender-Neutral", r["percentile"], src))
            n += 1
        _drop_superseded(c, year, src)
        c.execute("DELETE FROM courses WHERE college_id LIKE 'mh-%' AND id NOT IN (SELECT course_id FROM cutoffs)")
        c.execute("DELETE FROM colleges WHERE id LIKE 'mh-%' AND id NOT IN (SELECT college_id FROM courses)")
    institutes.load(force=True)
    return n


MCC_QUOTAS = {"All India": "AI", "Open Seat Quota": "AI", "Self-Financed Merit Seat": "AI", "B.Sc Nursing All India": "AI"}  # deemed = self-financed
MCC_COURSE = {"MBBS": "MBBS", "BDS": "BDS", "B.Sc. Nursing": "B.Sc Nursing", "BSCN": "B.Sc Nursing"}
MCC_ALIASES = {"aiims, new delhi": "aiims-delhi", "maulana azad medical college": "mamc", "jipmer puducherry": "jipmer",
               "seth gs medical college": "gsmc", "grant medical college": "gmcmumbai", "b. j. medical college": "bjmc",
               "b.j. medical college": "bjmc", "government medical college, nagpur": "gmcnagpur", "armed forces medical college": "afmc"}
CITY_FIX = {"varansi": "varanasi", "bengaluru": "bangalore", "secunderabad": "hyderabad", "gurugram": "gurgaon", "prayagraj": "allahabad",
            "trivandrum": "thiruvananthapuram", "calicut": "kozhikode", "mysuru": "mysore", "belagavi": "belgaum", "kalaburagi": "gulbarga"}
DISTRICTS = {  # district towns of newer medical colleges that the NIRF directory doesn't list
    "Himachal Pradesh": "chamba", "Tamil Nadu": "omandurar maduranthagam lalithambigai vels", "Rajasthan": "pali dholpur baran tonk",
    "Haryana": "nalhar koriawas", "Maharashtra": "alibag", "Chhattisgarh": "kanker janjgir korba dantewada manendragarh kabeerdham jashpur",
    "Uttar Pradesh": "etah shahjahanpur vidur pilibhit badaun kushinagar deoria gonda auraiya firozabad sonebhadra",
    "Assam": "pragjyotishpur", "Odisha": "jajpur keonjhar kandhamal phulbani talcher", "West Bengal": "coochbehar rampurhat",
    "Karnataka": "chamrajanagar karwar chikkamagaluru kodagu yadgiri bagalkote", "Gujarat": "rajpipla",
    "Telangana": "vikarabad nirmal asifafabad asifabad bhupalpally narayanpet sircilla", "Jammu and Kashmir": "handwara",
    "Andaman and Nicobar Islands": "port blair", "Andhra Pradesh": "paderu", "Delhi": "maulana azad",
}
STATE_WORDS = {"rajasthan": "Rajasthan", "karnataka": "Karnataka", "tamil nadu": "Tamil Nadu", "uttar pradesh": "Uttar Pradesh", "up": "Uttar Pradesh",
               "u p": "Uttar Pradesh", "wb": "West Bengal", "west bengal": "West Bengal", "odisha": "Odisha", "odhisha": "Odisha", "orissa": "Odisha",
               "chattisgarh": "Chhattisgarh", "chhattisgarh": "Chhattisgarh", "kerala": "Kerala", "gujarat": "Gujarat", "maharashtra": "Maharashtra",
               "bihar": "Bihar", "assam": "Assam", "punjab": "Punjab", "haryana": "Haryana", "telangana": "Telangana", "andhra pradesh": "Andhra Pradesh",
               "madhya pradesh": "Madhya Pradesh", "jharkhand": "Jharkhand", "uttarakhand": "Uttarakhand", "himachal pradesh": "Himachal Pradesh"}


def _district_state(text):
    low = " " + " ".join(re.findall(r"[a-z]+", text.lower())) + " "
    for state, words in DISTRICTS.items():
        for w in ([words] if state in ("Andaman and Nicobar Islands", "Delhi") else words.split()):
            if f" {w} " in low:
                return w.title(), state
    for w, state in sorted(STATE_WORDS.items(), key=lambda x: -len(x[0])):
        if f" {w} " in low:
            return None, state
    return None, None


_city_idx = None
CITY_STOP = {"medical", "college", "institute", "hospital", "road", "nagar", "colony", "sciences", "science", "government", "district",
             "research", "university", "post", "near", "campus", "main", "city", "new", "east", "west", "north", "south", "sector", "dental"}


def _city_state(c, text):
    """Finds a known Indian city in the text (name + address) and returns (city, state), using the
    NIRF directory and Kite's colleges as a city -> state index."""
    global _city_idx
    if _city_idx is None:
        votes = {}
        for r in c.execute("SELECT city, state FROM institutes WHERE city IS NOT NULL AND state IS NOT NULL UNION ALL "
                           "SELECT city, state FROM colleges WHERE city IS NOT NULL AND state IS NOT NULL").fetchall():
            k = r["city"].strip().lower()
            if len(k) >= 4:
                votes.setdefault(k, {}).setdefault(r["state"], 0)
                votes[k][r["state"]] += 1
        _city_idx = {k: (k.title(), max(v, key=v.get)) for k, v in votes.items()}
        for alias, real in CITY_FIX.items():
            if real in _city_idx:
                _city_idx.setdefault(alias, _city_idx[real])
    toks = [t for t in re.findall(r"[a-z]+", text.lower()) if t not in CITY_STOP]
    for n in (2, 1):  # prefer two-word cities ("navi mumbai") over one-word matches
        for i in range(len(toks) - n + 1):
            k = " ".join(toks[i:i + n])
            if k in _city_idx:
                return _city_idx[k]
    return None, None


def _mcc_split(raw):
    """MCC prints 'Name, City,Address': the address starts at the first comma not followed by a space."""
    raw = _clean(raw)
    name = re.split(r",(?=\S)", raw, maxsplit=1)[0].strip(" ,")
    return name, raw


def _mcc_college(c, raw, kite, deemed=False):
    name, full = _mcc_split(raw)
    low = name.lower()
    for phrase, cid in MCC_ALIASES.items():
        if low.startswith(phrase) and c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
            return cid
    n = institutes.norm(name)
    if n in kite:
        return kite[n]
    m = re.search(r"(?:all india institute of medical sciences|aiims)[\s,.-]+([a-z]+)", low)
    if m and institutes.norm("AIIMS " + m.group(1)) in kite:
        return kite[institutes.norm("AIIMS " + m.group(1))]
    cid = "m-" + _slug(name).removeprefix("j-")
    if not c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
        # the city in the name first ("..., Jaipur"), then the name's own words, then the address
        city, state = _city_state(c, name.split(",")[-1]) if "," in name else (None, None)
        if not state:
            city, state = _city_state(c, name)
        if not state:
            city, state = _city_state(c, full)
        if not state:
            city, state = _district_state(name)
        if not state:
            city, state = _place(c, name)
        typ = "Deemed (private)" if deemed else "AIIMS" if low.startswith("aiims") or "all india institute of medical" in low else \
              "Government" if "government" in low or "govt" in low else "Medical"
        c.execute("INSERT INTO colleges(id,name,city,state,type,website,is_sample) VALUES (?,?,?,?,?,?,0)",
                  (cid, name, city, state, typ, "https://mcc.nic.in"))
    kite[n] = cid
    return cid


def load_mcc(force=False):
    """MCC NEET-UG all-India quota closing ranks (govt AIQ 15%, AIIMS/JIPMER, deemed & central universities)
    from kite/data/mcc_2026.json: {year, round, source, rows:[{institute, course, quota, category, close}]}"""
    f = DATA / "mcc_2026.json"
    if not f.exists():
        return 0
    d = json.loads(f.read_text())
    src, year, rnd = d["source"], d["year"], d["round"]
    have = db.q1("SELECT COUNT(*) AS n FROM cutoffs WHERE source_url=? AND year=?", (src, year))["n"]
    with db.tx() as c:
        _drop_superseded(c, year, src)
        if have and not force:
            return have
        c.execute("DELETE FROM cutoffs WHERE source_url=? AND year=?", (src, year))
        kite = {institutes.norm(k["name"]): k["id"] for k in c.execute(
            "SELECT DISTINCT co.id, co.name FROM colleges co JOIN courses cs ON cs.college_id=co.id WHERE cs.goal='medicine'").fetchall()}
        best, deemed = {}, set()
        for r in d["rows"]:
            quota = re.sub(r"-\s+", "-", _clean(r["quota"]))
            q, course = MCC_QUOTAS.get(quota), MCC_COURSE.get(r["course"])
            if not q or not course:
                continue
            if quota.startswith("Self-Financed"):
                deemed.add(r["institute"])
            k = (r["institute"], course, r["category"])
            best[k] = max(best.get(k, 0), r["close"])
        cmap, cache, n = {}, {}, 0
        for (inst, course, cat), close in best.items():
            if inst not in cmap:
                cmap[inst] = _mcc_college(c, inst, kite, deemed=inst in deemed)
            cid = cmap[inst]
            if (cid, course) not in cache:
                row = c.execute("SELECT id FROM courses WHERE college_id=? AND (name=? OR name LIKE ?) AND goal='medicine' ORDER BY id LIMIT 1",
                                (cid, course, course + " %")).fetchone()
                cache[(cid, course)] = row["id"] if row else c.execute(
                    "INSERT INTO courses(college_id,name,goal,route,exam_id,metric) VALUES (?,?,?,?,?,?)",
                    (cid, course, "medicine", "MCC", "neet-ug", "rank")).lastrowid
            c.execute("""INSERT INTO cutoffs(course_id,year,round,category,quota,gender_pool,closing_rank,source_url,is_sample)
                         VALUES (?,?,?,?,?,?,?,?,0)""", (cache[(cid, course)], year, rnd, cat, "AI", "Gender-Neutral", close, src))
            n += 1
        _drop_superseded(c, year, src)
        c.execute("DELETE FROM courses WHERE college_id LIKE 'm-%' AND id NOT IN (SELECT course_id FROM cutoffs)")
        c.execute("DELETE FROM colleges WHERE id LIKE 'm-%' AND id NOT IN (SELECT college_id FROM courses)")
    institutes.load(force=True)
    return n


CITY_ALIAS = {"bengaluru": "Bangalore", "bangalore urban": "Bangalore", "bangalore rural": "Bangalore", "mysuru": "Mysore",
              "belagavi": "Belgaum", "kalaburagi": "Gulbarga", "tumakuru": "Tumkur", "shivamogga": "Shimoga", "mangaluru": "Mangalore",
              "hubballi": "Hubli", "ballari": "Bellary", "vijayapura": "Bijapur", "davanagere": "Davangere"}


def _clean_place(p, state):
    p = re.sub(r"[-\d.\s]+$", "", re.sub(r"\s*-\s*\d.*$", "", (p or "").strip())).strip()
    if not p or p.lower() in (state.lower(), "india"):
        return None
    return CITY_ALIAS.get(p.lower(), p.title())


def load_state(fname, exam_id, route, prefix, quota="HS", goal="engineering", metric="rank"):
    """Official state-counselling closing ranks from a file in kite/data:
    {year, round, state, source, rows:[{code, college, place, branch, category, closing}]}.
    Colleges are matched to Kite's directory by name within the state, otherwise added with id <prefix><code>."""
    f = DATA / fname
    if not f.exists():
        return 0
    d = json.loads(f.read_text())
    src, year, state, rnd = d["source"], d["year"], d["state"], d.get("round") or 1
    have = db.q1("SELECT COUNT(*) AS n FROM cutoffs WHERE source_url=? AND year=?", (src, year))["n"]
    if have:
        return have
    with db.tx() as c:
        kite = {institutes.norm(k["name"]): k["id"] for k in c.execute("SELECT id, name FROM colleges WHERE state=?", (state,)).fetchall()}
        cmap, cache, n = {}, {}, 0
        for r in d["rows"]:
            if r["code"] not in cmap:
                name = _clean(r["college"])
                cid = kite.get(institutes.norm(name))
                if not cid:
                    cid = f"{prefix}{r['code'].lower()}"
                    if not c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
                        c.execute("INSERT INTO colleges(id,name,city,state,type,website) VALUES (?,?,?,?,?,?)",
                                  (cid, name, _clean_place(r.get("place"), state), state, "Engineering", src))
                cmap[r["code"]] = cid
            cid = cmap[r["code"]]
            branch = re.sub(r"\bDa Ta\b", "Data", r["branch"]).replace("Engg", "Engineering")
            key = (cid, branch)
            if key not in cache:
                name = branch if branch.lower().startswith(("b.", "bachelor")) else f"B.E. {branch}"
                row = next((x for x in c.execute("SELECT id, name FROM courses WHERE college_id=? AND exam_id=?", (cid, exam_id)).fetchall()
                            if _norm_prog(x["name"]) == _norm_prog(name)), None)
                cache[key] = row["id"] if row else c.execute(
                    "INSERT INTO courses(college_id,name,goal,route,exam_id,metric) VALUES (?,?,?,?,?,?)",
                    (cid, name, goal, route, exam_id, metric)).lastrowid
            q, rd = r.get("quota") or quota, r.get("round") or rnd
            if c.execute("SELECT 1 FROM cutoffs WHERE course_id=? AND year=? AND round=? AND category=? AND quota=? AND source_url=?",
                         (cache[key], year, rd, r["category"], q, src)).fetchone():
                continue  # the same branch listed twice in the source file: keep the first
            c.execute("""INSERT INTO cutoffs(course_id,year,round,category,quota,gender_pool,closing_rank,source_url,is_sample)
                         VALUES (?,?,?,?,?,'Gender-Neutral',?,?,0)""", (cache[key], year, rd, r["category"], q, r["closing"], src))
            n += 1
    institutes.load(force=True)
    return n


def load_all():
    return {"josaa": load_josaa(), "mhtcet": load_mhtcet(),
            "mhtcet_pharmacy": load_mhtcet(fname="mhtcet_pharmacy.json", goal="pharmacy"), "mcc": load_mcc(),
            "kcet": load_state("kcet_2026.json", "kcet", "KCET (KEA)", "ka-"),
            "wbjee": load_state("wbjee_2026.json", "wbjee", "WBJEE (WBJEEB)", "wb-")}
