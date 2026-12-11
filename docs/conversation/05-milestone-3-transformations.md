# Subagent: Milestone 3: main transformations

[About this export](README.md).

## Prompt from the orchestrating agent

> You are implementing a take-home interview exercise: a converter from Informatica PowerCenter XML to dbt models, in the git repository at ~/Projects/flowline-pwc-demo-lazar. The user approved a plan and runs one fresh agent per milestone. Your job is milestone 3 (plus one small fix) ONLY; then stop and report.
>
> Read first: ASSIGNMENT.md, docs/implementation-plan.md, docs/adr/*.md, docs/conversion-rules.md, GLOSSARY.md, docs/agent-mistakes.md, all of pc2dbt/ and tests/, and `git log`. FLOWLINE_DEMO_JAFFLESHOP.xml is the input (700 KB: parse or search it, don't read it whole).
>
> The user must be able to understand and explain every line, and is new to PowerCenter and dbt. Write small, plain code with short docstrings: one translator function per transformation type, no cleverness, no speculative features. Standard library only. Nothing about the sample data may be hard-coded.
>
> Small fix first: the converter's `--database` default is `data/warehouse.duckdb`, but scripts/load_data.py creates `data/jaffle_shop.duckdb`, so `dbt build` fails unless the flag is passed. Make the default workflow work without the flag, without hard-coding anything Jaffle-Shop-specific in the converter (e.g. rename the file the load script creates to the generic default).
>
> Milestone 3: translators for Expression (stateless only), Filter, Aggregator, Sorter and Joiner, plugged into the existing skip-and-report path.
> - Use pc2dbt/expressions.py: parse(), references(), substitute(), to_sql(tree, columns=..., types=port datatypes, variables=mapping variables).
> - Expression: stateless variable ports (each reference is to a variable defined ABOVE it) are inlined with substitute. Any variable port that reads itself or a variable defined at/below it is stateful: skip that target as unsupported (milestone 5 implements it per ADR 0005). Get this detection right: translating a stateful one as stateless would silently produce wrong output.
> - Joiner: "Normal Join" = inner join. "Master Outer Join" keeps all DETAIL rows: detail left join master. Master ports are those whose PORTTYPE contains MASTER. Don't implement the join warning yet (milestone 5), but follow the XML faithfully. Both inputs may carry same-named columns, so qualify them correctly. Other join types: handle only if trivially correct, else unsupported.
> - Aggregator: group by the GROUPBY ports. A non-group, non-aggregate output port (PowerCenter returns the last row's value) is unsupported. Think about nested/port-level cases such as COUNT(*) and IIF inside SUM.
> - Sorter: pass-through, `distinct` if set. Keep its sort keys accessible for milestone 5's window functions.
> - Filter: where clause.
> - A transformation may feed several downstream ones, and only some ports are connected: connectors determine column names (renaming).
> - Unsupported options on any of these must be reported, never silently ignored.
> - Tests: hand-written fixtures unrelated to Jaffle Shop for each translator, executing the generated SQL in DuckDB on tiny data and checking results (include an unmatched-row case for both join types, and the stateful-variable skip).
> - Done when pytest passes, the converter runs, and `dbt build --project-dir output --profiles-dir output` succeeds on the regenerated, committed output/ for every converted model. The targets needing Router, Union or stateful variables, and their dependents, should be listed as skipped with clear reasons. Report which models converted and their row counts, and sanity-check a few against the raw data (e.g. docs/implementation-plan.md expects orders without items to be dropped by a join, and is_perishable to be always 0).
>
> If you make a real mistake that you catch, add an entry to docs/agent-mistakes.md (what happened, how it was caught, fix). Don't invent any. Commit locally, including the uncommitted change in docs/prompts.md; leave .vscode/ untracked. End the commit message with: Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>. Do not push or publish anything.
>
> Final report: what changed, verification commands with actual results, anything differing from the plan or ADRs, and a short plain-language walkthrough of how a Joiner goes from XML to SQL (with a real generated snippet) so the user can explain it in an interview.

**Tool: Bash**

```text
cat ASSIGNMENT.md docs/implementation-plan.md && ls -R docs pc2dbt tests scripts output | head -80 && git log --stat | head -80 && git status && git diff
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
cat docs/adr/*.md docs/conversion-rules.md GLOSSARY.md docs/agent-mistakes.md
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
cat pc2dbt/parse.py pc2dbt/translate.py pc2dbt/project.py pc2dbt/cli.py pc2dbt/__main__.py pc2dbt/__init__.py
```

Result:

```text
"""Read a PowerCenter XML export into plain Python objects.

This is the intermediate representation: it describes what is in the file and
knows nothing about SQL. Names and values are kept exactly as the XML has them.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass

 [...]
```

**Tool: Bash**

```text
cat pc2dbt/expressions.py
```

Result:

```text
"""PowerCenter expression -> tree -> DuckDB SQL (ADR 0004).

    tree = parse("IIF(ISNULL(PRICE_IN), 0, PRICE_IN / 100)")
    references(tree)                              # ['PRICE_IN']
    to_sql(tree, columns={"PRICE_IN": "price"})   # 'case when price is null then ...'

Only what is listed in this file is supported. Anything else raises Unsupported.
Names are matched without regard to case, as [...]
```

**Tool: Bash**

```text
cat tests/test_convert.py tests/fixtures/skip_chain.xml tests/fixtures/library.xml pytest.ini; ls tests tests/fixtures scripts; cat scripts/*.py; cat .gitignore requirements*.txt output/*.yml
```

Result:

```text
from pathlib import Path

import duckdb
import pytest

from pc2dbt.cli import main
from pc2dbt.parse import parse_file
from pc2dbt.project import convert

FIXTURES = Path(__file__).resolve().parent / "fixtures" [...]
```

**Tool: Bash**

```text
.venv/bin/python -c "
from pc2dbt.parse import parse_file
r=parse_file('FLOWLINE_DEMO_JAFFLESHOP.xml')
from collections import Counter
types=Counter()
attrs={}
for m in r.mappings:
    print('MAPPING',m.name,[(v.name,v.datatype,v.default) for v in m.variables]) [...]
```

Result:

```text
MAPPING m_FL_JS_STAGING_FULL []
MAPPING m_FL_JS_MARTS_ENRICHED [('$$RUN_DATE', 'date/time', '12/31/2025 00:00:00')]
MAPPING m_FL_JS_MARTS_CORE []
Counter({'Source Qualifier': 28, 'Expression': 25, 'Joiner': 16, 'Sorter': 15, 'Aggregator': 9, 'Router': 2, 'Custom Transformation': 2, 'Filter': 1})
('Aggregator', 'Aggregator Data Cache Size') ['Auto']
('Aggregator', 'Aggregator Index Cache Size') ['A [...]
```

**Tool: Bash**

```text
grep -o '<TRANSFORMATION [^>]*>' FLOWLINE_DEMO_JAFFLESHOP.xml | head -5; grep -oE ' [A-Z_]+="' FLOWLINE_DEMO_JAFFLESHOP.xml | sort | uniq -c; grep -c . FLOWLINE_DEMO_JAFFLESHOP.xml; for t in Expression Filter Aggregator Sorter Joiner; do echo "== $t"; awk -v t="$t" 'index($0,"<TRANSFORMATION ") && i [...]
```

Result:

```text
<TRANSFORMATION DESCRIPTION ="" NAME ="SQ_RAW_CUSTOMERS" OBJECTVERSION ="1" REUSABLE ="NO" TYPE ="Source Qualifier" VERSIONNUMBER ="1">
<TRANSFORMATION DESCRIPTION ="" NAME ="EXP_ORDERS" OBJECTVERSION ="1" REUSABLE ="NO" TYPE ="Expression" VERSIONNUMBER ="1">
<TRANSFORMATION DESCRIPTION ="" NAME ="SQ_RAW_PRODUCTS" OBJECTVERSION ="1" REUSABLE ="NO" TYPE ="Source Qualifier" VERSIONNUMBER ="1">
<TRAN [...]
```

**Tool: Bash**

```text
cat > <scratchpad>/dump.py <<'EOF'
from pc2dbt.parse import parse_file
r=parse_file('FLOWLINE_DEMO_JAFFLESHOP.xml')
for m in r.mappings:
    print('\n######',m.name)
    for i in m.instances.values():
        up=sorted({c.from_instance for c in m.incoming(i.name)})
        if i.kind!='TRANSFORMATION [...]
```

Result omitted.

**Tool: Read** (about files outside the project; omitted)

**Tool: Read** (about files outside the project; omitted)

**Tool: Bash**

```text
PYTHONPATH=. .venv/bin/python <scratchpad>/dump.py > <scratchpad>/dump.txt; awk 'NR>330' <scratchpad>/dump.txt | awk '/^-- .* (Aggregator|Filter) /{p=1;print;next} /^--|^TARGET|^####/{p=0; print; next} p{print}  /LOCAL VARIABLE|GROUPBY/ && !p{print} /^    (Master|Normal|NOT)/{print}'
```

Result:

```text
-- JNR_ORDERS_ITEMS_AGG Joiner <- ['AGG_ITEMS_BY_ORDER', 'SQ_STG_ORDERS1'] 
    Master Outer Join ORDER_ID = ORDER_ID1
-- EXP_ORDER_FINANCIALS Expression <- ['JNR_ORDERS_ITEMS_AGG'] 
      v_ITEM_LINES_CL | LOCAL VARIABLE | decimal | GENERAL | 'IIF(ISNULL(ITEM_LINES_IN), 0, ITEM_LINES_IN)'  
      v_ITEM_REVENUE_CL | LOCAL VARIABLE | decimal | GENERAL | 'IIF(ISNULL(ITEM_REVENUE_IN), 0, ITEM_REVENU [...]
```

**Tool: Bash**

```text
grep -o '<TRANSFORMFIELD [^>]*>' FLOWLINE_DEMO_JAFFLESHOP.xml > <scratchpad>/tf.txt; wc -l < <scratchpad>/tf.txt; grep -oE ' [A-Z_]+ ="' <scratchpad>/tf.txt | sort | uniq -c; grep -oE 'DEFAULTVALUE ="[^"]*"' <scratchpad>/tf.txt | sort | uniq -c; grep -oE 'PORTTYPE ="[^"]*"' <scratchpad>/tf.txt | sor [...]
```

Result:

```text
1183
1183  DATATYPE ="
1183  DEFAULTVALUE ="
1183  DESCRIPTION ="
 384  EXPRESSION ="
 384  EXPRESSIONTYPE ="
 174  GROUP ="
 140  ISSORTKEY ="
1183  NAME ="
  77  OUTPUTGROUP =" [...]
```

**Tool: Bash**

```text
.venv/bin/python -c "
import xml.etree.ElementTree as ET
r=ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
from collections import Counter
c=Counter()
for t in r.iter('TRANSFORMATION'):
  for f in t.findall('TRANSFORMFIELD'):
    d=f.get('DEFAULTVALUE') [...]
```

Result:

```text
EXP_SUPPLIES {'DATATYPE': 'double', 'DEFAULTVALUE': '0', 'DESCRIPTION': '', 'EXPRESSION': 'COST/100', 'EXPRESSIONTYPE': 'GENERAL', 'NAME': 'SUPPLY_COST', 'PICTURETEXT': '', 'PORTTYPE': 'OUTPUT', 'PRECISION': '15', 'SCALE': '0'}
EXP_SUPPLIES {'DATATYPE': 'integer', 'DEFAULTVALUE': '0', 'DESCRIPTION': '', 'EXPRESSION': "IIF(PERISHABLE = 'Y' OR PERISHABLE = '1', 1, 0)", 'EXPRESSIONTYPE': 'GENERAL', ' [...]
```

**Tool: Bash**

```text
.venv/bin/python -c "
import xml.etree.ElementTree as ET
r=ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
for t in r.iter('TRANSFORMATION'):
  for f in t.findall('TRANSFORMFIELD'):
    d=f.get('DEFAULTVALUE')
    if d and f.get('PORTTYPE')!='OUTPUT':
      print(t.get('NAME'),f.get('NAME'),f.get [...]
```

Result:

```text
EXP_ORDERS ORDERED_AT INPUT NULL None
EXP_LOCATIONS TAX_RATE INPUT/OUTPUT ERROR('Transformation Error') TAX_RATE
EXP_ORDER_ITEMS ORDER_ID INPUT/OUTPUT ERROR('Transformation Error') ORDER_ID
```

## Assistant

Now I have a clear picture. Starting with the small database fix, then the translators.

**Tool: Bash**

```text
python3 - <<'EOF'
from pathlib import Path
def sub(path, old, new):
    p = Path(path); s = p.read_text(); assert s.count(old) == 1, (path, old); p.write_text(s.replace(old, new))
sub("scripts/load_data.py", 'DATABASE = DATA_DIR / "jaffle_shop.duckdb"', "# The converter's default --database, so the  [...]
```

Result:

```text
........................................................................ [ 94%]
....                                                                     [100%]
76 passed in 0.97s
Converted 9 of 16 targets into output/
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_STAGING_FULL: stg_orders
  converted  m_FL_JS_STAGING_FULL: stg_order_items
  converted  m_FL_JS_STAGING_FULL: s [...]
```

## Assistant

The converter now produces 9 of 16 models. Next, I'll load data under the new default filename and run dbt.

**Tool: Bash**

```text
ls data; .venv/bin/python scripts/load_data.py && .venv/bin/dbt build --project-dir output --profiles-dir output 2>&1 | tail -30; cat output/profiles.yml; git status
```

Result:

```text
csv
jaffle_shop.duckdb
raw.raw_customers: 935 rows
raw.raw_orders: 61948 rows
raw.raw_items: 90900 rows
raw.raw_products: 10 rows
raw.raw_stores: 6 rows
raw.raw_supplies: 65 rows
loaded into ~/Projects/flowline-pwc-demo-lazar/data/warehouse.duckdb
[0m10:23:40  Registered adapter: duckdb=1.11.1 [...]
```

## Assistant

All 9 build. Now I'll read the generated SQL itself rather than trust a green build.

**Tool: Bash**

```text
cd ~/Projects/flowline-pwc-demo-lazar/output/models && cat m_fl_js_marts_core/customers.sql m_fl_js_marts_core/order_items.sql m_fl_js_staging_full/stg_supplies.sql m_fl_js_staging_full/stg_orders.sql
```

Result:

```text
-- Generated by pc2dbt from mapping m_FL_JS_MARTS_CORE, target CUSTOMERS.

with sq_stg_customers as (
    select
        customer_id,
        customer_name
    from {{ ref('stg_customers') }}
),

sq_stg_orders2 as ( [...]
```

## Assistant

Two things in the output need checking against the raw XML: `stg_orders` appears to cross dollars and cents in its final select, and I want to confirm the join sides.

**Tool: Bash**

```text
grep -E 'FROMINSTANCE ="SRT_ORDERS".*TOINSTANCE ="STG_ORDERS"' FLOWLINE_DEMO_JAFFLESHOP.xml | grep -oE '(FROMFIELD|TOFIELD) ="[^"]*"' | paste - -; grep -A40 'NAME ="JNR_ADD_SUPPLY_COST" OBJ' FLOWLINE_DEMO_JAFFLESHOP.xml | grep -E 'PRODUCT_ID' | grep -oE '(NAME|PORTTYPE) ="[^"]*"' | paste - -; grep - [...]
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
cat > <scratchpad>/sanity.py <<'EOF'
import duckdb
db = duckdb.connect("data/warehouse.duckdb", read_only=True)
def q(label, sql): print(label, db.execute(sql).fetchall())
for t in ["stg_customers","stg_orders","stg_order_items","stg_products","stg_supplies","customers","order_items","products","sup [...]
```

Result:

```text
stg_customers [(935,)]
stg_orders [(61948,)]
stg_order_items [(90900,)]
stg_products [(10,)]
stg_supplies [(65,)]
customers [(935,)]
order_items [(90900,)]
products [(10,)]
supplies [(65,)]
raw orders without items [(483,)] [...]
```

**Tool: Bash**

```text
cat > <scratchpad>/check2.py <<'EOF'
import re, duckdb
from pc2dbt.parse import parse_file
from pc2dbt import translate
from pc2dbt.project import upstream_instances
r = parse_file("FLOWLINE_DEMO_JAFFLESHOP.xml")
print("-- target connectors where a column goes to a differently named column that the  [...]
```

Result:

```text
-- target connectors where a column goes to a differently named column that the source also has
m_FL_JS_STAGING_FULL STG_ORDERS SRT_ORDERS.SUBTOTAL -> SUBTOTAL_CENTS
m_FL_JS_STAGING_FULL STG_ORDERS SRT_ORDERS.TAX_PAID -> TAX_PAID_CENTS
m_FL_JS_STAGING_FULL STG_ORDERS SRT_ORDERS.ORDER_TOTAL -> ORDER_TOTAL_CENTS
m_FL_JS_STAGING_FULL STG_ORDERS SRT_ORDERS.SUBTOTAL_CENTS -> SUBTOTAL
m_FL_JS_STAGING_FU [...]
```

**Tool: Bash**

```text
python3 - <<'EOF'
def port(name, kind="INPUT/OUTPUT", datatype="string", expression=None, extra=""):
    e = f' EXPRESSION="{expression}" EXPRESSIONTYPE="GENERAL"' if expression is not None else ""
    return f'            <TRANSFORMFIELD NAME="{name}" PORTTYPE="{kind}" DATATYPE="{datatype}"{e}{extr [...]
```

Result:

```text
........................................................................ [ 64%]
........................................                                 [100%]
112 passed in 1.29s
```

## Assistant

112 tests pass. Now the doc updates: conversion rules, the verification expectations (including the crossed connectors), and a mistake-log entry for the database default.

**Tool: Bash**

```text
python3 - <<'EOF'
from pathlib import Path
def sub(path, old, new):
    p = Path(path); s = p.read_text(); assert s.count(old) == 1, (path, old); p.write_text(s.replace(old, new))
f="docs/conversion-rules.md"
sub(f,"| Joiner, Master Outer | detail `left join` master (all detail rows are kept) |\n"," [...]
```

Result:

```text
........................................................................ [ 64%]
........................................                                 [100%]
112 passed in 1.26s
Converted 9 of 16 targets into output/
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_STAGING_FULL: stg_orders
  converted  m_FL_JS_STAGING_FULL: stg_order_items
  converted  m_FL_JS_STAGING_FULL:  [...]
```

**Tool: Bash**

```text
git add docs output pc2dbt scripts tests && git status --short && git commit -q -F - <<'EOF'
Add Expression, Filter, Aggregator, Sorter and Joiner translators

Milestone 3. The converter now builds 9 of 16 targets, and dbt build
succeeds for all of them. The other 7 are skipped with a reason: they n [...]
```

Result:

```text
M  docs/agent-mistakes.md
M  docs/conversion-rules.md
M  docs/implementation-plan.md
M  docs/prompts.md
A  output/models/m_fl_js_marts_core/customers.sql
A  output/models/m_fl_js_marts_core/order_items.sql
A  output/models/m_fl_js_marts_core/products.sql
A  output/models/m_fl_js_marts_core/supplies.sql
A  output/models/m_fl_js_staging_full/stg_order_items.sql
A  output/models/m_fl_js_staging_full/ [...]
```

**Tool: Bash**

```text
grep -A20 'NAME ="JNR_CUSTOMERS_ORDERS" OBJ' FLOWLINE_DEMO_JAFFLESHOP.xml | grep -E 'TRANSFORMFIELD|Join (Type|Condition)' | sed -E 's/ (DEFAULTVALUE|DESCRIPTION|PICTURETEXT) ="[^"]*"//g'; grep 'TOINSTANCE ="JNR_CUSTOMERS_ORDERS"' FLOWLINE_DEMO_JAFFLESHOP.xml | head -20 | grep -E 'CUSTOMER'
```

Result:

```text
<TRANSFORMFIELD DATATYPE ="string" NAME ="CUSTOMER_ID" PORTTYPE ="INPUT/OUTPUT/MASTER" PRECISION ="100" SCALE ="0"/>
            <TRANSFORMFIELD DATATYPE ="string" NAME ="CUSTOMER_NAME" PORTTYPE ="INPUT/OUTPUT/MASTER" PRECISION ="200" SCALE ="0"/>
            <TRANSFORMFIELD DATATYPE ="decimal" NAME ="LIFETIME_ORDERS" PORTTYPE ="INPUT/OUTPUT" PRECISION ="10" SCALE ="0"/>
            <TRANSFORMF [...]
```

## Final report to the orchestrating agent

> Milestone 3 and the database fix are done and committed locally as `0577d1e`. Nothing was pushed, and `.vscode/` is still untracked. 9 of 16 targets now convert and all 9 build in dbt.
>
> ## What changed (in ~/Projects/flowline-pwc-demo-lazar)
> - `pc2dbt/translate.py`: one function each for Expression, Filter, Aggregator, Sorter and Joiner. Every transformation setting must be on an allow-list, otherwise the target is skipped with the reason. `sort_keys()` exposes Sorter keys for milestone 5.
> - `pc2dbt/variables.py` (new): inlines stateless variable ports. A variable that reads itself or one at/below it skips the target.
> - `pc2dbt/parse.py`: now reads port default values. A meaningful default on an input port is reported as unsupported.
> - `pc2dbt/project.py`: the skip reason now says which Custom Transformation it is (Union).
> - `scripts/load_data.py`: creates `data/warehouse.duckdb`, matching the converter's default. Your old `data/jaffle_shop.duckdb` is still there and can be deleted.
> - Tests: `tests/test_translate.py` and `tests/fixtures/shipping.xml` (a made-up parcel delivery mapping).
> - Docs: conversion rules, verification expectations, agent-mistakes entry 5 (the database name), and your `docs/prompts.md` change.
>
> ## Verification
> | Command | Result |
> |---|---|
> | `.venv/bin/pytest -q` | 112 passed |
> | `.venv/bin/python scripts/load_data.py` | loaded `data/warehouse.duckdb` |
> | `.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/` | converted 9 of 16, exit 1 (expected, because some are skipped) |
> | `.venv/bin/dbt build --project-dir output --profiles-dir output` | PASS=9, ERROR=0 |
>
> | Model | Rows |
> |---|---|
> | stg_customers | 935 |
> | stg_orders | 61,948 |
> | stg_order_items | 90,900 |
> | stg_products | 10 |
> | stg_supplies | 65 |
> | customers | 935 |
> | order_items | 90,900 |
> | products | 10 |
> | supplies | 65 |
>
> Skipped:
> - `stg_locations`, `customer_360`, `order_financials`, `store_daily_kpis`: need Router and Union.
> - `orders`: `EXP_CUSTOMER_ORDER_NUM`, where `v_ORDER_SEQUENCE` reads itself (stateful).
> - `order_item_enriched`, `product_daily_performance`: upstream `stg_locations` was skipped.
>
> Checks against the raw data:
> - `is_perishable` is 0 for all 65 supplies (the raw data has 30 `True`).
> - 483 raw orders have no items. `orders` is skipped, so I ran its CTEs up to `JNR_ORDERS_ITEMS_AGG` by hand: 61,465 rows out of 61,948, so exactly 483 are dropped.
> - `customers`: total lifetime orders (61,948) and total spend match the raw orders. `ordered_at_day` matches the raw date on every row.
> - Total supply cost in `order_items` matches an independent calculation from the raw tables.
>
> ## Finding you should know about: crossed connectors
> The XML wires some columns into targets under each other's names. I checked this in the raw XML for `stg_orders`; the converter follows it faithfully (ADR 0001).
> - `stg_orders`: all three money columns are swapped with their `_cents` versions, so `subtotal` holds cents and `subtotal_cents` holds dollars.
> - `stg_products`: `product_price` and `product_price_cents` are swapped. So `order_items.product_price` is in cents while `supply_cost_per_product` is in dollars.
> - `customer_360` (three columns rotated) and `product_daily_performance` (two swapped) have the same problem, though they aren't built yet.
>
> The plan didn't mention this. I added it to "What to expect when verifying". I suggest making it a third conversion warning in milestone 5, and it is a good interview talking point.
>
> ## Differences from the plan and ADRs, and judgement calls
> - Detail Outer and Full Outer joins are also supported (one line each, tested), though the sample doesn't use them.
> - An Aggregator without group-by ports is reported as unsupported.
> - Default values on output ports are ignored, because they only apply when a calculation fails (`EXP_SUPPLIES` uses 0 there). This is listed under likely sources of wrong output.
> - The "transformation error" default that appears on two input/output ports is treated as PowerCenter's standard filler. This is my assumption; read strictly, it could mean "drop rows where this is NULL".
> - For milestone 5: `EXP_MARK_FIRST_CUSTOMER` only reads variables defined above, so by the ordering rule it counts as stateless and will be inlined. That is faithful (it always yields 0, hence `unique_customers` = 0), but its warning has to be detected separately, because it will not show up as a stateful variable.
>
> ## How a Joiner goes from XML to SQL
> A Joiner has two inputs called master and detail. In the XML, `JNR_CUSTOMERS_ORDERS` looks like this (trimmed):
>
> ```xml
> <TRANSFORMFIELD NAME="CUSTOMER_ID"     PORTTYPE="INPUT/OUTPUT/MASTER"/>
> <TRANSFORMFIELD NAME="LIFETIME_ORDERS" PORTTYPE="INPUT/OUTPUT"/>
> <TRANSFORMFIELD NAME="CUSTOMER_ID1"    PORTTYPE="INPUT"/>
> <TABLEATTRIBUTE NAME="Join Condition" VALUE="CUSTOMER_ID = CUSTOMER_ID1"/>
> <TABLEATTRIBUTE NAME="Join Type"      VALUE="Master Outer Join"/>
>
> <CONNECTOR FROMINSTANCE="SQ_STG_CUSTOMERS" FROMFIELD="CUSTOMER_ID" TOFIELD="CUSTOMER_ID" .../>
> <CONNECTOR FROMINSTANCE="AGG_ORDERS_BY_CUSTOMER" FROMFIELD="CUSTOMER_ID" TOFIELD="CUSTOMER_ID1" .../>
> ```
>
> The `joiner()` function does five things:
> 1. **Sides:** a port with `MASTER` in its type is master; every other port is detail.
> 2. **Inputs:** it follows the connectors. Master ports are fed by customers, detail ports by the orders aggregate.
> 3. **Names:** each port becomes `side.upstream_column`. So `CUSTOMER_ID1` becomes `detail.customer_id`, and the two same-named columns can't be confused.
> 4. **Join type:** "Master Outer Join" keeps all **detail** rows, so it becomes `detail left join master`.
> 5. **Condition:** it is parsed, checked to compare a master port with a detail port, and printed with the qualified names.
>
> The generated SQL:
>
> ```sql
> jnr_customers_orders as (
>     select
>         master.customer_id,
>         master.customer_name,
>         detail.lifetime_orders,
>         detail.first_order_date,
>         detail.last_order_date,
>         detail.lifetime_spend,
>         detail.lifetime_spend_pretax,
>         detail.lifetime_tax_paid
>     from agg_orders_by_customer as detail
>     left join sq_stg_customers as master
>         on master.customer_id = detail.customer_id
> ),
> ```
>
> The point to make in an interview: this keeps every row of the order totals, not every customer. A customer with no orders disappears, which the author probably didn't intend. The converter reproduces it on purpose, and the warning for it comes in milestone 5. The sample data has 935 customers who all have orders, so you only see the effect in a made-up test.
