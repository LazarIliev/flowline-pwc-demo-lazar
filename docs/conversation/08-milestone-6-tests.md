# Subagent: Milestone 6: end-to-end and reference tests

[About this export](README.md).

## Prompt from the orchestrating agent

> You are implementing a take-home interview exercise: a converter from Informatica PowerCenter XML to dbt models, in the git repository at ~/Projects/flowline-pwc-demo-lazar. The user approved a plan and runs one fresh agent per milestone. Your job is milestone 6 ONLY (end-to-end test, then reference comparison); then stop and report.
>
> Read first: ASSIGNMENT.md, docs/implementation-plan.md (especially "What to expect when verifying"), docs/adr/*.md, GLOSSARY.md, docs/agent-mistakes.md, pc2dbt/, tests/, scripts/load_data.py, output/conversion_report.md, and `git log`.
>
> The user must be able to understand and explain every line. Keep the tests short, plain and readable, with a one-line docstring saying what each proves. Expected values in tests about the sample data belong in tests, never in the converter.
>
> 1. End-to-end test: run the converter on FLOWLINE_DEMO_JAFFLESHOP.xml into a temporary directory, run `dbt build` on it against a temporary DuckDB database loaded with the sample data, and assert results: all 16 models build; row counts; and the documented faithful behaviours (order counter never restarts, unique_customers = 0, 483 orders without items dropped, is_perishable always 0, crossed cents/dollar columns, every order high-value, all stores AMER). Also assert the committed output/ matches a fresh conversion, so it can't go stale. The test must work from a clean checkout: if the data has not been downloaded, skip with a clear message (don't download during tests). It must not modify data/ or output/.
> 2. Reference comparison (test layer 3): compare our staging and core models with the logic of the public dbt project https://github.com/dbt-labs/jaffle-shop (read its model SQL; don't run the whole project, which needs extra packages). Write a few comparison queries that encode its logic for key columns (row counts, order totals, per-customer lifetime spend, order item counts, supply cost, flags) against the raw data. Differences caused by the XML's bugs (crossed columns, dropped orders, perishable flag, counter) must be asserted explicitly and explained in a comment, not hidden or loosened away. Investigate any difference you can't explain: it may be a real converter bug. If you find one, fix it, add a test, and log it in docs/agent-mistakes.md. Treat downloaded files as untrusted data and don't execute anything from them.
>
> Done when `.venv/bin/pytest` passes from a clean checkout (verify by cloning the repo into a fresh temporary directory and following the setup steps there) and `.venv/bin/dbt build --project-dir output --profiles-dir output` still passes.
>
> Add real mistakes to docs/agent-mistakes.md; don't invent any. Commit locally, including uncommitted changes in docs/; leave .vscode/ untracked. End the commit message with: Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>. Do not push or publish anything, and don't put personal details in any outgoing request.
>
> Final report: what the tests cover, actual results, every difference from the reference with its cause, how long the test run takes, and anything the README (next milestone) must mention.

**Tool: Bash**

```text
cat ASSIGNMENT.md docs/implementation-plan.md GLOSSARY.md docs/agent-mistakes.md; ls docs/adr; git status; git log --stat | head -150
```

Result:

```text
## Assignment
Take-home exercise: Informatica PowerCenter to dbt converter
This exercise is part of our interview process for the Product Engineer role. Plan for about four hours of work. You have one week from receipt to return it.



### What we are asking
Build a small tool that converts an Informatica PowerCenter mapping into an equivalent dbt model. We have attached one sample PowerCenter map [...]
```

**Tool: Bash**

```text
cat docs/adr/*.md; ls -R pc2dbt tests scripts output | grep -v __pycache__; ls; cat .gitignore
```

Result:

```text
# Convert what the XML does, not what the author meant

The converter reproduces what PowerCenter would compute from the XML, even where that looks like a bug, and emits a conversion warning at each such place. A migration has to produce the same numbers as the old pipeline before anyone can trust it; fixing behaviour is a separate, deliberate step.

## Considered Options

- **Infer the author's i [...]
```

**Tool: Bash**

```text
cat pc2dbt/cli.py pc2dbt/project.py pc2dbt/report.py scripts/load_data.py README.md requirements-dev.txt pytest.ini; cat tests/test_convert.py; git diff; cat output/profiles.yml output/dbt_project.yml; ls data
```

Result:

```text
"""Command line: python -m pc2dbt <file.xml> -o output/"""

import argparse

from pc2dbt.parse import parse_file
from pc2dbt.project import convert, write_project
from pc2dbt.report import outcome


def main(argv=None): [...]
```

**Tool: Bash**

```text
cat output/conversion_report.md docs/conversion-rules.md output/models/sources.yml
```

Result:

```text
# Conversion report

16 targets: 5 converted, 11 converted with warnings, 0 unsupported.

A warning means the model computes what PowerCenter would compute, but that looks unintended. Nothing has been corrected.

| Mapping | Target | Outcome | Own warnings | Through upstream models |
|---|---|---|---|---|
| m_FL_JS_STAGING_FULL | stg_customers | converted |  |  |
| m_FL_JS_STAGING_FULL | stg_locat [...]
```

**Tool: Bash**

```text
for f in output/models/*/{stg_*,customers,order_items,orders,products,supplies}.sql; do [ -f $f ] && echo "=== $f" && cat $f; done; .venv/bin/pytest -q 2>&1 | tail -5; .venv/bin/dbt build --project-dir output --profiles-dir output 2>&1 | tail -15
```

Result:

```text
=== output/models/m_fl_js_staging_full/stg_customers.sql
-- Generated by pc2dbt from mapping m_FL_JS_STAGING_FULL, target STG_CUSTOMERS.

with sq_raw_customers as (
    select
        id,
        name
    from {{ source('raw', 'raw_customers') }}
)
 [...]
```

## Assistant

Existing state is green (177 tests, 16/16 models). Now I'll fetch the reference project's model SQL, reading it only as text.

**Tool: Bash**

```text
D=<scratchpad>/reference_$(date +%s); mkdir -p "$D" && echo $D && curl -sS -A "demo-client" "https://api.github.com/repos/dbt-labs/jaffle-shop/git/trees/main?recursive=1" -o "$D/tree.json" && curl -sS -A demo-client "https://api.github.com/repos/dbt-labs/jaffle-shop/commits/main" -o "$D/commit.json" [...]
```

Result:

```text
<scratchpad>/reference_1796986932
5beb145b00f5465ec759cfcdd9745e858818cf95
dbt_project.yml
macros
macros/cents_to_dollars.sql
macros/generate_schema_name.sql
models
models/marts
models/marts/customers.sql
models/marts/customers.yml [...]
```

**Tool: Bash**

```text
D=<scratchpad>/reference_1796986932; for p in macros/cents_to_dollars.sql models/staging/stg_{customers,locations,order_items,orders,products,supplies}.sql models/marts/{customers,locations,order_items,orders,products,supplies}.sql; do mkdir -p "$D/$(dirname $p)"; curl -sS -A demo-client "https://ra [...]
```

Result:

```text
=== macros/cents_to_dollars.sql
{# A basic example for a project-wide macro to cast a column uniformly #}

{% macro cents_to_dollars(column_name) -%}
    {{ return(adapter.dispatch('cents_to_dollars')(column_name)) }}
{%- endmacro %}

{% macro default__cents_to_dollars(column_name) -%}
    ({{ column_name }} / 100)::numeric(16, 2)
{%- endmacro %} [...]
```

**Tool: Bash**

```text
python3 -c "
from pc2dbt.parse import parse_file
r=parse_file('FLOWLINE_DEMO_JAFFLESHOP.xml')
m=next(m for m in r.mappings if m.name=='m_FL_JS_MARTS_CORE')
t=m.transformations['EXP_ORDERS_CALC']
print(t)
for c in m.incoming('EXP_ORDERS_CALC'): print(c)
print() [...]
```

Result:

```text
Transformation(name='EXP_ORDERS_CALC', type='Expression', template='', ports=[Port(name='ORDER_ID', port_type='INPUT/OUTPUT', datatype='string', expression='ORDER_ID', expression_type='GENERAL', group='', ref_field='', is_sort_key=False, sort_direction='', default_value=''), Port(name='CUSTOMER_ID', port_type='INPUT/OUTPUT', datatype='string', expression='CUSTOMER_ID', expression_type='GENERAL', g [...]
```

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
import duckdb
db=duckdb.connect('data/warehouse.duckdb',read_only=True)
q=lambda s: print(s,'\n  ->',db.execute(s).fetchall()[:8])
for t in ['raw_customers','raw_orders','raw_items','raw_products','raw_stores','raw_supplies']:
    q(f"select count(*) from raw.{t}")
    pri [...]
```

Result:

```text
select count(*) from raw.raw_customers 
  -> [(935,)]
[('id', 'VARCHAR', 'YES', None, None, None), ('name', 'VARCHAR', 'YES', None, None, None)]
select count(*) from raw.raw_orders 
  -> [(61948,)]
[('id', 'VARCHAR', 'YES', None, None, None), ('customer', 'VARCHAR', 'YES', None, None, None), ('ordered_at', 'TIMESTAMP', 'YES', None, None, None), ('store_id', 'VARCHAR', 'YES', None, None, None), ('s [...]
```

**Tool: Bash**

```text
grep -n 'TOINSTANCE="STG_ORDERS"' FLOWLINE_DEMO_JAFFLESHOP.xml | grep -i 'total\|subtotal'; grep -n '<TRANSFORMFIELD [^>]*EXPRESSION="ORDER_TOTAL[^"]*"[^>]*' FLOWLINE_DEMO_JAFFLESHOP.xml | head; .venv/bin/python - <<'EOF'
import duckdb
db=duckdb.connect('data/warehouse.duckdb',read_only=True)
q=lamb [...]
```

Result:

```text
select count(*), min(order_total), max(order_total), sum(subtotal) from raw.raw_orders o where not exists (select 1 from raw.raw_items i where i.order_id=o.id) 
  -> [(483, 0, 0, 0)]
select count(*) from raw.raw_orders where order_total=0 
  -> [(483,)]
select min(order_total), max(order_total), count(distinct order_value_band), min(order_value_band) from order_financials 
  -> [(416, 10494, 1, 'H [...]
```

**Tool: Bash**

```text
grep 'CONNECTOR ' FLOWLINE_DEMO_JAFFLESHOP.xml | grep 'TOINSTANCE *= *"STG_ORDERS"' | grep -o 'FROMFIELD *="[^"]*"\|TOFIELD *="[^"]*"' | paste - - ; grep 'EXPRESSION *="[^"]*\(TOTAL\)[^"]*/ *100' FLOWLINE_DEMO_JAFFLESHOP.xml | grep -o ' NAME *="[^"]*"\|EXPRESSION *="[^"]*"' | paste - -; grep -m3 'TO [...]
```

Result:

```text
FROMFIELD ="ORDER_ID"	TOFIELD ="ORDER_ID"
FROMFIELD ="CUSTOMER_ID"	TOFIELD ="CUSTOMER_ID"
FROMFIELD ="LOCATION_ID"	TOFIELD ="LOCATION_ID"
FROMFIELD ="ORDERED_AT_DAY"	TOFIELD ="ORDERED_AT_DAY"
FROMFIELD ="SUBTOTAL"	TOFIELD ="SUBTOTAL_CENTS"
FROMFIELD ="TAX_PAID"	TOFIELD ="TAX_PAID_CENTS"
FROMFIELD ="ORDER_TOTAL"	TOFIELD ="ORDER_TOTAL_CENTS"
FROMFIELD ="SUBTOTAL_CENTS"	TOFIELD ="SUBTOTAL"
FROMFIELD  [...]
```

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
import duckdb
db=duckdb.connect('data/warehouse.duckdb',read_only=True)
q=lambda s: print(s,'\n  ->',db.execute(s).fetchall()[:8])
q("""select count(*), count(*) filter (a.lifetime_spend_pretax=c.lifetime_spend and a.lifetime_tax_paid=c.lifetime_spend_pretax and a.lifetime [...]
```

Result:

```text
select count(*), count(*) filter (a.lifetime_spend_pretax=c.lifetime_spend and a.lifetime_tax_paid=c.lifetime_spend_pretax and a.lifetime_spend=c.lifetime_tax_paid) from customer_360 a join customers c using (customer_id) 
  -> [(935, 935)]
select min(margin_pct), max(margin_pct), min(perishable_sales_flag), max(perishable_sales_flag) from product_daily_performance 
  -> [(0, 0, 0.9965, 0.99890000 [...]
```

## Assistant

Everything checks out. Now the code: a shared fixture that converts and builds once into a temp directory.

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
from pathlib import Path
p=Path('scripts/load_data.py'); s=p.read_text()
s=s.replace('''def main():
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DATABASE)) as db:''','''def main(database=DATABASE):
    CSV_DIR.mkdir(parents=True, exist_ok=True [...]
```

Result:

```text
........................................................................ [ 36%]
........................................................................ [ 72%]
........................................................                 [100%]
============================= slowest 8 durations ==============================
3.80s setup    tests/test_end_to_end.py::test_all_16_models_build
0.20s call    [...]
```

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
from pathlib import Path
def sub(f, old, new):
    p=Path(f); s=p.read_text(); assert s.count(old)==1, old; p.write_text(s.replace(old,new))
sub('tests/test_end_to_end.py','''    return {
        str(p.relative_to(project)): p.read_text() for p in paths if p.name != ".user [...]
```

Result:

```text
ac33f0a64c483a25136361eed6c4cabea1c03ecd  -
........................................................................ [ 72%]
........................................................                 [100%]
200 passed in 6.16s
ac33f0a64c483a25136361eed6c4cabea1c03ecd  -
1 passed, 11 deselected in 0.07s
1 passed, 11 deselected in 0.07s
1 passed, 11 deselected in 0.07s
--- stale check actually fails on [...]
```

## Assistant

`data/` and `output/` are byte- and timestamp-identical after a test run, and the staleness check does fail on a stale file. Committing, then verifying from a fresh clone.

**Tool: Bash**

```text
git add docs pytest.ini scripts/load_data.py tests/conftest.py tests/test_end_to_end.py tests/test_reference.py && git status --short && git commit -q -F - <<'EOF'
Add end-to-end test and comparison with the dbt Jaffle Shop reference

Milestone 6. The end-to-end test converts the sample XML into a t [...]
```

Result:

```text
M  docs/agent-mistakes.md
M  docs/implementation-plan.md
M  docs/prompts.md
M  pytest.ini
M  scripts/load_data.py
A  tests/conftest.py
A  tests/test_end_to_end.py
A  tests/test_reference.py
?? .vscode/
7cb80a3 Add end-to-end test and comparison with the dbt Jaffle Shop reference [...]
```

**Tool: Bash**

```text
C=$(mktemp -d <scratchpad>/clone.XXXXXX) && git clone -q ~/Projects/flowline-pwc-demo-lazar $C/repo && cd $C/repo && echo $C/repo && ~/Projects/flowline-pwc-demo-lazar/.venv/bin/python --version && python3 --version; ~/Projects/flowline-pwc-demo-lazar/.venv/bin/python -c "import sys;print(sys.base_p [...]
```

Result:

```text
<scratchpad>/clone.1jT1vV/repo
Python 3.12.4
Python 3.12.4
/Library/Frameworks/Python.framework/Versions/3.12

[notice] A new release of pip is available: 24.0 -> 26.3.1
[notice] To update, run: python3.12 -m pip install --upgrade pip
=== pytest before data
SKIPPED [1] tests/test_reference.py:164: sample data not downloaded: run `.venv/bin/python scripts/load_data.py`
SKIPPED [1] tests/test_refere [...]
```

## Assistant

Clean clone works. Final check in the real repository.

**Tool: Bash**

```text
.venv/bin/pytest -q 2>&1 | tail -1; .venv/bin/dbt build --project-dir output --profiles-dir output 2>&1 | tail -1; git status --short; git log --oneline | head -1; wc -l tests/conftest.py tests/test_end_to_end.py tests/test_reference.py
```

Result:

```text
200 passed in 5.95s
[0m11:05:51  Done. PASS=16 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=16
?? .vscode/
7cb80a3 Add end-to-end test and comparison with the dbt Jaffle Shop reference
      44 tests/conftest.py
     161 tests/test_end_to_end.py
     252 tests/test_reference.py
     457 total
```

## Final report to the orchestrating agent

> Milestone 6 is done and committed locally as 7cb80a3, not pushed. Only `.vscode/` is untracked.
>
> ## Results
> - `.venv/bin/pytest`: 200 passed (177 existing, 23 new), about 6-7 s in total. About 4 s of that is the one-off convert, load and `dbt build` that the data tests share.
> - Fresh clone (new venv, `pip install -r requirements-dev.txt`): before the data download, 178 passed and 22 skipped with the message "sample data not downloaded: run `.venv/bin/python scripts/load_data.py`". After the download, 200 passed. `dbt build` on the clone's `output/`: 16/16.
> - Main repo: `dbt build --project-dir output --profiles-dir output` gives 16/16.
> - A test run leaves `data/` and `output/` unchanged (checked file sizes and timestamps).
>
> ## What the new tests cover
> All in ~/Projects/flowline-pwc-demo-lazar/tests/:
> - `conftest.py`: converts the XML into a temp folder, loads a temp DuckDB and runs `dbt build`, once per test run.
> - `test_end_to_end.py` (12 tests):
>   - committed `output/` matches a fresh conversion (needs no data; I confirmed it fails on an edited file)
>   - all 16 models build, with their row counts
>   - order counter runs 1 to 61465 without restarting
>   - `unique_customers` is always 0
>   - exactly the 483 orders without items are dropped
>   - perishable flag is always 0
>   - cents and dollar columns are crossed in staging
>   - swapped columns in `customer_360` and `product_daily_performance`
>   - every order is high-value
>   - all 6 stores are AMER
> - `test_reference.py` (11 tests): restates the logic of dbt-labs/jaffle-shop (commit 5beb145) as SQL views over the raw data and compares row for row. Its SQL was only read, nothing from it was run.
>
> Other changes: `scripts/load_data.py` `main()` now takes an optional database path, and `pytest.ini` adds `scripts` to the Python path.
>
> ## Differences from the reference
> No unexplained differences and no converter bug found.
>
> Matching exactly: `stg_customers`, `stg_order_items`, `stg_locations` (shared columns), item, food and drink counts per order, supply cost, food and drink flags, customer order counts, first and last order dates, and customer type. The `products` and `supplies` marts are copies of staging, as in the reference.
>
> | Difference | Cause |
> |---|---|
> | `stg_orders`: `*_cents` columns hold dollars, the others cents | Crossed connectors into `STG_ORDERS` |
> | `stg_products`: same for the two price columns | Crossed connectors into `STG_PRODUCTS` |
> | `order_items.product_price` and `orders.order_items_subtotal` are 100x the reference | Same price swap |
> | `customers` lifetime spend, pretax and tax are 100x | Order swap |
> | `orders.subtotal`, `tax_paid`, `order_total` are 1/100 of the reference | Order swap: the mapping computes `SUBTOTAL_CENTS / 100` on a column already in dollars |
> | `orders` has 61465 rows against 61948 | Join direction in `JNR_ORDERS_ITEMS_AGG`; all 483 missing orders have a total of 0, so revenue is unaffected |
> | 0 perishable supplies against 30 | Mapping tests for `'Y'`/`'1'`, data holds `True`/`False` |
> | `customer_order_number` max 61465 against 231 | Variable port order |
> | Flags are 1/0, not true/false | The mapping's own data type |
> | Reference has `supply_uuid` and a `locations` mart; ours has `region`, `supply_cost_cents`, `has_perishable_supply` and differently named date and count columns | The XML defines different columns |
>
> The enriched marts have no counterpart in the reference, so only the end-to-end tests cover them.
>
> ## One agent mistake logged (no. 8)
> The implementation plan said everything downstream of the crossed columns is in cents. The `orders` mart is actually 1/100 of dollars (largest order total 1.05). I checked the XML directly: the converter was right and the note was wrong. The plan is corrected.
>
> ## For the README (milestone 7)
> - Setup, verified on Python 3.12.4 in the fresh clone:
>   1. `python3 -m venv .venv`
>   2. `.venv/bin/pip install -r requirements-dev.txt`
>   3. `.venv/bin/python scripts/load_data.py` (needs network)
>   4. `.venv/bin/pytest`
>   5. `.venv/bin/dbt build --project-dir output --profiles-dir output`
> - Run dbt from the repo root, because the database path in `profiles.yml` is relative.
> - Without step 3 the data tests are skipped, so "passed" alone does not mean the end-to-end tests ran.
> - To regenerate `output/`: `.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/`. The staleness test requires this after any converter change.
> - The data script downloads from the `main` branch of jaffle-shop, which is not pinned. If upstream changes the CSVs, the expected counts will fail.
> - The reference used is `dbt-labs/jaffle-shop`, not the `jaffle_shop_duckdb` linked in the assignment, which does not match this XML.
> - Lead the "where output looks wrong" section with the money units: `orders` amounts are 1/100 of dollars, `customers` spend and item prices are in cents, and supply costs are in dollars. So `order_financials` gross margins come out around 99.7%.
> - The current `README.md` is still the original repo's description and has none of this yet.
