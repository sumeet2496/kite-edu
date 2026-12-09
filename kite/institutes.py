"""All-India institute directory, built from the official NIRF lists (ranked, rank bands and every
participating institution). Kept apart from `colleges`, which holds only institutes Kite has
verified courses and cut-offs for; `college_id` links the two when they are the same place."""
import json
import re
from pathlib import Path

from . import db

DATA = Path(__file__).parent / "data" / "nirf_2025.json"

# NIRF category -> (label shown to students, Kite goal it maps to)
CATEGORIES = {
    "Overall": ("Overall", None), "University": ("Universities", None), "College": ("Colleges (arts, science, commerce)", "liberal-arts"),
    "Research": ("Research institutions", "science"), "Engineering": ("Engineering", "engineering"), "Management": ("Management", "management"),
    "Pharmacy": ("Pharmacy", "pharmacy"), "Medical": ("Medical", "medicine"), "Dental": ("Dental", "medicine"), "Law": ("Law", "law"),
    "Architecture": ("Architecture & planning", "design"), "Agriculture": ("Agriculture & allied", "agriculture"),
    "Innovation": ("Innovation", None), "OPENUNIVERSITY": ("Open universities", None), "SKILLUNIVERSITY": ("Skill universities", None),
    "STATEPUBLICUNIVERSITY": ("State public universities", None),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS institutes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,             -- normalised name + state, for de-duplication
    name TEXT NOT NULL, city TEXT, state TEXT,
    aka TEXT,                             -- short form for search: "IIT Bombay", "NIT Tiruchirappalli"
    categories TEXT,                      -- JSON list of NIRF categories it took part in
    ranks TEXT,                           -- JSON {category: rank (int) or band ("101-150")}
    best_rank INTEGER,                    -- best numeric rank in any category (NULL if unranked/band only)
    nirf_ids TEXT,                        -- JSON list of NIRF institute ids (IR-E-U-0456 ...)
    college_id TEXT,                      -- matching Kite college with courses and cut-offs, if any
    nirf_year INTEGER, source_url TEXT
);
CREATE INDEX IF NOT EXISTS idx_inst_state ON institutes(state);
CREATE INDEX IF NOT EXISTS idx_inst_rank ON institutes(best_rank);
CREATE VIRTUAL TABLE IF NOT EXISTS institutes_fts USING fts5(name, aka, city, state, content='institutes', content_rowid='id');
"""

STATE_FIX = {"Pondicherry": "Puducherry", "Orissa": "Odisha"}
ABBR = [("indian institute of technology", "iit"), ("national institute of technology", "nit"),
        ("indian institute of information technology", "iiit"), ("indian institute of management", "iim"),
        ("all india institute of medical sciences", "aiims"), ("indian institute of science education and research", "iiser"),
        ("indian institute of science education & research", "iiser"), ("national law university", "nlu"),
        ("school of planning and architecture", "spa")]


def norm(name):
    s = (name or "").lower().replace("&", " and ")
    for long, short in ABBR:
        s = s.replace(long, short)
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"\b(the|of|at|deemed to be university|autonomous)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def aka(name):
    s = (name or "").lower()
    for long, short in ABBR:
        s = s.replace(long, short.upper())
    s = re.sub(r"[(),]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _key(name, state):
    return norm(name) + "|" + (state or "").lower().replace(" ", "")


def _link_kite_colleges(c):
    """Match NIRF institutes to Kite's own colleges by normalised name (and state)."""
    kite = c.execute("SELECT id, name, state FROM colleges").fetchall()
    by_norm, words = {}, []
    for k in kite:
        kn = re.sub(r"\(.*?\)", " ", k["name"])
        by_norm.setdefault(norm(kn), []).append(k)
        words.append((re.findall(r"[a-z0-9]+", aka(kn)), k))
    for r in c.execute("SELECT id, name, state FROM institutes").fetchall():
        n = norm(r["name"])
        cands = by_norm.get(n, []) or by_norm.get(norm(r["name"].split(",")[0]), [])
        if not cands:  # NIRF name has extra trailing words (city, "deemed university"): Kite's name must be a whole-word prefix
            w = re.findall(r"[a-z0-9]+", aka(r["name"]))
            cands = [k for kw, k in words if len(kw) >= 2 and w[:len(kw)] == kw]
        cands = [k for k in cands if k["state"] == r["state"]]
        if len(cands) > 1:  # "IIT Guwahati" and "IIT Guwahati (B.Des)": the plain entry is the institute
            cands = [k for k in cands if "(" not in k["name"]] or cands
        if len(cands) == 1:
            c.execute("UPDATE institutes SET college_id=? WHERE id=?", (cands[0]["id"], r["id"]))


ALIASES = {  # Kite college id -> exact NIRF 2025 name, where short names don't match by rule
    "vnit": "Visvesvaraya National Institute of Technology, Nagpur", "bits": "Birla Institute of Technology & Science -Pilani",
    "aiims-delhi": "All India Institute of Medical Sciences, Delhi", "nlsiu": "National Law School of India University",
    "nalsar": "Nalsar University of Law", "iitism": "Indian Institute of Technology (Indian School of Mines)",
    "mnnit": "Motilal Nehru National Institute of Technology", "mnit": "Malaviya National Institute of Technology",
    "svnit": "Sardar Vallabhbhai National Institute of Technology", "manit": "Maulana Azad National Institute of Technology",
    "iiitg": "Atal Bihari Vajpayee Indian Institute of Information Technology and Management",
    "iiith": "International Institute of Information Technology Hyderabad", "iiitb": "International Institute of Information Technology Bangalore",
    "spad": "School of Planning and Architecture New Delhi", "iiserp": "Indian Institute of Science Education & Research Pune",
    "iiserk": "Indian Institute of Science Education & Research Kolkata", "iiserm": "Indian Institute of Science Education & Research, Mohali",
    "iiserb": "Indian Institute of Science Education & Research Bhopal",
    "vjti": "Veermata Jijabai Technological Institute,  (VJTI, Mumbai)", "pict": "Pune Institute of Computer Technology",
}


def _apply_aliases(c):
    for cid, name in ALIASES.items():
        if c.execute("SELECT 1 FROM colleges WHERE id=?", (cid,)).fetchone():
            c.execute("UPDATE institutes SET college_id=? WHERE name=? AND college_id IS NULL", (cid, re.sub(r"\s+", " ", name).strip()))


def load(force=False):
    """Idempotent: rebuilds the directory only when the data file changed (row count differs)."""
    with db.tx() as c:
        cols = [r["name"] for r in c.execute("PRAGMA table_info(institutes)").fetchall()]
        if cols and "aka" not in cols:  # older layout: rebuild
            c.executescript("DROP TABLE IF EXISTS institutes_fts; DROP TABLE institutes;")
        c.executescript(SCHEMA)
    if not DATA.exists():
        return 0
    d = json.loads(DATA.read_text())
    rows = {}

    def add(r, cat, rank=None, band=None, nid=None):
        state = STATE_FIX.get((r.get("state") or "").strip(), (r.get("state") or "").strip())
        name = re.sub(r"\s+", " ", r["name"]).strip()
        if not name:
            return
        k = _key(name, state)
        x = rows.setdefault(k, {"name": name, "city": (r.get("city") or "").strip(), "state": state, "categories": [], "ranks": {}, "ids": []})
        if cat not in x["categories"]:
            x["categories"].append(cat)
        if rank is not None:
            x["ranks"][cat] = rank
        elif band and cat not in x["ranks"]:
            x["ranks"][cat] = band
        if nid and nid not in x["ids"]:
            x["ids"].append(nid)

    for cat, lst in d.get("ranked", {}).items():
        for r in lst:
            add(r, cat, rank=r["rank"], nid=r.get("nirf_id"))
    for cat, lst in d.get("bands", {}).items():
        for r in lst:
            add(r, cat, band=r["band"])
    for cat, lst in d.get("participants", {}).items():
        for r in lst:
            add(r, cat)

    have = db.q1("SELECT COUNT(*) AS n FROM institutes")["n"]
    if have == len(rows) and not force:
        return have
    with db.tx() as c:
        c.execute("DELETE FROM institutes")
        for k, x in rows.items():
            nums = [v for v in x["ranks"].values() if isinstance(v, int)]
            c.execute("""INSERT INTO institutes(key,name,city,state,aka,categories,ranks,best_rank,nirf_ids,nirf_year,source_url)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                      (k, x["name"], x["city"], x["state"], aka(x["name"]), json.dumps(x["categories"]), json.dumps(x["ranks"]),
                       min(nums) if nums else None, json.dumps(x["ids"]), d.get("year"), d.get("source")))
        c.execute("INSERT INTO institutes_fts(institutes_fts) VALUES('rebuild')")
        _link_kite_colleges(c)
        _apply_aliases(c)
    return len(rows)


def _row(r):
    r = dict(r)
    r["categories"] = json.loads(r["categories"] or "[]")
    r["ranks"] = json.loads(r["ranks"] or "{}")
    r["nirf_ids"] = json.loads(r.pop("nirf_ids") or "[]")
    r.pop("key", None)
    r["labels"] = {c: CATEGORIES.get(c, (c, None))[0] for c in r["categories"]}
    return r


NICK = {"trichy": "tiruchirappalli", "iisc": "indian institute of science", "bhu": "banaras hindu", "jnu": "jawaharlal nehru university",
        "du": "delhi university", "amu": "aligarh muslim", "jmi": "jamia millia", "srcc": "shri ram college commerce", "lsr": "lady shri ram",
        "nlsiu": "national law school", "nalsar": "nalsar", "vit": "vellore institute", "bits": "birla institute technology science",
        "ict": "institute chemical technology", "vjti": "veermata jijabai", "dtu": "delhi technological", "nsut": "netaji subhas",
        "surathkal": "karnataka", "calicut": "calicut", "kgp": "kharagpur", "mumbai": "mumbai", "bangalore": "bengaluru", "madras": "madras"}


def search(q=None, state=None, category=None, ranked=False, sort="rank", limit=30, offset=0):
    where, args = [], []
    if q:
        terms = [x for t in re.findall(r"\w+", q.lower()) for x in NICK.get(t, t).split()]
        if terms:
            where.append("i.id IN (SELECT rowid FROM institutes_fts WHERE institutes_fts MATCH ?)")
            args.append(" ".join(f'"{t}"*' for t in terms))
    if state:
        where.append("i.state = ?"); args.append(state)
    if category:
        where.append("EXISTS (SELECT 1 FROM json_each(i.categories) WHERE value = ?)"); args.append(category)
    if ranked:
        where.append("(i.best_rank IS NOT NULL OR i.ranks != '{}')")
    w = ("WHERE " + " AND ".join(where)) if where else ""
    if category:  # sort by the rank in the chosen category; bands after numbers; unranked last
        order = (f"ORDER BY CASE WHEN json_type(i.ranks, '$.\"{category}\"')='integer' THEN json_extract(i.ranks, '$.\"{category}\"') "
                 f"WHEN json_extract(i.ranks, '$.\"{category}\"') IS NOT NULL THEN 500 + CAST(json_extract(i.ranks, '$.\"{category}\"') AS INTEGER) "
                 "ELSE 99999 END, i.name")
    else:
        order = "ORDER BY i.name" if sort == "name" else "ORDER BY COALESCE(i.best_rank, CASE WHEN i.ranks != '{}' THEN 900 ELSE 99999 END), i.name"
    total = db.q1(f"SELECT COUNT(*) AS n FROM institutes i {w}", tuple(args))["n"]
    rows = db.q(f"SELECT i.* FROM institutes i {w} {order} LIMIT ? OFFSET ?", tuple(args) + (limit, offset))
    return {"total": total, "results": [_row(r) for r in rows]}


def facets():
    states = db.q("SELECT state, COUNT(*) AS n FROM institutes WHERE state != '' GROUP BY state ORDER BY state")
    cats = []
    for k, (label, _) in CATEGORIES.items():
        n = db.q1("SELECT COUNT(*) AS n FROM institutes WHERE EXISTS (SELECT 1 FROM json_each(categories) WHERE value=?)", (k,))["n"]
        if n:
            cats.append({"id": k, "label": label, "n": n})
    tot = db.q1("SELECT COUNT(*) AS n, SUM(best_rank IS NOT NULL OR ranks != '{}') AS ranked, SUM(college_id IS NOT NULL) AS linked FROM institutes")
    return {"states": states, "categories": cats, "total": tot["n"], "ranked": tot["ranked"], "linked": tot["linked"],
            "year": (db.q1("SELECT MAX(nirf_year) AS y FROM institutes") or {}).get("y"),
            "source": "https://www.nirfindia.org/Rankings/2025/Ranking.html"}


def get(ids):
    ids = [int(i) for i in ids if str(i).isdigit()][:4]
    if not ids:
        return []
    rows = db.q(f"SELECT * FROM institutes WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))
    out = []
    for r in rows:
        x = _row(r)
        if x["college_id"]:  # what Kite knows beyond NIRF: courses, fees, last cut-off
            x["kite"] = db.q("""SELECT co.name AS course, co.exam_id, co.fee_lakh_per_year, co.fee_source,
                                       (SELECT closing_rank FROM cutoffs cu WHERE cu.course_id=co.id AND cu.category='GEN'
                                        ORDER BY year DESC, round DESC LIMIT 1) AS gen_close
                                FROM courses co WHERE co.college_id=? ORDER BY co.name LIMIT 12""", (x["college_id"],))
        out.append(x)
    order = {i: n for n, i in enumerate(ids)}
    return sorted(out, key=lambda x: order.get(x["id"], 9))
