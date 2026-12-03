"""PDF layer: builds 11 x 8.5 inch (landscape Letter) pages."""

import os
from collections import Counter

import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

import visualizer as viz
from analytics import CATEGORIES, group_by_month, month_summary

PAGE_SIZE = (11, 8.5)  # inches: US Letter, landscape
LEFT, RIGHT = 0.06, 0.94
CALENDARS_PER_PAGE = 6
MAX_ALERT_ROWS = 8
ROW_HEIGHT = 0.0235  # table row, as a share of page height


def export_pdf(path, patient, days, alerts):
  """Write the whole report and return the number of pages."""
  months = group_by_month(days)
  chunks = [months[i:i + CALENDARS_PER_PAGE]
            for i in range(0, len(months), CALENDARS_PER_PAGE)]
  total = len(months) + len(chunks)
  scales = viz.chart_scales(days)
  span = "{} to {}".format(nice_date(days[0]["date"]),
                           nice_date(days[-1]["date"]))
  os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

  with PdfPages(path) as pdf:
    info = pdf.infodict()
    info["Title"] = "Health Metrics Report"
    info["Subject"] = "Blood pressure, weight, and workouts"
    number = 0
    for (year, month), month_days in months:
      number += 1
      fig = _new_page(patient, span, number, total)
      _month_page(fig, number, year, month, month_days, scales)
      pdf.savefig(fig)
    for chunk in chunks:
      number += 1
      fig = _new_page(patient, span, number, total)
      _alert_page(fig, number, chunk, alerts)
      pdf.savefig(fig)
  return total


def nice_date(day):
  return "{} {}, {}".format(day.strftime("%b"), day.day, day.year)


def _new_page(patient, span, number, total):
  """Create a page with the patient header and the footer."""
  fig = Figure(figsize=PAGE_SIZE, facecolor="white")
  fig.text(LEFT, 0.935, "Health Metrics Report", fontsize=17,
           fontweight="bold", color=viz.INK, va="center")
  fields = [("Patient", patient["name"]), ("DOB", patient["dob"]),
            ("Date range", span)]
  for x, (label, value) in zip((0.44, 0.625, 0.75), fields):
    fig.text(x, 0.946, label, fontsize=7.5, color=viz.MUTED,
             va="center")
    fig.text(x, 0.925, value, fontsize=9.5, color=viz.INK,
             va="center")
  fig.add_artist(Line2D([LEFT, RIGHT], [0.903, 0.903], lw=0.8,
                        color=viz.MUTED))
  note = "For personal tracking only. Not a medical diagnosis."
  if patient["data_source"] == "simulated":
    note = "Simulated data, not a real patient. " + note
  fig.text(LEFT, 0.045, note, fontsize=7.5, color=viz.MUTED)
  fig.text(RIGHT, 0.045, "Page {} of {}".format(number, total),
           fontsize=7.5, color=viz.MUTED, ha="right")
  return fig


def _caption(fig, number, text):
  fig.text(LEFT, 0.878, "Figure {}: {}".format(number, text),
           fontsize=12, fontweight="bold", color=viz.INK,
           va="center")


def _month_page(fig, number, year, month, days, scales):
  """Chart on top, one legend under it, summary table at the bottom."""
  _caption(fig, number, "Health Metrics Overview - "
           + viz.month_name(year, month))
  ax = fig.add_axes([0.105, 0.365, 0.79, 0.485])
  handles = viz.draw_month(ax, year, month, days, scales)
  fig.legend(handles=handles, loc="center", ncol=4, fontsize=8.5,
             bbox_to_anchor=(0.5, 0.272), edgecolor=viz.GRID,
             handlelength=3, columnspacing=2, borderpad=0.7)

  rows = []
  for label, high, low, middle, change in month_summary(days):
    rows.append([label, _number(high), _number(low),
                 _number(middle), _number(change, "{:+.1f}")])
  workouts = [d["workout"] for d in days if d["workout"] is not None]
  count = sum(len(d["readings"]) for d in days)
  fig.text(LEFT, 0.213, "Monthly summary (days logged: {}, BP "
           "readings: {}, total workout minutes: {:,})".format(
             len(days), count, sum(workouts)),
           fontsize=9, color=viz.INK, va="center",
           fontweight="bold")
  _table(fig, [LEFT, 0.075, RIGHT - LEFT, 0.122],
         ["Metric", "Highest", "Lowest", "Median of daily values",
          "Trend (change per week)"],
         rows, [0.24, 0.16, 0.16, 0.22, 0.22])


def _alert_page(fig, number, months, alerts):
  """The "Impress Me" page: calendars, counts, and the alert log."""
  first, last = months[0][0], months[-1][0]
  _caption(fig, number, "Clinical Alert Calendar - {} to {}".format(
    viz.month_name(*first), viz.month_name(*last)))
  width = (RIGHT - LEFT) / CALENDARS_PER_PAGE
  for i, ((year, month), days) in enumerate(months):
    ax = fig.add_axes([LEFT + i * width + 0.005, 0.62,
                       width - 0.01, 0.215])
    viz.draw_calendar(ax, year, month, days)
  fig.legend(handles=viz.category_handles(), loc="center", ncol=5,
             fontsize=8, bbox_to_anchor=(0.5, 0.585),
             edgecolor=viz.GRID, columnspacing=1.6)

  fig.text(LEFT, 0.535, "Days in each category", fontsize=10,
           fontweight="bold", color=viz.INK)
  rows = []
  for (year, month), days in months:
    counts = Counter(day["category"] for day in days)
    rows.append([viz.month_name(year, month)]
                + [str(counts[name]) for name in CATEGORIES])
  height = ROW_HEIGHT * (len(rows) + 1)
  _table(fig, [LEFT, 0.522 - height, RIGHT - LEFT, height],
         ["Month"] + CATEGORIES, rows, [0.25] + [0.15] * 5)

  shown = [a for a in alerts
           if first <= (a["start"].year, a["start"].month) <= last]
  hidden = max(0, len(shown) - MAX_ALERT_ROWS)
  if hidden:  # keep the most serious, then the most recent
    shown.sort(key=lambda a: (a["priority"], -a["start"].toordinal()))
    shown = sorted(shown[:MAX_ALERT_ROWS], key=lambda a: a["start"])
  title = "Alert log"
  if hidden:
    title += " ({} lower-priority alerts not shown)".format(hidden)
  fig.text(LEFT, 0.305, title, fontsize=10, fontweight="bold",
           color=viz.INK)
  rows = [[alert_dates(a), a["kind"], a["detail"]] for a in shown]
  rows = rows or [["-", "No alerts", "No rule was triggered"]]
  height = ROW_HEIGHT * (len(rows) + 1)
  _table(fig, [LEFT, 0.292 - height, RIGHT - LEFT, height],
         ["Dates", "Alert", "Why it was raised"], rows,
         [0.26, 0.24, 0.50])


def alert_dates(alert):
  if alert["start"] == alert["end"]:
    return nice_date(alert["start"])
  return "{} to {}".format(nice_date(alert["start"]),
                           nice_date(alert["end"]))


def _number(value, pattern="{:.1f}"):
  if value is None:
    return "n/a"
  return pattern.format(value)


def _table(fig, box, header, rows, widths):
  """Draw a plain table that exactly fills the given box."""
  ax = fig.add_axes(box)
  ax.axis("off")
  table = ax.table(cellText=rows, colLabels=header, cellLoc="left",
                   colLoc="left", colWidths=widths,
                   bbox=[0, 0, 1, 1])
  table.auto_set_font_size(False)
  table.set_fontsize(8.5)
  for (row, _), cell in table.get_celld().items():
    cell.set_edgecolor(viz.GRID)
    cell.set_linewidth(0.6)
    cell.PAD = 0.04
    cell.get_text().set_color(viz.INK)
    if row == 0:
      cell.set_facecolor("#f1f0ec")
      cell.get_text().set_fontweight("bold")
