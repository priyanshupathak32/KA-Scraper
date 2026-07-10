"""
manual_capture.py — v7
Adds automated student-row clicking to capture per-course learning minutes.
"""

import asyncio, json, os
from datetime import date, timedelta
from playwright.async_api import async_playwright, Response
from rich.console import Console
from rich.panel import Panel
from config import CLASSES

console = Console()
BASE = "https://www.khanacademy.org"

def raw_file(class_id):
    return f"raw_{class_id}.json"


async def _click_all_students(page, captured):
    """Expand every student row → fires GetProgressByCourseForStudent per student."""
    console.print("  [dim]Auto-expanding student rows...[/dim]")

    # Step 1: scroll to bottom to force all student rows to render
    await page.evaluate("window.scrollTo(0, 0)")
    await page.wait_for_timeout(1000)
    prev_h = 0
    for _ in range(50):
        await page.evaluate("window.scrollBy(0, 600)")
        await page.wait_for_timeout(600)
        h = await page.evaluate("document.body.scrollHeight")
        if h == prev_h:
            break
        prev_h = h
    await page.evaluate("window.scrollTo(0, 0)")
    await page.wait_for_timeout(1000)

    # Step 2: use JS to click all buttons (this worked before for 57 captures)
    # but intercept responses via a separate route handler to ensure they're captured
    # Step 2: get student name from each row before clicking, use to match kaid later
    student_names = await page.evaluate("""
        () => {
            const btns = [...document.querySelectorAll('button._ynfcvc5')];
            return btns.map(btn => {
                const row = btn.closest('[role="row"]');
                return row ? row.innerText.split('\\n')[0].trim() : '';
            });
        }
    """)

    extra_captured = []

    async def on_course_response(response):
        if "GetProgressByCourseForStudent" not in response.url:
            return
        try:
            body = await response.json()
            extra_captured.append({"url": response.url, "body": body})
        except Exception:
            pass

    page.on("response", on_course_response)

    total = await page.evaluate("""
        async () => {
            const delay = ms => new Promise(r => setTimeout(r, ms));
            const btns = [...document.querySelectorAll('button._ynfcvc5')];
            for (const btn of btns) {
                btn.click();
                await delay(2000);
            }
            return btns.length;
        }
    """)
    await page.wait_for_timeout(3000)
    page.remove_listener("response", on_course_response)

    for item in extra_captured:
        captured.append(item)

    # Tag each per-course response with kaid using student name matching
    from parser import _build_kaid_map, split_name_roll
    kaid_map = _build_kaid_map(captured)
    # build name->kaid lookup
    name_to_kaid = {}
    for kaid, info in kaid_map.items():
        full = f"{info['name']} {info['vmc_roll_no']}".strip().lower()
        name_to_kaid[full] = kaid
        name_to_kaid[info['name'].lower()] = kaid
        name_to_kaid[info['vmc_roll_no'].lower()] = kaid

    new_items = [c for c in captured if "GetProgressByCourseForStudent" in c.get("url","") and "_student=" not in c.get("url","")]
    for i, item in enumerate(new_items):
        if i < len(student_names):
            raw_name = student_names[i].lower()
            # try full match first, then partial
            kaid = name_to_kaid.get(raw_name, "")
            if not kaid:
                for key, k in name_to_kaid.items():
                    if key in raw_name or raw_name in key:
                        kaid = k
                        break
            if kaid:
                item["url"] = item["url"] + f"&_student={kaid}"

    console.print(f"  [dim]  clicked {total} buttons, got {len(extra_captured)} responses[/dim]")
    course_n = sum(1 for c in captured if "GetProgressByCourseForStudent" in c.get("url",""))
    console.print(f"  [green]✓ Expanded {total} rows → {course_n} per-course captures[/green]")


async def capture_class(page, cls, loop):
    class_id = cls["id"]
    name     = cls["name"]
    raw      = raw_file(class_id)

    existing = []
    if os.path.exists(raw):
        try:
            with open(raw) as f:
                existing = json.load(f)
            console.print(f"  [dim]{len(existing)} existing responses[/dim]")
        except Exception:
            pass

    captured = []

    async def on_response(response: Response):
        if "/api/internal/" not in response.url:
            return
        try:
            if "json" not in response.headers.get("content-type",""):
                return
            body = await response.json()
            if len(json.dumps(body)) < 100:
                return

            n = response.url.split("/graphql/")[-1].split("?")[0]
            tagged_url = response.url

            # Tag per-course responses with student KAID
            if "GetProgressByCourseForStudent" in n:
                try:
                    req = json.loads(response.request.post_data or "{}")
                    kaid = req.get("variables",{}).get("studentKaid","")
                    if kaid:
                        tagged_url = response.url + f"&_student={kaid}"
                except Exception:
                    pass

            captured.append({"url": tagged_url, "body": body})

            dkeys = list(body.get("data",{}).keys()) if isinstance(body.get("data"),dict) else []
            noise = [["user"],["dismissedItem"],["refreshAuthCookies"],
                     ["learnMenuTopics"],["footerDomains"],["localesForLanguagePicker"],
                     ["khanmigoSupportedKALocales"]]

            if "GetProgressByStudent" in n:
                report = body.get("data",{}).get("teacherOverviewByStudentReport",{})
                di = report.get("dateInfo",{})
                rows = report.get("rows",[])
                active = sum(1 for r in rows if (r.get("info") or {}).get("minutes",0)>0)
                try:
                    from datetime import datetime
                    dfrom = datetime.strptime(di.get("from",""), "%Y-%m-%d").strftime("%d/%m/%Y")
                    dupto = datetime.strptime(di.get("upTo",""), "%Y-%m-%d").strftime("%d/%m/%Y")
                except Exception:
                    dfrom = di.get("from",""); dupto = di.get("upTo","")
                console.print(f"  [bold green]✅ Activity![/bold green] [cyan]{dfrom} → {dupto}[/cyan] | {len(rows)} students | {active} active")
            elif "GetProgressByCourseForStudent" in n:
                report = body.get("data",{}).get("teacherOverviewByCourseForStudentReport",{})
                rows = report.get("rows",[])
                active = sum(1 for r in rows if float((r.get("info") or {}).get("minutes") or 0) > 0)
                console.print(f"  [green]📚 Per-course[/green] | {len(rows)} courses | {active} active")
            elif "SkillsQuery" in n:
                report = body.get("data",{}).get("teacherOverallProgressReport",{})
                levels = report.get("skillsLevels",[])
                console.print(f"  [bold green]✅ Class mastery![/bold green] | {len(levels)} skills")
            elif dkeys and dkeys not in noise:
                console.print(f"  [dim]+ {n}[/dim]")
        except Exception:
            pass

    page.on("response", on_response)

    await page.goto(f"{BASE}/teacher/class/{class_id}", wait_until="domcontentloaded", timeout=30_000)
    await page.wait_for_timeout(3000)

    today      = date.today()
    today_fmt  = today.strftime("%d/%m/%Y")
    prev_end   = (today - timedelta(days=31)).strftime("%d/%m/%Y")
    prev_start = (today - timedelta(days=60)).strftime("%d/%m/%Y")

    # CAPTURE 1
    console.print(Panel(
        f"[bold white]{name}  —  CAPTURE 1: LAST 30 DAYS[/bold white]\n\n"
        "  1️⃣   Click [bold]'Activity overview'[/bold] in LEFT SIDEBAR\n"
        "  2️⃣   Date = [bold cyan]Last 30 days[/bold cyan]  (default)\n"
        "  3️⃣   Wait → see [green]✅ Activity![/green]\n\n"
        "  ✅   Press [bold]ENTER[/bold]",
        title="📅  Capture 1 / 4", style="bold cyan", padding=(1,4)
    ))
    await loop.run_in_executor(None, input)

    
    # CAPTURE 2
    console.print(Panel(
        f"[bold white]{name}  —  CAPTURE 2: LIFETIME[/bold white]\n\n"
        "  1️⃣   Date button → [bold cyan]Custom range[/bold cyan]\n"
        f"  2️⃣   Start: [bold cyan]01/01/2026[/bold cyan]   End: [bold cyan]{today_fmt}[/bold cyan]\n"
        "  3️⃣   Apply → wait → see [green]✅ Activity![/green]\n\n"
        "  ✅   Press [bold]ENTER[/bold]",
        title="📅  Capture 2 / 4", style="bold cyan", padding=(1,4)
    ))
    await loop.run_in_executor(None, input)

    # AUTO: per-course time
    console.print(Panel(
        f"[bold white]{name}  —  AUTO: PER-COURSE LEARNING TIME[/bold white]\n"
        "[dim]Script clicks each student row automatically. Hands off the browser.[/dim]\n\n"
        "  Watch for [green]📚 Per-course[/green] lines — one per student\n"
        "  Takes ~2 minutes for ~75 students",
        title="🤖  Auto-capture", style="bold green", padding=(1,4)
    ))
    await _click_all_students(page, captured)

    # CAPTURE 3
    console.print(Panel(
        f"[bold white]{name}  —  CAPTURE 3: SKILLS TAB[/bold white]\n\n"
        "  1️⃣   Click [bold cyan]'Skills'[/bold cyan] tab\n"
        "  2️⃣   Dropdown → each class → wait for [green]✅ Class mastery![/green]\n"
        "  3️⃣   Repeat every class\n\n"
        "  ✅   Press [bold]ENTER[/bold] when all done",
        title="📊  Capture 3 / 4", style="bold yellow", padding=(1,4)
    ))
    await loop.run_in_executor(None, input)

    # CAPTURE 4
    console.print(Panel(
        f"[bold white]{name}  —  CAPTURE 4: MASTERY TAB[/bold white]\n\n"
        "  1️⃣   Click [bold cyan]'Mastery'[/bold cyan] tab\n"
        "  2️⃣   Each class → wait → repeat\n\n"
        "  ✅   Press [bold]ENTER[/bold] when done",
        title="📊  Capture 4 / 4", style="bold yellow", padding=(1,4)
    ))
    await loop.run_in_executor(None, input)

    gps    = sum(1 for c in captured if "GetProgressByStudent" in c.get("url",""))
    skills = sum(1 for c in captured if "SkillsQuery" in c.get("url",""))
    course = sum(1 for c in captured if "GetProgressByCourseForStudent" in c.get("url",""))
    console.print(f"  [dim]Activity: {gps} | Mastery: {skills} | Per-course: {course}[/dim]")

    page.remove_listener("response", on_response)

    # MERGE + SAVE
    combined = existing + captured
    seen, merged = set(), []
    for item in combined:
        n = item.get("url","").split("/graphql/")[-1].split("?")[0]
        if "GetProgressByStudent" in n:
            report = item.get("body",{}).get("data",{}).get("teacherOverviewByStudentReport",{})
            di = report.get("dateInfo",{})
            h  = hash(f"GPS__{di.get('from','')}_{di.get('upTo','')}")
        elif "GetProgressByCourseForStudent" in n:
            kaid_tag = next((p.split("=")[1] for p in item.get("url","").split("&") if p.startswith("_student=")), "")
            report = item.get("body",{}).get("data",{}).get("teacherOverviewByCourseForStudentReport",{})
            rows = report.get("rows",[])
            # use first course title + row count as unique signature
            first_title = (rows[0].get("course") or {}).get("translatedTitle","") if rows else ""
            first_mins = str((rows[0].get("info") or {}).get("minutes",0)) if rows else ""
            h = hash(f"COURSE__{kaid_tag}__{len(rows)}__{first_title}__{first_mins}")
        elif "SkillsQuery" in n:
            report = item.get("body",{}).get("data",{}).get("teacherOverallProgressReport",{})
            levels = report.get("skillsLevels",[])
            h = hash(f"SKILLS__{len(levels)}__{levels[0].get('skillId','') if levels else ''}")
        else:
            h = hash(json.dumps(item.get("body",{}), sort_keys=True)[:300])
        if h not in seen:
            seen.add(h); merged.append(item)

    with open(raw,"w",encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)

    gps_t    = sum(1 for c in merged if "GetProgressByStudent" in c.get("url",""))
    skills_t = sum(1 for c in merged if "SkillsQuery" in c.get("url",""))
    course_t = sum(1 for c in merged if "GetProgressByCourseForStudent" in c.get("url",""))
    console.print(f"\n[green]✓ {name}: {len(merged)} responses → {raw}[/green]")
    console.print(f"[green]  Activity: {gps_t} | Mastery: {skills_t} | Per-course: {course_t}[/green]")
    if course_t == 0:
        console.print("[yellow]  ⚠ No per-course time captured (selector may differ)[/yellow]")
    return gps_t, skills_t, course_t


async def run():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        ctx  = await browser.new_context(viewport={"width":1440,"height":900})
        page = await ctx.new_page()
        loop = asyncio.get_event_loop()

        console.print("\n[yellow]🔑  Log in...[/yellow]")
        await page.goto(f"{BASE}/login", wait_until="domcontentloaded")
        await page.wait_for_function(
            "() => !window.location.pathname.includes('/login')",
            timeout=120_000
        )
        console.print("[green]✓  Logged in![/green]\n")

        for i, cls in enumerate(CLASSES):
            console.print(f"\n[bold blue]━━━  Class {i+1}/{len(CLASSES)}: {cls['name']}  ━━━[/bold blue]")
            await capture_class(page, cls, loop)

        await browser.close()

    console.print(Panel(
        "[bold green]✅  Done!\n\nRun:\n  python main.py\n  python upload_to_sheets.py[/bold green]",
        style="green"
    ))

if __name__ == "__main__":
    asyncio.run(run())
