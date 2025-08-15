# Expense Tracker (Python CLI)

A simple, dependency-free **Expense Tracker** built with Python and SQLite (https://roadmap.sh/projects/expense-tracker).

## Features
- Add, list, edit, and delete expenses
- Filter by date range and category
- Summaries by month or week
- CSV import/export
- Stores amounts in cents to avoid floating-point issues

## Installation
```bash
git clone <your-repo-url>
cd expense-tracker
chmod +x expense_tracker.py
./expense_tracker.py init
```

## Usage Examples

### Add expenses
```bash
./expense_tracker.py add -D "Groceries" -c food -a 23.40
./expense_tracker.py add -d 2025-08-10 -D "Bus card" -c transport -a 8
./expense_tracker.py add -D "Refund" -c adjustments -a -5.00
```

### List expenses
```bash
./expense_tracker.py list
./expense_tracker.py list --start-date 2025-08-01 --end-date 2025-08-31 --total
./expense_tracker.py list -c food --total
```

### Reports
```bash
./expense_tracker.py report --group month
./expense_tracker.py report --group week --by-category
```

### Edit / Delete
```bash
./expense_tracker.py edit 3 -a 7.50
./expense_tracker.py delete 2
```

### Export / Import CSV
```bash
./expense_tracker.py export -o august.csv --start-date 2025-08-01 --end-date 2025-08-31
./expense_tracker.py import -i old_records.csv
```

### Balance (sum only)
```bash
./expense_tracker.py balance --start-date 2025-08-01 --end-date 2025-08-31
./expense_tracker.py balance -c food
```

## License
MIT
