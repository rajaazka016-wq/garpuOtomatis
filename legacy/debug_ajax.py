import moodle
import json
import re

c = moodle.MoodleClient()
c.login()
r = c.session.get("https://v-class.gunadarma.ac.id/my/")
m = re.search(r'"sesskey":"([^"]+)"', r.text)
sesskey = m.group(1)
print(f"[+] Sesskey: {sesskey}")

url = f"https://v-class.gunadarma.ac.id/lib/ajax/service.php?sesskey={sesskey}&info=core_course_get_enrolled_courses_by_timeline_classification"
payload = [{
    "index": 0,
    "methodname": "core_course_get_enrolled_courses_by_timeline_classification",
    "args": {
        "offset": 0,
        "limit": 0,
        "classification": "all",
        "sort": "fullname"
    }
}]
res = c.session.post(url, json=payload).json()
print("=== AJAX ENROLLED COURSES RAW ===")
print(json.dumps(res, indent=2))
