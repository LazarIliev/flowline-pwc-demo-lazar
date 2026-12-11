# pc2dbt: Informatica PowerCenter to dbt converter

A take-home exercise ([brief](ASSIGNMENT.md)). `pc2dbt` reads a PowerCenter XML export and writes a dbt project that runs on DuckDB, with one model per target table and a report of everything in the mapping that looks wrong.

The input, [FLOWLINE_DEMO_JAFFLESHOP.xml](FLOWLINE_DEMO_JAFFLESHOP.xml), reimplements dbt's Jaffle Shop demo as three PowerCenter mappings (staging, core marts, enriched marts) targeting Oracle. All 16 targets convert and build; 11 of them carry warnings.

- Generated project, committed so you can read it without running anything: [output/](output/)
- Conversion report: [output/conversion_report.md](output/conversion_report.md)

## How to run it

You need Python (tested with 3.12). Run every command from the repository root.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

# 1. Convert. Rewrites output/.
.venv/bin/python -m pc2dbt FLOWLINE_DEMO_JAFFLESHOP.xml -o output/

# 2. Download the sample data into data/warehouse.duckdb (needs internet).
.venv/bin/python scripts/load_data.py

# 3. Build the 16 models.
.venv/bin/dbt build --project-dir output --profiles-dir output

# 4. Test.
.venv/bin/pytest
```

- Run dbt from the repository root: the database path in `output/profiles.yml` is relative to where you run it.
- Without step 2, `pytest` still runs, but skips the tests that need data.
- The converter itself uses only the Python standard library. It exits with 1 if any target had to be skipped.

The sample data comes from [dbt-labs/jaffle-shop](https://github.com/dbt-labs/jaffle-shop). The brief links `jaffle_shop_duckdb`, but that project has three raw tables (customers, orders, payments) and this XML reads six.

## What it does

Each PowerCenter transformation becomes a CTE, the connectors decide the column names, and the target becomes the final `select`. For example, the XML says:

```xml
<TRANSFORMFIELD NAME="PRODUCT_PRICE" EXPRESSION="PRICE/100" .../>
<TRANSFORMFIELD NAME="IS_FOOD_ITEM"  EXPRESSION="IIF( UPPER(LTRIM(RTRIM(TYPE))) = 'JAFFLE', 1, 0 )" .../>
<CONNECTOR FROMINSTANCE="EXP_PRODUCTS" FROMFIELD="PRODUCT_PRICE"
           TOINSTANCE="STG_PRODUCTS"   TOFIELD="PRODUCT_PRICE_CENTS"/>
```

and the model says (shortened):

```sql
exp_products as (
    select
        price / 100 as product_price,
        price as product_price_cents,
        case when upper(ltrim(rtrim(type))) = 'JAFFLE' then 1 else 0 end as is_food_item
    from sq_raw_products
)

select
    product_price as product_price_cents,   -- the mapping really does wire these crosswise
    product_price_cents as product_price,
    is_food_item
from exp_products
```

### How it is built

XML → intermediate representation (no SQL in it) → one translator per transformation type → dbt project.

| File in `pc2dbt/` | Job |
|---|---|
| `parse.py` | XML to plain Python objects |
| `expressions.py` | PowerCenter expression → tree → DuckDB SQL (a small hand-written parser) |
| `translate.py` | One function per transformation type |
| `variables.py` | Variable ports (row-by-row logic) → window functions |
| `checks.py`, `report.py` | Warnings and the conversion report |
| `project.py`, `cli.py` | Assemble and write the dbt project |

Nothing about Jaffle Shop is in the converter. The unit tests use made-up mappings (a library, a parcel service, a help desk, a gym, a bakery). End-to-end tests build the real sample, and compare the staging and core models row for row with the logic of `dbt-labs/jaffle-shop`; every difference is asserted together with its cause, and all of them come from the XML.

Decisions are recorded in [docs/adr/](docs/adr/), the translation rules in [docs/conversion-rules.md](docs/conversion-rules.md), and the terms in [GLOSSARY.md](GLOSSARY.md).

## What I assumed

- **The XML is the specification.** The converter reproduces what PowerCenter would compute, bugs included, and warns where that looks unintended ([ADR 0001](docs/adr/0001-convert-what-the-xml-does.md)). A migration has to match the old numbers before anyone can trust it; fixes come afterwards, as reviewed changes.
- **DuckDB is the destination**, so that all output can be run and checked ([ADR 0003](docs/adr/0003-duckdb-only-output.md)).
- A table that some mapping writes is read with `ref()`, any other with `source()`. Tables are matched by name only.
- Mappings truncate before loading, so models are rebuilt as tables.
- `$$` variables become dbt variables with the mapping's default.
- Variable ports start at 0, `''` or 0001-01-01 on the first row. The agent took this from a search summary of Informatica's documentation, because the page itself refused its request.
- The default `ERROR('transformation error')` on an input/output port is the Designer's filler and does not affect rows.
- The raw column `perishable` is text, as the XML declares it.

## What I chose not to handle

A target that needs one of these is skipped, with the reason in the report, along with everything downstream of it ([ADR 0006](docs/adr/0006-skip-and-report-unsupported.md)):

- Transformation types not in the sample, such as Lookup, Update Strategy or Rank.
- Source Qualifier SQL overrides, source filters and user-defined joins.
- Reusable transformations (defined in the folder, not in the mapping), mapplets and shortcuts. None is in the sample.
- Functions other than `IIF ISNULL UPPER LTRIM RTRIM TRUNC TO_DATE TO_CHAR DATE_DIFF SUM COUNT MIN MAX` (so no `DECODE`, no `||`).
- Variable-port logic other than "previous row" and a restarting counter, or with no known row order.
- Several smaller cases, listed in [conversion rules](docs/conversion-rules.md#reported-as-unsupported).

Also not done: other SQL dialects, incremental loads, workflow and session settings, casts to target column types, and generating dbt tests or documentation.

An export with more than one folder is rejected as a whole.

**One gap in "skip and report":** the port names in connectors are not checked. The sample's are fine, but in a damaged file a wrong name could crash the converter, be ignored, or end up in SQL that dbt rejects.

## Where the output is most likely wrong

There are two different kinds of "wrong".

### A. The converter may differ from PowerCenter

I had no PowerCenter to compare with, so these rest on documentation and reasoning. Most likely to matter first:

1. **Row order.** Ties in sort keys make the variable-port results non-deterministic, and string sort order depends on PowerCenter session settings.
2. **Settings it never sees.** Session-level overrides (which can replace a source query) are not read. On other transformations an unknown setting skips the target, but on a Source Qualifier it is silently ignored.
3. **Oracle treats `''` as NULL**; DuckDB does not.
4. **Bad rows.** PowerCenter rejects a row on division by zero or an unreadable date. DuckDB returns infinity for `/`, and fails the whole model for `%` or `TO_DATE`. A port's default value for a failed calculation is not applied.
5. **Types and precision.** Nothing is cast to port or target types. Arithmetic on a comparison result fails in DuckDB.
6. **Two-digit years** 69-99 are read as 19xx; PowerCenter uses the current century.
7. **Anything the sample does not use** (for example `lag()` variables, outer joins other than Master Outer) is tested only on made-up mappings.

### B. The converter faithfully reproduces problems in the mapping

These make the sample output look wrong. It is what the XML says. Details and suggested SQL fixes are in the [conversion report](output/conversion_report.md).

| Problem in the mapping | Effect on the sample data |
|---|---|
| **Crossed connectors**: columns wired into each other's names (W1-W3, W10) | Money units are mixed. In `stg_orders` and `stg_products` the `*_cents` columns hold dollars. Amounts in `orders` are 100 times *smaller* than dollars, customer spend and product price are in cents, supply cost is in dollars. Every order counts as "high value". `customer_360` and `product_daily_performance` have values under the wrong column names. |
| **Join direction**: a "Master Outer Join" keeps the *detail* side (W4-W7, W9, W12-W14, W16) | `orders` and `order_financials` silently drop the 483 orders that have no items. |
| **Variable port order**: "previous customer" is overwritten before it is compared (W8, W11, W15) | The per-customer order number never restarts (it runs from 1 to 61465), and `unique_customers` is always 0. |
| **Perishable flag**: the mapping tests for `'Y'` or `'1'`, the data says `True`/`False` | `is_perishable` is always 0, although 30 supplies are perishable. **No warning for this one**: it only shows up against the data. |

The warnings are heuristics. They will miss mistakes they have no pattern for, as the last row shows.

## Where the coding agent got something wrong

The full log is [docs/agent-mistakes.md](docs/agent-mistakes.md). The most instructive:

| What went wrong | How it was caught |
|---|---|
| **The crossed connectors were missed during design.** The agent surveyed the XML, found the variable-port bug and the join direction, and never checked whether connectors join same-named columns. | The milestone 3 agent noticed it while reading the generated `stg_orders` SQL and checked the XML; the orchestrating agent confirmed it. It became a third warning type. |
| **A wrong assumption about dbt in the design.** ADR 0006 said that if a model was skipped, only the models reading it would fail. In fact dbt checks every `ref()` up front, so one missing model stopped the whole project. | By running dbt: the milestone 1 agent hit it, and the orchestrating agent reproduced it. I approved the fix, which skips downstream targets too. |
| **`NOT` was translated with the wrong precedence.** PowerCenter reads `NOT A = 0` as `(NOT A) = 0`; the generated SQL meant `not (a = 0)`. No expression in the sample has this shape. | A unit test written for exactly this difference failed. Running the sample would never have found it. |
| **A suggested fix did not work as worded.** The join warning said to "take ORDER_ID from the master side", which invites `master.order_id1`. | The agent applied its own advice to the generated model and DuckDB rejected it. The warning now prints the exact line. |
| **The expected results had the wrong unit.** The plan said everything downstream of staging was in cents; the `orders` mart divides by 100 again. | The milestone 6 agent looked at the built table before writing assertions: the largest order total was 1.05. The converter was right and the note was wrong. |

These were caught by running things (dbt, tests, queries on the output) and by review between milestones, more than by reading code.

## How I worked with the agent

I used Claude Code (VS Code extension, Claude Sonnet 5.5).

1. **Design interview, no code.** The agent read the XML, then asked me one decision at a time, each with a recommendation. The answers became six [ADRs](docs/adr/), a [glossary](GLOSSARY.md) and the [conversion rules](docs/conversion-rules.md).
2. **Plan.** [Eight milestones](docs/implementation-plan.md), each with a "done when" check, plus a list of what to cut first if time ran short.
3. **One fresh agent per milestone** (and one for each of two fixes), so each started from the written docs rather than from a long chat. The session I talked to wrote each agent's prompt.
4. **Verify, then approve.** The orchestrating session checked each result (tests, dbt build, and claims against the XML or data) and explained it to me before I approved the next.

## Prompts

My replies are all in [docs/prompts.md](docs/prompts.md). The per-milestone prompts to the subagents were written by the orchestrating agent, not by me; they are in the [conversation export](docs/conversation/README.md), along with the rest of the conversation (cleaned of private details, and ending during the last milestone).

The initial prompt:

```
/mattpocock-skills:grill-with-docs I have a take-home interview exercise for a Product Engineer role: build a converter from Informatica PowerCenter XML to dbt models. Read @ASSIGNMENT.md for the full brief; it is the source of truth.

Summary:
- Input: @FLOWLINE_DEMO_JAFFLESHOP.xml, a PowerCenter export of the Jaffle Shop project with 3 mappings (staging, core marts, enriched marts). It uses Source Qualifier, Expression, Joiner, Aggregator, Sorter, Router, Filter and Custom (Union) transformations.
- Output: equivalent dbt models, derived from the XML by generic conversion logic. Hard-coding the Jaffle Shop SQL is not allowed.
- Verification: tests are required, and the output can be checked against https://github.com/dbt-labs/jaffle_shop_duckdb (runs locally with DuckDB).
- Time budget: about 4 hours, due within one week. Reasoning matters more than full coverage.
- Deliverable: a repo with a README covering how to run it, assumptions and what is not handled, where the output is most likely wrong, where the coding agent got something wrong and how I caught it, the prompts I gave (starting with the initial one), and a short outline of my process. Include the exported conversation if possible.
- I must understand and be able to explain every part of the code.

My starting point: I am not expected to know PowerCenter or dbt in advance, so explain concepts briefly as they come up.

What I want from this session:
1. Grill me on the key decisions, one question at a time, with your recommended answer for each: language, parser and intermediate representation design, how each transformation type maps to SQL, model granularity (one model per target, with ref() between them), target SQL dialect (the XML targets Oracle, verification runs on DuckDB), handling of unsupported constructs, and testing strategy.
2. Record the decisions and domain terms in docs (glossary and ADRs) that I can reuse in the README.
3. End with a step-by-step implementation plan that fits the 4-hour budget, with milestones, what to cut if time runs short, and how to verify each step.

Don't write any code until I approve the plan.
```
