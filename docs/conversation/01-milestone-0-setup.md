# Subagent: Milestone 0: setup

[About this export](README.md).

## Prompt from the orchestrating agent

> You are implementing a take-home interview exercise: a converter from Informatica PowerCenter XML to dbt models, in the project at ~/Projects/flowline-pwc-demo-lazar. The user approved a plan after a design session, and will have you work through its milestones ONE AT A TIME. In this run, do milestone 0 ONLY, then stop and report. I will send you the next milestone later.
>
> Read first:
> - ASSIGNMENT.md (the brief)
> - docs/implementation-plan.md (the approved plan: layout, defaults, milestones)
> - docs/adr/*.md, docs/conversion-rules.md, GLOSSARY.md (decisions already made; follow them, don't reopen them. If one turns out to be wrong, say so in your report)
> - FLOWLINE_DEMO_JAFFLESHOP.xml is the input (700 KB: search it or parse it, don't read it whole)
>
> The user must be able to understand and explain every line, and is new to PowerCenter and dbt. Keep code small and plain, with few dependencies. The converter itself uses only the Python standard library. Nothing about Jaffle Shop may be hard-coded in the converter.
>
> Milestone 0 (about 15 minutes of work):
> - `git init` (the folder is not a repository yet); add a .gitignore covering the virtualenv, downloaded data, DuckDB files, dbt target/logs and __pycache__.
> - Create a virtualenv (Python 3.12 is available) and install pytest and dbt-duckdb; record them as development dependencies.
> - A script that downloads the six CSVs raw_{customers,orders,items,products,stores,supplies}.csv from https://raw.githubusercontent.com/dbt-labs/jaffle-shop/main/seeds/jaffle-data/ and loads them into a local DuckDB file under schema `raw`, where the generated dbt project's source('raw', ...) will find them. Load supplies.perishable as text, because the plan relies on that. Note the linked jaffle_shop_duckdb repo does not match this XML, which is why dbt-labs/jaffle-shop is used. Check the XML's SOURCE definitions for column names and the schema name.
> - docs/prompts.md already exists; leave it alone. Create docs/agent-mistakes.md with a short header and no invented entries. Only log real mistakes, as they happen, with how each was caught.
> - Done when `dbt --version` works in the virtualenv and the data is loaded into DuckDB (verify row counts: orders should be 61948, items 90900, customers 935).
> - Commit locally. End the commit message with: Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
> - Do not push, create any remote, or publish anything. Do not put personal details in any outgoing request.
>
> Final report: what you created, the commands you ran to verify with their actual results, anything that went wrong or differs from the plan, and a short plain-language explanation of any concept in this milestone the user would need to explain in an interview.

**Tool: Bash**: List project and read brief, plan, glossary

```text
ls -la . docs docs/adr && cat ASSIGNMENT.md docs/implementation-plan.md GLOSSARY.md
```

Result:

```text
.:
total 1448
drwxr-xr-x@ 8 lazar  staff     256 Dec 11 11:52 .
drwxr-xr-x  6 lazar  staff     192 Dec 11 10:57 ..
drwxr-xr-x  3 lazar  staff      96 Dec 11 11:08 .vscode
-rw-r--r--  1 lazar  staff    3675 Dec 11 11:04 ASSIGNMENT.md
-rw-r--r--  1 lazar  staff  728727 Dec 11 10:57 FLOWLINE_DEMO_JAFFLESHOP.xml
-rw-r--r--  1 lazar  staff    1912 Dec 11 11:52 GLOSSARY.md
-rw-r--r--  1 lazar  staff     [...]
```

**Tool: Bash**: Read rules, ADRs, prompts, README

```text
cat docs/conversion-rules.md docs/adr/*.md docs/prompts.md README.md; echo ----; ls -la .vscode; cat .vscode/*
```

Result:

```text
# Conversion rules

| Transformation | SQL |
|---|---|
| Source Qualifier | `select` from `ref()` or `source()`; Source Filter becomes `where`, Select Distinct becomes `distinct` |
| Expression | `select <expressions>`; variable ports per [ADR 0005](adr/0005-variable-ports-as-window-functions.md) |
| Filter | `where <condition>` |
| Joiner, Normal | `inner join` |
| Joiner, Master Outer | detail ` [...]
```

**Tool: Bash**: Inspect XML source definitions and tool versions

```text
python3 - <<'EOF'
import xml.etree.ElementTree as ET
r = ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
for f in r.iter('FOLDER'):
    print('FOLDER', f.get('NAME'))
for s in r.iter('SOURCE'):
    print('SOURCE', {k:s.get(k) for k in ('NAME','DBDNAME','OWNERNAME','DATABASETYPE')})
    for c in s [...]
```

Result:

```text
FOLDER FLOWLINE_DEMO_JAFFLESHOP
SOURCE {'NAME': 'RAW_SUPPLIES', 'DBDNAME': 'XEPDB1_Oracle_32_RAW', 'OWNERNAME': 'RAW', 'DATABASETYPE': 'Oracle'}
     ID varchar2 50
     NAME varchar2 100
     COST number 15
     PERISHABLE varchar2 50
     SKU varchar2 50
SOURCE {'NAME': 'RAW_STORES', 'DBDNAME': 'XEPDB1_Oracle_32_RAW', 'OWNERNAME': 'RAW', 'DATABASETYPE': 'Oracle'}
     ID varchar2 100
     NAME v [...]
```

## Assistant

Context is clear. The XML's sources live in schema `RAW` with tables `RAW_*`, so the target is `raw.raw_*` in DuckDB (names are case-insensitive there). Now the repo, virtualenv and dependencies.

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/.gitignore
# Python
.venv/
__pycache__/
.pytest_cache/

# Downloaded data and local databases
data/ [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/.gitignore (file state is current in your context — no need to Read it back)
```

**Tool: Bash**: Initialise git, create virtualenv, install dependencies

```text
git init && python3.12 -m venv .venv && .venv/bin/pip install --quiet pytest dbt-duckdb 2>&1 | tail -20; .venv/bin/pip list 2>/dev/null | grep -iE '^(pytest|dbt|duckdb)'
```

Result:

```text
Initialized empty Git repository in ~/Projects/flowline-pwc-demo-lazar/.git/

[notice] A new release of pip is available: 24.0 -> 26.3.1
[notice] To update, run: python3.12 -m pip install --upgrade pip
dbt-adapters                 1.25.0
dbt-common                   1.39.0
dbt-core                     1.12.8
dbt-core-experimental-parser 2.0.15
dbt-duckdb                   1.11.1
dbt-extractor      [...]
```

**Tool: Bash**: Check dbt version and preview the CSV files

```text
DO_NOT_TRACK=1 .venv/bin/dbt --version; .venv/bin/pytest --version; mkdir -p "<scratchpad>/peek" && for t in customers orders items products stores supplies; do curl -fsS "https://raw.githubusercontent.com/dbt-labs/jaffle-shop/main/seeds/jaffle-data/raw_$t.csv" -o "<scratchpad>/peek/raw_$t.csv" || e [...]
```

Result:

```text
Core:
  - installed: 1.12.8
  - latest:    1.12.8 - Up to date!

Plugins:
  - duckdb: 1.11.1 - Up to date!


[0m09:57:50  dbt v2 is available, and is the default for new installations. This is dbt Core v1.
          New project - install v2: https://docs.getdbt.com/docs/local/install-dbt?utm_source=dbt-cli [...]
```

**Tool: Bash**: Show DuckDB's auto-detected column types

```text
cd "<scratchpad>" && ~/Projects/flowline-pwc-demo-lazar/.venv/bin/python -I - <<'EOF'
import duckdb
for t in ["customers","orders","items","products","stores","supplies"]:
    rows = duckdb.sql(f"describe select * from read_csv('peek/raw_{t}.csv')").fetchall()
    print(t, [(r[0], r[1]) for r in row [...]
```

Result:

```text
customers [('id', 'VARCHAR'), ('name', 'VARCHAR')]
orders [('id', 'VARCHAR'), ('customer', 'VARCHAR'), ('ordered_at', 'TIMESTAMP'), ('store_id', 'VARCHAR'), ('subtotal', 'BIGINT'), ('tax_paid', 'BIGINT'), ('order_total', 'BIGINT')]
items [('id', 'VARCHAR'), ('order_id', 'VARCHAR'), ('sku', 'VARCHAR')]
products [('sku', 'VARCHAR'), ('name', 'VARCHAR'), ('type', 'VARCHAR'), ('price', 'BIGINT'), ('de [...]
```

## Assistant

Only `perishable` needs an override (DuckDB would make it BOOLEAN). Writing the loader.

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/scripts/load_data.py
"""Download the Jaffle Shop sample CSVs and load them into a local DuckDB file.

Usage:  .venv/bin/python scripts/load_data.py

This is test data setup, not part of the converter.
"""
 [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/scripts/load_data.py (file state is current in your context — no need to Read it back)
```

**Tool: Bash**: Download CSVs and load them into DuckDB

```text
.venv/bin/python scripts/load_data.py
```

Result:

```text
downloading raw_customers.csv
raw.raw_customers: 935 rows
downloading raw_orders.csv
raw.raw_orders: 61948 rows
downloading raw_items.csv
raw.raw_items: 90900 rows
downloading raw_products.csv
raw.raw_products: 10 rows
downloading raw_stores.csv
raw.raw_stores: 6 rows [...]
```

## Assistant

All row counts match the expected numbers. Now the dependency file and the mistakes log.

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/requirements-dev.txt
# Development only. The converter itself uses just the Python standard library.
pytest==9.2.0
dbt-duckdb==1.11.1
duckdb==2.0.1
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/requirements-dev.txt (file state is current in your context — no need to Read it back)
```

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/docs/agent-mistakes.md
# Where the coding agent got something wrong

A log of real mistakes, added when they happen. Each entry says what the agent did, how it was caught and how it was fixed.
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/docs/agent-mistakes.md (file state is current in your context — no need to Read it back)
```

**Tool: Bash**: Run a throwaway dbt model against a copy of the database

```text
P=~/Projects/flowline-pwc-demo-lazar
S=<scratchpad>/dbtcheck
mkdir -p $S/models && cp $P/data/jaffle_shop.duckdb $S/jaffle_shop.duckdb
printf 'name: check\nprofile: check\nflags:\n  send_anonymous_usage_stats: false\n' > $S/dbt_project.yml
printf 'check:\n  target: dev\n  outputs:\n    dev:\n      t [...]
```

Result:

```text
[0m09:58:21  1 of 1 START sql view model main.check_counts .................................. [RUN]
[0m09:58:21  1 of 1 OK created sql view model main.check_counts ............................. [[32mOK[0m in 0.05s]
[0m09:58:21  
[0m09:58:21  Finished running 1 view model in 0 hours 0 minutes and 0.20 seconds (0.20s).
[0m09:58:21  
[0m09:58:21  [32mCompleted successfully[0m
[0m09:58:21   [...]
```

**Tool: Bash**: Rerun loader, check requirements and git status

```text
.venv/bin/python scripts/load_data.py && .venv/bin/pip install --dry-run -r requirements-dev.txt 2>&1 | grep -v notice | tail -3; git status --short; git status --short --ignored | grep '!!'
```

Result:

```text
raw.raw_customers: 935 rows
raw.raw_orders: 61948 rows
raw.raw_items: 90900 rows
raw.raw_products: 10 rows
raw.raw_stores: 6 rows
raw.raw_supplies: 65 rows
loaded into ~/Projects/flowline-pwc-demo-lazar/data/jaffle_shop.duckdb
Requirement already satisfied: lazy-importer>=0.1 in ./.venv/lib/python3.12/site-packages (from importlib-metadata>=4.0->metricflow<1.0,>=0.213.0->dbt-core>=1.8.0->dbt-duckd [...]
```

## Assistant

dbt resolves the sources and sees the data. Committing, leaving out `.vscode/` since it is just editor config with nothing in it.

**Tool: Bash**: Commit locally and show the result

```text
git add .gitignore ASSIGNMENT.md FLOWLINE_DEMO_JAFFLESHOP.xml GLOSSARY.md README.md docs requirements-dev.txt scripts && git commit -q -F - <<'EOF'
Set up project: design docs, dev dependencies, sample data loader

Milestone 0. Includes the input XML, the design decisions, and a script
that download [...]
```

Result:

```text
warning: in the working copy of 'FLOWLINE_DEMO_JAFFLESHOP.xml', CRLF will be replaced by LF the next time Git touches it
commit f3881dbc11811c3e33b3481b73a4abb96bd8dbdd
Author: lazar <[email redacted]>
Date:   Fri Dec 11 11:58:27 2026 +0200

    Set up project: design docs, dev dependencies, sample data loader
    
    Milestone 0. Includes the input XML, the design decisions, and a script
    tha [...]
```

## Assistant

Git warned that it converted the XML's Windows line endings on commit. The input file should stay byte-for-byte as received, so I'll fix that.

**Tool: Bash**: Preserve XML line endings and amend the commit

```text
git config --show-origin core.autocrlf; printf '# Keep the PowerCenter export byte-for-byte as received (it has Windows line endings).\n*.xml -text\n' > .gitattributes && cat >> docs/agent-mistakes.md <<'EOF'

## 1. The input XML's line endings were rewritten on commit (milestone 0)

- **What happen [...]
```

Result:

```text
file:~/.gitconfig	input
committed blob: a712b3dcef0503d6c0828a1c2d7a7ddee2b8423c  -
file on disk:   a712b3dcef0503d6c0828a1c2d7a7ddee2b8423c  -
ef32b15 Set up project: design docs, dev dependencies, sample data loader
?? .vscode/
```

## Final report to the orchestrating agent

> Milestone 0 is done and committed locally (`ef32b15`). There is no remote and nothing was pushed. I stopped here.
>
> **Created** (in ~/Projects/flowline-pwc-demo-lazar)
> - `.gitignore`: virtualenv, `data/`, DuckDB files, dbt target/logs, `__pycache__`.
> - `.gitattributes`: stops git rewriting the XML's line endings.
> - `requirements-dev.txt`: pytest 9.2.0, dbt-duckdb 1.11.1, duckdb 2.0.1, installed in `.venv`.
> - `scripts/load_data.py`: downloads the six CSVs to `data/csv/` and loads them into `data/jaffle_shop.duckdb`, schema `raw`. Safe to re-run.
> - `docs/agent-mistakes.md`: header plus one real entry (below).
>
> Run from scratch: `python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python scripts/load_data.py`
>
> **Verification**
> - `.venv/bin/dbt --version`: Core 1.12.8, duckdb plugin 1.11.1. `pytest --version`: 9.2.0.
> - Loader, run twice with the same counts: customers 935, orders 61948, items 90900, products 10, stores 6, supplies 65.
> - `supplies.perishable` is VARCHAR: 35 `'False'`, 30 `'True'`.
> - CSV column names match the XML's SOURCE fields, ignoring case. The XML's source owner is `RAW`, with tables `RAW_*`.
> - A throwaway dbt project (in the scratchpad, on a copy of the database) ran `source('raw', 'RAW_ORDERS')` and `source('raw', 'RAW_SUPPLIES')` successfully: 61948 orders, 30 perishable rows.
> - The committed XML has the same SHA as the file on disk.
>
> **What went wrong or differs**
> - The first commit converted the XML's CRLF line endings to LF, because the global git config has `core.autocrlf=input`. Git's warning showed it. I added `.gitattributes`, amended the commit and logged it in `agent-mistakes.md`.
> - `dbt --version` prints a notice that dbt v2 is available. We are on Core v1, which works; ignore it.
> - `.vscode/` (an empty recommendations file) is left untracked.
> - `ASSIGNMENT.md` is committed. If the submission repo will be public, the user should decide whether the company's brief belongs in it.
> - `README.md` is still the original demo README; milestone 7 replaces it.
> - No problems found with the ADRs or the plan so far.
>
> **For milestone 1:** the database is `data/jaffle_shop.duckdb`, so the generated dbt profile should point there, and `sources.yml` needs source `raw` with `schema: raw`. Uppercase table names from the XML work because DuckDB ignores case in names. Set `send_anonymous_usage_stats: false` in the generated `dbt_project.yml`.
>
> **Concepts to be able to explain**
> - **dbt:** you write `select` statements in `.sql` files, and dbt runs them in the database and saves each result as a table or view. It doesn't move data into the database, which is why we load the CSVs first.
> - **DuckDB:** a database that lives in a single local file, with no server. `dbt-duckdb` is the adapter that lets dbt talk to it.
> - **`source()` and `ref()`:** `source('raw', 'RAW_ORDERS')` means a table that already exists and dbt didn't build. It is declared in `sources.yml`. `ref('stg_orders')` means another dbt model, and dbt uses these references to decide build order.
> - **Schema:** a namespace inside a database. `raw.raw_orders` is table `raw_orders` in schema `raw`, mirroring the `RAW` owner of the Oracle sources in the XML.
> - **Why `perishable` is loaded as text:** DuckDB would guess boolean from `True`/`False`, but the PowerCenter source declares it as text and the mapping compares it with `'Y'` or `'1'`. Loading it as text keeps the faithful behaviour, so `is_perishable` will always be 0, which the plan expects and which should be flagged rather than silently fixed.
> - **Why a different Jaffle Shop repo:** the assignment links `jaffle_shop_duckdb`, but its data doesn't match this XML; `dbt-labs/jaffle-shop` has the six tables the XML reads.
> - **Virtualenv:** a project-local folder of Python packages, so installing dbt here doesn't affect the rest of the machine.
