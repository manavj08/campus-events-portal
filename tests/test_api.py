import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import create_app  # noqa: E402

AJAX = {"X-Requested-With": "XMLHttpRequest"}
GOOD = {"event_id": 1, "name": "Asha Patil", "email": "asha@riverbend.edu", "student_id": "RB2024-117",
        "year": "2nd year", "department": "Computer Science"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({"DATABASE": os.path.join(self.tmp.name, "t.db"), "TESTING": True,
                               "ADMIN_PASSWORD": "pw-test", "SECRET_KEY": "test"})
        self.c = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def reg(self, **over):
        return self.c.post("/api/register", json={**GOOD, **over})

    def login(self, client=None):
        return (client or self.c).post("/api/admin/login", json={"password": "pw-test"}, headers=AJAX)


class PublicApi(Base):
    def test_health_and_index(self):
        self.assertEqual(self.c.get("/api/health").get_json(), {"status": "ok"})
        self.assertEqual(self.c.get("/").status_code, 200)

    def test_events_seeded_with_counts(self):
        ev = self.c.get("/api/events").get_json()["events"]
        self.assertEqual(len(ev), 32)
        self.assertEqual([e["id"] for e in ev], list(range(1, 33)))
        self.assertEqual(ev[0]["title"], "CodeStorm Hackathon")
        self.assertEqual(ev[0]["registered"], 96 + 2)  # base + 2 demo registrations

    def test_register_success_updates_seats(self):
        before = self.c.get("/api/events").get_json()["events"][0]["registered"]
        r = self.reg()
        self.assertEqual(r.status_code, 201)
        body = r.get_json()["registration"]
        self.assertTrue(body["token"] and body["id"])
        self.assertEqual(self.c.get("/api/events").get_json()["events"][0]["registered"], before + 1)

    def test_input_is_normalised(self):
        r = self.reg(name="  Asha   Patil ", email="ASHA@Riverbend.edu", student_id="rb2024-117")
        self.assertEqual(r.status_code, 201)
        b = r.get_json()["registration"]
        self.assertEqual((b["name"], b["email"], b["student_id"]), ("Asha Patil", "asha@riverbend.edu", "RB2024-117"))

    def test_validation_errors(self):
        r = self.reg(name="R2D2!!", email="a@gmail.com", student_id="xx1", year="9th", department="CS1")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(set(r.get_json()["errors"]), {"name", "email", "student_id", "year", "department"})

    def test_rejects_non_json_and_bad_event(self):
        self.assertEqual(self.c.post("/api/register", data="x=1").status_code, 400)
        self.assertEqual(self.reg(event_id="abc").status_code, 400)
        self.assertEqual(self.reg(event_id=999).status_code, 404)

    def test_sql_injection_text_is_just_rejected_or_stored_safely(self):
        r = self.reg(name="Robert'); DROP TABLE registrations;--")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.c.get("/api/events").status_code, 200)

    def test_duplicates(self):
        self.assertEqual(self.reg().status_code, 201)
        r = self.reg(email="other@riverbend.edu")
        self.assertEqual(r.status_code, 409)
        self.assertIn("student_id", r.get_json()["errors"])
        r = self.reg(student_id="RB2024-118")
        self.assertEqual(r.status_code, 409)
        self.assertIn("email", r.get_json()["errors"])

    def test_time_clash(self):
        # events 2 and 18 share date and time in the seed data
        ev = {e["id"]: e for e in self.c.get("/api/events").get_json()["events"]}
        pair = next((a, b) for a in ev for b in ev if a < b and ev[a]["date"] == ev[b]["date"] and ev[a]["time"] == ev[b]["time"]
                    and ev[a]["registered"] < ev[a]["capacity"] and ev[b]["registered"] < ev[b]["capacity"])
        self.assertEqual(self.reg(event_id=pair[0]).status_code, 201)
        r = self.reg(event_id=pair[1], email="b@riverbend.edu")
        self.assertEqual(r.status_code, 409)
        self.assertIn("clash", r.get_json()["errors"]["student_id"])

    def test_sold_out_and_last_seat(self):
        self.assertEqual(self.reg(event_id=4).status_code, 409)  # Open Mic is 40/40
        # fill the last seat of a nearly-full event, then fail the next one
        con = self.app.test_request_context()
        con.push()
        from app import get_db
        get_db().execute("UPDATE events SET base_registered=capacity-1 WHERE id=1")
        get_db().execute("DELETE FROM registrations WHERE event_id=1")
        con.pop()
        self.assertEqual(self.reg().status_code, 201)
        r = self.reg(email="z@riverbend.edu", student_id="RB2024-200")
        self.assertEqual(r.status_code, 409)

    def test_cancel_requires_correct_token(self):
        b = self.reg().get_json()["registration"]
        url = f"/api/registrations/{b['id']}"
        self.assertEqual(self.c.delete(url).status_code, 404)
        self.assertEqual(self.c.delete(url, headers={"X-Cancel-Token": "wrong"}).status_code, 404)
        self.assertEqual(self.c.delete(url, headers={"X-Cancel-Token": b["token"]}).status_code, 204)
        self.assertEqual(self.c.delete(url, headers={"X-Cancel-Token": b["token"]}).status_code, 404)

    def test_verify_endpoint(self):
        b = self.reg().get_json()["registration"]
        r = self.c.post("/api/my/verify", json={"items": [{"id": b["id"], "token": b["token"]}, {"id": b["id"], "token": "bad"}, {"id": 9999, "token": "x"}]})
        self.assertEqual(r.get_json()["valid"], [b["id"]])
        self.assertEqual(self.c.post("/api/my/verify", json={"items": "no"}).status_code, 400)

    def test_unknown_routes(self):
        self.assertEqual(self.c.get("/api/nope").get_json()["error"], "Not found.")
        html = self.c.get("/nope")
        self.assertEqual(html.status_code, 404)
        self.assertIn(b"Page not found", html.data)
        self.assertEqual(self.c.put("/api/events").status_code, 405)


class AdminApi(Base):
    def test_requires_login(self):
        for path in ("/api/admin/registrations", "/api/admin/activity", "/api/admin/export/registrations.csv", "/api/admin/export/events.csv"):
            self.assertEqual(self.c.get(path).status_code, 401, path)
        self.assertEqual(self.c.delete("/api/admin/registrations/1", headers=AJAX).status_code, 401)

    def test_login_flow_and_lockout(self):
        self.assertEqual(self.c.post("/api/admin/login", json={"password": "bad"}, headers=AJAX).status_code, 401)
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.c.get("/api/admin/registrations").status_code, 200)
        self.c.post("/api/admin/logout", headers=AJAX)
        self.assertEqual(self.c.get("/api/admin/registrations").status_code, 401)
        c2 = self.app.test_client()
        codes = [c2.post("/api/admin/login", json={"password": "x"}, headers=AJAX).status_code for _ in range(6)]
        self.assertEqual(codes[:5], [401] * 5)
        self.assertEqual(codes[5], 429)
        self.assertEqual(self.login(c2).status_code, 429)  # locked even with the right password

    def test_csrf_header_required(self):
        self.login()
        self.assertEqual(self.c.post("/api/admin/logout").status_code, 403)
        self.assertEqual(self.c.delete("/api/admin/registrations/1").status_code, 403)

    def test_list_delete_and_activity(self):
        self.login()
        data = self.c.get("/api/admin/registrations").get_json()
        self.assertEqual(data["total"], 15)
        rid = data["registrations"][0]["id"]
        self.assertEqual(self.c.delete(f"/api/admin/registrations/{rid}", headers=AJAX).status_code, 204)
        self.assertEqual(self.c.delete(f"/api/admin/registrations/{rid}", headers=AJAX).status_code, 404)
        self.assertEqual(self.c.get("/api/admin/registrations").get_json()["total"], 14)
        acts = [a["action"] for a in self.c.get("/api/admin/activity").get_json()["activity"]]
        self.assertIn("admin_delete", acts)
        self.assertIn("admin_login", acts)
        self.assertEqual(self.c.get("/api/admin/registrations?limit=abc").status_code, 400)
        self.assertEqual(len(self.c.get("/api/admin/registrations?limit=3").get_json()["registrations"]), 3)

    def test_csv_exports_and_formula_guard(self):
        self.reg(name="Asha Patil", department="Design")
        self.login()
        r = self.c.get("/api/admin/export/registrations.csv")
        self.assertEqual(r.mimetype, "text/csv")
        self.assertIn("attachment", r.headers["Content-Disposition"])
        text = r.data.decode("utf-8-sig")
        self.assertTrue(text.startswith("Event,Date"))
        self.assertIn("RB2024-117", text)
        from app import csv_cell
        self.assertEqual(csv_cell("=HYPERLINK(1)"), "'=HYPERLINK(1)")
        self.assertEqual(csv_cell("+1"), "'+1")
        self.assertEqual(csv_cell("Normal"), "Normal")
        ev = self.c.get("/api/admin/export/events.csv").data.decode("utf-8-sig").splitlines()
        self.assertEqual(len(ev), 33)
        self.assertIn("Sold out", "\n".join(ev))

    def test_activity_log_records_student_actions(self):
        b = self.reg().get_json()["registration"]
        self.c.delete(f"/api/registrations/{b['id']}", headers={"X-Cancel-Token": b["token"]})
        self.login()
        acts = [a["action"] for a in self.c.get("/api/admin/activity").get_json()["activity"]]
        self.assertIn("register", acts)
        self.assertIn("cancel", acts)


if __name__ == "__main__":
    unittest.main()
