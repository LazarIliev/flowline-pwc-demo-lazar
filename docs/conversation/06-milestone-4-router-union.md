# Subagent: Milestone 4: Router and Union

[About this export](README.md).

## Prompt from the orchestrating agent

> You are implementing a take-home interview exercise: a converter from Informatica PowerCenter XML to dbt models, in the git repository at ~/Projects/flowline-pwc-demo-lazar. The user approved a plan and runs one fresh agent per milestone. Your job is milestone 4 (Router and Union translators) ONLY; then stop and report.
>
> Read first: ASSIGNMENT.md, docs/implementation-plan.md, docs/adr/*.md, docs/conversion-rules.md, GLOSSARY.md, docs/agent-mistakes.md, all of pc2dbt/ and tests/, and `git log`. FLOWLINE_DEMO_JAFFLESHOP.xml is the input (700 KB: parse or search it, don't read it whole).
>
> The user must be able to understand and explain every line, and is new to PowerCenter and dbt. Write small, plain code with short docstrings, consistent with the existing translators. No cleverness or speculative features. Standard library only. Nothing about the sample data may be hard-coded.
>
> Router: one CTE per output group that is connected downstream, each with its own `where` on the group's filter condition; output ports map to input ports via their reference field. A row can satisfy several groups and then goes to each. The default group takes rows matching none of the group conditions (be careful with NULL: a condition evaluating to NULL is not a match, so such rows go to the default group). Several downstream transformations read different groups of the same Router, so check how the existing CTE naming/assembly copes with one instance producing several CTEs, and keep names collision-free.
>
> Union: it is a "Custom Transformation" whose template name is Union Transformation (any other Custom Transformation stays unsupported). `union all`, with each input group's ports matched to the output ports by position within the group (verify against the XML how PowerCenter links them, e.g. FIELDDEPENDENCY elements, rather than assuming order; group names and port suffixes in this XML are deliberately confusing, e.g. a group named APAC whose ports are suffixed 2). Handle an input port that is not connected correctly or report it as unsupported.
>
> Settings that could change output and aren't translated must be reported as unsupported, as the other translators do. Sort keys for milestone 5 (see sort_keys()) must still work downstream of these where meaningful; note that a union destroys ordering.
>
> Tests: hand-written fixtures unrelated to Jaffle Shop, executing the SQL in DuckDB on tiny data: overlapping groups, default group with a NULL, union column order.
>
> Done when pytest passes and `.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/` followed by `.venv/bin/dbt build --project-dir output --profiles-dir output` succeeds, `stg_locations` has one row per store (6), and anything still skipped is skipped only because of stateful variable ports (or depends on such a model). Commit the regenerated output/. Report which models convert, row counts, and sanity checks (e.g. that no order is lost or duplicated by the router+union).
>
> Do NOT implement stateful variables, warnings or the conversion report (milestone 5).
>
> If you make a real mistake that you catch, add an entry to docs/agent-mistakes.md (what happened, how it was caught, fix). Don't invent any. Commit locally, including the uncommitted changes in docs/; leave .vscode/ untracked. End the commit message with: Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>. Do not push or publish anything.
>
> Final report: what changed, verification commands with actual results, anything differing from the plan or ADRs, and a short plain-language walkthrough of Router + Union using the region example, so the user can explain it in an interview.

**Tool: Bash**

```text
cat ASSIGNMENT.md docs/implementation-plan.md GLOSSARY.md docs/agent-mistakes.md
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
cat docs/conversion-rules.md docs/adr/*.md; git log --stat | head -80; git status; git diff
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
ls -R pc2dbt tests output | grep -v pycache; wc -l pc2dbt/*.py pc2dbt/**/*.py tests/*.py
```

Result:

```text
output:
dbt_project.yml
logs
models
profiles.yml
target

output/logs:
dbt.log
 [...]
```

**Tool: Bash**

```text
cat pc2dbt/parse.py pc2dbt/translate.py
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
cat pc2dbt/project.py pc2dbt/variables.py pc2dbt/cli.py
```

Result:

```text
"""Turn a parsed repository into a dbt project on disk.

One model per target. A model is the chain of CTEs leading to that target,
followed by the target's own select.
"""

import textwrap
from collections import Counter
from dataclasses import dataclass
from pathlib import Path [...]
```

**Tool: Bash**

```text
cat tests/test_translate.py tests/test_convert.py; head -150 tests/fixtures/shipping.xml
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
cat > <scratchpad>/dump.py <<'EOF'
import xml.etree.ElementTree as ET
r = ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
for m in r.iter('MAPPING'):
    for t in m.findall('TRANSFORMATION'):
        if t.get('TYPE') in ('Router','Custom Transformation'):
            print('=====', m.get('NAME'), [...]
```

Result:

```text
Exit code 1
===== m_FL_JS_STAGING_FULL <TRANSFORMATION DESCRIPTION="" NAME="RTR_REGION" OBJECTVERSION="1" REUSABLE="NO" TYPE="Router" VERSIONNUMBER="1">
            <GROUP DESCRIPTION="" NAME="INPUT" ORDER="1" TYPE="INPUT" />
            <GROUP DESCRIPTION="" EXPRESSION="REGION = 'APAC'&#13;&#10;" NAME="G_APAC" ORDER="2" TYPE="OUTPUT" />
            <GROUP DESCRIPTION="Path for the data when none  [...]
```

**Tool: Bash**

```text
cat > <scratchpad>/sum.py <<'EOF'
import xml.etree.ElementTree as ET
r = ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
for m in r.iter('MAPPING'):
    for t in m.findall('TRANSFORMATION'):
        if t.get('TYPE') not in ('Router','Custom Transformation'): continue
        ports = t.findall('TR [...]
```

Result:

```text
===== m_FL_JS_STAGING_FULL RTR_REGION Router None
{'DESCRIPTION': '', 'OBJECTVERSION': '1', 'REUSABLE': 'NO', 'VERSIONNUMBER': '1'}
 child tags ['GROUP', 'TABLEATTRIBUTE', 'TRANSFORMFIELD']
  GROUP {'DESCRIPTION': '', 'NAME': 'INPUT', 'ORDER': '1', 'TYPE': 'INPUT'}
  GROUP {'DESCRIPTION': '', 'EXPRESSION': "REGION = 'APAC'\r\n", 'NAME': 'G_APAC', 'ORDER': '2', 'TYPE': 'OUTPUT'}
  GROUP {'DESCRIPTI [...]
```

**Tool: Bash**

```text
cat > <scratchpad>/chk.py <<'EOF'
import xml.etree.ElementTree as ET
r = ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
print('templates', {(t.get('TYPE'), t.get('TEMPLATENAME')) for t in r.iter('TRANSFORMATION')})
for m in r.iter('MAPPING'):
    for t in m.findall('TRANSFORMATION'):
        if  [...]
```

Result:

```text
templates {('Source Qualifier', None), ('Router', None), ('Joiner', None), ('Filter', None), ('Expression', None), ('Aggregator', None), ('Sorter', None), ('Custom Transformation', 'Union Transformation')}
UN_REGIONS
[{'DESCRIPTION': '', 'NAME': 'Programmatic Identifier for Class Factory', 'USERDEFINED': 'NO', 'VALUE': ''}, {'DESCRIPTION': '', 'NAME': 'Constructor', 'USERDEFINED': 'NO', 'VALUE': ' [...]
```

**Tool: Bash**

```text
cat > <scratchpad>/edit.py <<'EOF'
from pathlib import Path

def sub(path, old, new):
    p = Path(path)
    text = p.read_text()
    assert text.count(old) == 1, (path, old)
    p.write_text(text.replace(old, new)) [...]
```

Result:

```text
........................................................................ [ 64%]
........................................                                 [100%]
112 passed in 1.23s
Converted 12 of 16 targets into output/
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_STAGING_FULL: stg_locations
  converted  m_FL_JS_STAGING_FULL: stg_orders
  converted  m_FL_JS_STAGING_FULL: s [...]
```

**Tool: Bash**

```text
.venv/bin/dbt build --project-dir output --profiles-dir output 2>&1 | tail -40; git status --short
```

Result:

```text
[0m10:30:45  Running with dbt=1.12.8
[0m10:30:45  Registered adapter: duckdb=1.11.1
[0m10:30:45  Found 12 models, 6 sources, 514 macros
[0m10:30:45  
[0m10:30:45  Concurrency: 1 threads (target='dev')
[0m10:30:45  
[0m10:30:46  1 of 12 START sql table model main.stg_customers ............................... [RUN]
[0m10:30:46  1 of 12 OK created sql table model main.stg_customers .......... [...]
```

**Tool: Bash**

```text
cat > <scratchpad>/probe.py <<'EOF'
# Throwaway: pretend variable ports are fine, to see whether anything ELSE blocks the 4 skipped targets.
from pc2dbt import translate
from pc2dbt.expressions import parse
from pc2dbt.parse import parse_file
from pc2dbt.project import convert

def fake(ports): [...]
```

Result:

```text
16 []
```

**Tool: Bash**

```text
cat > <scratchpad>/counts.py <<'EOF'
import duckdb, glob, os
db = duckdb.connect("data/warehouse.duckdb", read_only=True)
for f in sorted(glob.glob("output/models/*/*.sql")):
    n = os.path.basename(f)[:-4]
    print(n, db.execute(f"select count(*) from main.{n}").fetchone()[0])
print(db.execute("s [...]
```

Result:

```text
customers 935
order_items 90900
products 10
supplies 65
order_item_enriched 90900
product_daily_performance 3635
stg_customers 935
stg_locations 6
stg_order_items 90900
stg_orders 61948 [...]
```

**Tool: Bash**

```text
cat > <scratchpad>/orders.py <<'EOF'
# Throwaway: build the skipped order_financials SQL with variable ports faked as 0, only to
# count rows going into the order Router and coming out of the order Union.
import re, duckdb
from pc2dbt import translate
from pc2dbt.expressions import parse
from pc2dbt [...]
```

Result:

```text
srt_before_router (61465, 61465, 0)
Traceback (most recent call last):
  File "<scratchpad>/orders.py", line 17, in <module>
    print(name, db.execute(f"{ctes}\nselect count(*), count(distinct order_id), count(*) filter (where order_total is null) from {name}").fetchone())
                ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ [...]
```

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
from pathlib import Path
p = Path("<scratchpad>/orders.py")
s = p.read_text()
start = s.index("for name in")
end = s.index('a = "select order_id')
s = s[:start] + '''for name, s in [("srt_before_router", ""), ("rtr_order_value_band__high_value", "1"), ("rtr_order_value_ban [...]
```

Result:

```text
srt_before_router (61465, 61465, 416, 10494, 0)
rtr_order_value_band__high_value (61465, 61465, 416, 10494, 0)
rtr_order_value_band__standard (0, 0, None, None, 0)
un_order_bands (61465, 61465, 416, 10494, 0)
lost (0,)
added (0,)
```

## Assistant

Both translators work on the real file. Now the tests, with a made-up help-desk fixture.

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
def port(name, ptype, extra=""):
    return f'            <TRANSFORMFIELD NAME="{name}" PORTTYPE="{ptype}" DATATYPE="string"{extra}/>'
def conn(a, af, b, bf):
    return f'        <CONNECTOR FROMINSTANCE="{a}" FROMFIELD="{af}" TOINSTANCE="{b}" TOFIELD="{bf}"/>'
def inst(na [...]
```

Result:

```text
........................................................................ [ 55%]
.........................................................                [100%]
129 passed in 1.35s
```

## Assistant

All tests pass. I'll simplify the router loop (it's clearer iterating over groups), then update the docs.

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
from pathlib import Path

def sub(path, old, new):
    p = Path(path)
    text = p.read_text()
    assert text.count(old) == 1, (path, old)
    p.write_text(text.replace(old, new)) [...]
```

Result:

```text
........................................................................ [ 55%]
.........................................................                [100%]
129 passed in 1.42s
Converted 12 of 16 targets into output/
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_STAGING_FULL: stg_locations
  converted  m_FL_JS_STAGING_FULL: stg_orders
  converted  m_FL_JS_STAGING_FULL: s [...]
```

**Tool: Bash**

```text
git add docs pc2dbt tests output && git status --short && git commit -q -F - <<'EOF'
Add Router and Union translators

Milestone 4. The converter now builds 12 of 16 targets, and dbt build
succeeds for all of them. The other 4 are skipped only because of a stateful
variable port.

A Router becomes o [...]
```

Result:

```text
M  docs/conversion-rules.md
M  docs/implementation-plan.md
M  docs/prompts.md
A  output/models/m_fl_js_marts_enriched/order_item_enriched.sql
A  output/models/m_fl_js_marts_enriched/product_daily_performance.sql
A  output/models/m_fl_js_staging_full/stg_locations.sql
M  output/models/sources.yml
M  pc2dbt/project.py
M  pc2dbt/translate.py
A  tests/fixtures/helpdesk.xml [...]
```

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
from pathlib import Path
p = Path("docs/implementation-plan.md")
s = p.read_text()
old = "have values under the wrong column names (not yet built)"
assert s.count(old) == 1
p.write_text(s.replace(old, "have values under the wrong column names (`customer_360` is not yet bui [...]
```

Result:

```text
8bb2e0c Add Router and Union translators
?? .vscode/
129 passed in 1.36s
```

## Final report to the orchestrating agent

> Milestone 4 (Router and Union) is done and committed locally as `8bb2e0c`, including the earlier uncommitted `docs/` changes. Nothing was pushed, `.vscode/` is still untracked, and milestone 5 was not started.
>
> ## What changed (in ~/Projects/flowline-pwc-demo-lazar)
> - `pc2dbt/translate.py`: new `router()` and `union()`, plus a small `cte_name()` helper so the step after a Router reads from the right group's CTE. Any Router or Union setting that isn't recognised or could change output is reported as unsupported. Other Custom Transformations stay unsupported.
> - `pc2dbt/project.py`: one step can now produce several CTEs, and two CTEs with the same name skip the target instead of overwriting each other.
> - `tests/test_router_union.py` and `tests/fixtures/helpdesk.xml`: a made-up help-desk mapping run in DuckDB. It covers overlapping groups, the default group with NULLs, union column matching, unconnected inputs and unsupported cases.
> - `docs/conversion-rules.md`, `docs/implementation-plan.md` and the regenerated `output/`.
>
> ## Verification
> - `.venv/bin/pytest -q`: 129 passed.
> - `.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/`: converted 12 of 16 targets. It exits 1, as intended when anything is skipped.
> - `.venv/bin/dbt build --project-dir output --profiles-dir output`: PASS=12, ERROR=0.
>
> | Model | Rows |
> |---|---|
> | stg_customers | 935 |
> | stg_locations (new) | 6 |
> | stg_orders | 61,948 |
> | stg_order_items | 90,900 |
> | stg_products | 10 |
> | stg_supplies | 65 |
> | customers | 935 |
> | order_items | 90,900 |
> | products | 10 |
> | supplies | 65 |
> | order_item_enriched (new) | 90,900 |
> | product_daily_performance (new) | 3,635 |
>
> Skipped: `customer_360`, `order_financials`, `store_daily_kpis` and `orders`, all because of the stateful variable port in `EXP_CUSTOMER_ORDER_NUM`. In a throwaway run with variable ports faked as 0, all 16 targets translated (not built in dbt), so no other translation gap is hiding behind that reason.
>
> ## Sanity checks
> - Stores: 6 raw, 6 in `stg_locations`, 6 distinct IDs.
> - `order_item_enriched`: 90,900 rows with 90,900 distinct item IDs.
> - Order Router and Union: that path is only in skipped models, so I ran its SQL in the same throwaway way. 61,465 orders went in and 61,465 came out, with none lost or added. 61,465 is 61,948 minus the 483 orders with no items, which an earlier join drops.
>
> ## Two surprises in the sample data (faithful behaviour, now noted in the plan)
> - All six stores are `AMER`, because every tax rate is below 0.09. The APAC and EMEA branches are empty.
> - All orders go to the high-value band and none to standard. The Router splits at 50, but `ORDER_TOTAL` is in cents (smallest is 416). This is worth raising in the README.
>
> ## Differences from the plan and ADRs
> - ADR 0002 says one CTE per transformation. A Router gets one per output group that is read, named `rtr_region__g_apac` and so on. I did not edit the ADR.
> - The conversion rules said Union columns match by position. The code uses the XML's `FIELDDEPENDENCY` elements, which state the link explicitly. In this XML both give the same result, and I updated the rule.
> - An unconnected Union input port becomes NULL, and an input group with nothing connected adds no rows.
> - For milestone 5: row order does not survive a Union, so sort keys must come from a Sorter after it. Through a Router, keys can be followed using each output port's `REF_FIELD`. No code carries keys between steps yet.
>
> I added nothing to `docs/agent-mistakes.md`, as no real mistake in the deliverable came up.
>
> ## Walkthrough for the interview: the region example (`stg_locations`)
> 1. An Expression labels each store by tax rate: 0.15 or more is `EMEA`, 0.09 or more is `APAC`, anything else is `AMER`.
> 2. **Router** (`RTR_REGION`) is like several filters on the same input. It has one group per region, each with a condition such as `REGION = 'APAC'`. In SQL that is three CTEs reading the same previous step, each with its own `where`.
> 3. A Router is not an if/else: a row matching two conditions goes to both. It also has a default group for rows matching none. In SQL that is `(condition) is not true` for every condition, joined with `and`. Plain `not (condition)` would lose NULL rows, because `not NULL` is still NULL. In this mapping nothing reads the default group, so no CTE is made for it.
> 4. Each branch then has its own Sorter and an Expression that renames the columns back to common names.
> 5. **Union** (`UN_REGIONS`) stacks the three branches back into one table with `union all`, which keeps duplicates.
> 6. The names are misleading. A Router output port says which input it copies (`REF_FIELD`), and its suffixes are 1 for APAC, 3 for AMER, 4 for EMEA and 2 for the default. In the Union, the group named APAC has ports suffixed 2. So the converter never guesses from names: it follows the connectors, `REF_FIELD` and `FIELDDEPENDENCY` (which input port fills which output column).
> 7. A Union does not keep row order, which is why the mapping sorts again afterwards.
>
> One-line summary: "A Router splits rows into possibly overlapping filtered streams, and a Union stacks streams back together. Here they split stores by region and recombine them, so 6 stores go in and 6 come out." That holds because the three conditions don't overlap and cover every value the Expression can produce.
