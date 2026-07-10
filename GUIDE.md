# Khan Academy VMC Scraper — Complete Guide

## What this does
Pulls student data from your KA teacher dashboard and generates Excel/Google Sheets reports with:
- **Lifetime Performance**: Class-wise mastery (Mastered/Proficient/Familiar/Attempted/Not Started/%) per student
- **Monthly Performance**: Learning minutes + Skills added this month per student
- **Raw Activity sheets**: Exact KA columns (Learning minutes, Skills worked on, etc.)

---

## Every month — 3 commands

```bash
python manual_capture.py   # Step 1: capture data (you drive the browser)
python main.py             # Step 2: generate Excel files
python upload_to_sheets.py # Step 3: push to Google Sheets (optional)
```

---

## What to do in the browser (manual_capture.py)

The browser opens automatically. For each class, do 5 captures:

| # | What | How |
|---|------|-----|
| 1 | Last 30 days | Click "Activity overview" sidebar → leave date as "Last 30 days" → wait for ✅ → Enter |
| 2 | Previous 30 days | Date button → Custom range → dates shown on screen → Apply → wait for ✅ → Enter |
| 3 | Lifetime | Date button → Custom range → 01/01/2026 to today → Apply → wait for ✅ → Enter |
| 4 | Skills tab | Click "Skills" tab → select each class from dropdown → wait for ✅ each time → Enter when ALL done |
| 5 | Mastery tab | Click "Mastery" tab → select each class from dropdown → wait → Enter |

---

## Adding a new class of students

**Step 1**: Get the class signup code from KA
- Go to your new class → Settings → the 8-character code (e.g. `ABCD1234`)

**Step 2**: Add to `config.py`:
```python
CLASSES = [
    {"id": "HABZQWM5", "name": "Vidya Class 2030"},
    {"id": "87QQ2KK7",  "name": "Vidya Class 2033"},
    {"id": "ABCD1234",  "name": "Vidya Class 2034"},  # ← new
]
```
Output files are named automatically: `Class2034_July.xlsx`, `Class2034_July` in Sheets, etc.

**Step 3**: Run normally:
```bash
python manual_capture.py
python main.py
```
The script will open the browser and walk you through capturing the new class automatically.

---

## Adding a new course (e.g. Class 10, Class 11, Class 12)

**Nothing to change in code.** The scraper picks up courses automatically.

When you run `manual_capture.py`:
- In **Capture 4** (Skills tab), the new class will appear in the dropdown
- Just select it like the others → wait for ✅
- It will be named "Class 10", "Class 11" etc. automatically

The class name normalizer handles:
- "NCERT Math Class 10 (New)" → **Class 10**
- "NCERT Math Class 11" → **Class 11**
- "in-in-class-12th-math-cbse" → **Class 12**

---

## Google Sheets setup (one time, free)

```bash
pip install gspread google-api-python-client google-auth-oauthlib
```

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a project → Enable **Google Sheets API** + **Google Drive API**
3. Credentials → **OAuth 2.0 Client ID** → Desktop App → Download JSON
4. Rename to `credentials.json` → put in this folder
5. Run `python upload_to_sheets.py` → browser opens once → sign in → done

After first sign-in it saves `token.json` — future runs need no browser.

---

## File reference

| File | Purpose | Edit? |
|------|---------|-------|
| `config.py` | Class IDs + names | ✅ When adding classes |
| `manual_capture.py` | Opens browser, guides through captures | ❌ |
| `main.py` | Generates Excel from raw data | ❌ |
| `parser.py` | Extracts data from API responses | ❌ |
| `exporter.py` | Builds Excel formatting | ❌ |
| `upload_to_sheets.py` | Pushes to Google Sheets | ❌ |
| `raw_HABZQWM5.json` | Cached data for Class 2030 | ❌ (auto) |
| `raw_87QQ2KK7.json` | Cached data for Class 2033 | ❌ (auto) |
| `credentials.json` | Google OAuth (you download) | ❌ |
| `token.json` | Google auth token (auto-saved) | ❌ |

---

## Data explanation

### Lifetime Performance
- **Time Spent (Minutes)**: Total learning minutes since Jan 2026
- **Mastered/Proficient/Familiar/Attempted**: Current mastery state per class (from Skills tab)
- **Not Started**: Total skills in class minus those worked on
- **% Completed**: (Mastered + Proficient) / Total skills × 100

### Monthly Performance (Last 30 days)
- **Learning Minutes**: Time spent on KA in the last 30 days
- **Skills Added (M+P)**: Skills gained to Mastered or Proficient level this month
- **→ Mastered / → Proficient**: Breakdown of skills added

### Why "Skills Added" doesn't use subtraction
KA's API returns within-period counts (skills gained IN those 30 days), not cumulative totals.
So Skills Added = current month's mastered + proficient directly. No previous period needed.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Class names show "NCERT Math Class 7 (New)" | Did capture 4 (Skills tab) fire? Check for ✅ Class mastery! lines |
| Skills Added = 0 for all | Capture 1 (Last 30 days) not captured — rerun |
| Time Spent = 0 | Capture 3 (Lifetime) not done — rerun |
| "raw_XXXXX.json not found" | Run `manual_capture.py` first |
| Google Sheets fails | Check `credentials.json` exists in folder |
