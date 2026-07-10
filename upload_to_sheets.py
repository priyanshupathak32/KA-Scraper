"""
upload_to_sheets.py — FREE via Google OAuth
"""

import json, os, sys
from datetime import datetime
from rich.console import Console
from config import CLASSES

console = Console()
CREDS  = "credentials.json"
TOKEN  = "token.json"
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

FOLDER_ID = "14Y-v_V9ms5tcnKgy0o878CI2qpnEIoxv"

NAVY_RGB = {"red": 0.122, "green": 0.220, "blue": 0.392}
WHITE_RGB = {"red": 1, "green": 1, "blue": 1}
ALT1_RGB  = {"red": 0.933, "green": 0.949, "blue": 0.969}


def get_creds():
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request

    creds = None
    if os.path.exists(TOKEN):
        creds = Credentials.from_authorized_user_file(TOKEN, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDS):
                console.print("[red]credentials.json not found![/red]")
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(CREDS, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN, "w") as f:
            f.write(creds.to_json())
    return creds


def write_sheet(svc, ss_id, title, headers, rows, widths=None):
    ss = svc.spreadsheets().get(spreadsheetId=ss_id).execute()
    existing = {s["properties"]["title"]: s["properties"]["sheetId"]
                for s in ss.get("sheets", [])}

    if title in existing:
        sheet_id = existing[title]
        svc.spreadsheets().values().clear(spreadsheetId=ss_id, range=title).execute()
    else:
        r = svc.spreadsheets().batchUpdate(spreadsheetId=ss_id, body={
            "requests": [{"addSheet": {"properties": {"title": title}}}]
        }).execute()
        sheet_id = r["replies"][0]["addSheet"]["properties"]["sheetId"]

    svc.spreadsheets().values().update(
        spreadsheetId=ss_id,
        range=f"{title}!A1",
        valueInputOption="RAW",
        body={"values": [headers] + rows}
    ).execute()

    requests = [
        {
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
                "cell": {"userEnteredFormat": {
                    "backgroundColor": NAVY_RGB,
                    "textFormat": {"bold": True, "foregroundColor": WHITE_RGB},
                    "horizontalAlignment": "CENTER",
                }},
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)"
            }
        },
        {
            "updateSheetProperties": {
                "properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
                "fields": "gridProperties.frozenRowCount"
            }
        }
    ]

    for i in range(len(rows)):
        if i % 2 == 0:
            requests.append({
                "repeatCell": {
                    "range": {"sheetId": sheet_id, "startRowIndex": i+1, "endRowIndex": i+2},
                    "cell": {"userEnteredFormat": {"backgroundColor": ALT1_RGB}},
                    "fields": "userEnteredFormat.backgroundColor"
                }
            })

    if widths:
        for ci, w in enumerate(widths):
            requests.append({
                "updateDimensionProperties": {
                    "range": {"sheetId": sheet_id, "dimension": "COLUMNS",
                              "startIndex": ci, "endIndex": ci+1},
                    "properties": {"pixelSize": w},
                    "fields": "pixelSize"
                }
            })

    svc.spreadsheets().batchUpdate(spreadsheetId=ss_id, body={"requests": requests}).execute()
    console.print(f"    [green]✓[/green] {title}: {len(rows)} rows")


def upload_class(svc, drive, cls, date_str):
    class_id   = cls["id"]
    class_name = cls["name"]
    raw_path   = f"raw_{class_id}.json"

    if not os.path.exists(raw_path):
        console.print(f"[yellow]⚠ {raw_path} not found[/yellow]")
        return

    with open(raw_path) as f:
        captured = json.load(f)

    from parser import (extract_student_list, extract_lifetime_performance,
                        extract_monthly_performance, _build_kaid_map)
    from exporter import _gps_raw

    students = extract_student_list(captured)
    lifetime = extract_lifetime_performance(captured, students)
    monthly  = extract_monthly_performance(captured, students)

    # File name matches Excel: Class2030_July
    month_str = datetime.now().strftime("%B")
    slug      = class_name.replace(" ", "").replace("Vidya", "")
    title     = f"{slug}_{month_str}"

    file  = drive.files().create(
        body={
            "name": title,
            "mimeType": "application/vnd.google-apps.spreadsheet",
            "parents": [FOLDER_ID],
        },
        fields="id",
        supportsAllDrives=True
    ).execute()
    ss_id = file["id"]
    url   = f"https://docs.google.com/spreadsheets/d/{ss_id}"
    console.print(f"  Created: [cyan]{url}[/cyan]")

    # ── Sheet 1: Lifetime Performance (matches Excel exactly) ──
    lt_headers = ["S.No", "Name", "VMC Roll No", "Class", "Time Spent (Minutes)",
                  "Mastered", "Proficient", "Familiar", "Attempted", "Not Started", "% Completed"]
    lt_rows, sno, prev = [], 0, None
    for r in lifetime:
        sno += 1
        first = (r["name"] != prev)
        lt_rows.append([
            sno,
            r["name"] if first else "",
            r["vmc_roll_no"] if first else "",
            r.get("course", ""),
            r.get("time_spent_mins", 0),
            r.get("mastered", 0), r.get("proficient", 0),
            r.get("familiar", 0), r.get("attempted", 0),
            r.get("not_started", 0), round(r.get("pct_completed", 0), 1),
        ])
        prev = r["name"]
    write_sheet(svc, ss_id, "Lifetime Performance", lt_headers, lt_rows,
                widths=[50, 200, 110, 130, 120, 90, 90, 90, 90, 100, 110])

    # ── Sheet 2: Monthly Performance (matches Excel exactly) ──
    period = monthly[0].get("period", "Last 30 days") if monthly else "Last 30 days"
    mo_headers = ["S.No", "Name", "VMC Roll No", "Learning Minutes",
                  "Skills Added (M+P)", "→ Mastered", "→ Proficient",
                  "Skills Worked On", "Skills Leveled Up", "Skills to Prof+",
                  "Familiar", "Attempted"]
    mo_rows = [[
        i+1, r["name"], r["vmc_roll_no"],
        round(r["learning_minutes"], 1), r["skills_added"],
        r["mastered"], r["proficient"],
        r["skills_worked_on"], r["skills_leveled_up"], r["skills_to_prof"],
        r["familiar"], r["attempted"],
    ] for i, r in enumerate(monthly)]
    write_sheet(svc, ss_id, f"Monthly Performance  ({period})", mo_headers, mo_rows,
                widths=[50, 200, 110, 130, 130, 100, 100, 120, 120, 110, 90, 90])

    # ── Sheet 3: Activity - Lifetime (matches Excel exactly) ──
    lt_raw, lt_span = _gps_raw(captured, 61, 9999)
    raw_headers = ["S.No", "Name", "VMC Roll No", "Learning Minutes", "Skills Worked On",
                   "Skills Leveled Up", "Skills to Prof+", "Mastered", "Proficient", "Familiar", "Attempted"]
    raw_rows = [[i+1, r["name"], r["vmc_roll_no"],
                 round(r["learning_minutes"], 1), r["skills_worked_on"],
                 r["skills_leveled_up"], r["skills_to_prof"],
                 r["mastered"], r["proficient"], r["familiar"], r["attempted"]]
                for i, r in enumerate(lt_raw)]
    write_sheet(svc, ss_id, "Activity - Lifetime", raw_headers, raw_rows,
                widths=[50, 200, 110, 130, 120, 120, 110, 90, 90, 90, 90])

    # Remove default Sheet1
    ss_info = svc.spreadsheets().get(spreadsheetId=ss_id).execute()
    for s in ss_info.get("sheets", []):
        if s["properties"]["title"] in ("Sheet1", "temp"):
            svc.spreadsheets().batchUpdate(spreadsheetId=ss_id, body={
                "requests": [{"deleteSheet": {"sheetId": s["properties"]["sheetId"]}}]
            }).execute()

    console.print(f"\n  [bold green]✅  Open: {url}[/bold green]")


def main():
    try:
        from googleapiclient.discovery import build
    except ImportError:
        console.print("[red]Run: pip install google-api-python-client google-auth-oauthlib[/red]")
        sys.exit(1)

    console.print("\n[yellow]🔑  Authorising Google...[/yellow]")
    creds = get_creds()
    svc   = build("sheets", "v4", credentials=creds)
    drive = build("drive",  "v3", credentials=creds)
    console.print("[green]✓  Authorised![/green]\n")

    date_str = datetime.now().strftime("%d %b %Y")
    for cls in CLASSES:
        console.print(f"[bold blue]━━━  {cls['name']}  ━━━[/bold blue]")
        upload_class(svc, drive, cls, date_str)


if __name__ == "__main__":
    main()