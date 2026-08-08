/* Daily Desk — the manager's dashboard and the invitee's availability page.
   One page, two roles: / is the desk, /invite?t=<token> is one invitee's
   personal page and gets an invitee-scoped snapshot from the server. All the
   scheduling arithmetic lives on the server; this file only renders it.
   Markup and inline styles are the design's, unchanged where possible. */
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
  const DURATIONS = [30, 45, 60];

  const BRAND = "לוח היום";
  const GROUPING = "פרויקט";   // "פרויקט" | "דחיפות"
  const SHOW_COMPLETED = true;
  const POLL_MS = 3000;

  // An invitee link carries its token in the query string; no token = desk.
  const TOKEN = new URLSearchParams(location.search).get("t") || "";

  // ── state ──────────────────────────────────────────────────────────────────
  let data = null;          // the server's snapshot
  let lastRaw = "";         // serialized snapshot, to skip no-op re-renders
  const view = {            // screen-local, never persisted
    day: 0,
    votes: {},              // the invitee's selections (may be ahead of the server)
    votesReady: false,
    name: "",
    nameReady: false,
    dialog: null,           // "task" | "add" | "meet"
    draft: { id: null, title: "", ctx: "", proj: "fc", pri: 2, day: 0 },
    projDraft: null,        // null = collapsed; a string = the new project's name being typed
    meetDraft: { title: "", duration: 45 },
    mdraft: {},             // per-draft-meeting inputs: {mid: {day, time, invitee}}
    flash: ""
  };

  const root = document.getElementById("root");

  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const chip = (on, accent2) => ({
    bg: on ? (accent2 ? "var(--color-accent-2-100)" : "var(--color-accent-100)") : "transparent",
    bd: on ? (accent2 ? "var(--color-accent-2-700)" : "var(--color-accent-700)") : "var(--color-neutral-400)",
    fg: on ? (accent2 ? "var(--color-accent-2-700)" : "var(--color-accent-700)") : "var(--color-neutral-700)"
  });

  const mdraft = mid => (view.mdraft[mid] || (view.mdraft[mid] = { day: 0, time: "", invitee: "" }));

  // ── server ─────────────────────────────────────────────────────────────────
  const stateUrl = () => "/api/state" + (TOKEN ? "?t=" + encodeURIComponent(TOKEN) : "");

  function adopt(body) {
    data = body;
    lastRaw = JSON.stringify(body);
    // The invitee's local selections survive refreshes; the server's saved
    // votes seed them only once, on first load.
    if (data.role === "invitee") {
      if (!view.votesReady) { view.votes = { ...data.me.votes }; view.votesReady = true; }
      if (!view.nameReady) { view.name = data.me.name; view.nameReady = true; }
    }
  }

  async function load() {
    const res = await fetch(stateUrl());
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.error || ("state " + res.status));
    adopt(body);
    render();
  }

  async function send(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    });
    const payload = await res.json().catch(() => ({}));
    if (!res.ok) {
      view.flash = payload.error || (path + " " + res.status);
      return render();
    }
    view.flash = "";
    adopt(payload);
    render();
  }

  const saveAvailability = extra => send("/api/availability", {
    token: TOKEN,
    name: view.name,
    votes: view.votes,
    ...extra
  });

  // Answers arrive from other browsers too, so keep the snapshot fresh.
  async function poll() {
    if (document.hidden || view.dialog) return;
    try {
      const res = await fetch(stateUrl());
      if (!res.ok) return;
      const body = await res.json();
      const raw = JSON.stringify(body);
      if (raw === lastRaw) return;
      data = body;
      lastRaw = raw;
      render();
    } catch (_) { /* transient; the next tick retries */ }
  }
  setInterval(poll, POLL_MS);

  // ── rendering ──────────────────────────────────────────────────────────────
  function masthead() {
    const invitee = data.role === "invitee";
    const preview = invitee ? null : previewLink();
    return `
  <div style="border-top:6px solid var(--color-text)"></div>
  <div style="display:flex;align-items:baseline;justify-content:space-between;gap:30px;padding:8px 0">
    <div style="font-size:14px;letter-spacing:0.06em">${esc(data.dateline)}</div>
    <div style="font-size:14px;letter-spacing:0.06em;color:var(--color-neutral-700)">${invitee ? "תצוגת מוזמן" : "תצוגת מנהלת"}</div>
  </div>
  <div style="border-top:1px solid var(--color-text)"></div>

  <div style="display:flex;align-items:flex-end;justify-content:space-between;gap:30px;flex-wrap:wrap;padding:20px 0 30px">
    <h1 style="margin:0;font-size:60px;line-height:0.95;letter-spacing:-0.01em;font-weight:900">${esc(BRAND)}</h1>${invitee ? "" : `
    <div style="display:flex;gap:10px;align-items:center">
      <button class="btn btn-ghost" style="font-weight:700">לוח היום</button>${preview ? `
      <a class="btn btn-ghost" href="${esc(preview)}">עמוד הזמינות</a>` : ""}
    </div>`}
  </div>${view.flash ? `
  <div style="margin:0 0 20px;padding:10px 16px;border:1px solid var(--color-accent-2-700);background:var(--color-accent-2-100);color:var(--color-accent-2-700);font-size:16px">${esc(view.flash)}</div>` : ""}`;
  }

  function previewLink() {
    const mt = (data.meetings || []).find(m => m.status !== "draft");
    if (!mt || !mt.invitees.length) return null;
    const inv = mt.invitees.find(v => !v.submitted) || mt.invitees[0];
    return inv.link;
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
    return data.agenda[view.day].map(a => `
              <div style="display:grid;grid-template-columns:60px 1fr;gap:15px;align-items:baseline;padding:11px 0;border-top:1px solid var(--color-divider)">
                <div style="font-size:16px;font-variant-numeric:tabular-nums;color:var(--color-neutral-600);direction:ltr;text-align:right">${esc(a.time)}</div>
                <div>
                  <div style="font-size:21px;line-height:1.25;color:${a.quiet ? "var(--color-neutral-500)" : "var(--color-text)"};font-style:${a.pending ? "italic" : "normal"}">${esc(a.title)}</div>
                  <div style="font-size:15px;color:var(--color-neutral-600);margin-top:2px">${esc(a.who)}</div>
                </div>
              </div>`).join("");
  }

  // mt is any object with {slots, ranked}: a desk meeting or the invitee snapshot.
  function rankedVals(mt) {
    const byId = {};
    mt.slots.forEach(s => { byId[s.id] = s; });
    return mt.ranked.slice(0, 3).map(id => byId[id]).filter(Boolean).map((s, i) => ({
      rankLabel: RANK_LABELS[i],
      rankFg: i === 0 ? "var(--color-accent-2-700)" : "var(--color-neutral-600)",
      whenDay: s.dayLabel,
      whenRange: s.range,
      size: i === 0 ? "30px" : "22px",
      weight: i === 0 ? "700" : "400",
      countLine: s.countLine,
      pct: s.pct + "%",
      barBg: i === 0 ? "var(--color-accent-2)" : "var(--color-accent)",
      note: s.note,
      noteFg: s.conflict ? "var(--color-accent-2-700)" : "var(--color-neutral-700)"
    }));
  }

  function rankedList(mt, indent) {
    const pad = " ".repeat(indent);
    return rankedVals(mt).map(r => `
${pad}<div style="padding-top:12px;border-top:1px solid var(--color-divider)">
${pad}  <div style="display:flex;align-items:baseline;justify-content:space-between;gap:15px">
${pad}    <div style="font-size:13px;letter-spacing:0.14em;color:${r.rankFg};font-weight:700">${esc(r.rankLabel)}</div>
${pad}    <div style="font-size:14px;color:var(--color-neutral-600)">${esc(r.countLine)}</div>
${pad}  </div>
${pad}  <div style="font-size:${r.size};line-height:1.2;margin-top:4px;font-weight:${r.weight}">${esc(r.whenDay)} <span dir="ltr" style="unicode-bidi:isolate;font-variant-numeric:tabular-nums">${esc(r.whenRange)}</span></div>
${pad}  <div style="height:6px;background:var(--color-neutral-200);margin-top:8px">
${pad}    <div style="height:6px;width:${r.pct};background:${r.barBg}"></div>
${pad}  </div>
${pad}  <div style="font-size:15px;color:${r.noteFg};margin-top:6px">${esc(r.note)}</div>
${pad}</div>`).join("");
  }

  function inviteeRows(mt) {
    return mt.invitees.map(v => `
              <div style="display:flex;gap:10px;align-items:baseline;justify-content:space-between;padding:6px 0;border-top:1px solid var(--color-divider)">
                <div style="font-size:15px">${esc(v.name)} <span style="font-size:13px;color:${v.submitted ? "var(--color-accent-700)" : "var(--color-accent-2-700)"}">· ${v.submitted ? "ענה" : "טרם ענה"}</span></div>
                <div style="display:flex;gap:8px">
                  <a style="font-size:13px" href="${esc(v.link)}">פתיחה</a>
                  <button data-act="copy" data-link="${esc(v.link)}" style="background:none;border:none;padding:0;cursor:pointer;font-size:13px;color:var(--color-accent-700);font-family:inherit">העתקת קישור</button>
                </div>
              </div>`).join("");
  }

  function meetingPanel(mt) {
    if (mt.status === "draft") return draftPanel(mt);
    const buttons = mt.status === "locked" ? `
              <button class="btn btn-primary" disabled>המועד ננעל ✓</button>
              <a class="btn btn-secondary" href="${esc(mt.icsUrl)}" download>הורדת זימון (ICS)</a>
              <button class="btn btn-ghost" data-act="reopen" data-mid="${esc(mt.id)}">פתיחת הסקר מחדש</button>` : `
              <button class="btn btn-primary" data-act="lock" data-mid="${esc(mt.id)}" ${mt.canLock ? "" : "disabled"}>לנעול את המועד המוביל</button>`;
    return `
          <div style="margin-top:15px;padding-top:15px;border-top:1px solid var(--color-divider)">
            <div style="display:flex;align-items:baseline;justify-content:space-between;gap:15px">
              <div style="font-size:26px;font-weight:700">${esc(mt.title)}</div>
              <span class="tag tag-accent">${esc(mt.tag)}</span>
            </div>
            <div style="font-size:15px;color:var(--color-neutral-700);margin-top:4px">${esc(mt.statusLine)}</div>${mt.pendingNames.length && mt.status !== "locked" ? `
            <div style="font-size:15px;color:var(--color-accent-2-700);margin-top:4px">ממתינים לתשובה: ${esc(mt.pendingNames.join(", "))}</div>` : ""}

            <div style="margin-top:20px;display:flex;flex-direction:column;gap:15px" aria-live="polite">${rankedList(mt, 14)}
            </div>

            <div style="display:flex;gap:10px;margin-top:20px;flex-wrap:wrap;align-items:center">${buttons}
            </div>

            <div style="margin-top:20px">
              <div style="font-size:13px;letter-spacing:0.12em;color:var(--color-neutral-500)">קישורים אישיים למוזמנים</div>${inviteeRows(mt)}
            </div>
          </div>`;
  }

  function draftPanel(mt) {
    const md = mdraft(mt.id);
    const dayOpts = data.days.map((dd, i) => {
      const st = chip(md.day === i);
      return `
                <button data-act="mslot-day" data-mid="${esc(mt.id)}" data-v="${i}" style="cursor:pointer;padding:7px 14px;font-size:15px;border-radius:var(--radius-md);border:1px solid ${st.bd};background:${st.bg};color:${st.fg}">${esc(dd.kicker)}</button>`;
    }).join("");
    const slotRows = mt.slots.map(s => `
              <div style="font-size:16px;padding:5px 0;border-top:1px solid var(--color-divider)">${esc(s.dayLabel)} <span dir="ltr" style="unicode-bidi:isolate;font-variant-numeric:tabular-nums">${esc(s.range)}</span>${s.conflict ? ` <span style="font-size:13px;color:var(--color-accent-2-700)">· מתנגש עם „${esc(s.conflictWith)}”</span>` : ""}</div>`).join("");
    return `
          <div style="margin-top:30px;padding-top:15px;border-top:1px solid var(--color-divider)">
            <div style="display:flex;align-items:baseline;justify-content:space-between;gap:15px">
              <div style="font-size:22px">${esc(mt.title)}</div>
              <span class="tag tag-neutral">טיוטה</span>
            </div>
            <div style="font-size:15px;color:var(--color-neutral-700);margin-top:4px">${esc(mt.statusLine)}</div>${slotRows ? `
            <div style="margin-top:12px">${slotRows}
            </div>` : ""}

            <div style="margin-top:15px;display:flex;gap:8px;flex-wrap:wrap;align-items:center">${dayOpts}
              <input class="input" type="time" data-mid="${esc(mt.id)}" data-field="time" value="${esc(md.time)}" style="max-width:130px">
              <button class="btn btn-secondary" data-act="slot-add" data-mid="${esc(mt.id)}">הוספת מועד</button>
            </div>

            <div style="font-size:15px;color:var(--color-neutral-700);margin-top:15px">מוזמנים: ${esc(mt.invitees.map(v => v.name).join(", ") || "אין עדיין")}</div>
            <div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input class="input" data-mid="${esc(mt.id)}" data-field="invitee" value="${esc(md.invitee)}" placeholder="שם המוזמן" style="max-width:220px">
              <button class="btn btn-secondary" data-act="invitee-add" data-mid="${esc(mt.id)}">הוספת מוזמן</button>
            </div>

            <div style="margin-top:15px">
              <button class="btn btn-primary" data-act="open-meeting" data-mid="${esc(mt.id)}" ${mt.slots.length && mt.invitees.length ? "" : "disabled"}>פתיחת הסקר ושליחת הקישורים</button>
            </div>
          </div>`;
  }

  function desk() {
    const dayTasks = data.tasks.filter(t => t.day === view.day);
    const doneLine = dayTasks.filter(t => t.done).length + " מתוך " + dayTasks.length + " הושלמו";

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
${data.meetings.map(meetingPanel).join("")}
          <div style="margin-top:20px">
            <button class="btn btn-ghost" data-act="meet">+ פגישה חדשה לתיאום</button>
          </div>
        </div>
      </div>
    </div>`;
  }

  function invite() {
    const mt = data.meeting;
    const open = mt.status === "open";
    const banner = mt.status === "locked" ? `
        <div style="margin-top:25px;padding:12px 16px;border:1px solid var(--color-accent-700);background:var(--color-accent-100);font-size:17px">המועד נקבע: ${esc(mt.lockedLabel)}</div>` : mt.status === "closed" ? `
        <div style="margin-top:25px;padding:12px 16px;border:1px solid var(--color-accent-2-700);background:var(--color-accent-2-100);color:var(--color-accent-2-700);font-size:17px">הסקר נסגר ואי אפשר לעדכן תשובות.</div>` : mt.status === "draft" ? `
        <div style="margin-top:25px;padding:12px 16px;border:1px solid var(--color-neutral-400);font-size:17px">הסקר עוד לא נפתח — המועדים יופיעו כאן.</div>` : "";

    const slots = data.slots.map(s => `
            <div style="display:grid;grid-template-columns:1fr auto;gap:20px;align-items:center;padding:16px 0;border-top:1px solid var(--color-divider)">
              <div>
                <div style="font-size:23px;line-height:1.2">${esc(s.dayLabel)} <span dir="ltr" style="unicode-bidi:isolate;font-variant-numeric:tabular-nums">${esc(s.range)}</span></div>
                <div style="font-size:15px;color:var(--color-neutral-600);margin-top:2px">${esc(s.no.length
                  ? "כבר ענו: " + s.yes + " מתאים · חסומים: " + s.no.join(", ")
                  : s.answered
                    ? "כבר ענו: " + s.yes + " מתאים" + (s.maybe ? " · " + s.maybe + " אולי" : "")
                    : "אין עדיין תשובות")}</div>
              </div>
              <div style="display:flex;gap:8px">${CHOICES.map(c => {
                const on = view.votes[s.id] === c.v;
                const st = chip(on, c.v === "no");
                return `
                <button data-act="vote" data-slot="${esc(s.id)}" data-v="${c.v}" aria-pressed="${on}" ${open ? "" : "disabled"} style="cursor:${open ? "pointer" : "default"};opacity:${open ? "1" : "0.5"};padding:8px 16px;font-size:16px;border-radius:var(--radius-md);border:1px solid ${st.bd};background:${st.bg};color:${st.fg}">${esc(c.label)}</button>`;
              }).join("")}
              </div>
            </div>`).join("");

    const canSubmit = open && Object.keys(view.votes).length;
    return `
    <div style="display:grid;grid-template-columns:1.2fr 0.8fr;gap:60px;align-items:start">
      <div style="max-width:620px">
        <div style="font-size:14px;letter-spacing:0.14em;color:var(--color-accent-2-700);font-weight:700">הזמנה לתיאום</div>
        <h2 style="margin:8px 0 0;font-size:44px;line-height:1.05;font-weight:900">${esc(mt.title)}</h2>
        <div style="font-size:18px;color:var(--color-neutral-700);margin-top:10px">${esc(mt.sub)}</div>${banner}

        <div style="margin-top:40px">${slots}
        </div>

        <div style="margin-top:35px;display:flex;gap:15px;align-items:flex-end;flex-wrap:wrap">
          <div class="field" style="flex:1;min-width:240px">
            <label for="nm">השם שלכם</label>
            <input class="input" id="nm" value="${esc(view.name)}" ${open ? "" : "disabled"}>
          </div>
          <button class="btn btn-primary" data-act="submit" ${canSubmit ? "" : "disabled"}>${data.me.submitted ? "עדכון התשובה" : "שליחת הזמינות"}</button>
        </div>
${data.me.submitted && open ? `
        <div style="margin-top:25px;font-size:18px;color:var(--color-accent-2-700)">התשובה נקלטה. כל שינוי נוסף מתעדכן בדירוג מיד.</div>` : ""}
      </div>

      <div>
        <h3 style="margin:0;font-size:15px;letter-spacing:0.16em">המועד המוביל כרגע</h3>
        <div style="margin-top:15px;display:flex;flex-direction:column;gap:15px" aria-live="polite">${rankedList(data, 10)}
        </div>
        <div style="margin-top:30px;font-size:15px;color:var(--color-neutral-600);text-wrap:pretty">${esc(mt.footNote)}</div>
      </div>
    </div>`;
  }

  function chipRow(act, options) {
    return options.map(o => `
                <button data-act="${act}" data-v="${esc(o.v)}" style="cursor:pointer;padding:7px 14px;font-size:15px;border-radius:var(--radius-md);border:1px solid ${o.bd};background:${o.bg};color:${o.fg}">${esc(o.label)}</button>`).join("");
  }

  function taskDialog() {
    const d = view.draft;
    const isTask = view.dialog === "task";
    const projectOpts = data.projects.map(p => ({ v: p.id, label: p.label, ...chip(d.proj === p.id) }));
    const priOpts = [1, 2, 3].map(p => ({ v: p, label: PRI[p].label, ...chip(d.pri === p, p === 1) }));
    const dayOpts = data.days.map((dd, i) => ({ v: i, label: dd.kicker, ...chip(d.day === i) }));

    return `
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
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">${chipRow("draft-proj", projectOpts)}${view.projDraft == null ? `
                <button data-act="proj-new" style="cursor:pointer;padding:7px 14px;font-size:15px;border-radius:var(--radius-md);border:1px dashed var(--color-neutral-400);background:transparent;color:var(--color-neutral-600)">+ פרויקט חדש</button>` : `
                <input class="input" id="np" value="${esc(view.projDraft)}" placeholder="שם הפרויקט" style="max-width:180px">
                <button class="btn btn-secondary" data-act="proj-add">הוספה</button>`}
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
        </div>`;
  }

  function meetDialog() {
    const d = view.meetDraft;
    const durOpts = DURATIONS.map(x => ({ v: x, label: x + " דקות", ...chip(d.duration === x) }));
    return `
        <div style="font-size:13px;letter-spacing:0.14em;color:var(--color-accent-700);font-weight:700">פגישה חדשה</div>
        <h3 class="dialog-title" style="margin:6px 0 0;font-size:30px;font-weight:900">מה מתאמים?</h3>

        <div class="dialog-body" style="margin-top:20px">
          <div class="field">
            <label for="mt">שם הפגישה</label>
            <input class="input" id="mt" value="${esc(d.title)}">
          </div>

          <div style="margin-top:20px">
            <div style="font-size:13px;letter-spacing:0.12em;margin-bottom:8px">משך</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">${chipRow("meet-dur", durOpts)}
            </div>
          </div>

          <div style="margin-top:15px;font-size:15px;color:var(--color-neutral-600)">הפגישה נשמרת כטיוטה — מועדים ומוזמנים מוסיפים בכרטיס שלה, ואז פותחים את הסקר.</div>
        </div>

        <div class="dialog-actions" style="display:flex;gap:10px;margin-top:30px;justify-content:flex-start">
          <button class="btn btn-primary" data-act="meet-create">יצירת טיוטה</button>
          <button class="btn btn-ghost" data-act="close">ביטול</button>
        </div>`;
  }

  function dialog() {
    return `
    <div class="dialog-backdrop" style="position:fixed;inset:0;display:flex;align-items:flex-start;justify-content:center;z-index:50;padding:30px;overflow:auto" data-act="close">
      <div class="dialog" dir="rtl" style="width:min(560px,92vw);text-align:right;padding:30px;max-height:calc(100vh - 60px);overflow:auto;margin:auto">${view.dialog === "meet" ? meetDialog() : taskDialog()}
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
${data.role === "invitee" ? invite() : desk()}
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

  async function addProject() {
    const label = (view.projDraft || "").trim();
    if (!label) { view.flash = "כתבו את שם הפרויקט"; return render(); }
    await send("/api/project/create", { label });
    // On success the fresh snapshot holds the new project; select it for the task.
    const p = data.projects.find(x => x.label === label);
    if (p) {
      view.draft.proj = p.id;
      view.projDraft = null;
      render();
    }
  }

  async function copyLink(link) {
    const url = location.origin + link;
    try {
      await navigator.clipboard.writeText(url);
      view.flash = "הקישור הועתק: " + url;
    } catch (_) {
      window.prompt("העתיקו את הקישור:", url);
      view.flash = "";
    }
    render();
  }

  root.addEventListener("click", e => {
    const el = e.target.closest("[data-act]");
    if (!el || el.disabled) return;
    const act = el.dataset.act;
    const mid = el.dataset.mid;

    // The backdrop closes; a click that started inside the dialog does not.
    if (act === "close" && el.classList.contains("dialog-backdrop") && e.target !== el) return;

    switch (act) {
      case "day":
        view.day = Number(el.dataset.i);
        return render();
      case "toggle":
        return send("/api/tasks/toggle", { id: Number(el.dataset.id) });
      case "open": {
        const t = data.tasks.find(x => x.id === Number(el.dataset.id));
        if (!t) return;
        view.dialog = "task";
        view.projDraft = null;
        view.draft = { id: t.id, title: t.title, ctx: t.ctx, proj: t.proj, pri: t.pri, day: t.day };
        return render();
      }
      case "add":
        view.dialog = "add";
        view.projDraft = null;
        view.draft = { id: null, title: "", ctx: "", proj: data.projects[0].id, pri: 2, day: view.day };
        return render();
      case "close":
        view.dialog = null;
        view.projDraft = null;
        return render();
      case "proj-new":
        view.projDraft = "";
        render();
        return document.getElementById("np")?.focus();
      case "proj-add":
        return addProject();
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
        return send("/api/meeting/lock", { meeting: mid });
      case "reopen":
        return send("/api/meeting/reopen", { meeting: mid });
      case "copy":
        return copyLink(el.dataset.link);
      case "mslot-day":
        mdraft(mid).day = Number(el.dataset.v);
        return render();
      case "slot-add": {
        const md = mdraft(mid);
        if (!md.time) { view.flash = "בחרו שעה למועד המוצע"; return render(); }
        const start = md.time;
        md.time = "";
        return send("/api/meeting/slot/add", { meeting: mid, day: md.day, start });
      }
      case "invitee-add": {
        const md = mdraft(mid);
        const name = md.invitee.trim();
        if (!name) { view.flash = "כתבו את שם המוזמן"; return render(); }
        md.invitee = "";
        return send("/api/meeting/invitee/add", { meeting: mid, name });
      }
      case "open-meeting":
        return send("/api/meeting/open", { meeting: mid });
      case "meet":
        view.dialog = "meet";
        view.meetDraft = { title: "", duration: 45 };
        return render();
      case "meet-dur":
        view.meetDraft.duration = Number(el.dataset.v);
        return render();
      case "meet-create": {
        const d = view.meetDraft;
        if (!d.title.trim()) { view.flash = "לפגישה צריך שם"; view.dialog = null; return render(); }
        view.dialog = null;
        return send("/api/meeting/create", { title: d.title, duration: d.duration });
      }
      case "vote": {
        if (data.meeting.status !== "open") return;
        view.votes[el.dataset.slot] = el.dataset.v;
        // Before sending, answers are just a selection; after, every change is
        // an update the manager sees straight away.
        return data.me.submitted ? saveAvailability({}) : render();
      }
      case "submit":
        if (!Object.keys(view.votes).length) return;
        return saveAvailability({ submitted: true });
    }
  });

  root.addEventListener("input", e => {
    const t = e.target;
    if (t.id === "tt") view.draft.title = t.value;
    else if (t.id === "tc") view.draft.ctx = t.value;
    else if (t.id === "mt") view.meetDraft.title = t.value;
    else if (t.id === "nm") view.name = t.value;
    else if (t.id === "np") view.projDraft = t.value;
    else if (t.dataset.mid && t.dataset.field) mdraft(t.dataset.mid)[t.dataset.field] = t.value;
  });

  root.addEventListener("keydown", e => {
    if (e.key === "Enter" && e.target.id === "np") {
      e.preventDefault();
      addProject();
    }
  });

  load().catch(err => {
    root.innerHTML = `<div dir="rtl" lang="he" style="padding:40px;font-size:18px">לא הצלחתי לטעון את הנתונים מהשרת. ${esc(err.message)}</div>`;
  });
})();
