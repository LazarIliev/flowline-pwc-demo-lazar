# Translate variable ports by evaluation order

Variable ports are evaluated top to bottom, so the converter decides what each reference means from port order: a variable defined above its reader is substituted inline; a plain-copy variable defined below it holds the previous row and becomes `lag()`; a self-incrementing counter becomes `row_number()` over restartable groups. Row order comes from the upstream sorter's sort keys. Anything else, including a missing sorter, is reported as unsupported.

## Considered Options

- **Simulate row-by-row execution with a recursive query.** Rejected: handles more cases, but is slow, hard to explain and too large for the time budget.
