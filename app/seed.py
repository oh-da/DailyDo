"""Seed content for the CSV store.

The people and copy are the design prototype's; the dates are generated from
the real current date, so "today" is always today, the poll deadline can be
enforced, and the ICS export carries real timestamps. The per-slot aggregates
in the design (yes / maybe / blocked-names) are stored the way a real app
would store them - one row per respondent per slot - and they add back up to
exactly the design's figures.
"""

import datetime

# Hebrew calendar copy. date.weekday() is Monday-based, so the list starts at שני.
WEEKDAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]
MONTHS = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי",
          "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]


def weekday_name(d):
    return WEEKDAYS[d.weekday()]


def dm(d):
    return f"{d.day}.{d.month}"


TODAY = datetime.date.today()
DATES = [TODAY + datetime.timedelta(days=i) for i in range(3)]

DAYS = [
    {"idx": i, "kicker": kicker, "label": f"{weekday_name(d)}, {dm(d)}", "date": d.isoformat()}
    for i, (kicker, d) in enumerate(zip(["היום", "מחר", "מחרתיים"], DATES))
]

PROJECTS = [
    {"id": "fc", "label": "תחזית רבעון ג׳"},
    {"id": "hr", "label": "גיוס — מנהל/ת מוצר"},
    {"id": "tm", "label": "תפעול הצוות"},
]

TASKS = [
    {"id": 1, "day": 0, "proj": "fc", "pri": 1, "title": "לאשר את הנחות ההכנסה של דנה", "ctx": "חוסם את הישיבה של 14:00", "done": False},
    {"id": 2, "day": 0, "proj": "fc", "pri": 2, "title": "לעבור על שקופיות 4–9", "ctx": "טיוטה מוכנה בתיקייה המשותפת", "done": False},
    {"id": 3, "day": 0, "proj": "fc", "pri": 3, "title": "לבקש מאיתי את נתוני הצבר", "ctx": "נחמד שיהיה, לא חוסם", "done": True},
    {"id": 4, "day": 0, "proj": "hr", "pri": 1, "title": "משוב על המועמדת רות — עד 12:00", "ctx": "התחייבנו ל-48 שעות", "done": False},
    {"id": 5, "day": 0, "proj": "hr", "pri": 2, "title": "לתאם סבב אחרון עם עמית", "ctx": "צריך שלושה מראיינים", "done": False},
    {"id": 6, "day": 0, "proj": "tm", "pri": 2, "title": "לסגור יעדים עם נועם באחד-על-אחד", "ctx": "נדחה כבר פעמיים", "done": False},
    {"id": 7, "day": 0, "proj": "tm", "pri": 3, "title": "לענות לשרשור התקציב", "ctx": "12 הודעות מאתמול", "done": False},
    {"id": 8, "day": 1, "proj": "fc", "pri": 1, "title": "להריץ את התרחיש השמרני", "ctx": "לפני הישיבה עם הכספים", "done": False},
    {"id": 9, "day": 1, "proj": "hr", "pri": 2, "title": "לשלוח הצעה לרות", "ctx": "מותנה במשוב של היום", "done": False},
    {"id": 10, "day": 1, "proj": "tm", "pri": 2, "title": "לכתוב סיכום שבועי לצוות", "ctx": "לשלוח עד 17:00", "done": False},
    {"id": 11, "day": 2, "proj": "fc", "pri": 2, "title": "לעדכן את התחזית אחרי הסקירה", "ctx": "תלוי בהחלטות מהישיבה", "done": False},
    {"id": 12, "day": 2, "proj": "tm", "pri": 3, "title": "לקבוע אחד-על-אחד לרבעון הבא", "ctx": "חמישה אנשים", "done": False},
]

# dur is minutes; quiet windows are free time, not commitments, so they never
# count as conflicts. Rows carrying a meeting id belong to the scheduler: the
# pending placeholder is replaced by the confirmed row when the poll is locked.
AGENDA = [
    {"day": 0, "time": "09:00", "dur": 15, "title": "עמידה יומית", "who": "כל הצוות · 15 דקות", "quiet": False, "pending": False, "meeting": ""},
    {"day": 0, "time": "10:30", "dur": 30, "title": "אחד-על-אחד · נועם", "who": "חדר ישיבות קטן", "quiet": False, "pending": False, "meeting": ""},
    {"day": 0, "time": "12:30", "dur": 75, "title": "חלון פנוי", "who": "שעה ורבע ללא פגישות", "quiet": True, "pending": False, "meeting": ""},
    {"day": 0, "time": "14:00", "dur": 45, "title": "סקירת התחזית לרבעון ג׳", "who": "ממתין לאישור המועד", "quiet": False, "pending": True, "meeting": "m1"},
    {"day": 0, "time": "16:00", "dur": 60, "title": "ראיון · רות לוי", "who": "סבב שלישי · עם עמית", "quiet": False, "pending": False, "meeting": ""},
    {"day": 1, "time": "09:30", "dur": 45, "title": "סנכרון עם הכספים", "who": "דנה ותמר", "quiet": False, "pending": False, "meeting": ""},
    {"day": 1, "time": "11:00", "dur": 90, "title": "חלון פנוי", "who": "זמן לעבודה עמוקה", "quiet": True, "pending": False, "meeting": ""},
    {"day": 1, "time": "15:00", "dur": 60, "title": "סקירת מוצר", "who": "הנהלה מורחבת", "quiet": False, "pending": False, "meeting": ""},
    {"day": 2, "time": "09:00", "dur": 15, "title": "עמידה יומית", "who": "כל הצוות · 15 דקות", "quiet": False, "pending": False, "meeting": ""},
    {"day": 2, "time": "13:00", "dur": 45, "title": "אחד-על-אחד · תמר", "who": "רבעוני", "quiet": False, "pending": False, "meeting": ""},
    {"day": 2, "time": "17:00", "dur": 60, "title": "שעה חופשית", "who": "ללא פגישות", "quiet": True, "pending": False, "meeting": ""},
]

MEETINGS = [
    {"id": "m1", "title": "סקירת התחזית לרבעון ג׳",
     "sub": "מאת יעל ברק · 45 דקות · שעון ישראל · סמנו כל מועד שמתאים לכם",
     "status": "open", "duration": 45,
     "created": (TODAY - datetime.timedelta(days=1)).isoformat() + "T16:40",
     "deadline": DATES[2].isoformat() + "T12:00",
     "locked_slot": "", "locked_at": ""},
    {"id": "m2", "title": "סיור באולם הכנס",
     "sub": "מאת יעל ברק · 60 דקות · שעון ישראל · סמנו כל מועד שמתאים לכם",
     "status": "draft", "duration": 60,
     "created": "", "deadline": "", "locked_slot": "", "locked_at": ""},
]

SLOTS = [
    {"id": "s0", "meeting": "m1", "day": 0, "start": "14:00", "end": "14:45"},
    {"id": "s1", "meeting": "m1", "day": 0, "start": "16:30", "end": "17:15"},
    {"id": "s2", "meeting": "m1", "day": 1, "start": "09:00", "end": "09:45"},
    {"id": "s3", "meeting": "m1", "day": 1, "start": "14:00", "end": "14:45"},
    {"id": "s4", "meeting": "m1", "day": 2, "start": "11:00", "end": "11:45"},
]

# Each invitee owns an opaque token; their personal link is /invite?t=<token>.
# submitted marks whose answers count in the ranking. דנה שגב has not answered
# yet, so the desk shows her under "ממתינים לתשובה".
INVITEES = [
    {"token": "a19f3k", "meeting": "m1", "name": "תמר", "submitted": True},
    {"token": "b27x2c", "meeting": "m1", "name": "איתי", "submitted": True},
    {"token": "c31r8d", "meeting": "m1", "name": "נועם", "submitted": True},
    {"token": "d45w3e", "meeting": "m1", "name": "עמית", "submitted": True},
    {"token": "e59q6f", "meeting": "m1", "name": "דנה שגב", "submitted": False},
    {"token": "g61ab1", "meeting": "m2", "name": "דנה שגב", "submitted": False},
    {"token": "g62cd2", "meeting": "m2", "name": "תמר", "submitted": False},
    {"token": "g63ef3", "meeting": "m2", "name": "נועם", "submitted": False},
    {"token": "g64gh4", "meeting": "m2", "name": "עמית", "submitted": False},
    {"token": "g65ij5", "meeting": "m2", "name": "איתי", "submitted": False},
    {"token": "g66kl6", "meeting": "m2", "name": "רות לוי", "submitted": False},
]

# Row order matters: the blocked-names line reads in this order, which is how
# the design phrases it ("לא מתאים לתמר ולאיתי").
RESPONSES = [
    ("a19f3k", "s0", "yes"), ("a19f3k", "s1", "no"), ("a19f3k", "s2", "yes"), ("a19f3k", "s3", "yes"), ("a19f3k", "s4", "yes"),
    ("b27x2c", "s0", "yes"), ("b27x2c", "s1", "no"), ("b27x2c", "s2", "yes"), ("b27x2c", "s3", "yes"), ("b27x2c", "s4", "no"),
    ("c31r8d", "s0", "yes"), ("c31r8d", "s1", "yes"), ("c31r8d", "s2", "yes"), ("c31r8d", "s3", "maybe"), ("c31r8d", "s4", "yes"),
    ("d45w3e", "s0", "yes"), ("d45w3e", "s1", "maybe"), ("d45w3e", "s2", "maybe"), ("d45w3e", "s3", "maybe"), ("d45w3e", "s4", "yes"),
]

STATE = {
    "manager_name": "יעל ברק",
    "city": "תל אביב",
}
