# Subagent: Milestone 1: walking skeleton

[About this export](README.md).

## Prompt from the orchestrating agent

> You are implementing a take-home interview exercise: a converter from Informatica PowerCenter XML to dbt models, in the git repository at ~/Projects/flowline-pwc-demo-lazar. The user approved a plan after a design session and runs one fresh agent per milestone. Your job is milestone 1 ONLY; then stop and report.
>
> Read first:
> - ASSIGNMENT.md (the brief)
> - docs/implementation-plan.md (approved plan: file layout, defaults, milestones)
> - docs/adr/*.md, docs/conversion-rules.md, GLOSSARY.md (decisions already made; follow them and use the glossary's terms. If one turns out to be wrong, say so in your report rather than silently deviating)
> - docs/agent-mistakes.md, scripts/load_data.py, and `git log`
> - FLOWLINE_DEMO_JAFFLESHOP.xml is the input (700 KB: parse or search it, don't read it whole)
>
> The user must be able to understand and explain every line, and is new to PowerCenter and dbt. Write small, plain code with short docstrings; no cleverness, no speculative abstraction. The converter uses only the Python standard library. Nothing about Jaffle Shop may be hard-coded in the converter: everything is derived from the XML.
>
> Milestone 0 is done: `.venv` has pytest and dbt-duckdb; `data/jaffle_shop.duckdb` holds the sample data in schema `raw` (re-create with `.venv/bin/python scripts/load_data.py`).
>
> Milestone 1, walking skeleton (about 40 minutes of work):
> - Parser (pc2dbt/parse.py): XML -> intermediate representation with no SQL in it. Parse everything later milestones will need (sources, targets, transformations with ports in order, port types, expressions, table attributes, router/union groups and port references, instances and their associated source instances, connectors, mapping variables), but keep it as plain dataclasses.
> - Translators (pc2dbt/translate.py): Source Qualifier and Target only. One CTE per transformation instance, named after it (ADR 0002). Column renaming comes from connectors.
> - Project writer (pc2dbt/project.py) and CLI (pc2dbt/cli.py, run as `python -m pc2dbt <file.xml> -o output/`): one model per target, grouped in a folder per mapping, `ref()` when a source table is a target anywhere in the file, otherwise `source()` plus a generated sources.yml; dbt_project.yml with table materialisation and `send_anonymous_usage_stats: false`; a profiles.yml pointing at the DuckDB file in data/.
> - Targets that need an unsupported transformation type are skipped and listed, and the exit code is non-zero (ADR 0006). A simple listing is enough now; the full conversion report is milestone 5. Do not write a model you cannot translate correctly.
> - Tests: a parser test finding 3 mappings and 16 targets in the real XML, plus tests using a small hand-written fixture mapping unrelated to Jaffle Shop (tests/fixtures/).
> - Done when pytest passes and the generated `stg_customers` model builds in dbt against data/jaffle_shop.duckdb with 935 rows, columns matching the XML's target definition. Other targets that happen to need only Source Qualifier (check the XML) should build too.
> - The generated output/ directory is committed so reviewers can read it (dbt target/logs stay ignored). Note that generated models that ref() a skipped model will break `dbt build` for the whole selection, so verify with `--select` and explain this in your report.
> - If you make a real mistake that you catch (failing test, wrong output), add an entry to docs/agent-mistakes.md saying what happened, how it was caught and the fix. Don't invent any.
> - Leave docs/prompts.md as it is (it has an uncommitted change; include it in your commit).
> - Commit locally. End the commit message with: Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
> - Do not push, create a remote, or publish anything. Don't put personal details in any outgoing request.
>
> Final report: files created and what each does, the verification commands with their actual results, anything that went wrong or differs from the plan, and a short plain-language walkthrough of how one model (stg_customers) goes from XML to SQL, including the generated SQL, so the user can explain it in an interview.

**Tool: Bash**

```text
cat ASSIGNMENT.md docs/implementation-plan.md && ls -a . docs docs/adr scripts data && git log --stat | head -80 && git status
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
cat docs/adr/*.md docs/conversion-rules.md GLOSSARY.md docs/agent-mistakes.md scripts/load_data.py .gitignore .gitattributes README.md requirements-dev.txt; cat docs/prompts.md; git diff; ls .vscode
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
head -c 3000 FLOWLINE_DEMO_JAFFLESHOP.xml; python3 - <<'E'
import xml.etree.ElementTree as ET, collections
r=ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
c=collections.Counter()
attrs=collections.defaultdict(set)
for el in r.iter():
    parent_tags=el.tag
    c[el.tag]+=1 [...]
```

Result:

```text
<?xml version="1.0" encoding="Windows-1252"?>
<!DOCTYPE POWERMART SYSTEM "powrmart.dtd">
<POWERMART CREATION_DATE="12/31/2025 20:27:14" REPOSITORY_VERSION="187.96">
<REPOSITORY NAME="REPO_Jaffleshop" VERSION="187" CODEPAGE="MS1252" DATABASETYPE="Oracle">
<FOLDER NAME="FLOWLINE_DEMO_JAFFLESHOP" GROUP="" OWNER="DEV_Jaffleshop" SHARED="SHARED" DESCRIPTION="" PERMISSIONS="rwx---r--" UUID="[session [...]
```

**Tool: Bash**

```text
python3 - <<'E'
import xml.etree.ElementTree as ET, collections
r=ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
f=r.find('REPOSITORY/FOLDER')
srcs={s.get('NAME'):s for s in f.findall('SOURCE')}
tgts={s.get('NAME'):s for s in f.findall('TARGET')}
print('SOURCES',[(s.get('NAME'),s.get('OWNERNAME' [...]
```

Result:

```text
SOURCES [('RAW_SUPPLIES', 'RAW', 'XEPDB1_Oracle_32_RAW'), ('RAW_STORES', 'RAW', 'XEPDB1_Oracle_32_RAW'), ('RAW_PRODUCTS', 'RAW', 'XEPDB1_Oracle_32_RAW'), ('RAW_ORDERS', 'RAW', 'XEPDB1_Oracle_32_RAW'), ('RAW_ITEMS', 'RAW', 'XEPDB1_Oracle_32_RAW'), ('RAW_CUSTOMERS', 'RAW', 'XEPDB1_Oracle_32_RAW'), ('STG_LOCATIONS', 'STG', 'XEPDB1_Oracle_32_STG'), ('STG_SUPPLIES', 'STG', 'XEPDB1_Oracle_32_STG'), ('ST [...]
```

**Tool: Bash**

```text
python3 - <<'E'
import xml.etree.ElementTree as ET, collections
r=ET.parse('FLOWLINE_DEMO_JAFFLESHOP.xml').getroot()
c=collections.Counter()
for t in r.iter('TRANSFORMATION'):
    for a in t.findall('TABLEATTRIBUTE'):
        if t.get('TYPE')=='Source Qualifier': c[(a.get('NAME'),a.get('VALUE'))]+=1 [...]
```

Result:

```text
Counter({('Sql Query', ''): 28, ('User Defined Join', ''): 28, ('Source Filter', ''): 28, ('Number Of Sorted Ports', '0'): 28, ('Tracing Level', 'Normal'): 28, ('Select Distinct', 'NO'): 28, ('Is Partitionable', 'NO'): 28, ('Pre SQL', ''): 28, ('Post SQL', ''): 28, ('Output is deterministic', 'NO'): 28, ('Output is repeatable', 'Never'): 28})
Counter({('Expression', 'INPUT/OUTPUT'): 188, ('Source  [...]
```

## Assistant

The XML structure is clear. Only `STG_CUSTOMERS`, `PRODUCTS` and `SUPPLIES` need just Source Qualifier, and the last two read tables that will be skipped in this milestone. Writing the parser now.

**Tool: Bash**

```text
mkdir -p ~/Projects/flowline-pwc-demo-lazar/pc2dbt ~/Projects/flowline-pwc-demo-lazar/tests/fixtures
cat > ~/Projects/flowline-pwc-demo-lazar/pc2dbt/__init__.py <<'E'
"""Convert Informatica PowerCenter mappings (XML) into a dbt project."""
E
cat > ~/Projects/flowline-pwc-demo-lazar/pc2dbt/__main__.p [...]
```

Result:

```text
Converted 3 of 16 targets into output/
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_MARTS_CORE: products
  converted  m_FL_JS_MARTS_CORE: supplies
  SKIPPED    m_FL_JS_STAGING_FULL: stg_locations (unsupported transformation type: Custom Transformation, Expression, Router, Sorter)
  SKIPPED    m_FL_JS_STAGING_FULL: stg_orders (unsupported transformation type: Expression, So [...]
```

## Assistant

Output looks right. I'll tidy one awkward string-building expression, then check how dbt reacts to `products`/`supplies` referencing skipped models.

**Tool: Bash**

```text
python3 - <<'E'
p='pc2dbt/project.py'; s=open(p).read()
old='''    sql = (
        f"{HEADER} from mapping {mapping.name}, target {definition.name}.\\n\\n"
        f"with {', '.join(ctes[:1])}"
        + "".join(f",\\n\\n{cte}" for cte in ctes[1:])
        + f"\\n\\n{final_select}\\n"
    ) [...]
```

Result:

```text
Exit code 2
1
Core:
  - installed: 1.12.8
  - latest:    1.12.8 - Up to date!

Plugins:
  - duckdb: 1.11.1 - Up to date!

 [...]
```

**Tool: Bash**

```text
S=<scratchpad>/verify && rm -rf $S && .venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o $S --database data/jaffle_shop.duckdb >/dev/null; rm $S/models/m_fl_js_marts_core/{products,supplies}.sql; cat $S/profiles.yml; .venv/bin/dbt build --project-dir $S --profiles-dir $S --select stg_custome [...]
```

Result:

```text
Exit code 1
flowline_demo_jaffleshop:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: "../../../../../../..~/Projects/flowline-pwc-demo-lazar/data/jaffle_shop.duckdb"
[0m10:03:11  Running with dbt=1.12.8
[0m10:03:11  Registered adapter: duckdb=1.11.1
[0m10:03:11  Unable to do partial parsing because saved manifest not found. Starting full parse. [...]
```

**Tool: Bash**

```text
cat > <scratchpad>/check.py <<'E'
import duckdb, xml.etree.ElementTree as ET
db=duckdb.connect('data/jaffle_shop.duckdb', read_only=True)
q=lambda s: db.execute(s).fetchall()
print("rows", q("select count(*) from main.stg_customers"))
cols=[r[0] for r in q("describe main.stg_customers")]
t=[f.get('N [...]
```

Result:

```text
rows [(935,)]
['customer_id', 'customer_name'] match XML: True
source rows missing from model [(0,)]
[0m10:03:22  2 of 4 START sql table model main.stg_supplies ................................. [RUN]
[0m10:03:22  2 of 4 OK created sql table model main.stg_supplies ............................ [[32mOK[0m in 0.01s]
[0m10:03:22  3 of 4 START sql table model main.products ....................... [...]
```

## Assistant

All three SQL-Source-Qualifier-only models are correct. Now the fixture and tests.

**Tool: Bash**

```text
cat > pytest.ini <<'E'
[pytest]
testpaths = tests
pythonpath = .
E
cat > tests/fixtures/library.xml <<'E'
<?xml version="1.0" encoding="Windows-1252"?>
<!-- Hand-written test input, unrelated to Jaffle Shop. [...]
```

Result:

```text
...........                                                              [100%]
11 passed in 0.19s
```

## Assistant

All 11 tests pass. Now I'll log the real finding, regenerate `output/` from the final code, and run the checks once more before committing.

**Tool: Bash**

```text
cat >> docs/agent-mistakes.md <<'E'

## 2. A skipped model breaks the whole dbt project, not just the models that need it (milestone 1)

- **What happened:** ADR 0006, written by the agent during design, says a model that `ref()`s a skipped model "fails in dbt", and the milestone plan assumed the ot [...]
```

Result:

```text
Exit code 1
Converted 3 of 16 targets into output/
  converted  m_FL_JS_STAGING_FULL: stg_customers
  converted  m_FL_JS_MARTS_CORE: products
  converted  m_FL_JS_MARTS_CORE: supplies
  SKIPPED    m_FL_JS_STAGING_FULL: stg_locations (unsupported transformation type: Custom Transformation, Expression, Router, Sorter)
  SKIPPED    m_FL_JS_STAGING_FULL: stg_orders (unsupported transformation type: Ex [...]
```

**Tool: Bash**

```text
grep -rniE "jaffle|stg_|raw_" pc2dbt/ --include='*.py'; echo "grep exit $? (1 = nothing hard-coded)"; git status --short -uall; wc -l pc2dbt/*.py tests/*.py
```

Result:

```text
grep exit 1 (1 = nothing hard-coded)
 M docs/agent-mistakes.md
 M docs/prompts.md
?? .vscode/extensions.json
?? output/dbt_project.yml
?? output/models/m_fl_js_marts_core/products.sql
?? output/models/m_fl_js_marts_core/supplies.sql
?? output/models/m_fl_js_staging_full/stg_customers.sql
?? output/models/sources.yml
?? output/profiles.yml [...]
```

**Tool: Bash**

```text
git add pc2dbt tests output pytest.ini docs/agent-mistakes.md docs/prompts.md && git commit -q -F - <<'E'
Add walking skeleton: parser, Source Qualifier, Target, dbt project writer

Milestone 1. `python -m pc2dbt <file.xml> -o output/` converts the targets
that need only a Source Qualifier (3 of 16) [...]
```

Result:

```text
?? .vscode/
commit 67450119d6491838deb62e350293c1bb304e0374
Author: lazar <[email redacted]>
Date:   Fri Dec 11 12:04:18 2026 +0200

    Add walking skeleton: parser, Source Qualifier, Target, dbt project writer
    
    Milestone 1. `python -m pc2dbt <file.xml> -o output/` converts the targets
    that need only a Source Qualifier (3 of 16) and lists the rest as skipped,
    exiting non-zero. [...]
```

## Final report to the orchestrating agent

> Milestone 1 is done and committed locally (6745011), nothing pushed. `stg_customers` builds with 935 rows, but only in a copy of the generated project: the committed `output/` does not currently run in dbt (see "Needs your attention").
>
> ## Needs your attention
>
> **One missing `ref()` breaks the whole dbt project, and `--select` does not help.**
> `products` and `supplies` need only a Source Qualifier, so they are converted. They read `stg_products` and `stg_supplies`, which are skipped for now. dbt checks every `ref()` before running anything, so even this fails:
>
> ```
> .venv/bin/dbt build --project-dir output --profiles-dir output --select stg_customers
> Compilation Error: Model '...supplies' depends on a node named 'stg_supplies' which was not found
> ```
>
> - ADR 0006 expects only the referencing model to fail, and the brief assumed `--select` would work. Both are wrong. I followed the ADR as written and logged this as entry 2 in `docs/agent-mistakes.md`.
> - It clears up for these two in milestone 3. It will probably come back there: `order_item_enriched` needs only milestone 3 transformations but reads `stg_locations`, which arrives in milestone 4.
> - **Recommended before or during milestone 3:** also skip any target that reads a skipped target ("upstream stg_supplies was skipped"), and update that line of ADR 0006. It is a small change in `convert()`. It is your decision.
>
> ## Files (all under ~/Projects/flowline-pwc-demo-lazar)
>
> | File | What it does |
> |---|---|
> | `pc2dbt/parse.py` | XML to plain dataclasses (sources, targets, transformations, ports, groups, instances, connectors, variables). No SQL |
> | `pc2dbt/translate.py` | Source Qualifier and Target to SQL, plus identifier quoting for reserved words |
> | `pc2dbt/project.py` | Walks back from each target, chains the CTEs, chooses `ref()` or `source()`, skips what it can't do, writes the dbt files |
> | `pc2dbt/cli.py`, `__main__.py`, `__init__.py` | Command line; exit code 1 if anything is skipped |
> | `tests/test_parse.py`, `tests/test_convert.py` | 11 tests |
> | `tests/fixtures/library.xml` | Small hand-written mapping about a library |
> | `pytest.ini` | Lets tests import `pc2dbt` |
> | `output/` | Generated dbt project (3 models, `sources.yml`, `dbt_project.yml`, `profiles.yml`) |
>
> `docs/agent-mistakes.md` has the new entry, and your `docs/prompts.md` change is in the commit. `.vscode/` is left untracked.
>
> ## Verification
>
> | Check | Result |
> |---|---|
> | `.venv/bin/pytest -q` | 11 passed, including 3 mappings and 16 targets in the real XML |
> | `.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/ --database data/jaffle_shop.duckdb` | Converted 3 of 16, listed 13 skipped with reasons, exit 1 (expected) |
> | `dbt build --select stg_customers` on a copy without `products.sql` and `supplies.sql` | PASS=1 |
> | Row count and columns | 935 rows; `customer_id`, `customer_name` match the XML target; no source rows missing |
> | `products` and `supplies`, with temporary one-row stand-ins for their upstream models | PASS=4. This shows the SQL runs, not that real data is right |
> | Search of `pc2dbt/` for `jaffle`, `stg_`, `raw_` | Nothing hard-coded |
>
> To reproduce the copy build from the repo root:
> ```
> cp -R output /tmp/p && rm /tmp/p/models/m_fl_js_marts_core/{products,supplies}.sql
> sed -i '' "s|path: .*|path: \"$PWD/data/jaffle_shop.duckdb\"|" /tmp/p/profiles.yml
> .venv/bin/dbt build --project-dir /tmp/p --profiles-dir /tmp/p --select stg_customers
> ```
>
> ## Other differences from the plan, and limits
>
> - **New `--database` option.** To avoid hard-coding a Jaffle Shop filename, it defaults to `data/warehouse.duckdb`. Always pass `--database data/jaffle_shop.duckdb` when regenerating `output/`, or `profiles.yml` will point at the wrong file (this belongs in the README).
> - **Source Qualifier settings** `Source Filter`, `Sql Query` and `User Defined Join` cause a skip. `Select Distinct` is supported. This XML uses none of them.
> - **Pre/Post SQL is not inspected yet**, so the planned warning for anything other than `TRUNCATE TABLE` still has to be added in milestone 5.
> - **`ref()` matches on table name only**, because target definitions in this XML carry no schema. A source and a target with the same name in different schemas would be wrongly linked.
> - The parser accepts exactly one folder per XML file.
>
> ## How `stg_customers` goes from XML to SQL
>
> PowerCenter describes a diagram of boxes and wires. For this table:
>
> ```
> RAW_CUSTOMERS  ──ID, NAME──▶  SQ_RAW_CUSTOMERS  ──ID → CUSTOMER_ID──────▶  STG_CUSTOMERS
> (source table)                (Source Qualifier:    NAME → CUSTOMER_NAME   (target table)
>                                "read this table")
> ```
>
> In the XML:
> - `<SOURCE NAME="RAW_CUSTOMERS" OWNERNAME="RAW">` is the input table.
> - `<TRANSFORMATION NAME="SQ_RAW_CUSTOMERS" TYPE="Source Qualifier">` has two ports (columns), `ID` and `NAME`.
> - `<TARGET NAME="STG_CUSTOMERS">` has columns `CUSTOMER_ID` and `CUSTOMER_NAME`.
> - `<INSTANCE>` elements place those boxes in the mapping.
> - `<CONNECTOR>` elements are the wires, for example from `SQ_RAW_CUSTOMERS.ID` to `STG_CUSTOMERS.CUSTOMER_ID`.
>
> The conversion:
> 1. `parse_file` reads these into Python objects.
> 2. `convert` finds each target. `upstream_instances` follows the wires backwards from `STG_CUSTOMERS` and finds `SQ_RAW_CUSTOMERS`. The source table itself gets no step.
> 3. `source_qualifier` turns that box into a CTE (a named subquery). The wires coming in say which source column feeds each port.
> 4. `RAW_CUSTOMERS` is not written by any mapping, so it is read with `source()` (an existing raw table) and listed in `sources.yml`. If some mapping wrote it, it would be `ref()` (another dbt model, which dbt builds first).
> 5. `target` writes the final `select`. The renaming (`id as customer_id`) comes entirely from the wires, in the target's column order.
>
> The generated model:
>
> ```sql
> -- Generated by pc2dbt from mapping m_FL_JS_STAGING_FULL, target STG_CUSTOMERS.
>
> with sq_raw_customers as (
>     select
>         id,
>         name
>     from {{ source('raw', 'raw_customers') }}
> )
>
> select
>     id as customer_id,
>     name as customer_name
> from sq_raw_customers
> ```
>
> `{{ source(...) }}` is dbt templating that becomes the real table name, `raw.raw_customers`. dbt wraps the query in `create table stg_customers as ...`, which is why PowerCenter's `TRUNCATE TABLE` before each load needs no equivalent.
>
> In one sentence for the interview: each box becomes one CTE, the wires decide the column names, and the target becomes the final select.
