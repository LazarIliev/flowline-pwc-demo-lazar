# Skip and report what cannot be converted

When a target depends on something the converter cannot translate, it writes no model for that target, converts the rest, records every problem in a conversion report and exits non-zero. Every model that is written is one the converter believes in.

## Considered Options

- **Stop at the first problem.** Rejected: one unsupported transformation would yield nothing.
- **Pass unknown parts through with a TODO comment.** Rejected: output looks complete while parts may be silently wrong.

## Consequences

- A model that `ref()`s a skipped model fails in dbt with "model not found". This is intended.
