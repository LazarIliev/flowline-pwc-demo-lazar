# Subagent: Milestone 2: expression parser

[About this export](README.md).

## Prompt from the orchestrating agent

> You are implementing a take-home interview exercise: a converter from Informatica PowerCenter XML to dbt models, in the git repository at ~/Projects/flowline-pwc-demo-lazar. The user approved a plan and runs one fresh agent per milestone. Your job is milestone 2 ONLY (the expression parser); then stop and report.
>
> Read first: ASSIGNMENT.md, docs/implementation-plan.md, docs/adr/*.md (especially 0003 DuckDB only, 0004 own expression parser, 0005 variable ports), docs/conversion-rules.md, GLOSSARY.md, docs/agent-mistakes.md, the code in pc2dbt/ and tests/, and `git log`. FLOWLINE_DEMO_JAFFLESHOP.xml is the input (700 KB: parse or search it, don't read it whole).
>
> The user must be able to understand and explain every line, and is new to PowerCenter and dbt. Write small, plain code with short docstrings; a hand-written tokenizer plus recursive-descent parser of roughly 150-200 lines. No cleverness or speculative features. Standard library only. Nothing about the sample data may be hard-coded.
>
> Build pc2dbt/expressions.py:
> - PowerCenter expression text -> tree -> DuckDB SQL. All function mapping lives in this module.
> - An explicit list of supported functions and operators. Anything else raises an unsupported error with a clear reason (this must integrate with the existing skip-and-report path). Never pass unknown text through.
> - Cover at least everything used in the XML: collect every expression from port EXPRESSION attributes, router group conditions, filter conditions and join conditions, and check what functions/operators appear (IIF, ISNULL, UPPER, LTRIM, RTRIM, TRUNC, TO_DATE, TO_CHAR, DATE_DIFF, SUM/COUNT/MIN/MAX incl. COUNT(*), $$ mapping variables, newlines inside expressions, string literals, comparisons, AND/OR/NOT, arithmetic).
> - The caller needs to (a) list the column/port names an expression references, and (b) substitute SQL for those references when printing (for port renaming, and later for inlining variable ports). Design a small interface for that; be careful that substituted subexpressions keep correct operator precedence.
> - $$ mapping variables render as dbt var() with the mapping's default value (see the plan's Defaults).
> - Get semantics right and verify them against Informatica docs where you are unsure rather than guessing, e.g. DATE_DIFF(date1, date2, format) is date1 - date2; TO_DATE/TO_CHAR format strings must be translated to DuckDB strptime/strftime codes (reject unknown format codes); TRUNC on a date vs on a number; IIF with two arguments; NULL handling. Note any semantic differences from PowerCenter/Oracle you find, for the README's "likely wrong output" section.
> - Tests: nesting, strings with commas/quotes, $$ variables, unknown function, operator precedence, reference listing and substitution. Execute representative translated SQL in DuckDB and check results, not only string equality. Plus a test that every expression in the real XML parses and translates.
> - Do not implement the Expression/Filter/Aggregator/Joiner transformation translators; that is milestone 3.
>
> Done when pytest passes, every expression in the XML parses, and `.venv/bin/dbt build --project-dir output --profiles-dir output` still succeeds.
>
> If you make a real mistake that you catch, add an entry to docs/agent-mistakes.md (what happened, how it was caught, fix). Don't invent any. Commit locally; leave .vscode/ untracked. End the commit message with: Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>. Do not push or publish anything, and don't put personal details in any outgoing request.
>
> Final report: what you built, verification commands with actual results, semantic caveats found, anything differing from the plan, and a short plain-language walkthrough of how one nested expression goes from text to tokens to tree to SQL, so the user can explain it in an interview.

**Tool: Bash**

```text
cat ASSIGNMENT.md docs/implementation-plan.md && ls docs/adr docs pc2dbt tests && git log --stat | head -80 && git status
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
cat docs/adr/*.md docs/conversion-rules.md GLOSSARY.md docs/agent-mistakes.md docs/prompts.md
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
cat pc2dbt/*.py tests/*.py pytest.ini
```

Result:

```text
"""Convert Informatica PowerCenter mappings (XML) into a dbt project."""
"""Lets you run the converter with `python -m pc2dbt`."""

import sys

from pc2dbt.cli import main

sys.exit(main())
"""Command line: python -m pc2dbt <file.xml> -o output/"""
 [...]
```

**Tool: Bash**

```text
.venv/bin/python -c "
from pc2dbt.parse import parse_file
r=parse_file('FLOWLINE_DEMO_JAFFLESHOP.xml')
seen={}
for m in r.mappings:
    print('MAPPING', m.name, [(v.name,v.datatype,v.default) for v in m.variables])
    for t in m.transformations.values():
        for p in t.ports: [...]
```

Result:

```text
MAPPING m_FL_JS_STAGING_FULL []
  ATTR Source Qualifier SQ_RAW_CUSTOMERS Source Filter ''
  Expression EXP_ORDERS.ORDER_ID [OUTPUT string GENERAL] = 'ID'
  Expression EXP_ORDERS.CUSTOMER_ID [OUTPUT string GENERAL] = 'CUSTOMER'
  Expression EXP_ORDERS.LOCATION_ID [OUTPUT string GENERAL] = 'STORE_ID'
  Expression EXP_ORDERS.ORDERED_AT_DAY [OUTPUT date/time GENERAL] = "TO_DATE(TO_CHAR(ORDERED_AT, 'DD [...]
```

**Tool: ToolSearch**

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
import duckdb
c=duckdb.connect()
def q(s):
    try: r=c.execute("select "+s); print(s,'->',repr(r.fetchall()[0]), [d[1] for d in r.description] if r.description else '')
    except Exception as e: print(s,'ERR',str(e)[:200])
for y in ['00','25','68','69','99']: q(f"strptim [...]
```

Result:

```text
Exit code 1
strptime('01-01-00','%d-%m-%y') -> (datetime.datetime(2000, 1, 1, 0, 0),) [TIMESTAMP]
strptime('01-01-25','%d-%m-%y') -> (datetime.datetime(2025, 1, 1, 0, 0),) [TIMESTAMP]
strptime('01-01-68','%d-%m-%y') -> (datetime.datetime(2068, 1, 1, 0, 0),) [TIMESTAMP]
strptime('01-01-69','%d-%m-%y') -> (datetime.datetime(1969, 1, 1, 0, 0),) [TIMESTAMP]
strptime('01-01-99','%d-%m-%y') -> (datetime [...]
```

**Tool: WebSearch**

```text
Informatica PowerCenter Transformation Language Reference operator precedence unary NOT arithmetic comparison AND OR
```

**Tool: WebSearch**

```text
Informatica Transformation Language TO_DATE YY format string "current century" RR difference
```

**Tool: WebSearch**

```text
Informatica IIF function value2 omitted returns 0 numeric empty string; DATE_DIFF returns double date1 minus date2
```

**Tool: Bash**

```text
ls . data scripts 2>/dev/null; cat README.md .gitignore output/profiles.yml
```

Result:

```text
.:
ASSIGNMENT.md
FLOWLINE_DEMO_JAFFLESHOP.xml
GLOSSARY.md
README.md
data
docs
output
pc2dbt
pytest.ini [...]
```

**Tool: WebFetch**

```text
https://docs.informatica.com/data-integration/powercenter/10-5/transformation-language-reference/operators/operator-precedence.html
```

**Tool: WebFetch**

```text
https://docs.informatica.com/data-integration/powercenter/10-5/transformation-language-reference/functions/iif.html
```

**Tool: WebFetch**

```text
https://docs.informatica.com/data-integration/powercenter/10-5/transformation-language-reference/dates/dates-overview/dates-in-the-year-2000/difference-between-the-yy-and-rr-format-strings.html
```

**Tool: WebFetch**

```text
https://docs.informatica.com/data-integration/powercenter/10-5/transformation-language-reference/the-transformation-language/expression-syntax/rules-and-guidelines-for-expression-syntax.html
```

**Tool: WebFetch**

```text
https://onlinehelp.informatica.com/IICS/prod/CDI/en/qq-cloud-function-reference/Operator_precedence.html
```

**Tool: WebFetch**

```text
https://onlinehelp.informatica.com/tdm/101/en/test-data-management-transformation-language-reference/DATE_DIFF.html
```

**Tool: WebSearch**

```text
Informatica PowerCenter TO_DATE YY "current century" Integration Service two-digit year 1998 2001 1901
```

**Tool: WebSearch**

```text
Informatica nulls in boolean expressions NULL AND FALSE ANSI; "||" concatenation null ignored; expression comments "--" "//"
```

**Tool: WebFetch**

```text
https://onlinehelp.informatica.com/tdm/101/en/test-data-management-transformation-language-reference/Expression_Syntax.html
```

**Tool: WebFetch**

```text
https://onlinehelp.informatica.com/tdm/101/en/test-data-management-transformation-language-reference/Dates_Overview.html
```

**Tool: WebFetch**

```text
https://onlinehelp.informatica.com/ics/r26/en/qq-cloud-function-reference/IIF.html
```

**Tool: WebSearch**

```text
Informatica adding comments to expressions two dashes two slashes "comment indicators" transformation language
```

**Tool: WebSearch**

```text
Informatica LTRIM function trim_set omitted removes leading blank spaces; does not remove tabs
```

## Assistant

Docs checked where reachable (docs.informatica.com refuses automated fetches, so I used Informatica's onlinehelp pages and search results). Now writing the module.

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/pc2dbt/expressions.py
"""PowerCenter expression -> tree -> DuckDB SQL (ADR 0004).

    tree = parse("IIF(ISNULL(PRICE_IN), 0, PRICE_IN / 100)")
    references(tree)                              # ['PRICE_IN']
    to_sql(tree, columns={"PRICE_IN": "price"})   # 'cas [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/pc2dbt/expressions.py (file state is current in your context — no need to Read it back)
```

**Tool: Bash**

```text
python3 - <<'EOF'
p='pc2dbt/translate.py'
s=open(p).read()
s=s.replace('''import re

# Words''','''import re

from pc2dbt.expressions import Unsupported [...]
```

Result:

```text
diff --git a/pc2dbt/translate.py b/pc2dbt/translate.py
index d131689..5b9134f 100644
--- a/pc2dbt/translate.py
+++ b/pc2dbt/translate.py
@@ -7,6 +7,8 @@ following the connectors.
 
 import re
 
+from pc2dbt.expressions import Unsupported
+ [...]
```

**Tool: Write**

```text
~/Projects/flowline-pwc-demo-lazar/tests/test_expressions.py
import re
from datetime import datetime
from pathlib import Path

import duckdb
import pytest
 [...]
```

Result:

```text
File created successfully at: ~/Projects/flowline-pwc-demo-lazar/tests/test_expressions.py (file state is current in your context — no need to Read it back)
```

**Tool: Bash**

```text
.venv/bin/pytest -q 2>&1 | tail -60
```

Result:

```text
# PowerCenter reads NOT A = 0 as (NOT A) = 0. SQL alone would read not (a = 0).
>       assert translate("NOT A = 0") == "(not a) = 0"
E       AssertionError: assert 'not a = 0' == '(not a) = 0'
E         
E         - (not a) = 0
E         ? -     -
E         + not a = 0

tests/test_expressions.py:115: AssertionError
___________ test_date_diff_is_first_minus_second_and_keeps_fractions ___________ [...]
```

## Assistant

Two failures: one is a real bug (NOT's SQL binding level is wrong), the other is my test helper typing a NULL as text. Fixing both.

**Tool: Bash**

```text
python3 - <<'EOF'
def sub(p, a, b):
    s=open(p).read(); assert s.count(a)==1, a; open(p,'w').write(s.replace(a,b))
p='pc2dbt/expressions.py'
sub(p,'''IS_NULL_LEVEL = 4
ATOM''','''NOT_LEVEL = 3
IS_NULL_LEVEL = 4
SIGN_LEVEL = 8  # unary - and + [...]
```

Result:

```text
E           	"+"("left" TIMESTAMP_S, "right" INTERVAL, /) -> TIMESTAMP
E           	"+"("left" INTERVAL, "right" TIMESTAMP_S, /) -> TIMESTAMP
E           	"+"("left" TIMESTAMP_MS, "right" INTERVAL, /) -> TIMESTAMP
E           	"+"("left" INTERVAL, "right" TIMESTAMP_MS, /) -> TIMESTAMP
E           	"+"("left" TIMESTAMP, "right" INTERVAL, /) -> TIMESTAMP
E           	"+"("left" INTERVAL, "right" TIM [...]
```

**Tool: Bash**

```text
python3 - <<'EOF'
def sub(p, a, b):
    s=open(p).read(); assert s.count(a)==1, a; open(p,'w').write(s.replace(a,b))
p='tests/test_expressions.py'
sub(p,'''        ("NOT 1 = 2 AND 1 = 1", True),
        ("NOT (1 = 2 OR 1 = 1)", False),
        ("NOT 0 = 0", False),  # (NOT 0) = 0, whereas SQL's not  [...]
```

Result:

```text
........................................................................ [ 94%]
....                                                                     [100%]
76 passed in 1.04s
NOT A = 0 => (not a) = 0
NOT ISNULL(A) AND NOT B => not (a is null) and not b
(NOT A) = B => (not a) = b
NOT (A AND B) => not (a and b)
-(-A) => -(-a)
A = (B = C) => a = (b = c)
ISNULL(A = B) => (a = b) is null [...]
```

## Assistant

The file is longer than I expected, and I was told it changed on disk, so I'll read the current content before going further.

**Tool: Read**

```text
~/Projects/flowline-pwc-demo-lazar/pc2dbt/expressions.py
```

Result:

```text
1	"""PowerCenter expression -> tree -> DuckDB SQL (ADR 0004).
2	
3	    tree = parse("IIF(ISNULL(PRICE_IN), 0, PRICE_IN / 100)")
4	    references(tree)                              # ['PRICE_IN']
5	    to_sql(tree, columns={"PRICE_IN": "price"})   # 'case when price is null then ...'
6	
7	Only what is listed in this file is supported. Anything else raises Unsupported.
8	Names are matched without re [...]
```

**Tool: Bash**

```text
git status --short; wc -l tests/test_expressions.py; ls -la pc2dbt .vscode; cat .vscode/*.json
```

Result:

```text
M pc2dbt/translate.py
?? .vscode/
?? pc2dbt/expressions.py
?? tests/test_expressions.py
     311 tests/test_expressions.py
.vscode:
total 8
drwxr-xr-x   3 lazar  staff   96 Dec 11 11:08 .
drwxr-xr-x@ 20 lazar  staff  640 Dec 11 12:03 ..
-rw-r--r--   1 lazar  staff   29 Dec 11 11:08 extensions.json [...]
```

**Tool: Bash**

```text
S=<scratchpad>/varcheck && mkdir -p $S/models && cat > $S/make.py <<'EOF'
import sys
from pc2dbt.expressions import parse, to_sql
from pc2dbt.parse import parse_file
repo = parse_file("FLOWLINE_DEMO_JAFFLESHOP.xml")
variables = {v.name: v for m in repo.mappings for v in m.variables}
sql = to_sql(par [...]
```

Result:

```text
((epoch(cast(date_trunc('day', cast('{{ var('run_date', '2025-12-31') }}' as timestamp)) as timestamp)) - epoch(cast(date_trunc('day', strptime('2025-12-01', '%Y-%m-%d')) as timestamp))) / 86400)
[0m10:14:52  
[0m10:14:52  [32mCompleted successfully[0m
[0m10:14:52  
[0m10:14:52  Done. PASS=1 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=1
[(30.0,)]
[0m10:14:54  
[0m10:14:54  [32mCompleted  [...]
```

**Tool: Bash**

```text
rm -f data/warehouse.duckdb && .venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/ --database data/jaffle_shop.duckdb | head -1; .venv/bin/dbt build --project-dir output --profiles-dir output 2>&1 | tail -6; git status --short; ls data; cat scripts/load_data.py | head -40
```

Result:

```text
Converted 1 of 16 targets into output/
[0m10:15:09  
[0m10:15:09  Finished running 1 table model in 0 hours 0 minutes and 0.24 seconds (0.24s).
[0m10:15:09  
[0m10:15:09  [32mCompleted successfully[0m
[0m10:15:09  
[0m10:15:09  Done. PASS=1 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=1
 M pc2dbt/translate.py
?? .vscode/
?? pc2dbt/expressions.py [...]
```

## Assistant

`dbt build` passes and `output/` is unchanged from the commit. One quick check against the real data for the two-digit-year caveat, then the docs.

**Tool: Bash**

```text
.venv/bin/python - <<'EOF'
import duckdb
from pc2dbt.expressions import parse,to_sql
c=duckdb.connect('data/jaffle_shop.duckdb',read_only=True)
sql=to_sql(parse("TO_DATE(TO_CHAR(ORDERED_AT, 'DD-MM-YY'), 'DD-MM-YY')"),{"ORDERED_AT":"ordered_at"})
print(sql)
print(c.execute(f"select count(*), count(*) [...]
```

Result:

```text
strptime(strftime(ordered_at, '%d-%m-%y'), '%d-%m-%y')
(61948, 0, datetime.datetime(2024, 9, 1, 7, 1), datetime.datetime(2025, 8, 31, 18, 46))
........................................................................ [ 94%]
....                                                                     [100%]
76 passed in 0.89s
 docs/agent-mistakes.md      | 6 ++++++
 docs/implementation-plan.md | 6 +++++ [...]
```

**Tool: Bash**

```text
git add pc2dbt/expressions.py pc2dbt/translate.py tests/test_expressions.py docs/agent-mistakes.md docs/implementation-plan.md && git commit -q -F - <<'EOF'
Add expression parser: PowerCenter expression to DuckDB SQL

Milestone 2. pc2dbt/expressions.py tokenises an expression, parses it into a
tree  [...]
```

Result:

```text
?? .vscode/
52712fd Add expression parser: PowerCenter expression to DuckDB SQL
a9ea105 Skip targets that depend on a skipped target
76 passed in 0.88s
[('word', 'IIF'), ('symbol', '('), ('word', 'UPPER'), ('symbol', '('), ('word', 'LTRIM'), ('symbol', '('), ('word', 'RTRIM'), ('symbol', '('), ('word', 'TYPE'), ('symbol', ')'), ('symbol', ')'), ('symbol', ')'), ('symbol', '='), ('string', "'JAFFLE [...]
```

## Final report to the orchestrating agent

> Milestone 2 (the expression parser) is done and committed locally as `52712fd`. Nothing pushed; `.vscode/` is still untracked. I stopped before milestone 3.
>
> ## What I built
> - `~/Projects/flowline-pwc-demo-lazar/pc2dbt/expressions.py` (395 lines, standard library only). The tokenizer and parser are about 150 lines; the rest is the SQL printer and function mapping.
> - `~/Projects/flowline-pwc-demo-lazar/tests/test_expressions.py`: nesting, strings with commas and quotes, `$$` variables, unknown functions and syntax, precedence, reference listing and substitution. Most tests run the SQL in DuckDB and check values. One translates and runs every expression in the real XML (406 including plain pass-through ports, 225 distinct texts) against empty typed tables.
> - `Unsupported` moved from `translate.py` to `expressions.py` (translate imports it), so the existing skip-and-report path catches expression errors.
> - Added agent-mistakes entry 4 and new "likely wrong output" bullets in `docs/implementation-plan.md`.
>
> Interface for milestone 3:
> ```python
> tree = parse(text)
> references(tree)                      # names it reads, each once; excludes $$ variables
> substitute(tree, {"v_X": other_tree}) # inline variable ports; parentheses come out right
> to_sql(tree, columns={name: sql_column}, types={port: pc_datatype}, variables={name: MappingVariable})
> ```
> `columns` values must be plain column names (renaming only); expressions go in through `substitute`. Every referenced name must be in `columns`, or it raises. `types` is needed for `TRUNC` and two-argument `IIF`.
>
> Supported: `IIF ISNULL UPPER LTRIM RTRIM TRUNC TO_DATE TO_CHAR DATE_DIFF SUM COUNT MIN MAX`; `OR AND NOT = <> != ^= < <= > >= + - * / %`; `NULL TRUE FALSE`; comments (`--`, `//`). Everything else, including `||`, is reported as unsupported.
>
> ## Verification (actual results)
> - `.venv/bin/pytest -q`: 76 passed.
> - `.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/ --database data/jaffle_shop.duckdb`: 1 of 16 targets (expected, no new translators yet); `output/` unchanged.
> - `.venv/bin/dbt build --project-dir output --profiles-dir output`: PASS=1 ERROR=0.
> - Throwaway dbt project using `$$RUN_DATE`: 30 days with the default, 61 with `--vars '{run_date: 2026-01-31}'`.
> - The `ORDERED_AT_DAY` expression matches plain day truncation on all 61,948 raw orders.
>
> Note: the converter's `--database` default is `data/warehouse.duckdb`, but the load script creates `data/jaffle_shop.duckdb`. I ran it without the flag once and `dbt build` failed until I reran with it. I left the default alone; worth fixing, or the README must include the flag.
>
> ## Semantics and caveats (for the README)
> Handled so the output matches PowerCenter:
> - `DATE_DIFF(d1, d2, unit)` is d1 minus d2 with fractions. DuckDB's `date_diff` counts whole boundaries, so I subtract epoch seconds. Month and year units are unsupported.
> - PowerCenter precedence differs from SQL: `NOT A = 0` means `(NOT A) = 0`, and `<` binds tighter than `=`.
> - `IIF` with two arguments returns 0, `''` or NULL depending on the type of the first value; unknown type is unsupported.
> - `TRUNC` is day truncation for dates and `trunc()` for numbers; unknown type is unsupported.
>
> Remaining differences:
> - Two-digit years: DuckDB reads `YY` 69-99 as 19xx; PowerCenter `TO_DATE` uses the current century.
> - An unparseable date string rejects one row in PowerCenter but fails the whole model in DuckDB.
> - Division by zero: DuckDB returns infinity for `/` and errors for `%`; PowerCenter rejects the row. This rests on my knowledge of PowerCenter, not a page I checked.
> - Arithmetic on a comparison result fails in DuckDB (PowerCenter booleans are 1 and 0).
> - Parameter-file values for `$$` variables are not read.
> - Oracle `''` as NULL (already listed).
>
> Sources: `docs.informatica.com` refused automated fetches, so precedence, `DATE_DIFF`, two-argument `IIF`, `YY` and string-literal rules come from Informatica's `onlinehelp.informatica.com` pages (cloud and test-data-management editions, not PowerCenter 10.5 itself). Comment syntax and LTRIM trimming only spaces come from search summaries.
>
> ## Differences from the plan
> - The module is longer than the 150-200 lines mentioned, because of the printer.
> - `to_sql` takes port datatypes, which the plan didn't mention; `TRUNC` can't be translated without them.
> - One real bug caught by a test: `NOT` was printed without needed parentheses (mistakes entry 4).
>
> ## Walkthrough for the interview
> Expression from the XML: `IIF( UPPER(LTRIM(RTRIM(TYPE))) = 'JAFFLE', 1, 0 )` (is this product food?).
>
> 1. **Text to tokens.** One regular expression chops the string into labelled pieces and drops spaces and line breaks: `IIF` (word), `(`, `UPPER` (word), `(`, `LTRIM`, `(`, `RTRIM`, `(`, `TYPE` (word), `)`, `)`, `)`, `=`, `'JAFFLE'` (string), `,`, `1`, `,`, `0`, `)`. The quoted string is a single token, so a comma inside it can't be mistaken for an argument separator.
>
> 2. **Tokens to tree.** "Recursive descent" means one method per kind of thing, and the methods call each other. `primary` sees the word `IIF` followed by `(`, so it calls `call`, which checks IIF is on the supported list and reads comma-separated arguments. Each argument is a whole expression, so it starts again from the top. In the first one it meets `UPPER(`, then `LTRIM(`, then `RTRIM(`, each going one level deeper, until `TYPE`, a plain name. As the calls return, it sees `=` and joins the `UPPER` result with `'JAFFLE'`.
> ```
> call IIF
> ├── binary =
> │   ├── call UPPER
> │   │   └── call LTRIM
> │   │       └── call RTRIM
> │   │           └── name TYPE
> │   └── string 'JAFFLE'
> ├── number 1
> └── number 0
> ```
> Operator precedence comes from the order of the `OPERATOR_LEVELS` list: to read an `OR`, the parser first reads its sides as `AND` expressions, which read comparisons, then `+ -`, then `* /`. Tighter operators therefore end up lower in the tree.
>
> 3. **Tree to SQL.** The printer walks the tree and builds each parent from its printed children. `TYPE` becomes whatever column the caller maps it to (`type`); `RTRIM`, `LTRIM` and `UPPER` exist in DuckDB under the same names; `IIF` becomes `case when`:
> ```sql
> case when upper(ltrim(rtrim(type))) = 'JAFFLE' then 1 else 0 end
> ```
> Parentheses are not copied from the input. The tree records the grouping, and the printer adds them only where SQL would otherwise group differently. That is also why inlining is safe: substituting `1 + TAX` into `PRICE * v_RATE` prints `price * (1 + tax)`.
>
> **Why not find-and-replace?** It breaks on nesting and on commas inside strings, and it would let an unknown function like `DECODE` pass into the SQL. Here it stops with `unsupported function DECODE`, and that target is skipped and reported.
