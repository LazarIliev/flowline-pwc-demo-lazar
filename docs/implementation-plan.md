# Implementation plan

Budget: 240 minutes. Decisions: [ADRs](adr/), [conversion rules](conversion-rules.md), [glossary](../GLOSSARY.md).

## Layout

```
pc2dbt/
  parse.py        XML -> intermediate representation (no SQL here)
  expressions.py  PowerCenter expression -> tree -> DuckDB SQL (all function mapping)
  translate.py    one function per transformation type -> its CTE(s)
  variables.py    variable-port rules (ADR 0005)
  checks.py       conversion warnings
  report.py       conversion report and the warning comments in models
  project.py      assemble models, sources.yml, dbt project
  cli.py          python -m pc2dbt <file.xml> -o output/
tests/
  fixtures/       small hand-written mappings unrelated to Jaffle Shop
output/           generated dbt project, committed so reviewers can read it
```

## Defaults (not discussed, change if you disagree)

- The converter uses only the Python standard library. `pytest` and `dbt-duckdb` are development dependencies.
- `$$RUN_DATE` becomes a dbt variable with the XML's default (2025-12-31).
- Workflow and session settings are ignored. `TRUNCATE TABLE` pre-SQL is covered by table materialisation; any other pre/post SQL raises a warning.
- No casts to target column types.

## Milestones

| # | Min | Build | Done when |
|---|---|---|---|
| 0 | 15 | `git init`, virtualenv, script that downloads the six CSVs, start `docs/prompts.md` and `docs/agent-mistakes.md` | `dbt --version` works; data is loaded into DuckDB |
| 1 | 40 | Walking skeleton: parser, Source Qualifier, Target, project writer | Parser test finds 3 mappings and 16 targets; `stg_customers` builds in dbt |
| 2 | 45 | Expression parser | Unit tests pass for nesting, strings with commas, `$$` variables, unknown function; every expression in the XML parses |
| 3 | 40 | Expression, Filter, Aggregator, Sorter, Joiner; skip-and-report | `dbt build` succeeds for the models that need only these; the rest are listed as unsupported |
| 4 | 20 | Router, Union | `stg_locations` builds with one row per store |
| 5 | 30 | Variable ports, three warnings (variable ports, join direction, crossed connectors), conversion report | All 16 models build; report names both variable-port cases, the join cases and the crossed connectors |
| 6 | 20 | End-to-end test, then reference comparison | `pytest` passes from a clean checkout |
| 7 | 30 | README, mitigation notes, conversation export | You can follow the README from scratch |

After each milestone: commit, read the diff, and have the agent explain anything you could not explain yourself. Log every agent mistake when it happens, with how you caught it.

## If time runs short, cut in this order

1. Reference comparison (test layer 3).
2. The `lag()` variable rule, which this XML does not use; report it as unsupported.
3. Join warning detection: replace with a plain warning on every Master Outer Join.
4. Source Filter and Sorter distinct, which this XML does not use; report as unsupported.

Do not cut: skip-and-report, the variable-port warnings, unit tests, the README.

## What to expect when verifying

Checked against the sample CSVs. These follow from a faithful conversion and are not converter bugs; confirm each in milestone 6.

| Observation | Cause |
|---|---|
| Order counter never restarts per customer | Variable ports in the wrong order |
| `unique_customers` is 0 | Same |
| `orders` and `order_financials` are missing the 483 orders that have no items | The `JNR_ORDERS_ITEMS_AGG` joiner in both marts mappings has orders as Master, so they are dropped when unmatched |
| In `stg_orders` and `stg_products`, the `*_cents` columns hold dollars and the others hold cents | The connectors into those targets are crossed. Downstream, `lifetime_spend` and `product_price` are therefore in cents, while supply costs are in dollars |
| `subtotal`, `tax_paid` and `order_total` in the `orders` mart are 100 times smaller than dollars (the largest order total is 1.05) | Same crossed connectors: the mapping computes `SUBTOTAL_CENTS / 100`, but that column already holds dollars |
| `customer_360` and `product_daily_performance` have values under the wrong column names | Crossed connectors into those targets too |
| `is_perishable` is always 0 | The mapping tests for `'Y'` or `'1'`; the CSV holds `True`/`False` (load the column as text) |
| All six stores get region `AMER`; the Router's APAC and EMEA groups are empty | Every tax rate in the sample is below 0.09 |
| Every order lands in the high-value band and the standard band is empty | `ORDER_TOTAL` is in cents (see crossed connectors) but the Router splits at 50; the smallest total is 416 |
| Customers without orders would be dropped, but the sample has none | `JNR_CUSTOMERS_ORDERS` join direction; test with a made-up fixture |

## Mitigation after conversion

1. Convert faithfully and confirm parity with the legacy output.
2. Review the conversion report with whoever owns the data.
3. Fix each accepted issue as its own commit, so the change in numbers is visible and reversible:

| Issue | Fix |
|---|---|
| Order counter | `row_number() over (partition by customer_id order by ordered_at_day, order_id)` |
| `unique_customers` | `count(distinct customer_id)` |
| Join direction | Orders (or customers) `left join` the aggregate |
| Perishable flag | Also accept `'True'` |

Re-running the converter overwrites hand edits. Before cut-over, fix the mapping and reconvert; after cut-over, the dbt project is the source of truth and is edited directly.

## Likely sources of wrong output (draft for the README)

- Oracle treats `''` as NULL; DuckDB does not.
- Date functions and format strings. Two-digit years: DuckDB reads `YY` 69-99 as 19xx, PowerCenter's `TO_DATE` puts them in the current century (the sample data is unaffected).
- A string `TO_DATE` cannot read: PowerCenter rejects that row, DuckDB fails the whole model.
- Division by zero: PowerCenter rejects the row, DuckDB returns infinity for `/` and fails for `%`.
- PowerCenter's true and false are the numbers 1 and 0. DuckDB has a boolean type, so arithmetic on a comparison (`(A > 1) + 1`) fails when the model runs.
- A `$$` variable is a dbt variable: values from PowerCenter parameter files are not read, only the mapping's default (override with `--vars`).
- Number precision and rounding, since there are no casts to target types or to port types (including variable ports).
- A port's default value for a failed calculation (for example 0 instead of rejecting the row) is not applied.
- Ties in sort keys make window results non-deterministic. A Sorter that ignores letter case ties values that differ only in case.
- String sort order is DuckDB's binary order; PowerCenter's depends on the session's sort order setting.
- Warnings are heuristics: they miss intent they cannot see (a join with no NULL handling, a swap between columns whose names differ only by a number).
- Transformation types and options absent from this XML are untested against real exports.

## Submission checklist (from the assignment)

README covering: how to run; assumptions and what is not handled; where output is most likely wrong; where the agent got something wrong; the prompts, starting with the first; the process outline. Include the exported conversation, after removing your email address and anything else private. Note in the README that the linked `jaffle_shop_duckdb` does not match this XML and `dbt-labs/jaffle-shop` was used.
