"""Command line program that runs the whole pipeline."""

import argparse
import os
import sqlite3
import sys

import analytics
import db_engine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM_CSV = os.path.join(ROOT, "data", "simulated_health_data.csv")
DEFAULT_DB = os.path.join(ROOT, "data", "health.db")
DEFAULT_PDF = os.path.join(ROOT, "output",
                           "HealthReport_Generated.pdf")


def parse_args(argv):
  parser = argparse.ArgumentParser(
    prog="run_system.sh",
    description="Log health data and build a printable PDF report.")
  parser.add_argument(
    "--seed-data", action="store_true",
    help="create six months of simulated data and load it")
  parser.add_argument(
    "--import-csv", metavar="FILE",
    help="load your own readings from a CSV file (use with --db)")
  parser.add_argument(
    "--generate-pdf", action="store_true",
    help="build the PDF report from the stored data")
  parser.add_argument(
    "--output", metavar="FILE", default=DEFAULT_PDF,
    help="PDF file to write "
         "(default: output/HealthReport_Generated.pdf)")
  parser.add_argument(
    "--db", metavar="FILE", default=DEFAULT_DB,
    help="database file (default: data/health.db)")
  parser.add_argument("--patient-name", metavar="NAME",
                      help="name to store with imported data")
  parser.add_argument("--dob", metavar="YYYY-MM-DD",
                      help="date of birth to store with the data")
  args = parser.parse_args(argv)
  if args.seed_data and args.import_csv:
    parser.error("use either --seed-data or --import-csv, not both")
  if not (args.seed_data or args.import_csv or args.generate_pdf):
    parser.error("nothing to do; try --seed-data --generate-pdf")
  return args


def load_data(conn, args):
  """Step 1: put data into the database."""
  if args.seed_data:
    db_engine.write_simulated_csv(SIM_CSV)
    count = db_engine.import_csv(
      conn, SIM_CSV, "simulated",
      args.patient_name or "Jordan Sample", args.dob or "1978-04-12")
    print("Seeded {} simulated readings.".format(count))
  elif args.import_csv:
    count = db_engine.import_csv(
      conn, args.import_csv, "recorded", args.patient_name, args.dob)
    print("Imported {} readings.".format(count))


def build_report(conn, args):
  """Steps 2 to 4: calculate, draw, and export."""
  from pdf_exporter import alert_dates, export_pdf  # loads matplotlib

  days = analytics.daily_stats(db_engine.load_readings(conn),
                               db_engine.load_daily_logs(conn))
  if not days:
    raise db_engine.DataError(
      "the database is empty. Add --seed-data or --import-csv FILE.")
  for day, session, count in db_engine.short_sessions(conn):
    print("Warning: {} {} has {} reading(s); {} are expected.".format(
      day, session, count, db_engine.MIN_READINGS), file=sys.stderr)

  analytics.assign_categories(days)
  alerts = analytics.find_alerts(days)
  print("Analyzed {} days; {} clinical alert(s):".format(
    len(days), len(alerts)))
  for alert in alerts:
    print("  [{}] {}: {}".format(
      alert["kind"], alert_dates(alert), alert["detail"]))

  pages = export_pdf(args.output, db_engine.get_patient(conn),
                     days, alerts)
  print("Wrote {} pages to {}".format(pages, args.output))


def main(argv=None):
  args = parse_args(argv)
  try:
    conn = db_engine.connect(args.db)
    try:
      load_data(conn, args)
      if args.generate_pdf:
        build_report(conn, args)
    finally:
      conn.close()
  except (db_engine.DataError, sqlite3.Error, OSError) as err:
    print("Error: {}".format(err), file=sys.stderr)
    return 1
  return 0


if __name__ == "__main__":
  sys.exit(main())
