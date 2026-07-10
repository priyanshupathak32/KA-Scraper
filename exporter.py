"""
exporter.py — Fixed
  - Lifetime: time_spent_mins as number (minutes), not hours
  - 4 sheets: Lifetime | Monthly | Activity-Lifetime | Activity-Last30Days
"""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import ColorScaleRule
from datetime import datetime
from rich.console import Console
console = Console()

NAVY    = "1F3864"
TITLE_BG= "0F2044"
WHITE   = "FFFFFF"
ALT1    = "EEF2F7"
ALT2    = "F8F9FB"
BORDER  = "BFC9D4"
GREEN   = "E2EFDA"
AMBER   = "FFF2CC"
THICK   = "999999"

def _bd():
    s = Side(border_style="thin", color=BORDER)
    return Border(left=s, right=s, top=s, bottom=s)

def _thick_bottom():
    thin  = Side(border_style="thin",   color=BORDER)
    thick = Side(border_style="medium", color=THICK)
    return Border(left=thin, right=thin, top=thin, bottom=thick)

def _hdr(ws, row, col, value, width=14):
    c = ws.cell(row=row, column=col, value=value)
    c.font      = Font(bold=True, color=WHITE, size=9)
    c.fill      = PatternFill("solid", fgColor=NAVY)
    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    c.border    = _bd()
    ws.column_dimensions[get_column_letter(col)].width = width

def _title(ws, text, ncols, subtitle=""):
    ws.row_dimensions[1].height = 36
    ws.merge_cells(f"A1:{get_column_letter(ncols)}1")
    c = ws.cell(1, 1, value=text)
    c.font = Font(bold=True, size=14, color=WHITE)
    c.fill = PatternFill("solid", fgColor=TITLE_BG)
    c.alignment = Alignment(horizontal="center", vertical="center")
    if subtitle:
        ws.row_dimensions[2].height = 18
        ws.merge_cells(f"A2:{get_column_letter(ncols)}2")
        c2 = ws.cell(2, 1, value=subtitle)
        c2.font = Font(italic=True, size=9, color="888888")
        c2.alignment = Alignment(horizontal="center")

def _cscale(ws, col, r1, r2):
    ws.conditional_formatting.add(f"{col}{r1}:{col}{r2}", ColorScaleRule(
        start_type="min", start_color="FF5252",
        mid_type="percentile", mid_value=50, mid_color="FFD966",
        end_type="max", end_color="70AD47"))

def _cell(ws, row, col, value, fill_hex=None, bold=False, align="center", size=9):
    c = ws.cell(row=row, column=col, value=value)
    c.font   = Font(size=size, bold=bold)
    c.border = _bd()
    c.alignment = Alignment(horizontal=align, vertical="center")
    if fill_hex:
        c.fill = PatternFill("solid", fgColor=fill_hex)
    return c


# ── SHEET 1: LIFETIME PERFORMANCE ────────────────────────────────────────────

def _write_lifetime(wb, records, date_str):
    ws = wb.create_sheet("Lifetime Performance")

    # Column definitions: (header, width)
    COLS = [
        ("S.No",                  5),
        ("Name",                 24),
        ("VMC Roll No",          13),
        ("Class",                22),   # ← actual class name (NCERT Math Class X)
        ("Time Spent\n(Minutes)", 13),  # ← minutes as number
        ("Mastered",             11),
        ("Proficient",           11),
        ("Familiar",             11),
        ("Attempted",            11),
        ("Not Started",          12),
        ("% Completed",          12),
    ]
    nc = len(COLS)
    _title(ws, "Lifetime Performance  (Jan 2026 → Today)", nc,
           f"Generated: {date_str}  ·  Time Spent = total learning minutes  ·  Class-wise mastery")
    ws.row_dimensions[3].height = 30
    for i, (label, width) in enumerate(COLS, 1):
        _hdr(ws, 3, i, label, width)
    ws.freeze_panes = "A4"

    if not records:
        ws.cell(4, 1, "No data. Run manual_capture.py first.")
        return

    from itertools import groupby
    sno = 0
    row_num = 4
    group_toggle = True

    for name, grp in groupby(records, key=lambda r: r.get("name","")):
        grp_list = list(grp)
        fill_hex = ALT1 if group_toggle else ALT2
        group_toggle = not group_toggle

        for gi, r in enumerate(grp_list):
            sno += 1
            first = (gi == 0)
            last  = (gi == len(grp_list) - 1)

            _cell(ws, row_num, 1,  sno,                              fill_hex)
            _cell(ws, row_num, 2,  r["name"] if first else "",        fill_hex, align="left")
            _cell(ws, row_num, 3,  r["vmc_roll_no"] if first else "", fill_hex)
            _cell(ws, row_num, 4,  r.get("course",""),                fill_hex, align="left")
            _cell(ws, row_num, 5,  r.get("time_spent_mins",0),                   fill_hex)
            _cell(ws, row_num, 6,  r.get("mastered",0),               GREEN if r.get("mastered",0)>0 else fill_hex)
            _cell(ws, row_num, 7,  r.get("proficient",0),             fill_hex)
            _cell(ws, row_num, 8,  r.get("familiar",0),               fill_hex)
            _cell(ws, row_num, 9,  r.get("attempted",0),              fill_hex)
            _cell(ws, row_num, 10, r.get("not_started",0),            fill_hex)
            pct = r.get("pct_completed",0)
            _cell(ws, row_num, 11, round(pct,1),
                  GREEN if pct>=80 else (AMBER if pct>=50 else fill_hex))

            # Thick bottom border at end of each student group
            if last:
                for col in range(1, nc+1):
                    ws.cell(row_num, col).border = _thick_bottom()

            row_num += 1

    if row_num > 4:
        _cscale(ws, "E", 4, row_num-1)   # time mins
        _cscale(ws, "K", 4, row_num-1)   # % completed

    console.print(f"  [green]✓[/green] Lifetime Performance: {row_num-4} rows")


# ── SHEET 2: MONTHLY PERFORMANCE ─────────────────────────────────────────────

def _write_monthly(wb, records, date_str):
    ws = wb.create_sheet("Monthly Performance")
    period = records[0].get("period","Last 30 days") if records else "Last 30 days"
    COLS = [
        ("S.No",                5),
        ("Name",               24),
        ("VMC Roll No",        13),
        ("Learning\nMinutes",  13),
        ("Skills Added\n(M+P)",13),
        ("→ Mastered",         11),
        ("→ Proficient",       11),
        ("Skills\nWorked On", 13),
        ("Skills\nLeveled Up",13),
        ("Skills to\nProf+",  12),
        ("Familiar",           11),
        ("Attempted",          11),
    ]
    nc = len(COLS)
    _title(ws, f"Monthly Performance  ({period})", nc,
           f"Generated: {date_str}  ·  All students  ·  0 = no activity this month")
    ws.row_dimensions[3].height = 30
    for i, (label, width) in enumerate(COLS, 1):
        _hdr(ws, 3, i, label, width)
    ws.freeze_panes = "A4"

    if not records:
        ws.cell(4, 1, "No data.")
        return

    for i, r in enumerate(records, 1):
        row  = i + 3
        fill = ALT1 if i % 2 == 0 else "FFFFFF"
        lm   = r.get("learning_minutes", 0)
        sa   = r.get("skills_added", 0)
        _cell(ws, row, 1,  i,                              fill)
        _cell(ws, row, 2,  r.get("name",""),               fill, align="left")
        _cell(ws, row, 3,  r.get("vmc_roll_no",""),        fill)
        _cell(ws, row, 4,  round(lm,1),                    GREEN if lm>0 else fill)
        _cell(ws, row, 5,  sa,                             GREEN if sa>0 else fill)
        _cell(ws, row, 6,  r.get("mastered",0),            fill)
        _cell(ws, row, 7,  r.get("proficient",0),          fill)
        _cell(ws, row, 8,  r.get("skills_worked_on",0),    fill)
        _cell(ws, row, 9,  r.get("skills_leveled_up",0),   fill)
        _cell(ws, row, 10, r.get("skills_to_prof",0),      fill)
        _cell(ws, row, 11, r.get("familiar",0),            fill)
        _cell(ws, row, 12, r.get("attempted",0),           fill)

    if len(records) > 0:
        _cscale(ws, "D", 4, len(records)+3)
        _cscale(ws, "E", 4, len(records)+3)

    console.print(f"  [green]✓[/green] Monthly Performance: {len(records)} rows")


def _write_raw(wb, records, sheet_name, subtitle, date_str):
    ws = wb.create_sheet(sheet_name)
    COLS = [
        ("S.No",              5),
        ("Name",             24),
        ("VMC Roll No",      13),
        ("Learning\nMinutes",13),
        ("Skills\nWorked On",13),
        ("Skills\nLeveled Up",13),
        ("Skills to\nProf+", 12),
        ("Mastered",         11),
        ("Proficient",       11),
        ("Familiar",         11),
        ("Attempted",        11),
    ]
    nc = len(COLS)
    _title(ws, sheet_name, nc, f"Generated: {date_str}  ·  {subtitle}")
    ws.row_dimensions[3].height = 30
    for i, (label, width) in enumerate(COLS, 1):
        _hdr(ws, 3, i, label, width)
    ws.freeze_panes = "A4"

    if not records:
        ws.cell(4, 1, "No data.")
        return

    for i, r in enumerate(records, 1):
        row  = i + 3
        fill = ALT1 if i % 2 == 0 else "FFFFFF"
        lm   = r.get("learning_minutes", 0)
        _cell(ws, row, 1,  i,                         fill)
        _cell(ws, row, 2,  r.get("name",""),           fill, align="left")
        _cell(ws, row, 3,  r.get("vmc_roll_no",""),    fill)
        _cell(ws, row, 4,  round(lm,1),                GREEN if lm>0 else fill)
        _cell(ws, row, 5,  r.get("skills_worked_on",0),fill)
        _cell(ws, row, 6,  r.get("skills_leveled_up",0),fill)
        _cell(ws, row, 7,  r.get("skills_to_prof",0),  fill)
        _cell(ws, row, 8,  r.get("mastered",0),        GREEN if r.get("mastered",0)>0 else fill)
        _cell(ws, row, 9,  r.get("proficient",0),      fill)
        _cell(ws, row, 10, r.get("familiar",0),        fill)
        _cell(ws, row, 11, r.get("attempted",0),       fill)

    if len(records) > 0:
        _cscale(ws, "D", 4, len(records)+3)

    console.print(f"  [green]✓[/green] {sheet_name}: {len(records)} rows")


# ── GPS raw helper ────────────────────────────────────────────────────────────

def _gps_raw(captured, span_min, span_max):
    from parser import _build_kaid_map
    kaid_map = _build_kaid_map(captured)
    best, best_span = {}, -1
    for item in captured:
        if "GetProgressByStudent" not in item.get("url",""): continue
        data   = item.get("body",{}).get("data",{})
        report = data.get("teacherOverviewByStudentReport") or {}
        di     = report.get("dateInfo") or {}
        try:
            from datetime import datetime
            span = (datetime.strptime(di.get("upTo","2026-01-01"),"%Y-%m-%d") -
                    datetime.strptime(di.get("from","2026-01-01"),"%Y-%m-%d")).days
        except: span = 0
        if span_min <= span <= span_max and span > best_span:
            best_span = span
            best = {(row.get("user") or {}).get("kaid",""): row.get("info") or {}
                    for row in report.get("rows",[])
                    if (row.get("user") or {}).get("kaid","")}
    records = []
    for kaid in sorted(kaid_map, key=lambda k: kaid_map.get(k,{}).get("name",k)):
        stu = kaid_map.get(kaid,{}); info = best.get(kaid,{})
        records.append({
            "name":             stu.get("name",kaid),
            "vmc_roll_no":      stu.get("vmc_roll_no",""),
            "learning_minutes": round(float(info.get("minutes") or 0),1),
            "skills_worked_on": int(info.get("workedOn") or 0),
            "skills_leveled_up":int(info.get("leveledUp") or 0),
            "skills_to_prof":   int(info.get("leveledToProficient") or 0),
            "mastered":         int(info.get("mastered") or 0),
            "proficient":       int(info.get("proficient") or 0),
            "familiar":         int(info.get("familiar") or 0),
            "attempted":        int(info.get("attempted") or 0),
        })
    return records, best_span


# ── MAIN ──────────────────────────────────────────────────────────────────────

def export_to_excel(lifetime, monthly, captured, output_path):
    wb  = Workbook()
    wb.remove(wb.active)
    now = datetime.now().strftime("%d %b %Y, %H:%M")

    console.print("\n[bold]Building Excel (4 sheets)...[/bold]")

    _write_lifetime(wb, lifetime, now)
    _write_monthly(wb, monthly,  now)

    lt_raw, lt_span = _gps_raw(captured, 61, 9999)
    _write_raw(wb, lt_raw, "Activity - Lifetime", f"Jan 2026 → Today ({lt_span}d)", now)
    # Activity - Last 30 Days removed: columns merged into Monthly Performance sheet

    wb.save(output_path)
    console.print(f"[bold green]✅  Saved → {output_path}[/bold green]")
