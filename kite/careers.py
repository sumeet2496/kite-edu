"""A typical 10-year course and career path from joining, including study milestones and possible next steps.
Typical paths only (no salaries, no promises): real careers vary by college, city and effort."""
import re

from . import catalog

# field -> things that happen while studying and right after (the course's own careers fill in the jobs)
FIELD = {
    "Engineering & Technology": {"study": ["Core maths and science, first programming or lab courses", "Branch subjects; join a club, hackathon or technical team",
                                           "Electives and a summer internship", "Final-year project; campus placements or GATE / GRE / CAT preparation"],
                                 "next": "Higher studies option: M.Tech (GATE), MS abroad (GRE) or MBA (CAT) after 1–2 years of work"},
    "Medicine & Health": {"study": ["Anatomy, physiology, biochemistry", "Pathology, pharmacology, microbiology", "Clinical postings in hospital wards",
                                    "Clinical subjects and exams", "Compulsory rotating internship"],
                          "next": "NEET-PG / INI-CET for MD/MS, or a hospital job, public health or research"},
    "Law": {"study": ["Foundation subjects: constitution, contracts, legal methods", "Moot courts, legal aid clinic, first law-firm internship",
                      "Specialise: corporate, criminal, IP, policy", "Internships at firms, courts or chambers", "Final year: placements, judiciary or LLM preparation"],
            "next": "Bar Council enrolment, then a law firm, litigation, judiciary exams or an LLM"},
    "Commerce & Finance": {"study": ["Accounting, economics and business law basics", "Professional course levels (CA/CS/CMA) alongside, or core finance subjects",
                                     "Articleship / internship in an audit, tax or finance team"],
                           "next": "Professional qualification (CA/CS/CMA final), MBA (CAT) or an analyst job"},
    "Management": {"study": ["Business fundamentals: economics, marketing, accounts", "Specialise and take a summer internship",
                             "Live projects, case competitions, placements"],
                   "next": "Management trainee or analyst role, then an MBA (CAT/GMAT) after 2–3 years of work"},
    "Design & Creative": {"study": ["Foundation year: drawing, materials, visual thinking", "Choose a specialisation; build a portfolio from projects",
                                    "Industry internship or studio project", "Graduation project shown to recruiters"],
                          "next": "Junior designer at a studio or company, freelancing, or a master's in design"},
    "Pure Science & Research": {"study": ["Core science courses and labs", "Choose a major; summer research internship (IISc, IISER, TIFR programmes)",
                                          "Advanced courses and a research project", "Thesis; prepare for JAM / GATE / GRE / CSIR-NET"],
                                "next": "M.Sc or PhD with a fellowship, or a data, research or teaching job"},
    "Humanities & Social Sciences": {"study": ["Introductory courses across your subjects", "Pick your major; write, research, join societies",
                                               "Internship with an NGO, newspaper, think tank or company"],
                                     "next": "Master's (CUET-PG / abroad), UPSC or state services preparation, or a job in media, policy or education"},
    "Media & Communication": {"study": ["Writing, reporting and media basics", "Production skills: video, audio, digital", "Internship at a newsroom, agency or studio"],
                              "next": "Reporter, content or communications role, or a master's in media"},
    "Education": {"study": ["Subject courses plus teaching methods", "School internships and practice teaching", "Teaching practice and assessment",
                            "Final-year school internship"],
                  "next": "Clear CTET / state TET and teach, or a master's in education"},
    "Defence": {"study": ["Academy training: academics, drill, physical training", "Service-specific training", "Commissioning as an officer"],
                "next": "Officer postings; later staff courses and specialisations"},
    "Aviation": {"study": ["Ground school: navigation, meteorology, regulations", "Flying hours toward the licence", "Licence checks (CPL) and type rating"],
                 "next": "First officer with an airline, or flying instructor while building hours"},
    "Hospitality": {"study": ["Food production, front office, housekeeping basics", "Industrial training at a hotel", "Specialise: F&B, rooms, events"],
                    "next": "Management trainee at a hotel group, or cruise, aviation or events roles"},
    "Agriculture": {"study": ["Soil science, agronomy, plant science", "Field work and crop production", "Rural work experience (RAWE)", "Specialise and project"],
                    "next": "ICAR / state agriculture jobs, agri-business, banking (agri officer) or M.Sc"},
    "Government": {"study": ["Graduate in any subject while preparing", "Prelims and mains preparation", "Attempts and interviews"],
                   "next": "Service posting after selection; keep a backup career while preparing"},
    "Skills & Vocational": {"study": ["Hands-on trade training", "Apprenticeship or on-the-job training"],
                            "next": "Skilled job, own business, or a diploma / degree later"},
    "Sports": {"study": ["Sports science and coaching basics", "Training, competitions and certifications", "Internship with a team or academy"],
               "next": "Coach, trainer, sports management or physiotherapy-related roles"},
}


def _years(duration):
    m = re.search(r"(\d+(?:\.\d+)?)", duration or "")
    return max(1, min(6, round(float(m.group(1))))) if m else 3


def ten_year_path(path):
    """Project study years, the transition to work or further study, and early career growth."""
    f = FIELD.get(path["field"], {"study": ["Core subjects of the course", "Specialise and take an internship", "Projects and placements"],
                                  "next": "A first job in the field, or higher studies"})
    years = _years(path.get("duration"))
    careers = path.get("careers") or []
    out = []
    for y in range(1, 11):
        if y <= years:
            study = f["study"]
            # spread the field's study milestones across the course's years
            idx = min(len(study) - 1, round((y - 1) * (len(study) - 1) / max(1, years - 1))) if years > 1 else 0
            out.append({"year": y, "phase": "Studying", "title": f"Year {y} of {path['name'].split(' (')[0]}", "detail": study[idx]})
        elif y == years + 1:
            first = careers[0] if careers else "a first job in the field"
            out.append({"year": y, "phase": "First job or next study", "title": f"Start as {first}" if careers else "First job",
                        "detail": f["next"]})
        else:
            role = careers[min(len(careers) - 1, y - years - 1)] if careers else "a growing role"
            out.append({"year": y, "phase": "Career growth", "title": f"Build experience: {role}",
                        "detail": "A possible next step is more responsibility, a specialisation, or a move into "
                                  + (", ".join(careers[1:3]) if len(careers) > 2 else "a related role")})
    return {"path_id": path["id"], "name": path["name"], "duration": path.get("duration"), "years": out,
            "note": "A typical 10-year illustration, not a promise. Course length and career steps vary by programme, college, and your choices."}


def path_for(path_id):
    p = catalog.DISCOVERY_PATH_BY_ID.get(path_id)
    return ten_year_path(p) if p else None
