#!/usr/bin/env python3
"""Daily Desk — static file server plus a small JSON API backed by CSV files.

Standard library only. Run with:

    python3 app/server.py            # http://localhost:8000
    python3 app/server.py --port 9000
    python3 app/server.py --reset    # rewrite the CSVs from seed.py, then serve

Every piece of mutable data lives in app/data/*.csv and is read and rewritten
per request, so the files stay the source of truth and can be edited by hand
between requests.
"""

import argparse
import csv
import json
import os
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

import seed

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
STATIC = os.path.join(BASE, "static")

# The person looking at the availability page. Stored under a stable key so
# renaming yourself does not orphan the answers already given.
GUEST = "__guest__"

WRITE_LOCK = threading.Lock()

TABLES = {
    "projects": ["id", "label"],
    "days": ["idx", "kicker", "label"],
    "tasks": ["id", "day", "proj", "pri", "title", "ctx", "done"],
    "agenda": ["day", "time", "title", "who", "quiet", "pending"],
    "slots": ["id", "day", "range"],
    "responses": ["respondent", "slot", "choice"],
    "state": ["key", "value"],
}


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


def seed_files(force=False):
    os.makedirs(DATA, exist_ok=True)
    written = []
    def put(table, rows):
        if force or not os.path.exists(path_for(table)):
            write_table(table, rows)
            written.append(table)

    put("projects", seed.PROJECTS)
    put("days", seed.DAYS)
    put("tasks", seed.TASKS)
    put("agenda", seed.AGENDA)
    put("slots", seed.SLOTS)
    put("responses", [{"respondent": r, "slot": s, "choice": c} for r, s, c in seed.RESPONSES])
    put("state", [{"key": k, "value": v} for k, v in seed.STATE.items()])
    return written


# ── reading the world ─────────────────────────────────────────────────────────

def read_state():
    return {r["key"]: r["value"] for r in read_table("state")}


def write_state(patch):
    st = read_state()
    st.update({k: to_cell(v) for k, v in patch.items()})
    write_table("state", [{"key": k, "value": v} for k, v in st.items()])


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


def snapshot():
    """Everything the page needs, in one shot."""
    st = read_state()
    responses = read_table("responses")
    slots = read_table("slots")

    # Answers from everyone other than the guest, aggregated per slot. Blocked
    # names keep the row order of responses.csv so the sentence reads the same
    # way every time.
    tally = {s["id"]: {"yes": 0, "maybe": 0, "no": []} for s in slots}
    others = []
    guest_votes = {}
    for r in responses:
        if r["respondent"] == GUEST:
            guest_votes[r["slot"]] = r["choice"]
            continue
        if r["respondent"] not in others:
            others.append(r["respondent"])
        t = tally.get(r["slot"])
        if t is None:
            continue
        if r["choice"] == "no":
            t["no"].append(r["respondent"])
        elif r["choice"] in ("yes", "maybe"):
            t[r["choice"]] += 1

    return {
        "projects": read_table("projects"),
        "days": sorted(read_table("days"), key=lambda d: int(d["idx"])),
        "agenda": [
            [
                {"time": a["time"], "title": a["title"], "who": a["who"],
                 "quiet": as_bool(a["quiet"]), "pending": as_bool(a["pending"])}
                for a in read_table("agenda") if int(a["day"]) == i
            ]
            for i in range(3)
        ],
        "slots": [
            {"id": s["id"], "day": s["day"], "range": s["range"], **tally[s["id"]]}
            for s in slots
        ],
        "tasks": read_tasks(),
        "guestVotes": guest_votes,
        "guestName": st.get("guest_name", ""),
        "submitted": as_bool(st.get("submitted", "false")),
        "locked": as_bool(st.get("locked", "false")),
        "others": len(others),
        "invited": len(others) + 1,
    }


# ── mutations ─────────────────────────────────────────────────────────────────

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


def create_task(body):
    tasks = read_tasks()
    patch = coerce_task_patch(body)
    if not patch.get("title", "").strip():
        return
    task = {
        "id": max([t["id"] for t in tasks], default=0) + 1,
        "day": patch.get("day", 0),
        "proj": patch.get("proj", "fc"),
        "pri": patch.get("pri", 2),
        "title": patch["title"],
        "ctx": patch.get("ctx", ""),
        "done": False,
    }
    write_tasks(tasks + [task])


def update_task(body):
    task_id = int(body["id"])
    patch = coerce_task_patch(body)
    tasks = read_tasks()
    for t in tasks:
        if t["id"] == task_id:
            t.update(patch)
    write_tasks(tasks)


def toggle_task(body):
    task_id = int(body["id"])
    tasks = read_tasks()
    for t in tasks:
        if t["id"] == task_id:
            t["done"] = not t["done"]
    write_tasks(tasks)


def defer_task(body):
    task_id = int(body["id"])
    tasks = read_tasks()
    for t in tasks:
        if t["id"] == task_id:
            t["day"] = min(2, t["day"] + 1)
    write_tasks(tasks)


def save_availability(body):
    votes = body.get("votes") or {}
    rows = [r for r in read_table("responses") if r["respondent"] != GUEST]
    valid = {s["id"] for s in read_table("slots")}
    # Guest rows go last, so the guest reads last in the blocked-names line.
    for slot, choice in votes.items():
        if slot in valid and choice in ("yes", "maybe", "no"):
            rows.append({"respondent": GUEST, "slot": slot, "choice": choice})
    write_table("responses", rows)

    patch = {}
    if "guestName" in body:
        patch["guest_name"] = str(body["guestName"])
    if body.get("submitted"):
        patch["submitted"] = True
    if patch:
        write_state(patch)


def lock_meeting(_body):
    write_state({"locked": True})


ROUTES = {
    "/api/tasks/create": create_task,
    "/api/tasks/update": update_task,
    "/api/tasks/toggle": toggle_task,
    "/api/tasks/defer": defer_task,
    "/api/availability": save_availability,
    "/api/meeting/lock": lock_meeting,
}


# ── http ──────────────────────────────────────────────────────────────────────

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=STATIC, **kw)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/state":
            with WRITE_LOCK:
                return self.send_json(snapshot())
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
                return self.send_json(snapshot())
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
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
        server.server_close()


if __name__ == "__main__":
    main()
