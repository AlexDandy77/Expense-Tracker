from __future__ import annotations
import argparse
import csv
import datetime as dt
import os
import sqlite3
import sys
from pathlib import Path
from typing import Optional, Iterable, Tuple

APP_DIR = Path(os.path.expanduser("~")) / ".expense_tracker"
DB_PATH = APP_DIR / "expenses.db"

# ---------- Utility ----------
def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            amount_cents INTEGER NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses(category);")
    conn.commit()


def parse_date(s: str) -> dt.date:
    return dt.datetime.fromisoformat(s)


def today_str() -> str:
    return dt.date.today().isoformat()


def money_to_cents(amount: str) -> int:
    try:
        x = round(float(amount) * 100)
        return int(x)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Invalid amount {amount}")


def cents_to_money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents//100}.{cents % 100:02d}"


def daterange_filter(start: Optional[str], end: Optional[str]) -> Tuple[str, list]:
    where = []
    params: list = []
    if start:
        where.append("date >= ?")
        params.append(start)
    if end:
        where.append("date <= ?")
        params.append(end)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    return clause, params

# ---------- Commands ----------
def cmd_init(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    print(f"Database ready at {DB_PATH}")


def cmd_add(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    date = args.date or today_str()
    _ = parse_date(date)
    amount_cents = money_to_cents(args.amount)
    with conn:
        cur = conn.execute(
            "INSERT INTO expenses (date, description, category, amount_cents) VALUES (?, ?, ?, ?)",
            (date, args.description, args.category, amount_cents),
        )
    print(f"Added expense id={cur.lastrowid}")


def _print_table(rows: Iterable[sqlite3.Row]) -> int:
    rows = list(rows)
    if not rows:
        print("(no rows)")
        return 0
        # width calc
    headers = ["id", "date", "description", "category", "amount"]
    table = []
    for r in rows:
        table.append([
            str(r["id"]),
            r["date"],
            r["description"],
            r["category"],
            cents_to_money(r["amount_cents"]),
        ])
    widths = [max(len(h), *(len(row[i]) for row in table)) for i, h in enumerate(headers)]

    def line(parts):
        return "  ".join(p.ljust(widths[i]) for i, p in enumerate(parts))

    print(line(headers))
    print(line(["-" * w for w in widths]))
    for row in table:
        print(line(row))
    return len(rows)


def cmd_list(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    clause, params = daterange_filter(args.start_date, args.end_date)
    if args.category:
        clause += (" AND " if clause else " WHERE ") + "LOWER(category) = LOWER(?)"
        params.append(args.category)
    sql = f"SELECT id, date, description, category, amount_cents FROM expenses{clause} ORDER BY date, id"
    rows = conn.execute(sql, params)
    count = _print_table(rows)
    if count and args.total:
        total = conn.execute(f"SELECT COALESCE(SUM(amount_cents), 0) AS s FROM expenses{clause}", params).fetchone()["s"]
        print("\nTotal:", cents_to_money(total))


def cmd_report(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    group = args.group
    if group == "month":
        strftime = "%Y-%m"
        label = "month"
    elif group == "week":
        pass
    else:
        print("Unknown group"); sys.exit(1)

    if group == "month":
        sql = """
              SELECT strftime('%Y-%m', date)        AS bucket,
                     COALESCE(SUM(amount_cents), 0) AS total
              FROM expenses
              GROUP BY bucket
              ORDER BY bucket; \
              """
        rows = list(conn.execute(sql))
        if not rows:
            print("(no data)"); return

        print("Total by month")
        print("bucket   total")
        print("------   -----")
        for r in rows:
            print(f"{r['bucket']:7} {cents_to_money(r['total'])}")
        if args.by_category:
            print("\nBy category within month:\n")
            sql2 = """
                   SELECT strftime('%Y-%m', date)        AS bucket, \
                          category,
                          COALESCE(SUM(amount_cents), 0) AS total
                   FROM expenses
                   GROUP BY bucket, category
                   ORDER BY bucket, LOWER(category); \
                   """
            rows2 = list(conn.execute(sql2))
            cur_bucket = None
            for r in rows2:
                if r["bucket"] != cur_bucket:
                    cur_bucket = r["bucket"]
                    print(f"{cur_bucket}")
                print(f"  {r['category']}: {cents_to_money(r['total'])}")
    else:
        rows = list(conn.execute("SELECT date, amount_cents, category FROM expenses ORDER BY date"))
        if not rows:
            print("(no data)"); return
        from collections import defaultdict
        buckets = defaultdict(int)
        buckets_cat = defaultdict(lambda: defaultdict(int))
        for r in rows:
            d = parse_date(r["date"])
            year, week, _ = d.isocalendar()
            key = f"{year}-W{week:02d}"
            buckets[key] += r["amount_cents"]
            if args.by_category:
                buckets_cat[key][r["category"]] += r["amount_cents"]

        print("Total by ISO week")
        print("bucket     total")
        print("---------  -----")
        for k in sorted(buckets):
            print(f"{k:10} {cents_to_money(buckets[k])}")
            if args.by_category:
                for cat, cents in sorted(buckets_cat[k].items(), key=lambda x: x[0].lower()):
                    print(f"  {cat}: {cents_to_money(cents)}")


def cmd_delete(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    with conn:
        cur = conn.execute("DELETE FROM expenses WHERE id = ?", (args.id,))
    if cur.rowcount == 0:
        print("No such id")
    else:
        print(f"Deleted id={args.id}")


def cmd_edit(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    updates = []
    params: list = []
    if args.date:
        _ = parse_date(args.date)
        updates.append("date = ?"); params.append(args.date)
    if args.description:
        updates.append("description = ?"); params.append(args.description)
    if args.category:
        updates.append("category = ?"); params.append(args.category)
    if args.amount is not None:
        updates.append("amount_cents = ?"); params.append(money_to_cents(args.amount))
    if not updates:
        print("Nothing to update")
        return
    params.append(args.id)
    with conn:
        cur = conn.execute(f"UPDATE expenses SET {', '.join(updates)} WHERE id = ?", params)
    if cur.rowcount == 0:
        print("No such id")
    else:
        print(f"Updated id={args.id}")


def cmd_export(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    clause, params = daterange_filter(args.start_date, args.end_date)
    if args.category:
        clause += (" AND " if clause else " WHERE ") + "LOWER(category) = LOWER(?)"
        params.append(args.category)
    rows = conn.execute(
        f"SELECT id, date, description, category, amount_cents FROM expenses{clause} ORDER BY date, id",
        params,
    )
    fieldnames = ["id", "date", "description", "category", "amount"]
    count = 0
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "id": r["id"],
                "date": r["date"],
                "description": r["description"],
                "category": r["category"],
                "amount": cents_to_money(r["amount_cents"]),
            })
            count += 1
    print(f"Exported {count} rows to {args.output}")


def cmd_import(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    fieldnames = {"date", "description", "category", "amount"}
    added = 0
    with open(args.input, "r", encoding="utf-8") as f, conn:
        reader = csv.DictReader(f)
        missing = fieldnames - set(reader.fieldnames or [])
        if missing:
            print(f"CSV missing columns: {sorted(missing)}")
            sys.exit(2)
        for row in reader:
            try:
                d = parse_date(row["date"]).isoformat()
                amount_cents = money_to_cents(row["amount"])
                conn.execute(
                    "INSERT INTO expenses (date, description, category, amount_cents) VALUES (?, ?, ?, ?)",
                    (d, row["description"], row["category"], amount_cents),
                )
                added += 1
            except Exception as e:
                print(f"Skipping row: {reader.line_num}: {e}")
    print(f"Imported {added} rows from {args.input}")


def cmd_balance(args: argparse.Namespace) -> None:
    conn = connect(); init_db(conn)
    clause, params = daterange_filter(args.start_date, args.end_date)
    if args.category:
        clause += (" AND " if clause else " WHERE ") + "LOWER(category) = LOWER(?)"
        params.append(args.category)
    row = conn.execute(f"SELECT COALESCE(SUM(amount_cents), 0) AS s FROM expenses{clause}", params).fetchone()
    total = row["s"]
    print(cents_to_money(total))


# ---------- Parser ----------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="expense",
        description="Track your expenses with SQLite. Amounts are positive for spending, negative for refunds/income."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="Initialize the database")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("add", help="Add a new expense")
    s.add_argument("-d", "--date", help="ISO date YYYY-MM-DD (default: today)")
    s.add_argument("-D", "--description", required=True, dest="description", help="What was it?")
    s.add_argument("-c", "--category", required=True, help="e.g., food, rent, transport")
    s.add_argument("-a", "--amount", required=True,
                   help="Amount like 12.50 (positive spending, negative refund/income)")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("list", help="List expenses")
    s.add_argument("--start-date", help="YYYY-MM-DD")
    s.add_argument("--end-date", help="YYYY-MM-DD")
    s.add_argument("-c", "--category", help="Filter by category (case-insensitive)")
    s.add_argument("--total", action="store_true", help="Show total at the end")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("report", help="Summaries (month/week) with optional per-category breakdown")
    s.add_argument("--group", choices=["month", "week"], default="month")
    s.add_argument("--by-category", action="store_true")
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("edit", help="Edit an expense by id")
    s.add_argument("id", type=int)
    s.add_argument("-d", "--date")
    s.add_argument("-D", "--description")
    s.add_argument("-c", "--category")
    s.add_argument("-a", "--amount", help="New amount like 10.00")
    s.set_defaults(func=cmd_edit)

    s = sub.add_parser("delete", help="Delete an expense by id")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_delete)

    s = sub.add_parser("export", help="Export to CSV")
    s.add_argument("-o", "--output", required=True, help="Path to CSV file")
    s.add_argument("--start-date")
    s.add_argument("--end-date")
    s.add_argument("-c", "--category")
    s.set_defaults(func=cmd_export)

    s = sub.add_parser("import", help="Import from CSV (columns: date, description, category, amount)")
    s.add_argument("-i", "--input", required=True, help="Path to CSV file")
    s.set_defaults(func=cmd_import)

    s = sub.add_parser("balance", help="Show total amount over a range/category")
    s.add_argument("--start-date")
    s.add_argument("--end-date")
    s.add_argument("-c", "--category")
    s.set_defaults(func=cmd_balance)

    return p


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if getattr(args, "start_date", None): parse_date(args.start_date)
        if getattr(args, "end_date", None): parse_date(args.end_date)
    except ValueError as e:
        parser.error(str(e))
    args.func(args)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())