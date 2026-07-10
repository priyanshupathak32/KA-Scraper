"""
main.py — generates one Excel per class
Run AFTER manual_capture.py
"""
import asyncio, json, os, sys
from datetime import datetime
from rich.console import Console
from rich.panel import Panel

console = Console()


def raw_file(class_id: str) -> str:
    return f"raw_{class_id}.json"


async def run():
    console.print(Panel(
        "[bold white]Khan Academy → VMC Report[/bold white]\n"
        "[dim]Generating Excel for each class[/dim]",
        style="bold blue", padding=(1,4)
    ))

    try:
        from parser   import extract_student_list, extract_lifetime_performance, extract_monthly_performance
        from exporter import export_to_excel
        from config   import CLASSES
    except ImportError as e:
        console.print(f"[red]{e}[/red]"); sys.exit(1)

    for cls in CLASSES:
        class_id    = cls["id"]
        class_name  = cls["name"]
        month_str   = datetime.now().strftime("%B")   # e.g. "July"
        # "Vidya Class 2030" → "Class2030_July.xlsx"
        slug        = class_name.replace(" ", "").replace("Vidya", "")
        output_file = f"{slug}_{month_str}.xlsx"
        raw         = raw_file(class_id)

        console.print(f"\n[bold blue]━━━  {class_name}  ━━━[/bold blue]")

        if not os.path.exists(raw):
            console.print(f"[yellow]⚠ {raw} not found — run manual_capture.py first[/yellow]")
            continue

        with open(raw, encoding="utf-8") as f:
            captured = json.load(f)

        gps = sum(1 for c in captured if "GetProgressByStudent" in c.get("url",""))
        console.print(f"[dim]Loaded {len(captured)} responses | GPS: {gps}[/dim]")

        students = extract_student_list(captured)
        lifetime = extract_lifetime_performance(captured, students)
        monthly  = extract_monthly_performance(captured, students)

        console.print(f"  Students  : [cyan]{len(students)}[/cyan]")
        console.print(f"  Lifetime  : [cyan]{len(lifetime)}[/cyan] records")
        console.print(f"  Monthly   : [cyan]{len(monthly)}[/cyan] records")

        export_to_excel(lifetime, monthly, captured, output_file)
        console.print(f"[green]  ✅  Saved → {output_file}[/green]")


if __name__ == "__main__":
    asyncio.run(run())
