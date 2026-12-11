# Skip and report what cannot be converted

When a target depends on something the converter cannot translate, it writes no model for that target, converts the rest, records every problem in a conversion report and exits non-zero. Every model that is written is one the converter believes in.

## Considered Options

- **Stop at the first problem.** Rejected: one unsupported transformation would yield nothing.
- **Pass unknown parts through with a TODO comment.** Rejected: output looks complete while parts may be silently wrong.

## Consequences

- A target that reads a skipped target is skipped too, and so is anything that reads that one, even in another mapping. Its reason names the table it was waiting for, for example `upstream stg_supplies was skipped`.
- This is needed because dbt checks every `ref()` before it runs anything: one `ref()` to a model that was not written stops the whole project, even with `--select`.
- So one unsupported transformation early in the pipeline can remove many models from the output.
