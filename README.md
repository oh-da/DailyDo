# Daily Desk / לוח היום

A manager's daily dashboard in Hebrew (RTL): today plus the next two days, tasks
grouped by project and priority-ordered inside each group, the day's agenda, and
a scheduling panel that ranks up to three meeting slots — best-for-everyone on
top — from the answers invitees give on a shared availability page.

Two screens, one page:

- **לוח היום** — the manager's desk. Three-day rail, task list with a detail /
  quick-add dialog, agenda, and the ranked slots with "lock in the top slot".
- **עמוד הזמינות** — what an invitee sees. מתאים / אולי / לא per slot, with the
  ranking updating live as answers come in.

Plain HTML/CSS/JS in the browser, a standard-library Python server behind it,
and CSV files as the store.

## Run it

```bash
python3 app/server.py            # http://127.0.0.1:8000
python3 app/server.py --port 9000
python3 app/server.py --reset    # rewrite the CSVs from app/seed.py, then serve
```

No dependencies, no build step — Python 3.8+ and a browser.

## How it fits together

```
app/
  server.py          static files + JSON API; rewrites the CSVs per request
  seed.py            the starting content (the design's own data)
  data/*.csv         the store — created on first run, safe to edit by hand
  static/
    index.html       the shell: fonts, the design system, one script
    app.js           both screens, all interaction, ranking arithmetic
    broadsheet.css   the Broadsheet design system, copied from the handoff
```

`data/` is written on first run and is not tracked in git; delete a file (or run
with `--reset`) to get the seeded content back. The CSVs are the source of truth
and are re-read on every request, so editing one by hand and reloading the page
shows the change.

| File | What's in it |
| --- | --- |
| `tasks.csv` | `id,day,proj,pri,title,ctx,done` — the to-do list |
| `responses.csv` | `respondent,slot,choice` — one row per answer; the guest's rows are keyed `__guest__` |
| `slots.csv` | the proposed meeting times |
| `state.csv` | `locked`, `submitted`, `guest_name` |
| `projects.csv`, `days.csv`, `agenda.csv` | the reference content the two screens display |

### API

All responses are the full state snapshot, so the page never has to guess what
changed.

| | |
| --- | --- |
| `GET /api/state` | everything both screens need |
| `POST /api/tasks/create` | `{title, ctx, proj, pri, day}` |
| `POST /api/tasks/update` | `{id, ...fields}` |
| `POST /api/tasks/toggle` | `{id}` — done / not done |
| `POST /api/tasks/defer` | `{id}` — push to the next day |
| `POST /api/availability` | `{guestName, votes, submitted}` |
| `POST /api/meeting/lock` | fixes the top-ranked slot into the agenda |

### Ranking

A `מתאים` counts two, an `אולי` counts one, a `לא` counts nothing; slots sort by
that score and the top three are shown. The bar is the score against a perfect
one, and the line underneath names whoever is blocked. Answers from the
availability page only count once they have been sent — before that they are
just a selection on screen.

## Where this came from

Designed in [Claude Design](https://claude.ai/design); the handoff bundle is
kept alongside the implementation:

- `project/Daily Desk.dc.html` — the prototype this was built from
- `project/_ds/broadsheet-*/` — the Broadsheet design system it consumes
- `chats/` — the design conversation
- `HANDOFF.md` — the original bundle README

The markup and inline styles in `app/static/app.js` are the prototype's,
carried over as-is, so the running app matches the design pixel for pixel. The
prototype's two configurable knobs — grouping (project vs. urgency) and whether
completed tasks show — are constants at the top of `app.js`.
