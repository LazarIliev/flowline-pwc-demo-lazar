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
- **How it was caught:** in review after milestone 2.
- **Fix:** the data script now creates `data/warehouse.duckdb`, so the converter keeps a default with nothing specific to the sample in it. A test checks that the two stay the same.
