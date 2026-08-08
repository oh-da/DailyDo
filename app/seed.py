"""Seed content for the CSV store.

The numbers here are the ones the design prototype ships with. The per-slot
aggregates in the design (yes / maybe / blocked-names) are stored the way a
real app would store them - one row per respondent per slot - and they add
back up to exactly the design's figures.
"""

PROJECTS = [
    {"id": "fc", "label": "תחזית רבעון ג׳"},
    {"id": "hr", "label": "גיוס — מנהל/ת מוצר"},
    {"id": "tm", "label": "תפעול הצוות"},
]

DAYS = [
    {"idx": 0, "kicker": "היום", "label": "ראשון, 9.8"},
    {"idx": 1, "kicker": "מחר", "label": "שני, 10.8"},
    {"idx": 2, "kicker": "מחרתיים", "label": "שלישי, 11.8"},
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

AGENDA = [
    {"day": 0, "time": "09:00", "title": "עמידה יומית", "who": "כל הצוות · 15 דקות", "quiet": False, "pending": False},
    {"day": 0, "time": "10:30", "title": "אחד-על-אחד · נועם", "who": "חדר ישיבות קטן", "quiet": False, "pending": False},
    {"day": 0, "time": "12:30", "title": "חלון פנוי", "who": "שעה ורבע ללא פגישות", "quiet": True, "pending": False},
    {"day": 0, "time": "14:00", "title": "סקירת התחזית לרבעון ג׳", "who": "ממתין לאישור המועד", "quiet": False, "pending": True},
    {"day": 0, "time": "16:00", "title": "ראיון · רות לוי", "who": "סבב שלישי · עם עמית", "quiet": False, "pending": False},
    {"day": 1, "time": "09:30", "title": "סנכרון עם הכספים", "who": "דנה ותמר", "quiet": False, "pending": False},
    {"day": 1, "time": "11:00", "title": "חלון פנוי", "who": "זמן לעבודה עמוקה", "quiet": True, "pending": False},
    {"day": 1, "time": "15:00", "title": "סקירת מוצר", "who": "הנהלה מורחבת", "quiet": False, "pending": False},
    {"day": 2, "time": "09:00", "title": "עמידה יומית", "who": "כל הצוות · 15 דקות", "quiet": False, "pending": False},
    {"day": 2, "time": "13:00", "title": "אחד-על-אחד · תמר", "who": "רבעוני", "quiet": False, "pending": False},
    {"day": 2, "time": "17:00", "title": "שעה חופשית", "who": "ללא פגישות", "quiet": True, "pending": False},
]

SLOTS = [
    {"id": "s0", "day": "ראשון 9.8 ·", "range": "14:00–14:45"},
    {"id": "s1", "day": "ראשון 9.8 ·", "range": "16:30–17:15"},
    {"id": "s2", "day": "שני 10.8 ·", "range": "09:00–09:45"},
    {"id": "s3", "day": "שני 10.8 ·", "range": "14:00–14:45"},
    {"id": "s4", "day": "שלישי 11.8 ·", "range": "11:00–11:45"},
]

# Row order matters: the blocked-names line reads in this order, which is how
# the design phrases it ("לא מתאים לתמר ולאיתי").
RESPONSES = [
    ("תמר", "s0", "yes"), ("תמר", "s1", "no"), ("תמר", "s2", "yes"), ("תמר", "s3", "yes"), ("תמר", "s4", "yes"),
    ("איתי", "s0", "yes"), ("איתי", "s1", "no"), ("איתי", "s2", "yes"), ("איתי", "s3", "yes"), ("איתי", "s4", "no"),
    ("נועם", "s0", "yes"), ("נועם", "s1", "yes"), ("נועם", "s2", "yes"), ("נועם", "s3", "maybe"), ("נועם", "s4", "yes"),
    ("עמית", "s0", "yes"), ("עמית", "s1", "maybe"), ("עמית", "s2", "maybe"), ("עמית", "s3", "maybe"), ("עמית", "s4", "yes"),
]

STATE = {
    "locked": "false",
    "submitted": "false",
    "guest_name": "דנה שגב",
}
