"""Tests for the scheduling arithmetic and the poll lifecycle.

Standard library only:

    python3 app/tests.py
    python3 -m unittest discover app

Each test seeds a throwaway data dir, so the real app/data/ is never touched.
"""

import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import seed
import server
from server import ApiError

DANA = "e59q6f"      # the invitee who has not answered yet
TAMAR = "a19f3k"


def meeting(snapshot, mid):
    return next(m for m in snapshot["meetings"] if m["id"] == mid)


def slot(view, sid):
    return next(s for s in view["slots"] if s["id"] == sid)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="daily-desk-test-")
        self._data = server.DATA
        server.DATA = self.tmp
        server.seed_files(force=True)
        # Mid-morning of day 0: the seeded poll is open (deadline is day 2, 12:00).
        self.now = datetime.fromisoformat(seed.DAYS[0]["date"] + "T10:00")
        self.after_deadline = datetime.fromisoformat(seed.DAYS[2]["date"] + "T13:00")

    def tearDown(self):
        server.DATA = self._data
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add_responses(self, rows):
        server.write_table("responses", server.read_table("responses") + rows)

    def m1(self, now=None):
        return meeting(server.manager_snapshot(now or self.now), "m1")


class TallyTests(Base):
    def test_seed_counts(self):
        m = self.m1()
        self.assertEqual(m["invited"], 5)
        self.assertEqual(m["responded"], 4)
        self.assertEqual(m["tag"], "4 מתוך 5 השיבו")
        self.assertEqual(m["pendingNames"], ["דנה שגב"])
        self.assertEqual(m["ranked"][0], "s0")
        s0 = slot(m, "s0")
        self.assertEqual((s0["yes"], s0["maybe"], s0["no"], s0["pct"]), (4, 0, [], 100))

    def test_duplicate_rows_count_once(self):
        self.add_responses([{"token": TAMAR, "slot": "s0", "choice": "yes"}] * 2)
        self.assertEqual(slot(self.m1(), "s0")["yes"], 4)

    def test_last_answer_wins(self):
        self.add_responses([{"token": TAMAR, "slot": "s0", "choice": "no"}])
        s0 = slot(self.m1(), "s0")
        self.assertEqual(s0["yes"], 3)
        self.assertIn("תמר", s0["no"])

    def test_partial_answers_do_not_deflate_other_slots(self):
        before = slot(self.m1(), "s1")["pct"]
        invitees = server.read_table("invitees")
        invitees.append({"token": "zz9999", "meeting": "m1", "name": "זיו", "submitted": True})
        server.write_table("invitees", invitees)
        self.add_responses([{"token": "zz9999", "slot": "s0", "choice": "yes"}])
        m = self.m1()
        self.assertEqual(slot(m, "s0")["answered"], 5)
        s1 = slot(m, "s1")
        self.assertEqual(s1["answered"], 4)      # זיו did not answer s1
        self.assertEqual(s1["pct"], before)      # so s1's bar is unchanged

    def test_no_answers_no_division_by_zero(self):
        server.write_table("responses", [])
        invitees = server.read_table("invitees")
        for v in invitees:
            v["submitted"] = False
        server.write_table("invitees", invitees)
        for s in self.m1()["slots"]:
            self.assertEqual((s["answered"], s["pct"]), (0, 0))
            self.assertEqual(s["note"].split(" · ")[0], "אין עדיין תשובות")

    def test_unknown_token_and_slot_rows_ignored(self):
        before = self.m1()
        self.add_responses([
            {"token": "nobody", "slot": "s0", "choice": "yes"},
            {"token": TAMAR, "slot": "s999", "choice": "yes"},
        ])
        after = self.m1()
        self.assertEqual(before["invited"], after["invited"])
        self.assertEqual(slot(before, "s0")["yes"], slot(after, "s0")["yes"])

    def test_tiebreak_prefers_fewer_blocked(self):
        # s0: 2 yes + 2 maybe = 6, nobody blocked; s1: 3 yes + 1 no = 6, one blocked.
        server.write_table("responses", [
            {"token": "a19f3k", "slot": "s0", "choice": "yes"},
            {"token": "b27x2c", "slot": "s0", "choice": "yes"},
            {"token": "c31r8d", "slot": "s0", "choice": "maybe"},
            {"token": "d45w3e", "slot": "s0", "choice": "maybe"},
            {"token": "a19f3k", "slot": "s1", "choice": "yes"},
            {"token": "b27x2c", "slot": "s1", "choice": "yes"},
            {"token": "c31r8d", "slot": "s1", "choice": "yes"},
            {"token": "d45w3e", "slot": "s1", "choice": "no"},
        ])
        m = self.m1()
        self.assertEqual(slot(m, "s0")["score"], slot(m, "s1")["score"])
        self.assertEqual(m["ranked"][0], "s0")

    def test_conflicts_with_managers_agenda(self):
        m = self.m1()
        # Monday 09:00–09:45 overlaps the 09:30 finance sync; Sunday 16:30–17:15
        # overlaps the 16:00 interview. The meeting's own placeholder is not a conflict.
        self.assertEqual(slot(m, "s2")["conflictWith"], "סנכרון עם הכספים")
        self.assertEqual(slot(m, "s1")["conflictWith"], "ראיון · רות לוי")
        for sid in ("s0", "s3", "s4"):
            self.assertFalse(slot(m, sid)["conflict"], sid)
        self.assertIn("מתנגש", slot(m, "s2")["note"])


class AvailabilityTests(Base):
    def test_submit_records_votes_and_name(self):
        server.save_availability({"token": DANA, "name": "דנה", "votes": {"s0": "yes", "s4": "no"},
                                  "submitted": True}, now=self.now)
        m = self.m1()
        self.assertEqual(m["responded"], 5)
        self.assertEqual(m["pendingNames"], [])
        self.assertEqual(slot(m, "s0")["yes"], 5)
        self.assertIn("דנה", slot(m, "s4")["no"])

    def test_update_replaces_previous_answer(self):
        server.save_availability({"token": DANA, "votes": {"s0": "yes"}, "submitted": True}, now=self.now)
        server.save_availability({"token": DANA, "votes": {"s0": "maybe"}}, now=self.now)
        s0 = slot(self.m1(), "s0")
        self.assertEqual((s0["yes"], s0["maybe"]), (4, 1))

    def test_submit_requires_at_least_one_vote(self):
        with self.assertRaises(ApiError):
            server.save_availability({"token": DANA, "votes": {}, "submitted": True}, now=self.now)

    def test_votes_rejected_after_deadline(self):
        self.assertEqual(self.m1(self.after_deadline)["status"], "closed")
        with self.assertRaises(ApiError):
            server.save_availability({"token": DANA, "votes": {"s0": "yes"}}, now=self.after_deadline)

    def test_votes_rejected_after_lock(self):
        server.lock_meeting({"meeting": "m1"}, now=self.now)
        with self.assertRaises(ApiError):
            server.save_availability({"token": DANA, "votes": {"s0": "yes"}}, now=self.now)

    def test_unknown_token_rejected(self):
        with self.assertRaises(ApiError):
            server.save_availability({"token": "nobody", "votes": {"s0": "yes"}}, now=self.now)

    def test_invalid_choices_and_foreign_slots_dropped(self):
        server.save_availability({"token": DANA, "votes": {"s0": "banana", "s999": "yes"}}, now=self.now)
        self.assertEqual(slot(self.m1(), "s0")["yes"], 4)


class LockTests(Base):
    def test_lock_records_winner_and_writes_agenda(self):
        server.lock_meeting({"meeting": "m1"}, now=self.now)
        m = self.m1()
        self.assertEqual(m["status"], "locked")
        self.assertEqual(m["lockedSlot"], "s0")
        self.assertTrue(m["icsUrl"])
        rows = [a for a in server.read_table("agenda") if a["meeting"] == "m1"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((int(rows[0]["day"]), rows[0]["time"]), (0, "14:00"))
        self.assertEqual(rows[0]["title"], "סקירת התחזית לרבעון ג׳ — נקבע")
        self.assertFalse(server.as_bool(rows[0]["pending"]))

    def test_lock_places_meeting_on_the_winning_day(self):
        # Flip the answers so the Monday 14:00 slot wins, then check the agenda
        # row lands on Monday — not on the seeded Sunday placeholder.
        server.write_table("responses", [
            {"token": t, "slot": "s3", "choice": "yes"}
            for t in ("a19f3k", "b27x2c", "c31r8d", "d45w3e")
        ])
        server.lock_meeting({"meeting": "m1"}, now=self.now)
        rows = [a for a in server.read_table("agenda") if a["meeting"] == "m1"]
        self.assertEqual((int(rows[0]["day"]), rows[0]["time"]), (1, "14:00"))

    def test_lock_requires_answers(self):
        invitees = server.read_table("invitees")
        for v in invitees:
            v["submitted"] = False
        server.write_table("invitees", invitees)
        with self.assertRaises(ApiError):
            server.lock_meeting({"meeting": "m1"}, now=self.now)

    def test_lock_twice_rejected(self):
        server.lock_meeting({"meeting": "m1"}, now=self.now)
        with self.assertRaises(ApiError):
            server.lock_meeting({"meeting": "m1"}, now=self.now)

    def test_lock_allowed_after_deadline(self):
        server.lock_meeting({"meeting": "m1"}, now=self.after_deadline)
        self.assertEqual(self.m1(self.after_deadline)["status"], "locked")

    def test_reopen_restores_placeholder(self):
        server.lock_meeting({"meeting": "m1"}, now=self.now)
        server.reopen_meeting({"meeting": "m1"}, now=self.now)
        m = self.m1()
        self.assertEqual(m["status"], "open")
        self.assertIsNone(m["lockedSlot"])
        rows = [a for a in server.read_table("agenda") if a["meeting"] == "m1"]
        self.assertEqual(len(rows), 1)
        self.assertTrue(server.as_bool(rows[0]["pending"]))

    def test_reopen_after_deadline_extends_it(self):
        server.lock_meeting({"meeting": "m1"}, now=self.now)
        server.reopen_meeting({"meeting": "m1"}, now=self.after_deadline)
        self.assertEqual(self.m1(self.after_deadline)["status"], "open")


class RoleScopingTests(Base):
    def test_invitee_snapshot_has_no_manager_data(self):
        snap = server.invitee_snapshot(DANA, now=self.now)
        for key in ("tasks", "agenda", "meetings", "projects"):
            self.assertNotIn(key, snap)
        self.assertNotIn("invitees", snap["meeting"])
        self.assertNotIn("token", str(snap.get("slots")))
        self.assertEqual(snap["me"]["name"], "דנה שגב")
        self.assertFalse(snap["me"]["submitted"])
        self.assertEqual(len(snap["slots"]), 5)

    def test_invitee_does_not_see_managers_conflicts(self):
        snap = server.invitee_snapshot(DANA, now=self.now)
        for s in snap["slots"]:
            self.assertFalse(s["conflict"], s["id"])
            self.assertNotIn("מתנגש", s["note"], s["id"])

    def test_invitee_sees_own_votes(self):
        server.save_availability({"token": DANA, "votes": {"s0": "yes"}, "submitted": True}, now=self.now)
        snap = server.invitee_snapshot(DANA, now=self.now)
        self.assertEqual(snap["me"]["votes"], {"s0": "yes"})
        self.assertTrue(snap["me"]["submitted"])

    def test_unknown_token_is_404(self):
        with self.assertRaises(ApiError) as ctx:
            server.invitee_snapshot("nobody", now=self.now)
        self.assertEqual(ctx.exception.status, 404)


class ProjectTests(Base):
    def test_create_project(self):
        server.create_project({"label": "אתר חדש"})
        snap = server.manager_snapshot(self.now)
        p = next(x for x in snap["projects"] if x["label"] == "אתר חדש")
        self.assertNotIn(p["id"], ("fc", "hr", "tm"))
        server.create_project({"label": "עוד אחד"})
        ids = [x["id"] for x in server.read_table("projects")]
        self.assertEqual(len(ids), len(set(ids)))

    def test_empty_or_duplicate_label_rejected(self):
        with self.assertRaises(ApiError):
            server.create_project({"label": "  "})
        server.create_project({"label": "אתר חדש"})
        with self.assertRaises(ApiError):
            server.create_project({"label": "אתר חדש"})

    def test_task_with_new_project_groups_under_it(self):
        server.create_project({"label": "אתר חדש"})
        pid = next(p["id"] for p in server.read_table("projects") if p["label"] == "אתר חדש")
        server.create_task({"title": "לבחור תבנית", "proj": pid, "day": 0})
        task = next(t for t in server.read_tasks() if t["title"] == "לבחור תבנית")
        self.assertEqual(task["proj"], pid)

    def test_unknown_project_falls_back(self):
        server.create_task({"title": "משימה תועה", "proj": "zzz", "day": 0})
        task = next(t for t in server.read_tasks() if t["title"] == "משימה תועה")
        self.assertEqual(task["proj"], server.read_table("projects")[0]["id"])
        server.update_task({"id": task["id"], "proj": "zzz"})
        task = next(t for t in server.read_tasks() if t["id"] == task["id"])
        self.assertNotEqual(task["proj"], "zzz")


class LifecycleTests(Base):
    def test_create_add_open_vote_roundtrip(self):
        server.create_meeting({"title": "תכנון רבעון", "duration": 30}, now=self.now)
        snap = server.manager_snapshot(self.now)
        m3 = meeting(snap, "m3")
        self.assertEqual(m3["status"], "draft")

        with self.assertRaises(ApiError):
            server.open_meeting({"meeting": "m3"}, now=self.now)   # no slots yet

        server.add_slot({"meeting": "m3", "day": 1, "start": "10:00"}, now=self.now)
        server.add_invitee({"meeting": "m3", "name": "רות"}, now=self.now)
        server.open_meeting({"meeting": "m3"}, now=self.now)

        m3 = meeting(server.manager_snapshot(self.now), "m3")
        self.assertEqual(m3["status"], "open")
        self.assertEqual(m3["slots"][0]["range"], "10:00–10:30")
        token = m3["invitees"][0]["token"]
        sid = m3["slots"][0]["id"]
        server.save_availability({"token": token, "votes": {sid: "yes"}, "submitted": True}, now=self.now)
        m3 = meeting(server.manager_snapshot(self.now), "m3")
        self.assertEqual(m3["tag"], "1 מתוך 1 השיבו")

    def test_duplicate_slot_rejected(self):
        with self.assertRaises(ApiError):
            server.add_slot({"meeting": "m1", "day": 0, "start": "14:00"}, now=self.now)

    def test_bad_time_rejected(self):
        with self.assertRaises(ApiError):
            server.add_slot({"meeting": "m2", "day": 0, "start": "25:99"}, now=self.now)

    def test_draft_meeting_cannot_lock(self):
        with self.assertRaises(ApiError):
            server.lock_meeting({"meeting": "m2"}, now=self.now)


class IcsTests(Base):
    def test_ics_only_after_lock(self):
        with self.assertRaises(ApiError):
            server.build_ics("m1", now=self.now)

    def test_ics_carries_real_times_and_attendees(self):
        server.lock_meeting({"meeting": "m1"}, now=self.now)
        blob = server.build_ics("m1", now=self.now)
        ymd = seed.DAYS[0]["date"].replace("-", "")
        self.assertIn(f"DTSTART;TZID=Asia/Jerusalem:{ymd}T140000", blob)
        self.assertIn(f"DTEND;TZID=Asia/Jerusalem:{ymd}T144500", blob)
        self.assertIn("SUMMARY:סקירת התחזית לרבעון ג׳", blob)
        for name in ("תמר", "איתי", "נועם", "עמית", "דנה שגב"):
            self.assertIn(f"ATTENDEE;CN={name}", blob)
        self.assertTrue(blob.startswith("BEGIN:VCALENDAR\r\n"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
