"""Math layer: daily statistics, trend lines, and clinical alerts."""

from datetime import datetime
from statistics import mean, median, pstdev


# ---------------------------------------------------------------
# Daily statistics
# ---------------------------------------------------------------

def daily_stats(readings, logs):
  """Combine raw rows into one dict per calendar day."""
  days = {}
  for row in readings:
    entry = _day_entry(days, row["taken_at"][:10])
    entry["readings"].append(row)
  for row in logs:
    entry = _day_entry(days, row["log_date"])
    entry["weight"] = row["weight_lbs"]
    entry["workout"] = row["workout_minutes"]

  for entry in days.values():
    for short, column in (("sys", "systolic"), ("dia", "diastolic")):
      values = [row[column] for row in entry["readings"]]
      entry[short + "_high"] = max(values) if values else None
      entry[short + "_low"] = min(values) if values else None
      entry[short + "_median"] = median(values) if values else None
  return [days[key] for key in sorted(days)]


def _day_entry(days, key):
  """Find the dict for a date, creating an empty one if needed."""
  if key not in days:
    days[key] = {
      "date": datetime.strptime(key, "%Y-%m-%d").date(),
      "readings": [], "weight": None, "workout": None,
    }
  return days[key]


def group_by_month(days):
  """Return [((year, month), [day, ...]), ...] in date order."""
  months = {}
  for day in days:
    key = (day["date"].year, day["date"].month)
    months.setdefault(key, []).append(day)
  return sorted(months.items())


# ---------------------------------------------------------------
# Trend lines
# ---------------------------------------------------------------

def linear_trend(points):
  """Fit y = slope * x + intercept by least squares.

  slope = sum((x - mean_x) * (y - mean_y)) / sum((x - mean_x)^2)
  Returns None when there are fewer than two different x values.
  """
  if len({x for x, _ in points}) < 2:
    return None
  mean_x = mean(x for x, _ in points)
  mean_y = mean(y for _, y in points)
  top = sum((x - mean_x) * (y - mean_y) for x, y in points)
  bottom = sum((x - mean_x) ** 2 for x, _ in points)
  slope = top / bottom
  return slope, mean_y - slope * mean_x


def series(days, field):
  """Return [(day of month, value)], skipping missing values."""
  return [(day["date"].day, day[field]) for day in days
          if day[field] is not None]


def month_summary(days):
  """Build the rows of the summary table for one month."""
  metrics = [
    ("Systolic (mmHg)", "sys_high", "sys_low", "sys_median"),
    ("Diastolic (mmHg)", "dia_high", "dia_low", "dia_median"),
    ("Weight (lbs)", "weight", "weight", "weight"),
    ("Workout (min/day)", "workout", "workout", "workout"),
  ]
  rows = []
  for label, high, low, middle in metrics:
    points = series(days, middle)
    if not points:
      rows.append([label, None, None, None, None])
      continue
    trend = linear_trend(points)
    rows.append([
      label,
      max(value for _, value in series(days, high)),
      min(value for _, value in series(days, low)),
      median(value for _, value in points),
      trend[0] * 7 if trend else None,  # change per week
    ])
  return rows


# ---------------------------------------------------------------
# "Impress Me" feature: clinical alert engine
# ---------------------------------------------------------------

CATEGORIES = ["Normal", "Elevated", "Stage 1", "Stage 2", "Severe"]
RECHECK_MINUTES = 15    # a repeat this soon can confirm a reading
SUSTAINED_DAYS = 7      # Stage 2 days in a row that raise an alert
BASELINE_DAYS = 14      # days that define "normal for this person"
SPIKE_Z = 3.0           # standard deviations above the baseline
SPIKE_MIN_MMHG = 10     # ignore jumps too small to matter


def classify_bp(systolic, diastolic):
  """Return the AHA category; the worse of the two numbers wins."""
  if systolic > 180 or diastolic > 120:
    return "Severe"
  if systolic >= 140 or diastolic >= 90:
    return "Stage 2"
  if systolic >= 130 or diastolic >= 80:
    return "Stage 1"
  if systolic >= 120:
    return "Elevated"
  return "Normal"


def is_severe(row):
  """True when one reading is above 180 systolic or 120 diastolic."""
  return classify_bp(row["systolic"], row["diastolic"]) == "Severe"


def severe_alert(day):
  """Check one day for severe readings and whether they repeated.

  The AHA advises re-measuring before acting on one severe number,
  so the next reading decides between CONFIRMED and UNCONFIRMED.
  """
  rows = day["readings"]
  severe = [i for i, row in enumerate(rows) if is_severe(row)]
  if not severe:
    return None
  for i in severe:
    if i + 1 < len(rows) and is_severe(rows[i + 1]):
      gap = _minutes_between(rows[i], rows[i + 1])
      if gap <= RECHECK_MINUTES:
        return _alert(1, "SEVERE - CONFIRMED", day, day,
                      "{} then {} on recheck {} min later".format(
                        _bp(rows[i]), _bp(rows[i + 1]), gap))
  return _alert(2, "SEVERE - UNCONFIRMED", day, day,
                "{} at {}; no severe recheck within {} min".format(
                  _bp(rows[severe[0]]),
                  rows[severe[0]]["taken_at"][11:], RECHECK_MINUTES))


def assign_categories(days):
  """Add an AHA category to each day, based on the daily median.

  A confirmed severe reading overrides the median.
  """
  for day in days:
    day["category"] = None
    if day["readings"]:
      day["category"] = classify_bp(day["sys_median"],
                                    day["dia_median"])
      alert = severe_alert(day)
      if alert and alert["priority"] == 1:
        day["category"] = "Severe"


def find_alerts(days):
  """Run all three rules and return alerts, oldest first."""
  bp_days = [day for day in days if day["readings"]]
  alerts = [severe_alert(day) for day in bp_days]
  alerts = [alert for alert in alerts if alert]
  alerts += _sustained_alerts(bp_days)
  alerts += _spike_alerts(bp_days)
  return sorted(alerts, key=lambda a: (a["start"], a["priority"]))


def _sustained_alerts(bp_days):
  """Find unbroken runs of Stage 2 (or worse) days."""
  alerts, run = [], []
  for day in bp_days + [None]:  # None closes a run at the end
    high = day and day["category"] in ("Stage 2", "Severe")
    next_day = (high and run and
                (day["date"] - run[-1]["date"]).days == 1)
    if high and (not run or next_day):
      run.append(day)
      continue
    if len(run) >= SUSTAINED_DAYS:
      alerts.append(_alert(
        3, "SUSTAINED STAGE 2", run[0], run[-1],
        "{} days in a row at Stage 2 or higher".format(len(run))))
    run = [day] if high else []
  return alerts


def _spike_alerts(bp_days):
  """Find days far above this patient's own recent baseline."""
  alerts = []
  for i in range(BASELINE_DAYS, len(bp_days)):
    past = [d["sys_median"] for d in bp_days[i - BASELINE_DAYS:i]]
    usual, spread = mean(past), pstdev(past)
    rise = bp_days[i]["sys_median"] - usual
    if rise >= SPIKE_MIN_MMHG and rise >= SPIKE_Z * spread:
      alerts.append(_alert(
        4, "PERSONAL SPIKE", bp_days[i], bp_days[i],
        "Median systolic {:.1f} vs {:.1f} over prior {} days".format(
          bp_days[i]["sys_median"], usual, BASELINE_DAYS)))
  return alerts


def _alert(priority, kind, first, last, detail):
  return {"priority": priority, "kind": kind, "start": first["date"],
          "end": last["date"], "detail": detail}


def _bp(row):
  return "{}/{}".format(row["systolic"], row["diastolic"])


def _minutes_between(first, second):
  times = [datetime.strptime(row["taken_at"], "%Y-%m-%d %H:%M")
           for row in (first, second)]
  return int((times[1] - times[0]).total_seconds() // 60)
