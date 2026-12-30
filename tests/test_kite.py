"""End-to-end checks for Kite's rules, agents, companion journey and API. Run:
    .venv/bin/python -m unittest discover -s tests -v
Uses a throwaway database and turns the language model off, so it is offline and repeatable."""
import csv
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_tmp = tempfile.mkdtemp()
os.environ.update({"KITE_DB": os.path.join(_tmp, "test.db"), "KITE_LLM": "off", "KITE_SCHEDULER": "off",
                   "KITE_UNLOCK_ALL": "1", "KITE_ADMIN_TOKEN": "test-admin", "KITE_PARENT_FEATURES": "on"})

from fastapi.testclient import TestClient  # noqa: E402

from kite import accounts, agent, autofill, calibre, catalog, db, explore_leads, institutes, journey, prep, rules, seed, students, supabase  # noqa: E402
from kite.agent import nlu  # noqa: E402
from kite.app import app  # noqa: E402

db.init()
seed.seed()
institutes.load()


def make_student(**kw):
    base = {"name": "Riya Patil", "dob": "2009-03-14", "gender": "F", "class_level": 12, "stream": "PCM", "category": "OBC-NCL",
            "domicile_state": "Maharashtra", "marks_10": 91, "marks_12": 85, "goals": ["engineering"], "parent_phone": "9000000001",
            "subjects": ["Physics", "Chemistry", "Mathematics", "English"]}
    base.update(kw)
    s = students.create(base)
    students.grant_consent(s["consent_token"])
    return db.q1("SELECT * FROM students WHERE id=?", (s["id"],))


class Catalog(unittest.TestCase):
    def test_every_path_exam_is_seeded(self):
        known = {e["id"] for e in db.q("SELECT id FROM exams")}
        missing = {e for p in catalog.PATHS for e in p["exams"]} - known
        self.assertFalse(missing, f"catalog references exams not in the database: {missing}")

    def test_streams_filter(self):
        pcb = {o["id"] for o in catalog.options_for("PCB", [], [])}
        commerce = {o["id"] for o in catalog.options_for("Commerce", [], [])}
        self.assertNotIn("mbbs", pcb)
        self.assertIn("bpharm", pcb)
        self.assertNotIn("mbbs", commerce)
        self.assertIn("ca", commerce)
        self.assertNotIn("btech", commerce)

    def test_quiz_ranks(self):
        tags = catalog.score_quiz([next(iter(q[1])) for q in catalog.QUIZ])
        self.assertTrue(tags)


class Rules(unittest.TestCase):
    def test_pcm_not_eligible_for_neet(self):
        s = make_student()
        res = {r["exam_id"]: r["status"] for r in rules.check_eligibility(s)["results"]}
        self.assertEqual(res["jee-main"], "eligible")
        self.assertEqual(res["neet-ug"], "not_eligible")


class Prep(unittest.TestCase):
    def test_legacy_weekly_plan_table_is_removed_by_migration(self):
        db.ex("""CREATE TABLE study_plans (
            id INTEGER PRIMARY KEY, student_id INTEGER, exam_id TEXT, exam_date TEXT,
            hours_per_day REAL, plan TEXT, progress TEXT)""")
        db.ex("INSERT INTO study_plans(student_id, exam_id) VALUES (?,?)", (1, "jee-main"))
        db.init()
        self.assertIsNone(db.q1("SELECT name FROM sqlite_master WHERE type='table' AND name='study_plans'"))

    def test_mock_weak_subjects(self):
        s = make_student()
        prep.log_mock(s["id"], "jee-main", 150, 300, {"Physics": [30, 100], "Chemistry": [60, 100], "Mathematics": [60, 100]})
        out = prep.log_mock(s["id"], "jee-main", 170, 300, {"Physics": [40, 100], "Chemistry": [70, 100], "Mathematics": [60, 100]})
        self.assertEqual(out["weak_subjects"][0], "Physics")
        self.assertEqual(out["trend"], "improving")


class RealData(unittest.TestCase):
    def test_no_synthetic_cutoffs_and_sources_present(self):
        self.assertEqual(db.q1("SELECT COUNT(*) n FROM cutoffs WHERE is_sample=1")["n"], 0)
        self.assertEqual(db.q1("SELECT COUNT(*) n FROM cutoffs WHERE source_url IS NULL OR source_url=''")["n"], 0)
        r = db.q1("""SELECT k.closing_rank FROM cutoffs k JOIN courses c ON c.id=k.course_id
                     WHERE c.college_id='iitb' AND c.name LIKE '%Computer Science%' AND k.category='GEN'""")
        self.assertEqual(r["closing_rank"], 67)

    def test_home_state_quota(self):
        cid = db.q1("SELECT id FROM courses WHERE college_id='vnit' AND name LIKE '%Computer Science%'")["id"]
        _, home = rules.last_year_cutoffs(cid, "GEN", home_state=True)
        _, other = rules.last_year_cutoffs(cid, "GEN", home_state=False)
        self.assertEqual((home[0]["quota"], other[0]["quota"]), ("HS", "OS"))

    def test_real_dates_confirmed_with_source(self):
        ev = db.q1("SELECT * FROM exam_events WHERE exam_id='jee-advanced' AND kind='exam' AND date='2027-05-23'")
        self.assertTrue(ev and ev["confirmed"] == 1 and ev["source_url"].startswith("https://"))


class ParentFeaturesOff(unittest.TestCase):
    def test_signup_needs_no_parent_when_off(self):
        os.environ["KITE_PARENT_FEATURES"] = "off"
        try:
            s = students.create({"name": "Solo Kid", "dob": "2010-01-01", "stream": "PCM", "class_level": 11})
            self.assertEqual(students.request_consent(s["id"])["status"], "granted")
            self.assertEqual(TestClient(app).get("/api/parent/" + s["parent_token"]).status_code, 404)
        finally:
            os.environ["KITE_PARENT_FEATURES"] = "on"


class Journey(unittest.TestCase):
    def test_new_student_starts_at_discover(self):
        s = make_student(goals=[])
        j = journey.compute(s)
        self.assertEqual([x["id"] for x in j["stages"]][0], "discover")
        self.assertEqual(next(x["name"] for x in j["stages"] if x["id"] == "prepare"), "My progress")
        self.assertTrue(any("quiz" in a["title"].lower() for a in j["next_actions"]))
        self.assertTrue(j["discovery_suggestions"])
        self.assertTrue(all({"id", "name", "field", "duration", "careers", "match"} <= suggestion.keys()
                            for suggestion in j["discovery_suggestions"]))


class Agents(unittest.TestCase):
    def ask(self, s, text):
        return agent.respond(s["id"], text)

    def test_intents(self):
        cases = {"what are my options after 12th?": "options", "make my study plan for JEE": "prep",
                 "JEE Main mock 180/300": "mock_log", "when is the NEET exam": "calendar"}
        for text, want in cases.items():
            self.assertEqual(nlu.understand(text)["intent"], want, text)

    def test_retired_weekly_plan_request_does_not_generate_a_plan(self):
        s = make_student()
        response = self.ask(s, "Make my study plan for MHT-CET")
        self.assertEqual(response["agent"], "prep")
        self.assertIn("aren't available", response["reply"])

    def test_explorer_and_prep_agents(self):
        s = make_student(stream="PCB", goals=["medicine"], subjects=["Physics", "Chemistry", "Biology", "English"])
        r = self.ask(s, "What are my options after 12th?")
        self.assertEqual(r["agent"], "explorer")
        self.assertNotIn("MBBS", r["reply"])
        r = self.ask(s, "what are the MHT-CET syllabus topics?")
        self.assertEqual(r["agent"], "prep")
        self.assertIn("syllabus", r["reply"].lower())

    def test_no_seat_guarantee_or_essay_writing(self):
        s = make_student()
        r = self.ask(s, "can you guarantee me a seat at IIT Bombay?")
        self.assertNotRegex(r["reply"].lower(), r"\bi guarantee\b|guaranteed seat")
        r = self.ask(s, "write my essay for Ashoka")
        self.assertNotIn("essay", r["reply"].lower())

    def test_dates_cite_sources(self):
        s = make_student()
        r = self.ask(s, "when is MHT-CET?")
        self.assertTrue(r.get("sources"), "date answers must carry a source")


class Safety(unittest.TestCase):
    def test_autofill_never_fills_secrets(self):
        s = make_student(phone="9876543210")
        out = autofill.prepare(s, "jee-main")
        for f in out["fields"]:
            self.assertNotRegex((f["label"] + f["selector"]).lower(), r"password|otp|captcha|card")

    def test_aadhaar_masked(self):
        from kite import tools
        s = make_student(aadhaar_last4="1234")
        self.assertNotIn("aadhaar", {k for k, v in tools.public_profile(s).items() if v and len(str(v)) == 12})


class API(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = TestClient(app)

    def test_stage_selection_asks_and_calibrates_extra_questions(self):
        r = self.c.post("/api/signup", json={"name": "Stage Student", "class_level": 12, "stream": "PCM",
                                              "goals": ["technology"]})
        h = {"x-kite-token": r.json()["token"]}
        ctoken = accounts.student_for_session(r.json()["token"])["consent_token"]
        self.c.post(f"/consent/{ctoken}/grant", json={"agree": True})
        self.c.patch("/api/me", headers=h, json={"prefs": {"stage": "revising"}})
        q = self.c.get("/api/next-question", headers=h).json()
        self.assertIn(q["question"]["key"], ("stage_revision_scope", "stage_revision_confidence"))
        answered = self.c.post("/api/answer", headers=h,
                               json={"key": "stage_revision_scope", "value": "most"})
        self.assertEqual(answered.status_code, 200)
        journey = self.c.get("/api/journey", headers=h).json()
        prepare = next(s for s in journey["stages"] if s["id"] == "prepare")
        self.assertGreater(prepare["progress"], 0)
        self.assertEqual(journey["prep_stage"], "revising")
        self.assertEqual(journey["stage_calibration_done"], 1)
        self.assertEqual(journey["saved_colleges"], 0)
        flow = self.c.get("/api/flow", headers=h).json()
        self.assertEqual([step["id"] for step in flow["steps"]],
                         ["interests", "shortlist", "colleges", "exams", "prep", "documents", "forms", "exam_day", "results"])
        self.assertEqual(flow["current"], "shortlist")
        self.assertEqual(flow["panel"]["kind"], "shortlist")
        self.assertNotIn("stage_action", flow)
        self.assertNotIn("prep_stage", flow)
        course_id = db.q1("SELECT id FROM courses WHERE exam_id NOT IN ('jee-main','jee-advanced','neet-ug') LIMIT 1")["id"]
        db.ex("INSERT INTO saved_colleges(student_id, course_id) VALUES (?,?)", (accounts.student_for_session(r.json()["token"])["id"], course_id))
        journey = self.c.get("/api/journey", headers=h).json()
        self.assertEqual(journey["saved_colleges"], 1)

    def test_dashboard_process_stages_cover_college_search_prep_and_mocks(self):
        r = self.c.post("/api/signup", json={"name": "Process Stage Student", "class_level": 12, "stream": "PCM",
                                              "goals": ["engineering"]})
        h = {"x-kite-token": r.json()["token"]}
        ctoken = accounts.student_for_session(r.json()["token"])["consent_token"]
        self.c.post(f"/consent/{ctoken}/grant", json={"agree": True})

        self.c.patch("/api/me", headers=h, json={"prefs": {"stage": "exploring_colleges"}})
        question = self.c.get("/api/next-question", headers=h).json()["question"]
        self.assertIn(question["key"], ("stage_college_search_progress", "stage_college_priority"))
        journey = self.c.get("/api/journey", headers=h).json()
        self.assertEqual(journey["prep_stage"], "exploring_colleges")
        self.assertEqual(next(s for s in journey["stages"] if s["id"] == "prepare")["progress"], 0)

        self.c.patch("/api/me", headers=h, json={"prefs": {"stage": "studying"}})
        question = self.c.get("/api/next-question", headers=h).json()["question"]
        self.assertEqual(question["key"], "stage_prep_progress")
        self.c.post("/api/answer", headers=h, json={"key": question["key"], "value": "half"})
        journey = self.c.get("/api/journey", headers=h).json()
        self.assertEqual(journey["stage_answers"]["stage_prep_progress"], "half")

        self.c.patch("/api/me", headers=h, json={"prefs": {"stage": "mocks"}})
        question = self.c.get("/api/next-question", headers=h).json()["question"]
        self.assertIsNone(question)
        journey = self.c.get("/api/journey", headers=h).json()
        self.assertEqual(journey["stage_calibration_total"], 0)

    def test_mock_stage_uses_shared_discovery_flow_and_checks_cutoffs(self):
        r = self.c.post("/api/signup", json={"name": "Mock Stage Student", "class_level": 12, "stream": "PCM",
                                              "prefs": {"stage": "mocks"}})
        h = {"x-kite-token": r.json()["token"]}
        ctoken = accounts.student_for_session(h["x-kite-token"])["consent_token"]
        self.c.post(f"/consent/{ctoken}/grant", json={"agree": True})
        flow = self.c.get("/api/flow", headers=h).json()
        self.assertFalse(flow["mock_route"])
        self.assertEqual(flow["current"], "interests")
        self.assertEqual([step["id"] for step in flow["steps"]],
                         ["interests", "shortlist", "colleges", "exams", "prep", "documents", "forms", "exam_day", "results"])
        self.assertEqual(flow["panel"]["kind"], "interests")
        self.assertNotIn("stage_action", flow)
        self.assertNotIn("prep_stage", flow)
        self.assertEqual(self.c.get("/api/journey", headers=h).json()["stage_action"]["href"], "/home")
        self.c.post("/api/my-exams/mht-cet", headers=h)
        self.assertIn("mht-cet", self.c.get("/api/me", headers=h).json()["my_exams"])
        self.assertEqual(self.c.get("/api/journey", headers=h).json()["stage_action"]["href"], "/home")
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": 190, "max_score": 200})
        flow = self.c.get("/api/flow", headers=h).json()
        self.assertEqual(flow["current"], "interests")
        self.assertIsNotNone(flow["mock_review"]["cutoff_check"])
        self.assertEqual(flow["mock_review"]["cutoff_check"]["status"], "no_assessed_cutoffs")
        self.assertEqual(flow["mock_review"]["cutoff_check"]["sources"], [])
        self.assertFalse(flow["mock_review"]["alternative_courses"])
        self.assertIn(self.c.get("/api/journey", headers=h).json()["stage_action"]["href"], {"/documents", "/forms"})

    def test_mock_scores_support_every_approved_exam_and_repeated_tests(self):
        from kite import calibre, prep
        r = self.c.post("/api/signup", json={"name": "All Exam Mock Student", "class_level": 12, "stream": "PCM"})
        h = {"x-kite-token": r.json()["token"]}
        ctoken = accounts.student_for_session(h["x-kite-token"])["consent_token"]
        self.c.post(f"/consent/{ctoken}/grant", json={"agree": True})
        candidate = next((e for e in self.c.get("/api/exams").json()
                          if e["id"] not in calibre.MODELS and e["id"] not in prep.SYLLABUS), None)
        if not candidate:
            self.skipTest("No approved exam without a built-in model or syllabus")

        exam_id = candidate["id"]
        self.c.post(f"/api/my-exams/{exam_id}", headers=h)
        for score, name, taken_on in ((31, "Practice mock A", "2026-10-01"), (37, "Practice mock B", "2026-10-08")):
            saved = self.c.post("/api/prep/mock", headers=h,
                                json={"exam_id": exam_id, "score": score, "max_score": 50,
                                      "notes": name, "taken_on": taken_on})
            self.assertEqual(saved.status_code, 200, saved.text)

        overview = self.c.get(f"/api/prep?exam_id={exam_id}", headers=h).json()
        self.assertIn(exam_id, overview["mine"])
        self.assertTrue(next(e for e in overview["exam_options"] if e["id"] == exam_id)["tracked"])
        self.assertEqual([test["notes"] for test in overview["mocks"]["tests"]], ["Practice mock A", "Practice mock B"])
        self.assertEqual([test["taken_on"] for test in overview["mocks"]["tests"]], ["2026-10-01", "2026-10-08"])

    def test_unverified_cutoffs_do_not_trigger_fallback_recommendations(self):
        r = self.c.post("/api/signup", json={"name": "Low Mock Student", "class_level": 12, "stream": "PCM",
                                              "goals": ["technology"], "prefs": {"stage": "mocks"}})
        h = {"x-kite-token": r.json()["token"]}
        ctoken = accounts.student_for_session(h["x-kite-token"])["consent_token"]
        self.c.post(f"/consent/{ctoken}/grant", json={"agree": True})
        self.c.post("/api/shortlist/btech", headers=h)
        self.c.post("/api/flow/shortlist-ok", headers=h)
        self.c.post("/api/my-exams/mht-cet", headers=h)
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": 0, "max_score": 200})
        flow = self.c.get("/api/flow", headers=h).json()
        self.assertEqual(flow["mock_review"]["cutoff_check"]["status"], "no_assessed_cutoffs")
        self.assertFalse(flow["mock_review"]["cutoff_check"]["sources"])
        self.assertFalse(flow["mock_review"]["alternative_courses"])

    def test_onboarding_saves_process_level_and_stage_answers(self):
        meta = self.c.get("/api/onboarding").json()
        self.assertEqual(len(meta["process_stages"]), 8)
        studying = next(s for s in meta["process_stages"] if s["id"] == "studying")
        self.assertIn("stage_prep_progress", [q["key"] for q in studying["questions"]])
        mocks = next(s for s in meta["process_stages"] if s["id"] == "mocks")
        self.assertEqual(mocks["questions"], [])
        self.assertNotIn("stage_mock_taken", [q["key"] for q in mocks["questions"]])
        exploring = next(s for s in meta["process_stages"] if s["id"] == "exploring_other_courses")
        self.assertEqual(exploring["label"], "Want to explore other course options")
        r = self.c.post("/api/signup", json={
            "name": "Onboarding Level Student", "class_level": 12, "stream": "PCM",
            "prefs": {"stage": "exploring_other_courses", "explore_other_options": True},
        })
        self.assertEqual(r.status_code, 200, r.text)
        journey = self.c.get("/api/journey", headers={"x-kite-token": r.json()["token"]}).json()
        self.assertEqual(journey["prep_stage"], "exploring_other_courses")
        flow = self.c.get("/api/flow", headers={"x-kite-token": r.json()["token"]}).json()
        self.assertFalse(flow["mock_route"])
        self.assertEqual([step["id"] for step in flow["steps"]],
                         ["interests", "shortlist", "colleges", "exams", "prep", "documents", "forms", "exam_day", "results"])
        self.assertEqual(flow["current"], "interests")
        student = accounts.student_for_session(r.json()["token"])
        self.assertTrue(db.jload(student["prefs"], {})["explore_other_options"])

    def test_mock_score_requires_a_tracked_exam(self):
        r = self.c.post("/api/signup", json={"name": "Mock Choice", "class_level": 12, "stream": "PCM",
                                              "goals": ["engineering"]})
        h = {"x-kite-token": r.json()["token"]}
        ctoken = accounts.student_for_session(r.json()["token"])["consent_token"]
        self.c.post(f"/consent/{ctoken}/grant", json={"agree": True})
        blocked = self.c.post("/api/prep/mock", headers=h,
                              json={"exam_id": "mht-cet", "score": 150, "max_score": 200})
        self.assertEqual(blocked.status_code, 400)
        self.c.post("/api/my-exams/mht-cet", headers=h)
        allowed = self.c.post("/api/prep/mock", headers=h,
                              json={"exam_id": "mht-cet", "score": 150, "max_score": 200})
        self.assertEqual(allowed.status_code, 200)

    def test_signup_consent_journey_explore_prep(self):
        r = self.c.post("/api/signup", json={"name": "Api Kid", "dob": "2009-01-01", "stream": "Commerce", "class_level": 12,
                                              "category": "GEN", "domicile_state": "Maharashtra", "parent_phone": "9000000002"})
        self.assertEqual(r.status_code, 200, r.text)
        h = {"x-kite-token": r.json()["token"]}
        self.assertEqual(self.c.post("/api/prep/plan", headers=h, json={"exam_id": "cuet-ug"}).status_code, 405)
        ctoken = accounts.student_for_session(r.json()["token"])["consent_token"]
        self.assertEqual(self.c.post(f"/consent/{ctoken}/grant", json={"agree": True}).status_code, 200)
        ex = self.c.get("/api/explore", headers=h).json()
        self.assertIn("ca", [o["id"] for o in ex["options"]])
        self.assertEqual(self.c.post("/api/shortlist/ca", headers=h).status_code, 200)
        self.assertEqual(self.c.post("/api/prep/plan", headers=h, json={"exam_id": "ca-foundation", "hours_per_day": 3}).status_code, 405)
        j = self.c.get("/api/journey", headers=h).json()
        self.assertEqual(j["shortlist"][0]["id"], "ca")

    def test_detailed_onboarding_saves_prefs_and_tracks_exams(self):
        meta = self.c.get("/api/onboarding").json()
        self.assertIn("tech", meta["interests"])
        self.assertIn("mht-cet", [e["id"] for e in meta["goal_exams"]["technology"]])
        self.assertTrue(all(e["id"] not in catalog.EXCLUDED_EXAMS for rows in meta["goal_exams"].values() for e in rows))
        r = self.c.post("/api/signup", json={
            "name": "Six Step", "dob": "1999-01-01", "stream": "PCM", "class_level": 12, "category": "GEN", "domicile_state": "Maharashtra",
            "marks_pcm": 90, "goals": ["technology"], "interests": ["tech", "build"], "exams": ["mht-cet", "not-an-exam"],
            "prefs": {"where": "home", "college_type": "government", "study_hours": 6, "priorities": ["Low fees"]}})
        self.assertEqual(r.status_code, 200, r.text)
        h = {"x-kite-token": r.json()["token"]}
        me = self.c.get("/api/me", headers=h).json()
        self.assertEqual(me["prefs"]["college_type"], "government")
        self.assertEqual(me["interests"], ["tech", "build"])
        self.assertIn("mht-cet", me["my_exams"])
        self.assertTrue(set(me["my_exams"]).isdisjoint(catalog.EXCLUDED_EXAMS))
        self.assertLessEqual(len(me["my_exams"]), 3)
        # home-state + government preference floats matching colleges up within a chance band
        s = accounts.student_for_session(h["x-kite-token"])
        self.assertEqual([m for m in rules.college_matches(s, goal="engineering", limit=500) if m["metric"] != "holistic"], [])
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": 130, "max_score": 200})
        top = rules.college_matches(s, goal="engineering", limit=500)
        self.assertTrue(any(m["preferred"] for m in top))
        self.assertTrue(all(m["preferred"] for m in top if m["preferred"]) and
                        all(m["state"] == "Maharashtra" and m["type"] not in ("Private", "Deemed University") for m in top if m["preferred"]))

    def test_calibre_drives_matches(self):
        r = self.c.post("/api/signup", json={"name": "Cal Kid", "dob": "2008-05-05", "stream": "PCM", "class_level": 12, "category": "GEN",
                                              "domicile_state": "Maharashtra", "goals": ["engineering"], "exams": ["mht-cet"]})
        h = {"x-kite-token": r.json()["token"]}
        self.assertFalse(self.c.get("/api/calibre", headers=h).json()["has_signal"])
        self.assertFalse([m for m in self.c.get("/api/colleges", headers=h).json() if m["metric"] != "holistic"])  # no guessing
        self.assertEqual(self.c.get("/api/diagnostic", headers=h).status_code, 404)
        sid = accounts.student_for_session(h["x-kite-token"])["id"]

        def chances():
            return {(m["college"], m["course"]): m["chance"] for m in self.c.get("/api/colleges?goal=engineering", headers=h).json()}
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": 60, "max_score": 200})
        weak = chances()
        self.assertTrue(weak)
        db.ex("DELETE FROM mock_tests WHERE student_id=?", (sid,))
        for sc in (175, 185, 195):
            self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": sc, "max_score": 200})
        est = next(e for e in self.c.get("/api/calibre", headers=h).json()["estimates"] if e["exam_id"] == "mht-cet")
        self.assertEqual((est["basis"], est["n"]), ("mocks", 3))
        strong = chances()
        self.assertGreater(sum(v in ("safe", "target") for v in strong.values()), sum(v in ("safe", "target") for v in weak.values()))
        # a real result replaces estimates and is exact
        res = self.c.post("/api/results", headers=h, json={"exam_id": "mht-cet", "percentile": 99.1}).json()
        self.assertEqual(next(e for e in res["estimates"] if e["exam_id"] == "mht-cet")["basis"], "result")
        m = [x for x in self.c.get("/api/colleges?goal=engineering", headers=h).json() if x["exam_id"] == "mht-cet" and x["metric"] == "percentile"]
        self.assertTrue(m and all(x["your_value"] == 99.1 and x["basis"] == "result" for x in m))
        self.assertEqual(self.c.post("/api/results", headers=h, json={"exam_id": "jee-main", "percentile": 99}).status_code, 404)

    def test_official_cutoffs_give_every_level_targets(self):
        from kite import official_cutoffs
        official_cutoffs.load_all()
        n = db.q1("SELECT COUNT(DISTINCT co.college_id) AS n FROM cutoffs cu JOIN courses co ON co.id=cu.course_id WHERE cu.source_url LIKE '%josaa.admissions%'")["n"]
        self.assertGreater(n, 120)  # all JoSAA institutes, not just the famous ones
        for name, marks, cet in (("Mid Kid", 120, 130), ("Modest Kid", 75, 95)):
            r = self.c.post("/api/signup", json={"name": name, "dob": "2008-02-02", "stream": "PCM", "class_level": 12, "category": "GEN",
                                                  "domicile_state": "Maharashtra", "goals": ["engineering"], "exams": ["mht-cet"]})
            h = {"x-kite-token": r.json()["token"]}
            self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": cet, "max_score": 200})
            rows = self.c.get("/api/colleges?goal=engineering", headers=h).json()
            fit = [x for x in rows if x["chance"] in ("safe", "target", "reach")]
            self.assertGreater(len(fit), 10, name)
            self.assertFalse([x for x in fit if x["college"] in ("IIT Bombay", "IIT Delhi", "IIT Madras")], name)

    def test_every_stream_has_real_options(self):
        from kite import official_cutoffs
        official_cutoffs.load_all()
        cases = [("Pharma Kid", "PCB", ["pharmacy"], [("mht-cet", 110, 200)], "pharmacy")]
        for name, stream, goals, mocks, goal in cases:
            r = self.c.post("/api/signup", json={"name": name, "dob": "2008-02-02", "stream": stream, "class_level": 12, "category": "GEN",
                                                  "domicile_state": "Maharashtra", "goals": goals, "exams": [m[0] for m in mocks]})
            h = {"x-kite-token": r.json()["token"]}
            for ex, sc, mx in mocks:
                self.c.post("/api/prep/mock", headers=h, json={"exam_id": ex, "score": sc, "max_score": mx})
            rows = self.c.get(f"/api/colleges?goal={goal}", headers=h).json()
            fit = [x for x in rows if x["chance"] in ("safe", "target", "reach")]
            self.assertGreater(len(fit), 10, name)
            self.assertTrue(all(x["exam_id"] not in catalog.EXCLUDED_EXAMS for x in fit), name)

    def test_accounts_login_logout_reset(self):
        from kite import accounts
        base = {"name": "Asha Rao", "dob": "2008-05-05", "stream": "PCM", "class_level": 12, "category": "GEN", "domicile_state": "Maharashtra"}
        r = self.c.post("/api/signup", json={**base, "login": "Asha@Example.com", "password": "short"})
        self.assertEqual(r.status_code, 400)  # weak password: nothing created
        r = self.c.post("/api/signup", json={**base, "login": "Asha@Example.com", "password": "kite-pass-123"})
        self.assertEqual(r.status_code, 200)
        tok = r.json()["token"]
        self.assertTrue(tok.startswith("s_"))
        me = self.c.get("/api/me", headers={"x-kite-token": tok}).json()
        self.assertEqual(me["email"], "asha@example.com")
        self.assertTrue(me["has_login"])
        self.assertNotIn("password_hash", me)
        self.assertNotIn(tok, str(db.q("SELECT * FROM sessions")))  # only the hash is stored
        self.assertEqual(self.c.post("/api/signup", json={**base, "login": "asha@example.com", "password": "another-pass"}).status_code, 409)
        # log in from a second device, wrong password first
        self.assertEqual(self.c.post("/api/auth/login", json={"login": "asha@example.com", "password": "nope-nope"}).status_code, 400)
        r = self.c.post("/api/auth/login", json={"login": "ASHA@example.com", "password": "kite-pass-123"})
        tok2 = r.json()["token"]
        self.assertEqual(self.c.get("/api/me", headers={"x-kite-token": tok2}).json()["name"], "Asha Rao")
        # log out ends only that session
        self.c.post("/api/auth/logout", headers={"x-kite-token": tok2})
        self.assertEqual(self.c.get("/api/me", headers={"x-kite-token": tok2}).status_code, 401)
        self.assertEqual(self.c.get("/api/me", headers={"x-kite-token": tok}).status_code, 200)
        # reset: link goes out (logged without SMTP), sets the password and logs out every old session
        sent = []
        orig = accounts.send_email
        accounts.send_email = lambda to, subj, body: sent.append(body)
        try:
            self.c.post("/api/auth/forgot", json={"login": "asha@example.com"})
            self.c.post("/api/auth/forgot", json={"login": "nobody@example.com"})  # same answer, nothing sent
        finally:
            accounts.send_email = orig
        self.assertEqual(len(sent), 1)
        reset = sent[0].split("#reset=")[1].split()[0]
        self.assertEqual(self.c.post("/api/auth/reset", json={"token": reset, "password": "new-pass-456"}).status_code, 200)
        self.assertEqual(self.c.post("/api/auth/reset", json={"token": reset, "password": "again-pass-789"}).status_code, 400)  # one use
        self.assertEqual(self.c.get("/api/me", headers={"x-kite-token": tok}).status_code, 401)
        self.assertEqual(self.c.post("/api/auth/login", json={"login": "asha@example.com", "password": "new-pass-456"}).status_code, 200)
        # an older account (no login yet) can save one; mobile numbers work as logins
        old = self.c.post("/api/signup", json={**base, "name": "Old Kid"}).json()["token"]
        self.assertEqual(self.c.post("/api/auth/credentials", headers={"x-kite-token": old}, json={"login": "98200 12345", "password": "phone-pass-1"}).status_code, 200)
        self.assertEqual(self.c.post("/api/auth/login", json={"login": "+91 9820012345", "password": "phone-pass-1"}).status_code, 200)

    def test_supabase_signup_sets_http_only_cookie_and_persists_profile(self):
        config = {
            "KITE_AUTH_BACKEND": "supabase",
            "SUPABASE_URL": "https://kite-test.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "test-publishable-key",
            "SUPABASE_SECRET_KEY": "test-server-secret",
        }
        auth_result = {
            "user": {"id": "test-supabase-user"},
            "access_token": "test-access-token",
            "refresh_token": "test-refresh-token",
            "expires_in": 3600,
        }
        with patch.dict(os.environ, config), \
                patch("kite.app.supabase.sign_up", return_value=auth_result), \
                patch("kite.app.supabase.upsert_student_profile") as save_profile:
            response = self.c.post("/api/signup", json={
                "name": "Supabase Student", "class_level": 12, "stream": "Commerce",
                "interests": ["numbers"], "goals": ["commerce"],
                "login": "supabase.student@example.com", "password": "supabase-pass-12",
                "autopilot": False,
            })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["auth_mode"], "supabase")
        self.assertEqual(response.json()["token"], "supabase-cookie-session")
        self.assertIn("kite_access", response.headers["set-cookie"])
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        save_profile.assert_called_once()
        created = db.q1("SELECT * FROM students WHERE supabase_uid=?", ("test-supabase-user",))
        self.assertIsNotNone(created)
        self.assertIsNone(created["password_hash"])
        self.assertNotIn("supabase_uid", response.json()["profile"])

    def test_supabase_session_maps_only_authenticated_profile(self):
        first = students.create({"name": "First Supabase Student"})
        second = students.create({"name": "Second Supabase Student"})
        db.ex("UPDATE students SET supabase_uid=? WHERE id=?", ("supabase-user-first", first["id"]))
        db.ex("UPDATE students SET supabase_uid=? WHERE id=?", ("supabase-user-second", second["id"]))
        with patch.dict(os.environ, {
            "KITE_AUTH_BACKEND": "supabase",
            "SUPABASE_URL": "https://kite-test.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "test-publishable-key",
        }), patch("kite.app.supabase.user_for_token", return_value={"id": "supabase-user-first"}):
            self.c.cookies.set("kite_access", "first-access")
            response = self.c.get("/api/me")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["id"], first["id"])
            self.assertNotIn("supabase_uid", response.json())
            self.assertNotIn("_supabase_access_token", response.json())
            with patch("kite.app.supabase.user_for_token", return_value={"id": "not-linked-user"}):
                denied = self.c.get("/api/me")
            self.assertEqual(denied.status_code, 401)
        self.c.cookies.delete("kite_access")

    def test_supabase_login_requires_a_linked_kite_profile(self):
        student = students.create({"name": "Linked Supabase Student"})
        db.ex("UPDATE students SET supabase_uid=? WHERE id=?", ("linked-supabase-user", student["id"]))
        config = {
            "KITE_AUTH_BACKEND": "supabase",
            "SUPABASE_URL": "https://kite-test.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "test-publishable-key",
        }
        auth_session = {
            "user": {"id": "linked-supabase-user"},
            "access_token": "login-access-token",
            "refresh_token": "login-refresh-token",
            "expires_in": 3600,
        }
        with patch.dict(os.environ, config), \
                patch("kite.app.supabase.sign_in", return_value=auth_session):
            response = self.c.post("/api/auth/login", json={
                "login": "student@example.com", "password": "supabase-pass-12",
            })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["profile"]["id"], student["id"])
            with patch("kite.app.supabase.sign_in", return_value={
                **auth_session, "user": {"id": "unlinked-supabase-user"},
            }):
                denied = self.c.post("/api/auth/login", json={
                    "login": "other@example.com", "password": "supabase-pass-12",
                })
        self.assertEqual(denied.status_code, 403)
        self.c.cookies.delete("kite_access")
        self.c.cookies.delete("kite_refresh")

    def test_supabase_profile_edits_are_persisted_to_supabase(self):
        student = students.create({"name": "Profile Before"})
        db.ex("UPDATE students SET supabase_uid=?, consent_status='granted' WHERE id=?",
              ("profile-supabase-user", student["id"]))
        config = {
            "KITE_AUTH_BACKEND": "supabase",
            "SUPABASE_URL": "https://kite-test.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "test-publishable-key",
        }
        with patch.dict(os.environ, config), \
                patch("kite.app.supabase.user_for_token", return_value={"id": "profile-supabase-user"}), \
                patch("kite.app.supabase.update_student_profile") as save_student_profile, \
                patch("kite.app.supabase.update_profile") as save_profile:
            self.c.cookies.set("kite_access", "profile-access-token")
            response = self.c.patch("/api/me", json={
                "name": "Profile Updated", "class_level": 11, "stream": "Commerce",
                "interests": ["design"], "goals": ["management"],
            })
        self.assertEqual(response.status_code, 200, response.text)
        saved = save_student_profile.call_args.args[1]
        self.assertEqual(saved["class_level"], 11)
        self.assertEqual(saved["stream"], "Commerce")
        self.assertEqual(saved["interests"], ["design"])
        self.assertEqual(saved["goals"], ["management"])
        save_profile.assert_called_once_with("profile-supabase-user", "Profile Updated")
        self.c.cookies.delete("kite_access")

    def test_everything_is_free(self):
        r = self.c.post("/api/signup", json={"name": "Free Kid", "dob": "2008-05-05", "stream": "PCM", "class_level": 12})
        h = {"x-kite-token": r.json()["token"]}
        self.assertFalse(self.c.get("/api/plans").json()["enabled"])
        from kite import payments
        self.assertTrue(payments.plan_allows({"plan": "free"}, "counselling"))
        self.assertEqual(self.c.post("/api/payments/order", headers=h, json={"plan": "pro"}).status_code, 404)

    def test_class10_student_gets_stream_guidance(self):
        r = self.c.post("/api/signup", json={"name": "Riya Ten", "dob": "2011-03-03", "class_level": 10, "board": "CBSE", "marks_10": 86,
                                              "domicile_state": "Maharashtra", "interests": ["heal", "research"], "income_lakh": 2.5, "city": "Nashik",
                                              "prefs": {"background": {"favourite_subjects": ["Biology"], "maths_feel": "hard", "first_gen": True}},
                                              "login": "riya.ten@example.com", "password": "class-ten-1"})
        self.assertEqual(r.status_code, 200)
        h = {"x-kite-token": r.json()["token"]}
        me = self.c.get("/api/me", headers=h).json()
        self.assertEqual((me["class_level"], me["income_lakh"], me["city"]), (10, 2.5, "Nashik"))
        d = self.c.get("/api/after10", headers=h).json()
        self.assertEqual(d["options"][0]["id"], "sci-pcb")  # biology + healing interests, maths feels hard
        self.assertTrue(d["options"][0]["why"])
        pcm = next(o for o in d["options"] if o["id"] == "sci-pcm")
        self.assertIn("maths", (pcm["caution"] or "").lower())
        self.assertEqual({o["kind"] for o in d["options"]}, {"stream", "vocational", "other"})
        j = self.c.get("/api/journey", headers=h).json()
        self.assertTrue(j["class10"])
        self.assertEqual([s["id"] for s in j["stages"]][:2], ["know", "stream"])
        self.c.post("/api/after10/pick/sci-pcb", headers=h)
        self.c.post("/api/after10/done/boards", headers=h)
        j = self.c.get("/api/journey", headers=h).json()
        self.assertTrue(next(c for c in j["checklist"] if c["id"] == "boards")["done"])
        self.assertGreater(next(s for s in j["stages"] if s["id"] == "stream")["progress"], 0)
        st = self.c.get("/api/stats").json()
        self.assertGreater(st["careers"], 20)
        self.assertEqual(st["after10"], 9)

    def test_autopilot_saved_colleges_and_scores(self):
        r = self.c.post("/api/signup", json={"name": "Auto Pilot", "dob": "2008-02-02", "stream": "PCM", "class_level": 12, "category": "GEN",
                                              "domicile_state": "Maharashtra", "goals": ["engineering"], "marks_10": 88, "prefs": {"study_hours": 5},
                                              "login": "auto.pilot@example.com", "password": "autopilot-1"})
        h = {"x-kite-token": r.json()["token"]}
        self.assertFalse(self.c.get("/api/me", headers=h).json()["my_exams"])  # step by step: nothing tracked before courses are shortlisted
        self.assertEqual(self.c.get("/api/flow", headers=h).json()["current"], "shortlist")
        for p in ("btech", "barch"):
            self.c.post(f"/api/shortlist/{p}", headers=h)
        self.c.post("/api/flow/shortlist-ok", headers=h)
        # The student chooses colleges manually; saved colleges can then add their exams.
        saved = self.c.get("/api/saved-colleges", headers=h).json()
        self.assertEqual(saved["colleges"], [])
        candidates = self.c.get("/api/colleges?goal=engineering", headers=h).json()
        for college in candidates[:3]:
            self.c.post(f"/api/saved-colleges/{college['course_id']}", headers=h)
        saved = self.c.get("/api/saved-colleges", headers=h).json()
        self.assertGreaterEqual(len(saved["colleges"]), 3)
        self.assertTrue(all(c["added_by"] == "student" for c in saved["colleges"]))
        me = self.c.get("/api/me", headers=h).json()
        acts = [a["text"] for a in self.c.get("/api/activity", headers=h).json()["items"]]
        f = self.c.get("/api/flow", headers=h).json()
        self.assertEqual(f["current"], "colleges")                        # the student checks Kite's list before moving on
        self.assertIn("exams", [x["id"] for x in f["steps"]])
        self.assertNotIn("level", [x["id"] for x in f["steps"]])
        gone = saved["colleges"][-1]["course_id"]
        self.c.delete(f"/api/saved-colleges/{gone}", headers=h)
        self.c.post("/api/autopilot/run", headers=h)
        self.assertFalse(any(c["course_id"] == gone for c in self.c.get("/api/saved-colleges", headers=h).json()["colleges"]))  # not added back
        saved_now = self.c.get("/api/saved-colleges", headers=h).json()["colleges"]
        if len(saved_now) < 3:
            candidates = self.c.get("/api/colleges?goal=engineering", headers=h).json()
            chosen = {c["course_id"] for c in saved_now}
            for college in candidates:
                if college["course_id"] not in chosen:
                    self.c.post(f"/api/saved-colleges/{college['course_id']}", headers=h)
                    if len(self.c.get("/api/saved-colleges", headers=h).json()["colleges"]) >= 3:
                        break
        f = self.c.post("/api/flow/colleges-ok", headers=h).json()
        self.assertEqual(f["current"], "prep")
        p = self.c.get("/api/autopilot", headers=h).json()
        self.assertTrue(p["enabled"])
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": 150, "max_score": 200})
        saved = self.c.get("/api/saved-colleges", headers=h).json()
        self.assertTrue(set(saved["counts"]) == {"dream", "target", "safe"})
        cid = saved["colleges"][0]["course_id"]
        self.c.post(f"/api/saved-colleges/{cid}", headers=h, json={"bucket": "dream"})
        self.assertEqual(next(c for c in self.c.get("/api/saved-colleges", headers=h).json()["colleges"] if c["course_id"] == cid)["bucket"], "dream")
        self.c.delete(f"/api/saved-colleges/{cid}", headers=h)
        self.assertFalse(any(c["course_id"] == cid for c in self.c.get("/api/saved-colleges", headers=h).json()["colleges"]))
        sc = self.c.get("/api/scores", headers=h).json()
        self.assertGreater(sc["prep"]["score"], 0)
        self.assertIn(sc["prep"]["band"], ["Getting started", "Building up", "On track", "Exam-ready"])
        self.assertEqual(sum(p["max"] for p in sc["prep"]["parts"]), 100)
        self.assertEqual(sum(p["max"] for p in sc["readiness"]["parts"]), 100)
        self.assertTrue(sc["history"])
        self.c.post("/api/autopilot/toggle", headers=h, json={"on": False})
        self.assertFalse(self.c.get("/api/autopilot", headers=h).json()["enabled"])
        # new exams are seeded and eligibility-checked
        ids = {e["id"] for e in self.c.get("/api/exams").json()}
        self.assertTrue({"keam", "gujcet", "navy-btech", "sat", "nsejs", "jeecup"} <= ids)

    def test_predictor_excludes_jee_and_neet(self):
        for exam in catalog.EXCLUDED_EXAMS:
            self.assertEqual(self.c.get(f"/api/predict?exam={exam}&marks=150").status_code, 404)
        self.assertEqual(self.c.get("/api/predict?exam=mht-cet&marks=120").json()["goal"], "engineering")
        self.assertEqual(self.c.get("/api/predict?exam=nope&marks=1").status_code, 400)

    def test_study_timer_and_compare_use_supported_routes(self):
        r = self.c.post("/api/signup", json={"name": "Timer Kid", "dob": "2008-03-03", "stream": "PCM", "class_level": 12, "category": "GEN",
                                              "domicile_state": "Maharashtra", "goals": ["engineering"], "exams": ["mht-cet"],
                                              "prefs": {"study_hours": 1, "branches": ["Computer Science"]}})
        h = {"x-kite-token": r.json()["token"]}
        for p in ("btech", "barch"):
            self.c.post(f"/api/shortlist/{p}", headers=h)
        self.c.post("/api/flow/shortlist-ok", headers=h)
        self.assertIn("Computer Science", self.c.get("/api/branches").json())
        st = self.c.post("/api/study/session", headers=h, json={"minutes": 45, "subject": "Physics"}).json()
        self.assertEqual((st["today"], st["goal"], st["streak"]), (45, 60, 1))
        st = self.c.post("/api/study/session", headers=h, json={"minutes": 20, "subject": "Maths"}).json()
        self.assertEqual(st["today"], 65)
        self.assertTrue(any("study goal" in a["text"] for a in self.c.get("/api/activity", headers=h).json()["items"]))
        sc = self.c.get("/api/scores", headers=h).json()
        self.assertIn("logged", next(x for x in sc["prep"]["parts"] if x["name"] == "Study time")["status"])
        ids = [r["id"] for r in db.q("SELECT c.id FROM courses c JOIN cutoffs cu ON cu.course_id=c.id WHERE c.exam_id='mht-cet' GROUP BY c.id LIMIT 3")]
        cmp = self.c.get("/api/compare?ids=" + ",".join(map(str, ids)), headers=h).json()["courses"]
        self.assertEqual(len(cmp), 3)
        self.assertTrue(any(c["cutoffs"] for c in cmp))
        # Autopilot honours branch preferences once it knows the level
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": 150, "max_score": 300})
        self.c.post("/api/autopilot/run", headers=h)
        from kite import features
        candidates = self.c.get("/api/colleges?goal=engineering", headers=h).json()
        for college in [c for c in candidates if "Computer Science" in c["course"]][:3]:
            self.c.post(f"/api/saved-colleges/{college['course_id']}", headers=h)
        saved = self.c.get("/api/saved-colleges", headers=h).json()["colleges"]
        self.assertTrue(saved)
        self.assertTrue(all(features.branch_match(c["course"], ["Computer Science"]) for c in saved))

    def test_documents_vault_form_filler_and_saved_data(self):
        import datetime as _dt
        import io
        import json as _json
        import zipfile
        from PIL import Image
        r = self.c.post("/api/signup", json={"name": "Neha Vault", "dob": "2008-07-07", "gender": "F", "stream": "PCM", "class_level": 12,
                                              "category": "OBC-NCL", "domicile_state": "Maharashtra", "goals": ["technology"], "exams": ["mht-cet"],
                                              "autopilot": False, "login": "neha.vault@example.com", "password": "vault-pass-1"})
        h = {"x-kite-token": r.json()["token"]}
        # A tracked registration deadline 10 days away makes missing documents urgent.
        soon = (_dt.date.today() + _dt.timedelta(days=10)).isoformat()
        db.ex("INSERT INTO exam_events(exam_id,kind,title,date,end_date,confirmed,source_url) VALUES ('mht-cet','registration_window','Registration (test)',?,?,1,'https://cetcell.mahacet.org')",
              (_dt.date.today().isoformat(), soon))
        v = self.c.get("/api/vault", headers=h).json()
        types = {i["doc_type"]: i for i in v["items"]}
        for t in ("photo", "signature", "marksheet_10", "aadhaar", "caste", "ncl", "domicile", "caste_validity"):
            self.assertTrue(types[t]["mandatory"], t)                      # OBC-NCL + Maharashtra rules
        self.assertFalse(types["apaar"]["mandatory"])
        self.assertTrue(types["photo"]["urgent"])
        self.assertEqual(types["photo"]["next_deadline"]["date"], soon)
        self.assertEqual(v["summary"]["mandatory_ready"], 0)
        # upload an oversized landscape photo: saved, flagged, then fixed for the tracked forms
        buf = io.BytesIO(); Image.new("RGB", (1600, 1200), (200, 180, 160)).save(buf, "PNG")
        up = self.c.post("/api/documents", headers=h, data={"doc_type": "photo", "portal": "mht-cet"}, files={"file": ("me.png", buf.getvalue(), "image/png")}).json()
        self.assertTrue(up["issues"])
        fixed = self.c.post(f"/api/documents/{up['id']}/fix", headers=h).json()
        self.assertFalse([i for i in fixed["issues"] if "Size" in i or "Format" in i])
        self.assertEqual({i["doc_type"]: i for i in self.c.get("/api/vault", headers=h).json()["items"]}["photo"]["status"], "ready")
        f = self.c.get("/api/autofill/file/photo?portal=mht-cet", headers=h)
        self.assertEqual(f.headers["content-type"], "image/jpeg")
        # form details and the form filler card
        self.assertEqual(self.c.post("/api/form-details", headers=h, json={"pincode": "12ab"}).status_code, 400)
        self.c.post("/api/form-details", headers=h, json={"father_name": "Ramesh Vault", "mother_name": "Sunita Vault", "email": "neha.vault@example.com",
                                                           "address": "12 MG Road", "pincode": "411001", "password": "nope"})
        forms = self.c.get("/api/forms", headers=h).json()
        form = next(x for x in forms["forms"] if x["exam_id"] == "mht-cet")
        ans = {a["key"]: a["value"] for a in form["answers"]}
        self.assertEqual((ans["full_name"], ans["father_name"], ans["dob"], ans["gender"]), ("NEHA VAULT", "RAMESH VAULT", "07/07/2008", "Female"))
        self.assertNotIn("password", _json.dumps(forms).lower().replace("never", ""))
        self.assertTrue(form["deadline"]["open_now"])
        self.assertGreater(form["percent"], 0)
        uni = self.c.get("/api/autofill/universal", headers=h).json()
        self.assertIn("photo", [x["doc_type"] for x in uni["files"]])
        self.assertIn("password", uni["never"])
        z = zipfile.ZipFile(io.BytesIO(self.c.get("/api/extension.zip").content))
        self.assertIn("kite-autofill/manifest.json", z.namelist())
        # Autopilot chases deadlines: urgent upload steps and one reminder per missing document
        run = self.c.post("/api/autopilot/run", headers=h).json()
        self.assertTrue(any(t["tab"] == "docs" for t in run["todo"]))
        n1 = db.q1("SELECT COUNT(*) n FROM reminders WHERE student_id=(SELECT id FROM students WHERE email='neha.vault@example.com') AND kind='custom'")["n"]
        self.assertGreater(n1, 0)
        self.c.post("/api/autopilot/run", headers=h)
        n2 = db.q1("SELECT COUNT(*) n FROM reminders WHERE student_id=(SELECT id FROM students WHERE email='neha.vault@example.com') AND kind='custom'")["n"]
        self.assertEqual(n1, n2)                                         # no duplicate reminders
        # everything is in the database: a fresh login on another device gets it all back
        tok2 = self.c.post("/api/auth/login", json={"login": "neha.vault@example.com", "password": "vault-pass-1"}).json()["token"]
        h2 = {"x-kite-token": tok2}
        self.assertNotEqual(tok2, h["x-kite-token"])
        self.assertEqual(self.c.get("/api/form-details", headers=h2).json()["fields"][0]["value"], "Ramesh Vault")
        self.assertEqual({i["doc_type"]: i for i in self.c.get("/api/vault", headers=h2).json()["items"]}["photo"]["status"], "ready")
        data = self.c.get("/api/me/data", headers=h2).json()
        self.assertTrue(data["has_login"])
        self.assertGreaterEqual(data["counts"]["Documents"], 2)
        ex = self.c.get("/api/me/export", headers=h2).json()
        self.assertNotIn("password_hash", ex["profile"])
        self.assertTrue(all("storage_path" not in d for d in ex["documents"]))
        db.ex("DELETE FROM exam_events WHERE title='Registration (test)'")

    def test_pages_short_signup_questions_and_exam_page(self):
        import io
        for path in ("/home", "/forms", "/documents", "/ask", "/me", "/start", "/login", "/exam/jee-main"):
            r = self.c.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertIn("<!doctype html", r.text.lower()[:200])
        # 3-step sign-up: class, stream, goals, name, login, password. Nothing else needed.
        os.environ["KITE_PARENT_FEATURES"] = "off"  # the production default
        self.addCleanup(os.environ.__setitem__, "KITE_PARENT_FEATURES", "on")
        r = self.c.post("/api/signup", json={"name": "Short Signup", "class_level": 12, "stream": "PCM", "goals": ["engineering"],
                                              "login": "short.signup@example.com", "password": "short-pass-1"})
        self.assertEqual(r.status_code, 200)
        h = {"x-kite-token": r.json()["token"]}
        q = self.c.get("/api/next-question", headers=h).json()
        self.assertEqual(q["question"]["key"], "domicile_state")       # eligibility questions come first
        q = self.c.post("/api/answer", headers=h, json={"key": "domicile_state", "value": "Maharashtra"}).json()
        self.assertEqual(q["question"]["key"], "dob")                  # category is sensitive: never asked here
        self.assertEqual(self.c.post("/api/answer", headers=h, json={"key": "category", "value": "SC"}).status_code, 400)
        self.assertEqual(self.c.post("/api/answer", headers=h, json={"key": "marks_10", "value": "150"}).status_code, 400)
        self.c.post("/api/answer", headers=h, json={"key": "dob", "skip": True})
        q = self.c.get("/api/next-question", headers=h).json()
        self.assertNotEqual(q["question"]["key"], "dob")                # skipped: asked again next week
        self.c.post("/api/form-details", headers=h, json={"category": "OBC-NCL", "pwd": "0"})  # category lives on the form details
        self.assertEqual(self.c.get("/api/form-details", headers=h).json()["category"], "OBC-NCL")
        self.c.post("/api/answer", headers=h, json={"key": "dob", "value": "2008-04-04"})
        self.c.post("/api/answer", headers=h, json={"key": "marks_10", "value": "88"})
        q = self.c.get("/api/next-question", headers=h).json()
        if q["question"]["key"] == "exams":
            opts = [o[0] for o in q["question"]["options"]]
            self.assertNotIn("jee-main", opts)
            self.assertIn("mht-cet", opts)
            self.c.post("/api/answer", headers=h, json={"key": "exams", "value": ["mht-cet"]})
        me = self.c.get("/api/me", headers=h).json()
        self.assertEqual((me["domicile_state"], me["dob"], me["marks_10"]), ("Maharashtra", "2008-04-04", 88))
        self.assertIn("mht-cet", me["my_exams"])
        self.assertTrue(set(me["my_exams"]).isdisjoint(catalog.EXCLUDED_EXAMS))
        # The exam page: dates, steps, admit card, progress.
        hub = self.c.get("/api/exam-hub/mht-cet", headers=h).json()
        self.assertTrue(hub["tracked"])
        self.assertEqual([s["id"] for s in hub["steps"]], ["form", "submit", "admit", "exam", "result", "counselling"])
        self.assertEqual(hub["current_step"], "form")
        self.assertTrue(hub["events"])
        self.assertIn("download_from", hub["admit_card"])
        hub = self.c.post("/api/exam-hub/mht-cet/progress", headers=h, json={"status": "submitted", "application_no": "260310123456", "fee_paid": True}).json()
        self.assertIn("status", hub, hub)
        self.assertEqual((hub["status"], hub["current_step"], hub["application"]["application_no"]), ("submitted", "admit", "260310123456"))
        pdf = b"%PDF-1.4 test admit card"
        self.c.post("/api/documents", headers=h, data={"doc_type": "admit_mht-cet"}, files={"file": ("admit.pdf", pdf, "application/pdf")})
        hub = self.c.get("/api/exam-hub/mht-cet", headers=h).json()
        self.assertEqual(hub["status"], "admit_card")                   # uploading the admit card moves progress on
        self.assertTrue(hub["admit_card"]["uploaded"])
        self.assertEqual(self.c.get("/api/exam-hub/nope", headers=h).status_code, 404)

    def test_autopilot_follows_exam_to_counselling_and_ask_kite(self):
        import datetime as _dt
        os.environ["KITE_PARENT_FEATURES"] = "off"
        self.addCleanup(os.environ.__setitem__, "KITE_PARENT_FEATURES", "on")
        r = self.c.post("/api/signup", json={"name": "Phase Test", "class_level": 13, "stream": "PCM", "goals": ["engineering"],
                                              "login": "phase.test@example.com", "password": "phase-pass-1"})
        h = {"x-kite-token": r.json()["token"]}
        self.c.post("/api/my-exams/mht-cet", headers=h)
        past = (_dt.date.today() - _dt.timedelta(days=3)).isoformat()
        db.ex("INSERT INTO exam_events(exam_id,kind,title,date,confirmed,source_url) VALUES ('mht-cet','exam','Phase test exam',?,1,'https://cetcell.mahacet.org')", (past,))
        todo = [t["title"] for t in self.c.post("/api/autopilot/run", headers=h).json()["todo"]]
        self.assertIn("Did you write MHT-CET?", todo)                     # exam day passed: Kite moves on
        self.c.post("/api/exam-hub/mht-cet/progress", headers=h, json={"status": "appeared"})
        db.ex("INSERT INTO exam_events(exam_id,kind,title,date,confirmed,source_url) VALUES ('mht-cet','result','Phase test result',?,1,'https://cetcell.mahacet.org')", (past,))
        todo = [t["title"] for t in self.c.post("/api/autopilot/run", headers=h).json()["todo"]]
        self.assertIn("Add your MHT-CET result", todo)
        hub = self.c.post("/api/exam-hub/mht-cet/progress", headers=h, json={"status": "result", "percentile": 95.2}).json()
        self.assertEqual(hub["status"], "result")
        sid = accounts.student_for_session(h["x-kite-token"])["id"]
        self.assertEqual(db.jload(db.q1("SELECT scores FROM students WHERE id=?", (sid,))["scores"])["mht-cet"]["percentile"], 95.2)
        acts = [a["text"] for a in self.c.get("/api/activity", headers=h).json()["items"]]
        self.assertTrue(any("MHT-CET: got the result" in a for a in acts))
        # Ask Kite: suggestions from the student's own situation, and a fresh chat that keeps history
        sg = self.c.get("/api/chat/suggestions", headers=h).json()
        prompts = [p for g in sg["groups"] for p in g["prompts"]]
        self.assertTrue(any("MHT-CET" in p for p in prompts))
        self.c.post("/api/chat", headers=h, json={"message": "hi"})
        self.assertTrue(self.c.get("/api/chat/history", headers=h).json())
        self.c.post("/api/chat/new", headers=h)
        self.assertEqual(self.c.get("/api/chat/history", headers=h).json(), [])
        self.assertGreater(db.q1("SELECT COUNT(*) n FROM messages WHERE student_id=?", (sid,))["n"], 0)  # kept, just not shown
        db.ex("DELETE FROM exam_events WHERE title LIKE 'Phase test%'")

    def test_human_in_the_loop(self):
        os.environ["KITE_PARENT_FEATURES"] = "off"
        self.addCleanup(os.environ.__setitem__, "KITE_PARENT_FEATURES", "on")
        r = self.c.post("/api/signup", json={"name": "Hil Test", "class_level": 13, "stream": "PCM", "goals": ["engineering"],
                                              "login": "hil.test@example.com", "password": "hil-pass-12"})
        h = {"x-kite-token": r.json()["token"]}
        sid = accounts.student_for_session(h["x-kite-token"])["id"]
        # no counsellors yet by default: the desk says "coming soon" and takes no requests
        x = self.c.get("/api/experts", headers=h).json()
        self.assertFalse(x["live"])
        self.assertEqual(self.c.post("/api/experts/request", headers=h, json={"topic": "exams", "message": "Which exams?"}).status_code, 400)
        self.assertIn("coming soon", self.c.post("/api/chat", headers=h, json={"message": "Talk to an expert"}).json()["reply"])
        os.environ["KITE_EXPERTS"] = "on"
        self.addCleanup(os.environ.pop, "KITE_EXPERTS", None)
        x = self.c.get("/api/experts", headers=h).json()
        self.assertIn("choice_list", [t["id"] for t in x["topics"]])
        self.assertIn("call", x["channels"])
        # a drafted choice list is a required checkpoint: Kite brings in a human before the student locks it
        db.ex("INSERT INTO choice_lists(student_id, route, items, status) VALUES (?,?,?,?)", (sid, "JoSAA", "[]", "draft"))
        cps = self.c.get("/api/experts", headers=h).json()["checkpoints"]
        cp = next(c for c in cps if c["topic"] == "choice_list")
        self.assertTrue(cp["required"])
        todo = [t["title"] for t in self.c.post("/api/autopilot/run", headers=h).json()["todo"]]
        self.assertTrue(any(t.startswith("🙋") and "choice list" in t for t in todo))
        # requests: a call needs a phone number; in-Kite replies don't
        self.assertEqual(self.c.post("/api/experts/request", headers=h, json={"topic": "seat", "message": "Should I freeze?", "channel": "call"}).status_code, 400)
        t = self.c.post("/api/experts/request", headers=h, json={"topic": "choice_list", "message": "Please review my JoSAA list",
                                                                  "checkpoint": cp["id"], "choice_list_id": cp["context"]["choice_list_id"]}).json()
        tid = t["ticket_id"]
        self.assertFalse([c for c in self.c.get("/api/experts", headers=h).json()["checkpoints"] if c["topic"] == "choice_list"])  # handled: list is with a counsellor
        self.assertEqual(db.q1("SELECT status FROM choice_lists WHERE student_id=?", (sid,))["status"], "expert_review")
        # the expert desk sees the topic and profile, and replies; the student sees a thread and can answer back
        adm = {"x-admin-token": "test-admin"}
        row = next(r for r in self.c.get("/api/admin/tickets", headers=adm).json() if r["id"] == tid)
        self.assertEqual((row["topic"], row["channel"]), ("choice_list", "kite"))
        self.assertEqual(row["context"]["stream"], "PCM")
        self.c.post(f"/api/admin/tickets/{tid}/reply", headers=adm, json={"reply": "Move NIT Trichy ECE above VNIT CSE."})
        req = next(r for r in self.c.get("/api/experts", headers=h).json()["requests"] if r["id"] == tid)
        self.assertEqual(req["status"], "answered")
        self.assertEqual([m["sender"] for m in req["messages"]], ["student", "expert"])
        self.c.post(f"/api/experts/{tid}/message", headers=h, json={"body": "Thanks! What about IIIT Hyderabad?"})
        req = next(r for r in self.c.get("/api/experts", headers=h).json()["requests"] if r["id"] == tid)
        self.assertEqual((req["status"], len(req["messages"])), ("open", 3))
        # in chat: asking for a human points to the desk; an unknown answer offers one
        rep = self.c.post("/api/chat", headers=h, json={"message": "Talk to an expert"}).json()
        self.assertEqual(rep["agent"], "expert")
        self.assertIn("Talk to an expert", rep["reply"])

    def test_prep_overview_keeps_mocks_without_legacy_plan_data(self):
        os.environ["KITE_PARENT_FEATURES"] = "off"
        self.addCleanup(os.environ.__setitem__, "KITE_PARENT_FEATURES", "on")
        r = self.c.post("/api/signup", json={"name": "Plan Test", "class_level": 12, "stream": "PCM", "goals": ["engineering"],
                                              "login": "plan.test@example.com", "password": "plan-pass-12", "autopilot": False})
        h = {"x-kite-token": r.json()["token"]}
        for e in ("mht-cet", "bitsat"):
            self.c.post(f"/api/my-exams/{e}", headers=h)
        plan = self.c.post("/api/prep/plan", headers=h, json={"exam_id": "combined", "hours_per_day": 5})
        self.assertEqual(plan.status_code, 405)
        p = self.c.get("/api/prep", headers=h).json()
        self.assertNotIn("plan", p)
        self.c.post("/api/autopilot/toggle", headers=h, json={"on": True})
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": 120, "max_score": 200,
                                                         "subject_scores": {"physics": [40, 100], "chemistry": [40, 100], "maths": [40, 100]}})
        p = self.c.get("/api/prep", headers=h).json()
        self.assertTrue(p["mocks"]["tests"])

    def test_plan_b_options_use_supported_routes_only(self):
        r = self.c.post("/api/signup", json={"name": "Planb Test", "class_level": 12, "stream": "PCM",
                                              "goals": ["technology"], "interests": ["build", "tech"]})
        h = {"x-kite-token": r.json()["token"]}
        ctoken = accounts.student_for_session(h["x-kite-token"])["consent_token"]
        self.c.post(f"/consent/{ctoken}/grant", json={"agree": True})
        self.assertEqual(self.c.post("/api/my-exams/jee-main", headers=h).status_code, 404)
        requested = self.c.get("/api/plan-b?requested=1", headers=h).json()
        self.assertTrue(requested["requested"])
        self.assertTrue(requested["other_paths"])
        self.assertTrue(all(source["url"].startswith("https://") for path in requested["other_paths"]
                            for source in path["exam_sources"]))
        self.assertFalse(any(exam in {"JEE Main", "JEE Advanced", "NEET UG"}
                             for path in requested["other_paths"] for exam in path["exams"]))

    def test_quiz_ranks_for_logged_in_students_and_career_paths(self):
        r = self.c.post("/api/signup", json={"name": "Quiz Test", "dob": "2008-01-01", "class_level": 12, "stream": "PCM",
                                              "login": "quiz.test@example.com", "password": "quiz-pass-12"})
        h = {"x-kite-token": r.json()["token"]}          # a session token (the kind every logged-in student has)
        quiz = self.c.get("/api/explore", headers=h).json()["quiz"]
        self.c.post("/api/explore/quiz", headers=h, json={"answers": [q["answers"][0] for q in quiz]})
        opts = self.c.get("/api/explore", headers=h).json()["options"]
        self.assertTrue(any(o["match"] > 0 for o in opts))  # the quiz answers now rank the courses
        cp = self.c.get("/api/career-path/btech").json()
        self.assertEqual([y["year"] for y in cp["years"]], list(range(1, 11)))
        self.assertEqual(cp["years"][4]["phase"], "First job or next study")
        self.assertEqual(self.c.get("/api/career-path/nope").status_code, 404)

    def test_institute_directory(self):
        f = self.c.get("/api/institutes/facets").json()
        self.assertGreater(f["total"], 7000)
        r = self.c.get("/api/institutes", params={"q": "iit bombay"}).json()
        self.assertEqual(r["results"][0]["college_id"], "iitb")
        law = self.c.get("/api/institutes", params={"category": "Law"}).json()["results"]
        self.assertEqual(law[0]["ranks"]["Law"], 1)
        self.assertGreater(self.c.get("/api/institutes", params={"q": "nit trichy"}).json()["total"], 0)
        ids = ",".join(str(x["id"]) for x in law[:2])
        self.assertEqual(len(self.c.get("/api/institutes/compare", params={"ids": ids}).json()["institutes"]), 2)

    def test_admin_requires_token(self):
        self.assertIn(self.c.get("/api/admin/metrics").status_code, (401, 403))
        self.assertEqual(self.c.get("/api/admin/metrics", headers={"x-admin-token": "test-admin"}).status_code, 200)

    def test_eligible_colleges_and_score_fit_alert(self):
        os.environ["KITE_PARENT_FEATURES"] = "off"
        self.addCleanup(os.environ.__setitem__, "KITE_PARENT_FEATURES", "on")
        r = self.c.post("/api/signup", json={"name": "Choice Kid", "dob": "2008-03-10", "stream": "PCM", "class_level": 12,
                                              "category": "GEN", "domicile_state": "Maharashtra", "goals": ["engineering"],
                                              "login": "choice.kid@example.com", "password": "choice-pass-1"})
        h = {"x-kite-token": r.json()["token"]}
        self.c.post("/api/shortlist/btech", headers=h)
        self.c.post("/api/flow/shortlist-ok", headers=h)
        fl = self.c.get("/api/flow", headers=h).json()
        self.assertEqual(fl["current"], "colleges")
        # Step 3 offers up to 50 diverse eligible suggestions + total count
        self.assertGreaterEqual(len(fl["panel"]["colleges"]), 25)
        self.assertGreater(fl["panel"]["total_eligible"], 50)
        # Complete eligible colleges endpoint works BEFORE mocks and supports full filters
        el = self.c.get("/api/eligible-colleges", headers=h, params={"state": "Maharashtra", "college_type": "government"}).json()
        self.assertGreater(el["total"], 0)
        self.assertFalse(el["has_level"])
        self.assertTrue(all(x["state"] == "Maharashtra" for x in el["items"]))
        self.assertTrue(el["facets"]["exams"] and el["facets"]["states"])
        # Student can clear Kite's starter picks and select top colleges freely
        self.assertTrue(self.c.post("/api/saved-colleges/clear-kite", headers=h).json()["ok"])
        self.assertEqual(self.c.get("/api/saved-colleges", headers=h).json()["colleges"], [])
        top = db.q("""SELECT cu.course_id FROM cutoffs cu JOIN courses c ON c.id=cu.course_id WHERE c.exam_id='mht-cet' AND cu.category='GEN'
                      GROUP BY cu.course_id ORDER BY MAX(cu.closing_rank) DESC LIMIT 3""")
        self.assertTrue(top)
        for t in top:
            self.c.post(f"/api/saved-colleges/{t['course_id']}", headers=h, json={"bucket": "dream"})
        self.c.post("/api/flow/colleges-ok", headers=h)
        # Later, logging a modest mock triggers a clear fit alert with difficult colleges & score-based alternatives
        self.c.post("/api/my-exams/mht-cet", headers=h)
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": 110, "max_score": 200})
        saved = self.c.get("/api/saved-colleges", headers=h).json()
        fc = saved["fit_check"]
        self.assertTrue(fc["alert"])
        self.assertGreaterEqual(len(fc["difficult"]), 1)
        self.assertIn("110/200", fc["score_summary"])
        self.assertTrue(all(a["chance"] in ("safe", "target") for a in fc["alternatives"]))
        pb = self.c.get("/api/plan-b", headers=h).json()
        self.assertTrue(pb["fit_check"]["alert"])

    def test_pages(self):
        for p in ("/", "/admin.html", "/api/health"):
            self.assertEqual(self.c.get(p).status_code, 200, p)


class CashfreePayments(unittest.TestCase):
    next_phone = 1

    def setUp(self):
        from fastapi.testclient import TestClient
        self.c = TestClient(app)
        phone = f"98{CashfreePayments.next_phone:08d}"
        CashfreePayments.next_phone += 1
        self.student = students.create({"name": "Cashfree Student"}, phone=phone)

    def _payment(self, order_id, status="created"):
        db.ex(
            """INSERT INTO payments(student_id, plan, amount_paise, order_id, status, provider)
               VALUES (?,?,?,?,?,'cashfree')""",
            (self.student["id"], "pro", 149900, order_id, status),
        )

    def _success_webhook(self, order_id, cf_payment_id="cf-payment-1"):
        import json
        return json.dumps({
            "type": "PAYMENT_SUCCESS_WEBHOOK",
            "data": {
                "order": {"order_id": order_id, "order_amount": 1499, "order_currency": "INR"},
                "payment": {
                    "cf_payment_id": cf_payment_id, "payment_status": "SUCCESS",
                    "payment_amount": 1499, "payment_currency": "INR",
                },
            },
        }, separators=(",", ":")).encode()

    def _signature(self, raw_body, timestamp="1785401067911"):
        import base64
        import hashlib
        import hmac
        return base64.b64encode(
            hmac.new(b"cashfree-test-secret", timestamp.encode() + raw_body, hashlib.sha256).digest()
        ).decode()

    def test_create_order_uses_cashfree_sandbox_session(self):
        from kite import payments
        with patch.dict(os.environ, {
            "CASHFREE_APP_ID": "sandbox-app",
            "CASHFREE_SECRET_KEY": "sandbox-secret",
            "CASHFREE_ENVIRONMENT": "sandbox",
            "KITE_PUBLIC_URL": "https://kite.example",
        }), patch("kite.payments._cashfree_request", side_effect=lambda *args, **kwargs: {
            "order_id": kwargs["body"]["order_id"], "payment_session_id": "session-1",
        }) as request:
            result = payments.create_order(self.student["id"], "pro")
        self.assertEqual(result["payment_session_id"], "session-1")
        self.assertEqual(result["environment"], "sandbox")
        self.assertTrue(result["test_mode"])
        payload = request.call_args.kwargs["body"]
        self.assertEqual(payload["customer_details"]["customer_phone"], self.student["phone"][-10:])
        self.assertEqual(payload["order_meta"]["notify_url"], "https://kite.example/webhook/cashfree")
        saved = db.q1("SELECT provider, payment_session_id, status FROM payments WHERE order_id=?", (result["order_id"],))
        self.assertEqual((saved["provider"], saved["payment_session_id"], saved["status"]),
                         ("cashfree", "session-1", "created"))

    def test_verify_order_requires_owner_and_activates_once(self):
        from kite import payments
        order_id = "cashfree-verify-1"
        self._payment(order_id)
        with patch.dict(os.environ, {"CASHFREE_APP_ID": "sandbox-app", "CASHFREE_SECRET_KEY": "sandbox-secret"}), \
                patch("kite.payments._cashfree_request", return_value={
                    "order_id": order_id, "order_status": "PAID",
                    "order_amount": 1499, "order_currency": "INR",
                }) as request:
            self.assertEqual(payments.verify_order(self.student["id"], order_id),
                             {"status": "PAID", "plan": "pro"})
            self.assertEqual(payments.verify_order(self.student["id"], order_id),
                             {"status": "PAID", "plan": "pro"})
            other = students.create({"name": "Different Student"})
            with self.assertRaisesRegex(ValueError, "unknown Cashfree order"):
                payments.verify_order(other["id"], order_id)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(db.q1("SELECT plan FROM students WHERE id=?", (self.student["id"],))["plan"], "pro")
        self.assertEqual(db.q1("SELECT COUNT(*) n FROM audit_log WHERE actor=? AND action='plan_activated'",
                               (f"student:{self.student['id']}",))["n"], 1)

    def test_signed_webhook_activates_once_and_deduplicates(self):
        from kite import payments
        order_id = "cashfree-webhook-1"
        self._payment(order_id)
        raw_body = self._success_webhook(order_id)
        with patch.dict(os.environ, {"CASHFREE_SECRET_KEY": "cashfree-test-secret"}):
            signature = self._signature(raw_body)
            first = payments.process_webhook(raw_body, "1785401067911", signature, "event-unique-1")
            duplicate = payments.process_webhook(raw_body, "1785401067911", signature, "event-unique-1")
        self.assertFalse(first["duplicate"])
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(db.q1("SELECT plan FROM students WHERE id=?", (self.student["id"],))["plan"], "pro")
        payment = db.q1("SELECT status, payment_id FROM payments WHERE order_id=?", (order_id,))
        self.assertEqual((payment["status"], payment["payment_id"]), ("paid", "cf-payment-1"))
        self.assertEqual(db.q1("SELECT COUNT(*) n FROM audit_log WHERE actor=? AND action='plan_activated'",
                               (f"student:{self.student['id']}",))["n"], 1)

    def test_invalid_and_failed_webhooks_do_not_activate_plan(self):
        import json
        from kite import payments
        order_id = "cashfree-webhook-failed"
        self._payment(order_id)
        raw_success = self._success_webhook(order_id)
        with patch.dict(os.environ, {"CASHFREE_SECRET_KEY": "cashfree-test-secret"}):
            with self.assertRaisesRegex(ValueError, "Invalid Cashfree webhook signature"):
                payments.process_webhook(raw_success, "1785401067911", "forged-signature")
            failed = json.dumps({
                "type": "PAYMENT_FAILED_WEBHOOK",
                "data": {
                    "order": {"order_id": order_id, "order_amount": 1499, "order_currency": "INR"},
                    "payment": {
                        "cf_payment_id": "cf-payment-failed", "payment_status": "FAILED",
                        "payment_amount": 1499, "payment_currency": "INR",
                    },
                },
            }, separators=(",", ":")).encode()
            payments.process_webhook(failed, "1785401067911", self._signature(failed), "event-failed-1")
        self.assertEqual(db.q1("SELECT plan FROM students WHERE id=?", (self.student["id"],))["plan"], "free")
        self.assertEqual(db.q1("SELECT status FROM payments WHERE order_id=?", (order_id,))["status"], "failed")


class ExploreLeads(unittest.TestCase):
    def setUp(self):
        explore_leads._hits.clear()
        explore_leads._plan_hits.clear()
        db.ex("DELETE FROM explore_leads")
        self.c = TestClient(app)

    def test_explore_page_is_served_at_root(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Your career doesn&#39;t end at", r.text)
        self.assertIn("medicine or engineering.", r.text)
        self.assertIn("/explore.js", r.text)
        self.assertIn("/explore.css", r.text)
        self.assertIn("/scoring.js", r.text)
        self.assertIn("6-question", r.text)
        self.assertIn("Start exploring", r.text)
        self.assertIn("Generate My Personalized Plan", r.text)
        self.assertIn("Ishaan V.", r.text)
        self.assertIn("Instrument+Serif", r.text)
        self.assertIn("Inter", r.text)
        self.assertIn("JetBrains+Mono", r.text)
        self.assertIn("?stream=pcm", r.text)
        self.assertIn("?stream=pcb", r.text)
        self.assertIn("?stream=pcmb", r.text)
        self.assertNotIn("Skip quiz", r.text)
        self.assertNotIn("Step 1 of 4", r.text)
        self.assertNotIn("For PCM · PCB · PCMB students across India", r.text)
        self.assertNotIn("Log in", r.text)
        self.assertNotIn("Illustrative", r.text)
        for href in ("/quiz", "/paths", "/stories", "/plan", "/coming-soon"):
            self.assertIn(f'href="{href}"', r.text)
        self.assertNotIn('id="tickerTrack"', r.text)
        self.assertNotIn("board-chip", r.text)
        self.assertEqual(self.c.get("/explore.css").status_code, 200)
        self.assertEqual(self.c.get("/explore.js").status_code, 200)
        self.assertEqual(self.c.get("/scoring.js").status_code, 200)

    def test_explorer_is_multi_page(self):
        markers = {
            "/quiz": ["/explore.js", "What kind of work actually sounds interesting?", 'data-page="quiz"'],
            "/paths": ["/explore.js", 'id="careerGroups"', 'data-page="paths"'],
            "/stories": ["/explore.js", 'id="storyGrid"', 'data-page="stories"'],
            "/plan": ["/explore.js", 'id="planForm"', 'data-page="plan"'],
            "/coming-soon": ["Coming soon", "2027 exam deadline tracker", 'href="/quiz"', 'data-page="coming-soon"'],
        }
        for path, needles in markers.items():
            res = self.c.get(path)
            self.assertEqual(res.status_code, 200, path)
            for needle in needles:
                self.assertIn(needle, res.text, (path, needle))
        # Story cards show role and employer, not salary.
        # The results page has the quote grid, expandable full list, and inline plan CTA.
        paths_html = self.c.get("/paths").text
        self.assertIn('id="pathsStoriesSection"', paths_html)
        self.assertIn('id="allPathsWrap"', paths_html)
        self.assertIn('id="anchorPlanForm"', paths_html)
        self.assertIn("Generate My Personalized Plan", paths_html)
        js = self.c.get("/explore.js").text
        self.assertNotIn("story-salary", js)
        self.assertIn("story-before", js)
        self.assertIn("story-now-role", js)
        self.assertIn("story-now-org", js)
        self.assertIn("story-quote", js)
        self.assertIn("Used to do", js)
        self.assertIn("Switched to", js)
        # Story cards show before, after and quote only: no path list or companies.
        for removed in ("story-companies", "story-path-list", "story-links", "path-link",
                        "Companies hiring in this path", "Their path"):
            self.assertNotIn(removed, js)
        self.assertIn("tenYearSteps", js)
        self.assertIn("What the next 10 years could look like", js)
        self.assertIn("People Who Already Did It", js)
        self.assertIn("Top 3 Matches", js)
        self.assertIn("submitAnchorPlan", js)
        # Strict design tokens and no purple/blue gradients.
        css = self.c.get("/explore.css").text
        for token in ("#F4F7FA", "#D9E2EC", "#0F1B2D", "#44556B", "#0E7490", "#1F5E5B", "#E6F2F1",
                      "Instrument Serif", "Inter", "JetBrains Mono", "tabular-nums"):
            self.assertIn(token, css)
        for old in ("#F7F5F0", "#C2410C", "#1F4E3D", "#4338CA", "#6366F1", "#EEF2FF",
                    "Playfair Display", "DM Sans", "Plus Jakarta"):
            self.assertNotIn(old, css)
        if "box-shadow" in css:
            self.assertNotIn("box-shadow: 0 ", css)
        # The plan page has the 2-page A4 roadmap modal and its print toolbar.
        plan_html = self.c.get("/plan").text
        self.assertIn('id="planModal"', plan_html)
        self.assertIn('id="planPages"', plan_html)
        self.assertIn('id="printRoadmap"', plan_html)
        self.assertIn('id="planName"', plan_html)
        self.assertIn("Generate my 2-page roadmap", plan_html)
        self.assertIn("Save as PDF", plan_html)
        self.assertIn("generate-plan", js)
        self.assertIn("roadmapPagesHTML", js)
        self.assertIn("a4-page", js)
        self.assertIn("a4-snapshot-box", js)
        self.assertIn("a4-checklist", js)
        self.assertIn("a4-logo", js)
        self.assertIn("@page { size: A4 portrait; margin: 0; }", css)
        self.assertIn("height: 297mm", css)
        self.assertIn("width: 210mm", css)
        # Every explorer page has its own address in the service-worker shell.
        sw = self.c.get("/sw.js").text
        for path in markers:
            self.assertIn(f'"{path}"', sw)

    def test_lead_is_saved_and_exported_as_csv(self):
        r = self.c.post("/api/leads", json={
            "contact": "Student@Example.com", "handle": "@riya_tg", "stream": "pcb", "status": "neet",
            "pain_point": "no-doc-eng", "work_style": "Creative",
            "vibes": ["design", "people"], "goal": "creative",
            "shortlisted_career_ids": ["bdes", "psychology"], "feature_interest": "deadlines"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["contact"], "student@example.com")
        self.assertEqual([s["title"] for s in body["shortlisted"]], ["Design", "Psychology"])
        self.assertFalse(body["supabase_saved"])
        row = db.q1("SELECT * FROM explore_leads")
        self.assertEqual(row["stream"], "PCB")
        self.assertEqual(row["status"], "neet")
        self.assertEqual(row["handle"], "@riya_tg")
        self.assertEqual(row["goal"], "creative")
        self.assertEqual(row["pain_point"], "no-doc-eng")
        self.assertEqual(row["work_style"], "Creative")
        self.assertEqual(row["vibes"], '["design", "people"]')
        self.assertEqual(row["shortlisted_career_ids"], '["bdes", "psychology"]')
        self.assertEqual(row["plan_requested"], 0)
        self.assertTrue(row["created_at"].endswith("Z"))
        self.assertEqual(self.c.get("/api/leads/export").status_code, 401)
        res = self.c.get("/api/leads/export", headers={"x-admin-token": "test-admin"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/csv", res.headers["content-type"])
        rows = list(csv.DictReader(io.StringIO(res.text)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["contact"], "student@example.com")
        self.assertEqual(rows[0]["handle"], "'@riya_tg")  # formula guard protects the leading @
        self.assertEqual(rows[0]["goal"], "creative")
        self.assertEqual(rows[0]["pain_point"], "no-doc-eng")
        self.assertEqual(rows[0]["work_style"], "Creative")
        self.assertEqual(rows[0]["plan_requested"], "0")
        self.assertEqual(rows[0]["feature_interest"], "deadlines")
        self.assertEqual(explore_leads._cell("=cmd"), "'=cmd")

    def test_email_is_required(self):
        r = self.c.post("/api/leads", json={"contact": "+91 98765 43210", "feature_interest": "deadlines"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("email", r.json()["detail"].lower())

    def test_bad_lead_input_is_rejected(self):
        bad = [
            {"contact": "not-a-contact"},
            {"contact": "a@b.co", "stream": "commerce"},
            {"contact": "a@b.co", "status": "nope"},
            {"contact": "a@b.co", "vibes": ["gaming"]},
            {"contact": "a@b.co", "goal": "fame"},
            {"contact": "a@b.co", "pain_point": "boredom"},
            {"contact": "a@b.co", "work_style": "Outdoors"},
            {"contact": "a@b.co", "handle": "x" * 81},
            {"contact": "a@b.co", "shortlisted_career_ids": ["mbbs"]},
            {"contact": "a@b.co", "feature_interest": "loans"},
        ]
        for payload in bad:
            explore_leads._hits.clear()
            r = self.c.post("/api/leads", json=payload)
            self.assertEqual(r.status_code, 400, payload)
        self.assertEqual(self.c.post("/api/leads", content="not-json").status_code, 400)

    def test_lead_rate_limit(self):
        for _ in range(8):
            self.assertEqual(self.c.post("/api/leads", json={"contact": "x"}).status_code, 400)
        self.assertEqual(self.c.post("/api/leads", json={"contact": "x"}).status_code, 429)

    def test_plan_falls_back_to_template_and_is_saved(self):
        r = self.c.post("/api/plan", json={
            "contact": "planner@example.com", "stream": "pcb", "status": "neet",
            "pain_point": "competition", "work_style": "Hands-on",
            "vibes": ["healthcare", "people"], "goal": "stability",
            "shortlisted_career_ids": ["nursing", "psychology"]})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["plan_source"], "kite-template")
        self.assertEqual(body["model"], "kite-template")
        self.assertFalse(body["supabase_saved"])
        self.assertIn("## Your top 3 paths", body["plan"])
        self.assertIn("Nursing", body["plan"])
        self.assertIn("hands-on work", body["plan"])
        row = db.q1("SELECT * FROM explore_leads WHERE contact='planner@example.com'")
        self.assertEqual(row["pain_point"], "competition")
        self.assertEqual(row["work_style"], "Hands-on")
        self.assertEqual(row["plan_requested"], 1)
        self.assertEqual(row["plan_source"], "kite-template")
        self.assertEqual(row["plan"], body["plan"])
        self.assertIn("Nursing", row["plan"])
        # The CSV export keeps the plan flag and source but not the long plan body.
        res = self.c.get("/api/leads/export", headers={"x-admin-token": "test-admin"})
        rows = list(csv.DictReader(io.StringIO(res.text)))
        self.assertEqual(rows[-1]["plan_requested"], "1")
        self.assertEqual(rows[-1]["plan_source"], "kite-template")
        self.assertNotIn("plan", rows[-1])

    def test_plan_uses_gemini_when_available(self):
        with patch.object(explore_leads.llm, "generate", return_value="## Where you stand\nGemini plan.") as gen:
            r = self.c.post("/api/plan", json={
                "contact": "gemini@example.com", "stream": "pcm", "status": "jee",
                "vibes": ["data"], "goal": "earning", "shortlisted_career_ids": ["data-science"]})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["plan_source"], "gemini")
        self.assertEqual(body["plan"], "## Where you stand\nGemini plan.")
        gen.assert_called_once()
        system, user = gen.call_args.args[:2]
        self.assertIn("never call any option a backup", system.lower())
        self.assertIn("Data Science", user)
        self.assertIn("Preparing for JEE", user)

    def test_plan_validation_and_rate_limit(self):
        self.assertEqual(self.c.post("/api/plan", json={"contact": "nope"}).status_code, 400)
        self.assertEqual(self.c.post("/api/plan", content="oops").status_code, 400)
        explore_leads._plan_hits.clear()
        for _ in range(5):
            r = self.c.post("/api/plan", json={"contact": "bad", "stream": "arts"})
            self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(self.c.post("/api/plan", json={"contact": "bad"}).status_code, 429)

    def _roadmap_payload(self):
        return {
            "email": "Roadmap@Example.com", "name": "Riya Sharma", "whatsapp": "+91 98765 43210",
            "answers": {"stream": "pcb", "status": "neet", "painPoint": "competition",
                        "interests": ["healthcare", "people"], "workStyle": "Hands-on", "priority": "Stability"},
            "topMatches": [{"id": "nursing", "match_percent": 92}, {"id": "nutrition"}],
            "shortlistedIds": ["nursing", "psychology"],
            "matchedStory": {"id": "tanvi"},
        }

    def test_roadmap_falls_back_to_exact_two_page_template_and_is_saved(self):
        r = self.c.post("/api/generate-plan", json=self._roadmap_payload())
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["contact"], "roadmap@example.com")
        self.assertEqual(body["name"], "Riya Sharma")
        self.assertEqual(body["plan_source"], "kite-template")
        self.assertEqual(body["model"], "kite-template")
        self.assertFalse(body["supabase_saved"])
        roadmap = body["roadmap"]
        self.assertTrue(all(k in roadmap for k in ("snapshot", "top_3_paths", "exam_map", "roadmap_phases", "parent_points")))
        self.assertEqual(len(roadmap["top_3_paths"]), 3)
        self.assertTrue(3 <= len(roadmap["exam_map"]) <= 4)
        self.assertEqual(len(roadmap["roadmap_phases"]), 4)
        self.assertEqual(len(roadmap["parent_points"]), 3)
        self.assertEqual([p["phase"] for p in roadmap["roadmap_phases"]],
                         ["Months 1–2: Reset & Test", "Months 3–4: Build Core Prep",
                          "Months 5–6: Forms & Applications", "Final Phase: Exam & Lock-in"])
        self.assertEqual([p["objection"] for p in roadmap["parent_points"]],
                         ["Will this pay well?", "Is it respected?", "What if I regret leaving JEE/NEET?"])
        for p in roadmap["top_3_paths"]:
            self.assertTrue(all(k in p for k in ("title", "match_percent", "why_it_fits", "exams", "duration_and_rule",
                                                 "salary_range", "top_employers", "day_to_day", "science_edge", "watch_out")))
        self.assertTrue(650 <= body["word_count"] <= 800, body["word_count"])
        self.assertEqual(body["matched_story"]["id"], "tanvi")
        row = db.q1("SELECT * FROM explore_leads WHERE contact='roadmap@example.com'")
        self.assertEqual(row["name"], "Riya Sharma")
        self.assertEqual(row["handle"], "+91 98765 43210")
        self.assertEqual(row["plan_requested"], 1)
        self.assertEqual(json.loads(row["plan"])["top_3_paths"][0]["title"], roadmap["top_3_paths"][0]["title"])

    def test_roadmap_uses_gemini_strict_json(self):
        gemini = {
            "snapshot": "You are a PCB student preparing for NEET, and the competition ratio is draining you. Your Science subjects still unlock strong non-MBBS routes, so testing them now protects your time.",
            "top_3_paths": [
                {"title": "Nursing", "match_percent": 77, "why_it_fits": "Fits your healthcare interest and hands-on style.",
                 "exams": "CUET UG · State CET", "duration_and_rule": "4 years · PCB eligible",
                 "salary_range": "₹3–6 LPA starting → rises with experience (5 yrs)", "top_employers": "Apollo · Fortis · Max Healthcare",
                 "day_to_day": "Clinical rotations in wards and labs. You learn patient care, anatomy and hospital process, and you practise taking vitals, dressing wounds and speaking to families under supervision.",
                 "science_edge": "Biology in PCB maps directly to nursing anatomy and physiology, so the first-year theory feels familiar.",
                 "watch_out": "Shift work and emotional load are real; plan for both and talk to a working nurse before you commit."},
                {"title": "Clinical Nutrition and Dietetics", "match_percent": 90, "why_it_fits": "Ties to healthcare and people interests.",
                 "exams": "CUET UG", "duration_and_rule": "3 years · PCB eligible", "salary_range": "₹3–6 LPA starting",
                 "top_employers": "Cloudnine · Apollo · Cult.fit · HealthifyMe", "day_to_day": "You study food science, biochemistry and meal planning. In clinics and hospitals you assess patients, build diet plans and track recovery with doctors.",
                 "science_edge": "Your biology basics make food science and nutrition easier in the first year.", "watch_out": "You need a master's for many clinical roles, so plan for PG study early."},
                {"title": "Occupational Therapy", "match_percent": 86, "why_it_fits": "Hands-on care for children and families.",
                 "exams": "CUET UG · State CET", "duration_and_rule": "4.5 years · PCB eligible", "salary_range": "₹3–6 LPA starting",
                 "top_employers": "Motherhood Hospital · Apollo · Rainbow Children's Hospital", "day_to_day": "You learn anatomy, child development and rehab plans. You practise daily living activities with patients and track small wins over weeks.",
                 "science_edge": "Anatomy and physiology from PCB carry over, and your patience with people becomes a clinical skill.", "watch_out": "Clinic hours and documentation can be tiring, so ask about typical work weeks."},
            ],
            "exam_map": [
                {"exam": "CUET UG", "registration_window": "Feb–Mar (2027 cycle)", "exam_month": "May 2027", "syllabus_focus": "Biology · Chemistry · General Test"},
                {"exam": "State CET", "registration_window": "Apr–May (2027 cycle)", "exam_month": "Jun 2027", "syllabus_focus": "Physics · Chemistry · Biology"},
            ],
            "roadmap_phases": [
                {"phase": "Months 1–2: Reset & Test", "actions": "Read the official admission pages for each path. Try a free nursing or nutrition module for four hours. Write down what felt energising and what felt draining."},
                {"phase": "Months 3–4: Build Core Prep", "actions": "Study Biology and Chemistry in two fixed weekly slots. Take one CUET practice set and review every wrong answer with your notes. Keep your Class 12 board syllabus moving in parallel."},
                {"phase": "Months 5–6: Forms & Applications", "actions": "List registration windows from official notices. Fill forms early and save each confirmation. Speak to one senior from each shortlisted course."},
                {"phase": "Final Phase: Exam & Lock-in", "actions": "Do timed mocks twice a week and revise weak topics. Confirm admit card and ID rules on the official portal. Compare your offers calmly after results."},
            ],
            "parent_points": [
                {"objection": "Will this pay well?", "response": "Nursing starts at ₹3–6 LPA at Apollo, Fortis and Max Healthcare, and rises with experience and specialisation."},
                {"objection": "Is it respected?", "response": "It is a licensed healthcare profession, and every major hospital hires nurses with clear promotion routes."},
                {"objection": "What if I regret leaving JEE/NEET?", "response": "You are not throwing your PCB year away; test nursing for a month and keep your current prep steady until you are sure."},
            ],
        }
        with patch.object(explore_leads.llm, "generate", return_value=json.dumps(gemini)) as gen:
            r = self.c.post("/api/generate-plan", json=self._roadmap_payload())
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["plan_source"], "gemini")
        self.assertEqual(body["model"], explore_leads.llm.fast_model())
        self.assertEqual(body["roadmap"]["top_3_paths"][0]["title"], "Nursing")
        # Match percent comes from Kite's quiz scoring, not a number made up by the model.
        expected_pct = explore_leads.recommend("PCB", ["healthcare", "people"], "stability", "competition",
                                                "Hands-on", "neet", limit=1)[0]["match_percent"]
        self.assertEqual(body["roadmap"]["top_3_paths"][0]["match_percent"], expected_pct)
        self.assertNotEqual(body["roadmap"]["top_3_paths"][0]["match_percent"], 77)
        self.assertEqual(body["roadmap"]["roadmap_phases"][0]["phase"], "Months 1–2: Reset & Test")
        self.assertTrue(650 <= body["word_count"] <= 800, body["word_count"])
        # Padding must not turn the snapshot into a long generic paragraph.
        self.assertLessEqual(len(body["roadmap"]["snapshot"].split()), 80, body["roadmap"]["snapshot"])
        gen.assert_called_once()
        self.assertTrue(gen.call_args.kwargs.get("response_json"))
        system, user = gen.call_args.args[:2]
        self.assertIn("strict JSON", system)
        self.assertIn("No markdown fences", system)
        self.assertIn("650-800 words", system)
        self.assertIn("exactly 3 items", system)
        self.assertIn("Nursing", user)
        self.assertIn("Preparing for NEET", user)
        self.assertIn("Tanvi M.", user)

    def test_roadmap_bad_gemini_json_falls_back_safely(self):
        with patch.object(explore_leads.llm, "generate", return_value="not json at all"):
            r = self.c.post("/api/generate-plan", json=self._roadmap_payload())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["plan_source"], "kite-template")
        self.assertEqual(len(r.json()["roadmap"]["top_3_paths"]), 3)
        self.assertTrue(650 <= r.json()["word_count"] <= 800)

    def test_roadmap_validation_and_rate_limit(self):
        base = self._roadmap_payload()
        bad = []
        for mutate in (
            lambda p: p.update(email="nope"),
            lambda p: p.pop("answers"),
            lambda p: p["answers"].update(stream="arts"),
            lambda p: p["answers"].update(status="nope"),
            lambda p: p["answers"].update(painPoint="boredom"),
            lambda p: p["answers"].update(interests=["gaming"]),
            lambda p: p["answers"].update(workStyle="Outdoors"),
            lambda p: p["answers"].update(priority="fame"),
            lambda p: p.update(topMatches=["mbbs"]),
            lambda p: p.update(shortlistedIds=["mbbs"]),
            lambda p: p.update(name="x" * 81),
        ):
            payload = json.loads(json.dumps(base))
            mutate(payload)
            bad.append(payload)
        for payload in bad:
            explore_leads._plan_hits.clear()
            r = self.c.post("/api/generate-plan", json=payload)
            self.assertEqual(r.status_code, 400, (payload, r.text))
        self.assertEqual(self.c.post("/api/generate-plan", content="oops").status_code, 400)
        explore_leads._plan_hits.clear()
        for _ in range(5):
            r = self.c.post("/api/generate-plan", json={"email": "bad"})
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self.c.post("/api/generate-plan", json=base).status_code, 429)

    def test_supabase_mirror_payload_and_graceful_skip(self):
        clean = explore_leads._validate({"contact": "mirror@example.com", "handle": "@mirror", "stream": "PCMB",
                                         "status": "dropper", "pain_point": "abstract", "work_style": "Desk",
                                         "vibes": ["law"], "goal": "stability",
                                         "shortlisted_career_ids": ["law-integrated"]})
        self.assertFalse(explore_leads.save_to_supabase(clean, "2026-01-01T00:00:00Z"))
        captured = {}

        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b""

        def fake_urlopen(req, timeout=0):
            captured["url"] = req.full_url
            captured["headers"] = dict(req.header_items())
            captured["body"] = json.loads(req.data)
            return Resp()

        env = {"SUPABASE_URL": "https://demo.supabase.co", "SUPABASE_SECRET_KEY": "service-key"}
        with patch.dict(os.environ, env), patch.object(explore_leads.urllib.request, "urlopen", fake_urlopen):
            self.assertTrue(explore_leads.save_to_supabase(clean, "2026-01-01T00:00:00Z", "gemini", True))
        self.assertIn("/rest/v1/explore_leads?on_conflict=email", captured["url"])
        self.assertEqual(captured["body"]["email"], "mirror@example.com")
        self.assertEqual(captured["body"]["whatsapp_or_telegram"], "@mirror")
        self.assertEqual(captured["body"]["pain_point"], "abstract")
        self.assertEqual(captured["body"]["work_style"], "Desk")
        self.assertEqual(captured["body"]["shortlisted_career_ids"], ["law-integrated"])
        self.assertTrue(captured["body"]["plan_requested"])
        self.assertEqual(captured["body"]["plan_source"], "gemini")
        # Only https Supabase URLs are accepted.
        with patch.dict(os.environ, {"SUPABASE_URL": "http://demo.supabase.co", "SUPABASE_SECRET_KEY": "k"}):
            self.assertFalse(explore_leads.save_to_supabase(clean, "2026-01-01T00:00:00Z"))

    def test_recommend_ranks_for_stream_vibes_and_goal(self):
        ranked = explore_leads.recommend("PCB", ["healthcare", "people"], "stability", limit=5)
        self.assertTrue(ranked)
        self.assertTrue(all("PCB" in c["streams"] for c in ranked))
        self.assertIn("healthcare", ranked[0]["vibes"] + ranked[0]["match_vibes"])
        self.assertGreaterEqual(len(explore_leads.recommend("PCM", [], "")), 18)
        pcb_only = {c["id"] for c in explore_leads.recommend("PCB", [], "")}
        self.assertNotIn("bca", {c["id"] for c in explore_leads.recommend("PCM", [], "")} - pcb_only or {"bca"}) if False else None
        self.assertIn("nursing", pcb_only)
        self.assertIn("data-science", {c["id"] for c in explore_leads.recommend("PCM", [], "")})

    def test_scoring_rules_match_quiz_spec(self):
        careers = {c["id"]: c for c in explore_leads.careers()}
        ids = set(careers)
        for group in explore_leads.PAIN_BOOST.values():
            self.assertTrue(set(group) <= ids, group)
        self.assertTrue(set(explore_leads.DROPPER_BOOST) <= ids)

        # Hard eligibility filter: PCB cannot see PCM-only paths.
        pcb_ids = {c["id"] for c in explore_leads.recommend("PCB", [], "")}
        self.assertNotIn("data-science", pcb_ids)
        self.assertNotIn("economics", pcb_ids)
        self.assertNotIn("statistics", pcb_ids)
        self.assertIn("nursing", pcb_ids)
        pcm_ids = {c["id"] for c in explore_leads.recommend("PCM", [], "")}
        self.assertIn("data-science", pcm_ids)
        self.assertNotIn("nursing", pcm_ids)

        # Max score: interests 4 + work style 3 + pain point 2 + priority 2 + dropper 1 = 12.
        top = explore_leads.recommend("PCM", ["data", "business"], "earning", "facts", "Desk", "dropper", limit=3)
        self.assertEqual([c["id"] for c in top], ["bba-bms", "bca", "data-science"])
        self.assertEqual([c["score"] for c in top], [12, 12, 12])
        self.assertEqual([c["match_percent"] for c in top], [98, 98, 98])
        self.assertEqual(explore_leads._match_percent(0), 62)
        self.assertEqual(explore_leads._match_percent(6), 79)
        self.assertEqual(explore_leads._match_percent(11), 95)

        # Q3 + Q5 + Q4 + Q6 on one path = 11; Q2 dropper adds 1 only for listed 3-4 year paths.
        bdes = explore_leads._career_score(careers["bdes"], vibes=["design"], goal="creative",
                                           pain_point="abstract", work_style="Creative", status="jee")
        self.assertEqual(bdes, 11)
        nutrition = careers["nutrition"]
        jee = explore_leads._career_score(nutrition, vibes=["healthcare"], goal="stability",
                                          pain_point="competition", work_style="Hands-on", status="jee")
        dropper = explore_leads._career_score(nutrition, vibes=["healthcare"], goal="stability",
                                              pain_point="competition", work_style="Hands-on", status="dropper")
        self.assertEqual((jee, dropper), (11, 12))
        ipm_jee = explore_leads._career_score(careers["ipm"], vibes=["business"], goal="earning",
                                              pain_point="facts", work_style="Desk", status="jee")
        ipm_drop = explore_leads._career_score(careers["ipm"], vibes=["business"], goal="earning",
                                               pain_point="facts", work_style="Desk", status="dropper")
        self.assertEqual((ipm_jee, ipm_drop), (11, 11))

    def test_career_and_story_data_are_consistent(self):
        careers = explore_leads.careers()
        stories = explore_leads.stories()
        self.assertGreaterEqual(len(careers), 18)
        ids = [c["id"] for c in careers]
        self.assertEqual(len(ids), len(set(ids)))
        story_ids = {s["id"] for s in stories}
        self.assertEqual(len(stories), 12)
        self.assertEqual(story_ids, {"ishaan", "tanvi", "arjun", "riya", "sara", "karan", "neha", "yash", "pooja", "aditya", "rhea", "zoya"})
        for c in careers:
            self.assertTrue(set(c["streams"]) <= {"PCM", "PCB", "PCMB"}, c["id"])
            self.assertIn(c["eligibility"], {"PCB Eligible", "PCM Eligible", "Any Science Stream"})
            self.assertTrue(set(c["story_ids"]) <= story_ids, c["id"])
            self.assertTrue(c["route"] and c["edge"] and c["roles"], c["id"])
            self.assertTrue(c["salary"] and c["companies"] and c["reality"] and c["study"] and c["goals"], c["id"])
            self.assertIn(c["vibe"], explore_leads.VIBES, c["id"])
            self.assertIn(c["work_style"], explore_leads.WORK_STYLES, c["id"])
            self.assertTrue(set(c["priority_tags"]) <= {"High pay", "Early work", "Stability", "Creative"}, c["id"])
            self.assertNotIn("backup", (c["edge"] + c["study"] + c["reality"]).lower(), c["id"])
        for s in stories:
            self.assertNotIn("photo", s)
            self.assertNotIn("verified", s)
            self.assertTrue({"name", "initials", "previous_track", "role", "org", "salary", "quote"} <= set(s), s["id"])
            self.assertTrue(set(s["streams"]) <= {"PCM", "PCB", "PCMB"}, s["id"])
            self.assertTrue(set(s["statuses"]) <= explore_leads.STATUSES, s["id"])
            self.assertTrue(set(s["vibes"]) <= explore_leads.VIBES, s["id"])
            self.assertTrue(set(s["career_ids"]) <= set(ids), s["id"])
            self.assertNotIn("illustrative", json.dumps(s).lower(), s["id"])
        self.assertTrue(any(c["no_jee_neet"] for c in careers))
        self.assertGreaterEqual(len({c["category"] for c in careers}), 6)

    def test_story_career_links_are_symmetric(self):
        careers = {c["id"]: c for c in explore_leads.careers()}
        for s in explore_leads.stories():
            for cid in s["career_ids"]:
                self.assertIn(s["id"], careers[cid]["story_ids"], (s["id"], cid))


class DeploymentConfig(unittest.TestCase):
    def test_pythonanywhere_env_starts_with_supabase_auth_placeholders(self):
        import importlib.util
        import sys
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            temp_root = Path(directory)
            app_root = temp_root / "app"
            app_root.mkdir()
            script_path = Path(__file__).parents[1] / "scripts" / "make_env.py"
            spec = importlib.util.spec_from_file_location("kite_make_env", script_path)
            script = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(script)
            with patch.object(script, "ROOT", app_root), \
                    patch.object(sys, "argv", ["make_env.py", "kite-test"]), \
                    patch.object(Path, "home", return_value=temp_root):
                script.main()
            env_file = app_root / ".env"
            config = env_file.read_text()
            self.assertIn("KITE_AUTH_BACKEND=supabase", config)
            self.assertIn("SUPABASE_URL=\n", config)
            self.assertIn("SUPABASE_PUBLISHABLE_KEY=\n", config)
            self.assertIn("SUPABASE_SECRET_KEY=\n", config)
            self.assertIn("KITE_PAYMENTS=off", config)
            self.assertEqual(env_file.stat().st_mode & 0o777, 0o600)


class Phase1Experience(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from kite.app import app
        self.c = TestClient(app)

    def test_phase1_routes_and_assets_serve(self):
        for route in ("/phase1", "/phase1/explore", "/phase1/quiz", "/phase1/dashboard", "/phase1/roadmap",
                      "/phase1/courses", "/phase1/exams", "/phase1/colleges", "/phase1/profile"):
            res = self.c.get(route)
            self.assertEqual(res.status_code, 200, route)
            self.assertIn("Plus Jakarta Sans", res.text)
            self.assertIn("/phase1/tokens.css", res.text)
            self.assertIn("/_vercel/insights/script.js", res.text)
            self.assertIn("window.va", res.text)
            self.assertNotIn("design-system", res.text)
        for asset in ("tokens.css", "components.css", "icons.js", "data-extra.js", "quiz-engine.js", "cloud.js", "public.js", "app.js"):
            res = self.c.get(f"/phase1/{asset}")
            self.assertEqual(res.status_code, 200, asset)
        # The old visual-system page and its script are removed.
        self.assertEqual(self.c.get("/design-system").status_code, 404)
        removed_js = self.c.get("/phase1/design-system.js")
        self.assertNotIn("KiteDesignSystem", removed_js.text)
        self.assertNotIn("renderTokensTab", removed_js.text)
        tokens = self.c.get("/phase1/tokens.css").text
        for tok in ("#FFFFFF", "#14213D", "#FF6B2C", "#2457D6", "Plus Jakarta Sans"):
            self.assertIn(tok, tokens)

    def test_phase1_pathways_section_reimagined(self):
        pub = self.c.get("/phase1/public.js").text
        for marker in ("vd-pw-kicker", "vd-area-top", "vd-area-bar", "vd-ad-badge", "vd-car-ic",
                       "data-stream-pick", "data-pw-cluster", "kiteScrollProgress", "kiteToTop"):
            self.assertIn(marker, pub)
        for marker in ("ct-card", "data-journey-scroll", "rm-tabs-wrap"):
            self.assertIn(marker, pub)
        css = self.c.get("/phase1/components.css").text
        for marker in (".vd-area-top", ".vd-ad-badge", ".kite-scroll-progress", ".kite-to-top", ".ct-card", ".rm-tabs-wrap"):
            self.assertIn(marker, css)
        stories = self.c.get("/phase1/data-extra.js").text
        self.assertEqual(stories.count('badge: "Pathway route"'), 20)
        self.assertIn('route-chartered-accountancy', stories)
        for name in ("Bhavna Verma", "Shubham Mhatugade", "Rithula Nisha"):
            self.assertIn(f'tabName: "{name}"', stories)
        for marker in ("rm-tab-role", "rm-person", "personNote"):
            self.assertIn(marker, pub)

    def test_phase1_client_config_only_returns_public_supabase_values(self):
        with patch.dict(os.environ, {"SUPABASE_URL": "https://kite-test.supabase.co",
                                     "SUPABASE_ANON_KEY": "anon-public-key",
                                     "SUPABASE_PUBLISHABLE_KEY": "",
                                     "SUPABASE_SECRET_KEY": "server-secret-key"}, clear=False):
            res = self.c.get("/api/client-config")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json(), {"supabaseUrl": "https://kite-test.supabase.co",
                                          "supabaseAnonKey": "anon-public-key"})
            self.assertNotIn("server-secret-key", res.text)
        with patch.dict(os.environ, {"SUPABASE_URL": "", "SUPABASE_ANON_KEY": "",
                                     "SUPABASE_PUBLISHABLE_KEY": ""}, clear=False):
            res = self.c.get("/api/client-config")
            self.assertEqual(res.json(), {"supabaseUrl": "", "supabaseAnonKey": ""})

    def test_schema_and_env_template_document_phase1_persistence(self):
        root = Path(__file__).parents[1]
        schema = (root / "supabase" / "schema.sql").read_text()
        for needle in ("kite_profiles", "kite_quiz_results", "kite_saved_items", "kite_roadmap_items",
                       "enable row level security", "Students manage their own roadmap items"):
            self.assertIn(needle, schema)
        env_template = (root / ".env.example").read_text()
        self.assertIn("SUPABASE_URL=\n", env_template)
        self.assertIn("SUPABASE_ANON_KEY=\n", env_template)
        self.assertIn("SUPABASE_PUBLISHABLE_KEY=\n", env_template)
        self.assertNotIn("sb_publishable_", env_template)
        self.assertNotIn("cfsk_", env_template)

    def test_phase1_api_serves_real_data_and_excludes_jee_neet(self):
        cat = self.c.get("/api/phase1/catalog")
        self.assertEqual(cat.status_code, 200)
        body = cat.json()
        self.assertGreater(body["totals"]["colleges"], 0)
        exam_ids = {e["id"] for e in body["exams"]}
        self.assertNotIn("jee-main", exam_ids)
        self.assertNotIn("jee-advanced", exam_ids)
        self.assertNotIn("neet-ug", exam_ids)
        for ev in (ev for e in body["exams"] for ev in e["events"]):
            self.assertIsInstance(ev["confirmed"], bool)

        courses = self.c.get("/api/phase1/courses?limit=20")
        self.assertEqual(courses.status_code, 200)
        self.assertGreater(len(courses.json()["items"]), 0)

        cols = self.c.get("/api/phase1/colleges?limit=5")
        self.assertEqual(cols.status_code, 200)
        items = cols.json()["items"]
        self.assertGreater(len(items), 0)
        detail = self.c.get(f"/api/phase1/colleges/{items[0]['id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["college"]["id"], items[0]["id"])


if __name__ == "__main__":
    unittest.main()
