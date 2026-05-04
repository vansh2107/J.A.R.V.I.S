# Data Analysis System

JARVIS can load CSV and Excel files, generate statistical insights, produce a trend chart (PNG), and predict the next value using linear regression — all from a single command.

---

## Commands

```
analyze <filename>
```

**Examples:**
```
> analyze sales.csv
> analyze report.xlsx
> analyze data.csv
```

---

## What JARVIS Produces

For every file analyzed, JARVIS outputs:

1. **Dataset summary** — row count, column count, missing value count
2. **Per-column stats** — average, max, min for every numeric column
3. **Trend chart** — line chart of the first numeric column saved as `chart.png` (auto-opened)
4. **Prediction** — predicted next value using linear regression on the first numeric column

### Example Output

```
> analyze sales.csv

JARVIS: Dataset: 120 rows, 5 columns.
JARVIS: Missing values: 3 cells across the dataset.
JARVIS: Revenue: avg=45000.0, max=90000, min=10000
JARVIS: Units: avg=320.5, max=800, min=50
JARVIS: Chart saved: C:\...\chart.png
JARVIS: Predicted next Revenue: 47250.0
```

---

## Supported File Formats

| Format | Extension | Library |
|--------|-----------|---------|
| CSV | `.csv` | pandas |
| Excel | `.xlsx` | openpyxl + pandas |
| Excel (legacy) | `.xls` | pandas |

---

## How It Works

```
User: "analyze sales.csv"
    ↓
IntentRouter classifies:
  intent: "analyze_data"
  entities: { file: "sales.csv" }
    ↓
Resolve path (relative → absolute, script directory)
    ↓
DataAnalyzer.load_file(path)
  → pd.read_csv() or pd.read_excel()
    ↓
DataAnalyzer.analyze(df)
  → row/col count, missing values
  → per-column avg/max/min for numeric columns
    ↓
DataAnalyzer.generate_chart(df, numeric_cols)
  → matplotlib line chart of first numeric column
  → saved as chart.png next to the data file
  → auto-opened with os.startfile()
    ↓
DataAnalyzer.predict(df, numeric_cols)
  → LinearRegression on first numeric column
  → predicts value at index len(series)
    ↓
All results printed + spoken
```

---

## Chart Details

- **Type:** Line chart
- **Column:** First numeric column in the file
- **File:** `chart.png` saved in the same directory as the data file
- **Size:** 10×4 inches, 100 DPI
- **Auto-open:** Yes — opens immediately after saving (Windows)
- **Backend:** `matplotlib Agg` — no GUI window required, works headless

---

## Prediction Details

- **Algorithm:** Scikit-learn `LinearRegression`
- **Input (X):** Row index (0, 1, 2, … n-1)
- **Target (y):** First numeric column values
- **Prediction:** Value at index `n` (next point in the series)
- **Minimum rows:** 5 (returns `None` if fewer)
- **Precision:** Rounded to 2 decimal places

---

## Required Libraries

```bash
pip install pandas matplotlib scikit-learn openpyxl
```

| Library | Purpose |
|---------|---------|
| `pandas` | CSV/Excel loading and DataFrame operations |
| `matplotlib` | Chart generation |
| `scikit-learn` | Linear regression |
| `openpyxl` | Excel file support |
| `numpy` | Numeric operations (installed with pandas) |

If any library is missing, JARVIS shows a clean install message instead of crashing:
```
JARVIS: Data analysis libraries not installed. Run: pip install pandas matplotlib scikit-learn openpyxl
```

---

## File Path Resolution

- **Relative paths** are resolved against the directory where `jarvis.py` lives
- **Absolute paths** are used as-is
- If the file doesn't exist, JARVIS reports the full resolved path in the error

```
> analyze sales.csv
# Looks for: C:\Users\...\J.A.R.V.I.S\sales.csv

> analyze C:\data\report.xlsx
# Uses path as-is
```

---

## Error Handling

| Error | Response |
|-------|----------|
| File not found | "File not found: \<path\>" |
| Unsupported format | "Unsupported format '.txt'. Use .csv or .xlsx" |
| Empty file | "File loaded but contains no data." |
| No numeric columns | Skips chart and prediction, reports it |
| Fewer than 5 rows | Skips prediction only |
| Libraries not installed | Clean install instructions |

---

## Logging

Every analysis is logged to `logs.json`:

```json
{
  "command": "analyze sales.csv",
  "intent": "analyze_data",
  "file": "C:\\...\\sales.csv",
  "rows": 120,
  "cols": 5,
  "success": true,
  "timestamp": "2026-05-04 14:45:00"
}
```

---

## Technical Reference

### DataAnalyzer Class

```python
DataAnalyzer.load_file(file_path: str) -> (DataFrame | None, error_str | None)
# Loads CSV or Excel. Returns (df, None) on success, (None, error) on failure.

DataAnalyzer.analyze(df) -> (insights: list[str], numeric_cols: list[str])
# Returns insight strings and list of numeric column names.

DataAnalyzer.generate_chart(df, numeric_cols, filename="chart.png") -> str | None
# Saves line chart PNG. Returns filename or None if no numeric data.

DataAnalyzer.predict(df, numeric_cols) -> float | None
# Returns predicted next value or None if insufficient data.
```

### Availability Guard

```python
_DATA_LIBS_AVAILABLE = True  # Set to False if pandas/matplotlib/sklearn missing
```

All methods check this flag and return a clean error if libraries are absent.

---

## Use Cases

### 1. Sales Analysis
```
> analyze monthly_sales.csv
JARVIS: Dataset: 12 rows, 3 columns.
        Revenue: avg=42000, max=78000, min=18000
        Chart saved: monthly_sales_chart.png
        Predicted next Revenue: 51200.0
```

### 2. Expense Tracking
```
> analyze expenses.xlsx
JARVIS: Dataset: 365 rows, 6 columns.
        Amount: avg=1250.5, max=8500, min=50
        Chart saved: chart.png
        Predicted next Amount: 1380.25
```

### 3. Student Grades
```
> analyze grades.csv
JARVIS: Dataset: 30 rows, 4 columns.
        Score: avg=72.3, max=98, min=45
        Chart saved: chart.png
        Predicted next Score: 74.1
```

---

**See also:**
- [Architecture](ARCHITECTURE.md) — Intent routing system
- [IMPLEMENTATION.md](IMPLEMENTATION.md) — Technical details
