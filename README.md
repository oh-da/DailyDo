# Daily Desk / לוח היום

A manager's daily dashboard in Hebrew (RTL): today plus the next two days, tasks
grouped by project and priority-ordered inside each group, the day's agenda, and
a scheduling panel that coordinates meetings — invitees answer on personal
links, the answers rank the proposed slots best-for-everyone first, and locking
the winner writes it into the agenda and produces a calendar invite.

Two roles, told apart by URL:

- **לוח היום** (`/`) — the manager's desk. Three-day rail, task list with a
  detail / quick-add dialog, agenda, and one card per meeting poll: the ranked
  slots, who answered and who is still pending, each invitee's personal link,
  and the lock / reopen / ICS actions. Draft polls are edited right on the
  card (add slots, add invitees, open the poll) and new polls are created with
  the "פגישה חדשה" dialog.
- **עמוד הזמינות** (`/invite?t=<token>`) — what one invitee sees, scoped by
  their personal token. מתאים / אולי / לא per slot, with the ranking updating
  as answers come in. The invitee snapshot carries none of the manager's data —
  no tasks, no agenda, no other invitees' links, no calendar-conflict notes.

Plain HTML/CSS/JS in the browser, a standard-library Python server behind it,
and CSV files as the store. The dates are real: day 0 is generated as today, so
the poll deadline is enforceable and the ICS export carries true timestamps.

## Run it

```bash
python3 app/server.py            # http://127.0.0.1:8000
python3 app/server.py --port 9000
python3 app/server.py --reset    # rewrite the CSVs from app/seed.py, then serve
```

No dependencies, no build step — Python 3.8+ and a browser.

```bash
python3 app/tests.py             # the test suite (stdlib unittest)
```

## How it fits together

```
app/
  server.py          static files + JSON API; all scheduling arithmetic lives here
  seed.py            the starting content (the design's data, on real dates)
  tests.py           tally, ranking, lifecycle, scoping, and ICS tests
  data/*.csv         the store — created on first run, safe to edit by hand
  static/
    index.html       the shell: fonts, the design system, one script
    app.js           both screens; rendering and interaction only, no arithmetic
    broadsheet.css   the Broadsheet design system, copied from the handoff
```

`data/` is written on first run and is not tracked in git; delete a file (or run
with `--reset`) to get the seeded content back. A table whose header no longer
matches the schema is reseeded automatically on startup. The CSVs are the source
of truth and are re-read on every request, so editing one by hand and reloading
the page shows the change.

| File | What's in it |
| --- | --- |
| `tasks.csv` | `id,day,proj,pri,title,ctx,done` — the to-do list |
| `meetings.csv` | one row per poll: title, status (`draft/open/locked`), duration, created, deadline, the locked slot |
| `slots.csv` | proposed times as data: `id,meeting,day,start,end` |
| `invitees.csv` | `token,meeting,name,submitted` — the token is the invitee's personal link |
| `responses.csv` | `token,slot,choice` — one row per answer |
| `agenda.csv` | `day,time,dur,title,who,quiet,pending,meeting` — durations make conflict checks possible |
| `projects.csv`, `days.csv`, `state.csv` | reference content (days carry real ISO dates) |

### API

All POST responses are a full state snapshot — manager-scoped, or invitee-scoped
when the body carries a `token` — so the page never has to guess what changed.
Both screens also poll `GET /api/state` every few seconds, which is how answers
from other browsers show up live.

| | |
| --- | --- |
| `GET /api/state` | the manager's world: tasks, agenda, and every poll's board |
| `GET /api/state?t=<token>` | one invitee's scoped view |
| `POST /api/tasks/create` | `{title, ctx, proj, pri, day}` |
| `POST /api/tasks/update` | `{id, ...fields}` |
| `POST /api/tasks/toggle` | `{id}` — done / not done |
| `POST /api/tasks/defer` | `{id}` — push to the next day |
| `POST /api/project/create` | `{label}` — a new project; also available inline in the task dialog |
| `POST /api/availability` | `{token, votes, name, submitted}` — rejected once the poll is locked or past its deadline |
| `POST /api/meeting/create` | `{title, duration}` — a new draft poll |
| `POST /api/meeting/slot/add` | `{meeting, day, start}` — end time comes from the duration |
| `POST /api/meeting/invitee/add` | `{meeting, name}` — mints the personal token |
| `POST /api/meeting/open` | `{meeting}` — draft → open; stamps created, defaults the deadline |
| `POST /api/meeting/lock` | `{meeting}` — records the winning slot and writes it into the agenda |
| `POST /api/meeting/reopen` | `{meeting}` — undoes a lock, restores the agenda placeholder |
| `GET /api/meeting/ics?meeting=<id>` | the calendar invite (.ics) for a locked poll |

### Ranking

Only sent answers count — an invitee's selections are local until they submit,
and after that every change updates the ranking immediately. A `מתאים` counts
two, an `אולי` counts one, a `לא` counts nothing. Per slot, the bar is the score
against a perfect one **from the people who answered that slot** — someone who
skipped a slot doesn't drag it down, they're just not in its denominator.
Duplicate answers collapse (the last one wins) and rows pointing at unknown
invitees or slots are ignored. Ties break toward fewer blocked people, then more
firm yeses, then the earlier time. Slots that overlap a non-quiet item on the
manager's own agenda are flagged on the desk (only there — an invitee never sees
the manager's calendar).

### Poll lifecycle

`draft` (edit slots and invitees, links inactive) → `open` (stamps the send
time, deadline defaults to the last visible day at noon) → votes close by
themselves at the deadline (`closed`) — or the manager locks a slot at any
point after the first answer. **Locking** picks the top-ranked slot on the
server, records it, replaces the poll's agenda placeholder with the confirmed
meeting on the winning day, and makes the ICS invite downloadable. **Reopen**
undoes all of that (extending the deadline if it already passed).

### Honest scope

This is still a design-fidelity demo, and two seams are deliberate: "sending"
invitations means sharing the per-invitee links and downloading the ICS file —
nothing is emailed; and the manager's desk has no login — invitee links are
data-scoped server-side, but anyone who can reach the server itself can open
`/`. A real deployment would put authentication in front of the desk.

## Where this came from

Designed in [Claude Design](https://claude.ai/design); the handoff bundle is
kept alongside the implementation:

- `project/Daily Desk.dc.html` — the prototype this was built from
- `project/_ds/broadsheet-*/` — the Broadsheet design system it consumes
- `chats/` — the design conversation
- `HANDOFF.md` — the original bundle README

The markup and inline styles in `app/static/app.js` are the prototype's,
carried over as-is where the feature survived, so the running app matches the
design pixel for pixel. The prototype's two configurable knobs — grouping
(project vs. urgency) and whether completed tasks show — are constants at the
top of `app.js`.
