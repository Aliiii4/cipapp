# CIP App — Civic Involvement Program (AUI)

A website for the whole CIP process: choosing a CIP-certified NGO, agreeing on tasks,
the online timesheet (NGO signs it), the NGO's evaluation, the CIP office informing the
Registrar, and course access. CSC 3326 Database Systems project, Fall 2026.

**Stack:** Python, Flask, psycopg 3, PostgreSQL, HTML (Jinja templates), CSS.
Also used: `bcrypt` (to check and create password hashes — the sample data already stores
`$2b$` bcrypt hashes), and the Google Fonts *Inter* and *Bricolage Grotesque* (same look as
the `CIP_App_frontend.html` prototype). No JavaScript framework.

The database is `database/cip_app_design.sql`, **unchanged**. The app adds no table,
column, view or trigger.

## Who does what

| Role (from the table the user is in) | What they do in the app |
|---|---|
| **Student** (`student`) | Browse certified NGOs and opportunities (matched to their skills), apply, fill the timesheet day by day, submit it, see tasks, report issues, follow every step. |
| **NGO staff** (`institution_staff`) | Accept/reject applications, publish opportunities, plan and assign tasks, check & sign timesheets, write the evaluation sheet, answer issues. |
| **CIP office** (`aui_staff`, department 1) | Verify NGOs, add NGOs and NGO staff accounts, certify opportunities, approve signed timesheets, validate evaluations, inform the Registrar, see every student's progress, reports, audit log. |
| **Registrar** (`aui_staff`, department 2) | Grant (or deny) access to add the CIP course. |
| **Faculty / other AUI staff** (`aui_staff`, other departments) | Read-only view of the students, timesheets and evaluations — to prepare the round table. |

Everyone has messages and notifications. The **Reports** page runs the 24 project queries
(`cip_app_queries_updated.sql`, Q1–Q24); Q2, Q4 and Q5 take a parameter like the Python scripts.

### Timesheet statuses
`Draft` (student records each day) → `Submitted` (NGO checks each day) → `Signed` (NGO signs the
whole timesheet) → `Approved` (CIP office; the placement becomes `Completed`).

A student can be sent to the Registrar when their **approved** hours reach `CIP_MIN_HOURS`
(60 by default) and at least one evaluation is **Validated**.

## Run it on your computer

1. Create the database (once), from the `cipapp` folder:
   ```powershell
   psql -v ON_ERROR_STOP=1 -f database/cip_app_design.sql -U postgres
   ```
2. Install the packages (once):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```
3. Start the site and open http://localhost:5000
   ```powershell
   $env:DATABASE_URL = "postgresql://postgres:YOUR_PASSWORD@localhost:5432/cipapp"
   .\.venv\Scripts\python run.py
   ```

### Signing in
The sample data only contains password hashes, so the login page has **demo accounts**: one
click signs you in as any sample user (student, NGO staff, CIP office, Registrar, faculty).
Turn it off with `DEMO_LOGIN=0` for a real deployment. New students sign up with a password;
the CIP office creates NGO staff accounts with a password.

## Put it on Vercel

Vercel runs the Flask app as a Python serverless function (`api/index.py`, routed by
`vercel.json`). It needs a PostgreSQL database reachable from the internet — Vercel's
**Neon Postgres** integration (free tier) is the simplest.

1. **Put the folder on GitHub** (new repository, upload the `cipapp` folder; `.venv` is ignored).
2. On https://vercel.com → **Add New… → Project** → import the repository → **Deploy**
   (no build settings to change).
3. In the project: **Storage → Create Database → Neon (Postgres)** → connect it to the project.
   Vercel adds `DATABASE_URL` to the environment variables automatically.
4. **Settings → Environment Variables**, add:
   - `SECRET_KEY` = a long random string
   - `DEMO_LOGIN` = `1` for the demo / class presentation, `0` otherwise
   - `CIP_MIN_HOURS` = `60` (optional)
5. **Load the database** (the SQL file, unchanged) into Neon — copy the `DATABASE_URL` value
   from Vercel (Storage → your database → `.env.local` tab), then:
   ```powershell
   $env:DATABASE_URL = "postgresql://...neon.tech/neondb?sslmode=require"
   .\.venv\Scripts\python scripts/load_database.py
   ```
   The script runs the file as-is, only skipping its first 4 psql lines
   (`\c`, `DROP DATABASE`, `CREATE DATABASE`) that a hosted database does not allow.
6. **Deployments → Redeploy** so the new variables are used. Your site is live at
   `https://<project>.vercel.app`.

Alternatively, with the Vercel CLI (needs Node.js): `npm i -g vercel`, then `vercel` and
`vercel --prod` from the `cipapp` folder.

## Notes on the data
- The sample inserts give explicit ids, so the `SERIAL` sequences were never advanced. To keep
  the database exactly as designed, the app gives new rows `MAX(id) + 1` under a table lock
  instead of calling `setval`.
- The sample timesheets total 12–36 hours, and Q8 calls 30 hours "Fulfilled", while the CIP
  rule is 60 hours. With the default `CIP_MIN_HOURS=60`, the sample students already granted
  access show as granted, but no other sample student is eligible yet. Set `CIP_MIN_HOURS=30`
  to match the sample data.
- The FYE 2 prerequisite, the final report and the round table have no table in the design,
  so the app explains them in the student's steps but does not store them.

## Files
```
api/index.py            Vercel entry point
run.py                  local entry point
cip/                    the Flask app
  __init__.py           app factory, filters, CSRF protection
  db.py                 psycopg connection and helpers
  auth.py               sign in / sign up / roles
  public.py             home and NGO directory
  student.py ngo.py cip.py registrar.py timesheets.py messages.py reports.py
  templates/            HTML (Jinja)
  static/css/style.css  CSS
database/cip_app_design.sql   the database (unchanged)
scripts/load_database.py      loads it into a hosted PostgreSQL
```
