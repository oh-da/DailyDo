/* Daily Desk — the manager's dashboard and the invitee's availability page.
   One page, two screens, rendered from the state the Python server keeps in
   app/data/*.csv. Markup and inline styles are the design's, unchanged. */
(() => {
  "use strict";

  // ── presentation constants (the design's own copy and knobs) ────────────────
  const PRI = {
    1: { label: "דחוף", fg: "var(--color-accent-2-700)" },
    2: { label: "היום", fg: "var(--color-neutral-700)" },
    3: { label: "אם יתפנה", fg: "var(--color-neutral-500)" }
  };
  const CHOICES = [
    { v: "yes", label: "מתאים" },
    { v: "maybe", label: "אולי" },
    { v: "no", label: "לא" }
  ];
  const RANK_LABELS = ["הכי טוב לכולם", "חלופה שנייה", "חלופה שלישית"];

  const BRAND = "לוח היום";
  const DATELINE = "יום ראשון, 9 באוגוסט 2026 · יעל ברק · תל אביב";
  const MEETING_TITLE = "סקירת התחזית לרבעון ג׳";
  const MEETING_SUB = "מאת יעל ברק · 45 דקות · שעון ישראל · סמנו כל מועד שמתאים לכם";
  const GROUPING = "פרויקט";   // "פרויקט" | "דחיפות"
  const SHOW_COMPLETED = true;

  // ── state ──────────────────────────────────────────────────────────────────
  let data = null;          // the server's snapshot
  const view = {            // screen-local, never persisted
    screen: "desk",
    day: 0,
    votes: {},
    dialog: null,
    draft: { id: null, title: "", ctx: "", proj: "fc", pri: 2, day: 0 }
  };

  const root = document.getElementById("root");

  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const chip = (on, accent2) => ({
    bg: on ? (accent2 ? "var(--color-accent-2-100)" : "var(--color-accent-100)") : "transparent",
    bd: on ? (accent2 ? "var(--color-accent-2-700)" : "var(--color-accent-700)") : "var(--color-neutral-400)",
    fg: on ? (accent2 ? "var(--color-accent-2-700)" : "var(--color-accent-700)") : "var(--color-neutral-700)"
  });

  // ── server ─────────────────────────────────────────────────────────────────
  async function load() {
    const res = await fetch("/api/state");
    if (!res.ok) throw new Error("state " + res.status);
    data = await res.json();
    view.votes = { ...data.guestVotes };
    render();
  }

  async function send(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    });
    if (!res.ok) throw new Error(path + " " + res.status);
    data = await res.json();
    render();
  }

  const saveAvailability = extra => send("/api/availability", {
    guestName: data.guestName,
    votes: view.votes,
    ...extra
  });

  // ── ranking ────────────────────────────────────────────────────────────────
  // Same arithmetic as the design: a "yes" is worth two, a "maybe" one, and the
  // guest's own answers only count once they have been sent.
  function scored() {
    const answered = data.others + (data.submitted ? 1 : 0);
    return data.slots.map(s => {
      const v = data.submitted ? view.votes[s.id] : null;
      const yes = s.yes + (v === "yes" ? 1 : 0);
      const maybe = s.maybe + (v === "maybe" ? 1 : 0);
      const no = v === "no" ? s.no.concat([data.guestName || "אורח"]) : s.no;
      return { ...s, yes, maybe, no, answered, score: yes * 2 + maybe };
    }).sort((a, b) => b.score - a.score);
  }

  function rankedVals() {
    return scored().slice(0, 3).map((s, i) => {
      const pct = Math.round(((s.yes * 2 + s.maybe) / (s.answered * 2)) * 100);
      const note = s.no.length
        ? "לא מתאים ל" + s.no.join(" ול") + (s.maybe ? " · " + s.maybe + " עדיין בסימן שאלה" : "")
        : (s.maybe ? s.maybe + " בסימן שאלה, אף אחד לא חסום" : "כולם פנויים");
      return {
        rankLabel: RANK_LABELS[i],
        rankFg: i === 0 ? "var(--color-accent-2-700)" : "var(--color-neutral-600)",
        whenDay: s.day,
        whenRange: s.range,
        size: i === 0 ? "30px" : "22px",
        weight: i === 0 ? "700" : "400",
        countLine: s.yes + " מתוך " + s.answered + " מתאים",
        pct: pct + "%",
        barBg: i === 0 ? "var(--color-accent-2)" : "var(--color-accent)",
        note
      };
    });
  }

  // ── rendering ──────────────────────────────────────────────────────────────
  function masthead() {
    const screenName = view.screen === "desk" ? "תצוגת מנהלת" : "תצוגת מוזמן";
    return `
  <div style="border-top:6px solid var(--color-text)"></div>
  <div style="display:flex;align-items:baseline;justify-content:space-between;gap:30px;padding:8px 0">
    <div style="font-size:14px;letter-spacing:0.06em">${esc(DATELINE)}</div>
    <div style="font-size:14px;letter-spacing:0.06em;color:var(--color-neutral-700)">${esc(screenName)}</div>
  </div>
  <div style="border-top:1px solid var(--color-text)"></div>

  <div style="display:flex;align-items:flex-end;justify-content:space-between;gap:30px;flex-wrap:wrap;padding:20px 0 30px">
    <h1 style="margin:0;font-size:60px;line-height:0.95;letter-spacing:-0.01em;font-weight:900">${esc(BRAND)}</h1>
    <div style="display:flex;gap:10px;align-items:center">
      <button class="btn btn-ghost" data-act="screen" data-screen="desk" style="font-weight:${view.screen === "desk" ? "700" : "400"}">לוח היום</button>
      <button class="btn btn-ghost" data-act="screen" data-screen="invite" style="font-weight:${view.screen === "invite" ? "700" : "400"}">עמוד הזמינות</button>
    </div>
  </div>`;
  }

  function dayRail() {
    return data.days.map((dd, i) => {
      const open = data.tasks.filter(t => t.day === i && !t.done).length;
      const meets = data.agenda[i].filter(a => !a.quiet).length;
      const on = view.day === i;
      return `
          <button data-act="day" data-i="${i}" style="background:none;border:none;padding:0 0 6px;cursor:pointer;text-align:right;border-bottom:3px solid ${on ? "var(--color-text)" : "transparent"};color:${on ? "var(--color-text)" : "var(--color-neutral-500)"}">
            <div style="font-size:13px;letter-spacing:0.14em">${esc(dd.kicker)}</div>
            <div style="font-size:26px;line-height:1.2;font-weight:700">${esc(dd.label)}</div>
            <div style="font-size:14px;color:var(--color-neutral-600)">${open} משימות · ${meets} פגישות</div>
          </button>`;
    }).join("");
  }

  function taskRow(t) {
    const boxBg = t.done ? "var(--color-text)" : "transparent";
    const fg = t.done ? "var(--color-neutral-500)" : "var(--color-text)";
    const priFg = t.done ? "var(--color-neutral-400)" : PRI[t.pri].fg;
    return `
                <div style="display:grid;grid-template-columns:22px 1fr auto;gap:15px;align-items:start;padding:12px 0;border-top:1px solid var(--color-divider)">
                  <button data-act="toggle" data-id="${t.id}" aria-label="סמן כבוצע" style="width:20px;height:20px;margin-top:5px;padding:0;border:1px solid var(--color-text);border-radius:var(--radius-sm);cursor:pointer;display:flex;align-items:center;justify-content:center;font-size:13px;line-height:1;background:${boxBg};color:var(--color-bg)">${t.done ? "✓" : ""}</button>
                  <button data-act="open" data-id="${t.id}" style="background:none;border:none;padding:0;text-align:right;cursor:pointer;color:inherit">
                    <div style="font-size:21px;line-height:1.3;text-wrap:pretty;color:${fg};text-decoration:${t.done ? "line-through" : "none"}">${esc(t.title)}</div>
                    <div style="font-size:15px;color:var(--color-neutral-600);margin-top:2px">${esc(t.ctx)}</div>
                  </button>
                  <div style="font-size:13px;letter-spacing:0.08em;margin-top:6px;color:${priFg}">${esc(PRI[t.pri].label)}</div>
                </div>`;
  }

  function taskGroups() {
    const dayTasks = data.tasks
      .filter(t => t.day === view.day)
      .filter(t => SHOW_COMPLETED || !t.done);
    const byPri = (a, b) => a.pri - b.pri || a.id - b.id;

    let groups;
    if (GROUPING === "דחיפות") {
      groups = [1, 2, 3].map(p => {
        const items = dayTasks.filter(t => t.pri === p).sort((a, b) => a.id - b.id);
        return { label: PRI[p].label, meta: items.length + " משימות", items };
      }).filter(g => g.items.length);
    } else {
      groups = data.projects.map(p => {
        const items = dayTasks.filter(t => t.proj === p.id).sort(byPri);
        const open = items.filter(t => !t.done).length;
        return { label: p.label, meta: open ? open + " פתוחות" : "הכול סגור", items };
      }).filter(g => g.items.length);
    }

    return groups.map(g => `
            <div style="margin-top:30px">
              <div style="display:flex;align-items:baseline;justify-content:space-between;gap:15px;margin-bottom:6px">
                <div style="font-size:14px;letter-spacing:0.1em;color:var(--color-accent-700);font-weight:700">${esc(g.label)}</div>
                <div style="font-size:13px;color:var(--color-neutral-500)">${esc(g.meta)}</div>
              </div>${g.items.map(taskRow).join("")}
            </div>`).join("");
  }

  function agendaList() {
    return data.agenda[view.day].map(a => {
      const settled = a.pending && data.locked;
      return `
              <div style="display:grid;grid-template-columns:60px 1fr;gap:15px;align-items:baseline;padding:11px 0;border-top:1px solid var(--color-divider)">
                <div style="font-size:16px;font-variant-numeric:tabular-nums;color:var(--color-neutral-600);direction:ltr;text-align:right">${esc(a.time)}</div>
                <div>
                  <div style="font-size:21px;line-height:1.25;color:${a.quiet ? "var(--color-neutral-500)" : "var(--color-text)"};font-style:${a.pending && !data.locked ? "italic" : "normal"}">${esc(settled ? MEETING_TITLE + " — נקבע" : a.title)}</div>
                  <div style="font-size:15px;color:var(--color-neutral-600);margin-top:2px">${esc(settled ? "אושר · כל המשתתפים פנויים" : a.who)}</div>
                </div>
              </div>`;
    }).join("");
  }

  function rankedList(indent) {
    const pad = " ".repeat(indent);
    return rankedVals().map(r => `
${pad}<div style="padding-top:12px;border-top:1px solid var(--color-divider)">
${pad}  <div style="display:flex;align-items:baseline;justify-content:space-between;gap:15px">
${pad}    <div style="font-size:13px;letter-spacing:0.14em;color:${r.rankFg};font-weight:700">${esc(r.rankLabel)}</div>
${pad}    <div style="font-size:14px;color:var(--color-neutral-600)">${esc(r.countLine)}</div>
${pad}  </div>
${pad}  <div style="font-size:${r.size};line-height:1.2;margin-top:4px;font-weight:${r.weight}">${esc(r.whenDay)} <span dir="ltr" style="unicode-bidi:isolate;font-variant-numeric:tabular-nums">${esc(r.whenRange)}</span></div>
${pad}  <div style="height:6px;background:var(--color-neutral-200);margin-top:8px">
${pad}    <div style="height:6px;width:${r.pct};background:${r.barBg}"></div>
${pad}  </div>
${pad}  <div style="font-size:15px;color:var(--color-neutral-700);margin-top:6px">${esc(r.note)}</div>
${pad}</div>`).join("");
  }

  function desk() {
    const dayTasks = data.tasks.filter(t => t.day === view.day);
    const doneLine = dayTasks.filter(t => t.done).length + " מתוך " + dayTasks.length + " הושלמו";
    const repliedTag = (data.others + (data.submitted ? 1 : 0)) + " מתוך " + data.invited + " השיבו";
    const pollStatus = data.locked
      ? "המועד ננעל ונשלחו זימונים"
      : "הקישור נשלח אתמול ב-16:40 · נסגר ביום שלישי בצהריים";

    return `
    <div>
      <div style="display:flex;gap:30px;align-items:baseline;flex-wrap:wrap;padding-bottom:20px">${dayRail()}
      </div>

      <div style="display:grid;grid-template-columns:1.1fr 1fr;gap:60px;align-items:start">

        <div>
          <div style="display:flex;align-items:baseline;justify-content:space-between;gap:20px">
            <h2 style="margin:0;font-size:15px;letter-spacing:0.16em">המשימות</h2>
            <span style="font-size:14px;color:var(--color-neutral-700)">${esc(doneLine)}</span>
          </div>
${taskGroups()}
          <div style="margin-top:30px;display:flex;gap:10px;align-items:center">
            <button class="btn btn-secondary" data-act="add">הוספת משימה ליום זה</button>
          </div>
        </div>

        <div>
          <h2 style="margin:0;font-size:15px;letter-spacing:0.16em">סדר היום</h2>
          <div style="margin-top:15px">${agendaList()}
          </div>

          <h2 style="margin:50px 0 0;font-size:15px;letter-spacing:0.16em">תיאום מול הצוות</h2>

          <div style="margin-top:15px;padding-top:15px;border-top:1px solid var(--color-divider)">
            <div style="display:flex;align-items:baseline;justify-content:space-between;gap:15px">
              <div style="font-size:26px;font-weight:700">${esc(MEETING_TITLE)}</div>
              <span class="tag tag-accent">${esc(repliedTag)}</span>
            </div>
            <div style="font-size:15px;color:var(--color-neutral-700);margin-top:4px">${esc(pollStatus)}</div>

            <div style="margin-top:20px;display:flex;flex-direction:column;gap:15px">${rankedList(14)}
            </div>

            <div style="display:flex;gap:10px;margin-top:20px;flex-wrap:wrap">
              <button class="btn btn-primary" data-act="lock">${data.locked ? "המועד ננעל ✓" : "לנעול את המועד המוביל"}</button>
              <button class="btn btn-ghost" data-act="screen" data-screen="invite">לצפייה בקישור ששלחתי</button>
            </div>
          </div>

          <div style="margin-top:30px;padding-top:15px;border-top:1px solid var(--color-divider)">
            <div style="display:flex;align-items:baseline;justify-content:space-between;gap:15px">
              <div style="font-size:22px">סיור באולם הכנס</div>
              <span class="tag tag-neutral">טיוטה</span>
            </div>
            <div style="font-size:15px;color:var(--color-neutral-700);margin-top:4px">טרם נשלח · 6 מוזמנים, לא נבחרו מועדים</div>
          </div>
        </div>
      </div>
    </div>`;
  }

  function invite() {
    const slots = data.slots.map(s => `
            <div style="display:grid;grid-template-columns:1fr auto;gap:20px;align-items:center;padding:16px 0;border-top:1px solid var(--color-divider)">
              <div>
                <div style="font-size:23px;line-height:1.2">${esc(s.day)} <span dir="ltr" style="unicode-bidi:isolate;font-variant-numeric:tabular-nums">${esc(s.range)}</span></div>
                <div style="font-size:15px;color:var(--color-neutral-600);margin-top:2px">${esc(s.no.length
                  ? "כבר ענו: " + s.yes + " מתאים · חסומים: " + s.no.join(", ")
                  : "כבר ענו: " + s.yes + " מתאים" + (s.maybe ? " · " + s.maybe + " אולי" : ""))}</div>
              </div>
              <div style="display:flex;gap:8px">${CHOICES.map(c => {
                const st = chip(view.votes[s.id] === c.v, c.v === "no");
                return `
                <button data-act="vote" data-slot="${esc(s.id)}" data-v="${c.v}" style="cursor:pointer;padding:8px 16px;font-size:16px;border-radius:var(--radius-md);border:1px solid ${st.bd};background:${st.bg};color:${st.fg}">${esc(c.label)}</button>`;
              }).join("")}
              </div>
            </div>`).join("");

    return `
    <div style="display:grid;grid-template-columns:1.2fr 0.8fr;gap:60px;align-items:start">
      <div style="max-width:620px">
        <div style="font-size:14px;letter-spacing:0.14em;color:var(--color-accent-2-700);font-weight:700">הזמנה לתיאום</div>
        <h2 style="margin:8px 0 0;font-size:44px;line-height:1.05;font-weight:900">${esc(MEETING_TITLE)}</h2>
        <div style="font-size:18px;color:var(--color-neutral-700);margin-top:10px">${esc(MEETING_SUB)}</div>

        <div style="margin-top:40px">${slots}
        </div>

        <div style="margin-top:35px;display:flex;gap:15px;align-items:flex-end;flex-wrap:wrap">
          <div class="field" style="flex:1;min-width:240px">
            <label for="nm">השם שלכם</label>
            <input class="input" id="nm" value="${esc(data.guestName)}">
          </div>
          <button class="btn btn-primary" data-act="submit">${data.submitted ? "עדכון התשובה" : "שליחת הזמינות"}</button>
        </div>
${data.submitted ? `
        <div style="margin-top:25px;font-size:18px;color:var(--color-accent-2-700)">התשובה נקלטה. יעל תראה את השינוי בדירוג מיד.</div>` : ""}
      </div>

      <div>
        <h3 style="margin:0;font-size:15px;letter-spacing:0.16em">המועד המוביל כרגע</h3>
        <div style="margin-top:15px;display:flex;flex-direction:column;gap:15px">${rankedList(10)}
        </div>
        <div style="margin-top:30px;font-size:15px;color:var(--color-neutral-600);text-wrap:pretty">הדירוג מתעדכן עם כל תשובה. אין צורך בחשבון — הקישור פתוח עד יום שלישי בצהריים.</div>
      </div>
    </div>`;
  }

  function chipRow(act, options) {
    return options.map(o => `
                <button data-act="${act}" data-v="${esc(o.v)}" style="cursor:pointer;padding:7px 14px;font-size:15px;border-radius:var(--radius-md);border:1px solid ${o.bd};background:${o.bg};color:${o.fg}">${esc(o.label)}</button>`).join("");
  }

  function dialog() {
    const d = view.draft;
    const isTask = view.dialog === "task";
    const projectOpts = data.projects.map(p => ({ v: p.id, label: p.label, ...chip(d.proj === p.id) }));
    const priOpts = [1, 2, 3].map(p => ({ v: p, label: PRI[p].label, ...chip(d.pri === p, p === 1) }));
    const dayOpts = data.days.map((dd, i) => ({ v: i, label: dd.kicker, ...chip(d.day === i) }));

    return `
    <div class="dialog-backdrop" style="position:fixed;inset:0;display:flex;align-items:flex-start;justify-content:center;z-index:50;padding:30px;overflow:auto" data-act="close">
      <div class="dialog" dir="rtl" style="width:min(560px,92vw);text-align:right;padding:30px;max-height:calc(100vh - 60px);overflow:auto;margin:auto">
        <div style="font-size:13px;letter-spacing:0.14em;color:var(--color-accent-700);font-weight:700">${isTask ? "עריכת משימה" : "משימה חדשה"}</div>
        <h3 class="dialog-title" style="margin:6px 0 0;font-size:30px;font-weight:900">${isTask ? "פרטי המשימה" : "מה עוד צריך לקרות היום?"}</h3>

        <div class="dialog-body" style="margin-top:20px">
          <div class="field">
            <label for="tt">מה צריך לקרות</label>
            <input class="input" id="tt" value="${esc(d.title)}">
          </div>

          <div class="field" style="margin-top:20px">
            <label for="tc">הערה / הקשר</label>
            <input class="input" id="tc" value="${esc(d.ctx)}">
          </div>

          <div style="margin-top:20px">
            <div style="font-size:13px;letter-spacing:0.12em;margin-bottom:8px">פרויקט</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">${chipRow("draft-proj", projectOpts)}
            </div>
          </div>

          <div style="margin-top:20px">
            <div style="font-size:13px;letter-spacing:0.12em;margin-bottom:8px">דחיפות</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">${chipRow("draft-pri", priOpts)}
            </div>
          </div>

          <div style="margin-top:20px">
            <div style="font-size:13px;letter-spacing:0.12em;margin-bottom:8px">יום</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">${chipRow("draft-day", dayOpts)}
            </div>
          </div>
        </div>

        <div class="dialog-actions" style="display:flex;gap:10px;margin-top:30px;justify-content:flex-start">
          <button class="btn btn-primary" data-act="save">${isTask ? "שמירה" : "הוספה ליום"}</button>
          <button class="btn btn-ghost" data-act="close">ביטול</button>${isTask ? `
          <button class="btn btn-ghost" data-act="defer" style="color:var(--color-accent-2-700)">דחיית המשימה למחר</button>` : ""}
        </div>
      </div>
    </div>`;
  }

  function render() {
    if (!data) return;
    // Full re-render, so put the caret back where the typist left it.
    const active = document.activeElement;
    const memo = active && active.id && root.contains(active)
      ? { id: active.id, start: active.selectionStart, end: active.selectionEnd }
      : null;

    root.innerHTML = `
<div dir="rtl" lang="he" style="min-height:100vh;background:var(--color-bg);color:var(--color-text);font-family:'Frank Ruhl Libre',var(--font-body);padding:40px 40px 80px">
<div style="max-width:1200px;margin:0 auto">
${masthead()}
${view.screen === "desk" ? desk() : invite()}
${view.dialog ? dialog() : ""}
</div>
</div>`;

    if (memo) {
      const el = document.getElementById(memo.id);
      if (el) {
        el.focus();
        try { el.setSelectionRange(memo.start, memo.end); } catch (_) { /* not a text input */ }
      }
    }
  }

  // ── interaction ────────────────────────────────────────────────────────────
  const setDraft = patch => { Object.assign(view.draft, patch); render(); };

  root.addEventListener("click", e => {
    const el = e.target.closest("[data-act]");
    if (!el) return;
    const act = el.dataset.act;

    // The backdrop closes; a click that started inside the dialog does not.
    if (act === "close" && el.classList.contains("dialog-backdrop") && e.target !== el) return;

    switch (act) {
      case "screen":
        view.screen = el.dataset.screen;
        return render();
      case "day":
        view.day = Number(el.dataset.i);
        return render();
      case "toggle":
        return send("/api/tasks/toggle", { id: Number(el.dataset.id) });
      case "open": {
        const t = data.tasks.find(x => x.id === Number(el.dataset.id));
        if (!t) return;
        view.dialog = "task";
        view.draft = { id: t.id, title: t.title, ctx: t.ctx, proj: t.proj, pri: t.pri, day: t.day };
        return render();
      }
      case "add":
        view.dialog = "add";
        view.draft = { id: null, title: "", ctx: "", proj: data.projects[0].id, pri: 2, day: view.day };
        return render();
      case "close":
        view.dialog = null;
        return render();
      case "draft-proj":
        return setDraft({ proj: el.dataset.v });
      case "draft-pri":
        return setDraft({ pri: Number(el.dataset.v) });
      case "draft-day":
        return setDraft({ day: Number(el.dataset.v) });
      case "save": {
        const d = view.draft;
        view.dialog = null;
        if (!d.title.trim()) return render();
        const body = { title: d.title, ctx: d.ctx, proj: d.proj, pri: d.pri, day: d.day };
        return d.id
          ? send("/api/tasks/update", { id: d.id, ...body })
          : send("/api/tasks/create", body);
      }
      case "defer": {
        const id = view.draft.id;
        view.dialog = null;
        return id ? send("/api/tasks/defer", { id }) : render();
      }
      case "lock":
        return send("/api/meeting/lock", {});
      case "vote": {
        view.votes[el.dataset.slot] = el.dataset.v;
        // Before sending, answers are just a selection; after, every change is
        // an update the manager sees straight away.
        return data.submitted ? saveAvailability({}) : render();
      }
      case "submit":
        return saveAvailability({ submitted: true });
    }
  });

  root.addEventListener("input", e => {
    const id = e.target.id;
    if (id === "tt") view.draft.title = e.target.value;
    else if (id === "tc") view.draft.ctx = e.target.value;
    else if (id === "nm") { data.guestName = e.target.value; render(); }
  });

  load().catch(err => {
    root.innerHTML = `<div dir="rtl" lang="he" style="padding:40px;font-size:18px">לא הצלחתי לטעון את הנתונים מהשרת. ${esc(err.message)}</div>`;
  });
})();
