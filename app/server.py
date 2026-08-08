#!/usr/bin/env python3
"""Daily Desk — static file server plus a small JSON API backed by CSV files.

Standard library only. Run with:

    python3 app/server.py            # http://localhost:8000
    python3 app/server.py --port 9000
    python3 app/server.py --reset    # rewrite the CSVs from seed.py, then serve

Every piece of mutable data lives in app/data/*.csv and is read and rewritten
per request, so the files stay the source of truth and can be edited by hand
between requests.

Two kinds of viewer, told apart by URL:

    /                    the manager's desk; GET /api/state is the full world
    /invite?t=<token>    one invitee's page; GET /api/state?t=<token> is scoped
                         to that invitee — their own votes, the shared tallies,
                         and nothing of the manager's tasks, agenda, or the
                         other invitees' links

All scheduling arithmetic (tallies, ranking, deadline, conflicts, the winning
slot) lives here, not in the browser.
"""

import argparse
import csv
import json
import os
import re
import secrets
import threading
from datetime import date, datetime, timezone
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

import seed

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DAILY_DESK_DATA") or os.path.join(BASE, "data")
STATIC = os.path.join(BASE, "static")

WRITE_LOCK = threading.Lock()

CHOICES = ("yes", "maybe", "no")
DURATIONS = (30, 45, 60, 90)
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

TABLES = {
    "projects": ["id", "label"],
    "days": ["idx", "kicker", "label", "date"],
    "tasks": ["id", "day", "proj", "pri", "title", "ctx", "done"],
    "agenda": ["day", "time", "dur", "title", "who", "quiet", "pending", "meeting"],
    "meetings": ["id", "title", "sub", "status", "duration", "created", "deadline", "locked_slot", "locked_at"],
    "slots": ["id", "meeting", "day", "start", "end"],
    "invitees": ["token", "meeting", "name", "submitted"],
    "responses": ["token", "slot", "choice"],
    "state": ["key", "value"],
}


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ── csv helpers ───────────────────────────────────────────────────────────────

def path_for(table):
    return os.path.join(DATA, table + ".csv")


def read_table(table):
    with open(path_for(table), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_table(table, rows):
    os.makedirs(DATA, exist_ok=True)
    tmp = path_for(table) + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=TABLES[table])
        w.writeheader()
        for r in rows:
            w.writerow({k: to_cell(r.get(k, "")) for k in TABLES[table]})
    os.replace(tmp, path_for(table))


def to_cell(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    return "" if v is None else str(v)


def as_bool(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def seed_rows():
    return {
        "projects": seed.PROJECTS,
        "days": seed.DAYS,
        "tasks": seed.TASKS,
        "agenda": seed.AGENDA,
        "meetings": seed.MEETINGS,
        "slots": seed.SLOTS,
        "invitees": seed.INVITEES,
        "responses": [{"token": t, "slot": s, "choice": c} for t, s, c in seed.RESPONSES],
        "state": [{"key": k, "value": v} for k, v in seed.STATE.items()],
    }


def seed_files(force=False):
    """Write missing tables; also reseed any whose header no longer matches
    the schema, so an old-format data dir heals itself on startup."""
    os.makedirs(DATA, exist_ok=True)
    written = []
    for table, rows in seed_rows().items():
        p = path_for(table)
        stale = force or not os.path.exists(p)
        if not stale:
            with open(p, newline="", encoding="utf-8") as f:
                stale = next(csv.reader(f), None) != TABLES[table]
        if stale:
            write_table(table, rows)
            written.append(table)
    return written


# ── time & hebrew helpers ─────────────────────────────────────────────────────

def to_min(hhmm):
    m = TIME_RE.match(str(hhmm).strip())
    if not m:
        raise ApiError("שעה לא תקינה: " + str(hhmm))
    return int(m.group(1)) * 60 + int(m.group(2))


def to_hhmm(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def day_label(iso):
    d = date.fromisoformat(iso)
    return f"{seed.weekday_name(d)} {seed.dm(d)} ·"


def read_world():
    return {t: read_table(t) for t in TABLES}


def now_or(now):
    return now if now is not None else datetime.now()


# ── the scheduling board ──────────────────────────────────────────────────────

def effective_status(m, now):
    """draft and locked are stored; an open poll past its deadline is closed."""
    if m["status"] in ("draft", "locked"):
        return m["status"]
    if m["deadline"] and now >= datetime.fromisoformat(m["deadline"]):
        return "closed"
    return "open"


def conflicting_title(slot, agenda):
    """The first non-quiet agenda item that overlaps the slot on the manager's
    own calendar — the meeting's own placeholder row doesn't count."""
    start, end = to_min(slot["start"]), to_min(slot["end"])
    for a in agenda:
        if int(a["day"]) != int(slot["day"]) or as_bool(a["quiet"]) or a["meeting"] == slot["meeting"]:
            continue
        a0 = to_min(a["time"])
        a1 = a0 + int(a["dur"] or 0)
        if start < a1 and a0 < end:
            return a["title"]
    return ""


def slot_note(s):
    if s["no"]:
        note = "לא מתאים ל" + " ול".join(s["no"])
        if s["maybe"]:
            note += f" · {s['maybe']} עדיין בסימן שאלה"
    elif s["maybe"]:
        note = f"{s['maybe']} בסימן שאלה, אף אחד לא חסום"
    elif s["answered"]:
        note = "כולם פנויים"
    else:
        note = "אין עדיין תשובות"
    if s["conflictWith"]:
        note += f" · מתנגש עם „{s['conflictWith']}” ביומן שלך"
    return note


def meeting_board(m, world, now):
    """Tallies, ranking, and status for one meeting. Only submitted invitees
    count; the last answer per (invitee, slot) wins; rows pointing at unknown
    tokens or slots are ignored."""
    mid = m["id"]
    days = {int(d["idx"]): d for d in world["days"]}
    slots = sorted((s for s in world["slots"] if s["meeting"] == mid),
                   key=lambda s: (int(s["day"]), to_min(s["start"])))
    invitees = [v for v in world["invitees"] if v["meeting"] == mid]
    names = {v["token"]: (v["name"].strip() or "אורח") for v in invitees}
    submitted = [v["token"] for v in invitees if as_bool(v["submitted"])]
    slot_ids = {s["id"] for s in slots}

    last = {}
    for r in world["responses"]:
        if r["token"] in names and r["slot"] in slot_ids and r["choice"] in CHOICES:
            last[(r["token"], r["slot"])] = r["choice"]

    enriched = []
    for s in slots:
        yes = maybe = 0
        no = []
        for tok in submitted:
            c = last.get((tok, s["id"]))
            if c == "yes":
                yes += 1
            elif c == "maybe":
                maybe += 1
            elif c == "no":
                no.append(names[tok])
        answered = yes + maybe + len(no)
        score = yes * 2 + maybe
        entry = {
            "id": s["id"], "day": int(s["day"]),
            "dayLabel": day_label(days[int(s["day"])]["date"]),
            "range": f"{s['start']}–{s['end']}",
            "yes": yes, "maybe": maybe, "no": no, "answered": answered,
            "score": score,
            "pct": 0 if not answered else round(score * 100 / (answered * 2)),
            "countLine": f"{yes} מתוך {answered} מתאים",
            "conflictWith": conflicting_title(s, world["agenda"]),
        }
        entry["conflict"] = bool(entry["conflictWith"])
        entry["note"] = slot_note(entry)
        enriched.append(entry)

    # Best score first; ties prefer fewer blocked people, then more firm yeses,
    # then the earlier time.
    ranked = sorted(enriched, key=lambda s: (-s["score"], len(s["no"]), -s["yes"], s["day"], s["range"]))

    return {
        "status": effective_status(m, now),
        "slots": enriched,
        "rankedIds": [s["id"] for s in ranked],
        "invitees": invitees,
        "invited": len(invitees),
        "responded": len(submitted),
        "pendingNames": [names[v["token"]] for v in invitees if not as_bool(v["submitted"])],
    }


def status_line(m, status, board):
    if status == "draft":
        n = len(board["slots"])
        return f"טרם נשלח · {board['invited']} מוזמנים · " + (f"{n} מועדים מוצעים" if n else "לא נבחרו מועדים")
    if status == "locked":
        s = next((x for x in board["slots"] if x["id"] == m["locked_slot"]), None)
        when = f"{s['dayLabel']} {s['range']} · " if s else ""
        return f"המועד ננעל: {when}הזימון (ICS) מוכן להורדה"
    dl = datetime.fromisoformat(m["deadline"])
    closes = f"נסגר ביום {seed.weekday_name(dl.date())} ב-{dl:%H:%M}"
    if status == "closed":
        return f"ההצבעה {closes.replace('נסגר', 'נסגרה')} · אפשר לנעול מועד"
    cr = datetime.fromisoformat(m["created"])
    return f"הקישור נשלח ב-{cr.day}.{cr.month} בשעה {cr:%H:%M} · {closes}"


def invitee_foot_note(m, status):
    if status == "draft":
        return "הסקר עוד לא נפתח — הקישור יופעל כשייבחרו מועדים."
    if status == "closed":
        return "הסקר נסגר. התשובות שנשלחו נשמרו."
    if status == "locked":
        return "המועד נקבע ונשלח זימון. תודה לכל מי שענה."
    dl = datetime.fromisoformat(m["deadline"])
    return ("הדירוג מתעדכן עם כל תשובה. אין צורך בחשבון — הקישור פתוח עד יום "
            f"{seed.weekday_name(dl.date())} ב-{dl:%H:%M}.")


# ── snapshots ─────────────────────────────────────────────────────────────────

def read_state():
    return {r["key"]: r["value"] for r in read_table("state")}


def dateline(days, st):
    d = date.fromisoformat(sorted(days, key=lambda x: int(x["idx"]))[0]["date"])
    when = f"יום {seed.weekday_name(d)}, {d.day} ב{seed.MONTHS[d.month - 1]} {d.year}"
    return " · ".join(x for x in (when, st.get("manager_name", ""), st.get("city", "")) if x)


def read_tasks():
    out = []
    for r in read_table("tasks"):
        out.append({
            "id": int(r["id"]),
            "day": int(r["day"]),
            "proj": r["proj"],
            "pri": int(r["pri"]),
            "title": r["title"],
            "ctx": r["ctx"],
            "done": as_bool(r["done"]),
        })
    return out


def write_tasks(tasks):
    write_table("tasks", tasks)


def locked_slot_label(m, board):
    s = next((x for x in board["slots"] if x["id"] == m["locked_slot"]), None)
    return f"{s['dayLabel']} {s['range']}" if s else ""


def manager_snapshot(now=None):
    now = now_or(now)
    world = read_world()
    st = {r["key"]: r["value"] for r in world["state"]}

    meetings = []
    for m in world["meetings"]:
        board = meeting_board(m, world, now)
        status = board["status"]
        meetings.append({
            "id": m["id"], "title": m["title"], "sub": m["sub"],
            "status": status, "duration": int(m["duration"] or 45),
            "invited": board["invited"], "responded": board["responded"],
            "tag": "טיוטה" if status == "draft" else f"{board['responded']} מתוך {board['invited']} השיבו",
            "statusLine": status_line(m, status, board),
            "pendingNames": board["pendingNames"],
            "invitees": [{"token": v["token"], "name": v["name"],
                          "submitted": as_bool(v["submitted"]),
                          "link": "/invite?t=" + v["token"]} for v in board["invitees"]],
            "slots": board["slots"],
            "ranked": board["rankedIds"],
            "lockedSlot": m["locked_slot"] or None,
            "lockedLabel": locked_slot_label(m, board) if status == "locked" else "",
            "icsUrl": f"/api/meeting/ics?meeting={m['id']}" if status == "locked" else "",
            "canLock": status in ("open", "closed") and board["responded"] > 0,
        })

    days = sorted(world["days"], key=lambda d: int(d["idx"]))
    return {
        "role": "manager",
        "dateline": dateline(days, st),
        "projects": world["projects"],
        "days": [{"idx": int(d["idx"]), "kicker": d["kicker"], "label": d["label"], "date": d["date"]} for d in days],
        "agenda": [
            sorted(
                ({"time": a["time"], "dur": int(a["dur"] or 0), "title": a["title"], "who": a["who"],
                  "quiet": as_bool(a["quiet"]), "pending": as_bool(a["pending"])}
                 for a in world["agenda"] if int(a["day"]) == i),
                key=lambda a: a["time"])
            for i in range(3)
        ],
        "tasks": read_tasks(),
        "meetings": meetings,
    }


def invitee_snapshot(token, now=None):
    now = now_or(now)
    world = read_world()
    inv = next((v for v in world["invitees"] if v["token"] == token), None)
    if inv is None:
        raise ApiError("קישור לא מוכר", 404)
    m = next(x for x in world["meetings"] if x["id"] == inv["meeting"])
    board = meeting_board(m, world, now)
    status = board["status"]

    # Conflicts are against the manager's own calendar — not the invitee's
    # business, and the note is phrased for her. Strip them from this view.
    slots = []
    for s in board["slots"]:
        clean = dict(s, conflict=False, conflictWith="")
        clean["note"] = slot_note(clean)
        slots.append(clean)

    slot_ids = {s["id"] for s in slots}
    votes = {}
    for r in world["responses"]:
        if r["token"] == token and r["slot"] in slot_ids and r["choice"] in CHOICES:
            votes[r["slot"]] = r["choice"]

    st = {r["key"]: r["value"] for r in world["state"]}
    return {
        "role": "invitee",
        "dateline": dateline(world["days"], st),
        "meeting": {
            "id": m["id"], "title": m["title"], "sub": m["sub"], "status": status,
            "lockedLabel": locked_slot_label(m, board) if status == "locked" else "",
            "footNote": invitee_foot_note(m, status),
        },
        "slots": slots,
        "ranked": board["rankedIds"],
        "me": {"name": inv["name"], "submitted": as_bool(inv["submitted"]), "votes": votes},
    }


# ── task mutations ────────────────────────────────────────────────────────────

TASK_FIELDS = {"title": str, "ctx": str, "proj": str, "pri": int, "day": int, "done": bool}


def coerce_task_patch(body):
    patch = {}
    for k, kind in TASK_FIELDS.items():
        if k not in body:
            continue
        v = body[k]
        if kind is int:
            patch[k] = int(v)
        elif kind is bool:
            patch[k] = bool(v)
        else:
            patch[k] = "" if v is None else str(v)
    if "day" in patch:
        patch["day"] = max(0, min(2, patch["day"]))
    if "pri" in patch:
        patch["pri"] = max(1, min(3, patch["pri"]))
    return patch


def create_project(body, now=None):
    label = str(body.get("label") or "").strip()[:60]
    if not label:
        raise ApiError("לפרויקט צריך שם")
    projects = read_table("projects")
    if any(p["label"] == label for p in projects):
        raise ApiError("כבר יש פרויקט בשם הזה", 409)
    ids = {p["id"] for p in projects}
    n = 1
    while f"p{n}" in ids:
        n += 1
    projects.append({"id": f"p{n}", "label": label})
    write_table("projects", projects)


def known_proj(pid):
    return any(p["id"] == pid for p in read_table("projects"))


def create_task(body, now=None):
    tasks = read_tasks()
    patch = coerce_task_patch(body)
    if not patch.get("title", "").strip():
        return
    proj = patch.get("proj", "")
    if not known_proj(proj):
        proj = read_table("projects")[0]["id"]
    task = {
        "id": max([t["id"] for t in tasks], default=0) + 1,
        "day": patch.get("day", 0),
        "proj": proj,
        "pri": patch.get("pri", 2),
        "title": patch["title"],
        "ctx": patch.get("ctx", ""),
        "done": False,
    }
    write_tasks(tasks + [task])


def update_task(body, now=None):
    task_id = int(body["id"])
    patch = coerce_task_patch(body)
    if "proj" in patch and not known_proj(patch["proj"]):
        del patch["proj"]
    tasks = read_tasks()
    for t in tasks:
        if t["id"] == task_id:
            t.update(patch)
    write_tasks(tasks)


def toggle_task(body, now=None):
    task_id = int(body["id"])
    tasks = read_tasks()
    for t in tasks:
        if t["id"] == task_id:
            t["done"] = not t["done"]
    write_tasks(tasks)


def defer_task(body, now=None):
    task_id = int(body["id"])
    tasks = read_tasks()
    for t in tasks:
        if t["id"] == task_id:
            t["day"] = min(2, t["day"] + 1)
    write_tasks(tasks)


# ── meeting mutations ─────────────────────────────────────────────────────────

def find_meeting(meetings, mid):
    m = next((x for x in meetings if x["id"] == mid), None)
    if m is None:
        raise ApiError("פגישה לא מוכרת", 404)
    return m


def save_availability(body, now=None):
    now = now_or(now)
    token = str(body.get("token") or "")
    invitees = read_table("invitees")
    inv = next((v for v in invitees if v["token"] == token), None)
    if inv is None:
        raise ApiError("קישור לא מוכר", 404)

    meetings = read_table("meetings")
    m = find_meeting(meetings, inv["meeting"])
    if effective_status(m, now) != "open":
        raise ApiError("הסקר סגור לעדכונים", 409)

    votes = body.get("votes") or {}
    if not isinstance(votes, dict):
        raise ApiError("votes צריך להיות אובייקט")
    slots = [s for s in read_table("slots") if s["meeting"] == m["id"]]
    clean = {s["id"]: votes[s["id"]] for s in slots
             if votes.get(s["id"]) in CHOICES}

    if body.get("submitted") and not clean:
        raise ApiError("צריך לסמן לפחות מועד אחד לפני שליחה")

    rows = [r for r in read_table("responses") if r["token"] != token]
    rows += [{"token": token, "slot": sid, "choice": c} for sid, c in clean.items()]
    write_table("responses", rows)

    if "name" in body:
        inv["name"] = str(body["name"]).strip()[:60]
    if "submitted" in body:
        inv["submitted"] = bool(body["submitted"])
    write_table("invitees", invitees)


def rewrite_meeting_agenda(mid, extra_row=None):
    rows = [a for a in read_table("agenda") if a["meeting"] != mid]
    if extra_row:
        rows.append(extra_row)
    rows.sort(key=lambda a: (int(a["day"]), a["time"]))
    write_table("agenda", rows)


def lock_meeting(body, now=None):
    now = now_or(now)
    world = read_world()
    m = find_meeting(world["meetings"], str(body.get("meeting") or ""))
    status = effective_status(m, now)
    if status == "draft":
        raise ApiError("אי אפשר לנעול טיוטה", 409)
    if status == "locked":
        raise ApiError("המועד כבר ננעל", 409)

    board = meeting_board(m, world, now)
    if not board["responded"]:
        raise ApiError("אף אחד עדיין לא ענה — אין מה לנעול", 409)

    winner_id = board["rankedIds"][0]
    winner = next(s for s in world["slots"] if s["id"] == winner_id)
    tally = next(s for s in board["slots"] if s["id"] == winner_id)

    m["status"] = "locked"
    m["locked_slot"] = winner_id
    m["locked_at"] = now.isoformat(timespec="minutes")
    write_table("meetings", world["meetings"])

    rewrite_meeting_agenda(m["id"], {
        "day": int(winner["day"]), "time": winner["start"], "dur": int(m["duration"] or 45),
        "title": m["title"] + " — נקבע",
        "who": f"אושר · {tally['countLine']}",
        "quiet": False, "pending": False, "meeting": m["id"],
    })


def reopen_meeting(body, now=None):
    now = now_or(now)
    world = read_world()
    m = find_meeting(world["meetings"], str(body.get("meeting") or ""))
    if m["status"] != "locked":
        raise ApiError("הפגישה לא נעולה", 409)

    prev = next((s for s in world["slots"] if s["id"] == m["locked_slot"]), None)
    m["status"] = "open"
    m["locked_slot"] = ""
    m["locked_at"] = ""
    # Reopening after the deadline would close the poll again immediately, so
    # push the deadline to the evening of the last visible day.
    if m["deadline"] and now >= datetime.fromisoformat(m["deadline"]):
        last = max(world["days"], key=lambda d: int(d["idx"]))
        m["deadline"] = last["date"] + "T18:00"
    write_table("meetings", world["meetings"])

    placeholder = None
    if prev is not None:
        placeholder = {"day": int(prev["day"]), "time": prev["start"], "dur": int(m["duration"] or 45),
                       "title": m["title"], "who": "ממתין לאישור המועד",
                       "quiet": False, "pending": True, "meeting": m["id"]}
    rewrite_meeting_agenda(m["id"], placeholder)


def create_meeting(body, now=None):
    title = str(body.get("title") or "").strip()
    if not title:
        raise ApiError("לפגישה צריך שם")
    duration = int(body.get("duration") or 45)
    if duration not in DURATIONS:
        raise ApiError("משך לא נתמך")
    meetings = read_table("meetings")
    next_n = max([int(m["id"][1:]) for m in meetings if m["id"][1:].isdigit()], default=0) + 1
    manager = read_state().get("manager_name", "")
    meetings.append({
        "id": f"m{next_n}", "title": title,
        "sub": f"מאת {manager} · {duration} דקות · שעון ישראל · סמנו כל מועד שמתאים לכם",
        "status": "draft", "duration": duration,
        "created": "", "deadline": "", "locked_slot": "", "locked_at": "",
    })
    write_table("meetings", meetings)


def add_slot(body, now=None):
    now = now_or(now)
    world = read_world()
    m = find_meeting(world["meetings"], str(body.get("meeting") or ""))
    if effective_status(m, now) not in ("draft", "open"):
        raise ApiError("אי אפשר להוסיף מועדים אחרי שהסקר נסגר", 409)
    day = max(0, min(2, int(body.get("day") or 0)))
    start = to_min(str(body.get("start") or ""))
    end = start + int(m["duration"] or 45)
    if end > 24 * 60:
        raise ApiError("המועד גולש אל מחוץ ליום")
    slots = world["slots"]
    if any(s["meeting"] == m["id"] and int(s["day"]) == day and to_min(s["start"]) == start for s in slots):
        raise ApiError("המועד הזה כבר קיים", 409)
    next_n = max([int(s["id"][1:]) for s in slots if s["id"][1:].isdigit()], default=-1) + 1
    slots.append({"id": f"s{next_n}", "meeting": m["id"], "day": day,
                  "start": to_hhmm(start), "end": to_hhmm(end)})
    write_table("slots", slots)


def add_invitee(body, now=None):
    world = read_world()
    m = find_meeting(world["meetings"], str(body.get("meeting") or ""))
    name = str(body.get("name") or "").strip()[:60]
    if not name:
        raise ApiError("למוזמן צריך שם")
    invitees = world["invitees"]
    taken = {v["token"] for v in invitees}
    token = secrets.token_hex(3)
    while token in taken:
        token = secrets.token_hex(3)
    invitees.append({"token": token, "meeting": m["id"], "name": name, "submitted": False})
    write_table("invitees", invitees)


def open_meeting(body, now=None):
    now = now_or(now)
    world = read_world()
    m = find_meeting(world["meetings"], str(body.get("meeting") or ""))
    if m["status"] != "draft":
        raise ApiError("הסקר כבר נפתח", 409)
    if not any(s["meeting"] == m["id"] for s in world["slots"]):
        raise ApiError("צריך לפחות מועד אחד לפני פתיחה")
    if not any(v["meeting"] == m["id"] for v in world["invitees"]):
        raise ApiError("צריך לפחות מוזמן אחד לפני פתיחה")
    m["status"] = "open"
    m["created"] = now.isoformat(timespec="minutes")
    if not m["deadline"]:
        last = max(world["days"], key=lambda d: int(d["idx"]))
        m["deadline"] = last["date"] + "T12:00"
    write_table("meetings", world["meetings"])


# ── ics export ────────────────────────────────────────────────────────────────

def ics_escape(s):
    return (str(s).replace("\\", "\\\\").replace(";", r"\;")
            .replace(",", r"\,").replace("\n", r"\n"))


def build_ics(mid, now=None):
    now = now_or(now)
    world = read_world()
    m = find_meeting(world["meetings"], mid)
    if m["status"] != "locked" or not m["locked_slot"]:
        raise ApiError("הזימון זמין רק אחרי נעילת מועד", 409)
    slot = next((s for s in world["slots"] if s["id"] == m["locked_slot"]), None)
    if slot is None:
        raise ApiError("המועד הנעול לא נמצא", 409)
    day = next(d for d in world["days"] if int(d["idx"]) == int(slot["day"]))
    ymd = day["date"].replace("-", "")
    st = {r["key"]: r["value"] for r in world["state"]}

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Daily Desk//HE",
        "CALSCALE:GREGORIAN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{mid}@daily-desk.local",
        "DTSTAMP:" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        f"DTSTART;TZID=Asia/Jerusalem:{ymd}T{slot['start'].replace(':', '')}00",
        f"DTEND;TZID=Asia/Jerusalem:{ymd}T{slot['end'].replace(':', '')}00",
        "SUMMARY:" + ics_escape(m["title"]),
        f"ORGANIZER;CN={ics_escape(st.get('manager_name', ''))}:mailto:desk@daily-desk.local",
    ]
    for v in world["invitees"]:
        if v["meeting"] == mid:
            lines.append(f"ATTENDEE;CN={ics_escape(v['name'])};RSVP=FALSE:mailto:{v['token']}@daily-desk.local")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"


ROUTES = {
    "/api/tasks/create": create_task,
    "/api/tasks/update": update_task,
    "/api/tasks/toggle": toggle_task,
    "/api/tasks/defer": defer_task,
    "/api/project/create": create_project,
    "/api/availability": save_availability,
    "/api/meeting/lock": lock_meeting,
    "/api/meeting/reopen": reopen_meeting,
    "/api/meeting/create": create_meeting,
    "/api/meeting/open": open_meeting,
    "/api/meeting/slot/add": add_slot,
    "/api/meeting/invitee/add": add_invitee,
}


# ── http ──────────────────────────────────────────────────────────────────────

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=STATIC, **kw)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            token = (parse_qs(parsed.query).get("t") or [""])[0]
            try:
                with WRITE_LOCK:
                    snap = invitee_snapshot(token) if token else manager_snapshot()
            except ApiError as e:
                return self.send_json({"error": str(e)}, status=e.status)
            return self.send_json(snap)
        if parsed.path == "/api/meeting/ics":
            mid = (parse_qs(parsed.query).get("meeting") or [""])[0]
            try:
                with WRITE_LOCK:
                    blob = build_ics(mid).encode("utf-8")
            except ApiError as e:
                return self.send_json({"error": str(e)}, status=e.status)
            self.send_response(200)
            self.send_header("Content-Type", "text/calendar; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{mid}.ics"')
            self.send_header("Content-Length", str(len(blob)))
            self.end_headers()
            return self.wfile.write(blob)
        if parsed.path == "/invite":
            # The invitee's personal page is the same shell; the script reads
            # the token from the query string.
            self.path = "/index.html" + (("?" + parsed.query) if parsed.query else "")
        return super().do_GET()

    def do_POST(self):
        route = ROUTES.get(self.path.split("?")[0])
        if route is None:
            return self.send_json({"error": "not found"}, status=404)
        try:
            body = self.read_json()
        except ValueError:
            return self.send_json({"error": "bad json"}, status=400)
        try:
            with WRITE_LOCK:
                route(body)
                token = str(body.get("token") or "")
                snap = invitee_snapshot(token) if token else manager_snapshot()
            return self.send_json(snap)
        except ApiError as e:
            return self.send_json({"error": str(e)}, status=e.status)
        except (KeyError, ValueError, TypeError) as e:
            return self.send_json({"error": str(e)}, status=400)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError("expected an object")
        return body

    def send_json(self, payload, status=200):
        blob = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(blob)

    def end_headers(self):
        # The page is one HTML file plus one JS file; never serve them stale.
        if self.path.split("?")[0].endswith((".html", ".js", ".css")) or self.path == "/":
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, fmt, *args):
        if "--quiet" not in os.environ.get("DAILY_DESK_FLAGS", ""):
            super().log_message(fmt, *args)


def main():
    ap = argparse.ArgumentParser(description="Daily Desk server")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--reset", action="store_true", help="rewrite the CSVs from seed.py")
    args = ap.parse_args()

    written = seed_files(force=args.reset)
    if written:
        print("seeded: " + ", ".join(sorted(written)))

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Daily Desk on http://{args.host}:{args.port}  ·  data in {DATA}")
    print("invitee links are listed on the desk, under each poll")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
        server.server_close()


if __name__ == "__main__":
    main()
