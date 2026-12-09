"""Imports researched official data (data/research/*.json) into the admin CMS as
PENDING changes. A human then approves each one in the admin panel, as the plan
requires. `--approve` approves them in one go (use only after a person has checked
the files).

    python -m kite.importer            # queue for review
    python -m kite.importer --approve  # queue and approve (after manual check)
"""
import json
import os
import sys

from . import cms, db

RESEARCH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "research")


def _load(name):
    p = os.path.join(RESEARCH, name)
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else data.get("items", [])


def run(approve=False, who="importer"):
    db.init()
    ids = []
    for e in _load("exams.json"):
        src = e.get("official_url") or (e.get("sources") or [None])[0]
        if not e.get("id") or not src:
            continue
        payload = {k: e.get(k) for k in ("name", "body", "official_url", "fee", "eligibility_summary", "photo_spec", "documents") if e.get(k) is not None}
        payload["id"] = e["id"]
        payload["is_sample"] = 0
        payload["status"] = "approved"
        exists = db.q1("SELECT id FROM exams WHERE id=?", (e["id"],))
        if exists:
            ids.append(cms.propose("exams", "update", payload, src, who, e["id"]))
        else:
            payload.setdefault("category", "general")
            ids.append(cms.propose("exams", "insert", payload, src, who))
        for ev in e.get("events", []):
            if not ev.get("date") or not ev.get("source_url"):
                continue
            ids.append(cms.propose("exam_events", "insert", {
                "exam_id": e["id"], "kind": ev.get("kind", "exam"), "title": ev.get("title", ""), "date": ev["date"],
                "end_date": ev.get("end_date"), "confirmed": 1 if ev.get("confirmed") else 0, "source_url": ev["source_url"]},
                ev["source_url"], who))
    for g in _load("form_guides.json"):
        if g.get("exam_id") and g.get("steps") and (g.get("source_url") or g.get("portal_url")):
            src = g.get("source_url") or g.get("portal_url")
            ids.append(cms.propose("form_guides", "insert", {
                "exam_id": g["exam_id"], "portal_url": g.get("portal_url"), "steps": g["steps"],
                "common_mistakes": g.get("common_mistakes", []), "source_url": src, "is_sample": 0}, src, who))
    for c in _load("colleges.json"):
        if c.get("id") and c.get("website"):
            ids.append(cms.propose("colleges", "insert", {
                "id": c["id"], "name": c["name"], "city": c.get("city"), "state": c.get("state"), "type": c.get("type"),
                "nirf_rank": c.get("nirf_rank"), "website": c["website"], "is_sample": 0}, c["website"], who))
    for n in _load("notices.json"):
        if n.get("url") and n.get("body"):
            ids.append(cms.propose("notices", "insert", {k: n.get(k) for k in ("exam_id", "title", "body", "url", "published_on")},
                                   n["url"], who))
    approved = 0
    if approve:
        for i in ids:
            try:
                cms.apply_change(i, who + "+manual-check")
                approved += 1
            except Exception as e:  # noqa: BLE001
                print("skip", i, e)
    return {"queued": len(ids), "approved": approved}


if __name__ == "__main__":
    print(run(approve="--approve" in sys.argv))
