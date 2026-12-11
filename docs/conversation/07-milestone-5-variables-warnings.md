# Subagent: Milestone 5: variable ports, warnings, report

[About this export](README.md).

## Prompt from the orchestrating agent

> You are implementing a take-home interview exercise: a converter from Informatica PowerCenter XML to dbt models, in the git repository at ~/Projects/flowline-pwc-demo-lazar. The user approved a plan and runs one fresh agent per milestone. Your job is milestone 5 ONLY (stateful variable ports, three conversion warnings, conversion report); then stop and report.
>
> Read first: ASSIGNMENT.md, docs/implementation-plan.md, docs/adr/*.md (especially 0001, 0005, 0006), docs/conversion-rules.md, GLOSSARY.md, docs/agent-mistakes.md, all of pc2dbt/ and tests/, and `git log`. FLOWLINE_DEMO_JAFFLESHOP.xml is the input (700 KB: parse or search it, don't read it whole).
>
> The user must be able to understand and explain every line, and is new to PowerCenter and dbt. Write small, plain code with short docstrings, consistent with the existing code. No cleverness or speculative features. Standard library only. Nothing about the sample data may be hard-coded: every warning must come from a generic rule.
>
> 1. Variable ports (ADR 0005). Evaluation is top to bottom in port order:
>  - reference to a variable defined above: this row's value, inline (already done);
>  - reference to a variable defined below that is a plain copy of an input/stateless value: previous row's value -> lag() over the sort order (this rule is first on the cut list if it becomes complicated; then report unsupported);
>  - self-reference of the form IIF(cond, v + 1, 1): running counter -> row_number() over restartable groups. Note the condition in this XML, after inlining, is CUSTOMER_ID = CUSTOMER_ID, which is false/NULL when CUSTOMER_ID is NULL, so a NULL restarts the counter; be faithful, including the initial value of a numeric variable (0) and of the previous-row values on the first row (check PowerCenter's defaults rather than guess);
>  - anything else: unsupported.
>  Row order comes from the sort keys of the upstream Sorter (see sort_keys()). Sort keys must be followed to the Expression correctly (renames via connectors; through Routers via REF_FIELD if needed; a Union destroys order; a Joiner/Aggregator does not preserve it). No determinable order -> unsupported. Think about case-insensitive sorters and ties.
> 2. Conversion warnings. Each names the mapping, transformation, what happens, and a suggested mitigation (SQL where possible; see "Mitigation after conversion" in the plan):
>  a. Variable port assigned before it is read, so a "previous row" comparison is always comparing the current row with itself. Must catch BOTH EXP_CUSTOMER_ORDER_NUM (both mappings) and EXP_MARK_FIRST_CUSTOMER. Note the latter reads only variables above it, so it is treated as stateless: detect the warning independently of the stateful path.
>  b. Join direction (docs/conversion-rules.md "Join warning"): Master Outer Join where later logic handles NULLs on columns from the preserved (detail) side. Check which joiners in the XML this actually fires on, and compare with the known cases: JNR_CUSTOMERS_ORDERS, and the JNR_ORDERS_ITEMS_AGG joiners that drop 483 orders without items. If the rule as written misses the latter or fires spuriously, say so and pick a clear rule you can explain (e.g. NULL handling on columns whose side the author evidently expected to be optional); document the choice.
>  c. Crossed connectors: a column is wired into a differently named column while a column with its own name is available there (swaps/rotations into targets such as STG_ORDERS, STG_PRODUCTS, CUSTOMER_360, PRODUCT_DAILY_PERFORMANCE). Avoid false positives from legitimate renames and PowerCenter's numeric suffixes.
>  Also warn on pre/post SQL other than TRUNCATE TABLE (plan Defaults).
> 3. Conversion report: conversion_report.md in the output directory listing every target as converted / converted with warnings / unsupported, with reasons, warnings and mitigations (ADR 0006, GLOSSARY). The same warnings as comments at the top of the affected .sql files. A warning applies to every model whose upstream includes the flagged step. Keep it readable: a reviewer will read it.
>
> Tests: hand-written fixtures unrelated to Jaffle Shop, executing SQL in DuckDB: the counter (both the faithful buggy order and the corrected order giving different results), NULL handling, and each warning firing and NOT firing.
>
> Done when pytest passes, `.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/` converts all 16 (check what exit code is right when there are only warnings: ADR 0006 says non-zero only for unsupported), `.venv/bin/dbt build --project-dir output --profiles-dir output` passes for all 16, and the report names both variable-port cases, the join cases and the crossed connectors. Sanity-check against the data: order counter never restarts, unique_customers = 0, orders has 61465 rows. Commit the regenerated output/.
>
> If you make a real mistake that you catch, add an entry to docs/agent-mistakes.md (what happened, how it was caught, fix). Don't invent any. Commit locally, including uncommitted changes in docs/; leave .vscode/ untracked. End the commit message with: Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>. Do not push or publish anything.
>
> Final report: what changed, verification commands with actual results, the list of warnings emitted on the real XML, anything differing from the plan or ADRs, and a short plain-language walkthrough of how the buggy order counter becomes SQL, so the user can explain it in an interview.

**Tool: Bash**

```text
cd ~/Projects/flowline-pwc-demo-lazar; cat ASSIGNMENT.md docs/implementation-plan.md; ls docs docs/adr pc2dbt tests; git log --stat | head -80; git status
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
cd ~/Projects/flowline-pwc-demo-lazar; cat docs/adr/*.md docs/conversion-rules.md GLOSSARY.md docs/agent-mistakes.md; wc -l pc2dbt/*.py tests/*
```

Result:

```text
Exit code 1
# Convert what the XML does, not what the author meant

The converter reproduces what PowerCenter would compute from the XML, even where that looks like a bug, and emits a conversion warning at each such place. A migration has to produce the same numbers as the old pipeline before anyone can trust it; fixing behaviour is a separate, deliberate step.

## Considered Options

- **Infer th [...]
```

**Tool: Bash**

```text
cd ~/Projects/flowline-pwc-demo-lazar; cat docs/conversion-rules.md GLOSSARY.md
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

**Tool: Bash**

```text
cd ~/Projects/flowline-pwc-demo-lazar; cat pc2dbt/parse.py pc2dbt/project.py pc2dbt/variables.py pc2dbt/cli.py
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
cd ~/Projects/flowline-pwc-demo-lazar; cat pc2dbt/translate.py
```

Result:

```text
"""Translate one PowerCenter instance into SQL.

Each transformation instance becomes one CTE (ADR 0002); a Router becomes one
per output group. A CTE's columns are named after the transformation's ports, so
the next step can select them by following the connectors.
"""

import re
from contextlib import contextmanager
 [...]
```

**Tool: Bash**

```text
cd ~/Projects/flowline-pwc-demo-lazar; cat pc2dbt/expressions.py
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
cd ~/Projects/flowline-pwc-demo-lazar; cat tests/test_translate.py tests/test_convert.py; sed -n 1,80p tests/test_router_union.py; sed -n 1,80p tests/fixtures/shipping.xml; cat docs/prompts.md; git diff
```

Result:

```text
"""One section per transformation type. Generated SQL is run in DuckDB on tiny data."""

import re
from pathlib import Path

import duckdb
import pytest

from pc2dbt.parse import parse_file
from pc2dbt.project import convert [...]
```

**Tool: Bash**

```text
cd ~/Projects/flowline-pwc-demo-lazar; cat > <scratchpad>/x.py <<'EOF'
from pc2dbt.parse import parse_file
from pc2dbt.project import convert, upstream_instances
r = parse_file("FLOWLINE_DEMO_JAFFLESHOP.xml")
m_, s = convert(r)
print(len(m_))
for x in s: print(x)
for m in r.mappings: [...]
```

Result omitted.

**Tool: Read** (about files outside the project; omitted)

**Tool: Bash**

```text
cd ~/Projects/flowline-pwc-demo-lazar; cat > <scratchpad>/y.py <<'EOF'
import sys; sys.path.insert(0,'.')
from pc2dbt.parse import parse_file
r = parse_file("FLOWLINE_DEMO_JAFFLESHOP.xml")
for m in r.mappings:
    print("=====", m.name)
    for i in m.instances.values():
        if i.kind!="TRANSFOR [...]
```

Result:

```text
31151 <scratchpad>/y.txt
===== m_FL_JS_STAGING_FULL
EXP_PRODUCTS PRODUCT_ID OUTPUT 'SKU' GENERAL
EXP_PRODUCTS PRODUCT_NAME OUTPUT 'NAME' GENERAL
EXP_PRODUCTS PRODUCT_TYPE OUTPUT 'TYPE' GENERAL
EXP_PRODUCTS PRODUCT_PRICE OUTPUT 'PRICE/100' GENERAL
EXP_PRODUCTS PRODUCT_PRICE_CENTS OUTPUT 'PRICE' GENERAL
EXP_PRODUCTS PRODUCT_DESCRIPTION OUTPUT 'DESCRIPTION' GENERAL
EXP_PRODUCTS IS_FOOD_ITEM OUTPUT "I [...]
```

**Tool: Bash**

```text
tail -c 16200 <scratchpad>/y.txt
```

Result:

```text
ADD_SUPPLIES.CUSTOMER_NAME -> EXP_ITEM_CALCULATIONS.CUSTOMER_NAME_IN
   JNR_ADD_SUPPLIES.LOCATION_NAME -> EXP_ITEM_CALCULATIONS.LOCATION_NAME_IN
   JNR_ADD_SUPPLIES.REGION -> EXP_ITEM_CALCULATIONS.REGION_IN
   JNR_ADD_SUPPLIES.HAS_PERISHABLE_SUPPLY -> EXP_ITEM_CALCULATIONS.HAS_PERISHABLE_SUPPLY_IN
   SRT_ORDER_ID.ITEM_REVENUE -> AGG_ITEMS_BY_ORDER.ITEM_REVENUE_IN
   AGG_ITEMS_BY_ORDER.ORDER_ID ->  [...]
```

**Tool: ToolSearch**

**Tool: WebSearch**

```text
PowerCenter transformation guide variable ports "initial value" "zero for numeric" "empty strings for string variables" date variables
```

**Tool: WebFetch**

```text
https://docs.informatica.com/data-integration/powercenter/10-5/transformation-guide/working-with-transformations/local-variables/guidelines-for-configuring-variable-ports/variable-initialization.html
```

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/pc2dbt/variables.py
"""Variable ports (ADR 0005).

PowerCenter works through an Expression transformation's variable ports top to
bottom, once per row, and a variable keeps its value until it is assigned again.
So what a reference means depends on port order:

- a  [...]
```

Result:

```text
The file ~/Projects/flowline-pwc-demo-lazar/pc2dbt/variables.py has been updated successfully. (file state is current in your context — no need to Read it back)
```

**Tool: Bash**

```text
python3 - <<'EOF'
p='pc2dbt/variables.py'
s=open(p).read()
s=s.replace("""            result.formulas[name] = _resolve(condition_or_formula=tree, reader=port,
                                             variable_ports=variable_ports, inputs=inputs,
                                             resul [...]
```

Result:

```text
Converted 16 of 16 targets into <scratchpad>/out
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_STAGING_FULL: stg_locations
  converted  m_FL_JS_STAGING_FULL: stg_orders
  converted  m_FL_JS_STAGING_FULL: stg_order_items
  converted  m_FL_JS_STAGING_FULL: stg_products
  converted  m_FL_JS_STAGING_FULL: stg_supplies
  converted  m_FL_JS_MARTS_ENRICHED: customer_360
  converte [...]
```

## Assistant

Stateful variables work on the real XML. Now the warnings.

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/pc2dbt/checks.py
"""Conversion warnings: places where a faithful conversion looks unintended (ADR 0001).

Each check reads the parsed mapping and knows nothing about particular tables.
A warning never changes the generated SQL; it says what happens and how to
chang [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/pc2dbt/checks.py (file state is current in your context — no need to Read it back)
```

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/pc2dbt/report.py
"""The conversion report, and the same warnings as comments in the models."""

import textwrap


def outcome(model):
    """A converted model's outcome, as the report words it.""" [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/pc2dbt/report.py (file state is current in your context — no need to Read it back)
```

**Tool: Bash**

```text
python3 - <<'EOF'
p='pc2dbt/project.py'
s=open(p).read()
def rep(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
rep('''One model per target. A model is the chain of CTEs leading to that target, [...]
```

Result:

```text
Converted 16 of 16 targets into <scratchpad>/out
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_STAGING_FULL: stg_locations
  converted  m_FL_JS_STAGING_FULL: stg_orders (with warnings)
  converted  m_FL_JS_STAGING_FULL: stg_order_items
  converted  m_FL_JS_STAGING_FULL: stg_products (with warnings)
  converted  m_FL_JS_STAGING_FULL: stg_supplies
  converted  m_FL_JS_MARTS_E [...]
```

## Assistant

All the expected cases fire and nothing spurious (the `JNR_ADD_LOCATION_INFO` outer join, whose NULL filter is on the other side, correctly stays quiet). I'll tidy the wording and ordering.

**Tool: Bash**

```text
python3 - <<'EOF'
def edit(p, pairs):
    s=open(p).read()
    for a,b in pairs:
        assert s.count(a)==1,a
        s=s.replace(a,b)
    open(p,'w').write(s)
 [...]
```

Result:

```text
0
[0m10:44:23  7 of 16 OK created sql table model main.customers .............................. [[32mOK[0m in 0.02s]
[0m10:44:23  8 of 16 START sql table model main.products .................................... [RUN]
[0m10:44:23  8 of 16 OK created sql table model main.products ............................... [[32mOK[0m in 0.01s]
[0m10:44:23  9 of 16 START sql table model main.customer_360 [...]
```

## Assistant

16/16 build. The two test failures are expected (new error message, new report file). Now the data sanity checks, including trying the suggested mitigations against the real data.

**Tool: Bash**

```text
cat > <scratchpad>/q.py <<'EOF'
import duckdb, re, glob
db=duckdb.connect('data/warehouse.duckdb', read_only=True)
q=lambda s: print(s,'->',db.execute(s).fetchall())
q("select count(*) from orders")
q("select count(*) from stg_orders")
q("select count(*), count(distinct customer_order_number), max(c [...]
```

Result:

```text
Exit code 1
select count(*) from orders -> [(61465,)]
select count(*) from stg_orders -> [(61948,)]
select count(*), count(distinct customer_order_number), max(customer_order_number), count(*) filter (where customer_order_number=1), count(*) filter (where customer_id is null) from orders -> [(61465, 61465, 61465, 1, 0)]
select count(*) from order_financials -> [(61465,)]
select sum(unique_customer [...]
```

**Tool: Bash**

```text
python3 - <<'EOF'
p='pc2dbt/checks.py'
s=open(p).read()
a=s.index('    ports = {p.name: p for p in transformation.ports}\n    sides')
b=s.index('def null_tests(')
new='''    ports = {p.name: p for p in transformation.ports}
    sides = {"master": set(), "detail": set()}  # the instances that feed ea [...]
```

Result:

````text
right join jnr_add_locations as master
```

### W7. Join direction: JNR_ORDERS_ITEMS_AGG

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: customer_360, order_financials, store_daily_kpis.


**Mitigation.** If every row from SQ_STG_ORDERS1 should be kept, change `left join` to `right join` in CTE jnr_orders_items_agg (in PowerCenter: swap which input is master).
 [...]
````

**Tool: Bash**

```text
awk '/^### /{f=($0 ~ /W1\.|W9\.|W11\.|W14\./)} f' output/conversion_report.md; sed -n 1,30p output/conversion_report.md
```

Result:

```text
### W1. Crossed connectors: STG_ORDERS

Mapping `m_FL_JS_STAGING_FULL`. Affects: stg_orders, customer_360, order_financials, order_item_enriched, product_daily_performance, store_daily_kpis, customers, orders, order_items.

**What happens.** Columns are connected to a different column than the one with their name: SUBTOTAL -> SUBTOTAL_CENTS, TAX_PAID -> TAX_PAID_CENTS, ORDER_TOTAL -> ORDER_TOTAL_C [...]
```

## Assistant

Wording fix for plurals, then the tests with a new fixture (a gym, unrelated to Jaffle Shop).

**Tool: Bash**

```text
python3 - <<'EOF'
p='pc2dbt/checks.py'
s=open(p).read()
a='''        f"But {variables} is set higher in the port list than {reader.name}, so by then it "
        f"already holds this row's value. The test is really {really}: it gives the same "
        "answer on every row (unless the value is NULL) [...]
```

Result:

```text
124:    <MAPPING NAME="m_NUMBER">
125-        <TRANSFORMATION NAME="SQ_PARCELS" TYPE="Source Qualifier">
126-            <TRANSFORMFIELD NAME="PARCEL_NO" PORTTYPE="INPUT/OUTPUT" DATATYPE="string"/>
127-            <TRANSFORMFIELD NAME="HUB" PORTTYPE="INPUT/OUTPUT" DATATYPE="string"/>
--
141:        <TRANSFORMATION NAME="EXP_NUMBER" TYPE="Expression">
142-            <TRANSFORMFIELD NAME="PARCEL_NO [...]
```

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/tests/fixtures/gym.xml
<?xml version="1.0" encoding="Windows-1252"?>
<!-- Hand-written test input, unrelated to Jaffle Shop: members of a gym.
     m_VISITS:   Sorter -> Router -> Expression that numbers each member's visits -> VISIT_LOG
                 The Router [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/tests/fixtures/gym.xml (file state is current in your context — no need to Read it back)
```

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/tests/test_variables.py
"""Stateful variable ports. Generated SQL is run in DuckDB on a few gym visits."""

import re
from pathlib import Path

import duckdb
import pytest [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/tests/test_variables.py (file state is current in your context — no need to Read it back)
```

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/tests/test_warnings.py
"""Each conversion warning: when it fires, and when it must not. Then the report."""

import re
from pathlib import Path

import duckdb
import pytest [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/tests/test_warnings.py (file state is current in your context — no need to Read it back)
```

**Tool: Bash**

```text
.venv/bin/pytest -q 2>&1 | tail -60
```

Result:

```text
........................................................................ [ 41%]
........................................................................ [ 82%]
..F............................                                          [100%]
=================================== FAILURES ===================================
______________________ test_no_row_order_without_a_sorter _____________________ [...]
```

**Tool: Bash**

```text
python3 - <<'EOF'
p='tests/test_variables.py'
s=open(p).read()
a='''def test_no_row_order_without_a_sorter(repository):
    mapping = repository.mappings[0]
    mapping.instances["SRT_VISITS"].type = "Source Qualifier"

    assert "no known row order" in reason_for(repository, "visit_log") [...]
```

Result:

```text
........................................................................ [ 82%]
...............................                                          [100%]
175 passed in 1.39s
ruff not found
```

**Tool: Bash**

```text
cat > <scratchpad>/c.py <<'EOF'
import sys; sys.path[:0]=['.','tests']
from pc2dbt.parse import parse_file
from pc2dbt.project import convert
from test_variables import set_variables, swap_variable_ports
for seq, prev in [("IIF(v_PREV_WHO = $$GYM, 0, 1)", "$$GYM"), ("IIF(v_PREV_WHO = 'x', 0, 1)", "' [...]
```

Result:

```text
CRASH Unsupported $$GYM is not defined on this mapping
['case when row_number() over (partition by  order by member1, visit_order1) = 1 then 1 else 0 end'] []
```

## Assistant

Both confirmed: one crash, and one broken SQL suggestion (`partition by  order by`). Fixing:

**Tool: Bash**

```text
python3 - <<'EOF'
def edit(p, pairs):
    s=open(p).read()
    for a,b in pairs:
        assert s.count(a)==1,a
        s=s.replace(a,b)
    open(p,'w').write(s)
edit('pc2dbt/checks.py', [ [...]
```

Result:

```text
[''] ['EXP_NUMBER.VISIT_NUMBER: $$GYM is not defined on this mapping', 'upstream visit_log was skipped']
[''] []
........................................................................ [ 81%]
.................................                                        [100%]
177 passed in 1.53s
```

## Assistant

Now docs. The plan marks a few observations "not yet built", so I'll verify those against the data before updating.

**Tool: Bash**

```text
.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/ >/dev/null; echo "exit $?"; .venv/bin/dbt build --project-dir output --profiles-dir output 2>&1 | tail -2; .venv/bin/python - <<'EOF'
import duckdb
db=duckdb.connect('data/warehouse.duckdb', read_only=True)
for q in ["select order_va [...]
```

Result:

```text
exit 0
[0m10:47:23  
[0m10:47:23  Done. PASS=16 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=16
select order_value_band, count(*), min(order_total) from order_financials group by 1 
   [('HIGH', 61465, 416)]
select lifetime_spend, lifetime_spend_pretax, lifetime_tax_paid from customer_360 limit 3 
   [(6708, 118508, 111800), (8453, 149553, 141100), (11720, 207320, 195600)]
select count(*), min(c [...]
```

## Assistant

Everything matches the plan's predictions (high-value band takes all 61465 orders, 483 orders without items). Updating the docs.

**Tool: Bash**

```text
python3 - <<'EOF'
def edit(p, pairs):
    s=open(p).read()
    for a,b in pairs:
        assert s.count(a)==1,a
        s=s.replace(a,b)
    open(p,'w').write(s)
 [...]
```

Result:

```text
docs/agent-mistakes.md      | 12 ++++++++++++
 docs/conversion-rules.md    | 29 +++++++++++++++++++++++++++--
 docs/implementation-plan.md | 12 ++++++++----
 docs/prompts.md             |  1 +
 4 files changed, 48 insertions(+), 6 deletions(-)
       1 pc2dbt/__init__.py
       7 pc2dbt/__main__.py
     358 pc2dbt/checks.py
      38 pc2dbt/cli.py
     395 pc2dbt/expressions.py [...]
```

**Tool: Bash**

```text
cat pc2dbt/variables.py; awk 'length>100{print FILENAME": "FNR": "length}' pc2dbt/*.py tests/*.py; grep -rn "inline_variables" pc2dbt tests docs; cat .gitignore
```

Result:

```text
"""Variable ports (ADR 0005).

PowerCenter works through an Expression transformation's variable ports top to
bottom, once per row, and a variable keeps its value until it is assigned again.
So what a reference means depends on port order:

- a variable defined above its reader already holds this row's value, so its
  formula can simply be copied into the reader;
- a variable defined below its rea [...]
```

**Tool: Bash**

```text
python3 - <<'EOF'
def edit(p, pairs):
    s=open(p).read()
    for a,b in pairs:
        assert s.count(a)==1,a
        s=s.replace(a,b)
    open(p,'w').write(s)
edit('pc2dbt/checks.py',[ [...]
```

Result:

```text
177 passed in 1.57s
Converted 16 of 16 targets into output/
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_STAGING_FULL: stg_locations
  converted  m_FL_JS_STAGING_FULL: stg_orders (with warnings)
  converted  m_FL_JS_STAGING_FULL: stg_order_items
  converted  m_FL_JS_STAGING_FULL: stg_products (with warnings)
  converted  m_FL_JS_STAGING_FULL: stg_supplies
  converted  m_FL [...]
```

## Final report to the orchestrating agent

> Milestone 5 is done and committed locally as `25fcaee`, including your `docs/prompts.md` change. Nothing was pushed, and `.vscode/` is still untracked.
>
> ## What changed (in ~/Projects/flowline-pwc-demo-lazar)
> - `pc2dbt/variables.py`: variable-port rules. A variable above its reader is copied in; a variable below it that plainly copies an input becomes `lag()`; `IIF(cond, v + 1, 1)` becomes a counter; anything else is unsupported. The `lag()` rule was not cut.
> - `pc2dbt/translate.py`: builds the SQL for those, and finds the row order by following connectors back to a Sorter through Expressions, Filters and Routers. A Union, Joiner, Aggregator or no Sorter means unsupported.
> - `pc2dbt/checks.py` (new): the warnings. `pc2dbt/report.py` (new): `conversion_report.md` and the comments at the top of the `.sql` files.
> - Tests: `tests/test_variables.py`, `tests/test_warnings.py`, `tests/fixtures/gym.xml`.
> - Docs: `conversion-rules.md`, `implementation-plan.md`, and two real mistakes added to `agent-mistakes.md` (a warning message could crash the converter; the join mitigation did not say which column to use).
> - `output/` regenerated.
>
> ## Verification
> | Command | Result |
> |---|---|
> | `.venv/bin/pytest -q` | 177 passed |
> | `.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/` | 16 of 16 converted, exit 0 (warnings only; ADR 0006 says non-zero only for unsupported) |
> | `.venv/bin/dbt build --project-dir output --profiles-dir output` | PASS=16 WARN=0 ERROR=0 |
>
> Data checks (DuckDB):
> - `orders` has 61465 rows.
> - The order counter runs 1..61465 and never restarts.
> - `unique_customers` sums to 0.
>
> I also applied three suggested fixes by hand to the generated SQL:
> - The counter then restarts for each of the 935 customers.
> - The core orders join gives 61948 rows (the 483 missing orders return).
> - `unique_customers` becomes non-zero.
>
> ## Warnings on the real XML (16; 11 models affected, 5 clean)
> | Id | Type | Where |
> |---|---|---|
> | W1, W2 | Crossed connectors | `STG_ORDERS`, `STG_PRODUCTS` (staging) |
> | W3, W10 | Crossed connectors | `CUSTOMER_360`, `PRODUCT_DAILY_PERFORMANCE` (enriched) |
> | W4, W5, W6, W7, W9 | Join direction | enriched: `JNR_ADD_CUSTOMERS`, `JNR_ADD_LOCATIONS`, `JNR_ADD_SUPPLIES`, `JNR_ORDERS_ITEMS_AGG`, `JNR_CUSTOMERS` |
> | W12, W13, W14, W16 | Join direction | core: `JNR_CUSTOMERS_ORDERS`, `JNR_ITEMS_SUPPLIES`, `JNR_ORDERS_ITEMS_AGG`, `JNR_ADD_SUPPLY_COST` |
> | W8, W15 | Variable port order | `EXP_CUSTOMER_ORDER_NUM` (enriched, core) |
> | W11 | Variable port order | `EXP_MARK_FIRST_CUSTOMER` |
>
> There are no pre/post SQL warnings, since every pre-SQL only truncates its own target.
>
> The join rule as written in `conversion-rules.md` was enough: it catches `JNR_CUSTOMERS_ORDERS` and both `JNR_ORDERS_ITEMS_AGG`. It stays quiet on the one other Master Outer Join, `JNR_ADD_LOCATION_INFO`, whose NULL filter is on the other side. "Handles NULLs" means a later `ISNULL()` on that column.
>
> ## Differences from the plan and ADRs
> - Warnings and the report are in two new files, not in `project.py`.
> - ADR 0002 says one CTE per transformation. A stateful Expression now gets up to three helper CTEs as well, because SQL cannot nest window functions.
> - A warning also applies to models that read an affected model through `ref()`. These show as "through upstream models" in the report.
> - Initial variable values are 0, empty string, or 01/01/0001 for dates. This comes from a web search summary of Informatica's [Variable Initialization](https://docs.informatica.com/data-integration/powercenter/10-5/transformation-guide/working-with-transformations/local-variables/guidelines-for-configuring-variable-ports/variable-initialization.html) page; the page itself returned 403, so open it in a browser before quoting it.
> - Ties in sort keys get no warning; they are listed under likely sources of wrong output.
>
> ## How the buggy order counter becomes SQL
> **What PowerCenter does.** Rows arrive sorted by customer, date and order id. For each row it evaluates two variables from top to bottom, and variables keep their values between rows:
>
> 1. `v_PREV_CUSTOMER_ID = CUSTOMER_ID`
> 2. `v_ORDER_SEQUENCE = IIF(v_PREV_CUSTOMER_ID = CUSTOMER_ID, v_ORDER_SEQUENCE + 1, 1)`
>
> The intent was "same customer as the previous row? add 1, otherwise start again at 1". But line 1 has already overwritten the "previous" value with the current one, so line 2 really asks `CUSTOMER_ID = CUSTOMER_ID`. That is always true, so the counter never restarts. The exception is a NULL customer: `NULL = NULL` is not true in either PowerCenter or SQL, so it restarts at 1.
>
> **What the SQL does**, in three steps (see `output/models/m_fl_js_marts_core/orders.sql`):
>
> 1. `__ordered`: SQL tables have no inherent order, so number the rows using the Sorter's keys (`pc_row_number`).
> 2. `__restarts`: put a 1 on every row where the condition fails and 0 elsewhere, then take a running total: `sum(case when customer_id = customer_id then 0 else 1 end) over (order by pc_row_number)`. Each restart bumps the total, so rows between restarts share a "run number".
> 3. Final CTE: `row_number() over (partition by run number order by pc_row_number)`, which is the position within the run.
>
> | Customer | Condition true? | Run | Counter |
> |---|---|---|---|
> | ann | yes | 0 | 1 |
> | ann | yes | 0 | 2 |
> | bob | yes (the bug) | 0 | 3 |
> | NULL | no | 1 | 1 |
>
> The first row gets 1 because PowerCenter starts the variable at 0 and adds 1.
>
> **In one sentence for the interview:** "The converter reproduces the bug faithfully, so the numbers match the old pipeline, then warns and suggests `row_number() over (partition by customer_id order by ordered_at_day, order_id)` as a separate, reviewed fix."
>
> The sample data has no NULL customers, so there it is simply one run from 1 to 61465.
