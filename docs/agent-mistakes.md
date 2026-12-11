# Where the coding agent got something wrong

A log of real mistakes, added when they happen. Each entry says what the agent did, how it was caught and how it was fixed.

## 1. The input XML's line endings were rewritten on commit (milestone 0)

- **What happened:** the agent committed `FLOWLINE_DEMO_JAFFLESHOP.xml` without checking git's line-ending settings, so the committed copy had its Windows line endings (CRLF) converted and no longer matched the file as received.
- **How it was caught:** git printed `CRLF will be replaced by LF` during the first commit.
- **Fix:** added `.gitattributes` marking XML files as `-text` and re-added the file before moving on.

## 2. A skipped model breaks the whole dbt project, not just the models that need it (milestone 1)

- **What happened:** ADR 0006, written by the agent during design, says a model that `ref()`s a skipped model "fails in dbt", and the milestone plan assumed the other models could still be built with `--select`. In fact dbt resolves every `ref()` while parsing the project, so even `dbt build --select stg_customers` stops with `depends on a node named 'stg_supplies' which was not found`.
- **How it was caught:** running that command against the generated project.
- **Fix:** at first left unchanged, because it was a design decision; `stg_customers` was verified in a copy of the project without `products.sql` and `supplies.sql`. After the user approved it, the converter now also skips every target that reads a skipped target, directly or through other targets (`skip_dependents` in `pc2dbt/project.py`), and ADR 0006 was corrected.

## 3. The generated project only ran from inside its own folder (milestone 1)

- **What happened:** the agent wrote the DuckDB path into `profiles.yml` relative to the project folder, with a code comment saying dbt reads it that way. dbt actually reads it relative to the folder the command is run in, so `dbt build --project-dir output --profiles-dir output` from the repository root could not open the database.
- **How it was caught:** running that command while verifying the fix for entry 2.
- **Fix:** the path is now written as given to `--database`, so dbt is run from the same folder as the converter.

## 4. `NOT` was printed without the parentheses it needs (milestone 2)

- **What happened:** in the expression printer the agent gave `NOT` the same binding strength as a minus sign. That is how PowerCenter reads it, but in SQL `NOT` binds more loosely than `=`. So PowerCenter's `NOT A = 0`, meaning `(NOT A) = 0`, was printed as `not a = 0`, which SQL reads as `not (a = 0)`. No expression in the sample XML has this shape, so only a test could find it.
- **How it was caught:** a unit test written for exactly this difference (`test_not_binds_tighter_than_comparison_as_in_powercenter`) failed on its first run.
- **Fix:** `NOT` now has its own, loose SQL level (`NOT_LEVEL` in `pc2dbt/expressions.py`), so it is wrapped in parentheses when it is part of a comparison or sum.

## 5. The default database name did not match the data script (milestone 1, fixed in milestone 3)

- **What happened:** the agent gave the converter's `--database` option the default `data/warehouse.duckdb`, while the data script it had written earlier created `data/jaffle_shop.duckdb`. Without the flag, `dbt build` could not find the raw tables. It went unseen because the committed `output/` had been generated with the flag.
- **How it was caught:** the milestone 2 agent ran the converter without the flag, saw `dbt build` fail and reported it; the orchestrating agent proposed fixing it in milestone 3.
- **Fix:** the data script now creates `data/warehouse.duckdb`, so the converter keeps a default with nothing specific to the sample in it. A test checks that the two stay the same.

## 6. A warning could crash the whole conversion (milestone 5)

- **What happened:** the code that words the variable-port warning printed the compared expressions with the SQL printer, which raises an error for anything it cannot translate, and nothing caught it there. So a mapping comparing against an undefined `$$` variable would have stopped the converter instead of reporting one unsupported target. The same code also suggested the invalid SQL `partition by  order by ...` when the compared value was a constant. Neither shape is in the sample XML, so the real run and the first tests passed.
- **How it was caught:** the agent re-read the new code looking for inputs it had not tested, then reproduced both with a throwaway script.
- **Fix:** the message falls back to "(an expression)", no SQL is suggested when there is no column to group by, and a test covers both.

## 7. The join mitigation did not say which column to use (milestone 5)

- **What happened:** where a joiner passes on the detail side's join key, the warning said to "take ORDER_ID from the master side". The master column has a different port name (`ORDER_ID1`) and a different column name in the SQL (`order_id`), so a reader could easily write `master.order_id1`.
- **How it was caught:** applying the suggestion to the generated `orders` model: the agent's own first attempt used `master.order_id1` and DuckDB rejected it.
- **Fix:** the warning now prints the exact line, such as `master.order_id as order_id`. Applied by hand, `orders` goes from 61465 to 61948 rows, which is the 483 missing orders.

## 8. The expected results had the wrong unit for the `orders` mart (design, found in milestone 6)

- **What happened:** the agent's list of expected observations in the implementation plan said that, because of the crossed connectors, everything downstream of staging is in cents. That is not true of the `orders` mart: it computes `SUBTOTAL_CENTS / 100`, and that column already holds dollars, so its amounts are 100 times smaller than dollars. Anyone verifying against the plan would have expected values 10,000 times too big.
- **How it was caught:** looking at the built `orders` table before writing the comparison with the reference project: the largest order total was 1.05. The connectors and the expression were then checked in the XML itself, which showed the converter was right and the note was wrong.
- **Fix:** corrected the plan, and the reference comparison asserts the factor exactly (`tests/test_reference.py`). The converter did not change.

## 9. The crossed connectors were missed during design (found in milestone 3)

- **What happened:** during design the agent surveyed the XML and found the variable-port bug and the surprising join direction, but did not check whether connectors join columns of the same name. Four targets have columns wired into each other's names, so for example `subtotal` and `subtotal_cents` are swapped in `stg_orders`. The plan said nothing about it.
- **How it was caught:** the milestone 3 agent noticed it while reading the generated `stg_orders` SQL and checked the XML; the orchestrating agent confirmed it.
- **Fix:** the converter already followed the wiring faithfully. It now also warns about it (milestone 5).

## 10. The conversion rules promised a feature the code does not have (design, found in milestone 7)

- **What happened:** `docs/conversion-rules.md`, written during design, said a Source Filter becomes `where`. The converter, from milestone 1 on, skips any target with a Source Filter.
- **How it was caught:** the milestone 7 agent compared the docs with the code while writing the README.
- **Fix:** corrected the document. The code did not change.

## 11. A reusable transformation crashed the converter (found in milestone 7, fixed afterwards)

- **What happened:** the parser only reads transformations defined inside a mapping. One defined at folder level (a reusable transformation) ends in a `KeyError` instead of a skipped target in the report, against ADR 0006. The sample XML has none, so no test or run showed it.
- **How it was caught:** the milestone 7 agent, listing limitations for the README, moved a transformation out of its mapping in a copy of the XML and ran the converter.
- **Fix:** left open in milestone 7 and listed in the README; fixed afterwards by a separate agent, at the user's request. A failing test came first (`tests/test_missing_references.py`). The same crash turned out to happen for mapplets, missing source or target definitions and references to instances that do not exist. All of these now skip the affected targets with a reason (`check_references` in `pc2dbt/project.py`). Reusable transformations are reported, not converted: instances can override their settings, and there was no real export to check a translation against.
