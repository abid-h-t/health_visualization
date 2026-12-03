"""Drawing layer: the monthly dual-axis chart and alert calendars."""

import calendar
import math

import matplotlib
matplotlib.use("Agg")  # draw to files; no screen needed
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

from analytics import CATEGORIES, linear_trend, series

INK = "#1a1a19"
MUTED = "#5f5e5a"
GRID = "#e3e2de"
HIGH = "#e34948"
LOW = "#2a78d6"
MEDIAN = "#3d3d3a"
WEIGHT = "#a99df0"
WEIGHT_TREND = "#3f2f9e"
WORKOUT_BAR = "#a9d8a9"
WORKOUT_TREND = "#007000"

# Light to dark, so severity still reads on a black-and-white printer.
CATEGORY_COLORS = {
  "Normal": "#f1f0ec", "Elevated": "#fbd3c0", "Stage 1": "#f2a07e",
  "Stage 2": "#c94f2a", "Severe": "#5e0f0f",
}
DARK_CATEGORIES = ("Stage 2", "Severe")


def month_name(year, month):
  return "{} {}".format(calendar.month_name[month], year)


def chart_scales(days):
  """Choose axis limits once, so every month uses the same scale.

  Workout bars get their own band under the pressure lines. That is
  done by making the right axis much taller than the longest workout.
  """
  upper = [d[k] for d in days for k in ("sys_high", "weight")
           if d[k] is not None]
  lower = [d[k] for d in days for k in ("dia_low", "weight")
           if d[k] is not None]
  workouts = [d["workout"] for d in days if d["workout"] is not None]
  top = 10 * math.ceil(max(upper or [180]) / 10) + 5
  lowest = min(lower or [60])
  bottom = 10 * math.floor((lowest - 0.3 * (top - lowest)) / 10)

  longest = max(workouts + [30])
  band = (lowest - bottom) / (top - bottom)  # share of chart height
  right_top = longest / (0.9 * band)
  step = 15 if longest <= 75 else 30 if longest <= 180 else 60
  ticks = list(range(0, int(longest) + step, step))
  return {"left": (bottom, top), "right": (0, right_top),
          "right_ticks": ticks}


def draw_month(ax, year, month, days, scales):
  """Draw all 8 elements for one month and return legend handles."""
  right = ax.twinx()
  ax.set_zorder(right.get_zorder() + 1)  # lines in front of bars
  ax.patch.set_visible(False)

  points = series(days, "workout")
  right.bar([x for x, _ in points], [y for _, y in points],
            width=0.62, color=WORKOUT_BAR)
  # Uses the right-hand scale, but sits above the gridlines.
  _trend(ax, points, WORKOUT_TREND, transform=right.transData)

  for prefix in ("sys", "dia"):
    _line(ax, series(days, prefix + "_high"), HIGH, "^", 1.0, 3.6)
    _line(ax, series(days, prefix + "_low"), LOW, "v", 1.0, 3.6)
    middle = series(days, prefix + "_median")
    _line(ax, middle, MEDIAN, "o", 1.3, 3.2)
    _trend(ax, middle, INK)
  _line(ax, series(days, "weight"), WEIGHT, "s", 1.3, 3.2)
  _trend(ax, series(days, "weight"), WEIGHT_TREND)

  _label_lines(ax, days)
  _style_axes(ax, right, year, month, scales)
  return legend_handles()


def legend_handles():
  """One entry for each of the 8 required elements."""
  def line(label, color, marker, width):
    return Line2D([], [], color=color, marker=marker, lw=width,
                  markersize=5, label=label)

  def trend(label, color):
    return Line2D([], [], color=color, lw=2.2, ls=(0, (4, 1.6)),
                  label=label)

  return [
    line("Daily High BP (Sys/Dia)", HIGH, "^", 1.0),
    line("Daily Low BP (Sys/Dia)", LOW, "v", 1.0),
    line("Daily Median BP (Sys/Dia)", MEDIAN, "o", 1.3),
    trend("BP Trend (Sys/Dia)", INK),
    line("Daily Weight", WEIGHT, "s", 1.3),
    trend("Weight Trend", WEIGHT_TREND),
    Patch(color=WORKOUT_BAR, label="Workout Duration"),
    trend("Workout Trend", WORKOUT_TREND),
  ]


def _line(ax, points, color, marker, width, size):
  ax.plot([x for x, _ in points], [y for _, y in points],
          color=color, marker=marker, lw=width, markersize=size,
          markeredgewidth=0)


def _trend(ax, points, color, **options):
  """Draw the least-squares line, dashed and on top of the data."""
  fit = linear_trend(points)
  if fit is None:
    return
  slope, intercept = fit
  ends = [points[0][0], points[-1][0]]
  ax.plot(ends, [slope * x + intercept for x in ends], color=color,
          lw=2.2, ls=(0, (4, 1.6)), zorder=5, **options)


def _label_lines(ax, days):
  """Name each group of lines at its right-hand end."""
  labels = []
  for text, field in (("Diastolic", "dia_median"),
                      ("Systolic", "sys_median"),
                      ("Weight", "weight")):
    points = series(days, field)
    if points:
      labels.append([points[-1][1], points[-1][0], text])
  labels.sort()
  for i in range(1, len(labels)):  # keep names from touching
    labels[i][0] = max(labels[i][0], labels[i - 1][0] + 8)
  for y, x, text in labels:
    ax.text(x + 0.6, y, text, va="center", fontsize=8.5, color=INK)


def _style_axes(ax, right, year, month, scales):
  last_day = calendar.monthrange(year, month)[1]
  ax.set_xlim(0.2, last_day + 3.2)  # space for the line names
  ax.set_xticks(range(1, last_day + 1, 2))
  ax.set_ylim(*scales["left"])
  right.set_ylim(*scales["right"])
  right.set_yticks(scales["right_ticks"])

  ax.set_xlabel("Day of " + month_name(year, month), fontsize=9.5,
                color=INK)
  ax.set_ylabel("Blood pressure (mmHg)  and  body weight (lbs)",
                fontsize=9.5, color=INK)
  right.set_ylabel("Workout duration (minutes)", fontsize=9.5,
                   color=INK, loc="bottom")
  ax.grid(axis="y", color=GRID, lw=0.7)
  ax.set_axisbelow(True)
  for axes in (ax, right):
    axes.tick_params(labelsize=8.5, colors=MUTED, length=3)
    for spine in axes.spines.values():
      spine.set_color(GRID)
    axes.spines["top"].set_visible(False)


# ---------------------------------------------------------------
# "Impress Me" feature: alert calendars
# ---------------------------------------------------------------

def draw_calendar(ax, year, month, days):
  """Draw one month as a grid colored by AHA category."""
  by_day = {d["date"].day: d["category"] for d in days}
  weeks = calendar.Calendar(firstweekday=6).monthdayscalendar(
    year, month)
  ax.set_xlim(0, 7)
  ax.set_ylim(6, -0.9)  # flipped: week 1 is at the top
  ax.set_aspect("equal")
  ax.axis("off")
  ax.set_title(month_name(year, month), fontsize=9.5, color=INK,
               fontweight="bold", pad=3)
  for column, letter in enumerate("SMTWTFS"):
    ax.text(column + 0.5, -0.4, letter, ha="center", va="center",
            fontsize=7, color=MUTED)
  for row, week in enumerate(weeks):
    for column, number in enumerate(week):
      if number == 0:
        continue
      category = by_day.get(number)
      ax.add_patch(Rectangle(
        (column + 0.04, row + 0.04), 0.92, 0.92, lw=0.5,
        facecolor=CATEGORY_COLORS.get(category, "white"),
        edgecolor=GRID))
      dark = category in DARK_CATEGORIES
      ax.text(column + 0.5, row + 0.52, str(number), ha="center",
              va="center", fontsize=7,
              color="white" if dark else INK)


def category_handles():
  """Legend entries for the five AHA categories."""
  limits = {
    "Normal": "<120 and <80",
    "Elevated": "120-129 and <80",
    "Stage 1": "130-139 or 80-89",
    "Stage 2": "140+ or 90+",
    "Severe": ">180 or >120",
  }
  return [Patch(facecolor=CATEGORY_COLORS[name], edgecolor=MUTED,
                lw=0.5, label="{} ({})".format(name, limits[name]))
          for name in CATEGORIES]
