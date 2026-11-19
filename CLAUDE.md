# PitStop — Smart Workshop and Fleet Maintenance System

University database project (Haliç University, Database Systems I). MySQL 8.0 (InnoDB), later a FastAPI backend and a Streamlit UI.

## Always
- **Follow `docs/PLAN.md`.** It defines the build order, the business-rule algorithms, the tests and the phases. Work phase by phase; stop at the end of each phase, summarize and wait for approval.
- The design report is `docs/Squad_12_Assigment1.pdf`. Where it conflicts with PLAN.md, PLAN.md wins (see PLAN.md section 3).
- Database: `pitstop` (lowercase), reached through the `dbhub` MCP server. Never touch any other database. Never `DROP DATABASE`.
- Write SQL to the files in `sql/` first, then run it, so the database always matches the files.
- Never write passwords, keys or connection strings into any file except `.env` (git-ignored).
- SQL identifiers and SQL comments in English. Explanations to the user in Turkish.
- Business-rule errors: `SIGNAL SQLSTATE '45000'` with a message that starts with the rule code (`BR-xx:` or `Dx:`).
- Do not add, remove or change tables, columns or rules beyond PLAN.md without asking; log approved changes in `docs/DEVIATIONS.md`.
