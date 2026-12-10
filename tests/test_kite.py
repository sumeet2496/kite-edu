"""End-to-end checks for Kite's rules, agents, companion journey and API. Run:
    .venv/bin/python -m unittest discover -s tests -v
Uses a throwaway database and turns the language model off, so it is offline and repeatable."""
import os
import tempfile
import unittest

_tmp = tempfile.mkdtemp()
os.environ.update({"KITE_DB": os.path.join(_tmp, "test.db"), "KITE_LLM": "off", "KITE_SCHEDULER": "off",
                   "KITE_UNLOCK_ALL": "1", "KITE_ADMIN_TOKEN": "test-admin", "KITE_PARENT_FEATURES": "on"})

from fastapi.testclient import TestClient  # noqa: E402

from kite import accounts, agent, autofill, calibre, catalog, db, institutes, journey, prep, rules, seed, students  # noqa: E402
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
        self.assertIn("mbbs", pcb)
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
    def test_plan_interleaves_and_covers_syllabus(self):
        s = make_student()
        p = prep.build_plan(s["id"], "jee-main", "2027-04-01", 5)
        first = {t["subject"] for t in p["plan"][0]["topics"]}
        self.assertGreater(len(first), 1, "week 1 should mix subjects")
        learned = [t["topic"] for w in p["plan"] if w["phase"] == "Learn" for t in w["topics"]]
        self.assertEqual(len(learned), sum(len(v) for v in prep.SYLLABUS["jee-main"].values()))
        self.assertEqual({w["phase"] for w in p["plan"]}, {"Learn", "Revise", "Mock tests"})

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
        self.assertTrue(any("quiz" in a["title"].lower() for a in j["next_actions"]))


class Agents(unittest.TestCase):
    def ask(self, s, text):
        return agent.respond(s["id"], text)

    def test_intents(self):
        cases = {"what are my options after 12th?": "options", "make my study plan for JEE": "prep",
                 "JEE Main mock 180/300": "mock_log", "when is the NEET exam": "calendar"}
        for text, want in cases.items():
            self.assertEqual(nlu.understand(text)["intent"], want, text)

    def test_explorer_and_prep_agents(self):
        s = make_student(stream="PCB", goals=["medicine"], subjects=["Physics", "Chemistry", "Biology", "English"])
        r = self.ask(s, "What are my options after 12th?")
        self.assertEqual(r["agent"], "explorer")
        self.assertIn("MBBS", r["reply"])
        r = self.ask(s, "make my study plan for NEET, 5 hours a day")
        self.assertEqual(r["agent"], "prep")
        self.assertIn("weeks", r["reply"])

    def test_no_seat_guarantee_or_essay_writing(self):
        s = make_student()
        r = self.ask(s, "can you guarantee me a seat at IIT Bombay?")
        self.assertNotRegex(r["reply"].lower(), r"\bi guarantee\b|guaranteed seat")
        r = self.ask(s, "write my essay for Ashoka")
        self.assertRegex(r["reply"].lower(), r"(can't|cannot|won't|not) write")

    def test_dates_cite_sources(self):
        s = make_student()
        r = self.ask(s, "when is JEE Main?")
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

    def test_signup_consent_journey_explore_prep(self):
        r = self.c.post("/api/signup", json={"name": "Api Kid", "dob": "2009-01-01", "stream": "Commerce", "class_level": 12,
                                              "category": "GEN", "domicile_state": "Maharashtra", "parent_phone": "9000000002"})
        self.assertEqual(r.status_code, 200, r.text)
        h = {"x-kite-token": r.json()["token"]}
        self.assertEqual(self.c.post("/api/prep/plan", headers=h, json={"exam_id": "cuet-ug"}).status_code, 403)  # consent first
        ctoken = accounts.student_for_session(r.json()["token"])["consent_token"]
        self.assertEqual(self.c.post(f"/consent/{ctoken}/grant", json={"agree": True}).status_code, 200)
        ex = self.c.get("/api/explore", headers=h).json()
        self.assertIn("ca", [o["id"] for o in ex["options"]])
        self.assertEqual(self.c.post("/api/shortlist/ca", headers=h).status_code, 200)
        self.assertEqual(self.c.post("/api/prep/plan", headers=h, json={"exam_id": "ca-foundation", "hours_per_day": 3}).status_code, 200)
        j = self.c.get("/api/journey", headers=h).json()
        self.assertEqual(j["shortlist"][0]["id"], "ca")
        self.assertTrue(j["study_plan"])

    def test_detailed_onboarding_saves_prefs_and_tracks_exams(self):
        meta = self.c.get("/api/onboarding").json()
        self.assertIn("tech", meta["interests"])
        self.assertIn("jee-main", [e["id"] for e in meta["goal_exams"]["engineering"]])
        r = self.c.post("/api/signup", json={
            "name": "Six Step", "dob": "1999-01-01", "stream": "PCM", "class_level": 12, "category": "GEN", "domicile_state": "Maharashtra",
            "marks_pcm": 90, "goals": ["engineering"], "interests": ["tech", "build"], "exams": ["jee-main", "mht-cet", "not-an-exam"],
            "prefs": {"where": "home", "college_type": "government", "study_hours": 6, "priorities": ["Low fees"]}})
        self.assertEqual(r.status_code, 200, r.text)
        h = {"x-kite-token": r.json()["token"]}
        me = self.c.get("/api/me", headers=h).json()
        self.assertEqual(me["prefs"]["college_type"], "government")
        self.assertEqual(me["interests"], ["tech", "build"])
        self.assertTrue({"jee-main", "mht-cet"} <= set(me["my_exams"]))  # Autopilot may add another fitting exam
        self.assertLessEqual(len(me["my_exams"]), 3)
        # home-state + government preference floats matching colleges up within a chance band
        s = accounts.student_for_session(h["x-kite-token"])
        self.assertEqual([m for m in rules.college_matches(s, goal="engineering", limit=500) if m["metric"] != "holistic"], [])
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": 200, "max_score": 300})
        top = rules.college_matches(s, goal="engineering", limit=500)
        self.assertTrue(any(m["preferred"] for m in top))
        self.assertTrue(all(m["preferred"] for m in top if m["preferred"]) and
                        all(m["state"] == "Maharashtra" and m["type"] not in ("Private", "Deemed University") for m in top if m["preferred"]))

    def test_calibre_drives_matches(self):
        r = self.c.post("/api/signup", json={"name": "Cal Kid", "dob": "2008-05-05", "stream": "PCM", "class_level": 12, "category": "GEN",
                                              "domicile_state": "Karnataka", "goals": ["engineering"], "exams": ["jee-main"]})
        h = {"x-kite-token": r.json()["token"]}
        self.assertFalse(self.c.get("/api/calibre", headers=h).json()["has_signal"])
        self.assertFalse([m for m in self.c.get("/api/colleges", headers=h).json() if m["metric"] != "holistic"])  # no guessing
        q = self.c.get("/api/diagnostic", headers=h).json()
        self.assertEqual(q["track"], "jee")
        d = self.c.post("/api/diagnostic", headers=h, json={"track": "jee", "answers": [x[-1] for x in calibre.DIAG["jee"]]}).json()
        self.assertEqual(d["correct"], 12)
        self.assertEqual(next(e for e in d["calibre"]["estimates"] if e["exam_id"] == "jee-main")["basis"], "diagnostic")
        # even a perfect basic test must not make IITs (JEE Advanced) a target
        iit = [m for m in self.c.get("/api/colleges?goal=engineering", headers=h).json() if m["exam_id"] == "jee-advanced"]
        self.assertFalse([m for m in iit if m["chance"] in ("safe", "target", "reach")])
        sid = accounts.student_for_session(h["x-kite-token"])["id"]

        def chances():
            return {(m["college"], m["course"]): m["chance"] for m in self.c.get("/api/colleges?goal=engineering", headers=h).json()}
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": 60, "max_score": 300})
        weak = chances()
        self.assertNotIn(weak.get(("NIT Tiruchirappalli", "B.Tech Computer Science and Engineering")), ("safe", "target"))
        db.ex("DELETE FROM mock_tests WHERE student_id=?", (sid,))
        for sc in (255, 262, 270):
            self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": sc, "max_score": 300})
        est = next(e for e in self.c.get("/api/calibre", headers=h).json()["estimates"] if e["exam_id"] == "jee-main")
        self.assertEqual((est["basis"], est["n"]), ("mocks", 3))
        strong = chances()
        self.assertGreater(sum(v in ("safe", "target") for v in strong.values()), sum(v in ("safe", "target") for v in weak.values()))
        # a real result replaces estimates and is exact
        res = self.c.post("/api/results", headers=h, json={"exam_id": "jee-main", "percentile": 99.1, "rank": 13000}).json()
        self.assertEqual(next(e for e in res["estimates"] if e["exam_id"] == "jee-main")["basis"], "result")
        m = [x for x in self.c.get("/api/colleges?goal=engineering", headers=h).json() if x["exam_id"] == "jee-main" and x["metric"] == "rank"]
        self.assertTrue(m and all(x["your_value"] == 13000 and x["basis"] == "result" for x in m))
        self.assertEqual(self.c.post("/api/results", headers=h, json={"exam_id": "jee-main", "percentile": 140}).status_code, 400)

    def test_official_cutoffs_give_every_level_targets(self):
        from kite import official_cutoffs
        official_cutoffs.load_all()
        n = db.q1("SELECT COUNT(DISTINCT co.college_id) AS n FROM cutoffs cu JOIN courses co ON co.id=cu.course_id WHERE cu.source_url LIKE '%josaa.admissions%'")["n"]
        self.assertGreater(n, 120)  # all JoSAA institutes, not just the famous ones
        for name, marks, cet in (("Mid Kid", 120, 130), ("Modest Kid", 75, 95)):
            r = self.c.post("/api/signup", json={"name": name, "dob": "2008-02-02", "stream": "PCM", "class_level": 12, "category": "GEN",
                                                  "domicile_state": "Maharashtra", "goals": ["engineering"], "exams": ["jee-main", "mht-cet"]})
            h = {"x-kite-token": r.json()["token"]}
            self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": marks, "max_score": 300})
            self.c.post("/api/prep/mock", headers=h, json={"exam_id": "mht-cet", "score": cet, "max_score": 200})
            rows = self.c.get("/api/colleges?goal=engineering", headers=h).json()
            fit = [x for x in rows if x["chance"] in ("safe", "target", "reach")]
            self.assertGreater(len(fit), 10, name)
            self.assertFalse([x for x in fit if x["college"] in ("IIT Bombay", "IIT Delhi", "IIT Madras")], name)

    def test_every_stream_has_real_options(self):
        from kite import official_cutoffs
        official_cutoffs.load_all()
        cases = [("Pharma Kid", "PCB", ["pharmacy"], [("mht-cet", 110, 200)], "pharmacy"),
                 ("Med Kid", "PCB", ["medicine"], [("neet-ug", 560, 720)], "medicine")]
        for name, stream, goals, mocks, goal in cases:
            r = self.c.post("/api/signup", json={"name": name, "dob": "2008-02-02", "stream": stream, "class_level": 12, "category": "GEN",
                                                  "domicile_state": "Maharashtra", "goals": goals, "exams": [m[0] for m in mocks]})
            h = {"x-kite-token": r.json()["token"]}
            for ex, sc, mx in mocks:
                self.c.post("/api/prep/mock", headers=h, json={"exam_id": ex, "score": sc, "max_score": mx})
            rows = self.c.get(f"/api/colleges?goal={goal}", headers=h).json()
            fit = [x for x in rows if x["chance"] in ("safe", "target", "reach")]
            self.assertGreater(len(fit), 10, name)
            if goal == "medicine":
                self.assertFalse([x for x in fit if x["college"] == "AIIMS New Delhi" and x["chance"] != "reach"], name)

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
        self.assertGreater(st["careers"], 30)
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
        # shortlisting lets Autopilot build the college list and track the exams those colleges admit through
        saved = self.c.get("/api/saved-colleges", headers=h).json()
        self.assertGreaterEqual(len(saved["colleges"]), 3)
        self.assertTrue(all(c["added_by"] == "kite" for c in saved["colleges"]))
        me = self.c.get("/api/me", headers=h).json()
        self.assertTrue(me["my_exams"])
        self.assertLessEqual(len(me["my_exams"]), 5)
        college_exams = {c["exam_id"] for c in saved["colleges"]}
        self.assertTrue(set(me["my_exams"]) <= college_exams | {"jee-advanced"})
        acts = [a["text"] for a in self.c.get("/api/activity", headers=h).json()["items"]]
        self.assertTrue(any(a.startswith("Build your college list") for a in acts))
        f = self.c.get("/api/flow", headers=h).json()
        self.assertEqual(f["current"], "colleges")                        # the student checks Kite's list before moving on
        self.assertNotIn("exams", [x["id"] for x in f["steps"]])           # no separate exam step any more
        self.assertNotIn("level", [x["id"] for x in f["steps"]])
        gone = saved["colleges"][-1]["course_id"]
        self.c.delete(f"/api/saved-colleges/{gone}", headers=h)
        self.c.post("/api/autopilot/run", headers=h)
        self.assertFalse(any(c["course_id"] == gone for c in self.c.get("/api/saved-colleges", headers=h).json()["colleges"]))  # not added back
        f = self.c.post("/api/flow/colleges-ok", headers=h).json()
        self.assertIn(f["current"], ("plan", "documents"))                 # Autopilot may make the plan straight away
        p = self.c.get("/api/autopilot", headers=h).json()
        self.assertTrue(p["enabled"])
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": 150, "max_score": 300})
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

    def test_predictor_timer_compare_branches(self):
        p = self.c.get("/api/predict?exam=jee-main&marks=150").json()
        self.assertGreater(p["estimate"]["percentile"], 90)
        self.assertLessEqual(p["range"]["low"]["percentile"], p["estimate"]["percentile"])
        self.assertGreater(p["courses_with_data"], p["courses_reached"])          # not everything is in reach at 150/300
        self.assertTrue(all(c["closing"] >= p["estimate"]["rank"] for c in p["top_colleges"]))
        top = self.c.get("/api/predict?exam=jee-main&marks=290").json()
        self.assertGreater(top["courses_reached"], p["courses_reached"])
        hi, lo = self.c.get("/api/predict?exam=neet-ug&marks=680").json(), self.c.get("/api/predict?exam=neet-ug&marks=400").json()
        self.assertLess(hi["estimate"]["rank"], lo["estimate"]["rank"])
        self.assertGreaterEqual(hi["courses_reached"], lo["courses_reached"])
        self.assertEqual(self.c.get("/api/predict?exam=mht-cet&marks=120").json()["goal"], "engineering")
        self.assertEqual(self.c.get("/api/predict?exam=nope&marks=1").status_code, 400)
        r = self.c.post("/api/signup", json={"name": "Timer Kid", "dob": "2008-03-03", "stream": "PCM", "class_level": 12, "category": "GEN",
                                              "domicile_state": "Maharashtra", "goals": ["engineering"], "prefs": {"study_hours": 1, "branches": ["Computer Science"]}})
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
        ids = [r["id"] for r in db.q("SELECT c.id FROM courses c JOIN cutoffs cu ON cu.course_id=c.id WHERE c.exam_id='jee-main' GROUP BY c.id LIMIT 3")]
        cmp = self.c.get("/api/compare?ids=" + ",".join(map(str, ids)), headers=h).json()["courses"]
        self.assertEqual(len(cmp), 3)
        self.assertTrue(all(c["cutoffs"] for c in cmp))
        # Autopilot honours branch preferences once it knows the level
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": 150, "max_score": 300})
        self.c.post("/api/autopilot/run", headers=h)
        from kite import features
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
                                              "category": "OBC-NCL", "domicile_state": "Maharashtra", "goals": ["engineering"], "exams": ["jee-main"],
                                              "autopilot": False, "login": "neha.vault@example.com", "password": "vault-pass-1"})
        h = {"x-kite-token": r.json()["token"]}
        # a JEE Main registration deadline 10 days away makes missing documents urgent
        soon = (_dt.date.today() + _dt.timedelta(days=10)).isoformat()
        db.ex("INSERT INTO exam_events(exam_id,kind,title,date,end_date,confirmed,source_url) VALUES ('jee-main','registration_window','Registration (test)',?,?,1,'https://jeemain.nta.nic.in')",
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
        up = self.c.post("/api/documents", headers=h, data={"doc_type": "photo", "portal": "jee-main"}, files={"file": ("me.png", buf.getvalue(), "image/png")}).json()
        self.assertTrue(up["issues"])
        fixed = self.c.post(f"/api/documents/{up['id']}/fix", headers=h).json()
        self.assertFalse([i for i in fixed["issues"] if "Size" in i or "Format" in i])
        self.assertEqual({i["doc_type"]: i for i in self.c.get("/api/vault", headers=h).json()["items"]}["photo"]["status"], "ready")
        f = self.c.get("/api/autofill/file/photo?portal=jee-main", headers=h)
        self.assertEqual(f.headers["content-type"], "image/jpeg")
        # form details and the form filler card
        self.assertEqual(self.c.post("/api/form-details", headers=h, json={"pincode": "12ab"}).status_code, 400)
        self.c.post("/api/form-details", headers=h, json={"father_name": "Ramesh Vault", "mother_name": "Sunita Vault", "email": "neha.vault@example.com",
                                                           "address": "12 MG Road", "pincode": "411001", "password": "nope"})
        forms = self.c.get("/api/forms", headers=h).json()
        jee = next(x for x in forms["forms"] if x["exam_id"] == "jee-main")
        ans = {a["key"]: a["value"] for a in jee["answers"]}
        self.assertEqual((ans["full_name"], ans["father_name"], ans["dob"], ans["gender"]), ("NEHA VAULT", "RAMESH VAULT", "07/07/2008", "Female"))
        self.assertNotIn("password", _json.dumps(forms).lower().replace("never", ""))
        self.assertTrue(jee["deadline"]["open_now"])
        self.assertGreater(jee["percent"], 0)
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
            self.assertIn("jee-main", opts)
            self.c.post("/api/answer", headers=h, json={"key": "exams", "value": ["jee-main"]})
        me = self.c.get("/api/me", headers=h).json()
        self.assertEqual((me["domicile_state"], me["dob"], me["marks_10"]), ("Maharashtra", "2008-04-04", 88))
        self.assertIn("jee-main", me["my_exams"])
        # the exam page: dates, steps, admit card, progress
        hub = self.c.get("/api/exam-hub/jee-main", headers=h).json()
        self.assertTrue(hub["tracked"])
        self.assertEqual([s["id"] for s in hub["steps"]], ["form", "submit", "admit", "exam", "result", "counselling"])
        self.assertEqual(hub["current_step"], "form")
        self.assertTrue(hub["events"])
        self.assertIn("download_from", hub["admit_card"])
        hub = self.c.post("/api/exam-hub/jee-main/progress", headers=h, json={"status": "submitted", "application_no": "260310123456", "fee_paid": True}).json()
        self.assertIn("status", hub, hub)
        self.assertEqual((hub["status"], hub["current_step"], hub["application"]["application_no"]), ("submitted", "admit", "260310123456"))
        pdf = b"%PDF-1.4 test admit card"
        self.c.post("/api/documents", headers=h, data={"doc_type": "admit_jee-main"}, files={"file": ("admit.pdf", pdf, "application/pdf")})
        hub = self.c.get("/api/exam-hub/jee-main", headers=h).json()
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
        self.c.post("/api/my-exams/jee-main", headers=h)
        past = (_dt.date.today() - _dt.timedelta(days=3)).isoformat()
        db.ex("INSERT INTO exam_events(exam_id,kind,title,date,confirmed,source_url) VALUES ('jee-main','exam','Phase test exam',?,1,'https://jeemain.nta.nic.in')", (past,))
        todo = [t["title"] for t in self.c.post("/api/autopilot/run", headers=h).json()["todo"]]
        self.assertIn("Did you write JEE Main?", todo)                   # exam day passed: Kite moves on
        self.c.post("/api/exam-hub/jee-main/progress", headers=h, json={"status": "appeared"})
        db.ex("INSERT INTO exam_events(exam_id,kind,title,date,confirmed,source_url) VALUES ('jee-main','result','Phase test result',?,1,'https://jeemain.nta.nic.in')", (past,))
        todo = [t["title"] for t in self.c.post("/api/autopilot/run", headers=h).json()["todo"]]
        self.assertIn("Add your JEE Main result", todo)
        hub = self.c.post("/api/exam-hub/jee-main/progress", headers=h, json={"status": "result", "rank": 25000}).json()
        self.assertEqual(hub["status"], "result")
        sid = accounts.student_for_session(h["x-kite-token"])["id"]
        self.assertEqual(db.jload(db.q1("SELECT scores FROM students WHERE id=?", (sid,))["scores"])["jee-main"]["rank"], 25000)
        self.assertTrue(db.q1("SELECT 1 FROM choice_lists WHERE student_id=?", (sid,)))  # Autopilot drafted the choice list
        acts = [a["text"] for a in self.c.get("/api/activity", headers=h).json()["items"]]
        self.assertTrue(any("choice list" in a for a in acts))
        # Ask Kite: suggestions from the student's own situation, and a fresh chat that keeps history
        sg = self.c.get("/api/chat/suggestions", headers=h).json()
        prompts = [p for g in sg["groups"] for p in g["prompts"]]
        self.assertTrue(any("JEE Main" in p for p in prompts))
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

    def test_one_plan_for_all_exams_and_mocks_reshape_it(self):
        os.environ["KITE_PARENT_FEATURES"] = "off"
        self.addCleanup(os.environ.__setitem__, "KITE_PARENT_FEATURES", "on")
        r = self.c.post("/api/signup", json={"name": "Plan Test", "class_level": 12, "stream": "PCM", "goals": ["engineering"],
                                              "login": "plan.test@example.com", "password": "plan-pass-12", "autopilot": False})
        h = {"x-kite-token": r.json()["token"]}
        for e in ("jee-main", "mht-cet", "bitsat"):
            self.c.post(f"/api/my-exams/{e}", headers=h)
        plan = self.c.post("/api/prep/plan", headers=h, json={"exam_id": "combined", "hours_per_day": 5}).json()
        self.assertEqual(plan["exam_id"], "combined")
        self.assertEqual(set(plan["exams"]), {"jee-main", "mht-cet", "bitsat"})
        topics = [t["topic"] for w in plan["plan"] if w["phase"] == "Learn" for t in w["topics"]]
        self.assertEqual(len(topics), len(set(topics)))                     # shared Physics/Chemistry/Maths studied once
        self.assertIn("English & Logical reasoning", plan["subject_exams"])  # BITSAT-only part is included and tagged
        p = self.c.get("/api/prep", headers=h).json()
        self.assertEqual((p["exam_id"], p["plan"]["exam_id"]), ("combined", "combined"))
        # tick a topic, then a mock shows weak Physics: Autopilot rebalances the plan and keeps the ticked topic
        first = topics[0]
        self.c.post(f"/api/prep/plan/{plan['id']}/topic", headers=h, json={"topic": first, "done": True})
        self.c.post("/api/autopilot/toggle", headers=h, json={"on": True})
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": 120, "max_score": 300,
                                                         "subject_scores": {"physics": [20, 100], "chemistry": [50, 100], "maths": [50, 100]}})
        p = self.c.get("/api/prep", headers=h).json()
        self.assertIn("physics", [w.lower() for w in p["plan"]["weak"]])
        self.assertTrue(p["plan"]["progress"].get(first))
        self.assertEqual(set(p["plan"]["exams"]), {"jee-main", "mht-cet", "bitsat"})

    def test_plan_b_when_mocks_fall_short_near_the_exam(self):
        import datetime as _dt
        os.environ["KITE_PARENT_FEATURES"] = "off"
        self.addCleanup(os.environ.__setitem__, "KITE_PARENT_FEATURES", "on")
        r = self.c.post("/api/signup", json={"name": "Planb Test", "class_level": 12, "stream": "PCM", "goals": ["engineering"],
                                              "interests": ["build", "tech"], "domicile_state": "Karnataka",
                                              "login": "planb.test@example.com", "password": "planb-pass-1"})
        h = {"x-kite-token": r.json()["token"]}
        sid = accounts.student_for_session(h["x-kite-token"])["id"]
        self.c.post("/api/my-exams/jee-main", headers=h)
        soon = (_dt.date.today() + _dt.timedelta(days=40)).isoformat()
        db.ex("INSERT INTO exam_events(exam_id,kind,title,date,confirmed,source_url) VALUES ('jee-main','exam','Planb test exam',?,1,'https://jeemain.nta.nic.in')", (soon,))
        top = db.q("""SELECT cu.course_id FROM cutoffs cu JOIN courses c ON c.id=cu.course_id WHERE c.exam_id='jee-main' AND cu.category='GEN'
                      AND cu.quota IN ('AI','OS') GROUP BY cu.course_id HAVING MAX(cu.closing_rank) < 3000 LIMIT 4""")
        self.assertTrue(top)
        for t in top:  # dream colleges only
            db.ex("INSERT INTO saved_colleges(student_id, course_id, bucket, added_by) VALUES (?,?,?,?)", (sid, t["course_id"], "dream", "student"))
        self.assertFalse(self.c.get("/api/plan-b", headers=h).json()["trigger"])      # no mock yet: nothing to react to
        self.c.post("/api/prep/mock", headers=h, json={"exam_id": "jee-main", "score": 150, "max_score": 300})  # well below those cut-offs
        pb = self.c.get("/api/plan-b", headers=h).json()
        self.assertTrue(pb["trigger"])
        self.assertIn("days away", pb["reason"])
        self.assertTrue(all(c["chance"] in ("safe", "target") for c in pb["same_exams"]))
        for o in pb["other_paths"]:
            self.assertTrue(o["because"] or o["field"])                       # every other path fits what the student enjoys or chose
        # agentic: the mock alone made Kite add in-reach colleges and track the home-state exam
        notes = [r["note"] or "" for r in db.q("SELECT note FROM saved_colleges WHERE student_id=?", (sid,))]
        self.assertTrue(pb["same_exams"] or pb["added_by_kite"])
        self.assertTrue(any(n.startswith("Plan B") for n in notes))
        self.assertIn("kcet", self.c.get("/api/me", headers=h).json()["my_exams"])
        acts = [a["text"] for a in self.c.get("/api/activity", headers=h).json()["items"]]
        self.assertTrue(any(a.startswith("Plan B") for a in acts))
        # untracking the backup exam is respected: Kite doesn't add it back
        self.c.delete("/api/my-exams/kcet", headers=h)
        self.c.post("/api/autopilot/run", headers=h)
        self.assertNotIn("kcet", self.c.get("/api/me", headers=h).json()["my_exams"])
        db.ex("DELETE FROM exam_events WHERE title='Planb test exam'")

    def test_quiz_ranks_for_logged_in_students_and_career_paths(self):
        r = self.c.post("/api/signup", json={"name": "Quiz Test", "dob": "2008-01-01", "class_level": 12, "stream": "PCM",
                                              "login": "quiz.test@example.com", "password": "quiz-pass-12"})
        h = {"x-kite-token": r.json()["token"]}          # a session token (the kind every logged-in student has)
        quiz = self.c.get("/api/explore", headers=h).json()["quiz"]
        self.c.post("/api/explore/quiz", headers=h, json={"answers": [q["answers"][0] for q in quiz]})
        opts = self.c.get("/api/explore", headers=h).json()["options"]
        self.assertTrue(any(o["match"] > 0 for o in opts))  # the quiz answers now rank the courses
        cp = self.c.get("/api/career-path/btech").json()
        self.assertEqual([y["year"] for y in cp["years"]], [1, 2, 3, 4, 5])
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

    def test_pages(self):
        for p in ("/", "/admin.html", "/api/health"):
            self.assertEqual(self.c.get(p).status_code, 200, p)


if __name__ == "__main__":
    unittest.main()
