# KA Scraper — Khan Academy Student Report Generator

Automates monthly student performance reporting from the Khan Academy teacher dashboard. Captures API responses via a Playwright-controlled browser, parses them, and generates formatted Excel files and Google Sheets — one per class.

---

## What it produces

Each report has 3 sheets:

| Sheet | Contents |
|-------|----------|
| **Lifetime Performance** | Per-student, per-class: time spent (mins), mastered / proficient / familiar / attempted / not started / % completed |
| **Monthly Performance** | Last 30 days: learning minutes, skills added, leveled up, worked on |
| **Activity - Lifetime** | Raw KA columns: learning minutes, skills worked on, leveled up, mastered, proficient |

---

## Architecture

```
manual_capture.py   →   raw_<classid>.json   →   main.py   →   Class2030_July.xlsx
                                                              →   upload_to_sheets.py  →  Google Sheets
```

| File | Role |
|------|------|
| `config.py` | Class IDs and names |
| `manual_capture.py` | Opens browser via Playwright, intercepts KA GraphQL responses, saves to JSON |
| `parser.py` | Extracts students, per-course time, mastery counts from raw JSON |
| `exporter.py` | Builds formatted Excel with openpyxl |
| `main.py` | Orchestrates parser → exporter for each class |
| `upload_to_sheets.py` | Pushes same data to Google Sheets via Drive API |

---

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
```

For Google Sheets upload (optional):
1. Go to [console.cloud.google.com](https://console.cloud.google.com) → create a project
2. Enable **Google Sheets API** + **Google Drive API**
3. Credentials → OAuth 2.0 Client ID → Desktop App → download JSON → rename to `credentials.json`
4. Place `credentials.json` in this folder

---

## Usage

Every month, run 3 commands:

```bash
python manual_capture.py    # Step 1: capture data (you drive the browser)
python main.py              # Step 2: generate Excel files
python upload_to_sheets.py  # Step 3: push to Google Sheets (optional)
```

### What to do in the browser

The browser opens automatically. For each class, do 5 captures in order:

| # | What | How |
|---|------|-----|
| 1 | Last 30 days | Activity overview → leave date as "Last 30 days" → wait for ✅ → Enter |
| 2 | Previous 30 days | Date button → Custom range → dates shown on screen → Apply → wait → Enter |
| 3 | Lifetime | Date button → Custom range → 01/01/2026 to today → Apply → wait → Enter |
| 4 | Skills tab | Click "Skills" → select each class from dropdown → wait for ✅ each time → Enter when ALL done |
| 5 | Mastery tab | Click "Mastery" → select each class → wait → Enter |

---

## Adding a new class

Add one line to `config.py`:

```python
CLASSES = [
    {"id": "HABZQWM5", "name": "Vidya Class 2030"},
    {"id": "87QQ2KK7",  "name": "Vidya Class 2033"},
    {"id": "ABCD1234",  "name": "Vidya Class 2034"},  # ← new
]
```

Output files are named automatically: `Class2034_July.xlsx`, `Class2034_July` in Sheets.

## Adding a new course (Class 10, 11, 12...)

Nothing to change. The scraper picks up courses from the API automatically. The normalizer handles any title format:

- `"NCERT Math Class 10 (New)"` → `Class 10`
- `"in-in-class-12th-math-cbse"` → `Class 12`

---

## Technical Challenges

Building this was non-trivial. KA's teacher dashboard has no public API — everything goes through internal GraphQL endpoints. Here's what had to be solved:

### 1. Intercepting GraphQL responses
KA uses a single `/api/internal/graphql/` endpoint with the query name as a URL suffix. Playwright's `page.on("response", ...)` listener was used to intercept and save responses by query name (`GetProgressByStudent`, `SkillsQuery`, `GetProgressByCourseForStudent`, etc.).

### 2. JS `.click()` bypasses Playwright's response listener
To auto-expand all 57+ student rows (per-course data), buttons had to be clicked via `page.evaluate()` (JS evaluate). But JS-triggered clicks don't fire Playwright's Python-side response listener. Fix: register a dedicated `page.on("response", on_course_response)` listener **before** the JS evaluate runs, not after.

### 3. Kaid tagging for per-course responses
Per-course responses (`GetProgressByCourseForStudent`) have no student identifier in the URL — KA just fires one per student click. Fix: extract student names from the DOM rows before clicking, match names to kaids via the kaid map, then tag each captured response with `&_student=kaid` in the URL for later lookup.

### 4. Deduplication hash collisions
The merge/dedup logic hashed responses by URL. All per-course items had identical URLs (no kaid, no distinguishing param), so 114 captures collapsed to 7. Fix: include `first_title + first_mins` from the response body in the hash so each student's response is unique.

### 5. Course name normalization
KA returns course titles in multiple formats depending on the endpoint:
- Full title: `"NCERT Math Class 7 (New)"`
- Slug: `"in-in-class-2nd-math-cbse"`
- Ordinal: `"NCERT Math Class 1st"`

All formats are normalized to `"Class N"` via regex + ordinal word map so lookups work consistently across all data sources.

### 6. SkillsQuery has no course name
The `SkillsQuery` response contains mastery counts per student but no course identifier — KA just fires one per dropdown selection. Initially, course names were assigned by matching response index to a `course_titles` list. This broke because the list had duplicates (slugs + full names both normalizing to the same class). Fix: build `all_courses` from actual keys in `per_course_time` (which does have course names), then map SkillsQuery responses by index against that deduplicated sorted list.

### 7. Per-course time showing 0 in Excel
`per_course_time` was parsed and populated correctly, but the Excel exporter wrote `time_spent_mins` only for the first course row per student (`if first else ""`). All other courses showed blank/0. Fix: write the value for every row.

### 8. Google Sheets upload to shared folder
`drive.files().create()` returns 404 when the target folder is in another user's Drive, even with Editor access. Fix: add `supportsAllDrives=True` to the API call.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Time Spent = 0 for all classes | Capture 3 (Lifetime) not done — rerun |
| Skills Added = 0 | Capture 1 (Last 30 days) missing — rerun |
| Class names not normalized | Capture 4 (Skills tab) didn't fire — check for ✅ lines |
| `raw_XXXXX.json not found` | Run `manual_capture.py` first |
| Google Sheets 404 | Folder is in another account's Drive — `supportsAllDrives=True` needed (already set) |
| Google Sheets 403 | Your OAuth account doesn't have Editor access to the folder |

---

## Notes

- `credentials.json` and `token.json` are gitignored — never commit these
- `raw_*.json` files are gitignored — they contain student data
- Output `.xlsx` files are gitignored — generated on each run
