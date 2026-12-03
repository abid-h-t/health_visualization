"""Storage layer: SQLite database, CSV import, and simulated data."""

import csv
import math
import os
import random
import sqlite3
from datetime import date, datetime, timedelta

TIME_FORMAT = "%Y-%m-%d %H:%M"
CSV_COLUMNS = [
  "timestamp", "session", "systolic", "diastolic",
  "weight_lbs", "workout_minutes",
]
MIN_READINGS = 3  # required per morning and per evening

SCHEMA = """
CREATE TABLE IF NOT EXISTS patient (
  patient_id  INTEGER PRIMARY KEY CHECK (patient_id = 1),
  name        TEXT NOT NULL,
  dob         TEXT NOT NULL,
  data_source TEXT NOT NULL
              CHECK (data_source IN ('simulated', 'recorded'))
);
CREATE TABLE IF NOT EXISTS bp_reading (
  taken_at  TEXT PRIMARY KEY,
  session   TEXT NOT NULL
            CHECK (session IN ('Morning', 'Evening')),
  systolic  INTEGER NOT NULL CHECK (systolic BETWEEN 50 AND 300),
  diastolic INTEGER NOT NULL CHECK (diastolic BETWEEN 30 AND 200),
  CHECK (systolic > diastolic)
);
CREATE TABLE IF NOT EXISTS daily_log (
  log_date        TEXT PRIMARY KEY,
  weight_lbs      REAL CHECK (weight_lbs BETWEEN 50 AND 800),
  workout_minutes INTEGER
                  CHECK (workout_minutes BETWEEN 0 AND 1440)
);
"""


class DataError(Exception):
  """A problem with the user's data that we can explain clearly."""


def connect(db_path):
  """Open the database file, creating the tables if needed."""
  folder = os.path.dirname(os.path.abspath(db_path))
  os.makedirs(folder, exist_ok=True)
  conn = sqlite3.connect(db_path)
  conn.row_factory = sqlite3.Row
  conn.executescript(SCHEMA)
  return conn


def get_patient(conn):
  """Return the patient row as a dict, or None in a new database."""
  row = conn.execute("SELECT * FROM patient").fetchone()
  return dict(row) if row else None


def load_readings(conn):
  """Return every blood pressure reading, oldest first."""
  query = "SELECT * FROM bp_reading ORDER BY taken_at"
  return [dict(row) for row in conn.execute(query)]


def load_daily_logs(conn):
  """Return every weight/workout row, oldest first."""
  query = "SELECT * FROM daily_log ORDER BY log_date"
  return [dict(row) for row in conn.execute(query)]


def short_sessions(conn):
  """List (date, session, count) with fewer than 3 readings."""
  found = []
  counts = {}
  for row in load_readings(conn):
    day = row["taken_at"][:10]
    sessions = counts.setdefault(day, {"Morning": 0, "Evening": 0})
    sessions[row["session"]] += 1
  for day in sorted(counts):
    for session, count in counts[day].items():
      if count < MIN_READINGS:
        found.append((day, session, count))
  return found


def import_csv(conn, csv_path, source, name, dob):
  """Load a CSV file. Either every row is saved or none are."""
  patient = get_patient(conn)
  if patient and patient["data_source"] != source:
    raise DataError(
      "this database already holds {} data, so {} data was not "
      "added.\nUse --db to pick a different database file."
      .format(patient["data_source"], source))
  with conn:  # one transaction: undone automatically on any error
    if source == "simulated":
      conn.execute("DELETE FROM bp_reading")
      conn.execute("DELETE FROM daily_log")
    conn.execute(
      "INSERT OR REPLACE INTO patient VALUES (1, ?, ?, ?)",
      (name or (patient or {}).get("name", "Not provided"),
       dob or (patient or {}).get("dob", "Not provided"), source))
    with open(csv_path, newline="", encoding="utf-8-sig") as handle:
      reader = csv.DictReader(handle)
      missing = set(CSV_COLUMNS) - set(reader.fieldnames or [])
      if missing:
        raise DataError("the CSV file is missing these columns: "
                        + ", ".join(sorted(missing)))
      count = 0
      for row in reader:
        try:
          _save_row(conn, row)
        except (ValueError, TypeError, sqlite3.IntegrityError) as err:
          raise DataError("CSV line {} was rejected: {}".format(
            reader.line_num, err))
        count += 1
  return count


def _save_row(conn, row):
  """Save one CSV row: a reading, plus weight/workout if present."""
  taken = datetime.strptime(row["timestamp"].strip(), TIME_FORMAT)
  conn.execute(
    "INSERT OR REPLACE INTO bp_reading VALUES (?, ?, ?, ?)",
    (taken.strftime(TIME_FORMAT), row["session"].strip(),
     int(row["systolic"]), int(row["diastolic"])))
  day = taken.strftime("%Y-%m-%d")
  conn.execute(
    "INSERT OR IGNORE INTO daily_log VALUES (?, NULL, NULL)", (day,))
  if (row["weight_lbs"] or "").strip():
    conn.execute(
      "UPDATE daily_log SET weight_lbs = ? WHERE log_date = ?",
      (float(row["weight_lbs"]), day))
  if (row["workout_minutes"] or "").strip():
    conn.execute(
      "UPDATE daily_log SET workout_minutes = ? WHERE log_date = ?",
      (int(row["workout_minutes"]), day))


# ---------------------------------------------------------------
# Simulated data
# ---------------------------------------------------------------

SIM_START = date(2026, 6, 1)
SIM_END = date(2026, 11, 30)

# Readings planted on purpose so the alert engine has work to do.
# Key: (date, session). Value: the three (systolic, diastolic) pairs.
PLANTED = {
  (date(2026, 8, 14), "Evening"): [(186, 118), (184, 116), (179, 112)],
  (date(2026, 10, 9), "Morning"): [(183, 104), (137, 86), (134, 85)],
}
# A short illness: pressure rises and workouts stop.
SICK_DAYS = {date(2026, 11, 10) + timedelta(days=i) for i in range(3)}


def write_simulated_csv(csv_path, seed=382):
  """Write six months of believable data.

  The story: the patient slowly exercises more and loses weight,
  and blood pressure falls. A fixed seed makes every run identical.
  """
  rng = random.Random(seed)
  total_days = (SIM_END - SIM_START).days + 1
  rows = []
  drift = 0.0  # good and bad days tend to cluster together
  for index in range(total_days):
    day = SIM_START + timedelta(days=index)
    progress = index / (total_days - 1)
    sick = day in SICK_DAYS

    drift = 0.5 * drift + rng.gauss(0, 2.2)
    base_sys = 146 - 22 * progress + drift + (20 if sick else 0)
    base_dia = 92 - 15 * progress + 0.5 * drift + (9 if sick else 0)
    weight = 191 + 17 * math.exp(-1.6 * progress) + rng.gauss(0, 0.6)

    rest_day = rng.random() < 0.28 - 0.12 * progress
    workout = round(rng.gauss(22 + 24 * progress, 7))
    workout = 0 if rest_day or sick else max(10, workout)

    for session, hour in (("Morning", 7), ("Evening", 19)):
      start = datetime(day.year, day.month, day.day, hour,
                       rng.randint(0, 40))
      shift = 2 if session == "Morning" else -2
      planted = PLANTED.get((day, session))
      for number in range(MIN_READINGS):
        # The first reading of a sitting usually runs a bit high.
        settle = (3, 0, -1)[number]
        systolic = round(base_sys + shift + settle + rng.gauss(0, 3))
        diastolic = round(
          base_dia + shift / 2 + settle / 2 + rng.gauss(0, 2))
        if planted:
          systolic, diastolic = planted[number]
        first = session == "Morning" and number == 0
        last = session == "Evening" and number == MIN_READINGS - 1
        when = start + timedelta(minutes=2 * number)
        rows.append([
          when.strftime(TIME_FORMAT), session, systolic, diastolic,
          "{:.1f}".format(weight) if first else "",
          workout if last else "",
        ])
  os.makedirs(os.path.dirname(os.path.abspath(csv_path)),
              exist_ok=True)
  with open(csv_path, "w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    writer.writerows(rows)
  return len(rows)
