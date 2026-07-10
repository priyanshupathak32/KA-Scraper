"""
parser.py — Fixed
  - Class names from course titles (NCERT Math Class 1, 2, 3...)
  - Time spent returned as minutes (number), not formatted string
"""

import json, re
from collections import defaultdict
from rich.console import Console
console = Console()

_ROLL_RE = re.compile(r'^(.*?)\s+(VMC\d+)\s*$', re.IGNORECASE)

def split_name_roll(raw: str):
    m = _ROLL_RE.match((raw or "").strip())
    return (m.group(1).strip(), m.group(2).upper()) if m else ((raw or "").strip(), "")

def _qname(url):
    return url.split("/graphql/")[-1].split("?")[0]


# ── KAID MAP ──────────────────────────────────────────────────────────────────

def _build_kaid_map(captured):
    kaid_map = {}
    for item in captured:
        data = item.get("body", {}).get("data", {})
        for s in (data.get("classroom") or {}).get("studentKaidsAndNicknames", []):
            kaid = s.get("kaid", ""); nick = s.get("coachNickname", "")
            if kaid and nick and kaid not in kaid_map:
                name, roll = split_name_roll(nick)
                kaid_map[kaid] = {"name": name, "vmc_roll_no": roll, "username": kaid}
        for s in (data.get("classroom") or {}).get("studentsPage", {}).get("students", []):
            kaid = s.get("kaid", ""); nick = s.get("coachNickname", "")
            if kaid and nick and kaid not in kaid_map:
                name, roll = split_name_roll(nick)
                kaid_map[kaid] = {"name": name, "vmc_roll_no": roll,
                                   "username": s.get("username", kaid)}
        for s in (data.get("teacherOverviewByStudentReport") or {}).get(
                  "studentKaidsAndNicknames", []):
            kaid = s.get("kaid", ""); nick = s.get("coachNickname", "")
            if kaid and nick and kaid not in kaid_map:
                name, roll = split_name_roll(nick)
                kaid_map[kaid] = {"name": name, "vmc_roll_no": roll, "username": kaid}
    return kaid_map


def extract_student_list(captured):
    kaid_map = _build_kaid_map(captured)
    students = [{"kaid": k, "username": v["username"],
                 "name": v["name"], "vmc_roll_no": v["vmc_roll_no"], "email": ""}
                for k, v in kaid_map.items()]
    if students:
        console.print(f"[green]  ✓ {len(students)} students[/green]")
    return students


# ── COURSE TITLES — try every source ─────────────────────────────────────────

def _get_course_titles(captured):
    """
    Extract ordered course titles from captured responses.
    Tries multiple sources since different pages return different structures.
    """
    titles, seen = [], set()

    def _add(title):
        t = (title or "").strip()
        if t and t not in seen:
            seen.add(t); titles.append(t)

    for item in captured:
        data = item.get("body", {}).get("data", {})

        # ClassroomByDescriptorQuery / ClassroomByCode → classroom.topics
        for key in ["classroomByDescriptor", "classroomByDescriptorV2", "classroom"]:
            for t in (data.get(key) or {}).get("topics", []):
                _add(t.get("title") or t.get("translatedTitle") or t.get("slug"))

        # getClassList → coach.studentLists[].topics
        for sl in (data.get("coach") or {}).get("studentLists", []):
            for t in sl.get("topics", []):
                _add(t.get("title") or t.get("translatedTitle") or t.get("slug"))

        # getClassroomsAndPrimaryOffering → coach.classrooms[].topics (alternate)
        for cl in (data.get("coach") or {}).get("classrooms", []):
            for t in cl.get("topics", []):
                _add(t.get("title") or t.get("translatedTitle") or t.get("slug"))

    if titles:
        console.print(f"  [dim]Courses found: {titles}[/dim]")
    else:
        console.print("  [yellow]No course titles found in captures[/yellow]")
    return titles


# ── OVERALL TIME ──────────────────────────────────────────────────────────────

def _get_overall_time(captured):
    """Returns {kaid: minutes} from the widest GPS capture."""
    best, best_span = {}, {}
    for item in captured:
        if "GetProgressByStudent" not in item.get("url", ""):
            continue
        data   = item.get("body", {}).get("data", {})
        report = data.get("teacherOverviewByStudentReport") or {}
        di     = report.get("dateInfo") or {}
        try:
            from datetime import datetime
            span = (datetime.strptime(di.get("upTo","2026-01-01"),"%Y-%m-%d") -
                    datetime.strptime(di.get("from","2026-01-01"),"%Y-%m-%d")).days
        except Exception:
            span = 0
        for row in report.get("rows", []):
            kaid = (row.get("user") or {}).get("kaid", "")
            mins = float((row.get("info") or {}).get("minutes") or 0)
            if kaid and span > best_span.get(kaid, -1):
                best[kaid] = mins
                best_span[kaid] = span
    return best


# ── LIFETIME PERFORMANCE ──────────────────────────────────────────────────────

LEVEL_MAP = {
    "mastered":    "mastered",
    "proficient":  "proficient",
    "familiar":    "familiar",
    "attempted":   "attempted",
    "practiced":   "attempted",
    "notstarted":  "not_started",
    "not_started": "not_started",
}

def _get_per_course_time(captured):
    from collections import defaultdict
    result = defaultdict(dict)
    for item in captured:
        url = item.get("url","")
        if "GetProgressByCourseForStudent" not in url:
            continue
        kaid = next((p.split("=",1)[1] for p in url.split("&") if p.startswith("_student=")), "")
        if not kaid:
            continue
        report = item.get("body",{}).get("data",{}).get("teacherOverviewByCourseForStudentReport") or {}
        for row in report.get("rows",[]):
            title = (row.get("course") or {}).get("translatedTitle") or (row.get("course") or {}).get("title","")
            mins  = float((row.get("info") or {}).get("minutes") or 0)
            if title:
                result[kaid][_normalize_class(title)] = mins
    return dict(result)


def extract_lifetime_performance(captured, students):
    kaid_to_stu     = {s["kaid"]: s for s in students}
    kaid_map        = _build_kaid_map(captured)
    overall_time    = _get_overall_time(captured)
    per_course_time = _get_per_course_time(captured)

    # All unique course names across all students
    all_courses = sorted(set(
        course for courses in per_course_time.values() for course in courses
    ), key=lambda x: int(x.split()[-1]) if x.split()[-1].isdigit() else 99)

    if not all_courses:
        all_courses = sorted(set(
            _normalize_class(t) for t in _get_course_titles(captured)
        ), key=lambda x: int(x.split()[-1]) if x.split()[-1].isdigit() else 99)

    console.print(f"  [dim]Courses: {all_courses}[/dim]")

    # Build SkillsQuery mastery counts per (kaid, course)
    # Match SkillsQuery to course by index against deduplicated sorted course list
    skills_items, seen_sigs = [], set()
    for item in captured:
        if _qname(item.get("url", "")) != "SkillsQuery":
            continue
        report = (item.get("body", {}).get("data", {}) or {}).get("teacherOverallProgressReport")
        if not report:
            continue
        levels = report.get("skillsLevels", [])
        sig = f"{len(levels)}__{levels[0].get('skillId','') if levels else ''}"
        if sig not in seen_sigs:
            seen_sigs.add(sig)
            skills_items.append(item)

    # kaid -> course -> mastery counts
    mastery = defaultdict(lambda: defaultdict(lambda: {"mastered":0,"proficient":0,"familiar":0,"attempted":0,"total":0}))
    for resp_idx, item in enumerate(skills_items):
        if resp_idx >= len(all_courses):
            break
        course = all_courses[resp_idx]
        report = item["body"]["data"]["teacherOverallProgressReport"]
        skills_levels = report.get("skillsLevels", [])
        total_skills  = len(skills_levels)
        for skill_row in skills_levels:
            for sl in skill_row.get("studentLevels", []):
                kaid  = sl.get("studentKaid", "")
                level = sl.get("skillLevel", "").lower().replace(" ", "")
                m     = LEVEL_MAP.get(level)
                if m and m != "not_started":
                    mastery[kaid][course][m] += 1
        for kaid in mastery:
            mastery[kaid][course]["total"] = total_skills

    # Build one record per student per course
    all_kaids = set(kaid_to_stu.keys()) | set(kaid_map.keys()) | set(per_course_time.keys())
    all_records = []
    for kaid in all_kaids:
        stu = kaid_to_stu.get(kaid) or kaid_map.get(kaid, {})
        for course in all_courses:
            mins  = per_course_time.get(kaid, {}).get(course, 0)
            c     = mastery[kaid][course]
            mas   = c["mastered"]
            pro   = c["proficient"]
            fam   = c["familiar"]
            att   = c["attempted"]
            total = c["total"]
            ns    = max(0, total - mas - pro - fam - att)
            pct   = round((mas + pro) / total * 100, 1) if total else 0.0
            all_records.append({
                "kaid":            kaid,
                "name":            stu.get("name", kaid),
                "vmc_roll_no":     stu.get("vmc_roll_no", ""),
                "course":          course,
                "time_spent_mins": round(mins, 1),
                "mastered":        mas,
                "proficient":      pro,
                "familiar":        fam,
                "attempted":       att,
                "not_started":     ns,
                "pct_completed":   pct,
            })

    all_records.sort(key=lambda x: (x["name"], x["course"]))
    console.print(f"[green]  ✓ Lifetime records: {len(all_records)}[/green]")
    return all_records


def _lifetime_fallback(captured, students, kaid_to_stu, kaid_map, overall_time):
    records, seen = [], set()
    for item in captured:
        if "GetProgressByStudent" not in item.get("url", ""): continue
        data   = item.get("body", {}).get("data", {})
        report = data.get("teacherOverviewByStudentReport") or {}
        di     = report.get("dateInfo") or {}
        try:
            from datetime import datetime
            span = (datetime.strptime(di.get("upTo","2026-01-01"),"%Y-%m-%d") -
                    datetime.strptime(di.get("from","2026-01-01"),"%Y-%m-%d")).days
        except: span = 0
        if span < 60: continue
        for row in report.get("rows", []):
            kaid = (row.get("user") or {}).get("kaid", "")
            if kaid in seen: continue
            seen.add(kaid)
            info = row.get("info") or {}
            stu  = kaid_to_stu.get(kaid) or kaid_map.get(kaid, {})
            mas  = int(info.get("mastered") or 0)
            pro  = int(info.get("proficient") or 0)
            fam  = int(info.get("familiar") or 0)
            att  = int(info.get("attempted") or info.get("workedOn") or 0)
            total = mas + pro + fam + att
            records.append({
                "kaid": kaid, "name": stu.get("name", kaid),
                "vmc_roll_no": stu.get("vmc_roll_no", ""),
                "course": "Overall",
                "time_spent_mins": round(float(info.get("minutes") or 0), 1),
                "mastered": mas, "proficient": pro, "familiar": fam,
                "attempted": att, "not_started": 0,
                "pct_completed": round((mas+pro)/total*100,1) if total else 0.0,
            })
    all_kaids = set(kaid_to_stu.keys()) | set(kaid_map.keys())
    for kaid in all_kaids:
        if kaid not in seen:
            stu = kaid_to_stu.get(kaid) or kaid_map.get(kaid, {})
            records.append({
                "kaid": kaid, "name": stu.get("name", kaid),
                "vmc_roll_no": stu.get("vmc_roll_no", ""),
                "course": "Overall", "time_spent_mins": 0,
                "mastered": 0, "proficient": 0, "familiar": 0,
                "attempted": 0, "not_started": 0, "pct_completed": 0.0,
            })
    records.sort(key=lambda x: x["name"])
    console.print(f"[green]  ✓ Lifetime records (fallback): {len(records)}[/green]")
    return records


# ── MONTHLY PERFORMANCE ───────────────────────────────────────────────────────

def extract_monthly_performance(captured, students):
    """
    Returns all fields from the current 30-day GPS capture.
    Merged: Monthly Performance + Activity Last 30 Days columns — same source.
    """
    from datetime import datetime as dt, date

    kaid_map  = _build_kaid_map(captured)
    all_kaids = set(kaid_map.keys())
    today     = date.today()

    # Collect all 15-45 day GPS captures
    gps_captures = []
    for item in captured:
        if "GetProgressByStudent" not in item.get("url", ""): continue
        data   = item.get("body", {}).get("data", {})
        report = data.get("teacherOverviewByStudentReport") or {}
        di     = report.get("dateInfo") or {}
        try:
            d1   = dt.strptime(di.get("from","2026-01-01"), "%Y-%m-%d").date()
            d2   = dt.strptime(di.get("upTo","2026-01-01"), "%Y-%m-%d").date()
            span = (d2 - d1).days
        except Exception:
            continue
        if 15 <= span <= 45:
            rows = {(row.get("user") or {}).get("kaid",""): row.get("info") or {}
                    for row in report.get("rows",[])
                    if (row.get("user") or {}).get("kaid","")}
            gps_captures.append({"end": d2, "from": d1, "span": span, "rows": rows})

    # Use most recent capture ending within 10 days
    gps_captures.sort(key=lambda x: x["end"], reverse=True)
    current_data, period = {}, "Last 30 days"
    for cap in gps_captures:
        days_ago = (today - cap["end"]).days
        if days_ago <= 10:
            current_data = cap["rows"]
            period = f"{cap['from'].strftime('%d/%m/%Y')} → {cap['end'].strftime('%d/%m/%Y')}"
            console.print(f"  [dim]Monthly window: {period} ({cap['span']}d)[/dim]")
            break

    if not current_data and gps_captures:
        current_data = gps_captures[0]["rows"]
        cap = gps_captures[0]
        period = f"{cap['from'].strftime('%d/%m/%Y')} → {cap['end'].strftime('%d/%m/%Y')}"
        console.print(f"  [yellow]Using most recent capture: {period}[/yellow]")

    records = []
    for kaid in sorted(all_kaids, key=lambda k: kaid_map.get(k,{}).get("name",k)):
        stu  = kaid_map.get(kaid, {})
        info = current_data.get(kaid, {})
        lm   = round(float(info.get("minutes") or 0), 1)
        mas  = int(info.get("mastered") or 0)
        pro  = int(info.get("proficient") or 0)

        records.append({
            "kaid":              kaid,
            "name":              stu.get("name", kaid),
            "vmc_roll_no":       stu.get("vmc_roll_no", ""),
            "period":            period,
            "learning_minutes":  lm,
            "skills_added":      mas + pro,
            "mastered":          mas,
            "proficient":        pro,
            "skills_worked_on":  int(info.get("workedOn") or 0),
            "skills_leveled_up": int(info.get("leveledUp") or 0),
            "skills_to_prof":    int(info.get("leveledToProficient") or 0),
            "familiar":          int(info.get("familiar") or 0),
            "attempted":         int(info.get("attempted") or 0),
        })

    active = sum(1 for r in records if r["learning_minutes"] > 0)
    console.print(f"[green]  ✓ Monthly records: {len(records)} ({active} active)[/green]")
    return records

def parse_dom_rows(dom_rows):
    return []


# ── CLASS NAME NORMALIZER ─────────────────────────────────────────────────────

def _normalize_class(raw: str) -> str:
    """
    "NCERT Math Class 7 (New)"  → "Class 7"
    "NCERT Math Class 2"        → "Class 2"
    "in-in-class-2nd-math-cbse" → "Class 2"
    "class-1-ncf"               → "Class 1"
    """
    import re
    # Word numbers
    word_to_num = {
        "1st":"1","2nd":"2","3rd":"3","4th":"4","5th":"5",
        "6th":"6","7th":"7","8th":"8","9th":"9","10th":"10",
        "first":"1","second":"2","third":"3","fourth":"4","fifth":"5",
        "sixth":"6","seventh":"7","eighth":"8","ninth":"9","tenth":"10",
    }
    s = raw.lower()
    for word, num in word_to_num.items():
        s = s.replace(word, num)
    m = re.search(r'\b(\d{1,2})\b', s)
    return f"Class {m.group(1)}" if m else raw
