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
