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


def load_mhtcet(force=False):
    """Official CAP cut-offs (Maharashtra seats, all colleges) from kite/data/mhtcet_cap.json:
    {year, source, rows:[{code, college, branch, category, gender_pool, round, percentile}]}"""
    f = DATA / "mhtcet_cap.json"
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
                want = _norm_prog(r["branch"])
                row = next((x for x in c.execute("SELECT id, name, route FROM courses WHERE college_id=?", (cid,)).fetchall()
                            if _norm_prog(x["name"]) == want and x["route"] in ("MHT-CET CAP", "Private", None)), None)
                if row:
                    c.execute("UPDATE courses SET route='MHT-CET CAP', exam_id='mht-cet', metric='percentile' WHERE id=?", (row["id"],))
                cache[key] = row["id"] if row else c.execute(
                    "INSERT INTO courses(college_id,name,goal,route,exam_id,metric) VALUES (?,?,?,?,?,?)",
                    (cid, "B.E./B.Tech " + r["branch"], "engineering", "MHT-CET CAP", "mht-cet", "percentile")).lastrowid
            c.execute("""INSERT INTO cutoffs(course_id,year,round,category,quota,gender_pool,closing_rank,source_url,is_sample)
                         VALUES (?,?,?,?,?,?,?,?,0)""",
                      (cache[key], year, r["round"], r["category"], "HS", r.get("gender_pool") or "Gender-Neutral", r["percentile"], src))
            n += 1
        _drop_superseded(c, year, src)
        c.execute("DELETE FROM courses WHERE college_id LIKE 'mh-%' AND id NOT IN (SELECT course_id FROM cutoffs)")
        c.execute("DELETE FROM colleges WHERE id LIKE 'mh-%' AND id NOT IN (SELECT college_id FROM courses)")
    institutes.load(force=True)
    return n


def load_all():
    return {"josaa": load_josaa(), "mhtcet": load_mhtcet()}
