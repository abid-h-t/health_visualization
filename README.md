# health_visualization

## What the project is
Imagine someone who measures their blood pressure six times a day, weighs themselves, and logs their workouts. Our program stores those numbers, works out statistics, draws one chart per month, and makes a printable PDF. The assignment allows made-up data, so it uses six months of a fictional patient whose blood pressure falls as they exercise more.

## How it works
1. Store: db_engine.py creates the fake readings and saves them in a database, which is a single organized file.
2. Calculate: analytics.py finds each day's highest, lowest and median (middle) reading. It also finds each month's trend, the straight line that best fits the dots.
3. Draw: visualizer.py makes each month's chart. Blood pressure and weight use the left scale, and workout minutes use the right.
4. Export: pdf_exporter.py arranges the charts and tables on 8.5 × 11 pages.

main.py runs those steps in order, and run_system.sh is the command you type to start it.

Imagine someone who checks their health every day:
* blood pressure at least 3 times each morning and 3 times each evening
* weight once in the morning
* how many minutes they exercised

Our program stores all of that, works out useful numbers, draws one chart per
month, and saves everything as a PDF that can be printed.
