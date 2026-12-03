# Health Data Visualizations

**Author:** Abid Talukder  
**Project:** Blood Pressure Term Project, LSUS Department of Computer Science

## 1. Overview

This program stores blood pressure readings, body weight, and workout minutes
in a database. It calculates daily statistics and trend lines, then prints a
PDF report with one combined chart per month. A final page shows clinical
alerts, which is the "Impress Me" feature.

One command runs everything:

```
./run_system.sh --seed-data --generate-pdf --output report.pdf
```

The included sample report covers six simulated months, June to November 2026:
183 days and 1,098 blood pressure readings on 7 landscape Letter pages.

## 2. System Architecture

### 2.1 Data pipeline

```
  run_system.sh             finds Python, installs matplotlib if missing
       |
       v
  main.py                   reads the command line, runs each step
       |
       |  1. STORE          db_engine.py
       |     simulated or real CSV  -->  SQLite file (data/health.db)
       |
       |  2. CALCULATE      analytics.py
       |     raw readings  -->  daily high / low / median, trends, alerts
       |
       |  3. DRAW           visualizer.py
       |     daily values  -->  dual-axis chart, alert calendar
       |
       |  4. EXPORT         pdf_exporter.py
       v     charts + tables  -->  one PDF, 11 x 8.5 inch pages
  report.pdf
```

Each file has one job. The math code never touches the database, and the
drawing code never calculates statistics, so each part can be checked alone.

### 2.2 Technology choices

| Choice | Reason |
|---|---|
| Python 3 | Standard on Linux and macOS, with strong charting support. |
| SQLite | A real SQL database in a single file. It is built into Python, so a grader does not need to install or start a server. |
| matplotlib | Draws dual-axis charts and also writes multi-page PDF files, so it is the only outside dependency. |
| Standard library `statistics` | Provides mean and median. The trend formula is written by hand so the math is visible. |

### 2.3 Database schema

| Table | Columns | Purpose |
|---|---|---|
| `patient` | `patient_id`, `name`, `dob`, `data_source` | One row of patient details. `data_source` is `simulated` or `recorded`. |
| `bp_reading` | `taken_at`, `session`, `systolic`, `diastolic` | One row per reading. `session` is `Morning` or `Evening`. |
| `daily_log` | `log_date`, `weight_lbs`, `workout_minutes` | One row per day. |

Any number of readings per session can be stored. The program prints a warning
when a session has fewer than the required three. `CHECK` rules in the schema
reject impossible values, such as a diastolic above the systolic.

A CSV import is a single transaction: if one line is bad, nothing is saved and
the error names the line. Simulated and real data cannot be mixed in the same
database file.

### 2.4 Simulated data

The simulator follows a patient who slowly exercises more and loses weight
while their blood pressure falls. Random variation is added to each day and
each reading. The random seed is fixed, so every run gives the same data.
Three events were planted to exercise the alert engine:

- August 14: a severe evening reading that stays severe on the recheck.
- October 9: one severe morning reading that is normal for the patient two
  minutes later.
- November 10 to 12: a short illness with higher pressure and no workouts.

## 3. Statistics and Trend Lines

For each calendar day the program calculates:

- **High and low:** the largest and smallest systolic value, and separately the
  largest and smallest diastolic value, across all of that day's readings.
- **Median:** the middle value of the day's readings. With six readings this is
  the average of the third and fourth. One odd reading barely moves a median,
  which makes it a better summary of the day than an average.
- **Weight and workout:** the recorded daily values. A rest day counts as 0
  minutes. A day with no entry is skipped.

Trend lines use **least-squares linear regression**, fitted separately for each
month. With *x* as the day of the month and *y* as the measured value:

```
  slope     = sum((x - mean_x) * (y - mean_y)) / sum((x - mean_x)^2)
  intercept = mean_y - slope * mean_x
```

This is the straight line with the smallest total squared distance to the
points. The blood pressure trend is fitted to the daily medians. The summary
table shows each slope multiplied by 7, which is the change per week.

## 4. Visualization Engine Design

### 4.1 Dual axes

Every month is a single chart with two vertical scales:

- **Left axis (Y1):** blood pressure in mmHg and weight in pounds.
- **Right axis (Y2):** workout duration in minutes.

matplotlib's `twinx()` adds the second scale over the same days. If both scales
filled the chart, the workout bars would cover the pressure lines. The function
`chart_scales()` avoids this by making the right axis much taller than the
longest workout, so the bars stay in their own band at the bottom.

The limits are calculated once from the whole data set, so every month uses the
same scale and the pages can be compared directly.

A shared left axis has one drawback. Weight changes by only a few pounds a
month, so its line looks almost flat next to blood pressure. The summary table
gives the exact weight figures and the change per week.

### 4.2 The eight plotted elements and the legend

| # | Element | How it is drawn |
|---|---|---|
| 1 | Daily High BP (Sys/Dia) | Red line, up-pointing triangles |
| 2 | Daily Low BP (Sys/Dia) | Blue line, down-pointing triangles |
| 3 | Daily Median BP (Sys/Dia) | Dark gray line, circles |
| 4 | BP Trend (Sys/Dia) | Thick black dashes |
| 5 | Daily Weight | Light purple line, squares |
| 6 | Weight Trend | Thick dark purple dashes |
| 7 | Workout Duration | Light green bars |
| 8 | Workout Trend | Thick dark green dashes |

Dashes always mean "trend". Marker shapes differ as well as colors, so the
chart can still be read by color-blind readers or from a black-and-white print.

Elements from both axes would normally produce two legends. The program instead
builds one list of eight entries and places a single legend box below the
chart, where it cannot cover any data. The names "Systolic", "Diastolic", and
"Weight" sit at the right end of each group of lines.

### 4.3 PDF layout

Each page is a matplotlib figure of exactly 11 x 8.5 inches (US Letter,
landscape), and `PdfPages` joins the figures into one file. Charts and text are
stored as vector graphics, so they print sharply at any size.

Every element has a fixed position on the page: patient details at the top, the
figure title, the chart, the legend, the summary table, and the footer. Fixed
zones are what prevent overlap. Each page shows one month and is numbered, for
example *Figure 5: Health Metrics Overview - October 2026*. The last page shows
one calendar per month.

## 5. "Impress Me" Feature: Clinical Alert Engine

### 5.1 Purpose

A chart shows the data but leaves the reader to notice a problem. The alert
engine reads every measurement and reports what deserves attention. It also
separates a severe reading that was confirmed from one that was probably a
measurement error.

### 5.2 Logic

**Step 1: classify each day.** The daily median is compared with the American
Heart Association categories. If the two numbers fall in different categories,
the worse one is used.

| Category | Systolic | | Diastolic |
|---|---|---|---|
| Normal | below 120 | and | below 80 |
| Elevated | 120 to 129 | and | below 80 |
| Stage 1 hypertension | 130 to 139 | or | 80 to 89 |
| Stage 2 hypertension | 140 or higher | or | 90 or higher |
| Severe hypertension | above 180 | or | above 120 |

**Step 2: apply the alert rules.**

| Alert | Rule |
|---|---|
| Severe - Confirmed | One reading is severe, and the next reading within 15 minutes is severe too. |
| Severe - Unconfirmed | One reading is severe, but no severe recheck follows within 15 minutes. |
| Sustained Stage 2 | Seven or more days in a row at Stage 2 or higher. |
| Personal Spike | The day's median systolic is at least 10 mmHg and at least 3 standard deviations above the patient's previous 14 logged days. |

The first two rules follow the AHA's advice to wait one minute and measure
again after a reading above 180/120. The Personal Spike rule compares patients
with themselves, so it can find an unusual day even when the number would be
ordinary for someone else. The 15-minute, 7-day, 14-day, and 3-deviation
settings are design choices for this project, not medical standards. They are
named constants in `analytics.py`.

### 5.3 Output

The alerts are printed in the terminal and on the last page of the PDF. That
page has a calendar for each month colored by category, a count of days in each
category, and a log that explains each alert. The colors run from light to dark
so severity is still visible without color.

With the sample data the engine raises seven alerts, including all three
planted events:

| Dates (2026) | Alert | Why |
|---|---|---|
| Jun 1 to Jun 21 | Sustained Stage 2 | 21 days in a row |
| Jun 25 to Jul 12 | Sustained Stage 2 | 18 days in a row |
| Jul 16 to Jul 26 | Sustained Stage 2 | 11 days in a row |
| Aug 14 | Severe - Confirmed | 186/118, then 184/116 two minutes later |
| Aug 14 | Personal Spike | Median 158.5 against a usual 138.6 |
| Oct 9 | Severe - Unconfirmed | 183/104, then normal for this patient |
| Nov 11 | Personal Spike | Median 146.0 against a usual 130.8 |

### 5.4 Limits

This is a tracking aid, not a medical device. The AHA notes that only a medical
professional can confirm a diagnosis of high blood pressure. The program has no
information about symptoms, which decide whether a severe reading is an
emergency.

**Source:** American Heart Association, "Understanding Blood Pressure
Readings", reviewed August 14, 2025.
<https://www.heart.org/en/health-topics/high-blood-pressure/understanding-blood-pressure-readings>

## 6. Running the Program

| Option | Effect |
|---|---|
| `--seed-data` | Create six months of simulated data and load it. |
| `--generate-pdf` | Build the PDF from the stored data. |
| `--output FILE` | Where to write the PDF. Default: `output/HealthReport_Generated.pdf` |
| `--import-csv FILE` | Load real readings from a CSV file. |
| `--db FILE` | Use another database file. Default: `data/health.db` |
| `--patient-name`, `--dob` | Patient details shown in the report. |

To use real readings, put them in a CSV file with the same columns as
`data/simulated_health_data.csv` and give them their own database:

```
./run_system.sh --import-csv my_readings.csv --db data/mine.db \
  --patient-name "My Name" --dob 1990-01-31 --generate-pdf
```

The program never asks questions, so it is safe for batch grading. It exits
with code 0 on success and a nonzero code with a short message on failure. If
matplotlib is missing, the first run installs it into a private `.venv` folder,
which needs an internet connection.

## 7. Testing

| Check | Result |
|---|---|
| Daily high, low, median, weight, and workout recalculated directly from the CSV with separate code | All 183 days match |
| All 24 monthly trend lines compared with `numpy.polyfit` | All match |
| AHA category boundaries, such as 129/79, 130/79, 180/120, and 181/80 | All correct |
| Page size read back from the PDF | 11 x 8.5 inches on all 7 pages |
| First run in a clean folder without matplotlib | Installed itself and produced the report |
| Missing file, wrong columns, bad values, empty database | Clear message, nonzero exit code, no partial data saved |
| Sparse data: missing days, weights, and workouts | Report still produced, missing values shown as "n/a" |

These checks were run on macOS with Python 3.14 and Python 3.9.

## 8. AI Usage Disclosure

 I used google to find right code for this and also search when It shows me error.
